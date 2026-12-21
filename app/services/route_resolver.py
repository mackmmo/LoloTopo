"""Resolve external route IDs into one topo location and local route order."""
from sqlalchemy import text

from app.database.lolo_connection import guide_connection, resolver_enabled


LOOKUP = text("""
    SELECT r.route_id, r.name, r.grade, r.crag_order, r.subarea_id,
           r.area_id AS direct_area, s.area_id AS parent_area, a.area_id
    FROM public.route AS r
    LEFT JOIN public.subarea AS s ON s.subarea_id = r.subarea_id
    LEFT JOIN public.area AS a ON a.area_id = coalesce(r.area_id, s.area_id)
    WHERE r.route_id = ANY(CAST(:ids AS integer[]))
""")


def resolve_routes(route_ids, *, connection=guide_connection):
    """Return guide metadata without modifying any files or database rows."""
    if not route_ids or any(type(i) is not int or not 1 <= i <= 2147483647 for i in route_ids):
        raise ValueError("Supply positive integer route IDs")
    ids = sorted(set(route_ids))
    with connection() as conn:
        rows = conn.execute(LOOKUP, {"ids": ids}).mappings().all()
    missing = set(ids) - {r["route_id"] for r in rows}
    if missing:
        raise ValueError(f"Unknown route IDs: {sorted(missing)}")
    for r in rows:
        if r["area_id"] is None or (r["subarea_id"] is not None and r["parent_area"] != r["area_id"]):
            raise ValueError(f"Missing or conflicting area for route {r['route_id']}")
    areas = {r["area_id"] for r in rows}
    if len(areas) != 1:
        raise ValueError(f"Routes span multiple areas: {sorted(areas)}")
    subareas = sorted({r["subarea_id"] for r in rows if r["subarea_id"] is not None})
    if subareas and any(r["subarea_id"] is None for r in rows):
        raise ValueError("Mixed area-only and subarea routes. Review assignments.")
    orders = [r["crag_order"] for r in rows]
    ambiguous = None in orders or len(set(orders)) != len(rows)
    ordered = sorted(rows, key=lambda r: r["route_id"] if ambiguous else r["crag_order"])
    routes = [dict(route_id=r["route_id"], name=r["name"], grade=r["grade"],
                   crag_order=r["crag_order"], topo_order=None if ambiguous else n)
              for n, r in enumerate(ordered, 1)]
    return dict(area_id=areas.pop(), subarea_ids=subareas, routes=routes)


def enrich(data, resolver=None):
    """Merge verified IDs into an in-memory manifest. Keep existing manual assignments."""
    if resolver is None:
        if not resolver_enabled():
            return
        resolver = resolve_routes
    if not data["route_ids"]:
        if data.get("area_id") is None and data.get("subarea_id") is None:
            raise ValueError("No routes to resolve. Supply an area or subarea manually.")
        return
    result = resolver(data["route_ids"])
    sids = result["subarea_ids"]
    if data.get("area_id") not in (None, result["area_id"]):
        raise ValueError("Manifest area_id conflicts with Lolo")
    if data.get("subarea_id") is not None and sids != [data["subarea_id"]]:
        raise ValueError("Manifest subarea_id conflicts with Lolo")
    if "subarea_ids" in data and data["subarea_ids"] != sids:
        raise ValueError("Manifest subarea_ids conflict with Lolo")
    data["area_id"] = result["area_id"]
    data["subarea_ids"] = sids
    data["subarea_id"] = sids[0] if len(sids) == 1 else None
    data["routes"] = [dict(route_id=r["route_id"], topo_order=r["topo_order"])
                      for r in result["routes"]]
    if any(r["topo_order"] is None for r in data["routes"]):
        issues = data["validation"]["issues"]
        if not any(i["code"] == "route_order" for i in issues):
            issues.append(dict(code="route_order", message="Missing or tied crag_order. Local order left unset."))
