"""Driver view exposes checked survey data and local assets without cooking."""
import json
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import driver_preview as driver


def unpack(data):
    size, = struct.unpack_from('<I', data)
    assert size % 4 == 0
    return json.loads(data[4:4+size]), memoryview(data)[4+size:]


class PreviewTests(unittest.TestCase):
    def tearDown(self):
        driver.model.cache_clear()
        driver.surface.cache_clear()
        driver.surround.cache_clear()
        driver.forest_landscape.cache_clear()

    def test_preview_uses_matching_outer_foliage_and_rejects_stale_survey(self):
        track = SimpleNamespace(info={'new_stage': True}, revision='current')
        query = dict(key=['stage'], revision=['current'], forest=['1'])
        with patch.object(driver, 'forest_preview', return_value=['trees']) as trees, patch.object(
                driver, 'habitat_preview', return_value=['scrub']) as scrub:
            def request():
                return driver.request('GET', 'habitat', query, None, lambda key: track)
            self.assertEqual(request(), ['trees'])
            trees.assert_called_once_with(track)
            scrub.assert_not_called()
            query['forest'] = ['0']
            self.assertEqual(request(), ['scrub'])
            query['revision'] = ['old']
            with self.assertRaises(ValueError):
                request()

    def test_positions_units_uv_sections_and_fence_pivot(self):
        path = next(iter(driver.X_AXIS_FENCES))
        mesh = dict(vertices=np.array([[0, 0, 20], [200, 0, 0], [0, 300, 0]]),
                    normals=np.tile([0, 0, 1], (3, 1)), uv=np.ones((3, 1, 2)),
                    sections=[dict(material='first', faces=np.array([[2, 0, 1]])),
                              dict(material='second', faces=np.array([[1, 2, 0]]))])
        with patch.object(driver, 'catalog', return_value={path: dict(group='Fences')}), \
             patch.object(driver, 'display_model', return_value=mesh):
            info, data = unpack(driver.model(path, False))
        self.assertTrue(info['quarterTurn'])
        self.assertEqual(info['parts'], [dict(material='first', count=3), dict(material='second', count=3)])
        vertices = np.frombuffer(data, '<f4', 24).reshape(3, 8)
        np.testing.assert_allclose(vertices[:, :3], mesh['vertices']/100)
        np.testing.assert_array_equal(vertices[:, 6:], 1)
        np.testing.assert_array_equal(np.frombuffer(data, '<u4', 6, 96), [2, 0, 1, 1, 2, 0])

    def test_material_overrides_require_matching_source_and_style(self):
        from native_foliage import GRASS_MATERIALS, GANTRY_MATERIALS, GREECE_PEBBLE_MATERIALS
        for choices in (GRASS_MATERIALS, GANTRY_MATERIALS, GREECE_PEBBLE_MATERIALS):
            for path, (original, replacement) in choices.items():
                self.assertEqual(driver.section_material(path, original, True), replacement)
                self.assertEqual(driver.section_material(path, 'another', True), 'another')
                if choices is GREECE_PEBBLE_MATERIALS:
                    self.assertEqual(driver.section_material(path, original, False), original)

    def test_continuous_surround_packet_shares_verge_material(self):
        vertices = np.eye(3)
        track = object()
        with patch('dune_surround.prepare_terrain') as prepare:
            prepare.return_value.return_value = (vertices, np.array([[0, 1, 2]]), vertices, {})
            info, data = unpack(driver.surround(track))
            driver.surround(track, 4)
            prepare.assert_called_once_with(track)
            self.assertEqual([args.args for args in prepare.return_value.call_args_list], [(0,), (4,)])
        self.assertEqual(info, dict(vertices=3, indices=3))
        self.assertEqual(len(data), 4 * (9 + 3 + 9))
        np.testing.assert_array_equal(np.frombuffer(data, '<f4', 9, 48), vertices.ravel())

    def test_same_route_forest_surround_switches_surface_without_mutating_track(self):
        class Track:
            info = {'new_stage': True}
            revision = 'current'
            road = {'surface': 'fine_gravel'}

        track = Track()
        query = dict(key=['stage'], revision=['current'], forest=['1'])
        seen = []

        def prepare(styled, *, forest, rim_normals):
            self.assertTrue(forest)
            seen.append(styled.road['surface'])
            # Represent the pavement terrain 6 and gravel terrain 7 paths.
            version = 6 if styled.road['surface'] == 'asphalt' else 7
            vertices = np.full((3, 3), version, dtype=float)
            return lambda variation: (vertices, np.array([[0, 1, 2]]), vertices, {})

        def request(pavement):
            query['pavement'] = [str(int(pavement))]
            _, data = driver.request('GET', 'surround', query, None, lambda key: track)
            _, payload = unpack(data)
            return np.frombuffer(payload, '<f4', 9)

        with patch('dune_surround.prepare_terrain', side_effect=prepare):
            np.testing.assert_array_equal(request(True), 6)
            np.testing.assert_array_equal(request(False), 7)
            np.testing.assert_array_equal(request(True), 6)
        self.assertEqual(seen, ['asphalt', 'fine_gravel'])
        self.assertEqual(track.road['surface'], 'fine_gravel')

    def test_driver_ridge_shapes_use_wide_indices_and_vertical_scale(self):
        base = np.zeros((65535, 3), float)
        terrain = (base, np.array([[0, 1, 2]], np.uint16), np.zeros_like(base))
        faces = np.array([[0, 1, 2]], np.uint16)
        native = dict(vertices=np.eye(3)*100, normals=np.eye(3), sections=[dict(faces=faces)])
        placement = dict(mesh='peak', position=[-10., 20., 30.], axes=np.eye(3),
                         scale=.6, height_scale=1.2)
        with patch('assets.native_mesh', return_value=native):
            v, f, n = driver._ridge_shapes(terrain, [placement])
        np.testing.assert_array_equal(f[-1], [65535, 65536, 65537])
        np.testing.assert_allclose(v[-3:], np.diag([.6, .6, .72])+[-10., 20., 30.])
        np.testing.assert_allclose(n[-3:], np.eye(3))
        np.testing.assert_array_equal(v[:-3], base)
        np.testing.assert_array_equal(faces, [[0, 1, 2]])

    def test_route_geometry_and_coordinates(self):
        class Track:
            points = np.array([[0., 0., 0.], [20., 0., 1.]])
            index = cKDTree(points[:, :2])
            width = np.array([6., 6.])
            geometry = struct.pack('<II', 2, 0) + np.asarray([[2, -5, 0], [10, 7, 0]], '<f4').tobytes()
            road = dict(driving_columns=3, driving_mesh=dict(
                vertices=[[x, y, x/20] for x in (0, 20) for y in (-3, 0, 3)],
                triangles=[[0, 3, 1], [1, 3, 4], [1, 4, 2], [2, 4, 5]]))
        info, data = unpack(driver.surface(Track()))
        self.assertEqual(info, dict(vertices=6, indices=12, ground=2))
        coords = np.frombuffer(data, '<f4', offset=(6*3+12)*4).reshape(-1, 3)
        np.testing.assert_allclose(coords[0], [-3, 0, 0])
        np.testing.assert_allclose(coords[5], [3, 20, 0])
        np.testing.assert_allclose(coords[-2:], [[-5, 2, 2], [7, 10, 4]])

    def test_pose_order_and_rejection(self):
        rows = [dict(x=1, y=2, asset='grass', scale=2), dict(x=2, y=1, asset='grass', scale=1)]
        def fit(scene, track):
            scene['instances'][0]['position'][2] -= .05
        located = [(0, 0, 3, 4., np.eye(3)), driver.PlacementError(dict(reason='road'))]
        with patch.object(driver, 'validate', return_value=SimpleNamespace(key='example')), \
             patch.object(driver, 'locate_placements', return_value=located), \
             patch.object(driver, 'apply_ground_contact', side_effect=fit):
            result = driver.poses({'added': rows})
        self.assertEqual(result, [[3.95, 1, 0, 0, 0, 1, 0, 0, 0, 1], {'error':'road'}])
        self.assertNotIn('position', rows[0])
        with self.assertRaises(ValueError):
            driver.poses({'added': rows*257})

    def test_stale_survey_and_non_catalog_assets(self):
        stage = SimpleNamespace(info={'new_stage':True}, revision='new')
        with self.assertRaisesRegex(ValueError, 'Reopen'):
            driver.request('GET', 'surface', {'key':['k'], 'revision':['old']}, None, lambda key:stage)
        with patch.object(driver, 'catalog', return_value={}), patch.object(driver, 'display_model') as reader:
            with self.assertRaises(KeyError):
                driver.colour('unlisted', 0, False)
            reader.assert_not_called()
