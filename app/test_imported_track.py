"""Independent stage integration checks in isolated processes and temp data only."""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, TiffImagePlugin


def write_survey(path):
    yy, xx = np.mgrid[:140, :420]
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[33550] = (1., 1., 0.)
    tags[33922] = (0., 0., 0., 500000., 4000000., 0.)
    tags[34735] = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1,
                   3072, 0, 1, 32612, 3076, 0, 1, 9001)
    Image.fromarray((100+.25*xx+.015*yy).astype('f4')).save(path, tiffinfo=tags)


class ImportedTrackTests(unittest.TestCase):
    def isolated(self, code):
        with tempfile.TemporaryDirectory(prefix='contour-registry-test-') as temp:
            folder = Path(temp)
            write_survey(folder/'survey.tif')
            env = dict(os.environ, CONTOUR_DATA=str(folder/'data'), SURVEY=str(folder/'survey.tif'))
            code = 'import sys; sys.path.insert(0, ' + repr(str(Path(__file__).parent)) + ')\n' + textwrap.dedent(code)
            result = subprocess.run([sys.executable, '-c', code],
                                    cwd=Path(__file__).parent, env=env, capture_output=True,
                                    text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout+'\n'+result.stderr)

    def test_new_stages_are_independent_persistent_and_do_not_need_original_file(self):
        self.isolated('''
            import os, re
            from pathlib import Path
            import imported_track
            import project
            import painter
            params = dict(path=os.environ['SURVEY'], name='Survey alpha',
                          route_pixels=[[30,70],[380,70]], lidar_confirmed=True, mode='test')
            first, second = imported_track.create(params), imported_track.create(params)
            a, b = first['stage'], second['stage']
            assert a != b and imported_track.is_imported(a)
            ta, tb = project.track(a), project.track(b)
            assert ta.level != tb.level
            assert re.fullmatch('ContourLidar[0-9a-f]{12}', ta.level)
            assert ta.folder.parent == Path(os.environ['CONTOUR_DATA'])/'tracks'
            assert painter.DATA == Path(os.environ['CONTOUR_DATA'])
            assert set(p.name for p in ta.folder.iterdir()) == {'road.json','sample.json','stage.json'}
            assert len(ta.instances) == 0
            assert ta.info['new_stage']
            assert ta.info['source']['sha256']
            registry = imported_track.refresh({})
            assert set(registry) == {a,b}
            old_hash, old_revision, old_geometry = ta.hash, ta.revision, ta.geometry
            Path(os.environ['SURVEY']).unlink()
            project.track.cache_clear()
            restored = project.track(a)
            assert (restored.hash, restored.revision, restored.geometry) == (old_hash,old_revision,old_geometry)
            assert project.blank(a)['revision'] == old_revision
            assert project.blank(a)['road_texture_width_m'] == 5.5
            assert not ta.info['supports_dressing'] and 'stage_dressing' not in project.blank(a)
            if os.environ.get('CONTOUR_BUNDLED_ENGINE') == '1':
                assert set(project.STAGES) == {a,b}
            else:
                assert set(project.STAGES) >= {'ajo','elatia',a,b}
        ''')

    def test_included_sample_is_independent_and_has_drivable_survey_slopes(self):
        self.isolated('''
            import imported_track, project
            a, b = imported_track.create_sample(), imported_track.create_sample()
            assert a['stage'] != b['stage']
            t = project.track(a['stage'])
            assert 100 < t.info['length'] < 120
            assert t.info['max_wheel_camber_degrees'] < 4
            assert t.info['test_window'] is None
            assert 'OpenStreetMap' in t.info['source']['road_credit']
            assert len(t.info['source']['sha256']) == 64
            assert t.info['new_stage']
        ''')

    def test_gravel_width_survives_reopen_and_preserves_legacy_projects(self):
        self.isolated('''
            import json
            from imported_track import create_sample
            from project import track
            from project_store import get, save
            key = create_sample()['stage']
            state = get(key)
            assert state['project']['road_texture_width_m'] == 5.5
            for width in (3.5, 0, None):
                state['project']['road_texture_width_m'] = width
                save(state['project'], state['revision'])
                track.cache_clear()
                state = get(key)
                assert state['project']['road_texture_width_m'] == width

            old_key = create_sample()['stage']
            metadata_file = track(old_key).folder / 'stage.json'
            metadata = json.loads(metadata_file.read_bytes())
            del metadata['default_road_texture_width_m']
            metadata_file.write_text(json.dumps(metadata), encoding='utf-8')
            track.cache_clear()
            assert 'road_texture_width_m' not in get(old_key)['project']
        ''')

    def test_starters_open_as_independent_full_routes(self):
        self.isolated('''
            import imported_track, project, automation
            rows=automation.dispatch('stage.starters')
            assert {r['id'] for r in rows} == {'hafren-ridge', 'hafren-long', 'north-wales-run', 'north-wales-ridge'}
            assert sum(r['length_m']>10000 for r in rows)>=2
            for row in rows:
                result=automation.dispatch('stage.create_starter',{'id':row['id']})
                t=project.track(result['stage'])
                assert automation.dispatch('project.get',{'stage':t.key})['project']['road_texture_width_m']==5.5
                state=automation.dispatch('project.get',{'stage':t.key})
                assert t.info['supports_dressing']
                assert state['project']['stage_dressing']==dict(density='auto',tape=True,officials=True)
                updated=automation.dispatch('project.patch',dict(stage=t.key,expected_revision=state['revision'],
                    stage_dressing=dict(density='dense',tape=False,officials=True)))
                assert updated['project']['stage_dressing']==dict(density='dense',tape=False,officials=True)
                assert 5000 <= t.info['length'] <= 15000
                assert abs(t.info['length']-row['length_m']) < .01
                assert t.info['test_window'] is None and t.info['new_stage']
                assert 'OpenStreetMap' in t.info['source']['road_credit']
            again=automation.dispatch('stage.create_starter',{'id':rows[0]['id']})
            assert again['stage'] != result['stage']
            assert len({r['id'] for r in automation.dispatch('stage.list') if r['id'].startswith('lidar-')})==5
            for invalid_id in ('clocaenog-mountain', '../outside'):
                try: automation.dispatch('stage.create_starter',{'id':invalid_id})
                except ValueError: pass
                else: raise AssertionError(f'Invalid starter ID accepted: {invalid_id}')
        ''')

    def test_reports_cross_slope_for_a_route_across_hillside(self):
        self.isolated('''
            import math, os
            import imported_track
            result = imported_track.create(dict(path=os.environ['SURVEY'], name='Cross slope',
                route_pixels=[[200,20],[200,119]], lidar_confirmed=True, mode='full'))
            assert abs(result['info']['max_wheel_camber_degrees'] - math.degrees(math.atan(.25))) < .01
        ''')

    def test_slope_window_and_scene_positions_share_survey_local_coordinates(self):
        self.isolated('''
            import os
            from unittest.mock import patch
            import imported_track, project
            from lidar_import import TerrainRaster
            result = imported_track.create(dict(path=os.environ['SURVEY'], name='Slope window',
                         route_pixels=[[30,70],[380,70]], lidar_confirmed=True))
            key, info = result['stage'], result['info']
            t = project.track(key)
            w = info['test_window']
            assert abs(w['length_m']-18.288) < 1e-9
            assert w['from_m'] > w['horizontal_from_m']
            assert 0 < w['from_m'] < w['to_m'] < info['length']
            horizontal = (w['horizontal_from_m']+w['horizontal_to_m'])/2
            asset = '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'
            doc = project.blank(key)
            doc['added'] = [dict(id='brush-test',asset=asset,x=horizontal,y=6.,
                                 angle=0.,scale=1.,radius=2.)]
            entry = dict(source='SM_Boxthorn03',name='Low boxthorn',group='Bushes')
            raster = TerrainRaster(os.environ['SURVEY'])
            with patch.object(project, 'catalog', return_value={asset:entry}):
                for lateral in (-6., 6.):
                    doc['added'][0]['y'] = lateral
                    p, = project.scene_export(doc)['instances']
                    # Heading east, the driver's right is down the image (larger row).
                    pixels = [[30,70], [30+horizontal,70+lateral]]
                    start, ground = raster.sample(raster.world(pixels))
                    assert p['id'] == 'brush-test'
                    assert abs(p['position'][0]-horizontal) < 1e-8
                    assert abs(p['position'][1]-lateral) < 1e-8
                    assert abs(p['position'][2]-(ground-start)) < 1e-4
                    assert w['from_m'] < p['station_m'] < w['to_m']
                doc['added'][0]['x'] = 20.
                try:
                    project.validate(doc)
                except ValueError as exc:
                    assert '20-yard' in str(exc)
                else:
                    raise AssertionError('Painting outside the measured test core was accepted')
        ''')

    def test_invalid_input_does_not_leave_partial_stage_records(self):
        self.isolated('''
            import os
            from pathlib import Path
            import imported_track
            base = dict(path=os.environ['SURVEY'],name='Survey',route_pixels=[[30,70],[380,70]],lidar_confirmed=True)
            cases = [dict(base,name=''),dict(base,mode='unsupported'),dict(base,lidar_confirmed=False),
                     dict(base,route_pixels=[[30,70],[100,70]]),
                     dict(base,mode='full',route_pixels=[[30,70],[102,70]])]
            for params in cases:
                try:
                    imported_track.create(params)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Invalid input was accepted')
            assert not list(imported_track.root().glob('*/stage.json'))
        ''')

    def test_registry_skips_damaged_and_foreign_entries_and_removes_stale_keys(self):
        self.isolated('''
            import json, os
            import imported_track
            params = dict(path=os.environ['SURVEY'],name='Valid survey',
                          route_pixels=[[30,70],[380,70]],lidar_confirmed=True)
            valid = imported_track.create(params)['stage']
            records = ['{', '[]', 'null', json.dumps(dict(format='contour-lidar-stage/1',
                         key='lidar-000000000003',name='Foreign world',level='Wales',
                         mode='test',source={}))]
            for i, record in enumerate(records):
                folder = imported_track.root()/('lidar-'+format(i,'012x'))
                folder.mkdir()
                (folder/'stage.json').write_text(record)
                (folder/'road.json').write_text('{}')
            stages = {'elatia':('existing',),'lidar-ffffffffffff':('stale',)}
            imported_track.refresh(stages)
            assert set(stages) == {'elatia',valid}, stages
        ''')


if __name__ == '__main__':
    unittest.main()
