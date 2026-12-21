"""Build one LoloTopo package from a trusted draw.io SVG and a photo."""
import argparse
import base64
import hashlib
import json
import re
import zlib
from pathlib import Path
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from PIL import Image

SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
ET.register_namespace("xhtml", "http://www.w3.org/1999/xhtml")


def model_nodes(root):
    if not root.get("content"):
        raise ValueError("Re-export with Include a copy of my diagram enabled")
    model = ET.fromstring(root.attrib["content"])
    if model.tag == "mxfile":
        pages = model.findall("diagram")
        if len(pages) != 1:
            raise ValueError("Export a single page")
        model = pages[0].find("mxGraphModel")
        if model is None:
            compressed = base64.b64decode(pages[0].text or "")
            model = ET.fromstring(unquote(zlib.decompress(compressed, -15).decode()))
    if model.tag != "mxGraphModel" or model.find("root") is None:
        raise ValueError("Expected a draw.io mxGraphModel")
    nodes = []
    for node in model.find("root"):
        cell = node if node.tag == "mxCell" else node.find("mxCell")
        if cell is None or cell.find("mxGeometry") is None:
            continue
        kind = node.get("element_type", "")
        if not re.fullmatch("[a-z][a-z0-9_]*", kind) or kind == "image":
            raise ValueError(f"Check element_type on cell {node.get('id')}. Export only tagged overlay shapes.")
        nodes.append((node, cell))
    return nodes


def pair_groups(root, nodes, allow_order):
    groups = []
    for g in root.iter(SVG + "g"):
        if not g.get("data-cell-id") or not len(g):
            continue
        nested = any(c is not g and c.get("data-cell-id") for c in g.iter())
        if not nested:
            groups.append(g)
    keyed = {g.get("data-cell-id"): g for g in groups}
    ids = [n.get("id") for n, _ in nodes]
    if not nodes or len(nodes) != len(groups) or len(groups) != len(keyed) or len(set(ids)) != len(ids):
        raise ValueError(f"{len(nodes)} model cells and {len(groups)} drawn groups. Check for missing IDs, empty lines or nested shapes.")
    if set(ids) == set(keyed):
        return [keyed[i] for i in ids], False
    if not allow_order:
        raise ValueError("Model and SVG IDs differ. Review the stacking order before retrying with --match-by-order")
    return groups, True


def frame_bounds(root, group):
    rects = list(group.iter(SVG + "rect"))
    if len(rects) != 1:
        raise ValueError("Use a plain rectangle for the frame")
    rect = rects[0]
    x, y = float(rect.get("x", 0)), float(rect.get("y", 0))
    parents = {child: parent for parent in root.iter() for child in parent}
    current = rect
    while current is not None:
        transform = current.get("transform", "").strip()
        if transform:
            match = re.fullmatch(r"translate\(([^()]+)\)", transform)
            if not match:
                raise ValueError("Frame supports translation only. Export at 100% without rotation.")
            offsets = [float(v) for v in match[1].replace(",", " ").split()]
            x += offsets[0]
            y += offsets[1] if len(offsets) == 2 else 0
        current = parents.get(current)
    return x, y, float(rect.attrib["width"]), float(rect.attrib["height"])


