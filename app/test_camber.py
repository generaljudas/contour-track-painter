import unittest
import numpy as np

from camber_geometry import expanded_bounds, displacements, profile, verify_relief, Surface


class DraftRoadTests(unittest.TestCase):
    def test_preview_and_recovery_without_installation(self):
        from unittest.mock import patch
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import camber, imported_track, project, project_store, drafts, painter, workflow
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTOUR_DATA=str(root)))
        self.enterContext(patch.dict(project.STAGES))
        for module in (painter, drafts, workflow):
            self.enterContext(patch.object(module, 'DATA', root))
        key = imported_track.create_starter('hafren-ridge')['stage']
        state = project_store.get(key)
        doc = state['project']
        with patch('camber.registry', side_effect=AssertionError('unexpected installation lookup')):
            view = camber.dispatch('camber.preview', doc)
        self.assertEqual(len(view['rows'][0]), 19)
        self.assertEqual(view['stations'][0], -40.)
        self.assertAlmostEqual(view['length'], project.track(key).station[-1]-160.)
        with self.assertRaises(ValueError):
            camber.preview(dict(doc, revision='stale'))
        doc.update(far_away=dict(preset='elatia_360'), draft_camber=[dict(at=200,length=60,degrees=-4)])
        saved = drafts.create(doc, state['revision'], 'Draft banking')
        before = saved['draft']
        doc.update(far_away=dict(preset='forest_360'), draft_camber=[dict(at=200,length=60,degrees=5,width=9)])
        drafts.replace(doc, saved['revision'], before['id'], before['revision'])
        self.assertEqual(drafts.get(key, before['id'])['project'], doc)
        with self.assertRaises(ValueError):
            drafts.replace(doc, saved['revision'], before['id'], before['revision'])
        with self.assertRaises(ValueError):
            project.validate(dict(doc, draft_camber=[dict(at=200,length=60,degrees=19)]))


