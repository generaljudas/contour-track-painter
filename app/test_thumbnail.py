"""No stock data required. Check scan conversion, fallback labels and cache metadata."""

import io
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import assets
import textured_preview as preview


class ScanTests(unittest.TestCase):
    def test_overlaps_cutouts_ties_winding_and_wrapped_uvs(self):
        # Two coincident faces at the same depth. The first has a cutout.
        # A clipped triangle behind them is only visible through other holes.
        xy = np.array([[1.5, 2.5], [13.5, 2.5], [4.5, 14.5]] * 2 +
                      [[-1., -5.], [-1., 21.], [26., 1.], [7., 7.], [7., 10.], [7., 14.]])
        depth = np.repeat([2., 2., 1., 8.], 3)
        uv = np.array([[-1., 0.], [1., 0.], [0., 1.], [.4, 0.], [.4, 0.], [.4, 0.],
                       [.9, .9], [.9, .9], [.9, .9], [0., 0.], [0., 0.], [0., 0.]])
        tex = np.array([[[250, 0, 0, 89], [20, 200, 10, 90], [12, 0, 90, 255]],
                        [[80, 20, 90, 255], [30, 40, 50, 0], [55, 60, 72, 255]]], np.uint8)
        faces = np.arange(12).reshape(-1, 3)
        size = 17
        expected = np.zeros((size, size, 4), np.uint8)
        expected_z = np.full((size, size), -np.inf)
        # Independent pixel loop. Draw two passes to check strict depth across batches.
        for y, x in np.ndindex(size, size):
            for face in faces:
                (ax, ay), (bx, by), (cx, cy) = xy[face]
                den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(den) < 1e-5:
                    continue
                u = ((by - cy) * (x + .5 - cx) + (cx - bx) * (y + .5 - cy)) / den
                t = ((cy - ay) * (x + .5 - cx) + (ax - cx) * (y + .5 - cy)) / den
                q = 1 - u - t
                z = u * depth[face[0]] + t * depth[face[1]] + q * depth[face[2]]
                if min(u, t, q) < 0 or z <= expected_z[y, x]:
                    continue
                a, b, c = uv[face]
                uu, vv = u * a + t * b + q * c
                colour = tex[int(np.floor(vv * 2)) % 2, int(np.floor(uu * 3)) % 3]
                if colour[3] >= 90:
                    expected[y, x, :3] = np.clip(colour[:3] * (u + t + q), 0, 255)
                    expected[y, x, 3] = 255
                    expected_z[y, x] = z
        for pieces in ([faces], [faces[:1], faces[1:]]):
            buffers = np.zeros((size ** 2, 4), np.uint8), np.full(size ** 2, -np.inf), np.empty(size ** 2, int)
            with patch.object(preview, '_SIZE', size):
                for piece in pieces:
                    preview._section(buffers, piece, xy, depth, uv, np.ones(12), tex)
            np.testing.assert_array_equal(buffers[0].reshape(expected.shape), expected)
            np.testing.assert_array_equal(buffers[1].reshape(expected_z.shape), expected_z)

    def test_bounded_runs_include_empty_rows_and_final_span(self):
        batches = list(preview._runs(np.array([0, 3, 0, 2, 1, 1, 0, 3]), budget=4))
        self.assertTrue(all(len(row) <= 4 for row, _ in batches))
        np.testing.assert_array_equal(np.concatenate([row for row, _ in batches]), [1, 1, 1, 3, 3, 4, 5, 7, 7, 7])
        np.testing.assert_array_equal(np.concatenate([dx for _, dx in batches]), [0, 1, 2, 0, 1, 0, 0, 0, 1, 2])

    def test_missing_slots_use_geometry_and_do_not_relax_native_checks(self):
        vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 0., 1.]])
        faces = np.array([[0, 1, 2]])
        with patch.object(assets, "catalog", return_value={"prop": {"group": "Props"}}), \
                patch.object(assets, "native_mesh", side_effect=ValueError("Unsupported")), \
                patch.object(assets, "mesh", return_value=(None, None, None, vertices, faces)) as mesh:
            data = assets.render_thumbnail("prop", -.62)
            self.assertEqual(assets.preview_mode(data), "shape")
            self.assertGreater(np.count_nonzero(np.asarray(Image.open(io.BytesIO(data)))[:320, :, 3]), 20000)
            with self.assertRaises(ValueError):
                assets.native_mesh("prop")
            mesh.side_effect = ValueError("No static LOD")
            self.assertEqual(assets.preview_mode(assets.render_thumbnail("prop", 0)), "no-mesh")
            with self.assertRaises(KeyError):
                assets.render_thumbnail("unknown", 0)

    def test_edge_on_mesh_keeps_rotation_available(self):
        model = preview.geometry(np.array([[0., 1., 0.], [0., 0., 0.], [0., 0., 1.]]), np.array([[0, 1, 2]]))
        self.assertEqual(assets.preview_mode(preview.render(model, -.62)), 'edge-on')
        self.assertEqual(assets.preview_mode(preview.render(model, 0)), 'shape')

    def test_overhead_view_of_a_flat_piece_and_invalid_elevation(self):
        model = preview.geometry(np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]), np.array([[0, 1, 2]]))
        self.assertEqual(assets.preview_mode(preview.render(model, 0, elevation='level')), "edge-on")
        above = Image.open(io.BytesIO(preview.render(model, -.62, elevation='top')))
        self.assertGreater(np.count_nonzero(np.asarray(above)[:374, :, 3]), 58000)
        with self.assertRaisesRegex(ValueError, 'preview angle'):
            preview.render(model, 0, elevation='unexpected')

    def test_missing_colour_is_marked_for_whole_or_partial_mesh(self):
        vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 0., 1.], [1., 0., 1.]])
        model = preview.geometry(vertices, np.array([[0, 1, 2], [1, 3, 2]]))
        model["sections"] = [dict(faces=[[0, 1, 2]], material="leaf"), dict(faces=[[1, 3, 2]], material=None)]
        with patch.object(preview, "material_texture", return_value=np.full((2, 2, 4), 255, np.uint8)) as tex:
            self.assertEqual(assets.preview_mode(preview.render(model)), "partial")
            tex.return_value[:, :, 3] = 0
            self.assertEqual(assets.preview_mode(preview.render(model)), "shape")
            tex.side_effect = KeyError("No colour")
            self.assertEqual(assets.preview_mode(preview.render(model)), "shape")
        with patch.object(preview, "game") as game, self.assertRaises(ValueError):
            preview.material_texture("/Engine/EngineMaterials/WorldGridMaterial")
        game.assert_not_called()

    def test_material_references_and_symbols_do_not_fake_source_art(self):
        pixels = np.full((4, 4, 4), [51, 85, 90, 0], np.uint8)
        with patch.object(assets, "catalog", return_value={"road": {"group": "Terrain"}}), \
                patch.object(assets, "texture_swatch", side_effect=ValueError("No resident mip")), \
                patch.object(preview, "material_texture", return_value=pixels) as texture:
            data = assets.render_thumbnail("road", 0)
            self.assertEqual(assets.preview_mode(data), "reference")
            with Image.open(io.BytesIO(data)) as image:
                self.assertEqual(image.getpixel((95, 63)), (51, 85, 90, 255))
            texture.side_effect = ValueError("Unknown")
            self.assertEqual(assets.preview_mode(assets.render_thumbnail("road", 0)), "no-swatch")
            texture.side_effect = OSError("Temporary failure")
            with self.assertRaises(OSError):
                assets.render_thumbnail("road", 0)

