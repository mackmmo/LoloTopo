"""Import a standardized topo package from the local filesystem."""

import argparse
import hashlib
import json
import os
import xml.etree.ElementTree as ET

from io import BytesIO
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

TOPO_SOURCE_DIR = Path(os.environ["TOPO_SOURCE_DIR"])

def prepare(folder):
    data = json.loads((folder / "topo.json").read_text(encoding="utf-8"))
    tid = int(folder.name.rsplit("_", 1)[-1])
    if tid <= 0 or tid != data["topo_id"]:
        raise ValueError("Folder suffix and topo_id must agree")

    def read_asset(name):
        asset = data["assets"][name]
        path = (folder / asset["file"]).resolve()
        if path.parent != folder.resolve() or asset["topo_id"] != tid:
            raise ValueError(f"Wrong folder or topo_id for {name}")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != asset["sha256"]:
            raise ValueError(f"Checksum mismatch for {name}")
        return raw

    photo = read_asset("image")
    svg = read_asset("overlay").decode("utf-8")
    root = ET.fromstring(svg)
    coords = data["coordinate_system"]
    if list(map(float, root.attrib["viewBox"].replace(",", " ").split())) != coords["view_box"]:
        raise ValueError("SVG viewBox mismatch")
    image = data["assets"]["image"]
    with Image.open(BytesIO(photo)) as decoded:
        if (decoded.size != (image["width_px"], image["height_px"])
                or decoded.get_format_mimetype() != image["mime_type"]):
            raise ValueError("Photo dimensions or MIME type disagree with topo.json")
        decoded.load()
    matrix = list(map(float, coords["image_pixel_to_svg_matrix"]))
    if len(matrix) != 6:
        raise ValueError("Expected six alignment values")
    routes = data["route_ids"]
    if len(set(routes)) != len(routes) or any(type(r) is not int or r <= 0 for r in routes):
        raise ValueError("Invalid or repeated route IDs")
    ids = [g.attrib["data-element-id"] for g in root.iter() if "data-element-id" in g.attrib]
    order = {eid: z for z, eid in enumerate(ids)}
    if len(ids) != len(order):
        raise ValueError("Duplicate SVG element IDs")
    elements = []
    for item in data["elements"]:
        if item["element_type"] in ("frame", "image") or not item["rendered"]:
            continue
        eid = item["element_id"]
        if eid not in order or item["topo_id"] != tid:
            raise ValueError(f"Missing or mismatched SVG element {eid}")
        if set(item["route_ids"]) - set(data["route_ids"]):
            raise ValueError(f"Unknown route on {eid}")
        elements.append((order[eid], item))
    if not elements:
        raise ValueError("No renderable elements found")
    return data, photo, svg, elements


def resolve_location(data, *, area_id=None, subarea_id=None):
    """Merge optional CLI values with the manifest, rejecting conflicting IDs."""
    def resolve(key, supplied):
        stored = data.get(key)
        for value in (stored, supplied):
            if value is not None and (type(value) is not int or not 1 <= value <= 2147483647):
                raise ValueError(f"{key} must be a positive PostgreSQL integer")
        if supplied is not None and stored is not None and supplied != stored:
            raise ValueError(f"{key} conflicts with the manifest")
        return stored if supplied is None else supplied

    return resolve("area_id", area_id), resolve("subarea_id", subarea_id)


def associations(data, sid):
    """Support both legacy scalar subareas and resolved lists."""
    sids = data.get("subarea_ids", [] if sid is None else [sid])
    if (not isinstance(sids, list) or any(type(i) is not int or not 1 <= i <= 2147483647 for i in sids)
            or len(set(sids)) != len(sids) or (sid is not None and sids != [sid])):
        raise ValueError("Invalid or conflicting subarea_ids")
    orders = {rid: None for rid in data["route_ids"]}
    if "routes" in data:
        entries = data["routes"]
        if not isinstance(entries, list) or any(not isinstance(r, dict) or type(r.get("route_id")) is not int for r in entries):
            raise ValueError("Invalid route records")
        mapped = {r["route_id"]: r.get("topo_order") for r in entries}
        if set(mapped) != set(orders) or len(mapped) != len(entries):
            raise ValueError("Route records must match route_ids exactly")
        numbers = [i for i in mapped.values() if i is not None]
        if any(type(i) is not int or i < 1 for i in numbers) or len(set(numbers)) != len(numbers):
            raise ValueError("Expected unique positive topo_order values")
        orders = mapped
    return sids, orders


