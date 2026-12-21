"""Regression tests for lolo batch. No real assets or database required."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from typer.testing import CliRunner
from app.cli import app


class BatchTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, TOPO_SOURCE_DIR=temp.name, LOLO_RESOLVER_ENABLED="false")
        env.start()
        self.addCleanup(env.stop)
        self.runner = CliRunner()

    def run_cli(self, *args):
        return self.runner.invoke(app, ["batch", *args])

    def test_build_and_rerun(self):
        source = self.root / "test_0001"
        source.mkdir()
        (source / "photo.png").touch()
        (source / "export.svg").touch()

        def fake_build(args):
            self.assertTrue(args.match_by_order)
            args.output.mkdir()
            (args.output / "topo.json").write_text("fixture")

        with patch("app.importers.batch.build", side_effect=fake_build) as build, patch("app.importers.batch.prepare"):
            for _ in range(2):
                result = self.run_cli("--build", "--match-by-order", "1")
                self.assertEqual(result.exit_code, 0, result.output)
            build.assert_called_once()
            self.assertIn("EXISTS", result.output)
            self.assertTrue((self.root / "generated/test_0001/topo.json").is_file())

    def test_preview_reports_bad_packages_without_db(self):
        for name in ["test_0001", "another_0001", "no_files_0002"]:
            (self.root / "generated" / name).mkdir(parents=True)
        with patch("app.importers.batch.existing_ids") as db:
            result = self.run_cli()
            db.assert_not_called()
        self.assertEqual(result.exit_code, 1)
        self.assertIn("FAILED 3", result.output)
        self.assertIn("Duplicate topo ID", result.output)

    def test_apply_checks_each_id(self):
        for n in range(1, 6):
            (self.root / "generated" / f"test_{n}").mkdir(parents=True)

        def fixture(folder):
            n = int(folder.name[-1])
            data = {"route_ids": [], "topo_id": n, "subarea_id": None if n == 3 else 42,
                    "validation": {"issues": [{"code": "alignment"}]}}
            return data, b"", "", []

        with patch("app.importers.batch.prepare", side_effect=fixture), patch(
            "app.importers.batch.existing_ids", return_value={1}
        ), patch("app.importers.batch.insert", side_effect=[ValueError("bad record"), None]) as insert:
            result = self.run_cli("--apply", "--reviewed", "3", "--reviewed", "4", "--reviewed", "5")
            self.assertEqual(result.exit_code, 1)
            self.assertEqual([c.args[0][0]["topo_id"] for c in insert.call_args_list], [4, 5])
            for status in ("EXISTS 1", "BLOCKED 2", "FAILED 1", "IMPORTED 1"):
                self.assertIn(status, result.output)

    def test_area_only_batch(self):
        (self.root / "generated" / "bamma_0009").mkdir(parents=True)
        data = {"route_ids": [], "area_id": 113, "subarea_id": None, "validation": {"issues": []}}
        with patch("app.importers.batch.prepare", return_value=(data, b"", "", [])), patch(
            "app.importers.batch.existing_ids", return_value=set()
        ), patch("app.importers.batch.insert") as insert:
            self.assertIn("READY", self.run_cli().output)
            result = self.run_cli("--apply")
            self.assertEqual(result.exit_code, 0, result.output)
            insert.assert_called_once_with((data, b"", "", []), None, area_id=113, apply=True)

    def test_location_validation(self):
        from app.importers.filesystem import resolve_location
        self.assertEqual(resolve_location({}, area_id=113), (113, None))
        self.assertEqual(resolve_location({"subarea_id": 141}), (None, 141))
        self.assertEqual(resolve_location({"area_id": 5}, subarea_id=7), (5, 7))
        for bad in (0, -1, True, "113", 2147483648):
            with self.assertRaises(ValueError):
                resolve_location({"area_id": bad})
        with self.assertRaises(ValueError):
            resolve_location({"area_id": 113}, area_id=114)

    def test_conflicting_options(self):
        self.assertEqual(self.run_cli("--trial", "--apply").exit_code, 2)


if __name__ == "__main__":
    unittest.main()
