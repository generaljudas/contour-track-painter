"""Synthetic line layouts, measured socket profiles and preview/cook contracts. No game files."""

import json
import math
import struct
import unittest
from contextlib import ExitStack
from copy import deepcopy
from unittest.mock import patch

import driver_preview
import landmark_assets
import landmark_probe
import landmarks
import native_lines
import numpy as np
import power_layout
import power_lines as lines
import project
from landmark_sites import road_index
from scipy.spatial import cKDTree
from test_landmark_probe import measurements
from test_landmarks import original, survey

GROUP = "welsh-forest-v2-site1-v00000004-power-1234567890abcdef-"


def row(i, *, asset=lines.WOODS_ONE[0], **kwargs):
    item = {
        "id": GROUP + str(i),
        "asset": asset,
        "x": 260.0 + 35 * i,
        "y": 22.0,
        "angle": 0.0,
        "scale": 1.0,
        "radius": 1.0,
    }
    item.update(kwargs)
    return item


def sockets(path):
    result = {}
    for start in (False, True):
        if start and path in lines.WOODS_END:
            continue
        names = lines.ports(path, start)
        for j, n in enumerate(names):
            result[n] = [0.0, j - (len(names) - 1) * 0.5, 8.4]
    return result


def measure():
    data = measurements()
    del data["sha256"]
    data["boxes"].update({p: [[-0.22, -1.2, -0.15], [0.22, 1.2, 8.55]] for p in lines.POLES})
    data["sockets"] = {p: sockets(p) for p in lines.POLES}
    data["sha256"] = landmark_probe.fingerprint(data)
    return data


class LineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = survey(length=1300, bank=0.0)
        cls.track.info.update(new_stage=True)
        cls.track.instances = {}
        cls.road, cls.edge = road_index(cls.track)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.profile = measure()
        self.library = {p: {"name": p, "available": True, "group": "Props"} for p in self.profile["boxes"]}
        self.sockets = {p: lines.checked_sockets(p, s) for p, s in self.profile["sockets"].items()}
        stack.enter_context(patch.object(project, "track", return_value=self.track))
        stack.enter_context(patch.object(project, "catalog", return_value=self.library))
        stack.enter_context(
            patch.object(project, "game", side_effect=AssertionError("Must not open the game."))
        )
        stack.enter_context(landmark_assets.measured(landmark_probe.validate(self.profile)))
        stack.enter_context(lines.measured(self.sockets))

    def test_power_opt_in_and_determinism(self):
        spec = {"mode": "varied", "seed": 13, "families": ["power"]}
        for style in ("imperial", "desert", "forest", "pavement"):
            with self.subTest(style=style):
                forest = style in ("forest", "pavement")
                self.assertNotIn("power", landmarks.options({"mode": "varied"}, forest)["families"])
                with self.assertRaises(ValueError):
                    landmarks.options(dict(spec, mode="fields"), forest)
                study = landmark_probe.Study(self.track.road, self.profile, style)
                proposal = study.proposal(spec)
                self.assertEqual(proposal, study.proposal(spec))
                full = landmarks.enrich(
                    self.track,
                    original(forest),
                    spec,
                    forest=forest,
                    pavement=style == "pavement",
                    imperial=style == "imperial",
                )
                report = full["stats"]["landmarks"]
                self.assertEqual(proposal["placement_digest"], report["placement_digest"])
                self.assertTrue(report["sites"])
                for site in report["sites"]:
                    self.assertGreaterEqual(site["power"]["gap_m"], lines.MIN_GAP)
                    self.assertEqual(site["pieces"], site["power"]["spans"] + 1)
                for _, group in lines.connected(full["placements"]):
                    self.assertTrue(all(p["asset"] in (lines.WOODS if forest else lines.DRY) for p in group))
                    self.assertGreaterEqual(len(group), 2)

    def test_legacy_table_cannot_silently_use_game(self):
        old = landmark_probe.Study(self.track.road, measurements(), "forest")
        with self.assertRaisesRegex(ValueError, "--power"):
            old.proposal({"families": ["power"]})
        for corrupt in ("name", "height", "missing"):
            bad = deepcopy(self.profile)
            del bad["sha256"]
            path = lines.DRY_ONE[0]
            if corrupt == "name":
                bad["sockets"][path]["extra"] = [0, 0, 8.0]
            elif corrupt == "height":
                bad["sockets"][path]["Socket1"][2] = 18.0
            else:
                del bad["sockets"][path]
            bad["sha256"] = landmark_probe.fingerprint(bad)
            with self.assertRaisesRegex(ValueError, "[Ss]ocket"):
                landmark_probe.validate(bad)
        self.assertFalse(power_layout.palettes(True, set(lines.WOODS_END)))

    def test_deleted_or_copied_posts_do_not_reconnect(self):
        rows = [row(i) for i in (4, 0, 1, 3)]
        rows.append(row(2, id="copy-" + GROUP + "2"))
        groups = list(lines.connected(rows))
        self.assertEqual([[p["x"] for p in g] for _, g in groups], [[260.0, 295.0], [365.0, 400.0]])
        self.assertFalse(lines.split_id(GROUP + "5"))
        self.assertFalse(lines.split_id(None))
        self.assertFalse(lines.split_id(GROUP.replace("v0", "f0") + "2"))
        with self.assertRaisesRegex(ValueError, "twice"):
            list(lines.connected([row(0), row(0)]))
        with self.assertRaisesRegex(ValueError, "consecutive"):
            lines.chain([row(0), row(2)])
        full = [lines.support(row(i), 0) for i in range(5)]
        self.assertTrue(np.array_equal(lines.chain(full)[3].paths, lines.chain(full[3:])[0].paths))

    def test_mixed_through_and_terminal_posts_at_actual_mounts(self):
        p = lines.support(row(0, asset=lines.WOODS_THROUGH, scale=0.9, angle=0.05), 3.0)
        q = lines.support(row(1, asset=lines.WOODS_END[1]), 0.5)
        (span,) = lines.chain([p, q])
        starts, ends = lines.socket_points(p, True), lines.socket_points(q, False)
        np.testing.assert_allclose(span.paths[:, 0], starts)
        np.testing.assert_allclose(span.paths[:, -1], ends)
        np.testing.assert_allclose(span.paths[:, 5, 2], (starts[:, 2] + ends[:, 2]) / 2 - span.drop)
        self.assertEqual(span.paths.shape, (3, 11, 3))
        xyz, indices, normals, tangents, uv = lines.section_geometry([span])
        self.assertEqual(xyz.shape, (3 * 11 * 5, 3))
        self.assertEqual(indices.shape, (3 * 10 * 8, 3))
        self.assertEqual(uv.shape, (len(xyz), 2, 2))
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.0)
        np.testing.assert_allclose((normals * tangents).sum(1), 0.0, atol=1e-12)
        np.testing.assert_allclose(
            (xyz - span.radius * normals).reshape(-1, 5, 3)[:, 0], span.paths.reshape(-1, 3), atol=1e-12
        )
        tri = xyz[indices]
        cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        self.assertTrue(((cross * normals[indices].mean(1)).sum(1) > 0).all())
        self.assertLessEqual(
            np.linalg.norm(np.diff(lines.samples(span)[:, :, :2], axis=1), axis=2).max(), 0.5 + 1e-10
        )
        with self.assertRaisesRegex(ValueError, "through"):
            lines.ports(lines.WOODS_END[0], True)

    def cross(self):
        return [
            lines.support(row(i, x=320.0, y=y, angle=math.pi / 2), 0.0) for i, y in enumerate((-23.0, 23.0))
        ]

    def gap(self, run):
        return lines.checked_run(run, self.track, self.road, self.edge, 1.2, lines.lane_surface(self.track))

    def test_real_crossings_use_driving_mesh_and_guard_raised_lane(self):
        # The vegetation surface has a hole all the way across the driving road.
        run = self.cross()
        self.assertIsNone(self.track.ground.sample(320.0, 0.0))
        spans, status = self.gap(run)
        self.assertGreater(status["lane_gap_m"], lines.ROAD_GAP)
        self.assertTrue(status["near_centre"])
        self.assertAlmostEqual(status["lane_gap_m"], 8.4 - spans[0].drop - spans[0].radius)
        lane = lines.lane_surface(self.track)
        lane.surfaces[:, :, 2] += 1.7
        with self.assertRaisesRegex(lines.Unsuitable, "too low"):
            lines.checked_run(run, self.track, self.road, self.edge, 1.2, lane)
        with self.assertRaisesRegex(lines.Unsuitable, "leaves"):
            lines.checked_run(run, self.track, self.road, self.edge, 1.2, self.track.ground)
        manual = np.array([[320.0, 13.0, 1.0]])
        with self.assertRaisesRegex(lines.Unsuitable, "hand-painted"):
            lines.clearance(
                spans,
                self.track.ground,
                self.road,
                self.edge,
                lane=lines.lane_surface(self.track),
                hands=cKDTree(manual[:, :2]),
                manual=manual,
            )

    def test_reject_invalid_moved_supports(self):
        a, b = self.cross()
        for change, msg in [
            ({"asset": lines.DRY_ONE[0]}, "matching"),
            ({"asset": "tree"}, "incompatible"),
            ({"scale": 1.2}, "scale"),
            ({"axes": lines.axes(-math.pi / 2)}, "Turn"),
            ({"position": [320.0, -22.0, 0.0]}, "too close"),
            ({"position": [320.0, 6.0, 0.0]}, "verge"),
        ]:
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, msg):
                self.gap([a, dict(b, **change)])
        self.assertEqual(self.gap([a]), ([], {}))
        with self.assertRaisesRegex(ValueError, "cross"):
            path = lines.WOODS_END[0]
            rows = self.sockets[path]
            rows["Socket1in"], rows["Socket3in"] = rows["Socket3in"], rows["Socket1in"]
            self.gap([dict(a, asset=lines.WOODS_THROUGH), dict(b, asset=path)])

    def test_preview_and_cook_match_after_edits(self):
        rows = [row(i) for i in range(5)]

        def preview(items):
            doc = {
                "format": "elatia-painter/1",
                "stage": self.track.key,
                "revision": "r",
                "added": items,
                "removed": [],
            }
            mime, data = driver_preview.request("POST", "power", {}, doc, None)
            self.assertEqual(mime, "application/octet-stream")
            (size,) = struct.unpack_from("<I", data)
            return json.loads(data[4 : 4 + size]), data[4 + size :]

        valid = rows[:2] + rows[3:]
        header, raw = preview(valid)
        self.assertFalse(header["issues"])
        self.assertEqual(len(header["sections"]), 2)
        poses = [lines.support(p, 0.0) for p in valid]
        sections = []

        def encode(run, spans, fit, level, index):
            sections.append(lines.section_geometry(spans))
            return bytes(0), {"index": index}

        with (
            patch.object(self.track, "level", "Test", create=True),
            patch.object(native_lines, "encode", side_effect=encode),
        ):
            builds = list(native_lines.build_runs(poses, {}, self.track, 132, 1.2))
            self.assertEqual([r["index"] for _, r in builds], [132, 133])
            with self.assertRaisesRegex(ValueError, "Power line near"):
                list(
                    native_lines.build_runs(
                        [*poses[:-1], dict(poses[-1], scale=2.0)], {}, self.track, 132, 1.2
                    )
                )
        for h, (xyz, faces, *_) in zip(header["sections"], sections[:2], strict=True):
            self.assertEqual(h["vertices"], len(xyz))
            actual = np.frombuffer(raw, dtype="<f4", count=len(xyz) * 8).reshape(-1, 8)
            np.testing.assert_allclose(actual[:, :3], xyz, rtol=1e-6)
            raw = raw[actual.nbytes :]
            np.testing.assert_array_equal(np.frombuffer(raw, dtype="<u4", count=h["count"]), faces.ravel())
            raw = raw[h["count"] * 4 :]
        self.assertFalse(raw)
        header, _ = preview([*valid[:-1], dict(valid[-1], scale=2.0)])
        self.assertEqual(len(header["sections"]), 1)
        self.assertIn("scale", header["issues"][0])
        for invalid in ([], [dict(rows[0], id="copy")], [dict(rows[0], asset="tree")], rows * 105):
            with self.assertRaises(ValueError):
                preview(invalid)

    def test_continuous_gap_check_catches_tiny_holes_and_intervening_peaks(self):
        from power_clearance import measure
        from scene import Ground

        def surface(ranges):
            vertices = []
            indices = []
            for start, end, za, zb in ranges:
                k = len(vertices)
                vertices.extend([[start, -1, za], [end, -1, zb], [end, 1, zb], [start, 1, za]])
                indices.extend([[k, k + 1, k + 2], [k, k + 2, k + 3]])
            return Ground(
                {
                    "centre": [[0, 0, 0], [10, 0, 0]],
                    "station": [0, 10],
                    "terrain": {"test": {"vertices": vertices, "triangles": indices}},
                }
            )

        wire = lines.Span(np.array([[[0.0, 0.0, 8.0], [10.0, 0.0, 8.0]]]), 0.02, 0.0, 10.0)
        lane = surface([(20, 30, 0, 0)])
        road = cKDTree(np.array([[25.0, 0.0]]))
        # A 2 cm hole between 0.5 m samples. Mirrored and overlapping faces are deliberate.
        hole = surface([(0.0, 4.23, 0, 0), (10.0, 4.25, 0, 0)])
        with self.assertRaisesRegex(lines.Unsuitable, "leaves"):
            measure([wire], hole, lane, road, 4.0)
        ridge = surface([(4.23, 4.24, 0, 3.1), (4.25, 4.24, 0, 3.1), (0, 10, 0, 0)])
        self.assertAlmostEqual(measure([wire], ridge, lane, road, 4.0)["gap_m"], 4.88)
        with self.assertRaisesRegex(lines.Unsuitable, "low"):
            lines.clearance([wire], ridge, road, 3.0, lane=lane)
        # Only the driving face covers the gap between the two banks.
        bridge = measure([wire], hole, surface([(4.23, 4.25, 0.5, 0.5)]), road, 4.0)
        self.assertAlmostEqual(bridge["lane_gap_m"], 7.48)
        self.assertAlmostEqual(bridge["road_gap_m"], 7.48)

    def test_grass_stays_but_tall_crowns_are_reserved_between_posts(self):
        spec = {"mode": "varied", "seed": 13, "families": ["power"]}
        proposals = {}
        result = landmarks.enrich(self.track, original(True), spec, forest=True, proposals=proposals)
        group = next(iter(proposals.values()))
        wire = group.line.data
        # Choose a real sample far from both support boxes.
        centre = wire[np.argmax(group.distance(wire))]
        self.assertGreater(float(group.distance(centre[None])[0]), 5.0)
        q = np.vstack([centre, centre, centre + [500.0, 500.0]])
        boxes = landmark_probe.validate(self.profile)
        tree = "/Game/Trees/Test"
        boxes[tree] = np.array([[-1.0, -1.0, 0.0], [1.0, 1.0, 12.0]])
        with landmark_assets.measured(boxes):
            removed = landmarks.thin(group, q, [tree, landmark_assets.WILD, tree], np.ones(3))
            self.assertEqual(removed.tolist(), [True, False, False])
            poles = [p for p in result["placements"] if lines.split_id(p["id"])]
            wood = [row(i, id="other" + str(i), asset=tree, x=p[0], y=p[1]) for i, p in enumerate(q[::2])]
            self.assertEqual(landmarks.clear_apron(poles, wood), wood[1:])

    def test_wire_section_readback_rejects_wrong_bounds_or_transform(self):
        run = self.cross()
        geometry = lines.section_geometry(lines.chain(run))
        origin = np.array([301.0, -712.0, 90.0])
        payload = native_lines.procedural_payload(geometry, origin, -17, 6)
        sections, refs = native_lines.read_component(payload)
        self.assertEqual(refs, [-17])
        xyz, triangles = sections[0]
        np.testing.assert_array_equal(xyz, (geometry[0] + origin) * 100)
        np.testing.assert_array_equal(triangles, geometry[1][:, [0, 2, 1]])
        native_lines.verify_bounds(payload, xyz)
        for position in (-12, -25, -96):
            altered = bytearray(payload)
            altered[position] ^= 1
            with self.assertRaises(ValueError):
                native_lines.verify_bounds(altered, xyz)

    def test_invalid_cable_templates_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "body layout"):
            from types import SimpleNamespace

            native_lines.body_payload(SimpleNamespace(export_bytes=lambda _: bytes(35)), None, "line")
        with self.assertRaisesRegex(ValueError, "survey alignment"):
            native_lines.encode([], [], {"rotation": -np.eye(3)}, "test", 5)

    def test_connected_signature_is_opt_in_and_rejects_stale_jobs(self):
        import automation
        import workflow
        from new_stage_cook import writers

        self.assertIn("power", automation.dispatch("api.describe")["optional_landmark_families"])
        self.assertNotIn("power_lines", writers())
        active = writers(power_lines=True)
        self.assertEqual(active["power_lines"], native_lines.VERSION)
        with patch.object(workflow, "_showcase", return_value=None):
            job = {"stage": self.track.key, "writers": active}
            self.assertFalse(workflow.requires_rebuild(job))
            active["power_lines"] += 1
            self.assertTrue(workflow.requires_rebuild(job))


if __name__ == "__main__":
    unittest.main()
