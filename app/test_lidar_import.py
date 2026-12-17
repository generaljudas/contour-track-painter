"""Import real georeferencing and sampled elevation, without game-folder writes."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, TiffImagePlugin
import project  # Configure the existing authoring module path.
from lidar_import import TerrainRaster, inspect_file, prepare


def fixture(path, *, units=9001, nodata=False):
    yy, xx = np.mgrid[:140, :420]
    elevations = (100 + .02*xx + .01*yy).astype('f4')
    if nodata:
        elevations[65:75, 180:190] = -9999
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[33550] = (1., 1., 0.)
    tags[33922] = (0., 0., 0., 500000., 4000000., 0.)
    tags[34735] = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1,
                   3072, 0, 1, 32612, 3076, 0, 1, units)
    tags[42113] = '-9999'
    Image.fromarray(elevations).save(path, tiffinfo=tags)


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='contour-lidar-test-')
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)/'survey.tif'
        fixture(self.path)

    def test_preview_and_georeferencing(self):
        info = inspect_file(self.path)
        self.assertEqual((info['width'], info['height'], info['crs_epsg']), (420, 140, 32612))
        self.assertTrue(info['preview_png'].startswith('data:image/png;base64,'))
        raster = TerrainRaster(self.path)
        xy = raster.world([[20, 30]])
        np.testing.assert_allclose(xy, [[500020.5, 3999969.5]])
        np.testing.assert_allclose(raster.sample(xy), [100.7], atol=1e-5)

    def test_short_painting_window_preserves_survey_approach_and_runout(self):
        result = prepare(self.path, [[30, 70], [380, 70]], 'TestSurvey', 'Survey test',
                         test_length_m=18.288, lidar_confirmed=True)
        sample, window = result['sample'], result['test_window']
        self.assertAlmostEqual(window['length_m'], 18.288)
        self.assertEqual(window['approach_m'], 40)
        self.assertGreater(window['from_m'], window['horizontal_from_m'])
        self.assertGreater(window['road_length_m'], window['length_m'])
        self.assertAlmostEqual(sample['center'][-1][0], 98.288)
        self.assertAlmostEqual(sample['center'][-1][2]-sample['center'][0][2], 98.288*.02, places=4)
        self.assertGreater(result['road']['station'][-1], 98)
        self.assertEqual(sample['source']['sha256'], TerrainRaster(self.path).sha256)

    def test_direct_import_keeps_north_on_the_left_when_heading_east(self):
        result = prepare(self.path, [[30, 70], [130, 70], [330, 50]], 'Test', 'Test',
                         lidar_confirmed=True)
        road = result['road']
        np.testing.assert_allclose(road['centre'][-1][:2], [300, -20])
        left, right = road['mesh']['vertices'][:2]
        self.assertLess(left[2], right[2])  # Ground rises to the south.

    def test_rejects_unconfirmed_nonmetre_and_missing_ground(self):
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            prepare(self.path, [[30, 70], [380, 70]], 'Test', 'Test')
        fixture(self.path, units=9002)
        with self.assertRaisesRegex(ValueError, 'units must be metres'):
            TerrainRaster(self.path)
        fixture(self.path, nodata=True)
        with self.assertRaisesRegex(ValueError, 'missing LiDAR'):
            prepare(self.path, [[30, 70], [380, 70]], 'Test', 'Test', lidar_confirmed=True)

    def test_rejects_raw_laz_and_unmeasured_padding(self):
        wrong = Path(self.directory.name)/'scan.laz'
        wrong.write_bytes(b'not an elevation raster')
        with self.assertRaisesRegex(ValueError, 'raw LAS/LAZ'):
            TerrainRaster(wrong)
        with self.assertRaisesRegex(ValueError, 'enough measured'):
            prepare(self.path, [[30, 70], [100, 70]], 'Test', 'Test',
                    test_length_m=18.288, lidar_confirmed=True)

    def test_authored_corner_does_not_collide_with_regular_sampling(self):
        result = prepare(self.path, [[30, 70], [130.02, 70], [380, 70]], 'Test', 'Test',
                         lidar_confirmed=True)
        self.assertTrue(any(abs(row[0]-100.02) < 1e-5 for row in result['sample']['center']))


if __name__ == '__main__':
    unittest.main()