def build(args):
    dest = args.output
    suffix = re.search(r"_(\d+)$", dest.name)
    if not suffix or int(suffix[1]) < 1 or not args.name.strip():
        raise ValueError("Use a name and an output folder ending in a positive ID, e.g. split_rock_9001")
    tid = int(suffix[1])
    area_id = getattr(args, "area_id", None)
    if area_id is not None and not 1 <= area_id <= 2147483647:
        raise ValueError("Use a positive area ID within the PostgreSQL integer range")
    if args.subarea_id is not None and args.subarea_id <= 0:
        raise ValueError("Use a positive subarea ID")
    if dest.exists():
        raise ValueError(f"Choose a new output folder. Already exists: {dest}")
    with Image.open(args.photo) as image:
        image.load()
        if image.format not in ("JPEG", "PNG") or image.getexif().get(274, 1) != 1:
            raise ValueError("Use an upright JPEG or PNG with orientation baked into the pixels")
        w, h = image.size
        mime = image.get_format_mimetype()
        filename = "image.png" if image.format == "PNG" else "image.jpg"
    root = ET.parse(args.svg).getroot()
    view = [float(v) for v in root.attrib["viewBox"].replace(",", " ").split()]
    if len(view) != 4 or min(view[2:]) <= 0:
        raise ValueError("Invalid SVG viewBox")
    nodes = model_nodes(root)
    groups, ordered = pair_groups(root, nodes, args.match_by_order)
    issues = [dict(code="alignment", message="Check frame registration against the original photograph.")]
    if ordered:
        issues.append(dict(code="order_match", message="IDs differ. Verify every rendered shape against its assigned route."))
    elements, frames, routes = [], [], set()
    for (node, cell), g in zip(nodes, groups):
        kind = node.attrib["element_type"]
        gid = g.attrib["data-cell-id"]
        eid = f"topo_{tid}:{gid}"
        if kind == "frame":
            frames.append(frame_bounds(root, g))
            g.set("display", "none")
            continue
        value = node.get("route_id", "").strip()
        ids = json.loads(value) if value else []
        if type(ids) is int:
            ids = [ids]
        if not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids):
            raise ValueError(f"Invalid route_id on {gid}. Use 101 or [101, 102]")
        if not ids and kind in ("topo_line", "number_box", "pitch_break"):
            raise ValueError(f"Missing route_id on {kind} {gid}")
        ids = sorted(set(ids))
        routes.update(ids)
        g.set("data-element-id", eid)
        g.set("data-element-type", kind)
        g.set("data-route-ids", json.dumps(ids))
        elements.append(dict(topo_id=tid, element_id=eid, element_type=kind, route_ids=ids,
                             label=node.get("label") or None, rendered=True,
                             drawing_model=dict(cell_attributes=cell.attrib,
                                                geometry_xml=ET.tostring(cell.find("mxGeometry"), encoding="unicode"),
                                                coordinate_space="original_diagrams_net_canvas")))
        print(gid, kind, ids)
    if len(frames) != 1 or not elements:
        raise ValueError("Export one frame and at least one drawable element")
    x, y, fw, fh = frames[0]
    if min(fw, fh) <= 0 or abs(fw * h / (fh * w) - 1) > .005:
        raise ValueError("Frame aspect ratio differs from photo. Check crop and orientation.")
    root.attrib.pop("content", None)
    root.set("style", root.get("style", "") + ";background:transparent;background-color:transparent;")
    for rect in root.findall(SVG + "rect"):
        if rect.get("width") == rect.get("height") == "100%":
            root.remove(rect)
    for img in root.iter(SVG + "image"):
        if float(img.get("width", fw)) >= fw * .9 and float(img.get("height", fh)) >= fh * .9:
            raise ValueError("Remove the background photograph from the export copy")
    svg = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    photo = args.photo.read_bytes()
    data = dict(topo_id=tid, name=args.name, area_id=area_id, subarea_id=args.subarea_id, route_ids=sorted(routes),
                assets=dict(image=dict(topo_id=tid, file=filename, width_px=w, height_px=h,
                                       mime_type=mime, sha256=hashlib.sha256(photo).hexdigest()),
                            overlay=dict(topo_id=tid, file="overlay.svg", sha256=hashlib.sha256(svg).hexdigest())),
                coordinate_system=dict(view_box=view, image_pixel_to_svg_matrix=[fw/w, 0, 0, fh/h, x, y]),
                elements=elements, validation=dict(issues=issues))
    from app.services.route_resolver import enrich
    enrich(data)
    dest.mkdir(parents=True, exist_ok=False)
    (dest/filename).write_bytes(photo)
    (dest/"overlay.svg").write_bytes(svg)
    (dest/"topo.json").write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(f"Created {dest} with {len(elements)} elements. Review alignment and route assignments.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("svg", type=Path)
    cli.add_argument("photo", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--name", required=True)
    cli.add_argument("--area-id", type=int)
    cli.add_argument("--subarea-id", type=int)
    cli.add_argument("--match-by-order", action="store_true", help="Allow ordered pairing when draw.io renumbers cells")
    try:
        build(cli.parse_args())
    except (ValueError, OSError, ET.ParseError, KeyError, zlib.error) as exc:
        cli.error(str(exc))
