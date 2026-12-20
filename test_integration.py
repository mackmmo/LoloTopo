"""Run from LoloTopo with python test_integration.py. No S3 requests."""
import secrets
import unittest

from sqlalchemy import delete, select, text, inspect

from app.database.session import SessionLocal
from app.models import Topo, TopoImage, TopoRoute, TopoSubarea, TopoElement, ElementRoute


class TopoIntegrationTest(unittest.TestCase):
    def test_shared_segment(self):
        # Use a fresh positive int4 ID, independent of real topo folder numbers.
        tid = 1_000_000_000 + secrets.randbelow(1_000_000_000)
        with SessionLocal() as session:
            try:
                self.assertEqual(session.scalar(text("SELECT current_database()")), "topo_db")
                self.assertIsNone(session.get(Topo, tid))

                # 1. Create the parent and both route memberships first.
                topo = Topo(topo_id=tid, name="Integration test", view_box=[0, 0, 800, 600])
                topo.image = TopoImage(
                    image_data=b"\x00test\xff",
                    mime_type="image/jpeg",
                    width_px=800,
                    height_px=600,
                    image_pixel_to_svg_matrix=[1, 0, 0, 1, 0, 0]
)
                topo.subareas.append(TopoSubarea(subarea_id=1))
                topo.routes = [
                    TopoRoute(route_id=52, topo_order=1),
                    TopoRoute(route_id=63, topo_order=2),
                ]
                session.add(topo)
                session.flush()

                # 2. Synthetic geometry. One shared line and two distinct branches.
                for key, path, routes in [
                    ("shared", "M 400 550 L 400 300", [52, 63]),
                    ("left", "M 400 300 L 250 50", [52]),
                    ("right", "M 400 300 L 550 50", [63]),
                ]:
                    element = TopoElement(
                        element_id=key, element_type="topo_line",
                        geometry={"tag": "path", "d": path},
                    )
                    topo.elements.append(element)
                    for rid in routes:
                        element.route_links.append(ElementRoute(route_id=rid))
                session.flush()

                # 3. Clear the identity map so reads must come from PostgreSQL.
                session.expunge_all()
                loaded = session.get(Topo, tid)
                self.assertIsNotNone(loaded)
                self.assertEqual(loaded.image.image_data, b"\x00test\xff")
                self.assertEqual([s.subarea_id for s in loaded.subareas], [1])
                self.assertEqual(len(loaded.elements), 3)
                shared = session.get(TopoElement, (tid, "shared"))
                self.assertEqual(shared.geometry["d"], "M 400 550 L 400 300")
                self.assertEqual({link.topo_route.route_id for link in shared.route_links}, {52, 63})

                for rid, branch in [(52, "left"), (63, "right")]:
                    route = session.get(TopoRoute, (tid, rid))
                    self.assertEqual(
                        {link.element.element_id for link in route.element_links},
                        {"shared", branch},
                    )

                # 4. Direct SQL DELETE exercises PostgreSQL cascades. Undo just
                # this deletion with a savepoint before testing the outer rollback.
                session.expunge_all()
                savepoint = session.begin_nested()
                session.execute(delete(Topo).where(Topo.topo_id == tid))
                for model in (Topo, TopoImage, TopoSubarea, TopoRoute, TopoElement, ElementRoute):
                    query = select(model.topo_id).where(model.topo_id == tid).limit(1)
                    self.assertIsNone(session.scalar(query), model.__name__)
                savepoint.rollback()
                self.assertIsNotNone(session.get(Topo, tid))
            finally:
                session.rollback()

        # 5. A new session should find no test topo.
        with SessionLocal() as check:
            self.assertIsNone(check.get(Topo, tid))


if __name__ == "__main__":
    unittest.main(verbosity=2)