class LandscapePreviewTests(unittest.TestCase):
    @staticmethod
    def streams(wide, *, limit=3, end=True):
        # Four vertices and two triangles. The loose first index match is a
        # one-triangle fragment inside an earlier stream.
        lod = SimpleNamespace(n=4, pos_off=72, index_bufs=[(110, 6, 2)])
        data = bytearray(72 + 4 * 12)
        data[:2] = b'\x05\x08'
        struct.pack_into('<6I', data, 2, 1, 0, 0, 2, 0, limit)
        data += b'\x05\x00' + struct.pack('<6I', 1, 4, 0, 0, 8, 4) + bytes(8*4)
        data += struct.pack('<II', 4, 4) + bytes(4*4)
        data += b'\x05\x00' + struct.pack('<4I', 4, 4, 4, 4) + bytes(4*4)
        width = 4 if wide else 2
        data += struct.pack('<3I', int(wide), 1, 6*width)
        faces = np.array([[0, 1, 2], [1, 3, 2]], dtype='<u'+str(width))
        data += faces.tobytes()
        vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 0., 1.], [1., 0., 1.]])
        return None, bytes(data if end else data[:-1]), lod, vertices, faces[:1]

    def setUp(self):
        self.enterContext(patch.object(assets, 'material_slots', return_value=['/Game/test/MI_Surface']))
        self.addCleanup(assets._recover_surface.cache_clear)
        self.addCleanup(assets.native_mesh.cache_clear)

    def test_typed_preview_recovery_keeps_writer_strict(self):
        for wide in (False, True):
            key = f'landscape-{wide}'
            with patch.object(assets, 'mesh', return_value=self.streams(wide)):
                with self.assertRaisesRegex(ValueError, 'material range'):
                    assets.native_mesh(key)
                model = assets.display_model(key)
                np.testing.assert_array_equal(model['sections'][0]['faces'], [[0, 1, 2], [1, 3, 2]])
                self.assertEqual(model['sections'][0]['material'], '/Game/test/MI_Surface')
                with patch.object(preview, 'material_texture', return_value=np.full((2, 2, 4), 255, np.uint8)):
                    data = preview.render(model)
                self.assertEqual(assets.preview_info(data), dict(mode="textured", preview_only=True))
                with self.assertRaisesRegex(ValueError, 'material range'):
                    assets.native_mesh(key)

    def test_recovery_rejects_inconsistent_sections_and_truncation(self):
        for fixture in (self.streams(False, limit=8), self.streams(True, end=False)):
            with patch.object(assets, 'mesh', return_value=fixture), self.assertRaises(ValueError):
                assets.display_model('broken')
        for indices in ([0, 1, 3, 3, 1, 0], [0, 1, 2, 0, 4, 2]):
            with self.assertRaisesRegex(ValueError, 'coverage'):
                assets._surface_indices(struct.pack('<III6H', 0, 1, 12, *indices), 0, 4)
