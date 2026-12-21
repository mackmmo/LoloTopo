"""Command-line interface for LoloTopo."""
import os
import re
from argparse import Namespace
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zlib import error as ZlibError

import typer
from dotenv import load_dotenv

from app.importers.build_topo import build as build_package

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main():
    """Build climbing topo packages from draw.io exports."""


@app.command()
def preview(
    topo_id: int = typer.Argument(..., min=1, help="ID from the generated folder suffix."),
    route: int | None = typer.Option(None, min=1, help="Start with this route isolated."),
    guide: bool = typer.Option(False, "--guide", help="Read names, grades and order from Lolo."),
    output: Path | None = typer.Option(None, help="New standalone .html file. Defaults to a temporary file."),
    no_open: bool = typer.Option(False, "--no-open", help="Print the path without opening a browser."),
):
    """Review a generated package locally before importing it."""
    import webbrowser
    from app.services.preview import preview as make_preview

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    base = os.getenv("TOPO_SOURCE_DIR")
    if not base:
        raise typer.BadParameter("Set TOPO_SOURCE_DIR in .env")
    try:
        path = make_preview(Path(base).expanduser().resolve(), topo_id, route, guide, output)
    except (ValueError, OSError, KeyError, TypeError, ParseError) as exc:
        typer.echo(f"Preview failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(str(path))
    if not no_open and not webbrowser.open(path.as_uri()):
        typer.echo("Open the file above in a browser.")


@app.command()
def resolve(route_ids: list[int] = typer.Argument(..., help="Guide route IDs separated by spaces")):
    """Read route locations and order from Lolo without writing files or topos."""
    import json
    from app.services.route_resolver import resolve_routes

    try:
        result = resolve_routes(route_ids)
    except ValueError as exc:
        typer.echo(f"Lookup failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@app.command()
def build(
    folder: str = typer.Argument(..., help="Source folder, e.g. braxton_02_0020"),
    name: str | None = typer.Option(None, help="Display name, e.g. Braxton 02"),
    area_id: int | None = typer.Option(None, min=1, max=2147483647, help="Guide area ID"),
    subarea_id: int | None = typer.Option(None, min=1, help="Guide subarea ID"),
    match_by_order: bool = typer.Option(
        False, "--match-by-order", help="Allow pairing renumbered cells by drawing order."
    ),
):
    """Generate a new package under TOPO_SOURCE_DIR/generated."""
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    base = os.getenv("TOPO_SOURCE_DIR")
    if not base:
        raise typer.BadParameter("Set TOPO_SOURCE_DIR in the repository .env")
    if Path(folder).name != folder or not re.fullmatch(r".+_[0-9]+", folder):
        raise typer.BadParameter("Use one folder name ending in _ID, e.g. braxton_02_0020")

    root = Path(base).expanduser().resolve()
    source = root / folder
    if not source.is_dir():
        raise typer.BadParameter(f"Source folder missing: {source}")

    def one_file(suffixes):
        files = [f for f in source.iterdir() if f.is_file() and f.suffix.lower() in suffixes]
        if len(files) != 1:
            raise typer.BadParameter(
                f"Expected one {'/'.join(suffixes)} file in {source}, found {len(files)}"
            )
        return files[0]

    args = Namespace(
        svg=one_file((".svg",)),
        photo=one_file((".png", ".jpg", ".jpeg")),
        output=root / "generated" / folder,
        name=name or folder.rsplit("_", 1)[0].replace("_", " ").title(),
        area_id=area_id,
        subarea_id=subarea_id,
        match_by_order=match_by_order,
    )
    try:
        build_package(args)
    except (ValueError, OSError, ParseError, KeyError, ZlibError) as exc:
        typer.echo(f"Build failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def batch(
    build_all: bool = typer.Option(False, "--build", help="Stage missing packages from the source folders."),
    trial: bool = typer.Option(False, "--trial", help="Test each new package and roll back."),
    apply: bool = typer.Option(False, "--apply", help="Commit eligible new packages separately."),
    match_by_order: list[int] = typer.Option([], "--match-by-order", help="Allow order matching for this topo ID. Repeat for more IDs."),
    reviewed: list[int] = typer.Option([], "--reviewed", help="Acknowledge warnings for this topo ID. Repeat for more IDs."),
):
    """Scan generated packages. Default is a local preview without database calls."""
    if sum((build_all, trial, apply)) > 1:
        raise typer.BadParameter("Choose only one of --build, --trial or --apply")
    if (match_by_order and not build_all) or (reviewed and not apply):
        raise typer.BadParameter("Use --match-by-order ID with --build or --reviewed ID with --apply")
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    base = os.getenv("TOPO_SOURCE_DIR")
    if not base:
        raise typer.BadParameter("Set TOPO_SOURCE_DIR in .env")
    from app.importers.batch import run_batch
    from sqlalchemy.exc import SQLAlchemyError

    mode = "build" if build_all else "trial" if trial else "apply" if apply else "preview"
    try:
        counts = run_batch(Path(base).expanduser().resolve(), mode, match_by_order, reviewed, typer.echo)
    except SQLAlchemyError as exc:
        typer.echo(f"Cannot check existing topos ({type(exc).__name__}). Check DB configuration.", err=True)
        raise typer.Exit(1) from exc
    except (ValueError, OSError, KeyError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if counts["FAILED"] or counts["BLOCKED"]:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
