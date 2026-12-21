"""Temporary import, independent geometry and local repairs. No user workspace or game."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import laspy
import numpy as np
from PIL import Image, TiffImagePlugin
from pyproj import CRS, Transformer

import imported_track
import project
from automation import dispatch
from survey_source import read
from test_lidar_import import fixture


class SurveyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root/'sample.tif'
        fixture(self.path)
        store = patch.object(imported_track, '_store', side_effect=lambda key, name, mode, result: result)
        self.store = store.start()
        self.addCleanup(store.stop)

    def open(self, path=None):
        return dispatch('survey.open', dict(paths=[str(path or self.path)]))

    def test_independent_smoothing_and_repeatable_review(self):
        with Image.open(self.path) as image:
            pixels = np.array(image)
            tags = {k: image.tag_v2[k] for k in (33550, 33922, 34735, 42113)}
        pixels[:, 180:183] += .12
        Image.fromarray(pixels).save(self.path, tiffinfo=tags)
        args = dict(token=self.open()['token'], route_pixels=[[40, 70], [160, 65], [185, 71],
                    [210, 65], [370, 70]], follow=False, lidar_confirmed=True)
        def fit(**options):
            return dispatch('survey.fit', dict(args, **options))

        base = fit()
        turns = fit(turn_smoothing_m=12)
        road = np.asarray(turns['line'])
        self.assertFalse(np.array_equal(base['line'], road))
        np.testing.assert_array_equal(road[[0, -1], :2], np.asarray(base['line'])[[0, -1], :2])
        # Original planar slope plus the measured bump on the new line.
        x, y = road[:, :2].T
        bump = np.interp(x, [179, 180, 182, 183], [0, .12, .12, 0])
        np.testing.assert_allclose(road[:, 3], 100+.02*x+.01*y+bump, atol=.0002)
        self.assertNotIn('measured_elevations', turns)
        both = fit(turn_smoothing_m=12, ground_smoothing_m=3)
        filtered = np.asarray(both['line'])
        np.testing.assert_array_equal(road[:, :2], filtered[:, :2])
        np.testing.assert_allclose(road[:, 3], both['measured_elevations'], atol=.0001)
        self.assertGreater(np.max(road[:, 3]-filtered[:, 3]), .04)
        self.assertEqual(base['line'], fit(turn_smoothing_m=0, ground_smoothing_m=0)['line'])
        with self.assertRaisesRegex(ValueError, 'Review'):
            dispatch('survey.create', dict(token=args['token'], version=both['version'], name='Stale'))
        fresh = fit(turn_smoothing_m=12, ground_smoothing_m=3)
        self.assertEqual(both['line'], fresh['line'])
        result = dispatch('survey.create', dict(token=args['token'], version=fresh['version'], name='Bumpy'))
        sample = result['sample']
        self.assertEqual(sample['source']['turn_smoothing_m'], 12)
        self.assertEqual(sample['source']['ground_smoothing_m'], 3)
        np.testing.assert_allclose(np.array(sample['center'])[:, 2], filtered[:, 3], atol=.0001)
        np.testing.assert_allclose(np.array(result['road']['centre'])[:, 2],
                                   filtered[:, 3]-filtered[0, 3], atol=.0002)

    def test_ground_only_keeps_lateral_slope_and_rejects_invalid_settings(self):
        args = dict(token=self.open()['token'], route_pixels=[[35, 70], [370, 70]],
                    follow=False, lidar_confirmed=True)
        for key, limit in [('turn_smoothing_m', 20), ('ground_smoothing_m', 8)]:
            for bad in (True, -1, '1', None, np.nan, limit+1):
                with self.assertRaisesRegex(ValueError, key):
                    dispatch('survey.fit', dict(args, **{key: bad}))
        raw = dispatch('survey.fit', args)
        road = dispatch('survey.fit', dict(args, ground_smoothing_m=8))
        np.testing.assert_array_equal(np.array(road['line'])[:, :2], np.array(raw['line'])[:, :2])
        np.testing.assert_allclose(np.array(road['line'])[:, 3:], np.array(raw['line'])[:, 3:], atol=.001)

    def test_session_trim_scale_reverse_and_revision(self):
        source = self.open()
        self.assertTrue(source['preview'].startswith('data:image/png;base64,'))
        args = dict(token=source['token'], route_pixels=[[35, 70], [370, 70]], credit='Example DTM')
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            dispatch('survey.fit', args)
        args.update(lidar_confirmed=True)
        route = dispatch('survey.fit', args)
        first, last = 5, len(route['line'])-10
        create = dict(token=source['token'], version=route['version'], first=first, last=last,
                      reverse=True, scale=1.25, name='Scaled')
        for change in [dict(version='old'), dict(scale=True), dict(first=-1), dict(scale=2),
                       dict(last=5), dict(last=9), dict(repairs=[1]), dict(token='stale')]:
            with self.assertRaises(ValueError):
                dispatch('survey.create', dict(create, **change))
        self.store.assert_not_called()
        self.path.unlink()
        result = dispatch('survey.create', create)
        road, source = result['road'], result['source_metadata']
        self.assertAlmostEqual(road['width'], 5.25)
        self.assertAlmostEqual(road['station'][-1], 1.25*(route['line'][last][2]-route['line'][first][2]), places=3)
        self.assertEqual(len(road['centre']), last-first+1)
        self.assertAlmostEqual(road['centre'][-1][2], -1.25*(route['line'][last][3]-route['line'][first][3]), places=3)
        self.assertAlmostEqual(road['survey_forward'][0], -1)
        self.assertGreater(len(road['survey_hills']), 0)
        self.assertEqual(source['simulation_derivation']['xyz_scale'], 1.25)
        self.assertEqual(source['credit'], 'Example DTM')
        self.assertNotIn(str(self.root), str(source))
        self.assertEqual(result['sample']['source'], source)
        with self.assertRaises(ValueError):
            dispatch('survey.create', create)

    def test_right_bend_and_sloping_ground_follow_the_guide_in_both_directions(self):
        from stagegen.pacenotes import generate

        # Pixel rows increase southwards. The fixture rises 2% east and 1% south.
        points = [[40, 40], [140, 40], [225, 55], [310, 105]]
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                token = self.open()['token']
                route = dispatch('survey.fit', dict(token=token, route_pixels=points,
                                 follow=False, lidar_confirmed=True))
                pixels = np.array(route['line'])[4:-5, :2]
                if reverse:
                    pixels = pixels[::-1]
                scale = 1.25
                result = dispatch('survey.create', dict(token=token, version=route['version'],
                                  first=4, last=len(pixels)+3, reverse=reverse, scale=scale, name='Bend'))
                road = result['road']
                centre = np.array(road['centre'])
                turn, = generate(centre)
                self.assertTrue(turn.text.startswith('Left' if reverse else 'Right'))
                # Rotate the road back onto the map using only the reviewed start bearing.
                forward = pixels[1]-pixels[0]
                x, y = forward / np.linalg.norm(forward)
                rotation = np.array([[x, y], [-y, x]])
                np.testing.assert_allclose(centre[:, :2] @ rotation, (pixels-pixels[0])*scale, atol=.03)
                for mesh in [road['driving_mesh'], *road['terrain'].values()]:
                    vertices = np.array(mesh['vertices'])
                    expected = vertices[:, :2] @ rotation @ [.02, .01]
                    np.testing.assert_allclose(vertices[:, 2], expected, atol=.001)
                hills = np.array(road['survey_hills'])
                self.assertGreater(len(hills), 0)
                np.testing.assert_allclose(hills[:, 2], hills[:, :2] @ rotation @ [.02, .01], atol=.002)

    def test_gpx_and_missing_coverage(self):
        token = self.open()['token']
        inverse = Transformer.from_crs(32612, 4326, always_xy=True)
        path = self.root/'guide.gpx'
        xml = '<gpx><trk><trkseg>'
        for x in [500030.5, 500370.5]:
            lon, lat = inverse.transform(x, 3999929.5)
            xml += f'<trkpt lat="{lat}" lon="{lon}"/>'
        path.write_text(xml+'</trkseg></trk></gpx>')
        pixels = dispatch('survey.guide', dict(token=token, path=str(path)))
        np.testing.assert_allclose(pixels, [[30, 70], [370, 70]], atol=.01)
        dispatch('survey.close', dict(token=token))
        fixture(self.path, nodata=True)
        with self.assertRaisesRegex(ValueError, 'Missing ground near'):
            dispatch('survey.fit', dict(token=self.open()['token'], route_pixels=pixels, lidar_confirmed=True))
        self.store.assert_not_called()

    def test_multi_tile_gap_and_misalignment(self):
        other = self.root/'more.tif'
        def tile(x):
            with Image.open(self.path) as im:
                tags = TiffImagePlugin.ImageFileDirectory_v2()
                for k in (33550, 34735):
                    tags[k] = im.tag_v2[k]
                tags[33922] = (0., 0., 0., x, 4000000., 0.)
                im.save(other, tiffinfo=tags)
        tile(500420.)
        terrain, source = read([other, self.path])
        self.assertEqual(terrain.width, 840)
        self.assertEqual(len(source['tiles']), 2)
        self.assertAlmostEqual(terrain.sample([[500430.5, 3999929.5]])[0], 100.9, places=4)
        tile(500425.)
        self.assertTrue(np.isnan(read([other, self.path])[0].values[:, 421]).all())
        tile(500420.25)
        with self.assertRaisesRegex(ValueError, 'aligned'):
            read([self.path, other])

    def test_las_laz_ground_only_and_unclassified_overview(self):
        h = laspy.LasHeader(point_format=3, version='1.2')
        h.add_crs(CRS.from_epsg(32612))
        data = laspy.LasData(h)
        y, x = np.mgrid[:80, :220]
        data.x = 500000.+np.tile(x.ravel(), 2)
        data.y = 4000000.+np.tile(y.ravel(), 2)
        data.z = np.repeat([100., 123.], x.size)
        data.classification = np.repeat([2, 5], x.size).astype('u1')
        for ext in ('las', 'laz'):
            path = self.root/('points.'+ext)
            data.write(path)
            result = self.open(path)
            self.assertEqual(result['source']['ground_points'], x.size)
            self.assertEqual(result['source']['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            road = dispatch('survey.fit', dict(token=result['token'], route_pixels=[[20,40], [200,40]],
                                               lidar_confirmed=True))
            np.testing.assert_allclose(np.array(road['line'])[:, 3], 100.)
        data.classification = np.zeros(2*x.size, dtype='u1')
        data.write(path)
        result = self.open(path)
        self.assertIn('View only', result['source']['view_only'])
        with self.assertRaises(ValueError):
            dispatch('survey.fit', dict(token=result['token'], route_pixels=[[20,40], [200,40]], lidar_confirmed=True))

    def test_real_sag_is_local_opt_in_and_not_found_on_hafren(self):
        clean = dispatch('survey.open', dict(id='hafren-ridge'))
        self.assertEqual(clean['route']['repairs'], [])
        source = dispatch('survey.open', dict(id='north-wales-run'))
        review = source['route']
        fix, = review['repairs']
        self.assertAlmostEqual(review['line'][fix['index']][2], 12422.44, places=1)
        self.assertAlmostEqual(fix['lift_m'], .92, places=2)
        self.assertAlmostEqual(fix['before_pct'], 38.52, places=2)
        self.assertLess(fix['after_pct'], 17)
        args = dict(token=source['token'], version=review['version'], name='Repaired', repairs=[fix['index']])
        with self.assertRaisesRegex(ValueError, 'entire repair'):
            dispatch('survey.create', dict(args, last=fix['index']))
        result = dispatch('survey.create', args)
        _, meta, sample, original = imported_track.read_starter('north-wales-run')
        before, after = np.array(sample['heights']), np.array(result['sample']['heights'])
        self.assertEqual(result['source_metadata']['credit'], meta['source']['credit'])
        self.assertEqual(result['source_metadata']['osm_ways'], meta['source']['osm_ways'])
        self.assertFalse(np.array_equal(before, after))
        for part in [slice(0,fix['first']),slice(fix['last']+1,None)]:
            np.testing.assert_array_equal(before[part], after[part])
        np.testing.assert_array_equal(np.array(original['centre'])[:, :2], np.array(result['road']['centre'])[:, :2])
        self.assertTrue(np.all(np.diff(result['road']['station']) > 0))
