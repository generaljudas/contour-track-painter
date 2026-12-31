"""Offline camera coverage tests with synthetic meshes and a fitted road."""

from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from replay_cameras import TARGET_HEIGHT, _SightLines, plan
from replay_clearance import ReplaySpline
from replay_coverage import (
    _footprints,
    _Review,
    _summary,
    eligible,
    metrics,
    probes,
    refine,
)
from replay_mesh import Mesh, RayScene
from scipy.spatial.transform import Rotation
from test_replay_cameras import route


def square(x=0.0):
    return np.array([[x, -1.0, -1.0], [x, -1.0, 1.0], [x, 1.0, 1.0], [x, 1.0, -1.0]]), np.array(
        [[0, 1, 2], [2, 3, 0]]
    )


def scene(vertices, faces, positions, matrices=None, model=True):
    points = np.asarray(positions, dtype=float).reshape(-1, 3)
    matrices = np.broadcast_to(np.eye(3), (len(points), 3, 3)) if matrices is None else matrices
    box = np.array([[vertices.min(axis=0), vertices.max(axis=0)]])
    instance = Mesh(vertices, faces) if model else None
    return RayScene(points, matrices, np.zeros(len(points), int), box, lambda _: instance)


def direct(eye, rays, triangles):
    """Independent segment test on expanded, two-sided triangles."""
    a, b, c = triangles.transpose(1, 0, 2)
    e1, e2 = b - a, c - a
    h = np.cross(rays[:, None, :], e2)
    det = (e1 * h).sum(axis=-1)
    offset = eye - a
    q = np.cross(offset, e1)
    with np.errstate(invalid="ignore", divide="ignore"):
        u = (offset * h).sum(axis=-1) / det
        v = (rays[:, None, :] * q).sum(axis=-1) / det
        t = (e2 * q).sum(axis=-1) / det
    return ((abs(det) > 1.0e-12) & (t > 1.0e-7) & (t < 0.9999999) & (u >= 0) & (v >= 0) & (u + v <= 1)).any(
        axis=1
    )


class RayTests(TestCase):
    def test_large_ridge_still_occludes_without_expanding_the_small_mesh_query(self):
        vertices, faces = square()
        world = scene(vertices, faces, [[12., 505., 0.], [3., 0., 0.]],
                      np.array([np.diag([1., 510., 3.]), np.eye(3)]))
        self.assertLess(world.radius, 2.)
        self.assertEqual(world.large.tolist(), [0])
        np.testing.assert_array_equal(
            world.blocked(np.array([0., 0., 0.]), np.array([[20., 14., 0.], [20., -21., 0.], [5., 0., 0.]])),
            [True, False, True])

    def test_hierarchy_agrees_with_expanded_triangles_at_many_angles(self):
        rng = np.random.default_rng(247)
        v = rng.uniform(-1.0, 1.0, (187, 3))
        faces = np.arange(183).reshape(61, 3)
        v[faces[13]] = v[0]
        offsets = rng.uniform(-2.0, 2.0, (4, 3))
        matrices = Rotation.random(4, random_state=rng).as_matrix() * rng.uniform(0.24, 1.9, (4, 3, 1))
        world = scene(v, faces, offsets, matrices)
        triangles = np.concatenate([(v @ m + pos)[faces] for pos, m in zip(offsets, matrices, strict=True)])
        for eye in ([-8.0, 2.0, 1.0], [1.0, 1.0, 1.0], [0.0, 0.0, 6.0]):
            eye = np.array(eye)
            points = rng.uniform(-5.0, 5.0, (106, 5, 3))
            got = world.blocked(eye, points)
            expected = direct(eye, points.reshape(-1, 3) - eye, triangles)
            self.assertGreater(expected.sum(), 0)
            self.assertLess(expected.sum(), len(expected))
            np.testing.assert_array_equal(got.ravel(), expected)

    def test_parallel_rays_endpoints_hidden_backfaces_and_empty_scene(self):
        v, faces = square()
        world = scene(v, faces, [[2.0, 0.0, 0.0]])
        eye = np.array([0.0, 0.0, 0.0])
        targets = np.array(
            [
                [2.0, 0.0, 0.0],
                [1.0, 0.0, 0.0],
                [3.0, 0.0, 0.0],
                [4.0, 4.0, 0.0],
                [0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0],
            ]
        )
        np.testing.assert_array_equal(world.blocked(eye, targets), [0, 0, 1, 0, 0, 0])
        self.assertTrue(world.blocked([4.0, 0.0, 0.0], np.array([eye]))[0])
        self.assertFalse(world.blocked(np.array([2.0, 0.0, 0.0]), targets).any())
        self.assertFalse(scene(v, faces, []).blocked(eye, targets).any())
        self.assertEqual(world.blocked(eye, targets[:0]).shape, (0,))

    def test_transparent_leaves_wrap_uv_and_do_not_hide_a_trunk_behind_them(self):
        v, faces = square()
        uv = (v[:, 1:] + 1.0) * 0.5 + [-1.0, 2.0]
        mask = np.array([[0, 90], [255, 89]], np.uint8)
        leaf = Mesh(v, faces, uv=uv, sections=np.zeros(2, int), alpha=lambda _: mask)
        box = np.array([[v.min(axis=0), v.max(axis=0)]] * 2)
        world = RayScene(
            np.array([[2.0, 0.0, 0.0], [3.0, -0.75, -0.75]]),
            np.array([np.eye(3), np.eye(3) * 0.1]),
            np.array([0, 1]),
            box,
            [leaf, Mesh(v, faces)].__getitem__,
        )
        q = np.array([[4.0, x, y] for y in (-1.0, 1.0) for x in (-1.0, 1.0)])
        expected = [False, True, True, False]
        np.testing.assert_array_equal(leaf.blocked(np.tile([-2.0, 0.0, 0.0], (4, 1)), q), expected)
        np.testing.assert_array_equal(world.blocked(np.zeros(3), q), [True, True, True, False])

    def test_unknown_mesh_keeps_the_local_box_and_rotated_pose(self):
        v, faces = square()
        m = Rotation.from_euler("z", 90, degrees=True).as_matrix().T
        world = scene(v, faces, [[0.0, 5.0, 0.0]], matrices=m[None], model=False)
        np.testing.assert_array_equal(
            world.blocked(np.zeros(3), np.array([[0.0, 10.0, 0.0], [5.0, 10.0, 0.0]])), [1, 0]
        )


