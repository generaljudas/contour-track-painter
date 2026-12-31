"""Synthetic Elatia checks without reading or installing any game content."""
from types import SimpleNamespace
import unittest

import numpy as np

import project  # configure the portable engine
from desert_relief import _bank_frame, valley_faces
from gravel_marks import groups_on_road, road_stones, stone_axes
from gravel_surface import PRIOR_WEAR, SUSTAINED_WEAR, PROFILE_ID, _elatia_tracks
from native_foliage import desert_detail


class GravelTests(unittest.TestCase):
    def test_wear_follows_width_and_station_across_sections(self):
        station = np.repeat(np.arange(2400.), 5)
        lateral = np.tile([-3., -1., 0., 1., 3.], 2400)
        fraction = .5+lateral/4.
        uv = np.zeros((len(station), 8))
        uv[:, 6] = .5+lateral/5.5
        bends = (np.array([0., 50., 75., 100., 2400.]), np.array([0., 0., -.9, 0., 0.]))
        for indices in (slice(None), slice(3792, 7659)):
            copy = uv[indices].copy()
            result = _elatia_tracks(copy, station[indices], bends, fraction[indices])
            if indices.start is None:
                original, colour = copy, result
            else:
                np.testing.assert_array_equal(copy, original[indices])
                np.testing.assert_array_equal(result, colour[indices])
        across = original[:, 4].reshape(-1, 5)
        np.testing.assert_allclose(across[:, 1]-across[:, 3], 2/5.5)
        alpha = (colour >> 24).reshape(-1, 5)
        self.assertGreaterEqual(alpha[:, 2].max(), 4)
        self.assertLessEqual(alpha.max(), 8)
        self.assertGreater(np.count_nonzero(alpha[:, 1] != alpha[:, 3]), 600)
        self.assertLess(alpha[:, 2].min(), 4)
        self.assertTrue((alpha[:, 0] <= alpha[:, 2]).all())
        self.assertTrue((colour & 0xffff == 0x8000).all())

    def test_only_sustained_bends_deepen_and_the_previous_mask_is_recoverable(self):
        s = np.arange(400.)
        uv = np.zeros((len(s), 8))
        uv[:, 6] = .5
        fraction = np.full(len(s), .5)
        def level(turn, current):
            return (_elatia_tracks(uv.copy(), s, (s, turn), fraction,
                                   wear_profile=SUSTAINED_WEAR if current else PRIOR_WEAR) >> 24).astype(int)

        flat = np.zeros(len(s))
        np.testing.assert_array_equal(level(flat, True), level(flat, False))
        bend = np.interp(s, [80., 160., 195., 275.], [0., .93, .93, 0.])
        old, new = level(bend, False), level(bend, True)
        self.assertEqual(new.max(), 10)
        self.assertLessEqual(old.max(), 8)
        self.assertTrue((new >= old).all())
        self.assertTrue((new[160:176] == 10).all())
        self.assertLessEqual(abs(np.diff(new)).max(), 1)
        np.testing.assert_array_equal(level(-bend, True), new)
        # A change in sign within the footprint must not get the same accent.
        bend[172:] *= -1
        self.assertLess(level(bend, True)[162], 10)

    def test_paired_wear_moves_smoothly_with_bends_across_render_splits(self):
        from gravel_surface import BRAKING_WEAR
        s = np.arange(480.)
        turn = np.sin(s/33.)
        station = np.repeat(s, 7)
        lateral = np.tile(np.arange(-3., 4.), len(s))
        uv = np.zeros((len(station), 8))
        uv[:, 6] = .5+lateral/5.5
        uv[:, 1] = station/4.05
        uv[:, 3], uv[:, 5] = .5+.5*uv[:, 1], station/100.
        uv[:, 7] = uv[:, 5]
        args = station, (s, turn), .5+lateral/5.
        baseline = _elatia_tracks(uv.copy(), *args, wear_profile=BRAKING_WEAR)
        part = slice(219, 2510)
        partial = uv[part].copy()
        new = _elatia_tracks(uv, *args)
        subset = _elatia_tracks(partial, station[part], (s, turn), args[-1][part])
        np.testing.assert_array_equal(partial, uv[part])
        np.testing.assert_array_equal(subset, new[part])
        # The loaded side of the turn receives the same peak. The
        # outside wheel leaves the older symmetric shoulder first.
        rows = (new >> 24).reshape(-1, 7).astype(float)
        np.testing.assert_array_equal(new[3::7], baseline[3::7])
        self.assertGreater(np.median(rows[turn > .75, 5]-rows[turn > .75, 1]), 3.)
        self.assertGreater(np.median(rows[turn < -.75, 1]-rows[turn < -.75, 5]), 3.)
        np.testing.assert_array_equal(rows[:, (0, -1)], 0.)
        np.testing.assert_array_equal(uv[:, 5], station/100.)
        np.testing.assert_array_equal(uv[:, 7], station/100.)
        lateral = uv.reshape(-1, 7, 8)
        np.testing.assert_allclose(np.diff(lateral[:, :, 4], axis=1), -1./5.5)
        np.testing.assert_allclose(np.diff(lateral[:, :, 6], axis=1), 1./5.5)
        offset = lateral[:, 3, 4]+lateral[:, 3, 6]-1.
        self.assertTrue(.05 < abs(offset).max() < .10)
        track = lateral[:, 3, 4]-.5
        self.assertGreater(np.median(track[turn > .75]), .12)
        self.assertLess(np.median(track[turn < -.75]), -.12)
        self.assertLess(abs(np.diff(track)).max(), .03)

    def test_braking_line_builds_before_an_apex_and_eases_on_exit(self):
        s = np.arange(300.)
        turn = np.interp(s, [70., 101., 121., 149., 163., 205.], [0., .32, .73, .95, .84, 0.])

        def level(profile, sign=1., fraction=.5):
            uv = np.full((len(s), 8), .5)
            return (_elatia_tracks(uv, s, (s, turn*sign), np.full(len(s), fraction),
                                   wear_profile=profile) >> 24).astype(int)

        before = level(SUSTAINED_WEAR)
        after = level(PROFILE_ID)
        self.assertEqual(before.max(), 10)
        self.assertEqual(after.max(), 12)
        self.assertGreater(after[121], before[121])
        self.assertLess(after[167], after[149])
        self.assertLessEqual(abs(np.diff(after)).max(), 1)
        np.testing.assert_array_equal(after, level(PROFILE_ID, -1.))
        np.testing.assert_array_equal(after[:100], before[:100])
        np.testing.assert_array_equal(after[198:], before[198:])
        np.testing.assert_array_equal(level(PROFILE_ID, fraction=1.2), 0)

    def test_decal_groups_shorten_at_bends_and_respect_gates(self):
        s = np.arange(1601.)
        a = np.cumsum(.045*np.sin(s*.055))
        xy = np.cumsum(np.column_stack((np.cos(a), np.sin(a))), axis=0)
        road = SimpleNamespace(station=s, width=np.full_like(s, 4.8), points=np.c_[xy, -s*.04])
        gates = [40., 1500.]
        rows = list(groups_on_road(road, gates))
        self.assertGreater(len(rows), 8)
        self.assertTrue(all(70 < r['station'] < 1490 and r['width'] < 4.8 for r in rows))
        self.assertTrue(all(3.8 < r['length'] <= 14.3 for r in rows))
        self.assertTrue(all(r['grade'] < 0 for r in rows))
        self.assertTrue(all(.85 < r['force'] < 1.02 for r in rows))
        self.assertGreater(np.ptp([r['curve'] for r in rows]), 3.)
        self.assertTrue(all(r['priority'] >= 2 for r in rows))
        np.testing.assert_array_equal([r['station'] for r in rows],
                                      [r['station'] for r in groups_on_road(road, gates)])
        self.assertFalse(list(groups_on_road(road, [0., 42.])))
        road.width[:] = 2.4
        self.assertFalse(list(groups_on_road(road, gates)))

    def test_only_autofill_pebbles_follow_the_final_surface(self):
        from camber_scenery import gravel_cells
        from gravel_marks import PEBBLES
        records = [dict(copy_id='mixed', mesh=PEBBLES[0],
                        placement_ids=['greece-soft-fill-v2-s-rock', 'manual', 'dune-edge-v2-rock']),
                   dict(copy_id='lane', mesh=PEBBLES[1], placement_ids=['gravel-stone-42']),
                   dict(copy_id='hand', mesh=PEBBLES[1], placement_ids=['manual']),
                   dict(copy_id='tree', mesh='tree', placement_ids=['greece-soft-fill-v2-tree'])]
        self.assertEqual(gravel_cells(records), {'mixed': [True, False, True], 'lane': [True]})

    def test_litter_endpoints_and_authored_placements(self):
        from unittest.mock import patch
        from camber_scenery import gravel_cells
        from ground_contact import LIMESTONE, LITTER, stone_contacts
        litter, rock = sorted(LITTER)[0], sorted(LIMESTONE)[0]
        rows = [dict(copy_id=name, mesh=name,
                     placement_ids=['manual', 'greece-soft-fill-v2-s-34']) for name in (litter, rock)]
        self.assertFalse(gravel_cells(rows))
        self.assertEqual(gravel_cells(rows, verge=True), {r['mesh']: [False, True] for r in rows})
        vertices = np.array([[.1, -.1, .007], [0., 0., -.011], [-.2, .1, .009]])
        parts = None, vertices, np.zeros(3, dtype=int), np.full(3, -.011)
        stone_contacts.cache_clear()
        self.addCleanup(stone_contacts.cache_clear)
        with patch('ground_contact._pieces', return_value=parts):
            np.testing.assert_array_equal(stone_contacts(rock), vertices[1:2])
            probes = stone_contacts(litter)
            np.testing.assert_array_equal(probes[0], vertices[1])
            np.testing.assert_array_equal(probes[1:, :2], vertices[:, :2])
            self.assertTrue(np.all(probes[1:, 2] == -.00125))

    def test_stones_contact_both_faces_of_a_banked_crest(self):
        from collections import Counter
        from camber_scenery import Ground
        from gravel_marks import seat_stones

        # A patch near the crease would bridge open air on the opposite side.
        xyz = np.array([[x, y, 0.] for x in (-1., 0., 1.) for y in (-1., 1.)])
        faces = np.array([[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 5, 4]])
        ground = Ground.__new__(Ground)
        ground._index(xyz[faces], .125-.34*np.abs(xyz[faces, 0]), whole_route=True)
        copies = np.stack([np.eye(4)]*3)
        anchors = np.array([[.01, 0., 0.], [.52, .2, 0.], [.1, 0., 0.]])
        roots = np.array([[x, y, 0.] for x in (-.12, .12) for y in (-.08, .08)])
        shift = ground.offsets(anchors)
        prior = shift.copy()
        counts = Counter()
        seat_stones(ground, roots, copies, anchors, [True, True, False], shift, counts)
        self.assertEqual(counts['stone_groups'], 2)
        self.assertEqual(counts['stone_groups_refitted'], 1)
        self.assertEqual(counts['stone_groups_narrowed'], 1)
        self.assertEqual(counts['unsupported_stones'], 0)
        np.testing.assert_allclose(prior, shift)
        np.testing.assert_array_equal(copies[2], np.eye(4))
        self.assertAlmostEqual(np.linalg.det(copies[1]), 1.)
        contacts = roots @ copies[:2, :3, :3] + anchors[:2, None, :]
        contacts[:, :, 2] += shift[:2, None]
        gaps = np.empty(8)
        ground.offsets(contacts.reshape(-1, 3), gaps=gaps)
        self.assertLessEqual(gaps.max(), .004)


