"""Dressing settings, saved identity and planning without a game installation."""
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

import project  # Load the bundled reader.
from collaboration import merge
from dressing_layout import clears_dressing, clears_views, read_layout
from dressing_native import _fields, replace_unique
from stage_dressing import SEED, adapt_layout, banks, defaults, obstacles, reactions, validate
from stagegen.build.writers import _hdr_for
from stagegen.extract.unversioned import Reader


class DressingTests(unittest.TestCase):
    def test_batched_tape_screen_matches_each_fitted_pole_on_both_banks(self):
        from dressing_cells import _clear_tape_offsets, clearance_index
        from stage_dressing import survey_frame

        stations = np.linspace(0., 100., 101)
        track = SimpleNamespace(station=stations, points=np.column_stack(
            (stations, 7*np.sin(stations/21.), stations/10)))
        _, _, xy = survey_frame(track)
        posts = 43.75 + np.arange(-2, 3)*5.23
        origin = np.array([2345.678, -8172.125, 19.])
        offsets = np.array([4.32, 4.12, 4.63, 5., 5.34])
        for side in (-1, 1):
            fitted = np.array([[((origin + np.r_[xy(s, side * gap), 1.]) - origin)[:2]
                                for s in posts] for gap in offsets])
            # Reject the first and last choices at different poles. Keep
            # the original preference order, including the closer second run.
            obstacles = np.array([[*fitted[0, 4], .10], [*fitted[4, 1], .10]])
            check = clearance_index(obstacles)

            def inspect(points):
                np.testing.assert_array_equal(points, fitted)
                return check(points)

            expected = [gap for gap, run in zip(offsets, fitted) if min(check(run)) >= 0]
            actual = _clear_tape_offsets(posts, side, offsets, xy, origin, inspect)
            np.testing.assert_array_equal(actual, expected)
            np.testing.assert_array_equal(actual, offsets[1:-1])
            empty = _clear_tape_offsets(posts, side, offsets[:0], xy, origin, inspect)
            self.assertEqual(len(empty), 0)

    def test_tape_guides_bends_without_a_crowd_and_retries_the_other_bank(self):
        from tape_planner import plan_tape
        sites = []

        def fit(s, side, spacing):
            if side < 0 or spacing > 5:
                return False
            sites.append((s, side, spacing))
            return True

        plan_tape(40, 550, lambda s: 32 if abs(s-240) < 5 else 0, 'auto', [], fit)
        self.assertTrue(any(abs(s-240) < 5 for s, _, _ in sites))
        # One bend on an open, level straight needs a cue at the bend.
        self.assertEqual(len(sites), 1)
        for s, side, spacing in sites:
            self.assertGreater(s-2*spacing, 40)
            self.assertLess(s+2*spacing, 550)
            self.assertEqual(side, 1)

    def test_tape_prioritizes_actual_crowds_and_keeps_one_run_per_site(self):
        from tape_planner import plan_tape
        sites = []
        groups = [(89, -1, 4), (90, -1, 19), (90, 1, 8)]
        missed = plan_tape(40, 132, lambda s: 0, 'auto', groups,
                           lambda s, side, step: sites.append((s, side)) or True)
        self.assertEqual(sites[:2], [(90, -1), (90, 1)])
        self.assertEqual(len(sites), 2)
        self.assertEqual(missed, 0)

    def test_road_grade_does_not_change_which_bank_falls_away(self):
        from tape_planner import bank_profile, exposed_bank
        from test_replay_cameras import route
        for bank, side in ((-.25, 1), (.25, -1), (0., 0)):
            track = route(length=250, grade=.12, bank=bank)
            stations, falls = bank_profile(track, 10., 235.)
            self.assertEqual({exposed_bank(*row) for row in falls}, {side})

    def test_tape_prefers_drop_even_when_the_bend_or_blockage_favors_uphill(self):
        from tape_planner import bank_profile, plan_tape
        from test_replay_cameras import route
        for side in (1, -1):
            track = route(length=550, bank=-side*.3)
            profile = bank_profile(track, 40, 525)
            sites = []
            def fit(s, sg, step):
                self.assertEqual(sg, side)
                if 190 < s < 210:
                    return False
                sites.append(s)
                return True
            plan_tape(40, 525, lambda s: side*(32 if 190 < s < 210 else 14),
                      'auto', [], fit, profile)
            self.assertGreater(len(sites), 4)
            self.assertLess(max(np.diff([40, *sorted(sites), 525])), 115)

    def test_uphill_crowd_does_not_replace_drop_markers(self):
        from tape_planner import plan_tape
        profile = ([40., 170.], np.array([[-1., 2.], [-1., 2.]]))
        sites = []
        plan_tape(40, 170, lambda s: 34 if 78 < s < 84 else 0, 'auto',
                  [(81, -1, 14), (132, -1, 3)],
                  lambda s, side, step: sites.append((s, side)) or True, profile)
        self.assertEqual([s for s, side in sites if side == -1], [81])
        self.assertTrue(any(side == 1 and abs(81-s) <= 5 for s, side in sites))

    def test_sequence_cleanup_distinguishes_gameplay_from_background_actors(self):
        from sequence_scenery import scenery
        names = ['BC_GantryWales_C_1', 'BC_Marshal_C_5', 'BC_MarshalStartEndSequenceDoc_C_1',
                 'BC_StopMarshalStartSequence_C_1', 'BC_CrowdManagedAmbientSound_C_1',
                 'BC_CrowdSystemSpawnerBakedActor_C_1', 'StartTrigger1_GEN_VARIABLE_1']
        pk = SimpleNamespace(exports=[SimpleNamespace(name=n) for n in names])
        refs = range(1, len(names)+1)
        self.assertEqual(scenery(pk, refs, fitted=True), {1, 2})
        self.assertEqual(scenery(pk, refs, fitted=False), {1, 2, 5, 6})

    def test_spectators_can_stand_below_the_road_but_must_see_it(self):
        from stage_dressing import spectator_height
        from test_replay_cameras import route
        below, above = np.array([50., -6.]), np.array([50., 6.])
        self.assertAlmostEqual(spectator_height(route(bank=.12), below), -.72)
        self.assertAlmostEqual(spectator_height(route(bank=.35), above), 2.1)
        self.assertIsNone(spectator_height(route(bank=.35), below))
        self.assertIsNone(spectator_height(route(bank=.22), np.array([50., -8.])))

    def test_flat_foothold_cannot_hide_a_drop_on_either_side(self):
        from stage_dressing import spectator_height
        from test_replay_cameras import route
        track = route()
        for edge in (4.9, 6.3):
            def ground(x, y):
                return (-.95 if abs(y) > edge else 0.), 0.
            with self.subTest(edge=edge), patch.object(track.ground, 'sample', ground):
                self.assertIsNone(spectator_height(track, np.array([50., 6.])))

    def test_course_follows_timing_and_preserves_authored_gates(self):
        from course_markings import GANTRY, plan
        from test_replay_cameras import route
        track = route(length=320)
        track.key = 'lidar-0123456789ab'
        timing = [40., 100., 180., 250.]
        feet = np.array([[-4., 0., 0.], [4., 0., 0.]])
        beam = np.array([[-3.5, 0., 4.], [3.5, 0., 4.], [0., .1, 4.5]])
        mesh = (feet, beam, np.array([[0, 1, 2]]))
        with patch('course_markings._gantry_geometry', return_value=mesh):
            course = plan(track, timing, [])
            arches = [o for o in course if o['placement']['asset'] == GANTRY]
            self.assertEqual([o['station_m'] for o in arches], [40., 250.])
            self.assertEqual([o['axes'][1][0] for o in arches], [1., -1.])
            self.assertTrue(all(o['clearance_m'] >= 3. for o in arches))
            self.assertEqual(len({o['placement']['id'] for o in course}), len(course))
            blocked = [dict(asset='/Game/Props/Building', scale=1., x=40., y=-4.)]
            with self.assertRaisesRegex(ValueError, 'No clear start gate'):
                plan(track, timing, blocked)
            beam[:, 2] = 2.
            ids = {o['placement']['id'] for o in plan(track, timing, [])}
            for label in ('start', 'flying-finish', 'finish-warning', 'stop-control'):
                self.assertNotIn('course-' + label + '-gantry', ids)
                for side in ('left', 'right'):
                    self.assertIn(f'course-{label}-{side}', ids)
            with patch('hafren_dressing.poses', return_value={'existing': {}}):
                self.assertEqual(plan(track, timing, []), [])

    def test_reuse_checks_people_escape_space_and_whole_ribbons(self):
        layout = dict(people=[[0, 0, 0, 90]], runners=[[20, 0, 0, 0]],
                      marshals=[[40, 0, 0, 0]], signs=[[60, 0, 0, 0]],
                      tape=[[[80, 0, 1], [86, 0, 2]]])
        for x in (1.5, 25, 40, 60, 83):
            with self.subTest(x=x):
                self.assertFalse(clears_dressing(layout, np.array([[x, 0., 1.]])))
        self.assertTrue(clears_dressing(layout, np.array([[83., 2., 1.], [5., 2., 2.]])))

    def test_installed_cuts_check_camera_positions_and_road_sight_lines(self):
        line = np.array([[i / 2, 0., 0.] for i in range(101)])
        views = [(0., np.array([0., 5., 3.])), (10., np.array([10., -30., 5.]))]
        for prop in ([0., 6.5, .1], [4., 2.5, .3], [20., -15., .4], [40., -26., 18.]):
            with self.subTest(prop=prop):
                self.assertFalse(clears_views(views, line, np.array([prop])))
        self.assertTrue(clears_views(views, line, np.array([[10., 40., 19.], [25., 2., .5]])))

    def test_preview_rejects_changed_native_data(self):
        with self.assertRaisesRegex(ValueError, 'dressing cell changed'):
            read_layout({'cells':[dict(copy_id='one', sha256='0' * 64)]},
                        [0, 0, 0], lambda _: b'changed')

    def test_only_supported_settings(self):
        validate(None)
        for key in ('sparse', 'auto', 'dense'):
            validate(dict(defaults(), density=key, tape=False))
        for value in (True, {}, 'dense', dict(defaults(), density='custom'),
                      dict(defaults(), tape=1), dict(defaults(), officials=None),
                      dict(defaults(), seed=23)):
            with self.assertRaises(ValueError):
                validate(value)

    def test_old_draft_off_and_collaboration_preserves_target(self):
        old = dict(format='elatia-painter/1', stage='lidar-0123456789ab',
                   revision='x', added=[], removed=[])
        new = dict(old, stage_dressing=defaults())
        for target, source in ((old, new), (new, old)):
            combined = merge(old, target, source)
            self.assertEqual(combined['project'], target)
            self.assertEqual(combined['summary']['kept_settings'], ['stage_dressing'])
        with self.assertRaises(ValueError):
            merge(old, old, dict(new, stage_dressing={'untrusted': True}))

    def test_test_window_cannot_receive_dressing(self):
        from new_stage_cook import _inputs
        t = SimpleNamespace(level='ContourLidar0123456789ab',
                            road=dict(surface='fine_gravel', station=[0., 100.]), instances={},
                            metadata={'test_window':{'from_m':25.,'to_m':40.}})
        with self.assertRaisesRegex(ValueError,'full LiDAR'):
            _inputs(dict(stage_dressing=defaults()),t)

    def test_density_repeatability_and_timing_limits(self):
        def zones(density):
            return list(banks(16, 6041, 6161, lambda s: 9., np.random.default_rng(SEED), density))
        self.assertLess(len(zones('sparse')), len(zones('auto')))
        self.assertLess(len(zones('auto')), len(zones('dense')))
        self.assertEqual(zones('dense'), zones('dense'))
        self.assertEqual(list(reactions(16, 70, 'dense', True)), [])
        self.assertEqual(len(list(banks(16, 70, 90, None, None, 'sparse'))), 1)
        for officials in (True,False):
            opportunities = list(reactions(16, 6041, 'dense', officials))
            self.assertEqual(any(k=='signs' for k,*_ in opportunities), officials)
            self.assertEqual(any(k=='marshals' for k,*_ in opportunities), officials)
            for kind, station, side, lead in opportunities:
                self.assertGreater(station-lead,16.)
                self.assertLess(station+32+14,6041.)
                if kind=='signs':
                    self.assertLess(station+32+405,6041.)

    def test_bank_prefers_inside_of_bend(self):
        for sign in (1, -1):
            zones = list(banks(16., 2000., 2120., lambda s: sign*12, np.random.default_rng(SEED), 'sparse'))
            self.assertTrue(all(side == sign for _,side in zones[2:]))

    def test_fast_approach_excludes_only_the_outside_and_extends_past_turn_in(self):
        from stage_dressing import viewing_exclusions
        s = np.arange(241.)
        for side in (-1, 1):
            # The centreline crosses the +/-180 degree heading boundary.
            angle = np.radians(175 + side * np.clip((s-110) * 2, 0, 70))
            points = np.c_[np.cumsum(np.cos(angle)), np.cumsum(np.sin(angle))]
            track = SimpleNamespace(station=s, points=points)
            excluded = viewing_exclusions(track, ([0., 240.], np.zeros((2, 2))))
            for at in (105, 115, 141, 161):
                self.assertTrue(excluded(at, -side))
                self.assertFalse(excluded(at, side))
            self.assertTrue(excluded(210, -side))
            self.assertFalse(excluded(235, -side))
            self.assertFalse(excluded(50, -side))

    def corner_mask(self, segments, length=500):
        from stage_dressing import viewing_exclusions
        s = np.arange(length + 1.)
        angle = sum(np.clip((s-start) / (end-start), 0., 1.) * degrees
                    for start, end, degrees in segments)
        points = np.cumsum(np.c_[np.cos(np.radians(angle)), np.sin(np.radians(angle))], axis=0)
        return viewing_exclusions(SimpleNamespace(station=s, points=points),
                                  ([0., length], np.zeros((2, 2))))

    def test_exit_remains_clear_on_inside_of_next_gentle_bend(self):
        # An easing counter-turn changes which bank is locally inside long
        # before a car running wide has recovered from the sharp turn.
        for side in (-1, 1):
            mask = self.corner_mask([(190, 240, 70*side), (250, 320, -28*side)])
            stations = np.array([205., 270., 315.])
            np.testing.assert_array_equal(mask(stations, -side), [True]*3)
            self.assertFalse(mask(stations, side).any())
            self.assertFalse(mask(440, -side))

    def test_linked_sharp_turns_keep_both_exits_clear_without_a_straight(self):
        for side in (-1, 1):
            mask = self.corner_mask([(60, 105, -24*side), (110, 175, 110*side),
                                     (180, 210, -55*side), (215, 245, 52*side)])
            self.assertTrue(mask(140, -side))
            self.assertFalse(mask(140, side))
            for at in (193, 226):
                self.assertTrue(mask(at, -side))
                self.assertTrue(mask(at, side))
            self.assertFalse(mask(460, -side))
            self.assertFalse(mask(460, side))

    def test_faster_entry_needs_more_space_after_the_same_turn(self):
        turn = (250, 285, 68)
        fast = self.corner_mask([turn])
        slow = self.corner_mask([(174, 236, -125), turn])
        self.assertTrue(fast(375, -1))
        self.assertFalse(slow(375, -1))
        self.assertTrue(slow(270, -1))

    def test_whole_group_excluded_when_one_person_straddles_the_exit(self):
        from stage_dressing import group_excluded
        mask = self.corner_mask([(60, 105, 24), (110, 175, -110)])
        track = SimpleNamespace(anchor=lambda s, x: (s, x, 4., None))
        safe = (350., 5., [350., 5.])
        self.assertFalse(group_excluded(track, mask, [safe]))
        for candidate in ((140., 5., [140., 5.]), (350., 5., [140., 5., 0.])):
            self.assertTrue(group_excluded(track, mask, [safe, candidate]))

    def test_final_bank_position_is_checked_again_after_fitting(self):
        from stage_dressing import spectator_height
        from test_replay_cameras import route
        track = route()
        point = np.array([50., 6.])
        self.assertIsNotNone(spectator_height(track, point))
        self.assertIsNone(spectator_height(
            track, point, excluded=lambda at, offset: 49.5 <= at < 50.5 and offset > 0))

    def test_short_linked_bend_and_gentle_approach(self):
        mask = self.corner_mask([(2, 30, 16), (35, 70, -62)], length=80)
        self.assertTrue(mask(55, 1))
        self.assertFalse(mask(55, -1))
        gentle = self.corner_mask([(60, 190, 40)])
        for side in (-1, 1):
            self.assertFalse(gentle(np.arange(500), side).any())

    def test_drop_and_horizontal_escape_require_the_whole_bank(self):
        from stage_dressing import escape_lane, viewing_exclusions
        from test_replay_cameras import route
        track = route()
        excluded = viewing_exclusions(track, ([0., 110.], np.array([[0., 2.], [0., 2.]])))
        self.assertTrue(excluded(45, 1))
        self.assertFalse(excluded(45, -1))
        lane = SimpleNamespace(sample=lambda x, y: (0., 0.) if abs(y) <= 3 else None)
        for side in (-1, 1):
            self.assertIsNotNone(escape_lane(track, lane, 40, side * 1.5))
            for gap in (None, (.24, 0.), (-.24, 0.), (0., .35)):
                with patch.object(track.ground, 'sample', side_effect=lambda x, y:
                                  gap if 4 < abs(y) < 4.6 else (0., 0.)):
                    self.assertIsNone(escape_lane(track, lane, 40, side * 1.5))

    def test_contact_box_uses_local_centimetres_and_the_group_root(self):
        from spectator_contact import _box, FIELDS
        r = Reader(_box(12, [30., -80., 7.]))
        self.assertEqual(r.header_full(), (FIELDS, []))
        self.assertEqual([r.f64() for _ in range(3)], [26., 26., 85.])
        self.assertEqual((r.u8(), r.i32()), (1, 12))
        self.assertEqual([r.f64() for _ in range(3)], [30., -80., 92.])
        self.assertEqual(r.u8(), 3)

    def test_clearance_inputs_include_cameras_and_plants(self):
        self.assertEqual(obstacles([], []).shape, (0, 3))
        item = dict(asset='/Game/Trees/Tree', x=1., y=2., scale=2., radius=1.)
        positions = obstacles([item], [SimpleNamespace(eye=[4.,5.,7.], targets=[])])
        np.testing.assert_allclose(positions, [[1.,2.,2.], [4.,5.,1.55]])

    def test_bank_on_a_distant_replay_ray_is_reserved(self):
        shot = SimpleNamespace(eye=np.array([0., 0., 8.]),
                               targets=np.array([[80., 11., -5.], [-70., 12., 3.]]))
        sites = obstacles([], [shot])
        for target in shot.targets:
            bank = .9 * target[:2]
            self.assertLess(np.min(np.linalg.norm(sites[:, :2] - bank, axis=1) - sites[:, 2]), -1.)
        self.assertGreater(np.min(np.linalg.norm(sites[:, :2] - [0., 8.], axis=1) - sites[:, 2]), 0.)

    def test_only_standard_autofill_pebble_patches_leave_room_for_tape(self):
        patches = [dict(id=f'greece-soft-fill-{n:07d}', asset=f'/Game/Props/Rocks/SM_PebblesMerge_0{n}',
                        x=float(n), y=2., scale=3., radius=1.) for n in range(3)]
        self.assertEqual(obstacles(patches, []).shape, (0, 3))
        for item in (dict(patches[0], scale=3.1), dict(patches[0], id='hand-placed'),
                     dict(patches[0], asset='/Game/Props/Rocks/SM_Limestone')):
            self.assertEqual(obstacles([item], []).shape, (1, 3))

    def test_copy_moves_only_the_displaced_person_and_preserves_the_original(self):
        from test_replay_cameras import route
        track = route()
        people = [[15., 5., -90.], [20., 5., -90.]]
        layout = dict(cells=[], people=people, tape=[[70., 1, 4.]], reactions=[[40., -1., 20.]],
                      signs=[[60., -4.]], shots=[dict(eye=[16., 7., 3.])])
        tree = dict(asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn01', x=15., y=5., scale=1.)
        self.assertIs(adapt_layout(track, layout, [], []), layout)
        moved = adapt_layout(track, layout, [tree], [tree])
        self.assertEqual(moved['relocated'], 1)
        self.assertEqual(moved, adapt_layout(track, layout, [tree], [tree]))
        self.assertEqual(moved['people'][1], people[1])
        self.assertEqual(layout['people'][0], [15., 5., -90.])
        self.assertGreater(np.linalg.norm(np.subtract(moved['people'][0][:2], [15., 5.])), 2.)
        for key in ('tape', 'reactions', 'signs', 'shots'):
            self.assertEqual(moved[key], layout[key])
        # A clear edit keeps the same positions but needs camera validation.
        clear = [dict(tree, y=20.)]
        self.assertEqual(adapt_layout(track, layout, clear, clear), dict(layout, relocated=0))

    def test_blocked_linked_site_or_full_bank_requires_a_new_plan(self):
        from test_replay_cameras import route
        track = route()
        layout = dict(cells=[['group', [[95., 7., 0., 0.]]]], people=[[15., 5., -90.]],
                      tape=[[70., 1, 4.]], reactions=[[40., -1., 20.]], signs=[[60., -4.]], shots=[])
        # Between poles, in a runner's path, beside a board and at an official.
        for x, y in ((72.6, 4.), (40., -6.), (60., -4.), (95., 7.)):
            edits = [dict(asset='/Game/Props/Marker', x=x, y=y, scale=1.)]
            self.assertIsNone(adapt_layout(track, layout, edits, edits))
        tree = dict(asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn01', x=15., y=5., scale=1.)
        with patch.object(track.ground, 'sample', return_value=None):
            self.assertIsNone(adapt_layout(track, layout, [tree], [tree]))

    def test_field_insertion_preserves_zero_mask_and_native_tail(self):
        blob = _hdr_for([1,6],[3])+struct.pack('<ii', 12, -4)+b'tail'
        r = Reader(blob)
        new = _fields(r, {1:('child',r.i32)}, insert=(4,struct.pack('<d',1.)))
        r = Reader(new)
        self.assertEqual(r.header_full(),([1,4,6],[3]))
        self.assertEqual((r.i32(),r.f64(),r.i32(),r.raw(4)),(12,1.,-4,b'tail'))
        with self.assertRaises(ValueError):
            _fields(Reader(new),{},insert=(3,b'X'))
        with self.assertRaises(ValueError):
            replace_unique(bytes(16), [0.], [2.])


if __name__ == '__main__':
    unittest.main()
