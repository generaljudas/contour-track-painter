"""Regression checks for stock crowd atlas previews and the asset chooser."""

import io
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import project
import textured_preview


class SpectatorPreviewTests(unittest.TestCase):
    def test_generated_crowd_render_uses_one_skin(self):
        atlas = np.full((4, 4, 4), 255, dtype=np.uint8)
        atlas[:2, :2, :3] = (255, 0, 0)
        atlas[:2, 2:, :3] = (0, 255, 0)
        atlas[2:, :2, :3] = (0, 0, 255)
        atlas[2:, 2:, :3] = (255, 255, 0)
        vertices = np.array([[-1, 0, 0], [1, 0, 0], [-1, 0, 2], [1, 0, 2]])
        uv = np.array([[0., .99], [.99, .99], [0., 0.], [.99, 0.]])[:, None]
        faces = np.array([[0, 1, 2], [1, 3, 2]])

        def colors(material):
            model = dict(vertices=vertices, uv=uv, normals=np.zeros((4, 3)),
                         sections=[dict(material=material, faces=faces)])
            content = textured_preview.render(model, angle=-.62)
            rgba = np.asarray(Image.open(io.BytesIO(content)))
            return np.unique(rgba[rgba[:, :, 3] > 0, :3], axis=0)

        with patch.object(textured_preview, 'material_texture', return_value=atlas):
            crowd = colors('/Game/Data/Crowd/CrowdMeshes/Spectator01/MI_Spectator_01_Generated')
            ordinary = colors('/Game/Props/Rally/MI_Sign')
        np.testing.assert_array_equal(crowd, [[183, 0, 0]])
        self.assertEqual(len(ordinary), 4)

    def test_crowd_weights_are_hidden_but_people_and_props_remain_available(self):
        def available(path):
            name = path.rsplit('/', 1)[-1]
            return project.asset_available(dict(path=path, name=name, source=name))

        person = '/Game/Data/Crowd/CrowdMeshes/Spectator01/'
        prop = '/Game/Data/Crowd/CrowdAddMeshes/Flag/'
        for path in (person + 'LOD0/Weights/SM_spectator_01_Generated_Weights',
                     prop + 'LOD0/Weights/SM_Flag_Generated_Weights'):
            self.assertFalse(available(path))
        for path in (person + 'SM_spectator_01_Generated', prop + 'SM_Flag_Generated'):
            self.assertTrue(available(path))


if __name__ == '__main__':
    unittest.main()