class ReliefTests(unittest.TestCase):
    def test_valley_does_not_distort_the_survey_or_overlap_its_foot(self):
        vertices = np.array([[0., 0., 42.], [920., 0., 47.], [970., 0., 45.],
                             [1100., 700., 65.], [1300., 0., 24.]])
        copy = vertices.copy()
        far, uv = valley_faces(vertices, np.array([[1, 2, 3], [2, 3, 4]]), vertices[:1, :2])
        np.testing.assert_array_equal(far, [False, True])
        np.testing.assert_array_equal(vertices, copy)
        self.assertTrue(((uv >= 0.) & (uv <= 1.)).all())
        np.testing.assert_allclose(uv[4]-uv[0], [0., -1300./16600.])

    def test_cliff_rotation_reproduces_slope_without_stretch(self):
        source = _bank_frame(np.array([.2, .45]))
        for slope in ([-.5, .8], [.1, -1.4], [1., -.6]):
            dest = _bank_frame(np.array(slope))
            axes = source.T@dest
            self.assertAlmostEqual(np.linalg.det(axes), 1.)
            np.testing.assert_allclose(source@axes, dest, atol=1.e-9)

    def test_groundcover_fades_before_grass_without_shortening_trees(self):
        debris = desert_detail('/Game/Foliage/GroundCover/Greece/PlantDebri/SM_PlantDebri_01')
        grass = desert_detail('/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01')
        self.assertLess(debris[2], grass[1])
        self.assertLess(debris[1], debris[2])
        self.assertIsNone(desert_detail('/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'))
        self.assertIsNone(desert_detail('/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01'))

    def test_stones_stay_on_triangles_and_follow_a_changed_bank(self):
        from camber_scenery import Ground
        xyz = np.array([[0., -2., -.14], [0., 2., .14], [100., -2., -.14], [100., 2., .14]])
        tri = np.array([[0, 1, 2], [1, 3, 2]])
        u = np.array([0., 1., 0., 1.])
        pos, axes, scale, species = road_stones(xyz, tri, u, 100.)
        self.assertTrue(650 < len(pos) < 1100)
        self.assertEqual(set(species), {0, 1})
        self.assertTrue((np.abs(pos[species == 1, 1]) > 1.36).all())
        self.assertTrue(((scale >= .68) & (scale <= 1.75)).all())
        np.testing.assert_array_equal(road_stones(xyz, tri, u, 100.)[0], pos)
        self.assertGreater(np.median(np.abs(pos[:, 1])), 1.2)
        self.assertTrue((np.abs(pos[:, 1]) <= 2.).all())
        np.testing.assert_allclose(pos[:, 2], .07*pos[:, 1], atol=1.e-12)
        np.testing.assert_allclose(np.linalg.det(axes), 1., atol=1.e-12)

        ground = Ground.__new__(Ground)
        ground._index(xyz[tri], -.11*xyz[tri, 1], whole_route=True)
        up = np.empty_like(pos)
        dz = ground.offsets(pos, normals=up)
        np.testing.assert_allclose(pos[:, 2]+dz, -.04*pos[:, 1], atol=1.e-12)
        new = stone_axes(axes[:, 0]*scale[:, None], up)
        np.testing.assert_allclose(up[:, 1]/up[:, 2], .04)
        np.testing.assert_allclose(np.linalg.det(new), 1., atol=1.e-12)
        np.testing.assert_allclose(np.sum(up*new[:, 0], axis=1), 0., atol=1.e-12)

    def test_uneven_limestone_rim_uses_the_top_facet(self):
        from desert_relief import _support_slope

        edge = np.array([[-2., -1., .4], [2., -1., .8], [0., 2., 1.2],
                         [-1., 1., -.8], [1., 1., -.9]])
        slope = _support_slope(edge)
        depth = edge[:, :2]@slope - edge[:, 2]
        np.testing.assert_allclose(depth[:3], -.8, atol=1.e-12)
        self.assertTrue((depth[3:] > 0.).all())
        np.testing.assert_allclose(_support_slope(edge[::-1]), slope)

    def test_bank_changes_never_lift_a_ledge_by_its_distant_pivot(self):
        from unittest.mock import patch
        from desert_relief import settle_wall

        edge = np.array([[0., 1., -.185], [-2., -1., .009], [1., 2., -.44]])
        def sample(xyz, *, gaps):
            gaps[:] = xyz[:, 2]
        with patch('desert_relief._outline', return_value=(None, edge)):
            ground = SimpleNamespace(offsets=sample)
            dz = settle_wall('test', ground, np.zeros(3), np.eye(3))
            self.assertAlmostEqual(dz, -.084)
            self.assertEqual(settle_wall('test', ground, [0., 0., -.1], np.eye(3)), 0.)

    def test_ledge_avoids_a_tape_midpoint_and_escape_path(self):
        from desert_relief import _clear_dressing

        layout = dict(people=[], marshals=[], signs=[], runners=[[12., 0., 1.]],
                      tape=[[[-30., 0., 1.], [2., 0., 1.]]])
        self.assertFalse(_clear_dressing(np.array([[-12., .15]]), layout))
        self.assertFalse(_clear_dressing(np.array([[7., 0.]]), layout))
        self.assertTrue(_clear_dressing(np.array([[6., 11.]]), layout))

    def test_bank_footprint_rejects_a_gully_or_missing_ground(self):
        from unittest.mock import patch
        from desert_relief import _fitted_axes

        t = np.linspace(0., 2.*np.pi, 100)
        edge = np.column_stack([3*np.cos(t), np.sin(t), np.zeros(len(t))])
        def fit(heights):
            with patch('ground_sampling.sample_heights', side_effect=heights):
                return _fitted_axes(edge, np.eye(3), np.array([0., .6]), 1., np.zeros(3),
                                    np.array([0., 1.]), None)
        self.assertIsNone(fit(lambda _, xy: -xy[:, 1]))
        self.assertIsNone(fit(lambda _, xy: np.full(len(xy), np.nan)))
        np.testing.assert_allclose(fit(lambda _, xy: .8*xy[:, 1]),
                                   _bank_frame(np.array([0., .8])), atol=1.e-12)

    def test_bank_sites_need_a_low_toe_and_clear_the_gates(self):
        from unittest.mock import patch
        from desert_relief import _cuts
        from greece_soft_fill import _RoadProfiles

        s = np.arange(401.)
        track = SimpleNamespace(station=s, width=np.full_like(s, 5.), info={},
                                points=np.c_[s, s*0., s*0.],
                                road={'road_right': np.tile([0., 1.], (len(s), 1))})
        road = _RoadProfiles(track, measure=False)
        def cuts(rise):
            def sample(ground, xy, *, gradients):
                gradients[:] = [0., .45]
                return (xy[:, 1]-2.5)*.45+rise
            with patch('ground_sampling.sample_heights', side_effect=sample):
                return list(_cuts(road, None, [40., 340.], np.random.default_rng(0)))
        good = cuts(0.)
        self.assertTrue(good)
        self.assertTrue(all(68. <= c[0] <= 312. and c[1] == 1 for c in good))
        self.assertFalse(cuts(1.2))  # a tempting slope high above the lane
        self.assertFalse(cuts(-2.))

    def test_exposed_foot_must_stay_near_the_bank_and_off_every_arm(self):
        from unittest.mock import patch
        from scipy.spatial import cKDTree
        from desert_relief import _seat_cut, FACE
        from greece_soft_fill import _RoadProfiles

        s = np.arange(201.)
        track = SimpleNamespace(station=s, width=np.full_like(s, 5.), info={},
                                points=np.c_[s, s*0., s*0.],
                                road={'road_right': np.tile([0., 1.], (len(s), 1))})
        track.index = cKDTree(track.points[:, :2])
        road = _RoadProfiles(track, measure=False)
        points = np.c_[np.linspace(92., 108., 100), np.full(100, 3.7), np.linspace(-.2, .68, 100)]
        def fit(delta, height=0., protected=None):
            with patch('ground_sampling.sample_heights', return_value=np.full(100, height)):
                return _seat_cut(None, road, (100., 1), FACE, points+delta, protected, None)
        self.assertGreater(fit([0., 0., 0.]), 0.)
        self.assertIsNone(fit([0., 3., 0.]))
        self.assertIsNone(fit([0., -.7, 0.]))
        self.assertIsNone(fit([0., 0., 1.], height=1.))
        self.assertIsNone(fit([30., 0., 0.]))
        self.assertIsNone(fit([0., -7.4, 0.]))
        self.assertIsNone(fit([0., 0., 0.], protected=cKDTree([[93., 4.]])))

    def test_similar_cuts_need_more_space_even_across_a_hairpin(self):
        from desert_relief import _spaced, FACE, LEDGE

        centres = [(np.zeros(2), 20., FACE, 300.)]
        def available(path, s, distance):
            return _spaced(centres, np.array([distance, 0.]), s, path)
        self.assertFalse(available(FACE, 160., 125.))
        self.assertFalse(available(FACE, 600., 56.))
        self.assertTrue(available(FACE, 600., 61.))
        self.assertFalse(available(LEDGE, 330., 25.))
        self.assertFalse(available(LEDGE, 650., 18.))
        self.assertTrue(available(LEDGE, 340., 25.))

    def test_distant_references_share_a_frame_outside_the_corridor(self):
        from desert_relief import distant_sites, FOOTHILL, DISTANT
        for extent in (50., 1100., 5400.):
            rim = np.array([[0., -extent, 300.], [0., extent, 350.]])
            placements = list(distant_sites(rim, 5))
            self.assertEqual(placements, list(distant_sites(rim, 5)))
            self.assertNotEqual(placements, list(distant_sites(rim, 6)))
            self.assertEqual(len(placements), 20)
            for i in range(0, 20, 5):
                a, b, c, end, foot = placements[i:i+5]
                self.assertEqual([p['mesh'] for p in (a, b, c, end)], [DISTANT+x for x in ('03', '04', '12', '11')])
                self.assertEqual(foot['mesh'], FOOTHILL)
                axes = np.array(foot['axes'])
                for p in (a, b, c, end):
                    self.assertEqual(p['height_scale'], 1.2*foot['height_scale'])
                    self.assertEqual(p['axes'], foot['axes'])
                    self.assertEqual(p['scale'], foot['scale'])
                    self.assertEqual(p['position'], a['position'])
                self.assertGreater(np.linalg.norm(a['position'][:2]), extent+1000.)
                self.assertAlmostEqual(np.linalg.det(axes), 1.)
                # Reconstruct the relative offset from the transformed pivots.
                local = (np.array(foot['position'])-a['position'])@axes.T/a['scale']
                np.testing.assert_allclose(local, [-7029.3783, -7121.90003, 854.00583*foot['height_scale']])


