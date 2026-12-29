import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import assets


class PreviewCacheTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(assets, 'preview_directory', return_value=Path(folder)))
        self.enterContext(patch.object(assets, 'catalog', return_value={'tree': {'group':'Trees'}}))
        png = io.BytesIO()
        Image.new('RGBA', (8, 8), 'green').save(png, 'PNG')
        self.png = png.getvalue()
        self.render = self.enterContext(patch.object(assets, 'render_thumbnail', return_value=self.png))
        self.clear_memory()
        self.addCleanup(self.clear_memory)

    def clear_memory(self):
        for function in (assets.thumbnail, assets.preview_file, assets.read_preview):
            function.cache_clear()

    def test_preview_continues_the_survey_grade_and_keeps_the_road_seam(self):
        import driver_preview as driver
        import numpy as np
        from types import SimpleNamespace
        faces = [[0, 1, 2], [2, 1, 3]]
        lane = dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], triangles=faces)
        bank = dict(vertices=[[1, 0, 0], [3, 0, 1], [1, 1, 0], [3, 1, 1]], triangles=faces)
        track = SimpleNamespace(road=dict(driving_mesh=lane, terrain={'bank': bank}))
        rim = np.array([[1., 0., 0.], [3., 1., 1.]])
        normal = driver._bank_normals(track, rim)
        np.testing.assert_allclose(normal[0], [0, 0, 1])
        np.testing.assert_allclose(normal[1], np.array([-1., 0., 2.])/np.sqrt(5))

    def test_apron_preview_restart_and_corrupt_entry(self):
        import driver_preview as driver
        track = object()
        file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'preview.bin'
        self.addCleanup(driver.habitat_preview.cache_clear)
        rows = [dict(placement=dict(id='edge'), position=[1, 2, 3])]
        with patch.object(driver, '_habitat_file', return_value=file), patch.object(
                driver, '_fit_habitat', return_value=rows) as fit:
            self.assertEqual(driver.habitat_preview(track), rows)
            driver.habitat_preview.cache_clear()
            self.assertEqual(driver.habitat_preview(track), rows)
            fit.assert_called_once()
            file.write_bytes(b'broken')
            driver.habitat_preview.cache_clear()
            self.assertEqual(driver.habitat_preview(track), rows)
            self.assertEqual(fit.call_count, 2)

    def test_concurrent_render_and_restart(self):
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(assets.thumbnail, ['tree','tree'])), [self.png]*2)
        self.render.assert_called_once()
        self.clear_memory()
        self.assertEqual(assets.cached_thumbnail('tree', 0), self.png)
        self.assertEqual(assets.thumbnail('tree'), self.png)
        self.assertIsNone(assets.cached_thumbnail('tree', 1))
        self.render.assert_called_once()

    def test_camera_elevation_is_part_of_the_disk_cache_and_materials_ignore_it(self):
        self.assertEqual(assets.thumbnail('tree', 0, 'top'), self.png)
        self.assertIsNone(assets.cached_thumbnail('tree', 0, 'standard'))
        self.assertEqual(assets.thumbnail('tree', 0), self.png)
        self.assertEqual(self.render.call_count, 2)
        self.clear_memory()
        self.assertEqual(assets.cached_thumbnail('tree', 0, 'top'), self.png)
        with self.assertRaisesRegex(ValueError, 'preview angle'):
            assets.preview_file('tree', 0, 'invalid')
        with patch.object(assets, 'catalog', return_value={'tile': {'group': 'Terrain'}}):
            self.assertEqual(assets.preview_file('tile', 0), assets.preview_file('tile', 1, 'above'))

    def test_corrupt_entry_and_failed_render_can_retry(self):
        file = assets.preview_file('tree', 0)
        file.write_bytes(b'partial')
        self.render.side_effect = ValueError('Unavailable')
        with self.assertRaisesRegex(ValueError, 'Unavailable'):
            assets.thumbnail('tree')
        self.render.side_effect = None
        self.assertEqual(assets.thumbnail('tree'), self.png)
        self.assertEqual(file.read_bytes(), self.png)


if __name__ == '__main__':
    unittest.main()