def straight(length=360):
    track = route(length)
    line = ReplaySpline.__new__(ReplaySpline)
    line.station = track.station
    line.knots = line.station * 100.0
    line.distances = np.arange(0.0, length + 0.24, 0.25)
    line.points = np.column_stack(
        (line.distances, np.zeros(len(line.distances)), np.full(len(line.distances), TARGET_HEIGHT))
    )
    return track, line


class Screen:
    def __init__(self, visible):
        self.visible = visible

    def blocked(self, eye, points):
        # Entire body disappears while its centre is behind the test obstacle.
        hidden = ~np.asarray(self.visible(eye, points[:, 0, 0]), dtype=bool)
        return np.broadcast_to(hidden[:, None], points.shape[:2]).copy()


class ViewTests(TestCase):
    def test_screen_basis_is_orthogonal_and_uses_known_car_size(self):
        eye = np.array([2.0, 6.0, 12.0])
        road = np.array([[12.0, 0.0, 3.0], [-17.0, -6.0, 0.8]])
        targets = probes(eye, road)
        np.testing.assert_array_equal(targets[:, 0], road)
        deltas = targets - road[:, None]
        np.testing.assert_allclose(np.linalg.norm(deltas, axis=2), [[0.0, 0.70, 0.70, 0.48, 0.38]] * 2)
        np.testing.assert_allclose(np.einsum("nij,nj->ni", deltas, road - eye), 0.0, atol=1.0e-12)
        self.assertTrue(np.all(deltas[:, 3, 2] > 0.0))

    def test_a_tiny_footprint_between_sparse_tests_survives_the_full_pass(self):
        eye = np.zeros(2)
        targets = np.column_stack((np.full(128, 10.0), np.arange(128) - 63.0, np.zeros(128)))
        props = np.array([[5.0, 0.0, 0.15]])
        self.assertEqual(_footprints(eye, targets, props, 1), 1)
        self.assertIsNone(_footprints(eye, targets, props, 0))
        self.assertIsNone(_footprints(eye, targets, np.array([[0.1, 0.0, 1.0]]), 128))

    def test_clear_cameras_keep_cuts_and_fitted_spectators(self):
        track, line = straight()
        shots = plan(track)
        bodies = np.array([[25.0, -15.0, 0.0, 0.48, 2.1]])
        before = bodies.copy()
        scene = Screen(lambda eye, x: np.ones_like(x, bool))
        with patch.object(_Review, "_alternatives", side_effect=AssertionError("unneeded search")):
            fitted, report = refine(
                track, line, shots, scene, _SightLines(track, []), bodies, [], [40.0, 320.0]
            )
        self.assertTrue(all(a is b for a, b in zip(fitted, shots, strict=True)))
        np.testing.assert_array_equal(bodies, before)
        self.assertEqual(report["before"], report["after"])
        self.assertEqual(report["after"]["route"]["probes"], 0)
        self.assertEqual(report["changed_cuts"], 0)

    def test_raise_within_budget_tracks_all_samples_and_separates_the_timing_interval(self):
        track, line = straight()
        shots = plan(track)
        threshold = shots[0].eye[2] + 0.51
        scene = Screen(lambda eye, x: (x >= 44.0) | (eye[2] > threshold))
        result, report = refine(track, line, shots, scene, _SightLines(track, []), [], [], [40.0, 320.0])
        self.assertEqual(report["lifted"], 1)
        self.assertAlmostEqual(result[0].eye[2] - shots[0].eye[2], 0.7)
        np.testing.assert_array_equal(result[0].eye[:2], shots[0].eye[:2])
        self.assertEqual(report["before"]["approach"]["centre"], 160)
        self.assertEqual(report["before"]["timed"]["centre"], 16)
        self.assertEqual(report["after"]["timed"]["centre"], 0)
        self.assertEqual(report["before"]["route"]["majority"], 176)

    def test_an_obstruction_at_a_cut_can_change_only_the_adjacent_intervals(self):
        track, line = straight(335)
        first, second = plan(track)
        seam = second.start
        scene = Screen(lambda eye, x: (eye[0] < seam) | (x > seam + 11.0))
        review = _Review(track, line, scene, _SightLines(track, []), [], [])
        left, right = map(review.trace, (first, second))
        a, b = review.recut(left, right, [40.0, 320.0])
        self.assertEqual(a.counts[0] + b.counts[0], 0)
        self.assertGreater(a.shot.end, seam)
        self.assertEqual(a.shot.end, b.shot.start)
        self.assertEqual((a.shot.start, b.shot.end), (0.0, 335.0))
        self.assertAlmostEqual(a.shot.targets[-1, 0], b.shot.targets[0, 0])
        self.assertEqual(review.recut(left, right, [seam - 2.0, 320.0]), (left, right))
        # Every possible angle fails over the same section of road.
        review.mesh = Screen(lambda eye, x: (x > seam + 11.0) | (x < seam))
        self.assertEqual(review.recut(left, right, [40.0, 320.0]), (left, right))

    def test_moving_a_tripod_rechecks_rails_bodies_and_the_full_span(self):
        track, line = straight()
        shot = plan(track)[0]
        lines = _SightLines(track, [])
        targets, _ = line.sample(shot)
        check = _Review(track, line, None, lines, [], [])

        def replacements():
            return list(check._alternatives(shot, targets, *check._near(targets)))

        with patch("replay_coverage._sites", return_value=[(shot.station, 1.0, 3.0)]):
            baseline = replacements()
            self.assertTrue(baseline)
            xy = baseline[0].eye[:2]
            lines.rails = type("Barrier", (), {"query": lambda self, q: (np.linalg.norm(q - xy), 0)})()
            self.assertFalse(replacements())
            lines.rails = None
            check.volumes = np.array([[*xy, 0.0, 0.5, 2.1]])
            self.assertFalse(replacements())

    def test_coverage_keeps_longest_events_and_original_order(self):
        track, line = straight()
        shot = plan(track)[0]
        review = _Review(
            track, line, Screen(lambda eye, x: np.ones_like(x, bool)), _SightLines(track, []), [], []
        )
        a = review.trace(shot)
        m = a.mask.copy()
        m[0::30, 0] = True
        m[359:368] = True
        b = replace(a, mask=m, counts=metrics(m))
        record = b.record()
        self.assertGreater(record["events"], 8)
        self.assertEqual(len(record["review_m"]), 8)
        self.assertIn([89.75, 91.75], record["review_m"])
        self.assertEqual(record["review_m"], sorted(record["review_m"]))
        self.assertEqual(_summary([b], (0.0, 360.0))["approach"]["samples"], 0)

    def test_protected_and_partial_layouts_never_enter_the_search(self):
        args = {
            "driver_trial": False,
            "banked": False,
            "window": None,
            "showcase": None,
            "key": "copy",
            "obstacles": ([], []),
        }
        self.assertTrue(eligible(**args))
        for change in [
            {"driver_trial": True},
            {"banked": True},
            {"window": {"from_m": 20}},
            {"obstacles": None},
            {"showcase": {"key": "copy"}},
        ]:
            with self.subTest(change=change):
                self.assertFalse(eligible(**(args | change)))