class LightingTests(unittest.TestCase):
    def test_summer_replaces_calendar_and_preserves_clock_and_tail(self):
        import struct
        from desert_skyline import _summer, SUN_TRACK
        from stagegen.build.writers import _hdr_for
        from stagegen.extract.unversioned import Reader
        fields = [*range(0, 84, 2), 115, 267, 268, 270, 271, 272, 462]
        old = bytearray(11450)
        old[:96] = _hdr_for(fields, [25, 269, 307])
        old[96:212] = bytes(range(116))
        struct.pack_into('<d', old, 212, 1.5)
        struct.pack_into('<ddiii', old, 228, 52.28, -3.4, 2025, 11, 3)
        old[9975:9981] = bytes([1, 5, 0, 0, 0, 56])
        changed = _summer(bytes(old))
        reader = Reader(changed)
        self.assertEqual(reader.header_full(), (sorted(fields+[114, 269, 443]), [25, 307]))
        self.assertEqual(changed[reader.p:reader.p+116], bytes(range(116)))
        self.assertIn(struct.pack('<dddiii', *SUN_TRACK), changed)
        self.assertEqual(changed[-1475:], old[-1475:])
        old[9975] = 0
        with self.assertRaises(ValueError):
            _summer(bytes(old))

    def test_blend_appends_to_existing_effect_only_on_known_layout(self):
        import struct
        from desert_skyline import _post_settings
        from stagegen.build.writers import _hdr_for
        from stagegen.extract.unversioned import Reader
        expected = [30, 40, 41, 42, 65, 67, 74, 77, 78, 80, 81, 84, 98, 104, 107, 108, 110, 123, 125,
                    126, 188, 189, 192, 196, 214, 284, 314, 315, 338, 348, 358, 370, 371, 383, 391,
                    393, 402, 415, 417, 419, 461, 462, 504]
        data = bytearray(228)
        data[:9] = _hdr_for([0, 7, 39, 47], [38])
        data[9:80] = _hdr_for(expected, [321, 389])
        data[80] = 1
        struct.pack_into('<f', data, 105, .5)
        struct.pack_into('<ff', data, 146, .474, .9)
        data[170:186] = (_hdr_for([0])+struct.pack('<i', 1)+_hdr_for([0, 1])
                         +struct.pack('<fi', 1., 53))
        data[186:] = bytes(range(42))
        result = _post_settings(bytes(data), -42)
        fields, zeros = Reader(result, 9).header_full()
        self.assertEqual(fields, sorted((set(expected)-{30, 284}) | {368, 369}))
        self.assertEqual(zeros, [321, 389])
        self.assertEqual(struct.unpack_from('<i', result, 171)[0], 2)
        self.assertEqual(result[175:185], data[176:186])
        self.assertEqual(result[185:195], _hdr_for([0, 1])+struct.pack('<fi', 1., -42))
        self.assertEqual(result[195:], data[186:])
        with self.assertRaises(ValueError):
            _post_settings(bytes(data), 42)
        with self.assertRaises(ValueError):
            _post_settings(result, -42)
        data[80] = 0
        with self.assertRaises(ValueError):
            _post_settings(bytes(data), -42)