def insert(package, subarea_id=None, *, area_id=None, apply=False):
    from sqlalchemy import text
    from app.database.session import SessionLocal
    from app.models import Topo, TopoImage, TopoRoute, TopoSubarea, TopoElement, ElementRoute

    data, photo, svg, elements = package
    tid = data["topo_id"]
    image = data["assets"]["image"]
    coords = data["coordinate_system"]
    area_id, subarea_id = resolve_location(data, area_id=area_id, subarea_id=subarea_id)
    sids, orders = associations(data, subarea_id)
    if apply and area_id is None and not sids:
        raise ValueError("Supply a verified area_id or subarea_id")
    with SessionLocal() as session:
        if session.scalar(text("SELECT current_database()")) != "topo_db":
            raise ValueError("Expected topo_db")
        if session.get(Topo, tid) is not None:
            raise ValueError(f"Topo {tid} already exists. This script only creates new topos.")
        topo = Topo(topo_id=tid, area_id=area_id, name=data["name"], view_box=coords["view_box"],
                    source_svg=svg, source_svg_hash=data["assets"]["overlay"]["sha256"])
        topo.image = TopoImage(image_data=photo, mime_type=image["mime_type"],
                               width_px=image["width_px"],
                               height_px=image["height_px"], sha256=image["sha256"],
                               image_pixel_to_svg_matrix=list(map(float, coords["image_pixel_to_svg_matrix"])))
        topo.subareas = [TopoSubarea(subarea_id=i) for i in sids]
        topo.routes = [TopoRoute(route_id=rid, topo_order=order) for rid, order in orders.items()]
        session.add(topo)
        session.flush()  # Register the routes before linking elements.
        for z, item in elements:
            eid = item["element_id"]
            element = TopoElement(element_id=eid, element_type=item["element_type"],
                                  label=item["label"], z_index=z,
                                  geometry={"svg_element_id": eid, "drawing_model": item.get("drawing_model")})
            topo.elements.append(element)
            for rid in item["route_ids"]:
                element.route_links.append(ElementRoute(route_id=rid))
        session.flush()
        # Reload from PostgreSQL, including the deferred BYTEA column.
        session.expunge_all()
        saved = session.get(Topo, tid)
        if saved.area_id != area_id:
            raise ValueError("Area round trip failed")
        if saved.image.image_data != photo or saved.source_svg != svg:
            raise ValueError("File round trip failed")
        if {r.route_id: r.topo_order for r in saved.routes} != orders:
            raise ValueError("Route round trip failed")
        if {s.subarea_id for s in saved.subareas} != set(sids):
            raise ValueError("Subarea round trip failed")
        actual = {e.element_id: sorted(link.route_id for link in e.route_links)
                  for e in saved.elements}
        expected = {e["element_id"]: sorted(e["route_ids"]) for _, e in elements}
        if actual != expected:
            raise ValueError("Element links differ")
        if apply:
            session.commit()
            print("Committed topo", tid)
        else:
            session.rollback()
            if session.get(Topo, tid) is not None:
                raise ValueError("Topo still present after rollback")
            print("Round trip verified. Rolled back topo", tid)


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("folder", type=Path)

    parser.add_argument("--area-id", type=int, help="Guide area ID, including areas without subareas")
    parser.add_argument("--subarea-id", type=int)

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument("--trial", action="store_true", help="Write, read back and roll back")

    mode.add_argument("--apply", action="store_true", help="Commit a new topo")

    parser.add_argument("--reviewed", action="store_true", help="Acknowledge export issues")

    args = parser.parse_args()

    folder = TOPO_SOURCE_DIR / args.folder
    if not folder.is_dir():
        parser.error(f"Topo folder does not exist: {folder}")

    package = prepare(folder)

    data, photo, _, elements = package

    try:
        if args.trial or args.apply:
            from app.services.route_resolver import enrich
            enrich(data)
        aid, sid = resolve_location(data, area_id=args.area_id, subarea_id=args.subarea_id)
        sids, _ = associations(data, sid)
    except ValueError as exc:
        parser.error(str(exc))

    print(f"Topo {data['topo_id']} | {data['name']} | area {aid} | subareas {sids}")

    print("Photo bytes", len(photo), "| routes", data["route_ids"])

    print("Drawable elements", len(elements), "| route links", sum(len(e["route_ids"]) for _, e in elements))

    issues = data["validation"]["issues"]

    for issue in issues:
        print("REVIEW", issue["code"], issue.get("element_id"), issue["message"])

    if not (args.trial or args.apply):
        print("Preview only. No database calls.")
        return

    if args.apply and aid is None and not sids:
        parser.error("Supply --area-id or --subarea-id from Lolo")

    if args.apply and issues and not args.reviewed:
        parser.error("Review the listed issues before adding --reviewed")

    insert(package, sid, area_id=aid, apply=args.apply)


if __name__ == "__main__":
    main()
