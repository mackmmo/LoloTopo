"""Process one topo at a time. Never replace source files or existing packages."""
from argparse import Namespace
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import re
import shutil
import json
from tempfile import TemporaryDirectory

from app.importers.build_topo import build
from app.importers.filesystem import prepare, insert, resolve_location, associations
from app.services.route_resolver import enrich


def existing_ids(ids):
    from sqlalchemy import select, text
    from app.database.session import SessionLocal
    from app.models import Topo

    with SessionLocal() as session:
        if session.scalar(text("SELECT current_database()")) != "topo_db":
            raise ValueError("Expected topo_db")
        return set(session.scalars(select(Topo.topo_id).where(Topo.topo_id.in_(ids))))


def stage(source, dest, allow_order):
    """Validate in a scratch directory before publishing the three-file package."""
    if dest.exists():
        return "EXISTS"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent, prefix=".stage-") as scratch:
        target = Path(scratch) / source.name
        if (source / "topo.json").exists():
            data = prepare(source)[0]
            target.mkdir()
            for asset in ("image", "overlay"):
                filename = data["assets"][asset]["file"]
                if Path(filename).name != filename:
                    raise ValueError("Expected asset filenames only")
                shutil.copyfile(source / filename, target / filename)
            enrich(data)
            (target / "topo.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            status = "COPIED"
        else:
            def one(*extensions):
                files = [p for p in source.iterdir() if p.is_file() and p.suffix.lower() in extensions]
                if len(files) != 1:
                    raise ValueError(f"Expected one {'/'.join(extensions)}, found {len(files)}")
                return files[0]

            args = Namespace(svg=one(".svg"), photo=one(".jpg", ".jpeg", ".png"),
                             output=target, name=source.name.rsplit("_", 1)[0].replace("_", " ").title(),
                             area_id=None, subarea_id=None, match_by_order=allow_order)
            with redirect_stdout(StringIO()):
                build(args)
            status = "BUILT"
        prepare(target)
        target.rename(dest)
        return status


def run_batch(root, mode="preview", match_ids=(), reviewed_ids=(), emit=print):
    from sqlalchemy.exc import SQLAlchemyError

    if mode not in ("preview", "build", "trial", "apply"):
        raise ValueError("Unknown batch mode")
    output = root / "generated"
    directory = root if mode == "build" else output
    if not directory.is_dir():
        raise ValueError(f"Missing {directory}. Run lolo batch --build first.")
    folders = sorted(p for p in directory.iterdir() if p.is_dir()
                     and p != output and not p.name.startswith("."))
    if not folders:
        raise ValueError(f"No topo folders found in {directory}")
    emit(f"{mode.upper()} {directory}")
    ids = {}
    for folder in folders:
        match = re.search(r"_([0-9]+)$", folder.name)
        if match:
            ids[folder] = int(match[1])
    frequency = Counter(ids.values())
    existing = existing_ids(list(frequency)) if mode in ("trial", "apply") else set()
    counts = Counter()

    def process(folder):
        tid = ids.get(folder)
        if not tid:
            raise ValueError("Folder must end in a positive _ID")
        if frequency[tid] > 1:
            raise ValueError(f"Duplicate topo ID {tid} in this batch")
        if mode == "build":
            return stage(folder, output / folder.name, tid in match_ids), ""
        package = prepare(folder)
        data, _, _, elements = package
        if mode in ("trial", "apply") and tid not in existing:
            enrich(data)
        aid, sid = resolve_location(data)
        sids, _ = associations(data, sid)
        missing_location = aid is None and not sids
        issues = [i["code"] for i in data["validation"]["issues"]]
        info = f"{len(elements)} elements, {sum(len(e['route_ids']) for _, e in elements)} links"
        if aid is not None:
            info += f", area {aid}"
        if sids:
            info += f", subareas {sids}"
        if missing_location:
            info += ", missing area_id or subarea_id"
        if issues:
            info += ", review " + ", ".join(issues)
        if mode == "preview":
            return ("REVIEW" if issues or missing_location else "READY"), info
        if tid in existing:
            return "EXISTS", info
        if mode == "apply" and (missing_location or (issues and tid not in reviewed_ids)):
            return "BLOCKED", info
        with redirect_stdout(StringIO()):
            insert(package, sid, area_id=aid, apply=mode == "apply")
        return ("IMPORTED" if mode == "apply" else "ROLLED_BACK"), info

    for folder in folders:
        try:
            status, message = process(folder)
        except SQLAlchemyError as exc:
            # SQLAlchemy exception text may contain image bytes or the full SVG.
            status, message = "FAILED", f"Database error ({type(exc).__name__})"
        except Exception as exc:
            status, message = "FAILED", f"{type(exc).__name__}: {exc}"
        counts[status] += 1
        emit(f"{status:12} {folder.name} {message}".rstrip())
    emit(f"Total {len(folders)} | " + " | ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return counts
