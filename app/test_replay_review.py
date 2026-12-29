"""Offline checks of the archive boundary, camera math and local preview. No ACR files."""

import hashlib
import json
import math
import struct
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import replay_review as review
from replay_native import SENSOR_WIDTH_MM, TARGET_HEIGHT
from replay_scene import PreviewScene, _dressing, _instances
from replay_scenery import read_instances
from replay_sites import scout, suggest
from scene import fingerprint


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packet(data):
    offset = struct.unpack_from("<I", data)[0] + 4
    return json.loads(data[4:offset]), np.frombuffer(data, "<f4", offset=offset)


class TestArchive(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.object(review.workflow, "DATA", self.root))
        self.addCleanup(review._open.cache_clear)
        self.identity = "c" * 32
        self.stage = "lidar-0123456789ab"
        self.stem = "pakchunk99-ContourPaintLidar0123456789ab_100_P"
        self.folder = self.root / "builds" / (self.stage + "-" + self.identity)
        self.folder.mkdir(parents=True)
        self.paint = self.folder / (self.stem + ".ucas")
        self.paint.write_bytes(b"painting")
        (self.folder / (self.stem + ".utoc")).write_bytes(b"index")
        roles = {self.stem: "paint"}
        self.audit = {
            "stage": self.stage,
            "game_build": 1234,
            "revision": "survey",
            "level": "Example",
            "new_stage": True,
            "replay_cameras": {"cameras": 2},
            "project_sha256": "painting-hash",
            "file_hashes": {self.stem + ".utoc": digest(b"index"), self.stem + ".ucas": digest(b"painting")},
            "container_chunks": {
                self.stem: {"acr/Content/Levels/Example/_Generated_/room.umap": digest(b"room")}
            },
            "container_roles": roles,
        }
        self.plan = {
            "kind": "contour-lidar-stage/1",
            "build": 1234,
            "stage": self.stage,
            "level": "Example",
            "source": str(self.folder),
            "project_revision": "survey",
            "painting_revision": "painting-hash",
            "container_roles": roles,
        }
        self.row = {
            "id": self.identity,
            "stage": self.stage,
            "revision": "painting-hash",
            "draft_name": "Tour",
            "folder": str(self.folder),
            "plan": self.plan,
            "status": "ready",
        }
        self.enterContext(patch.object(review.workflow, "status", return_value=self.row))
        self.reader = self.enterContext(patch("stagegen.extract.iostore.Container"))
        self.reader.return_value.read.return_value = b"room"
        self.factory = self.enterContext(patch.object(review, "Snapshot"))
        self.prepare()

    def prepare(self):
        raw = json.dumps(self.audit).encode()
        (self.folder / "audit.json").write_bytes(raw)
        self.plan.pop("plan_id", None)
        self.plan["audit_sha256"] = digest(raw)
        self.plan["plan_id"] = fingerprint(self.plan)[:16]
        (self.folder / "install-plan.json").write_bytes(json.dumps(self.plan).encode())

    def open(self):
        return review._source(self.identity)

    def test_exact_plan_and_archive_are_cached_but_not_trusted_after_replacement(self):
        self.assertIs(self.open(), self.open())
        self.factory.assert_called_once()
        read = self.factory.call_args.args[1]
        self.assertEqual(read("room"), b"room")
        self.reader.return_value.read.return_value = b"another chunk"
        with self.assertRaises(ValueError):
            read("room")
        self.paint.write_bytes(b"wrong painting")
        with self.assertRaises(ValueError):
            self.open()

    def test_workflow_status_and_identity_checked_on_every_read(self):
        self.row["status"] = "installed"
        self.open()
        for changes in (
            {"id": "b" * 32},
            {"stage": "lidar-000000000000"},
            {"status": "installing"},
            {"status": "error"},
            {"revision": "other"},
            {"base_content": "pinned"},
            {"target_stage": "aliased"},
            {"camber": {"edited": True}},
            {"folder": str(self.root)},
        ):
            with self.subTest(changes=changes), patch.dict(self.row, changes), self.assertRaises(ValueError):
                self.open()
        self.factory.assert_called_once()

    def test_rejects_changed_plan_audit_or_game_build(self):
        (self.folder / "audit.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.open()
        self.prepare()
        (self.folder / "install-plan.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.open()
        self.plan["build"] += 1
        self.prepare()
        with self.assertRaises(ValueError):
            self.open()
        self.reader.assert_not_called()

    def test_rejects_unrelated_or_redirected_build(self):
        self.plan["source"] = str(self.root)
        self.prepare()
        with self.assertRaises(ValueError):
            self.open()
        self.plan["source"] = str(self.folder)
        self.prepare()
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaises(ValueError):
            self.open()
        with (
            patch.dict(self.row, {"build_workspace": str(self.folder)}),
            patch("stage_management.registry", return_value={"stages": {}}),
            self.assertRaises(ValueError),
        ):
            self.open()
        self.reader.assert_not_called()

    def test_reverse_or_unavailable_layout_has_no_preview(self):
        for data in (
            {"reverse": True},
            {"new_stage": False},
            {"replay_cameras": {}},
            {"test_window": [2, 7]},
        ):
            with self.subTest(keys=data.keys()), patch.dict(self.audit, data):
                self.prepare()
                with self.assertRaisesRegex(ValueError, "Forward"):
                    self.open()
        self.reader.assert_not_called()

    def test_matching_plan_required_for_both_packets(self):
        self.factory.return_value.info = {"plan_id": self.plan["plan_id"]}
        query = {"id": [self.identity], "plan": [self.plan["plan_id"]], "shot": ["1"]}
        for endpoint in ("replay-line", "replay-scene"):
            with self.assertRaises(ValueError):
                review.packet_for(endpoint, dict(query, plan=["stale"]))
        self.factory.return_value.line.assert_not_called()
        self.factory.return_value.for_shot.assert_not_called()
        review.packet_for("replay-line", query)
        review.packet_for("replay-scene", query)
        self.factory.return_value.for_shot.assert_called_once_with(1)


class TestCamera(TestCase):
    def setUp(self):
        self.path = np.array([[0.0, 0.0, 0.0], [120.0, 0.0, 0.0], [120.0, 120.0, 0.0]])
        self.distance = np.array([0.0, 120.0, 240.0])
        self.layout = [
            {
                "eye_m": eye,
                "keys_m": [x + shift for x in (0, 30, 60, 90, 120)],
                "lens_mm": [90, 40, 12, 30, 75],
            }
            for shift, eye in [(0, [60.0, -5.0, 3.0]), (120, [130.0, 60.0, 3.0])]
        ]
        self.shots = review._shots(self.layout, {}, self.path, self.distance)

    def frame(self, d):
        return review.frame(self.shots, self.path, self.distance, d)

    def test_five_zoom_keys_and_cut_ownership(self):
        self.assertEqual(self.frame(0)["lens_mm"], 90)
        self.assertEqual(self.frame(30)["lens_mm"], 40)
        self.assertAlmostEqual(self.frame(75)["lens_mm"], 21)
        self.assertAlmostEqual(self.frame(119.999999)["lens_mm"], 75, places=4)
        self.assertEqual(self.frame(120)["shot"], 2)
        self.assertEqual(self.frame(120)["lens_mm"], 90)
        self.assertEqual(self.frame(240)["lens_mm"], 75)
        mid = self.frame(60)
        self.assertEqual(mid["target_m"], [60.0, 0.0, TARGET_HEIGHT])
        self.assertAlmostEqual(mid["yaw_deg"], 90.0)
        self.assertAlmostEqual(mid["pitch_deg"], math.degrees(math.atan2(TARGET_HEIGHT - 3, 5)))
        self.assertAlmostEqual(mid["horizontal_fov_deg"], 2 * math.degrees(math.atan(SENSOR_WIDTH_MM / 24)))

    def test_nonfinite_and_off_road_queries_cannot_wrap(self):
        for d in (-1, 240.001, math.inf, math.nan, True, False, "15", None):
            with self.subTest(at=d), self.assertRaises(ValueError):
                self.frame(d)
        with self.assertRaises(ValueError):
            review.review("", check_sites="true")

    def test_signed_turn_and_unmeasured_or_retained_layout(self):
        right = review._features(self.path, self.distance, 20, 210)
        left = review._features(self.path * [1, -1, 1], self.distance, 20, 210)
        self.assertEqual(right["turn_deg"], 90)
        self.assertEqual(left["turn_deg"], -90)
        self.assertEqual(right["sweep_deg"], left["sweep_deg"])
        self.assertNotIn("events", self.shots[0])
        saved = [dict(shot, offset_m=4, events=88) for shot in self.layout]

        def retained():
            return review._shots(self.layout, {"retained": True, "shots": saved}, self.path, self.distance)

        for s in retained():
            self.assertNotIn("events", s)
            self.assertEqual(s["offset_m"], 4)
        saved[0]["lens_mm"] = [100] * 5
        with self.assertRaises(ValueError):
            retained()

    def test_snapshot_reads_spline_not_an_unsaved_painting(self):
        audit = {
            "native_world": {"origin_ue_m": [1000, 2000, 10]},
            "stage": "local",
            "revision": "ground",
            "game_build": 123,
            "project_sha256": "frozen",
            "replay_cameras": {"cameras": 2, "spline_length_m": 240, "version": 4},
            "sector_stations_m": [30, 100, 200],
            "horizon": {"preset": "forest_360"},
        }
        with (
            patch("stagegen.extract.zen.Package"),
            patch("replay_native.camera_track", return_value=self.layout),
            patch("stagegen.extract.splines.read_spline_curve"),
            patch(
                "stagegen.extract.splines.sample_spline", return_value=100 * (self.path + [1000, 2000, 10])
            ),
        ):
            snap = review.Snapshot(audit, lambda k: b"payload", "id", "Name", "token")
        info, line = packet(snap.line())
        self.assertEqual(info["coverage"]["state"], "unmeasured")
        self.assertTrue(info["approximate_timing"])
        self.assertEqual(info["timing_m"], [30, 200])
        np.testing.assert_array_equal(line.reshape(-1, 4), np.column_stack((self.distance, self.path)))
        self.assertEqual(info["surface"]["far_away"]["preset"], "forest_360")
        for n in (-1, 0, 3, True, 1.5):
            with self.assertRaises(ValueError):
                snap.for_shot(n)
        with patch.object(review, "_source", return_value=snap):
            self.assertEqual(review.review("id", at_m=120, check_sites=True)["frame"]["shot"], 2)
            self.assertNotIn("frame", snap.info)


class TestScenery(TestCase):
    def test_hidden_slots_in_an_incremental_painting(self):
        from native_foliage import ROOT

        slots = np.tile(np.eye(4), (4, 1, 1))
        slots[[1, 3], :3, :3] = 0
        slots[:, 3, :3] = np.array([[100, 0, 0], [200, 0, 0], [400, 50, 100], [800, 0, 0]]) - ROOT
        rows = [
            {
                "copy_id": "one",
                "component": "HierarchicalInstancedStaticMeshComponent",
                "mesh": "tree",
                "instances": 2,
            }
        ]
        with (
            patch("stagegen.extract.zen.Package") as package,
            patch("native_foliage.find_instances", return_value=(0, 4)),
        ):
            package.return_value.export_bytes.return_value = slots.astype("<f8").tobytes()
            args = (rows, lambda _: b"payload", np.zeros(3))
            p, m, ids, names, _ = read_instances(*args, incremental=True)
            np.testing.assert_allclose(p, [[1, 0, 0], [4, 0.5, 1]])
            self.assertEqual(names, ("tree",))
            self.assertEqual(ids.tolist(), [0, 0])
            np.testing.assert_array_equal(m, slots[[0, 2], :3, :3])
            with self.assertRaises(ValueError):
                read_instances(*args)
            rows[0]["instances"] = 3
            with self.assertRaises(ValueError):
                read_instances(*args, incremental=True)

    def test_model_axes_distance_and_edge_of_a_long_shot(self):
        p = np.array([[100.0, 0.0, 9.0], [5.0, -2.0, 5.0], [190.0, 12.0, 4.0], [250.0, 0.0, 0.0]])
        m = np.tile(np.diag([2.0, 1.0, 0.7]), (4, 1, 1))
        transforms = _instances(p, m)
        np.testing.assert_allclose(transforms[:, 4:13] * transforms[:, 3:4], m.reshape(-1, 9))
        self.assertTrue(np.all(transforms[:, 13] == 0))
        fixture = PreviewScene.__new__(PreviewScene)
        fixture.token = "frozen"
        fixture.parts = [("example", "Grass", transforms)]
        fixture.lines = []
        fixture.dressing = None
        metadata, data = packet(
            fixture.packet(
                {"eye_m": [0.0, 0.0, 0.0], "start_m": 0.0, "pass_m": 70.0, "end_m": 240.0, "number": 3}
            )
        )
        self.assertEqual(metadata["parts"][0]["count"], 3)
        self.assertEqual(metadata["plan_id"], "frozen")
        self.assertEqual(metadata["shot"], 3)
        self.assertEqual(data.reshape(-1, 14)[:, 0].tolist(), [5.0, 100.0, 190.0])
        with self.assertRaises(ValueError):
            _instances(p, m * 0)

    def test_people_and_tape_are_cropped_together(self):
        rows = np.array([[10.0, 0.0, 3.0], [390.0, 0.0, 2.0]])
        group = {k: rows for k in ("people", "marshals", "runners", "signs")}
        group["tape"] = np.stack([rows[::-1], rows + 400])
        cut = _dressing(group, np.array([0.0, 0.0]), 360.0)
        self.assertEqual(cut["people"], [[10.0, 0.0, 3.0]])
        self.assertEqual(cut["tape"], [rows[::-1].tolist()])
        self.assertIsNone(_dressing(None, np.zeros(2), 100.0))

    def test_site_framing_rejects_points_behind_the_camera_and_tiny_fields(self):
        shot = {
            "eye_m": [0.0, 0.0, 1.0],
            "start_m": 0.0,
            "end_m": 100.0,
            "keys_m": [0, 25, 50, 75, 100],
            "lens_mm": [24] * 5,
        }
        path = np.array([[1.0, 0.0, 0.0], [101.0, 0.0, 0.0]])

        def cue(kind, x, y, n=1, visible=None):
            points = np.tile([x, y, 1.0], (n, 1))
            return suggest(shot, points, kind, path, [0, 100], 24.0, 1.0, visible)

        self.assertIsNone(cue("farm", -20.0, 0.0))
        self.assertIsNone(cue("farm", 90.0, 50.0))
        self.assertIsNone(cue("field", 35.0, 8.0, 9))
        self.assertIsNone(cue("field", 35.0, 8.0, 10, lambda e, p: np.zeros(len(p), dtype=bool)))
        self.assertEqual(cue("field", 35.0, 8.0, 14)["side"], "right")
        self.assertEqual(cue("cabin", 45.0, -10.0)["side"], "left")
        self.assertIsNone(cue("power", 32.0, 8.0, 1, lambda e, p: np.ones(len(p), bool)))

    def test_scout_needs_the_matching_survey(self):
        snap = SimpleNamespace(info={"revision": "first", "stage": "sample"}, shots=[], sites={"test": None})
        with (
            patch("project.track", return_value=SimpleNamespace(revision="second")),
            self.assertRaisesRegex(ValueError, "survey"),
        ):
            scout(snap)
