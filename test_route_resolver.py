"""No credentials or database required."""
from contextlib import contextmanager
import os
import unittest
from unittest.mock import MagicMock, patch

from app.services.route_resolver import enrich, resolve_routes


def row(rid, order, area=113, sid=None, parent=None):
    return dict(route_id=rid, area_id=area, subarea_id=sid, parent_area=parent,
                crag_order=order, name="Example", grade=None)


def lookup(*rows):
    @contextmanager
    def connect():
        conn = MagicMock()
        conn.execute.return_value.mappings.return_value.all.return_value = rows
        yield conn
    return lambda ids: resolve_routes(ids, connection=connect)


class ResolverTest(unittest.TestCase):
    def test_bamma_order(self):
        data = {"route_ids": [166, 167]}
        enrich(data, lookup(row(166, 4), row(167, 3)))
        self.assertEqual(data["area_id"], 113)
        self.assertEqual(data["subarea_ids"], [])
        self.assertIsNone(data["subarea_id"])
        self.assertEqual(data["routes"], [{"route_id": 167, "topo_order": 1},
                                          {"route_id": 166, "topo_order": 2}])

    def test_multiple_subareas(self):
        data = {"route_ids": [1, 2]}
        enrich(data, lookup(row(1, 1, 9, 10, 9), row(2, 2, 9, 11, 9)))
        self.assertEqual(data["subarea_ids"], [10, 11])
        self.assertIsNone(data["subarea_id"])

    def test_block_ambiguous_geography(self):
        for rows in [(row(1, 1),), (row(1, 1), row(2, 2, 9)),
                     (row(1, 1), row(2, 2, 113, 7, 113)),
                     (row(1, 1), row(2, 2, 113, 7, 9))]:
            with self.assertRaises(ValueError):
                lookup(*rows)([1, 2])

    def test_order_is_never_guessed(self):
        for order in (None, 1):
            data = {"route_ids": [1, 2], "validation": {"issues": []}}
            enrich(data, lookup(row(1, 1), row(2, order)))
            self.assertTrue(all(r["topo_order"] is None for r in data["routes"]))
            self.assertEqual(data["validation"]["issues"][0]["code"], "route_order")

    def test_manual_conflict(self):
        with self.assertRaises(ValueError):
            enrich({"route_ids": [1], "area_id": 500}, lookup(row(1, 1)))

    @patch.dict(os.environ, LOLO_RESOLVER_ENABLED="false")
    @patch("app.services.route_resolver.resolve_routes")
    def test_offline(self, resolve):
        data = {"route_ids": [1]}
        enrich(data)
        resolve.assert_not_called()
        self.assertEqual(data, {"route_ids": [1]})


if __name__ == "__main__":
    unittest.main()
