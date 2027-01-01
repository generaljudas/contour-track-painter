"""Exercise local survey recovery with generated data only. No game or network."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import laspy
import numpy as np
from PIL import Image, TiffImagePlugin
from pyproj import CRS, Transformer
from pyproj.crs import CompoundCRS

import project  # Configure the bundled authoring imports.
from survey_ground import band_settings
from survey_review import dispatch, _session
from test_lidar_import import fixture


def grid(path, values, *, epsg=32612, units=9001, height=None, origin=(500000., 4000000.),
         step=(1., 1.), point=False, matrix=None, nodata=None, metadata=None, geographic=False):
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    if matrix is None:
        tags[33550] = (*step, 0.)
        tags[33922] = (0., 0., 0., *origin, 0.)
    else:
        tags[34264] = tuple(float(n) for n in matrix)
    keys = {1024: 2 if geographic else 1, 1025: 2 if point else 1, 2048 if geographic else 3072: epsg}
    if units:
        keys[2054 if geographic else 3076] = units
    if height:
        keys[4099] = height
    tags[34735] = (1, 1, 0, len(keys), *(v for k, code in keys.items() for v in (k, 0, 1, code)))
    if metadata:
        tags[42112] = '<GDALMetadata>'+metadata+'</GDALMetadata>'
    if nodata is not None:
        tags[42113] = str(nodata)
    Image.fromarray(values.astype('f4')).save(path, tiffinfo=tags)


def cloud(path, crs=None, withheld=False, classified=True, feet=False):
    header = laspy.LasHeader(point_format=6, version='1.4')
    header.scales = [.001, .001, .001]
    if crs:
        header.add_crs(crs)
    y, x = np.mgrid[:72, :220]
    x, y = x.ravel(), y.ravel()
    if feet:
        origin = Transformer.from_crs(4326, 2236, always_xy=True).transform(-80.25, 26.15)
        x, y = origin[0]+3*x, origin[1]+3*y
        header.offsets = [*origin, 0.]
    else:
        x, y = 500000.+x, 3999900.+y
        header.offsets = [500000., 3999900., 0.]
    data = laspy.LasData(header)
    data.x, data.y = np.tile(x, 3), np.tile(y, 3)
    data.z = np.repeat([100., 50., 180.], len(x))
    data.classification = np.repeat([2 if classified else 1, 2, 5], len(x)).astype('u1')
    data.withheld = np.repeat([int(withheld), 1, 0], len(x)).astype('u1')
    data.write(path)


class FileAssistance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(_session.clear)
        self.home = Path(tmp.name)
        self.file = self.home/'ground.tif'
        self.gpx = self.home/'recording.gpx'
        self.values = np.full((140, 420), 100., 'f4')
        self.inverse = Transformer.from_crs(32612, 4326, always_xy=True)

    def open(self, *paths):
        options = dict(paths=list(map(str, paths or [self.file])), assist=True)
        result = dispatch('survey.open', options)
        self.token = result['token']
        self.assertNotIn(str(self.home), json.dumps(result))
        return result

    def call(self, method, **args):
        return dispatch('survey.'+method, dict(token=self.token, **args))

    def prepare(self, unit=None):
        return self.call('prepare_ground', height_unit=unit)

    def apply(self, preview):
        self.assertTrue(preview['preview'].startswith('data:image/png;base64,'))
        self.token = self.call('use_ground', revision=preview['revision'])['token']
        return _session['terrain']

    def write(self, *parts, swapped=False):
        records = []
        for points in parts:
            fixes = []
            for x, y in points:
                lon, lat = self.inverse.transform(500000.5+x, 3999999.5-y)
                if swapped:
                    lon, lat = lat, lon
                fixes.append(f'<trkpt lat="{lat}" lon="{lon}"><ele>98765</ele></trkpt>')
            records.append('<trkseg>'+''.join(fixes)+'</trkseg>')
        self.gpx.write_text('<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk>'+''.join(records)+'</trk></gpx>')
        before = self.gpx.read_bytes()
        report = self.call('inspect_guide', path=str(self.gpx))
        self.assertEqual(before, self.gpx.read_bytes())
        return report

    def test_geographic_conversion_stale_guards_and_manual_confirmation(self):
        x, y = self.inverse.transform(500000., 4000000.)
        grid(self.file, self.values, epsg=4326, units=9102, geographic=True,
             origin=(x, y), step=(.000011, .000009))
        before = self.file.read_bytes()
        with self.assertRaisesRegex(ValueError, 'projected'):
            dispatch('survey.open', dict(paths=[str(self.file)]))
        result = self.open()
        self.assertIsNone(result['preview'])
        advice = result['source']['advice']
        self.assertEqual(advice['target'], 32612)
        self.assertIsNone(advice['units'])
        self.assertIsNone(_session['terrain'])
        for bad in (None, True, 'feet', 1., 99, [], 9001.0):
            with self.subTest(unit=bad), self.assertRaises(ValueError):
                self.prepare(bad)
        with self.assertRaises(ValueError):
            self.call('use_ground', revision='stale')
        first = self.prepare(9002)
        self.assertAlmostEqual(first['source']['coverage']['low'], 30.48)
        second = self.prepare(9001)
        with self.assertRaises(ValueError):
            self.apply(first)
        original = self.token
        terrain = self.apply(second)
        self.assertEqual(terrain.epsg, 32612)
        self.assertNotEqual(original, self.token)
        self.assertEqual(second['source']['sha256'], hashlib.sha256(before).hexdigest())
        with self.assertRaisesRegex(ValueError, 'changed'):
            dispatch('survey.close', dict(token=original))
        report = self.write([(35, 60), (380, 70)])
        self.assertTrue(report['clean'])
        line = report['choices'][0]['points']
        np.testing.assert_allclose(terrain.world(line), [[500035.5, 3999939.5], [500380.5, 3999929.5]], atol=1e-5, rtol=0)
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.call('fit', route_pixels=line)
        road = self.call('fit', route_pixels=line, lidar_confirmed=True, follow=False)
        np.testing.assert_allclose(np.asarray(road['line'])[:, 3], 100)
        self.assertEqual(before, self.file.read_bytes())

    def test_masked_units_scale_offset_point_centres_and_non_square_grid(self):
        self.values[32, 20] = -9999
        grid(self.file, self.values, height=9002, point=True, step=(1., 2.), nodata=-9999,
             metadata='<Item role="scale" sample="0">0.5</Item><Item role="offset" sample="0">25</Item>')
        advice = self.open()['source']['advice']
        self.assertTrue(advice['convertible'])
        self.assertEqual(advice['units'], 'feet')
        with self.assertRaisesRegex(ValueError, 'contradicts'):
            self.prepare(9001)
        preview = self.prepare()
        terrain = self.apply(preview)
        self.assertEqual(preview['source']['coverage']['missing'], 1)
        self.assertTrue(np.isnan(terrain.values[32, 20]))
        self.assertAlmostEqual(float(terrain.values[32, 19]), 75*.3048, places=4)
        np.testing.assert_allclose(terrain.world([[0, 0], [12, 15]]), [[500000., 4000000.], [500012., 3999970.]])

    def test_rotated_affine_samples_pixel_centres_and_preserves_holes(self):
        values = np.arange(240, dtype='f4').reshape(12, 20)
        values[4, 6] = -9999
        grid(self.file, values, height=9001, nodata=-9999,
             matrix=[0, -1, 0, 500000, -1, 0, 0, 4000000, 0, 0, 1, 0, 0, 0, 0, 1])
        self.assertIn('rotated', self.open()['source']['advice']['summary'])
        preview = self.prepare()
        terrain = self.apply(preview)
        self.assertEqual(terrain.values.shape, (20, 12))
        self.assertEqual(float(terrain.values[10, 8]), values[3, 10])
        self.assertTrue(np.isnan(terrain.values[6, 7]))
        self.assertEqual(preview['source']['coverage']['missing'], 1)

    def test_unlabelled_native_height_conversion_keeps_xy_and_invalidates_old_preview(self):
        fixture(self.file)
        info = self.open()['source']
        self.assertTrue(info['height_adjust'])
        points = [[20, 70], [350, 70]]
        original = _session['terrain']
        prepared = self.prepare(9003)
        self.assertIs(original, _session['terrain'])
        self.assertTrue(prepared['source']['conversion']['same_grid'])
        after = self.apply(prepared)
        np.testing.assert_array_equal(after.world(points), original.world(points))
        np.testing.assert_allclose(after.values, original.values*1200/3937, rtol=2e-7)
        with self.assertRaises(ValueError):
            self.prepare(9002)
        with self.assertRaises(ValueError):
            self.apply(prepared)

    def test_missing_marker_never_guesses_zero_or_negative_sea_level(self):
        self.values[:, :20] = -66.
        self.values[:, 20:25] = 0.
        grid(self.file, self.values)
        self.assertEqual(self.open()['source']['coverage']['missing'], 0)
        self.values[55:57, 150:155] = -9999.
        grid(self.file, self.values, height=9001)
        result = self.open()
        self.assertIsNone(result['preview'])
        self.assertEqual(result['source']['advice']['masked_value'], -9999.)
        self.assertIsNone(_session['terrain'])
        terrain = self.apply(self.prepare())
        self.assertEqual(np.isnan(terrain.values).sum(), 10)
        self.assertEqual(terrain.values.min(initial=-66, where=np.isfinite(terrain.values)), -66)

    def test_changed_file_and_session_cannot_consume_pending_copy(self):
        fixture(self.file)
        self.open()
        prepared = self.prepare(9002)
        self.file.write_bytes(self.file.read_bytes()+b'updated')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.apply(prepared)
        self.open()
        with self.assertRaises(ValueError):
            self.apply(prepared)
        self.call('close')
        with self.assertRaises(ValueError):
            self.prepare(9001)


    def test_metadata_conflicts_corruption_and_overlarge_conversion_are_actionable(self):
        for change in (dict(epsg=0, units=None), dict(units=9002), dict(height=9002,
                       metadata='<Item name="UNITTYPE">metre</Item>'), dict(units=9003, epsg=4326),
                       dict(metadata='<Item role="scale">nan</Item>'), dict(step=(20., 20.))):
            with self.subTest(change=change):
                grid(self.file, self.values, **change)
                result = self.open()
                self.assertFalse(result['source']['advice']['convertible'])
                self.assertIsNone(result['preview'])
                with self.assertRaises(ValueError):
                    self.prepare(9001)
        with patch('survey_ground.LIMIT', 100):
            grid(self.file, self.values, height=9002)
            self.assertIn('Crop', self.open()['source']['view_only'])
        for ext in ('tif', 'las', 'laz'):
            path = self.file.with_suffix('.'+ext)
            path.write_bytes(b'incomplete')
            with self.subTest(ext=ext):
                info = self.open(path)['source']
                self.assertFalse(info['advice']['convertible'])
                self.assertIn('download', info['view_only'])
        Image.new('RGB', (15, 15)).save(self.file)
        self.assertIn('single elevation band', self.open()['source']['view_only'])
        grid(self.file, self.values, nodata=100)
        self.assertIn('empty', self.open()['source']['view_only'])
        self.assertFalse(self.open(self.home/'gone.laz')['source']['advice']['convertible'])

    def test_multiple_tiles_stay_strict(self):
        other = self.home/'next.tif'
        grid(self.file, self.values)
        grid(other, self.values+1)
        self.assertIn('Overlapping', self.open(self.file, other)['source']['view_only'])
        grid(other, self.values, origin=(500420.5, 4000000.))
        self.assertIn('alignment', self.open(self.file, other)['source']['view_only'])
        grid(other, self.values, origin=(500430., 4000000.))
        info = self.open(self.file, other)['source']
        self.assertEqual(info['coverage']['missing'], 1400)
        self.assertFalse(info.get('height_adjust'))
        with self.assertRaises(ValueError):
            self.prepare(9002)

    def test_vertical_reference_terms_and_foot_factors_are_independent(self):
        self.assertEqual(band_settings({}, {4096: 5703}), (9001, 1., 0.))
        self.assertEqual(band_settings({}, {4096: 6360}), (9003, 1., 0.))
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            band_settings({}, {4096: 5703, 4099: 9003})
        label = '<GDALMetadata><Item name="UNITTYPE" role="unittype">ftUS</Item></GDALMetadata>'
        self.assertEqual(band_settings({42112: label}, {})[0], 9003)

    def test_geotiff_projected_feet_transforms_xy_and_height_separately(self):
        origin = Transformer.from_crs(4326, 2236, always_xy=True).transform(-80.25, 26.15)
        grid(self.file, self.values, epsg=2236, units=9003, height=9002, origin=origin, step=(3., 3.))
        result = self.open()['source']
        self.assertEqual(result['advice']['target'], 32617)
        terrain = self.apply(self.prepare())
        self.assertAlmostEqual(terrain.sample([terrain.world([88, 70])])[0], 30.48, places=4)
        self.assertTrue(.91 < terrain.scale[0] < .92)

    def test_compound_cloud_and_ground_classification_in_las_and_laz(self):
        crs = CompoundCRS('Survey grid + NAVD88 height', components=[CRS.from_epsg(6342), CRS.from_epsg(5703)])
        for ext in ('las', 'laz'):
            path = self.file.with_suffix('.'+ext)
            cloud(path, crs)
            source = self.open(path)['source']
            self.assertEqual(source['crs_epsg'], 6342)
            self.assertEqual(source['height_unit'], 'metres')
            self.assertEqual(source['ground_points']*3, source['point_count'])
            self.assertEqual(source['coverage']['high'], 100.)
            self.assertEqual(source['coverage']['low'], 100.)
            self.assertFalse(source.get('height_adjust'))
            for options in [dict(withheld=True), dict(classified=False)]:
                cloud(path, crs, **options)
                result = self.open(path)
                self.assertIn('no usable class 2', result['source']['view_only'])
                self.assertTrue(result['preview'].startswith('data:image/png'))
                self.assertFalse(result['source']['advice']['convertible'])
                with self.assertRaises(ValueError):
                    self.call('fit', lidar_confirmed=True, route_pixels=[[20, 40], [200, 40]])
        cloud(path)
        self.assertIn('coordinate system', self.open(path)['source']['advice']['summary'])

    def test_rebin_rechecks_gpx_keeps_world_line_and_can_restore_the_original(self):
        path = self.file.with_suffix('.laz')
        cloud(path, CRS.from_epsg(32612))
        before = path.read_bytes()
        original = self.open(path)['source']
        report = self.write([(20, 63), (82, 64), (195, 63)])
        self.assertTrue(report['clean'])
        # Re-bin the inspected GPX snapshot, even if the export changes on disk.
        self.gpx.write_bytes(b"new recording")
        pixels = report['choices'][0]['points']
        first = _session['terrain']
        world = first.world(pixels)
        for bad in [True, 0, -1, .5, 1.1, 5, None, '2', np.nan]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.call('prepare_ground', grid_m=bad)
        for params in [dict(measured_only=1), dict(height_unit=9003), dict(route_pixels=[[0, 0], [200, 20]])]:
            with self.assertRaises(ValueError):
                self.call('prepare_ground', grid_m=2, **params)
        previous = self.call('prepare_ground', grid_m=2, measured_only=True)
        preview = self.call('prepare_ground', grid_m=2, route_pixels=pixels, trace=True,
                            bounds=[[0, 0], [219, 69]], snap_m=16)
        self.assertIn('choices', preview['search'])
        self.assertIs(first, _session['terrain'])
        self.assertNotIn(str(self.home), json.dumps(preview))
        self.assertAlmostEqual(preview['line']['length'], report['choices'][0]['length'], delta=.2)
        self.assertTrue(preview['report']['clean'])
        self.assertEqual(preview['source']['resolution_m'], [2, 2])
        self.assertEqual(preview['source']['height_unit'], None)
        self.assertEqual(preview['source']['cloud_grid']['measured_cells'], 110*36)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.apply(previous)
        second = self.apply(preview)
        line = preview['report']['choices'][0]['points']
        np.testing.assert_allclose(world, second.world(line), atol=1e-6, rtol=0)
        self.assertEqual(self.call('inspect_line', route_pixels=line), preview['line'])
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.call('fit', route_pixels=line)
        self.call('fit', route_pixels=line, lidar_confirmed=True, follow=False)
        back = self.apply(self.call('prepare_ground', grid_m=1))
        self.assertEqual(original['ground_grid_sha256'], back.sha256)
        self.assertEqual(before, path.read_bytes())
        self.assertNotIn('version', _session)
        self.open(path)
        self.assertNotIn('report', self.call('prepare_ground', grid_m=2))
        grid(self.file, self.values)
        self.open()
        with self.assertRaisesRegex(ValueError, 'cloud'):
            self.call('prepare_ground', grid_m=2)

    def test_grid_counts_measurements_and_can_disable_isolated_estimates(self):
        path = self.file.with_suffix('.las')
        cloud(path, CRS.from_epsg(32612))
        data = laspy.read(path)
        data.withheld[35*220+40] = 1
        data.write(path)
        normal = self.open(path)['source']
        self.assertEqual(normal['cloud_grid']['estimated_cells'], 1)
        strict = self.call('prepare_ground', measured_only=True)
        info = strict['source']
        self.assertEqual(info['cloud_grid']['estimated_cells'], 0)
        self.assertEqual(info['coverage']['missing'], 1)
        self.assertEqual(info['cloud_grid']['measured_cells'], 220*72-1)
        self.apply(strict)
        metric = self.apply(self.prepare(9002))
        self.assertAlmostEqual(float(metric.values[8, 8]), 30.48, places=4)
        coarser = self.call('prepare_ground', grid_m=2)
        self.assertTrue(coarser['source']['cloud_grid']['measured_only'])
        self.assertEqual(coarser['source']['height_unit'], 'metres')
        self.assertEqual(coarser['source']['conversion']['height_units'], 'feet')
        self.assertAlmostEqual(float(self.apply(coarser).values[8, 8]), 30.48, places=4)
        old = self.call('prepare_ground', grid_m=3)
        self.write([(20, 63), (185, 63)])
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.apply(old)
        fresh = self.call('prepare_ground', grid_m=3)
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.apply(fresh)

    def test_cloud_in_survey_feet_with_unlabelled_z(self):
        path = self.file.with_suffix('.laz')
        cloud(path, CRS.from_epsg(2236), feet=True)
        before = path.read_bytes()
        result = self.open(path)
        self.assertTrue(result['source']['advice']['convertible'])
        self.assertIsNone(result['source']['advice']['units'])
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.prepare()
        preview = self.prepare(9003)
        self.assertEqual(self.apply(preview).epsg, 32617)
        self.assertAlmostEqual(preview['source']['coverage']['low'], 100*1200/3937, places=2)
        coarser = self.call('prepare_ground', grid_m=2)
        self.assertAlmostEqual(coarser['source']['coverage']['low'], 100*1200/3937, places=2)
        self.assertEqual(self.apply(coarser).epsg, 32617)
        self.assertEqual(before, path.read_bytes())

    def test_reversed_fields_are_suggestions_and_wrong_region_has_direction(self):
        fixture(self.file)
        self.open()
        points = [(10, 70), (90, 70), (270, 70), (400, 70)]
        report = self.write(points, swapped=True)
        self.assertTrue(report['swapped'])
        self.assertEqual(report['matched'], 4)
        self.assertFalse(report['clean'])
        np.testing.assert_allclose(report['choices'][0]['points'], points, atol=1e-5)
        with self.assertRaisesRegex(ValueError, 'invalid'):
            self.call('guide', path=str(self.gpx))
        other = self.write([(-600, 70), (-80, 70)])
        self.assertNotIn('swapped', other)
        self.assertEqual(other['nearest'], dict(metres=80, direction='west'))
        self.assertFalse(other['choices'])
        self.assertTrue(self.write(points)['clean'])

    def test_dense_recording_reduces_only_when_bounded_at_recorded_fixes(self):
        values = np.full((100, 1800), 50.)
        grid(self.file, values)
        self.open()
        x = np.linspace(10, 1750, 14001)
        y = 51+14*np.sin(x/130)
        result = self.write(zip(x, y))
        self.assertFalse(result['clean'])
        self.assertEqual(result['available'], 1)
        choice = result['choices'][0]
        self.assertLessEqual(choice['simplified']['error_m'], .25)
        self.assertEqual(choice['simplified']['original'], len(x))
        self.assertLessEqual(len(choice['points']), 10000)
        np.testing.assert_allclose(np.array(choice['points'])[[0, -1]], [[x[0], y[0]], [x[-1], y[-1]]], atol=1e-5)
        self.call('fit', route_pixels=choice['points'], lidar_confirmed=True, follow=False)

    def test_inspector_checks_road_width_and_return_legs_without_joining_them(self):
        grid(self.file, self.values)
        self.open()
        recording = [(20, 70), (250, 70), (340, 68), (385, 68), (393, 65), (385, 63), (335, 65), (20, 67)]
        report = self.write(recording)
        self.assertFalse(report['clean'])
        self.assertIn('overlap', report['warning'])
        self.assertTrue(any('start_m' in c for c in report['choices']))
        self.assertTrue(any('overlap' in c and c['overlap']['width_m'] == 4.2 for c in report['choices']))
        with self.assertRaisesRegex(ValueError, 'width'):
            self.call('inspect_guide', path=str(self.gpx), width_m=1000)

    def test_gap_under_a_fix_keeps_the_two_sides_and_a_map_location(self):
        self.values[65:77, 196:205] = -9999.
        grid(self.file, self.values, nodata=-9999)
        self.open()
        report = self.write([(30, 70), (175, 70), (200, 70), (230, 70), (390, 70)], [(30, 35), (390, 35)])
        self.assertEqual(report['counts']['missing'], 1)
        self.assertEqual(report['missing_fix']['segment'], 1)
        self.assertEqual(report['missing_fix']['point'], 3)
        np.testing.assert_allclose(report['missing_fix']['pixel'], [200, 70], atol=1e-5)
        self.assertEqual([(c['first'], c['last'], c['after_gap'], c['before_gap']) for c in report['choices']],
                         [(1, 2, False, False), (4, 5, True, False), (1, 2, False, True)])
        for c in report['choices']:
            self.call('fit', route_pixels=c['points'], lidar_confirmed=True, follow=False)
        self.assertNotIn('missing_fix', self.write([(30, 35), (390, 35)]))

    def test_missing_source_during_conversion_does_not_use_the_old_copy(self):
        fixture(self.file)
        self.open()
        prepared = self.prepare(9002)
        self.file.unlink()
        with self.assertRaisesRegex(ValueError, 'no longer available'):
            self.apply(prepared)

    def test_tells_left_shoulder_nodata_from_the_edge_with_checked_shorter_routes(self):
        self.values[55:62, 195:204] = -9999.
        grid(self.file, self.values, nodata=-9999)
        self.open()
        report = self.write([(30, 70), (390, 70)])
        gap = report['choices'][-1]['gap']
        self.assertEqual(gap['kind'], 'NoData')
        self.assertIn('left', gap['side'])
        self.assertEqual(len(report['choices']), 3)
        self.assertEqual([(c['after_gap'], c['before_gap']) for c in report['choices'][:-1]],
                         [(True, False), (False, True)])
        for c in report['choices'][:-1]:
            self.call('fit', route_pixels=c['points'], lidar_confirmed=True, follow=False)
        edge = self.write([(30, 9), (390, 9)])['choices'][0]['gap']
        self.assertEqual(edge['kind'], 'edge')
        self.assertIn('left', edge['side'])
        self.assertEqual(self.write([(390, 9), (30, 9)])['choices'][0]['gap']['side'].split()[-1], 'right')

    def test_incomplete_cloud_with_valid_header_does_not_offer_conversion(self):
        for ext in ('.las', '.laz'):
            path = self.file.with_suffix(ext)
            cloud(path, CRS.from_epsg(32612))
            contents = path.read_bytes()
            for length in [len(contents)//2, len(contents)-150]:
                path.write_bytes(contents[:length])
                result = self.open(path)
                self.assertFalse(result['source']['advice']['convertible'])
                self.assertIn('download', result['source']['view_only'])
                self.assertIsNone(_session['terrain'])

    def test_guide_recheck_and_session_isolation(self):
        fixture(self.file, nodata=True)
        self.open()
        p = dict(route_pixels=[[30, 70], [370, 70]], width_m=4.2)
        gap = self.call('inspect_line', **p)
        self.assertEqual(gap['gap']['kind'], 'NoData')
        self.assertAlmostEqual(gap['gap']['pixel'][0], 180, delta=1.5)
        self.assertNotIn('version', _session)
        p['route_pixels'] = [[30, 30], [370, 30]]
        clear = self.call('inspect_line', **p)
        self.assertNotIn('warning', clear)
        self.assertAlmostEqual(clear['length'], 340, delta=.01)
        for extra in (dict(route_pixels=[[1, 1]]), dict(width_m=False), dict(route_pixels=[[0, 0], [500, 100]])):
            with self.assertRaises(ValueError):
                self.call('inspect_line', **dict(p, **extra))
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.call('fit', **p)
        route = self.call('fit', lidar_confirmed=True, follow=False, **p)
        self.call('inspect_line', **p)
        self.assertEqual(route['version'], _session['version'])
        preview = self.prepare(9003)
        old = self.token
        self.apply(preview)
        with self.assertRaisesRegex(ValueError, 'changed'):
            dispatch('survey.fit', dict(p, token=old, lidar_confirmed=True))
        self.assertNotIn('version', _session)
        self.assertFalse(self.call('inspect_line', **p).get('warning'))

    def test_mosaic_rejects_inconsistent_labelled_vertical_references(self):
        for name, vertical, x in [('ground.tif', 5703, 500000.), ('next.tif', 5773, 500420.)]:
            path = self.home/name
            grid(path, self.values, origin=(x, 4000000.))
            with Image.open(path) as im:
                tags = TiffImagePlugin.ImageFileDirectory_v2()
                for key in [33550, 33922]:
                    tags[key] = im.tag_v2[key]
                directory = list(im.tag_v2[34735])
                directory[3] += 1
                tags[34735] = tuple(directory+[4096, 0, 1, vertical])
            Image.fromarray(self.values).save(path, tiffinfo=tags)
        info = self.open(self.file, self.home/'next.tif')['source']
        self.assertIn('vertical references', info['view_only'])
        self.assertFalse(info['advice']['convertible'])

    def test_height_fix_reaches_a_local_import_with_only_source_metadata(self):
        import imported_track
        grid(self.file, self.values, height=9002)
        self.open()
        preview = self.prepare()
        self.apply(preview)
        route = self.call('fit', route_pixels=[[30, 70], [370, 70]], follow=False, lidar_confirmed=True)
        self.file.unlink()
        with patch.object(imported_track, '_store', side_effect=lambda key, name, mode, result: result):
            outcome = self.call('create', version=route['version'], first=0, last=len(route['line'])-1,
                                scale=1, reverse=False, name='Synthetic height check')
        info = outcome['source_metadata']
        self.assertEqual(info['conversion']['metres_per_unit'], .3048)
        self.assertNotIn(str(self.home), json.dumps(info))
        self.assertIn('ground_grid_sha256', info)
        self.assertAlmostEqual(outcome['sample']['center'][0][2], 30.48, places=4)
        self.assertFalse(_session)


if __name__ == '__main__':
    unittest.main()
