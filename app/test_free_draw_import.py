"""Verify the authored road adapter using the browser geometry and real meshes."""
import hashlib
import json
import unittest
from unittest.mock import patch

import numpy as np

import project
from automation import dispatch
from free_draw import evaluate, prepare, geometry_folder


class FreeDrawImportTests(unittest.TestCase):
    def example(self):
        import subprocess
        return subprocess.check_output(
            ['node', '-e', "process.stdout.write(JSON.stringify(require('./geometry.js').example()))"],
            cwd=geometry_folder(), text=True)

    def test_workspace_sketch_save_as_conflict_and_resume(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import painter
        with TemporaryDirectory() as temp, patch.object(painter, 'DATA', Path(temp)):
            text = self.example()
            source = dict(stage='lidar-123456789abc', revision='b'*64, id='a'*32)
            first = dispatch('sketch.save', dict(name='Road', sketch=text, painting=source, style="forest"))
            opened = dispatch('sketch.get', dict(id=first['id']))
            self.assertEqual(opened['sketch'], json.loads(text))
            self.assertEqual(opened['painting'], source)
            self.assertEqual(opened['style'], 'forest')
            with self.assertRaisesRegex(ValueError, 'style'):
                dispatch('sketch.save', dict(name='Bad', sketch=text, style='unknown'))
            changed = dict(name='Updated', sketch=text, id=first['id'], expected_revision=first['revision'])
            dispatch('sketch.save', changed)
            with self.assertRaisesRegex(ValueError, 'changed'):
                dispatch('sketch.save', changed)
            dispatch('sketch.save', dict(name='Copy', sketch=text))
            self.assertEqual({r['name'] for r in dispatch('sketch.list')}, {'Updated', 'Copy'})
            with self.assertRaises(ValueError):
                dispatch('sketch.get', dict(id='../bad'))

    def test_copy_original_then_extend_and_check_ground(self):
        import drafts, os, painter, project_store
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with (TemporaryDirectory() as temp,
              patch.dict(os.environ, CONTOUR_DATA=temp),
              patch.object(painter, 'DATA', Path(temp)),
              patch.object(drafts, 'DATA', Path(temp)),
              patch.dict(project.STAGES, clear=True)):
            self.addCleanup(project.track.cache_clear)
            text = self.example()
            stage = dispatch('stage.create_sketch', dict(name='Road', sketch=text))['stage']
            snap = project_store.get(stage)
            row = drafts.create(snap['project'], snap['revision'], 'Road · Protected edit')['draft']
            args = dict(stage=stage, id=row['id'], expected_revision=row['revision'])
            with patch('stage_protection.policies', return_value={stage:dict(
                    editor_stage=stage, draft_id=row['id'], content='0'*64, edit_count=1)}):
                with self.assertRaisesRegex(ValueError, 'changed'):
                    dispatch('draft.copy_original', dict(args, expected_revision='0'*64))
                result = dispatch('draft.copy_original', args)
            copy = result['stage']
            self.assertNotEqual(copy, stage)
            self.assertEqual(dispatch('stage.get_sketch',dict(stage=copy)), json.loads(text))
            self.assertEqual(project_store.get(stage), snap)
            (Path(temp)/'archived-stages.json').write_text(json.dumps([stage]))
            self.assertNotIn(stage, [r['id'] for r in dispatch('stage.browse')])
            self.assertNotIn(stage, [r['stage'] for r in dispatch('draft.browse')])
            self.assertEqual(dispatch('draft.get', dict(stage=stage, id=row['id']))['project'], snap['project'])
            self.assertEqual(result['draft']['name'], 'Road – copy')
            sketch = json.loads(text)
            sketch['path'].append([-150,180])
            params = dict(name='Extension', sketch=json.dumps(sketch),
                          painting=dict(stage=copy, revision='0'*64))
            with self.assertRaisesRegex(ValueError, 'changed'):
                dispatch('stage.create_sketch', params)
            params['painting'].update(revision=result['draft']['revision'], id=result['draft']['id'])
            extension = dispatch('stage.create_sketch', params)
            self.assertNotIn(extension['stage'], (copy,stage))
            self.assertEqual(extension['transfer'],dict(kept=0,skipped=0))
            from free_draw import usable_ground
            route = project.track(extension['stage'])
            points = route.points[::11,:2] + np.random.default_rng(10).normal(0,12,(len(route.points[::11]),2))
            expected = [hit is not None and distance >= 0 for _,_,distance,hit in
                        (route.anchor(x,y) for x,y in points)]
            self.assertIn(True,expected)
            self.assertIn(False,expected)
            np.testing.assert_array_equal(usable_ground(route,points),expected)

    def test_native_road_preserves_authored_banking_and_distance(self):
        sketch = self.example()
        _, raw, original = evaluate(sketch)
        result = prepare(sketch, 'Hairpin', 'lidar-123456789abc')
        sample, road, source = (result[k] for k in ('sample', 'road', 'source_metadata'))
        a, b = source['authored_start_index'], source['authored_end_index']
        self.assertEqual(source['kind'], 'contour-sketch/1')
        self.assertEqual(source['sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(sample['sketch'], json.loads(sketch))
        centre = np.asarray(original['center'])
        s = np.asarray(road['station'])
        self.assertAlmostEqual(s[a], 40)
        self.assertAlmostEqual(s[-1]-s[b], 25)
        np.testing.assert_allclose(np.diff(s[a:b+1]), np.linalg.norm(np.diff(centre, axis=0), axis=1), atol=1e-8)
        wheels = np.asarray(road['driving_mesh']['vertices']).reshape(-1, 7, 3)[a:b+1]
        np.testing.assert_allclose(wheels[:, 4, 2]-wheels[:, 2, 2], np.asarray(original['camber'])*.017, atol=2e-6)
        self.assertNotIn('terrain_grid', source)

    def test_generated_stage_survives_native_mesh_preparation(self):
        import subprocess
        script = """
const g=require('./geometry.js'), generate=require('./stage.js');
let seed=137;
const random=()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296);
process.stdout.write(JSON.stringify(generate(g,4200,'wild','rolling',5.5,random).road.doc));
"""
        sketch = subprocess.check_output(['node', '-e', script], cwd=geometry_folder(), text=True)
        result = prepare(sketch, 'Blind run', 'lidar-123456789abc')
        self.assertEqual(result['road']['authored_runout_m'], 120)
        self.assertEqual(result['sample']['sketch'], json.loads(sketch))
        self.assertGreater(np.ptp(np.asarray(result['road']['centre'])[:, 2]), 5)

    def test_create_assigns_independent_keys(self):
        sketch = self.example()
        with patch('imported_track._store', side_effect=lambda key, name, mode, result: key):
            first = dispatch('stage.create_sketch', dict(name='Hairpin', sketch=sketch))
            second = dispatch('stage.create_sketch', dict(name='Hairpin', sketch=sketch))
        self.assertRegex(first, r'^lidar-[0-9a-f]{12}$')
        self.assertNotEqual(first, second)

    def test_reopen_original_profiles_and_legacy_sketch(self):
        import tempfile
        from pathlib import Path
        text = self.example()
        sketch = json.loads(text)
        key = 'lidar-123456789abc'
        with tempfile.TemporaryDirectory() as tmp, patch('imported_track.root', return_value=Path(tmp)):
            folder = Path(tmp)/key
            folder.mkdir()
            source = dict(kind=sketch['format'], sha256=hashlib.sha256(text.encode()).hexdigest())
            (folder/'stage.json').write_text(json.dumps(dict(key=key, source=source)))
            (folder/'sample.json').write_text(json.dumps(dict(sketch=sketch)))
            self.assertEqual(dispatch('stage.get_sketch', dict(stage=key)), sketch)
            (folder/'sample.json').write_text('{}')
            with self.assertRaises(ValueError):
                dispatch('stage.get_sketch', dict(stage=key))
            (folder/'Contour-sketch.json').write_bytes(text.encode())
            self.assertEqual(dispatch('stage.get_sketch', dict(stage=key)), sketch)
            (folder/'Contour-sketch.json').write_bytes(text.encode()+b' ')
            for other in [key, '../'+key, 'hafren', None]:
                with self.assertRaises(ValueError):
                    dispatch('stage.get_sketch', dict(stage=other))

    def test_steep_corner_does_not_flatten_a_distant_bank(self):
        from horizon import fit_grades
        points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 5.],
                           [90., 0., 0.], [91., 0., 0.], [90., 1., .3]])
        faces = np.array([[0, 1, 2], [3, 4, 5]])
        fit_grades(points, faces, np.array([False, False, True]*2))
        self.assertLess(points[2, 2], 1.)
        self.assertEqual(points[5, 2], .3)

    def test_reopen_legacy_banks_without_changing_the_sharing_baseline(self):
        import tempfile
        from pathlib import Path
        import collaboration
        from lidar_scene import build_scene
        from horizon import SKETCH_HILLS_VERSION

        doc = json.loads(self.example())
        doc.update(path=[[0, 0], [100, 0], dict(turn=1, radius=8), [0, 16]],
                   width=[[0, 6], [1, 6]], elevation=[[0, 0], [1, -30]],
                   left=[[0, 0], [1, 0]], right=[[0, 0], [1, 0]], camber=[[0, 0], [1, 0]])
        key = 'lidar-123456789abc'
        result = prepare(json.dumps(doc), 'Bend', key)
        old, _ = build_scene(dict(result['sample'], source={}), decorate=False)
        metadata = dict(level='Test', source=result['source_metadata'], name='Bend', environment='test')
        with tempfile.TemporaryDirectory() as tmp, patch('imported_track.root', return_value=Path(tmp)):
            folder = Path(tmp)/key
            folder.mkdir()
            for name, obj in [('road', old), ('stage', metadata), ('sample', result['sample'])]:
                (folder/(name+'.json')).write_text(json.dumps(obj))
            t = project.Track(key)
            self.assertEqual(t.road['sketch_hills'], SKETCH_HILLS_VERSION)
            self.assertEqual(t.road['driving_mesh'], old['driving_mesh'])
            self.assertEqual(t.hash, project.fingerprint(t.road))
            self.assertEqual(json.loads((folder/'road.json').read_text()), old)
            with patch('project.track', return_value=t):
                desc, data = collaboration.baseline(key)
                self.assertEqual(data['road'], old)
                self.assertEqual(desc['road_sha256'], collaboration.fingerprint(old))
            def gap(road):
                mesh = road['terrain']['right-verge']
                rim = np.array(mesh['vertices']).reshape(-1, 6, 3)[:, -1]
                np.testing.assert_array_equal(rim[:, :2], original[:, :2])
                return abs(rim[45, 2]-rim[-31, 2])
            original = np.array(old['terrain']['right-verge']['vertices']).reshape(-1, 6, 3)[:, -1]
            self.assertLess(gap(t.road), gap(old)*.5)

    def test_tight_sketch_verges_and_review_preserve_the_lane(self):
        from lidar_scene import build_scene
        # Identical 8 m hairpins on a slope. Fixed offsets fold through the
        # centre. Raw bisectors alone give compressed, nearly vertical fans.
        for side in (-1, 1):
            doc = json.loads(self.example())
            doc.update(path=[[0, 0], [100, 0], dict(turn=side, radius=8), [0, side*16]],
                       width=[[0, 6], [1, 6]], elevation=[[0, 0], [1, -30]],
                       left=[[0, 0], [1, 0]], right=[[0, 0], [1, 0]], camber=[[0, 0], [1, 0]])
            text = json.dumps(doc)
            key = 'lidar-123456789abc'
            result = prepare(text, 'Bend', key)
            new = result['road']
            old, _ = build_scene(dict(result['sample'], source={}), decorate=False)
            self.assertEqual(old['driving_mesh'], new['driving_mesh'])
            label, col = ('left', 0) if side < 0 else ('right', -1)
            vertices = lambda band: np.array(new['terrain'][label+'-'+band]['vertices'])
            n = len(new['centre'])
            shoulder = vertices('shoulder').reshape(n, 2, 3)
            verge = vertices('verge').reshape(n, 6, 3)
            lane = np.array(new['driving_mesh']['vertices']).reshape(n, 7, 3)
            np.testing.assert_array_equal(shoulder[:, col], verge[:, -1-col])
            np.testing.assert_array_equal(shoulder[:, -1-col], lane[:, col])
            with (patch('free_draw.saved_sketch', return_value=doc),
                  patch('project.track') as track, patch('imported_track._store') as store):
                track.return_value.road = old
                review = dispatch('stage.review_verges', dict(stage=key))
                self.assertTrue(review['changed'])
                self.assertGreater(review['before']['gap_angle'], 75)
                self.assertLess(review['after']['gap_angle'], 45)
                from driver_preview import sketch_frames
                track.return_value.points = np.asarray(new['centre'])
                track.return_value.width = np.asarray(new['widths'])
                track.return_value.station = np.asarray(new['station'])
                track.return_value.road = new
                frames = list(sketch_frames(track.return_value))
                for i, edge in [(1, 0), (3, -1)]:
                    outside = frames[i][:, edge]
                    self.assertTrue((outside[:, 2] >= outside[:, 3]).all())
                    self.assertLessEqual(np.max(abs(np.diff(outside[:, 3])) /
                                                np.diff(track.return_value.station)), .301)
                    np.testing.assert_array_equal(frames[i-1][:, edge], frames[i][:, -1-edge])
                self.assertTrue((frames[1 if side < 0 else 3][:, col, 3] < 5.5).any())
                self.assertFalse(dispatch('stage.review_verges', dict(stage=key))['changed'])
                track.return_value.road = dict(new, widths=[])
                with self.assertRaisesRegex(ValueError, 'driving lane'):
                    dispatch('stage.create_sketch', dict(sketch=text, name='Repair', preserve_lane=key))
                store.assert_not_called()

    def test_verge_taper_respects_clearance_and_station_spacing(self):
        from continuous_ground import gravel_room
        from lidar_scene import ease_verge
        # The lane edge travels only 10 cm per metre at this tight apex.
        lane = np.column_stack((np.arange(5)*.1, np.zeros(5)))
        np.testing.assert_allclose(gravel_room(np.arange(5.), lane, np.array([4., 2., .4, 2., 4.])),
                                   [.46, .43, .4, .43, .46])
        stations = np.arange(0., 90., .5)
        limit = np.full_like(stations, 16.)
        limit[90] = 5.
        eased = ease_verge(stations, limit, np.full_like(limit, 3.), 16.)
        self.assertTrue(np.all(eased <= limit))
        self.assertLess(np.max(abs(np.diff(eased))), .28)
        self.assertEqual(eased[0], 16.)
        self.assertEqual(eased[-1], 16.)

    def test_revision_cooks_new_road_for_prior_identity_without_replacing_editor_sources(self):
        import drafts, os, painter, workflow, stage_protection
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with (TemporaryDirectory() as temp, patch.dict(os.environ, CONTOUR_DATA=temp),
              patch.object(painter, 'DATA', Path(temp)), patch.object(workflow, 'DATA', Path(temp)),
              patch.object(drafts, 'DATA', Path(temp)), patch.dict(project.STAGES, clear=True),
              patch.object(project, '_build_route', None)):
            self.addCleanup(project.track.cache_clear)
            text = self.example()
            key = dispatch('stage.create_sketch', dict(name='Road', sketch=text))['stage']
            old = project.track(key)
            source = Path(temp)/'builds'/'prior'
            owner = Path(temp)/'engine-state'/'installed.json'
            painter.write_atomic(owner, b'{}')
            painter.write_atomic(source/'audit.json', b'{}')
            row = dict(stage=key, state='installed', title='Road', workspace=temp,
                       level=old.level, source=str(source), owner=str(owner))
            with patch('stage_management.registry', return_value={'stages':{key:row}}):
                option = dispatch('stage.sketch_target', dict(stage=key))
                self.assertEqual(option, dict(stage=key, title='Road'))
                edited = json.loads(text)
                edited['path'].append([-150,180])
                params = dict(name='Second', sketch=json.dumps(edited), edit_source=key, update=option)
                with self.assertRaises(ValueError):
                    dispatch('stage.create_sketch', dict(params, update=dict(option, stage='lidar-aaaaaaaaaaaa')))
                author = dispatch('stage.create_sketch', params)['stage']
                self.assertNotEqual(author, key)
                self.assertEqual(stage_protection.sketch_target(author), key)
                self.assertEqual(dispatch('stage.get_sketch',dict(stage=key)),json.loads(text))
                doc = project.blank(author)
                draft = drafts.seed_copy(author,'Second',doc)
                with patch.object(workflow,'spawn',return_value=123):
                    job = workflow.start(author,draft['id'])
                self.assertEqual(job['target_stage'],key)
                self.assertTrue(job['sketch_update'])
                with (patch('deployment.discover',return_value=(None,Path(temp))),
                      patch('deployment.validate_root'), patch('build_modes.build') as build,
                      patch('install_plan.prepare',return_value=dict(stage=key,actions={'install':{}},
                            previous_metadata={'registration':row}))):
                    def cook(snapshot,*args,**kwargs):
                        self.assertEqual(snapshot['stage'],key)
                        road = project.validate(snapshot)
                        self.assertEqual(road.level,old.level)
                        self.assertEqual(road.author_key,author)
                        self.assertNotEqual(road.hash,old.hash)
                        self.assertEqual(road.hash,project.track(author).hash)
                        return {}
                    build.side_effect=cook
                    workflow.worker(job['id'],'build')
                    build.assert_called_once()
                    finished=workflow.status(job['id'])
                    self.assertEqual(finished['status'],'ready',finished)
                row['state']='uninstalled'
                with self.assertRaisesRegex(ValueError,'unavailable'):
                    workflow.start(author,draft['id'])

    def test_invalid_sketch_fails_before_storage(self):
        with patch('imported_track._store') as store:
            for sketch in ['{}', 'not json', 'x'*2_000_001,
                           json.dumps(dict(format='contour-sketch/1'))]:
                with self.subTest(sketch=sketch[:25]), self.assertRaises(ValueError):
                    dispatch('stage.create_sketch', dict(name='Broken', sketch=sketch))
            store.assert_not_called()

    def test_long_stage_runout_keeps_finish_and_native_perimeter(self):
        doc = json.loads(self.example())
        doc['path'] = [[0, 0], [3000, 0]]
        doc['elevation'] = [[0, 0], [1, 0]]
        road = prepare(json.dumps(doc), 'Long straight', 'lidar-123456789abc')['road']
        self.assertEqual(road['authored_runout_m'], 120)
        self.assertAlmostEqual(road['station'][-1], 3160)
        from lidar_native import fit_world
        fitted, _, _ = fit_world(road, [])
        self.assertEqual(fitted['finish_runout_m'], 120)
        self.assertTrue(fitted['reset_loops_cm'])


if __name__ == '__main__':
    unittest.main()
