"""Slope texture density, joined ground and native outcrop placement."""
import unittest

import numpy as np

import project
from unittest.mock import patch
from continuous_ground import terrain_uv, TILE_M
from munster_banks import bank_uv, seat_rocks, PREFIX, ROCKS


class BankTests(unittest.TestCase):
    def setUp(self):
        y, x = np.mgrid[0:21, 0:23]
        z = np.minimum(x, 6)*2
        self.world = np.column_stack([t.ravel() for t in (x, y, z)]).astype(float)*100
        normals = np.column_stack((-np.gradient(z, axis=1).ravel(),
                                   np.zeros(x.size), np.ones(x.size)))
        self.normals = normals/np.linalg.norm(normals, axis=1)[:, None]
        first = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
        self.tri = np.concatenate((first[:, None]+[0, 1, 23], first[:, None]+[24, 23, 1]))
        self.edge = (x == 0) | (y == 0) | (y == 20) | (x == 22)
        self.pin = self.world[x.ravel() == 0]

    def test_increase_detail_without_reversing_or_tearing_faces(self):
        uv = bank_uv(self.world, self.tri, self.pin, self.normals)
        np.testing.assert_array_equal(uv[self.edge.ravel()], terrain_uv(self.world[self.edge.ravel()]))
        warped = uv[:, 0, :] * (100*TILE_M)
        area = np.linalg.det(np.diff(warped[self.tri], axis=1))
        self.assertTrue(np.all(area > .51*10000))
        bank = self.world[self.tri, 0].max(axis=1) <= 500
        self.assertGreater(np.median(area[bank]), 1.25*10000)
        copies = self.tri.ravel()
        split = bank_uv(self.world[copies], np.arange(len(copies)).reshape(-1, 3),
                        self.pin, self.normals[copies])
        np.testing.assert_allclose(split, uv[copies])

    def test_flat_surface_keeps_world_mapping(self):
        flat = self.world.copy()
        flat[:, 2] = 0
        uv = bank_uv(flat, self.tri, flat[:23], np.tile([0., 0., 1.], (len(flat), 1)))
        np.testing.assert_array_equal(uv, terrain_uv(flat))

    def test_do_not_bury_manual_rocks_or_nonrock_meshes(self):
        items = [dict(id=identity, mesh=mesh, scale=1., position=[0., 0., 5.], road_clearance_m=3.)
                 for identity, mesh in ((PREFIX+'2', 'b'), ('manual', 'b'), (PREFIX+'4', 'tree'))]
        def sample(ground, xy, *, grades):
            grades[:] = 1.7
            return np.full(len(xy), 5.)
        with patch('munster_banks.sample_heights', side_effect=sample):
            from types import SimpleNamespace
            seat_rocks(items, {'b': {'path': ROCKS[1]}, 'tree': {'path': '/other'}},
                       SimpleNamespace(ground=None))
        self.assertLess(items[0]['position'][2], 4.4)
        self.assertEqual([p['position'][2] for p in items[1:]], [5., 5.])
