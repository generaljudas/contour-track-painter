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

    def test_concurrent_render_and_restart(self):
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(assets.thumbnail, ['tree','tree'])), [self.png]*2)
        self.render.assert_called_once()
        self.clear_memory()
        self.assertEqual(assets.cached_thumbnail('tree', 0), self.png)
        self.assertEqual(assets.thumbnail('tree'), self.png)
        self.assertIsNone(assets.cached_thumbnail('tree', 1))
        self.render.assert_called_once()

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