class ReadbackTests(TestCase):
    def test_component_keys_and_lenses_are_contiguous_and_round_trip_through_readback(self):
        from types import SimpleNamespace

        import replay_native as native

        shots = plan(route(370))
        frames = []
        for shot in shots:
            keys = np.array(shot.knots) * 100.0
            frames.append(native._component(shot, keys, (shot.eye - shots[0].eye) * 100.0, 5, b"focus"))
        package = SimpleNamespace(exports=frames, export_bytes=bytes)
        with (
            patch.object(native, "_actor", return_value=(3, 5, list(range(len(frames))), b"", b"")),
            patch.object(native, "_root", return_value=shots[0].eye * 100.0),
        ):
            actual = native.camera_track(package, np.zeros(3))
            for row, shot in zip(actual, shots, strict=True):
                np.testing.assert_allclose(shot.eye, row["eye_m"], atol=1.0e-10)
                np.testing.assert_array_equal(
                    (np.asarray(shot.knots) * 100.0).astype("<f4").astype(float) / 100.0, row["keys_m"]
                )
                np.testing.assert_array_equal(native._lenses(shot).astype("<f4"), row["lens_mm"])
            keys[0] += 50.0
            frames[-1] = native._component(
                shots[-1], keys, (shots[-1].eye - shots[0].eye) * 100.0, 5, b"focus"
            )
            with self.assertRaises(ValueError):
                native.camera_track(package, np.zeros(3))

    def test_a_small_shift_clears_an_isolated_branch_on_the_same_bank(self):
        track, line = straight()
        shot = plan(track)[0]
        scene = Screen(lambda eye, x: (x != 32.0) | (np.linalg.norm(eye[:2] - shot.eye[:2]) > 0.12))
        search = _Review(track, line, scene, _SightLines(track, []), [], [])
        before = search.trace(shot)
        self.assertEqual(before.counts[0], 1)
        after = search.finish(before)
        self.assertEqual(after.risk, 0)
        self.assertLess(np.linalg.norm(after.shot.eye[:2] - shot.eye[:2]), 1.0)
        self.assertGreater(after.shot.offset * shot.offset, 0.0)
        self.assertEqual((after.shot.start, after.shot.end), (shot.start, shot.end))

    def test_retaining_an_incremental_or_banked_layout_drops_old_measurements(self):
        from replay_coverage import retain_layout

        pose = {
            "eye_m": [30.0, -5.0, 3.0],
            "keys_m": [0.0, 15.0, 30.0, 60.0, 90.0],
            "lens_mm": [60, 30, 12, 60, 100],
            "offset_m": -5.0,
        }
        coverage = {"version": 1, "shots": [dict(pose, height_m=3.0, events=1)], "after": {"timed": {}}}
        old = {"replay_cameras": {"version": 5, "cameras": 1, "coverage": coverage}}
        new = retain_layout(dict(old))
        self.assertIs(old["replay_cameras"]["coverage"], coverage)
        self.assertEqual(new["replay_cameras"]["coverage"], {"version": 1, "retained": True, "shots": [pose]})
        self.assertEqual(retain_layout(dict(new)), new)
        self.assertEqual(retain_layout({}), {})
        self.assertEqual(retain_layout({"replay_cameras": None}), {"replay_cameras": None})

    def test_only_camber_can_keep_a_version_four_camera_layout(self):
        from new_stage_cook import writers
        from workflow import requires_rebuild

        prior = {"stage": "lidar-000000000001", "writers": dict(writers(), replay=4)}
        with (
            patch("stage_protection.policies", return_value={}),
            patch("workflow._showcase", return_value=None),
        ):
            self.assertTrue(requires_rebuild(prior))
            self.assertTrue(requires_rebuild(dict(prior, base_content="repaint")))
            self.assertFalse(requires_rebuild(dict(prior, camber={})))
            self.assertTrue(requires_rebuild(dict(prior, writers=dict(writers(), replay=3), camber={})))
            self.assertFalse(requires_rebuild(dict(prior, writers=writers())))

    def test_static_component_respects_rotations_scales_and_parent_translation(self):
        import struct
        from types import SimpleNamespace

        from native_lines import ROOT
        from replay_scenery import _static
        from stagegen.build.writers import _hdr_for

        other = np.array([3400.0, -2200.0, 1200.0])
        origin = np.array([-5.0, 20.0, 1.0])
        for parent in (None, other):
            fields = [4, 142, 163, 164, 165] if parent is None else [4, 142, 159, 163, 164, 165]
            body = _hdr_for(fields) + struct.pack("<i", -2) + _hdr_for([28], [4]) + bytes(8)
            if parent is not None:
                body += struct.pack("<i", ROOT + 1)
            data = body + struct.pack("<9d", 200, 100, 130, 0, 90, 0, 2, 1, 3)
            package = SimpleNamespace(exports=[data], export_bytes=bytes)
            pos, rot = _static(package, 0, origin, parent)
            expected = np.array([2.0, 1.0, 1.3]) - origin
            if parent is not None:
                expected += other / 100.0
            np.testing.assert_allclose(pos, expected)
            np.testing.assert_allclose(
                rot, [[0.0, 2.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 3.0]], atol=1.0e-12
            )
            with self.assertRaisesRegex(ValueError, "static scenery"):
                _static(package, 0, origin, other if parent is None else None)

    def test_encoded_matrices_include_only_visible_slots_and_reject_unexpected_visibility(self):
        from types import SimpleNamespace

        from native_foliage import ROOT
        from replay_scenery import read_scene

        origin = np.array([76.0, -23.0, 4.0])
        poses = np.zeros((3, 4, 4), dtype="<f8")
        poses[0] = np.eye(4)
        poses[0, 3, :3] = (origin + [0.0, 2.0, 0.0]) * 100.0 - ROOT
        poses[0, :3, :3] = [[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]
        v, faces = square()
        row = {
            "instances": 1,
            "component": "HierarchicalInstancedStaticMeshComponent",
            "copy_id": "canopy",
            "mesh": "panel",
        }

        def extract(rows):
            return read_scene(rows, lambda _: poses.tobytes(), origin, greece=False, forest=False)

        with (
            patch(
                "stagegen.extract.zen.Package",
                side_effect=lambda data: SimpleNamespace(exports=[None, data], export_bytes=bytes),
            ),
            patch("native_foliage.find_instances", return_value=(0, 3)),
            patch("native_foliage.mesh_corners", return_value=v * 100.0),
            patch("replay_scenery._asset", return_value=Mesh(v, faces)),
        ):
            actual, stats = extract([row])
            self.assertEqual(stats()["instances"], 1)
            np.testing.assert_array_equal(
                actual.blocked(np.zeros(3), np.array([[0.0, 4.0, 0.0], [4.0, 4.0, 0.0]])), [1, 0]
            )
            self.assertEqual(extract([])[1]()["instances"], 0)
            poses[-1, 0, 0] = 1.0
            for change in ({}, {"instances": 4}, {"component": "Unknown"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    extract([row | change])

    def test_unsupported_mesh_and_missing_alpha_are_conservative_and_counted(self):
        from replay_scenery import _asset

        v, faces = square()
        boxes, solid = set(), set()
        model = {"vertices": v * 100.0, "uv": np.zeros((4, 1, 2)), "sections": [{"faces": faces}]}
        with (
            patch("assets.native_mesh", side_effect=[ValueError(), model]),
            patch("driver_preview.colour", side_effect=ValueError()),
        ):
            self.assertIsNone(_asset("box", False, False, boxes, solid))
            mesh = _asset("triangle", False, False, boxes, solid)
            self.assertTrue(mesh.blocked(np.array([[-2.0, 0.0, 0.0]]), np.array([[4.0, 0.0, 0.0]]))[0])
        self.assertEqual(boxes, {"box"})
        self.assertEqual(solid, {("triangle", 0)})

    def test_dense_copies_and_repeated_targets_agree_across_trace_batches(self):
        v, faces = square()
        positions = np.tile([2.0, 0.0, 0.0], (2120, 1))
        world = scene(v, faces, positions, model=False)
        targets = np.tile([[4.0, 0.0, 0.0], [4.0, 5.0, 0.0]], (180, 1))
        np.testing.assert_array_equal(world.blocked(np.zeros(3), targets), np.tile([1, 0], 180))
