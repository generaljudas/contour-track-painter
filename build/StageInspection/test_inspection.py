"""Run with unittest discover from this folder. Lupa enables the Lua fixture."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import compare
import inspect_stage as review
from route import plan, stations


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        points = np.array([[0., 0., 0.], [0., 80., 60.]])
        self.info = dict(level="ContourLidar000000000001", title="<test>", length=80,
                         shots=plan(points, np.array([0., 100.]), [10, 90], 80, ["road"]))

    def test_desert_stations_use_timing_and_repeat_on_the_new_road(self):
        from route import desert_points, repeat_points, review_plan, SWEEP
        distances = np.arange(0., 1201.)
        elevation = np.minimum(0., 990.-distances)
        points = np.column_stack([distances, np.zeros_like(distances), elevation])
        gates = [40., 1120.]
        features = dict(tyre_marks_m=[100., 106., 115., 550.], rock_faces_m=[470.],
                        gravel_banks_m=[[234., 290., -1]], exposed_rocks_m=[578.5])
        picks = desert_points(points, distances, gates, features)
        shots = review_plan(points, distances, gates, picks)
        self.assertEqual(len(shots), 10)
        self.assertEqual(shots[0]["metres"], 55.5)
        self.assertEqual([s["metres"] for s in shots if s["feature"] == "Gravel shoulder"], [204., 204.])
        self.assertIn((421., "driver", "Limestone cut"), picks)
        self.assertIn((533.5, "gravel", "Exposed rock"), picks)
        self.assertEqual([s["view"] for s in shots if s["feature"] == "Ridge"], list(SWEEP))
        self.assertGreater(shots[-1]["metres"], 850.)
        info = dict(stage="example", length=1080., shots=shots)
        shots[0]["pose"][2] = -777.
        repeated = repeat_points(info, "example", gates)
        self.assertEqual(repeated, picks)
        self.assertAlmostEqual(review_plan(points, distances, gates, repeated)[0]["pose"][2], 135.)
        with self.assertRaises(ValueError):
            repeat_points(info, "other", gates)
        with self.assertRaises(ValueError):
            repeat_points(info, "example", [40., 1080.])
        with self.assertRaises(ValueError):
            desert_points(points, distances, gates, {})

    def test_desert_cuts_face_the_rock_and_valley_angles_ignore_grade(self):
        from route import desert_points, plan, repeat_points, review_plan
        d = np.arange(0., 1200.)
        p = np.column_stack([d, d*0., d*.2])
        gates = [40., 1140.]
        horizon = dict(tyre_marks_m=[], rock_faces_m=[], cut_runs_m=[[120., 185., -1],
                       [205., 309., 1], [720., 773., -1]], upper_cut_runs=1)
        shots = review_plan(p, d, gates, desert_points(p, d, gates, horizon))
        self.assertEqual(len(shots), 14)
        oriented = [s for s in shots if s["view"].startswith("cut-")]
        self.assertEqual([s["pose"][3:] for s in oriented], [[-10., 39., 74.], [-10., -39., 74.]])
        self.assertEqual([s["feature"] for s in oriented], ["Rock bank", "Upper slope"])
        valley = plan(p, d, gates, 1500., ["valley-left", "valley-right"])
        self.assertEqual([s["pose"][3:] for s in valley[:2]], [[-7.5, -51., 77.], [-7.5, 51., 77.]])
        info = dict(stage="demo", length=1100., shots=shots+valley+valley+valley[:2])
        self.assertEqual(len(repeat_points(info, "demo", gates)), 24)
        info["shots"].append(shots[0])
        with self.assertRaises(ValueError):
            repeat_points(info, "demo", gates)

    def test_flat_desert_review_fallback_stays_inside_timing(self):
        from route import desert_points
        d = np.arange(140.)
        points = np.column_stack([d, d*0., d*0.])
        rows = desert_points(points, d, [15., 95.], dict(tyre_marks_m=[], rock_faces_m=[]))
        self.assertTrue(all(0. < s < 80. for s, _, _ in rows))
        self.assertEqual(len(rows), 10)
        self.assertEqual(sum(feature == "Road sample" for _, _, feature in rows), 6)

    def test_endpoints_extra_and_views(self):
        self.assertEqual(stations(69.155, 25, [12, 25]), [0, 12, 25, 50, 69.155])
        self.assertEqual(stations(80, 40), [0, 40, 80])
        for bad in (0, -1, float("nan"), 0.001):
            with self.assertRaises(ValueError):
                stations(80, bad)
        with self.assertRaises(ValueError):
            stations(100, 25, [101])

    def test_wet_review_checks_launcher_selection_and_cannot_resume_dry(self):
        wet = dict(self.info, wetness_percent=100)
        review.publish(wet, self.folder)
        with self.assertRaisesRegex(ValueError, "wetness"):
            review.resume(self.info, self.folder)
        review.publish(self.info, self.folder)
        with self.assertRaisesRegex(ValueError, "wetness"):
            review.resume(wet, self.folder)
        game = self.folder / "Quick Drive.exe"
        level = "ContourLidar000000000001"
        config = dict(world=level, stage=level+"FullForward", car=review.CAR, mode="hotlap",
                      build="26756580", start_minute=720, weather="clear", wetness_percent=100, snow_percent=0)
        with patch.object(review.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps(dict(adapter_ready=True, selection=config)).encode()
            review.quick_drive(game, level, "Preview", wetness=100)
            command = run.call_args.args[0]
            self.assertEqual(command[command.index("-Wetness")+1], "100")
            with self.assertRaisesRegex(RuntimeError, "stage selection"):
                review.quick_drive(game, level, "Preview")
            with self.assertRaises(ValueError):
                review.quick_drive(game, level, "Start", wetness=101)

    def test_sweep_shares_one_optical_centre_and_covers_every_bearing(self):
        from route import SWEEP, VIEWS
        points = np.array([[0., 0., 0.], [0., 80., 60.]])
        shots = plan(points, np.array([0., 100.]), [10, 90], 80, SWEEP)
        poses = np.array([s["pose"] for s in shots[:4]])
        np.testing.assert_allclose(poses[:, :3], np.tile([0., 800., 1050.], (4, 1)))
        np.testing.assert_allclose(poses[:, 3], -6.)
        np.testing.assert_allclose(np.diff(np.unwrap(poses[:, 4], period=360)), 90.)
        self.assertTrue(all(VIEWS[s][-1] > 90 for s in SWEEP))

    def test_targeted_review_skips_grid_and_regular_stations(self):
        out = self.folder / "only"
        args = ["inspect_stage.py", "id", "--only", "33", "40", "--views", "driver", "ridge",
                "--step", "20", "--lighting", "--out", str(out)]
        def read(stage, step, views, extra):
            points = np.array([[0., 0., 0.], [0., 100., 0.]])
            shots = plan(points, np.array([0., 100.]), [10, 90], step, views, extra)
            return dict(self.info, shots=shots), self.folder
        with patch("sys.argv", args), patch.object(review, "installed", side_effect=read):
            review.main()
        shots = json.loads((out / "route.json").read_bytes())["shots"]
        self.assertEqual([(s["metres"], s["view"]) for s in shots],
                         [(33, "driver"), (33, "ridge"), (40, "driver"), (40, "ridge")])

    def test_grade_and_units(self):
        shots = self.info["shots"]
        self.assertEqual([s["metres"] for s in shots], [0, 80])
        np.testing.assert_allclose(shots[0]["pose"], [0, 480, 610, 25.869898, 90, 82], atol=1e-5)
        np.testing.assert_allclose(shots[-1]["pose"][:3], [0, 6880, 5410])

    def test_review_uses_verified_forest_versions_and_resumes_older_plans(self):
        with patch("route.reader") as module:
            p = module.return_value.RoadArchive.return_value
            p.audit = dict(title="Forest", level=self.info["level"],
                           writers=dict(forest=12), horizon=dict(forest_version=7))
            p.plan_id, p.gates, p.mods = "abc123", [10, 90], self.folder / "game/acr/Content/Paks/~mods"
            centre = np.array([[0., 0., 0.], [100., 0., 0.]])
            p.road.return_value = np.repeat(centre[:, None], 10, axis=1), np.array([0., 100.])
            info, _ = review.installed("test", 80, ["road"], [])
            p.verify_install.assert_called_once_with(p.plan_id)
        self.assertEqual(review.build_label(info), "Forest writer 12 · Terrain 7 · Plan abc123")
        older = {k: v for k, v in info.items() if not k.startswith("forest_")}
        self.assertEqual(review.build_label(older), "Plan abc123")
        review.publish(older, self.folder)
        review.resume(info, self.folder)
        with self.assertRaisesRegex(ValueError, "build changed"):
            review.resume(dict(info, plan="changed"), self.folder)
        review.publish(info, self.folder)
        with self.assertRaisesRegex(ValueError, "build changed"):
            review.resume(dict(info, forest_terrain=6), self.folder)
        info["shots"][0].update(file="0001-road.jpg", instances="present")
        review.publish(info, self.folder)
        self.assertIn(review.build_label(info), (self.folder / "index.html").read_text(encoding="utf8"))

    def test_gallery_is_honest_about_missing_frames(self):
        review.publish(self.info, self.folder)
        self.assertFalse((self.folder / "index.html").exists())
        self.info["shots"][0].update(file="0001-road.jpg", instances="none")
        review.publish(self.info, self.folder)
        page = (self.folder / "index.html").read_text(encoding="utf8")
        self.assertIn("1 / 2 photos", page)
        self.assertIn("&lt;test&gt;", page)
        self.assertIn("No nearby instances", page)
        self.assertEqual(json.loads((self.folder / "route.json").read_bytes()), self.info)

    def test_side_view_photo_names_are_local(self):
        output = self.folder / "compare.html"
        for view in ("cut-right", "cut-left", "valley-left", "valley-right"):
            name = f"0001-{view}.jpg"
            (self.folder / name).touch()
            shot = dict(file=name, metres=55.)
            self.assertEqual(compare.frame(shot, self.folder, output)["src"], name)
        for invalid in ("0001-cut-../old.jpg", "0001-cut-right.jpg.exe", "0001-cut--left.jpg"):
            with self.assertRaisesRegex(ValueError, "local Stage Inspection"):
                compare.frame(dict(file=invalid), self.folder, output)

    def test_photo_pairing_allows_a_crop_but_rejects_camera_drift(self):
        output = self.folder / "compare.html"
        left, right = self.folder / "a", self.folder / "b"
        for root, start in ((left, 18.25), (right, 0)):
            root.mkdir()
            shots = json.loads(json.dumps(self.info["shots"]))
            for i, shot in enumerate(shots, 1):
                shot["metres"] += start
                shot["pose"][0] += 210*start
                shot.update(file=f"{i:04}-road.jpg", instances="present")
                (root / shot["file"]).touch()
            review.publish(dict(self.info, shots=shots, plan=root.name, forest_terrain=6 if start else 7), root)
        labels = compare.pairs(left, right, output, 18.25)
        self.assertEqual(labels["original_build"], "Terrain 6 · Plan a")
        self.assertEqual(labels["revised_build"], "Terrain 7 · Plan b")
        self.assertEqual(compare.publish(left, right, output, 18.25), 2)
        self.assertNotIn("<test>", output.read_text(encoding="utf8"))
        with self.assertRaises(FileExistsError):
            compare.publish(left, right, output, 18.25)
        shots[1]["pose"][0] += 10
        review.publish(dict(self.info, shots=shots), right)
        with self.assertRaisesRegex(ValueError, "positions"):
            compare.pairs(left, right, output, 18.25)
        shots[1]["instances"] = "incomplete"
        review.publish(dict(self.info, shots=shots), right)
        with self.assertRaisesRegex(ValueError, "two common"):
            compare.pairs(left, right, output, 18.25)
        review.publish(dict(self.info, shots=shots, wetness_percent=100), right)
        with self.assertRaisesRegex(ValueError, "wetness"):
            compare.pairs(left, right, output, 18.25)

    def test_block_existing_game_or_helper(self):
        mods = self.folder / "ue4ss" / "Mods"
        adapter = mods / "CreatorRallySession" / "Scripts"
        adapter.mkdir(parents=True)
        (adapter / "main.lua").touch()
        with patch.object(review, "running", return_value=[["123"]]), self.assertRaises(RuntimeError):
            review.capture(self.info, self.folder, None, self.folder, 1)
        helper = mods / "ContourStageInspection"
        self.assertFalse(helper.exists())
        helper.mkdir()
        with patch.object(review, "running", return_value=[]), patch.object(review, "quick_drive"), \
                patch.object(review.ctypes, "windll", create=True), self.assertRaises(FileExistsError):
            review.capture(self.info, self.folder, None, self.folder, 1)
        self.assertTrue(helper.is_dir())

    def test_preserve_changed_helper(self):
        scripts = self.folder / "Scripts"
        scripts.mkdir()
        entry = scripts / "main.lua"
        entry.write_bytes(b"expected")
        check = {entry: b"expected"}
        review.check_helper(self.folder, check)
        entry.write_bytes(b"changed")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            review.check_helper(self.folder, check)
        self.assertEqual(entry.read_bytes(), b"changed")
        entry.write_bytes(b"expected")
        (scripts / "other").touch()
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            review.check_helper(self.folder, check)

    def test_cleanup_failed_launch(self):
        mods = self.folder / "ue4ss" / "Mods"
        adapter = mods / "CreatorRallySession" / "Scripts"
        adapter.mkdir(parents=True)
        (adapter / "main.lua").touch()
        with patch.object(review, "running", return_value=[]), \
                patch.object(review, "quick_drive", side_effect=[None, RuntimeError("launch")]), \
                patch.object(review.ctypes, "windll", create=True), self.assertRaisesRegex(RuntimeError, "launch"):
            review.capture(self.info, self.folder, None, self.folder, 1)
        self.assertEqual(list(mods.iterdir()), [adapter.parents[0]])

    def test_resume_preserves_first_frame_and_rejects_changed_poses(self):
        before = json.loads(json.dumps(self.info))
        before["shots"][0].update(file="0001-road.jpg", instances="present")
        review.publish(before, self.folder)
        with self.assertRaises(ValueError):
            review.resume(self.info, self.folder)
        (self.folder / "0001-road.jpg").touch()
        review.resume(self.info, self.folder)
        self.assertEqual(self.info, before)
        self.assertNotIn("file", self.info["shots"][1])
        self.info["shots"][1]["pose"][1] += 1
        with self.assertRaises(ValueError):
            review.resume(self.info, self.folder)

    def test_service_highlight(self):
        from PIL import Image
        frame = Image.new("RGB", (1600, 900), "black")
        self.assertIsNone(review.service_selection(frame))
        frame.paste("red", (815, 128, 1140, 162))
        self.assertEqual(review.service_selection(frame), 2)
        frame.paste("red", (100, 128, 430, 162))
        self.assertIsNone(review.service_selection(frame))
        frame.paste("black", (815, 128, 1140, 162))
        self.assertEqual(review.service_selection(frame), 0)

    def test_mock_session(self):
        from PIL import Image
        mods = self.folder / "ue4ss" / "Mods"
        adapter = mods / "CreatorRallySession" / "Scripts"
        adapter.mkdir(parents=True)
        (adapter / "main.lua").touch()
        frame = Image.new("RGB", (800, 600), "blue")
        frame.paste("white", (0, 0, 200, 200))
        shown = []

        def ready(scripts, n, seconds):
            shown.append(int((scripts / "next.txt").read_text()))
            return "present"

        def reply(hwnd, owner):
            owner._obj.value = 42

        with patch.object(review, "running", return_value=[]), \
                patch.object(review, "quick_drive") as start, \
                patch.object(review.ctypes, "windll", create=True) as dll, \
                patch.object(review, "window", return_value=(42, 11)), \
                patch.object(review, "wait_ready", side_effect=ready), \
                patch.object(review.time, "sleep"), \
                patch.object(review.ImageGrab, "grab", return_value=frame):
            dll.user32.GetWindowThreadProcessId.side_effect = reply
            dll.user32.IsIconic.return_value = False
            dll.user32.GetForegroundWindow.return_value = 11
            self.info["wetness_percent"] = 100
            review.capture(self.info, self.folder, None, self.folder, 1)
            self.assertEqual([c.kwargs["wetness"] for c in start.call_args_list], [100, 100])
            self.assertEqual([c.args[-1] for c in start.call_args_list], ["Preview", "Start"])
            self.assertEqual(dll.user32.PostMessageW.call_args.args, (11, 16, 0, 0))
        self.assertEqual(shown, [1, 2])
        self.assertEqual(len(list(self.folder.glob("*.jpg"))), 2)
        self.assertFalse((mods / "ContourStageInspection").exists())

    def test_lighting_review_uses_a_longer_recording_and_stable_frames(self):
        self.info["lighting"] = True
        for n, seconds in ((1, 14), (2, 18), (10, 52), (24, 113)):
            batch = dict(self.info, shots=[self.info["shots"][0]]*n)
            self.assertIn(f",record={seconds},", review.config(batch, 1))
            self.assertEqual(review.recording_seconds(dict(batch, lighting=False)), 7)
        with self.assertRaises(ValueError):
            review.config(dict(self.info, shots=[self.info["shots"][0]]*25), 1)
        try:
            from lupa.lua54 import LuaRuntime
        except ImportError:
            self.skipTest("Install lupa for the Lua 5.4 fixture")
        (self.folder / "run.lua").write_text(review.config(self.info, 1), encoding="ascii")
        path = self.folder / "main.lua"
        path.write_bytes((review.HERE / "main.lua").read_bytes())
        lua = LuaRuntime()
        lua.execute((review.HERE / "fixture.lua").read_text(encoding="utf8"))
        review.command(self.folder, 1)
        lua.globals().dofile(path.as_posix())
        run = lua.execute
        run("online=false; uploads=false; step(0); duration=18; step(17); assert(not started); step(18)")
        run("assert(started); step(20); step(21); step(22); step(25); assert(rate<1)")
        run("loaded=true; step(26); step(29); assert(rate==1); loaded=false; step(29.1); assert(rate<1)")
        run("loaded=true; step(30); step(33.5); assert(rate==1)")
        self.assertNotIn("ready", (self.folder / "progress.txt").read_text())
        run("step(33.7); assert(rate<1 and hud.visibility==2)")
        self.assertEqual(review.wait_ready(self.folder, 1, 1), "present")

    def test_mock_replay(self):
        try:
            from lupa.lua54 import LuaRuntime
        except ImportError:
            self.skipTest("Install lupa for the Lua 5.4 fixture")
        (self.folder / "run.lua").write_text(review.config(self.info, 1), encoding="ascii")
        path = self.folder / "main.lua"
        path.write_bytes((review.HERE / "main.lua").read_bytes())
        lua = LuaRuntime()
        lua.execute((review.HERE / "fixture.lua").read_text(encoding="utf8"))
        review.command(self.folder, 1)
        lua.globals().dofile(path.as_posix())
        run = lua.execute
        run("step(0); step(10); assert(not started); online=false; uploads=true; step(12); assert(not started)")
        run("uploads=false; step(13); step(21); assert(started); step(23); step(24); step(25); assert(rate==1); step(30); assert(rate>0 and rate<1)")
        log = self.folder / "progress.txt"
        self.assertNotIn("ready", log.read_text())
        run("loaded=true; step(31); step(31.5)")
        self.assertNotIn("ready", log.read_text())
        run("step(32.1); assert(anchor.Y==480)")
        self.assertEqual(review.wait_ready(self.folder, 1, 1), "present")
        (self.folder / "next.txt").unlink()
        run("assert(not step(32.5))")
        review.command(self.folder, 2)
        run("step(33); step(34); step(36); assert(anchor.Y==6880 and spawned==1)")
        self.assertEqual(review.wait_ready(self.folder, 2, 1), "present")
        run("assert(hud.visibility==2 and other.visibility==0 and overlay.visibility==0 and collapsed.visibility==1)")
        run("online=true; assert(step(37)); assert(destroyed and disabled and restored and hud.visibility==4)")
        self.assertIn("Left offline practice", log.read_text())


if __name__ == "__main__":
    unittest.main()