class InstalledRoadTests(unittest.TestCase):
    def test_repaint_inherits_the_installed_forest_gravel_mapping(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from banked_paint import Unbanked
        from camber import sha
        from gravel_surface import FOREST_LABEL, FOREST_PROFILE, VERSION

        trial = dict(version=VERSION, sections=[0, 1, 2], profile=FOREST_PROFILE, label=FOREST_LABEL)
        approved = dict(surface_trial=trial, road_section_sha256='mapped lane')
        parent_audit = dict(level='stage', game_build='build', ground_style=approved,
                            build_inputs=dict(surface_trial=VERSION, surface_profile=FOREST_PROFILE),
                            camber=dict(original=dict(world='world digest', collision='collision digest')))
        parent = SimpleNamespace(forward='forward', baked='baked', gates=[0, 100], audit=parent_audit)
        raw = b'cooked Forward including the horizon'
        archive = Mock()
        archive.read.return_value = raw
        ground = dict(transition=dict(triangles=dict(road=8)), road_section_sha256='unmapped lane')
        audit = dict(level='stage', game_build='build', test_window=False, omitted_placement_ids=[],
                     timing_gates_m=parent.gates, horizon=dict(preset='forest_360'), ground_style=ground,
                     container_roles={'w': 'world', 'p': 'paint'},
                     container_chunks={'w': {'forward': 'world digest', 'baked': 'collision digest'},
                                       'p': {'forward': sha(raw)}})

        with patch('gravel_surface.apply', return_value=(b'mapped gravel', 'mapped lane')) as apply:
            # Older installations (even after refreshing their hills) retain the original shoulder blend.
            base = Unbanked(parent, '.', audit)
            self.assertEqual(base.original('paint', 'forward', archive), ('paint', b'mapped gravel'))
            apply.assert_called_once_with(raw, ground, forest=True, wear=False, wear_profile=FOREST_PROFILE)
            apply.reset_mock()

            # The full cook has already written the installed cut before terrain paint and the horizon.
            approved['forest_cuttings'] = True
            with self.assertRaisesRegex(ValueError, 'cutting recipe'):
                Unbanked(parent, '.', audit)
            ground.update(approved)
            base = Unbanked(parent, '.', audit)
            self.assertEqual(base.original('paint', 'forward', archive), ('paint', raw))
            apply.assert_not_called()
            ground['road_section_sha256'] = 'other lane'
            with self.assertRaisesRegex(ValueError, 'lane has changed'):
                base.original('paint', 'forward', archive)
            ground['surface_trial'] = dict(trial, profile='other surface')
            with self.assertRaisesRegex(ValueError, 'forest gravel surface'):
                base.original('paint', 'forward', archive)
            del approved['forest_cuttings']
            with self.assertRaisesRegex(ValueError, 'cutting recipe'):
                Unbanked(parent, '.', audit)

    def test_gravel_refit_is_only_offered_to_older_banked_profiles(self):
        from camber import _needs_gravel_shading
        from gravel_surface import BLEND_PROFILE, WEAR_PROFILES, FOREST_PROFILE
        for profile in (*WEAR_PROFILES, BLEND_PROFILE, FOREST_PROFILE, None, 'other'):
            audit = dict(ground_style=dict(surface_trial=dict(profile=profile)))
            self.assertFalse(_needs_gravel_shading(audit))
            audit['camber'] = dict(edits=[], verge_fit=True)
            self.assertFalse(_needs_gravel_shading(audit))
            audit['camber']['edits'].append(dict(at=800, length=60, degrees=8))
            self.assertEqual(_needs_gravel_shading(audit), profile in (*WEAR_PROFILES, BLEND_PROFILE, FOREST_PROFILE))
            audit['camber']['gravel_shading'] = 1
            self.assertFalse(_needs_gravel_shading(audit))

    def test_legacy_verge_requires_exact_repair_and_same_footprint(self):
        from unittest.mock import Mock, patch
        from banked_paint import verify_verge_repair

        parent = Mock(forward='road')
        parent.archive.return_value.read.return_value = b'installed'
        parent.original.return_value = ('paint', b'original')
        old = [b'lane', b'edge', b'fade']
        fixed = [b'lane', b'new edge height', b'new fade height']
        candidate = [b'lane with seams', *fixed[1:]]
        change = object()
        def vertices(z):
            return dict(position=np.array([[1., 2., z]]), color=np.zeros(4), uv=np.zeros(8))
        prior, after = vertices(0.), vertices(.2)
        with patch('camber_geometry.visual', return_value=(b'repaired', 2)) as fit, \
                patch('camber_geometry.sections', side_effect={b'installed':old, b'repaired':fixed}.__getitem__), \
                patch('elatia_road_shoulder.attrs', side_effect=lambda p: prior if p in old else after), \
                patch('cook.arrays', return_value=(None, [0,1,2])):
            verify_verge_repair(parent, change, candidate)
            fit.assert_called_once_with(b'original', change, paint=True)
            for i in (1, 2):
                wrong = candidate.copy()
                wrong[i] = old[i]
                with self.assertRaises(ValueError):
                    verify_verge_repair(parent, change, wrong)
            for field in ('position', 'color', 'uv'):
                after = vertices(.2)
                after[field].flat[0] += .01
                with self.assertRaises(ValueError):
                    verify_verge_repair(parent, change, candidate)

    def test_unbanked_grass_checks_the_whole_survey_and_sand(self):
        from camber_scenery import Ground, fit_roots, seat_cells
        from ground_contact import FIELD_GRASS
        from collections import Counter
        from types import SimpleNamespace
        from unittest.mock import patch
        tri = np.array([[[-1., -1., .4], [1., -1., -.4], [0., 1., 0.]]])
        ground = Ground.__new__(Ground)
        ground._index(tri, np.zeros((1,3)), whole_route=True)
        shape = SimpleNamespace(roots=np.array([[.4,0.,0.],[-.4,0.,0.]]), radius=.4, height=.25)
        shifts = np.zeros(1)
        counts = Counter()
        poses = np.eye(4)[None]
        fit_roots(ground, shape, poses, np.zeros((1,3)), np.ones(1,bool), shifts, counts)
        self.assertEqual(counts['reseated'], 1)
        self.assertEqual(counts['roots_checked'], 2)
        self.assertAlmostEqual(np.linalg.det(poses[0, :3, :3]), 1.)
        tiny = np.eye(4)[None]
        tiny[0, :3, :3] *= .01
        tiny_shift = np.zeros(1)
        fit_roots(ground, shape, tiny, np.array([[0., 0., -.1]]), np.ones(1,bool), tiny_shift, Counter())
        self.assertGreaterEqual(tiny_shift[0]-.1, -.22*shape.height*.01)
        with patch.object(Ground, 'visible', return_value=ground), \
                patch('camber_scenery.dress', return_value=b'fitted'):
            cells = [('level/cell.umap', b'old', [], b'id'), ('level/other.umap', b'keep', [], b'id2')]
            seat_cells(None, [dict(copy_id='cell',mesh=FIELD_GRASS)], cells, lambda _:None)
            self.assertEqual(cells[0][1], b'fitted')
            self.assertEqual(cells[1][1], b'keep')
            with self.assertRaises(ValueError):
                seat_cells(None, [dict(copy_id='lost',mesh=FIELD_GRASS)], cells, lambda _:None)

    def test_only_generated_welsh_bank_tufts_follow_a_steep_plane(self):
        from collections import Counter
        from types import SimpleNamespace
        from camber_scenery import Ground, fit_roots, slope_cells
        from native_foliage import FOREST_GRASS
        from forest_fill import MARK

        ids = ['manual', MARK+'slope1-17', MARK+'bank1-43']
        records = [dict(copy_id='mixed', mesh=FOREST_GRASS, placement_ids=ids),
                   dict(copy_id='other', mesh='/another/grass', placement_ids=ids)]
        flags = slope_cells(records)
        self.assertEqual(flags, {'mixed': [False, True, False]})
        surface = Ground.__new__(Ground)
        tri = np.array([[[-6., -6., -18.], [6., -6., 18.], [0., 6., 0.]]])
        surface._index(tri, np.zeros((1, 3)), whole_route=True)
        roots = np.array([[.42, .1, 0.], [-.42, .1, 0.], [0., -.2, 0.]])
        shape = SimpleNamespace(roots=roots, radius=.45, height=.33)
        poses = np.tile(np.eye(4), (3, 1, 1))
        positions = np.zeros((3, 3))
        counts = Counter()
        shifts = np.zeros(3)
        fit_roots(surface, shape, poses, positions, np.ones(3, bool), shifts, counts,
                  steep=np.array(flags['mixed']))
        self.assertEqual(counts['unresolved'], 0)
        np.testing.assert_array_equal(poses[0], poses[2])
        self.assertGreater(np.linalg.norm(poses[1, 0, :3]), np.linalg.norm(poses[0, 0, :3]))
        self.assertAlmostEqual(np.linalg.det(poses[1, :3, :3]), 1.)
        planted = roots @ poses[1, :3, :3]
        clearance = planted[:, 2]+shifts[1]-3.*planted[:, 0]
        self.assertTrue((abs(clearance) < .025).all())

    def test_welsh_bank_tuft_can_span_a_crest_without_burying_the_centre(self):
        from collections import Counter
        from types import SimpleNamespace
        from camber_scenery import Ground, fit_roots

        # The ridge drops 10 cm across the footprint, with a root at the apex.
        ground = Ground.__new__(Ground)
        triangles = np.array([[[0., -3., 0.], [0., 3., 0.], [x, 0., -.3]] for x in (-3., 3.)])
        ground._index(triangles, np.zeros((2, 3)), whole_route=True)
        roots = np.array([[x, y, 0.] for x in (-1., 0., 1.) for y in (-.4, .4)])
        shape = SimpleNamespace(roots=roots, height=.9, radius=1.1)
        poses = np.tile(np.eye(4), (2, 1, 1))
        shifts = np.zeros(2)
        counts = Counter()
        fit_roots(ground, shape, poses, np.zeros((2, 3)), np.ones(2, bool), shifts,
                  counts, steep=np.array([False, True]))
        self.assertEqual(counts['unresolved'], 0)
        self.assertLess(np.linalg.norm(poses[0, 0, :3]), .6)
        np.testing.assert_allclose(poses[1], np.eye(4), atol=1.e-12)
        self.assertGreaterEqual(shifts[1], -.14*shape.height)
        self.assertLess(shifts[1], -.07)
        gaps = shifts[1]+.1*abs(roots[:, 0])
        self.assertLessEqual(gaps.max(), .029)
        self.assertGreaterEqual(np.median(gaps), -.22*shape.height)

    def test_repaint_requires_complete_painting_and_same_width(self):
        from banked_paint import validate_refresh
        from scene import fingerprint
        doc = dict(stage='a', revision='road', added=[dict(id='manual')], road_texture_width_m=5.5)
        validate_refresh(doc, doc, fingerprint(doc))
        for draft in (dict(doc, road_texture_width_m=9), dict(doc, added=[]), dict(doc, stage='b'),
                      dict(doc, pace_note_edits=[{}])):
            with self.assertRaises(ValueError):
                validate_refresh(doc, draft, fingerprint(doc))
        with self.assertRaises(ValueError):
            validate_refresh(dict(stage='a', added=[]), doc, fingerprint(doc))

    def test_road_origin_is_a_translation_of_every_lane_point(self):
        from types import SimpleNamespace
        from banked_paint import installed_origin
        v = np.arange(63, dtype=float).reshape(-1, 3)
        track = SimpleNamespace(road=dict(driving_mesh=dict(vertices=v), driving_columns=7),
                                station=[0,1,2], fit=dict(origin_ue_m=[0, 12, 0]))
        rows = np.zeros((3, 19, 3))
        rows[:, 6:13] = v.reshape(-1, 7, 3) + [0, -530, 0]
        self.assertEqual(installed_origin(track, rows, track.station), [0, -530, 0])
        rows[1, 12, 2] += .01
        with self.assertRaises(ValueError):
            installed_origin(track, rows, track.station)

    def test_wide_grass_edge_follows_bank_even_when_pivot_is_fixed(self):
        from collections import Counter
        from types import SimpleNamespace
        from camber_scenery import Ground, fit_roots
        triangle = np.array([[-1., -1., 0.], [1., -1., 0.], [0., 1., 0.]])
        ground = Ground.__new__(Ground)
        ground._index(np.array([triangle, triangle+[0,0,4]]), np.array([[.1, -.1, 0.], [0., 0., 0.]]))
        positions = np.array([[0.,0.,0.], [0.,0.,4.]])
        shifts = ground.offsets(positions)
        np.testing.assert_allclose(shifts, 0.)
        shape = SimpleNamespace(roots=np.array([[.4,0.,0.], [-.4,0.,0.]]), radius=.4, height=.25)
        counts = Counter()
        poses = np.stack([np.eye(4)]*2)
        fit_roots(ground, shape, poses, positions, np.ones(2, bool), shifts, counts)
        np.testing.assert_allclose(shifts, [-.002, 0.])
        np.testing.assert_allclose(poses[1], np.eye(4))
        roots = shape.roots @ poses[0, :3, :3]
        np.testing.assert_allclose(roots[:, 2] + shifts[0] - ground.offsets(roots), -.002)
        self.assertEqual(counts['reseated'], 1)
        self.assertEqual(counts['roots_checked'], 2)

    def test_repaint_never_accepts_lost_or_replaced_camber_profile(self):
        from types import SimpleNamespace
        from stage_version import guard
        saved = dict(parent='p', edits=[dict(degrees=2)])
        parent = SimpleNamespace(token='p', installed=saved['edits'], draft=lambda: saved,
                                 stage='a', audit=dict(level='world'), gates=[0, 1, 2, 3])
        audit = dict(stage='a', level='world', timing_gates_m=parent.gates)
        with self.assertRaisesRegex(ValueError, 'lose'):
            guard(parent, audit)
        guard(parent, dict(audit, camber=saved))
        for wrong in (dict(saved, edits=[]), dict(saved, edits=[dict(degrees=-2)]),
                      dict(saved, parent='another installation')):
            with self.assertRaisesRegex(ValueError, 'changed'):
                guard(parent, dict(audit, camber=wrong))

    def test_showcase_copy_requires_the_same_forward_geometry_and_an_owned_road(self):
        import camber
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        key = 'lidar-111111111111'
        copy = 'lidar-222222222222'
        rows = np.arange(4*19*3, dtype=float).reshape(4, 19, 3)
        stations = np.arange(4.)
        origin = [1, 2, 3]
        vertices = rows[:, 6:13].reshape(-1, 3) - origin
        track = SimpleNamespace(metadata={'mode':'full'}, station=stations,
                                road={'driving_mesh':{'vertices':vertices}, 'driving_columns':7},
                                fit={'origin_ue_m': origin})
        parent = Mock(gates=[0,1,2,3])
        parent.road.return_value = rows, stations
        row = dict(key=key, reverse=False)
        stages = {key:dict(state='installed', workspace=str(camber.DATA), title='Test')}
        with patch('project.track', return_value=track), patch('showcases.identify', return_value=row), \
                patch.object(camber, 'registry', return_value={'stages':stages}), \
                patch.object(camber, 'Installed', return_value=parent):
            self.assertTrue(camber.list_roads(copy)[0]['matches_draft'])
            self.assertNotIn('matches_draft', camber.list_roads()[0])
            vertices[1, 2] += .01
            self.assertNotIn('matches_draft', camber.list_roads(copy)[0])
            vertices[1, 2] -= .01
            row['reverse'] = True
            self.assertNotIn('matches_draft', camber.list_roads(copy)[0])
            row['reverse'] = False
            stages[copy] = dict(stages[key])
            self.assertFalse(any(r.get('matches_draft') for r in camber.list_roads(copy)))
            stages[copy]['workspace'] = str(camber.DATA/'other')
            self.assertNotIn('matches_draft', camber.list_roads(copy)[0])

    def test_post_install_verifies_the_reviewed_road_and_tyre_data(self):
        import camber
        from unittest.mock import Mock
        parent = object.__new__(camber.Installed)
        parent.plan_id = 'new'
        parent.stems = {'world':'w', 'paint':'p'}
        parent.forward, parent.baked = 'road', 'tyres'
        parent.audit = {'container_chunks':{'w':{'road':camber.sha(b'w'), 'tyres':camber.sha(b't')},
                                             'p':{'road':camber.sha(b'p')}}}
        world, paint = Mock(), Mock()
        parent.archive = {'world':world, 'paint':paint}.__getitem__
        world.read.side_effect = {'road':b'w', 'tyres':b't'}.__getitem__
        paint.read.return_value = b'p'
        parent.verify_install('new')
        with self.assertRaisesRegex(ValueError, 'changed'):
            parent.verify_install('old')
        paint.read.return_value = b'old'
        with self.assertRaisesRegex(ValueError, 'differs'):
            parent.verify_install('new')
        paint.read.return_value = b'p'
        world.read.side_effect = {'road':b'w', 'tyres':b'old'}.__getitem__
        with self.assertRaisesRegex(ValueError, 'differs'):
            parent.verify_install('new')


class CamberTests(unittest.TestCase):
    def test_high_and_low_banks_expand_only_vertical_extent_and_radius(self):
        box = np.array([10., 20., 41950., 300., 400., 5340., 5364.])
        np.testing.assert_array_equal(expanded_bounds(box, np.array([41950.])), box)
        for height in (47299.37, 36594.):
            new = expanded_bounds(box, np.array([height]))
            np.testing.assert_array_equal(new[:5], box[:5])
            self.assertAlmostEqual(new[5], abs(height-box[2]))
            self.assertAlmostEqual(new[6], np.linalg.norm(new[3:6]))
        with self.assertRaises(ValueError):
            expanded_bounds(box, np.array([np.nan]))

    def setUp(self):
        self.s = np.arange(0., 421.)
        self.gates = [40., 160., 280., 400.]
        self.turns = [dict(at=110., length=90., degrees=4.),
                      dict(at=255., length=120., degrees=-3.)]
        self.rows = np.zeros((len(self.s), 13, 3))
        x, y = np.meshgrid(self.s, [-8,-6,-3.5,-2.5,-1.7,-.9,0,.9,1.7,2.5,3.5,6,8], indexing='ij')
        self.rows[:, :, 0] = x
        self.rows[:, :, 1] = y
        # Include longitudinal bumps, asymmetric wheel ruts and a crown.
        self.rows[:, :, 2] = 370 + .02*x + .04*np.sin(3*x+y) - .01*y*y

    def test_additive_tilt_preserves_bumps_at_all_seven_lane_samples(self):
        angles = profile(self.s, self.turns, self.gates)
        dz = displacements(self.rows, angles)
        changed = self.rows.copy()
        changed[:, :, 2] += dz
        self.assertLess(verify_relief(self.rows, changed, angles), 1e-10)
        np.testing.assert_array_equal(dz[:, [0,6,12]], 0)
        np.testing.assert_array_equal(dz[(self.s < 105) | (self.s > 355)], 0)
        self.assertAlmostEqual(dz[150, 9], -2.5*np.tan(np.deg2rad(4)))
        self.assertGreater(dz[295, 9], 0)
        changed[150, 5, 2] += .001
        with self.assertRaisesRegex(ValueError, 'bumps'):
            verify_relief(self.rows, changed, angles)

    def test_eased_ramps_and_overlaps(self):
        angles = profile(self.s, self.turns, self.gates)
        self.assertEqual(angles[105], 0)
        self.assertLess(angles[106], .02)
        self.assertEqual(angles[120], 2)
        np.testing.assert_array_equal(angles[135:166], 4)
        self.assertEqual(angles[180], 2)
        self.assertEqual(angles[195], 0)
        with self.assertRaisesRegex(ValueError, 'Overlapping'):
            profile(self.s, self.turns*5, self.gates)

    def test_reject_invalid_parameters_and_protect_gates(self):
        for invalid in [dict(at=5), dict(at=355), dict(degrees=17), dict(length=10),
                        dict(degrees=float('nan')), dict(length=True), dict(at='10')]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                profile(self.s, [self.turns[0] | invalid], self.gates)

    def test_mouse_pass_with_manual_turns(self):
        stroke = dict(at=110, length=8, samples=[0, 6, 5, -4, 0])
        angles = profile(self.s, self.turns+[stroke], self.gates)
        np.testing.assert_array_equal(angles[146:155], [4, 7, 10, 9.5, 9, 4.5, 0, 2, 4])
        for changes in [dict(samples=[1, 0, 0]), dict(length=9), dict(at=4)]:
            with self.assertRaises(ValueError):
                profile(self.s, [stroke | changes], self.gates)

    def test_segment_smoothing_is_validated_without_refiltering_samples(self):
        for edit in [dict(at=110, length=80, degrees=8, width=12),
                     dict(at=110, length=80, samples=[0]+[8]*39+[0], widths=[8, 16]*20+[8])]:
            expected = profile(self.s, [edit], self.gates, widths=True)
            for radius in [0, 27, 100]:
                saved = dict(edit, smoothing=radius)
                np.testing.assert_array_equal(profile(self.s, [saved], self.gates, widths=True), expected)
                self.assertEqual(saved, dict(edit, smoothing=radius))
            for bad in [True, None, '40', 0.5, -1, 101, float('nan')]:
                with self.assertRaisesRegex(ValueError, 'smoothing'):
                    profile(self.s, [dict(edit, smoothing=bad)], self.gates)

    def test_live_smoothing_builds_preview_and_preserves_the_source(self):
        for edit in [dict(at=110, length=80, degrees=8),
                     dict(at=110, length=80, samples=[0]+[8]*39+[0])]:
            painted = [8, 18]*20+[8]
            preview = dict(edit, widths=[8]+[13]*39+[8], smoothing=24)
            saved = dict(preview, source_widths=painted)
            np.testing.assert_array_equal(profile(self.s, [saved], self.gates, widths=True),
                                          profile(self.s, [preview], self.gates, widths=True))
            self.assertEqual(saved['source_widths'], painted)
            for bad in [None, 8, painted[:-1], painted+[8], *([8]*40+[x] for x in
                        (True, -1, 19, '8', float('nan'), float('inf')))]:
                with self.assertRaisesRegex(ValueError, 'source width'):
                    profile(self.s, [dict(preview, source_widths=bad)], self.gates)
            with self.assertRaises(ValueError):
                profile(self.s, [dict(edit, width=12, source_widths=painted)], self.gates)

    def test_wide_bank_retains_survey_and_outer_seams(self):
        edits = [dict(at=110, length=90, degrees=15, width=12)]
        angle, width = profile(self.s, edits, self.gates, widths=True)
        dz = displacements(self.rows, angle, width)
        np.testing.assert_array_equal(dz[:, [0, 6, 12]], 0)
        self.assertAlmostEqual(dz[150, 10], -3.5*np.tan(np.deg2rad(15)))
        self.assertGreater(abs(dz[150, 11]), abs(displacements(self.rows, angle)[150, 11]))
        with self.assertRaises(ValueError):
            profile(self.s, [edits[0] | dict(width=30)], self.gates)

    def test_variable_width_preserves_angles_and_varies_within_turn_and_pass(self):
        widths = [8 + i/2 for i in range(21)] + [18 - i/2 for i in range(1,21)]
        for edit in [dict(at=110, length=80, degrees=8),
                     dict(at=110, length=80, samples=[0]+[8]*39+[0])]:
            varied = dict(edit, widths=widths)
            angle, width = profile(self.s, [varied], self.gates, widths=True)
            np.testing.assert_array_equal(angle, profile(self.s, [edit], self.gates))
            np.testing.assert_allclose(width[[120, 139, 150, 161, 180]], [10.5, 15.25, 18, 15.25, 10.5])
            dz = displacements(self.rows, angle, width)
            np.testing.assert_array_equal(dz[:, [0,6,12]], 0)
            np.testing.assert_array_equal(dz[:, 3:10], displacements(self.rows, angle)[:, 3:10])
            self.assertGreater(abs(dz[150,11]), abs(dz[120,11]))
            _, combined = profile(self.s, [varied, dict(edit, width=10)], self.gates, widths=True)
            self.assertAlmostEqual(combined[150], 14)
            self.assertAlmostEqual(combined[120], 10.25)

    def test_variable_width_rejects_ambiguous_invalid_or_sparse_profiles(self):
        edit = dict(at=110, length=80, degrees=8)
        for invalid in [None, 8, [], [6,18], [6]*40, [6]*50002,
                        *([10]*40+[bad] for bad in (True, '7', -1, 19, float('nan'), float('inf')))]:
            with self.assertRaises(ValueError):
                profile(self.s, [dict(edit, widths=invalid)], self.gates)
        with self.assertRaises(ValueError):
            profile(self.s, [dict(edit, widths=[8]*41, width=8)], self.gates)

    def test_unsplit_rounded_pocket_follows_banked_shoulder(self):
        from camber_geometry import visual_tolerance
        rows = np.zeros((3, 19, 3))
        rows[:, :, 0] = np.arange(3)[:, None]+.0000045
        rows[:, :, 1] = np.arange(19)+.0000045
        dz = np.zeros((3, 19))
        dz[1, 0] = -.39
        change = Surface(rows, dz)
        self.assertFalse(change.splits)
        rim = np.round(rows[1, :1], 5)
        self.assertFalse(len(change.find(rim, visual_tolerance(False))[0]))
        ids, ix = change.for_paint().find(rim, visual_tolerance(True))
        np.testing.assert_array_equal(ids, [0])
        self.assertAlmostEqual(change.heights[ix[0]], -.39)

    def test_scenery_follows_triangle_and_preserves_original_offset(self):
        from unittest.mock import patch
        from camber_scenery import Ground
        xyz = np.array([[0., 0., 3.], [2., 0., 4.], [0., 2., 5.]])
        faces = np.array([[0, 1, 2]])
        change = Surface(xyz[None], np.array([[0., 1., -.5]]))
        with patch('camber_scenery.sections', return_value=[None]), \
                patch('camber_scenery.arrays', return_value=(xyz*100, faces, None)):
            terrain = Ground(None, change)
        sites = [[1., .5, 4.], [1., .5, 4.4], [2., 0., 4.], [2., 2., 4.]]
        np.testing.assert_allclose(terrain.offsets(sites), [.375, .375, 1., 0.])

    def test_banked_hairpin_blends_through_pinched_verges_on_both_sides(self):
        rows = np.zeros((11, 19, 3))
        rows[:, :, 0] = np.arange(len(rows))[:, None]
        rows[:, :, 1] = np.arange(-9, 10)
        rows[5, :6, 1] = np.linspace(-3.07, -3.01, 6)
        rows[5, -6:, 1] = -rows[5, 5::-1, 1]
        angles = np.array([0.]*2 + [9.]*7 + [0.]*2)
        for widths in (None, np.full(len(rows), 12.)):
            before = displacements(rows, angles, widths, fit_verges=False)
            after = displacements(rows, angles, widths)
            np.testing.assert_array_equal(after[:, 6:13], before[:, 6:13])
            np.testing.assert_array_equal(after[angles == 0], 0)
            np.testing.assert_array_equal(after[[4, 6], [0, 18]], 0)
            for lane, edge in [(6, 0), (12, 18)]:
                self.assertGreater(abs(before[5, lane]-before[5, edge]), .4)
                self.assertLess(abs(after[5, lane]-after[5, edge]), .03)
            change = Surface(rows, after)
            self.assertEqual(len(change.notches), 2)
            self.assertEqual(len(change.splits), 12)
            x, y, z, shift = change.splits[0]
            self.assertAlmostEqual(z, 0)
            self.assertAlmostEqual(shift, after[5, 0]/4)

    def test_verge_contact_requires_visible_coverage_and_two_open_edges(self):
        import camber_verge
        from types import SimpleNamespace
        tri = np.array([[0., 0., 0.], [1., 2., 0.], [2., 0., 0.]])
        xyz = np.vstack([tri, (tri[0]+tri[1])/2, (tri[1]+tri[2])/2])
        faces = np.array([[0, 3, 2], [3, 4, 2], [3, 1, 4]])
        self.assertFalse(camber_verge.caps(xyz, faces[:-1], [(tri, -.3)]))
        caps = camber_verge.caps(xyz, faces, [(tri, -.3)])
        self.assertEqual(len(caps), 1)
        mesh = SimpleNamespace(vertices=tri[:, [0, 2, 1]].astype('<f4'),
                               indices=np.array([0, 3, 1, 1, 4, 2]))
        np.testing.assert_array_equal(camber_verge.bridge(mesh, caps), [[0, 1, 2]])
        mesh.indices = np.r_[mesh.indices, 0, 1, 2]
        self.assertFalse(camber_verge.bridge(mesh, caps))

    def test_duplicate_vertices_and_missing_samples(self):
        surface = Surface(self.rows, displacements(self.rows, profile(self.s, self.turns, self.gates)))
        sample = surface.points[[0, 3, 3, 0]].astype('f4')
        ids, found = surface.find(sample, .001)
        np.testing.assert_array_equal(ids, np.arange(4))
        np.testing.assert_array_equal(found, [0, 3, 3, 0])
        with self.assertRaisesRegex(ValueError, 'missing'):
            surface.check(np.array([True,False]))
