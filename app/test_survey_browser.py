"""Exercise large surveys through small fixtures, without network or a game."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import laspy
import numpy as np
from PIL import Image
from pyproj import CRS

import project  # Configure the bundled authoring imports.
from automation import dispatch
from survey_blocks import RasterTile
from survey_review import _session, close_session
from survey_source import read, shade
from test_survey_assist import cloud, grid
from test_survey_trace import hillside, centre


class Browse(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(close_session)
        self.home = Path(tmp.name)
        self.file = self.home / 'ground.tif'
        self.box = [[0, 0], [640, 240]]
        self.heights = hillside()
        grid(self.file, self.heights, height=9001)

    def start(self, *files, mode=True):
        info = dispatch('survey.open', dict(paths=[str(p) for p in files or [self.file]], assist=True, browse=mode))
        self.token = info['token']
        return info

    def call(self, name, **args):
        return dispatch('survey.'+name, dict(token=self.token, **args))

    def test_explore_then_cancel_or_use(self):
        original = self.file.read_bytes()
        info = self.start()
        self.assertTrue(info['source']['overview'])
        self.assertIsNone(_session['terrain'])
        result = self.call('search_area', bounds=self.box)
        self.assertTrue(result['choices'])
        for road in result['choices']:
            heights = road['elevation_m']
            self.assertAlmostEqual(road['rise'], heights[-1]-heights[0], delta=.065)
            self.assertGreaterEqual(len(heights), 54)
        self.assertIsNone(_session['terrain'])
        opened = self.call('open_area', bounds=self.box)
        self.token = opened['token']
        terrain = _session['terrain']
        np.testing.assert_array_equal(terrain.values, self.heights.astype('f4'))
        reviewed = self.call('fit', route_pixels=result['choices'][0]['points'], follow=False, lidar_confirmed=True)
        self.assertEqual(self.call('overview')['preview'], info['preview'])
        a = self.call('preview_area', bounds=[[100, 0], [610, 240]], trace=True,
                      route_pixels=[[15, centre(115)], [470, centre(570)]])
        b = self.call('preview_area', bounds=[[10, 0], [590, 230]])
        self.assertGreater(a['choices'][0]['length'], 400)
        with self.assertRaisesRegex(ValueError, 'preview changed'):
            self.call('use_ground', revision=a['revision'])
        self.assertIs(terrain, _session['terrain'])
        self.assertEqual(reviewed['version'], _session['version'])
        token = self.call('use_ground', revision=b['revision'])['token']
        with self.assertRaisesRegex(ValueError, 'survey changed'):
            self.call('overview')
        self.token = token
        self.assertNotIn('version', _session)
        np.testing.assert_array_equal(_session['terrain'].world([0, 0]), terrain.world([10, 0]))
        self.assertEqual(self.file.read_bytes(), original)

    def test_strict_direct_import_unchanged_large_combined_extent(self):
        other = self.home / 'distant.tif'
        grid(other, self.heights, origin=(510000., 3990000.))
        with self.assertRaisesRegex(ValueError, '64 million'):
            dispatch('survey.open', dict(paths=[str(self.file), str(other)]))
        s = self.start(self.file, other, mode='auto')['source']
        self.assertEqual([s['width'], s['height']], [10640, 10240])
        self.assertFalse(s['full_grid'])
        with self.assertRaisesRegex(ValueError, 'smaller'):
            self.call('open_area', whole=True)
        self.assertTrue(self.call('search_area', bounds=[[1600, 1600], [3200, 3200]])['empty'])
        for box in ([[0, 0], [10000, 5000]], [[-1, 0], [500, 200]], [[0, 0], [0, 200]],
                    [[0, 0], [500., 200.]], [[0, 0], [500, 13000]], [[], []], None):
            with self.assertRaises(ValueError):
                self.call('open_area', bounds=box)
        self.call('open_area', bounds=[[10000, 10000], [10640, 10240]])
        np.testing.assert_array_equal(_session['terrain'].world([0, 0]), [510000.5, 3989999.5])

    def test_native_windows_match_full_ground_even_across_tile_seams(self):
        other = self.home / 'next.tif'
        grid(self.file, self.heights[:, :320], point=True, step=(.5, 1.25))
        grid(other, self.heights[:, 320:], point=True, step=(.5, 1.25), origin=(500160., 4000000.))
        self.start(other, self.file)
        opened = self.call('open_area', bounds=[[70, 20], [555, 214]])
        self.token = opened['token']
        whole, _ = read([self.file, other])
        part = _session['terrain']
        np.testing.assert_array_equal(part.values, whole.values[20:214, 70:555])
        np.testing.assert_array_equal(part.world([5, 8]), whole.world([75, 28]))
        self.call('open_area', whole=True)
        np.testing.assert_array_equal(_session['terrain'].values, whole.values)
        grid(other, self.heights[:, 320:], point=True, step=(.5, 1.25), origin=(500159., 4000000.))
        self.start(self.file, other)
        with self.assertRaisesRegex(ValueError, 'disagree'):
            self.call('open_area', bounds=[[0, 0], [638, 240]])

    def test_compressed_strips_and_nodata(self):
        self.heights[50:100, 10:28] = -9999
        grid(self.file, self.heights, nodata=-9999)
        with Image.open(self.file) as f:
            tags = {k: v for k, v in f.tag_v2.items() if k >= 33000}
        for compression in ('tiff_lzw', 'tiff_adobe_deflate', 'raw'):
            with self.subTest(compression=compression):
                Image.fromarray(self.heights.astype('f4')).save(self.file, compression=compression, tiffinfo=tags)
                ref, _ = read([self.file])
                tile = RasterTile(self.file)
                window = tile.read(np.arange(5, 625), np.arange(2, 238))
                np.testing.assert_array_equal(window, ref.values[2:238, 5:625])
                self.assertTrue(np.isnan(window[52, 10]))
                self.assertEqual(self.start(mode='auto')['source']['width'], 640)
                self.assertFalse(_session.get('browser'))

    def test_100_million_cell_sparse_tiff_without_allocating_the_extent(self):
        from PIL import TiffImagePlugin
        # One real 256 x 256 uncompressed tile, then absent blocks.
        with Image.open(self.file) as f:
            tags = {k: v for k, v in f.tag_v2.items() if k >= 33000}
        size = 256
        blocks = 40*40
        tags.update({256: size*40, 257: size*40, 258: (32,), 259: 1, 262: 1, 277: 1,
                     322: size, 323: size, 339: (3,), 325: (size*size*4,)+(0,)*(blocks-1),
                     324: (65536,)+(0,)*(blocks-1)})
        directory = TiffImagePlugin.ImageFileDirectory_v2()
        for k, v in tags.items():
            directory[k] = v
        with self.file.open('wb') as f:
            directory.save(f)
            self.assertLess(f.tell(), 65536)
            f.seek(65536)
            f.write(np.full((size, size), 456., 'f4').tobytes())
        s = self.start(mode='auto')['source']
        self.assertTrue(s['overview'])
        self.assertEqual(s['width'], 10240)
        result = self.call('open_area', bounds=[[0, 0], [512, 512]])
        self.assertEqual(result['source']['coverage']['missing'], 3*size*size)
        self.assertEqual(_session['terrain'].values[10, 10], 456.)
        self.assertTrue(np.isnan(_session['terrain'].values[10, 340]))

    def test_source_changed_no_stale_acceptance(self):
        self.start()
        plan = self.call('preview_area', bounds=self.box)
        with self.file.open('ab') as f:
            f.write(b'change')
        for method, args in [('search_area', dict(bounds=self.box)), ('open_area', dict(bounds=self.box)),
                             ('use_ground', dict(revision=plan['revision']))]:
            with self.assertRaisesRegex(ValueError, 'changed'):
                self.call(method, **args)
        self.assertIsNone(_session['terrain'])

    def test_zoom_in_on_true_cells_without_mutating_ground_or_pending_revision(self):
        self.heights[22:30, 161:168] = np.nan
        grid(self.file, self.heights)
        with patch('survey_browser.OVERVIEW_SIDE', 140):
            self.start()
            a = self.call('preview_area', bounds=self.box)
            image = self.call('map_detail', bounds=[[80, 10], [180, 80]])
            expected = shade(self.heights[10:80, 80:180].astype('f4'), [1, 1], _session['browser'].tint)
            self.assertEqual(image['preview'], expected)
            self.assertIsNone(_session['terrain'])
            self.assertIn('token', self.call('use_ground', revision=a['revision']))

    def test_endpoint_failure_keeps_marks_and_reports_direct_gap(self):
        self.heights[:, 225:300] = np.nan
        grid(self.file, self.heights)
        self.start()
        original = self.call('preview_area', bounds=self.box)
        p = self.call('preview_area', bounds=self.box, trace=True,
                      route_pixels=[[75, centre(75)], [520, centre(520)]])
        self.assertFalse(p['choices'])
        self.assertIn('gap', p['message'])
        self.assertNotIn('revision', p)
        with self.assertRaisesRegex(ValueError, 'preview changed'):
            self.call('use_ground', revision=original['revision'])
        self.assertIsNone(_session['terrain'])
        self.assertEqual(_session['token'], self.token)

    def test_multiple_clouds_progress_and_classification(self):
        left, right = self.home/'left.las', self.home/'right.laz'
        cloud(left, CRS.from_epsg(32612))
        shifted = laspy.read(left)
        shifted.x = np.asarray(shifted.x)+220.
        shifted.write(right)
        with patch('survey_browser.CHUNK', 2500):
            info = self.start(left, right, mode='auto')
            self.assertIn('progress', info)
            with self.assertRaisesRegex(ValueError, 'Finish opening'):
                self.call('open_area', bounds=[[0, 0], [100, 60]])
            self.call('close')
            self.assertFalse(_session)
            info = self.start(left, right, mode='auto')
            while 'progress' in info:
                info = self.call('overview')
            self.assertEqual(info['source']['width'], 440)
            with patch('survey_browser.MAP_POINT_BUDGET', 500):
                self.assertTrue(self.call('map_detail', bounds=[[70, 0], [270, 50]])['deferred'])
            self.assertIn('preview', self.call('map_detail', bounds=[[70, 0], [270, 50]]))
            self.assertIsNone(_session['terrain'])
            region = self.call('open_area', bounds=[[90, 0], [400, 70]])
            self.token = region['token']
            self.assertTrue(np.all(_session['terrain'].values == 100.))
            self.assertEqual(region['source']['ground_points'], 310*70)
            next_grid = self.call('prepare_ground', grid_m=2, measured_only=True)
            self.assertEqual(next_grid['source']['width'], 155)
            self.token = self.call('use_ground', revision=next_grid['revision'])['token']
            self.assertTrue(np.all(_session['terrain'].values == 100.))
            self.assertEqual(self.call('overview')['preview'], info['preview'])
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            self.start(left, left)
        cloud(right, CRS.from_epsg(32611))
        with self.assertRaisesRegex(ValueError, 'coordinate system'):
            self.start(left, right)

    def test_unclassified_or_truncated_cloud_rejected(self):
        path = self.home/'one.las'
        cloud(path, CRS.from_epsg(32612), classified=False)
        with self.assertRaisesRegex(ValueError, 'class 2'):
            self.start(path)
        path.write_bytes(path.read_bytes()[:-256])
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            self.start(path)
