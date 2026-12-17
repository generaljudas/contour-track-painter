"""Game-independent checks of the collection and replay clearance."""

import hashlib
import unittest
from unittest.mock import patch

import numpy as np

import project
import showcases
from replay_cameras import plan, _SightLines
from replay_clearance import adjust, authored_shots, sight_edges, refit
from test_replay_cameras import route


class CollectionTests(unittest.TestCase):
    def test_draft_listing_can_include_current_official_showcases(self):
        from types import SimpleNamespace
        import automation
        import stage_management
        stages={'official':('Showcase','Full',None,None),'personal':('Personal','Full',None,None),
                'retired':('Retired','Full',None,None)}
        info={'official':dict(length=100,official=True,showcase='hafren'),
              'personal':dict(length=100,official=False,showcase='hafren'),
              'retired':dict(length=100,official=True,showcase=None)}
        with (patch.object(automation,'STAGES',stages),patch.object(project,'refresh_stages'),
              patch.object(automation,'track',side_effect=lambda key:SimpleNamespace(info=info[key])),
              patch.object(stage_management,'registry',return_value={'stages':{'official':{'state':'installed'}}})):
            self.assertEqual([r['id'] for r in automation.dispatch('stage.list',{'editor':True})],['personal'])
            rows=automation.dispatch('stage.list',{'editor':True,'include_official':True})
            self.assertEqual([r['id'] for r in rows],['official','personal'])
            self.assertEqual((rows[0]['official'],rows[0]['showcase'],rows[0]['installed']),(True,'hafren',True))
            self.assertNotIn('official',rows[1])

    def test_collection_and_asset_search_use_separate_catalogs(self):
        import automation
        with patch.object(automation, 'catalog', return_value={'tree':{'name':'tree'}}):
            rows = automation.dispatch('showcase.list', {})
            self.assertEqual([(r['title'], r['reverse']) for r in rows], [
                ('El Habal – La Noria', False), ('Pánuco – Copala', False), ('FENCING/CONES TEST', False)])
            with self.assertRaisesRegex(ValueError, 'Choose a showcase'):
                automation.dispatch('showcase.open', {'id': 'north-wales-reverse', 'editable': False})
            self.assertEqual(automation.dispatch('asset.search', {})['total'], 1)

    def test_rename_rebuilds_only_stale_official_plans(self):
        from contextlib import nullcontext
        import automation
        import workflow
        from new_stage_cook import writers
        row = showcases.catalog()[0]
        job = dict(stage=row['key'], status='ready', writers=writers(),
                   plan=dict(plan_id='accepted', title='Old working title'))
        copy = dict(job, stage='lidar-123456789abc')
        current = dict(job, showcase_scene=row['scene_sha256'], plan=dict(job['plan'], title=row['title']))
        with patch.object(workflow, 'listing', return_value=[job, copy, current]):
            jobs = automation.dispatch('workflow.list', {})
        self.assertEqual([j['requires_rebuild'] for j in jobs], [True, False, False])
        self.assertEqual(workflow._showcase_title(job['stage']), row['title'])
        self.assertIsNone(workflow._showcase_title(copy['stage']))
        with (patch.object(workflow, 'locked', return_value=nullcontext()),
              patch.object(workflow, 'status', return_value=job), patch.object(workflow, '_idle'),
              patch.object(workflow, 'spawn') as spawn):
            with self.assertRaisesRegex(ValueError, 'Build this draft again'):
                workflow.install('job', 'accepted')
            spawn.assert_not_called()

    def test_previous_panuco_plan_cannot_install_the_old_showcase(self):
        import workflow
        from new_stage_cook import writers
        row = next(r for r in showcases.catalog() if r['id'] == 'north-wales')
        job = dict(stage=row['key'], writers=writers(), plan={'title': row['title']})
        self.assertTrue(workflow.requires_rebuild(job))
        self.assertTrue(workflow.requires_rebuild(dict(job, showcase_scene=row['previous']['scene_sha256'])))
        self.assertFalse(workflow.requires_rebuild(dict(job, showcase_scene=row['scene_sha256'])))

    def test_catalog_and_authored_layouts(self):
        rows = showcases.catalog()
        self.assertEqual([r['id'] for r in rows], ['hafren', 'north-wales', 'fencing-cones'])
        self.assertEqual(len({r['key'] for r in rows}), 3)
        self.assertFalse(any(showcases.ROOT.glob('north-wales-reverse.*')))
        heights = showcases._read(rows[1]['hillside'])
        self.assertEqual(len(set(heights['indices'])), 25645)
        self.assertEqual(len(heights['z']), len(heights['indices']))
        self.assertTrue(np.isfinite(heights['z']).all())
        for row in rows:
            with self.subTest(stage=row['id']):
                survey = showcases._read(row['survey'])
                self.assertEqual(project.fingerprint(survey['road']), row['road_sha256'])
                self.assertAlmostEqual(row['timing'][-1]-row['timing'][0], row['distance_km']*1000)
                layout = showcases.layout(row['id'])
                if row.get('practice'):
                    self.assertEqual(survey['source']['road_way'], 944673384)
                    self.assertEqual(row['authored'], 24)
                    self.assertEqual(showcases.scene_hash(showcases.placements(row, layout)), row['scene_sha256'])
                    continue
                self.assertTrue(survey['source']['osm_ways'])
                photo = (showcases.ROOT / (row['photo']+'.png')).read_bytes()
                self.assertEqual(hashlib.sha256(photo).hexdigest(), row['photo_sha256'])
                shots = authored_shots(layout)
                expected = row['validation']
                self.assertEqual(len(shots), expected['cameras'])
                self.assertEqual(shots[0].start, 0)
                self.assertEqual(shots[-1].end, survey['road']['station'][-1])
                self.assertTrue(all(a.end == b.start for a,b in zip(shots,shots[1:])))
                self.assertEqual(len(layout['people']), expected['spectators'])
                self.assertEqual(len(layout['reactions']), expected['runners'])
                self.assertEqual(len(layout['tape'])*4, expected['tape_spans'])
                self.assertGreaterEqual(row['timing'][0], 35)

    def test_el_habal_finish_and_boards_follow_the_last_right(self):
        from types import SimpleNamespace
        from new_stage_cook import world_road
        row = showcases.catalog()[0]
        road = showcases._read(row['survey'])['road']
        finish = row['timing'][-1]
        prior = row['previous']
        old = showcases._read(prior['survey'])['road']
        self.assertEqual(road['centre'][:len(old['centre'])], old['centre'])
        original = old['driving_mesh']['vertices']
        self.assertEqual(road['driving_mesh']['vertices'][:len(original)], original)
        self.assertGreater(road['station'][-1] - old['station'][-1], 360.)
        self.assertAlmostEqual(finish, 6240.)
        stop = road['station'][-1] - 7.
        self.assertGreater(stop - finish, 280.)
        points = np.asarray(road['centre'])
        s = np.asarray(road['station'])
        line = np.diff(points[s >= finish-160], axis=0)
        self.assertLess(np.ptp(np.degrees(np.unwrap(np.arctan2(line[:, 1], line[:, 0])))), 10.)
        layout = showcases.layout(row['id'])
        self.assertLess(max(p[0] for p in layout['people']), finish)
        self.assertGreater(row['authored'] - prior['authored'], 30000)
        self.assertGreater(layout['events']['flying-finish-gantry']['clearance_m'], 3.)
        self.assertAlmostEqual(layout['events']['finish-control-tent']['station_m'], stop-10)
        for side in ('left', 'right'):
            self.assertAlmostEqual(layout['events']['stop-control-'+side]['station_m'], stop+2)
        for edition in (prior, prior['interim'], row):
            source = dict(showcase='hafren')
            if edition is not prior:
                source['showcase_edition'] = edition['scene_sha256']
            survey = road if edition is row else old
            t = SimpleNamespace(key='editable', hash=project.fingerprint(survey), road=survey,
                                metadata=dict(source=source))
            showcases.refresh_official_road(t)
            self.assertIs(t.road, survey)
            fitted, selected = world_road(t)
            events = showcases.edition_layout(selected, t)['events']
            at = edition['timing'][-1]
            self.assertAlmostEqual(selected['timing'][-1], at)
            self.assertAlmostEqual(survey['station'][-1]-fitted['showcase_runout_m'], at)
            self.assertAlmostEqual(events['flying-finish-gantry']['station_m'], at)
            for side in ('left', 'right'):
                self.assertAlmostEqual(events['flying-finish-'+side]['station_m'], at-.5)
                self.assertAlmostEqual(events['pre-flying-finish-'+side]['station_m'], at-100.5)
        t = SimpleNamespace(key=row['key'], hash=prior['road_sha256'], road=old,
                            metadata=dict(source=dict(showcase='hafren')))
        showcases.refresh_official_road(t)
        self.assertEqual(t.hash, row['road_sha256'])
        self.assertEqual(t.road, road)

    def test_panuco_release_pins_kinks_and_only_moves_eight_spectators(self):
        row = showcases.catalog()[1]
        previous = showcases._read(row['previous']['layout'])
        approved = showcases.layout(row['id'])
        self.assertEqual(sum(a != b for a, b in zip(previous['people'], approved['people'], strict=True)), 8)
        for key in ('tape', 'shots', 'signs', 'reactions', 'cells'):
            self.assertEqual(approved[key], previous[key])
        from pace_note_edits import validate
        edits = approved['pace_note_edits']
        validate(edits)
        self.assertEqual([(round(edit['station_m'] - row['timing'][0], 2), edit['cue'])
                          for edit in edits if edit['cue']],
                         [(3524.89, 'KinksStartingRight'), (5574.65, 'KinksStartingRight')])

    def test_retired_survey_can_open_existing_drafts(self):
        from types import SimpleNamespace
        track = SimpleNamespace(
            hash='40d82969f6d09ea162dac78321167059bac938403e1631d938f77045375ddaa4',
            metadata={'source': {'showcase': 'north-wales-reverse'}},
        )
        self.assertIsNone(showcases.identify(track))
        track.hash = 'changed'
        with self.assertRaisesRegex(ValueError, 'survey has changed'):
            showcases.identify(track)

    def test_direction_changes_preserve_original_order(self):
        def item(name):
            return [name, 'tree', 1, 2, 1, 0, 1]
        row = dict(authored=3, placements={})
        recipe = dict(omit=['a'], overrides=[[0,item('c')], [2,item('d')]])
        with patch('showcases._read', return_value=list(map(item,'abc'))):
            built = list(showcases.placements(row, recipe))
        self.assertEqual([p['id'] for p in built], ['c','b','d'])
        self.assertNotEqual(showcases.scene_hash(built), showcases.scene_hash(reversed(built)))

    def test_only_new_or_changed_footprints_need_layout_review(self):
        plant = dict(id='b', asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn01',
                     x=1., y=2., scale=.58, angle=0., radius=1.)
        gate = dict(plant, id='g', asset='/Game/Props/SM_RallyGantry7m')
        row = dict(id='test', authored=2, scene_sha256=showcases.scene_hash([plant, gate]))
        copy = [dict(plant, angle=.09), gate]
        self.assertFalse(showcases.curated(row, dict(added=copy, removed=[], stage_dressing=showcases.DENSE)))
        with patch('showcases.layout', return_value={}), patch('showcases.placements', return_value=[plant, gate]):
            self.assertEqual(showcases.layout_edits(row, copy), [])
            self.assertEqual(showcases.layout_edits(row, [gate]), [])
            for changed in (dict(plant, scale=1.), dict(plant, y=4.), dict(gate, angle=.5),
                            dict(plant, id='new'), dict(plant, asset='/Game/GroundCover/HighGrass')):
                self.assertEqual(showcases.layout_edits(row, [changed]), [changed])

    def test_camera_can_clear_a_narrow_gap_between_preferred_setbacks(self):
        track = route()
        shot = plan(track)[0]
        terrain, props = _SightLines(track, []).nearby(shot.targets)
        # A three-metre half-width plus 2.90 m. Both 1.5 and 3.0 m are blocked.
        def gap(xy, *_):
            return int(abs(abs(xy[1])-5.9) > .01), False
        with patch('replay_clearance._scenery', side_effect=gap):
            fixed = refit(track, shot, shot.targets, terrain, props, sight_edges([], []), [])
        self.assertEqual((fixed.start, fixed.end), (shot.start, shot.end))
        self.assertAlmostEqual(abs(fixed.offset), 5.9)

    def test_reaction_site_checks_the_lane_before_committing_a_group(self):
        from replay_clearance import runner_blocks_view
        track = route()
        shot = plan(track)[0]
        # A body just in front of the car at the cut can be far from the tripod.
        x, y = shot.eye[:2] * .05
        self.assertTrue(runner_blocks_view(track, [shot], x, [x, y, 0.]))
        self.assertFalse(runner_blocks_view(track, [shot], x, [x, -9., 0.]))

    def test_obstruction_refits_only_the_blocked_interval(self):
        track = route()
        shot = plan(track)[0]
        targets = shot.targets
        body = np.array([[*shot.eye[:2], 0., .5, 2.12]])
        edges = sight_edges(body, [])
        with self.assertRaisesRegex(ValueError, 'occupied'):
            adjust(shot, targets, edges, body)
        terrain, props = _SightLines(track, []).nearby(targets)
        fixed = refit(track, shot, targets, terrain, props, edges, body)
        self.assertEqual((fixed.start, fixed.end), (shot.start, shot.end))
        self.assertGreater(np.linalg.norm(fixed.eye[:2]-shot.eye[:2]), 1.55)
        self.assertEqual((fixed.blocked_rays, fixed.scenery_rays), (0,0))
        np.testing.assert_allclose(adjust(fixed, targets, edges, body).eye, fixed.eye)

    def test_course_marker_keeps_a_physical_camera_margin(self):
        from replay_cameras import _obstacles, _scenery
        marker = dict(asset='/Game/Props/SM_PlasticTapePoleA', x=1.32, y=0., scale=1.)
        props = np.array(list(_obstacles([marker])))
        target = np.array([[0., 5., 1.]])
        self.assertEqual(_scenery(np.zeros(2), target, props), (0,False))
        self.assertTrue(_scenery(np.array([.7, 0.]), target, props)[1])

    def test_tape_requires_a_higher_eye_without_changing_focus(self):
        shot = plan(route())[0]
        target = shot.targets[2]
        centre = (shot.eye + target)/2
        edges = sight_edges([], [[centre-[1,0,0], centre+[1,0,0]]])
        fixed = adjust(shot, target[None], edges, [])
        self.assertAlmostEqual(fixed.eye[2], shot.eye[2]+.5)
        np.testing.assert_equal(fixed.eye[:2], shot.eye[:2])
        np.testing.assert_equal(fixed.targets, shot.targets)
