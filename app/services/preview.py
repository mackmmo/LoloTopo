"""Build a self-contained, local review page from one validated topo package."""
import base64
import json
import math
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET


def find_package(root, topo_id):
    directory = Path(root) / "generated"
    if not directory.is_dir():
        raise ValueError(f"Missing {directory}. Run lolo batch --build first.")
    matches = [p for p in directory.iterdir() if p.is_dir() and not p.name.startswith(".")
               and re.search(rf"_0*{topo_id}$", p.name)]
    if len(matches) != 1:
        raise ValueError(f"Expected one generated folder for topo {topo_id}, found {len(matches)}")
    return matches[0]


def render(package, route=None, guide=None):
    data, photo, svg, elements = package
    if route is not None and route not in data["route_ids"]:
        raise ValueError(f"Unknown route {route}. Available IDs: {data['route_ids']}")
    coords = data["coordinate_system"]
    view = list(map(float, coords["view_box"]))
    matrix = list(map(float, coords["image_pixel_to_svg_matrix"]))
    if len(view) != 4 or min(view[2:]) <= 0 or not all(map(math.isfinite, view + matrix)):
        raise ValueError("Invalid viewBox or image matrix")
    a, b, c, d, _, _ = matrix
    if a*d == b*c:
        raise ValueError("Image transformation collapses the photograph")
    asset = data["assets"]["image"]
    if asset["mime_type"] not in ("image/jpeg", "image/png", "image/webp"):
        raise ValueError("Preview supports JPEG, PNG and WebP")
    info = guide["routes"] if guide else data.get("routes", [])
    by_id = {r["route_id"]: r for r in info}
    routes = [dict(id=i, name=by_id.get(i, {}).get("name"), grade=by_id.get(i, {}).get("grade"),
                   order=by_id.get(i, {}).get("topo_order")) for i in data["route_ids"]]
    routes.sort(key=lambda r: (r["order"] is None, r["order"] or 0, r["id"]))
    items = [dict(id=e["element_id"], kind=e["element_type"], ids=e["route_ids"])
             for _, e in sorted(elements, key=lambda pair: pair[0])]
    if len({i["id"] for i in items}) != len(items):
        raise ValueError("Duplicate manifest element IDs")
    payload = dict(id=data["topo_id"], title=data["name"], width=asset["width_px"],
                   height=asset["height_px"], matrix=matrix, view=view, route=route,
                   routes=routes, elements=items, issues=data["validation"]["issues"],
                   svg=svg, photo="data:" + asset["mime_type"] + ";base64," +
                   base64.b64encode(photo).decode("ascii"))
    # JSON stays inert, even when an SVG label contains HTML end tags.
    encoded = json.dumps(payload, allow_nan=False, ensure_ascii=True).replace("<", r"\u003c")
    return Path(__file__).with_name("preview.html").read_text(encoding="utf-8").replace("__PACKAGE__", encoded)


def preview(root, topo_id, route=None, guide=False, output=None):
    from app.importers.filesystem import prepare

    package = prepare(find_package(root, topo_id))
    metadata = None
    if guide and package[0]["route_ids"]:
        from app.services.route_resolver import resolve_routes
        metadata = resolve_routes(package[0]["route_ids"])
    page = render(package, route, metadata)
    if output is None:
        output = Path(tempfile.mkdtemp(prefix="lolotopo-")) / f"topo-{topo_id}.html"
    else:
        output = Path(output).expanduser().resolve()
        if output.suffix.lower() != ".html":
            raise ValueError("Choose an .html file for --output")
        output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("x", encoding="utf-8") as f:
        f.write(page)
    return output
