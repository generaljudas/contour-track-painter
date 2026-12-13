"""Check that the fence glyph and native mesh use the same long axis."""
import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import project
from fence_orientation import X_AXIS_FENCES


class FenceOrientationTests(unittest.TestCase):
    def test_export_aligns_reported_meshes_and_preserves_other_assets(self):
        control = '/Game/Props/GreeceProps/GreLouGateB/SM_GreLouFenceModularA'
        meshes = sorted(X_AXIS_FENCES) + [control]
        catalog = {m: {'source': m.rsplit('/', 1)[-1], 'group': 'Fences', 'name': m} for m in meshes}
        track = SimpleNamespace(key='fixture', instances={}, scenery={'assets': {}},
                                anchor=lambda x, y: (1, 2, 3, (4, 0)))
        for angle in (0, .73, -1.4):
            doc = {'added': [{'id': str(i), 'asset': m, 'x': 2, 'y': 3, 'angle': angle, 'scale': 1}
                             for i, m in enumerate(meshes)], 'removed': []}
            with patch.object(project, 'validate', return_value=track), patch.object(project, 'catalog', return_value=catalog):
                scene = project.scene_export(doc)
            glyph_axis = [-math.sin(angle), math.cos(angle), 0]
            for item in scene['instances'][:-1]:
                np.testing.assert_allclose(item['axes'][0], glyph_axis, atol=1e-12)
            np.testing.assert_allclose(scene['instances'][-1]['axes'][1], glyph_axis, atol=1e-12)
            self.assertTrue(all(p['angle'] == angle for p in doc['added']))


if __name__ == '__main__':
    unittest.main()
