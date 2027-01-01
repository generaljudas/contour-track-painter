"""Try isolated cliff repairs without the game, using a duplicate survey seam."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import project
from camber_scenery import Ground
from desert_folds import MAX_SHIFT, VERSION, _anchors, _areas, _edges, repair
from ground_sampling import sample_heights


def bank(grade=1.45, ridge=.78, side=1):
    # Two strips with identical positions and independent vertex IDs at y=15.
    y, x = np.mgrid[3.:28.:3., :49.:2.]
    z = grade*(y-4.)-ridge*abs(x-24.)
    strips, triangles = [], []
    for rows in (slice(None, 5), slice(4, None)):
        part = np.stack((x[rows], side*y[rows], z[rows]), axis=-1)
        ids = np.arange(part.size//3).reshape(part.shape[:2])+sum(map(len, strips))
        a, b, c, d = [i.ravel() for i in (ids[:-1, :-1], ids[:-1, 1:], ids[1:, :-1], ids[1:, 1:])]
        strips.append(part.reshape(-1, 3))
        triangles.extend((np.c_[a, b, c], np.c_[c, b, d]))
    points, faces = np.vstack(strips), np.vstack(triangles)
    normals = np.tile([0., 0., 1.], (len(points), 1))
    lane = np.zeros((x.shape[1], 7, 3))
    lane[:, :, 0] = x[0, :, None]
    lane[:, :, 1] = np.arange(-3, 4)
    return points, faces[:, ::side], normals, np.ones(len(faces), bool), lane


def boundary(p, f):
    v, remap = np.unique(p, axis=0, return_inverse=True)
    edges, _, count = _edges(remap[f])
    if (count > 2).any():
        raise AssertionError('Non-manifold soil edge')
    return v[edges[count == 1]]


class FoldTests(TestCase):
    def test_driving_edges_footprint_and_original_survey_are_preserved(self):
        for side in (-1, 1):
            p, f, normals, soil, lane = bank(side=side)
            original = p.copy()
            result = repair(p, f, normals, soil, lane)
            self.assertGreater(result.report['folds'], 0)
            self.assertGreater(len(result.faces), len(result.replaced))
            self.assertTrue(np.all(result.points[:, 1]*side > 6.))
            self.assertLessEqual(abs(result.dz).max(), MAX_SHIFT+1.e-10)
            # Details on the same bank outside the narrow working band do not move.
            beyond = abs(result.points[:, 0]-24.) >= 2.
            self.assertTrue(beyond.any())
            self.assertTrue((result.dz[beyond] == 0.).all())
            np.testing.assert_array_equal(p, original)
            np.testing.assert_allclose(np.linalg.norm(result.normals, axis=1), 1., atol=1.e-12)
            np.testing.assert_array_equal(result.points[:len(result.original), :2], p[result.original, :2])
            new = _areas(result.points, result.faces)
            self.assertTrue((new[:, 2] > 0).all())
            old = f[result.replaced]
            self.assertAlmostEqual(new[:, 2].sum(), _areas(p, old)[:, 2].sum())
            np.testing.assert_array_equal(boundary(result.points, result.faces), boundary(p, old))
            # A section through the fold between the original two strips.
            # Pinning every old vertex causes a spike right on this seam.
            xy = np.array([[23.75, side*15.], [24., side*15.], [24.25, side*15.]])
            z = sample_heights(project.Ground(dict(centre=[], station=[], terrain={
                'wall': dict(vertices=result.points, triangles=result.faces)})), xy)
            self.assertTrue(np.isfinite(z).all())
            self.assertLess(abs(z[0]+z[2]-2*z[1]), .18)
            self.assertLess(z[1], 1.45*11-.10)
            self.assertEqual(result.report, repair(p, f, normals, soil, lane).report)

    def test_flat_gentle_planar_steep_and_distant_terrain_stays_intact(self):
        for grade, ridge in ((0., 0.), (.17, .23), (1.6, 0.), (1.1, .09), (0., 1.7)):
            self.assertIsNone(repair(*bank(grade, ridge)))
        p, f, n, soil, lane = bank()
        self.assertIsNone(repair(p, f, n, ~soil, lane))
        self.assertIsNone(repair(p+[0., 35., 0.], f, n, soil, lane))
        self.assertIsNone(repair(p-[0., 0., 50.], f, n, soil, lane))

    def test_opposite_road_arm_and_painted_blend_are_protected(self):
        p, f, n, soil, lane = bank()
        # A second arm passes near the middle of the exposed wall. Its
        # height must not weaken the horizontal exclusion.
        other = lane[::-1]+[0., 19., -25.]
        turn = np.linspace(lane[-1], other[0], 11)
        result = repair(p, f, n, soil, np.concatenate((lane, turn[1:-1], other)))
        self.assertIsNone(result)
        soil[p[f, 1].min(axis=1) < 15.] = False
        result = repair(p, f, n, soil, lane)
        self.assertTrue(soil[result.replaced].all())
        self.assertTrue((result.points[:, 1] >= 15.).all())
        self.assertTrue((result.dz[result.points[:, 1] == 15.] == 0).all())

    def test_diffusion_preserves_a_tilted_plane_on_an_irregular_fan(self):
        from desert_folds import _smooth

        xy = np.array([[0., 0.], [2., .3], [.1, 1.2], [-.27, .5], [-.4, -.82], [.44, -.65]])
        xyz = np.column_stack((xy, 13.+2.3*xy[:, 0]-.73*xy[:, 1]))
        faces = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 5], [0, 5, 1]])
        dz, strength = _smooth(xyz, faces, cKDTree(xy[:1]))
        self.assertEqual(strength[0], 1.)
        np.testing.assert_allclose(dz, 0., atol=1.e-12)

    def test_cooked_plants_and_surface_follow_the_same_repair(self):
        p, f, normals, soil, lane = bank()
        result = repair(p, f, normals, soil, lane)
        ground = np.zeros(len(p), dtype=[('position', 'f8', (3,))])
        ground['position'] = p*100.
        ground, faces, _, _, _ = result.insert(ground, f[:, [0, 2, 1]], normals,
                                               np.ones(len(p)), np.zeros((len(p), 8)))
        points = np.array([[24., 15., 1.45*11], [2., 5., 1.]])
        shift = result.support().offsets(points)
        surface = project.Ground(dict(centre=[], station=[], terrain={'visible': dict(
            vertices=ground['position']/100., triangles=faces[:, [0, 2, 1]])}))
        self.assertAlmostEqual(points[0, 2]+shift[0], sample_heights(surface, points[:1, :2])[0])
        self.assertLess(shift[0], -.1)
        self.assertEqual(shift[1], 0.)

    def test_only_local_anchors_change_and_dressing_cache_matches(self):
        from hashlib import sha256

        result = repair(*bank())
        far = dict(copy_id='far', bounds_cm=[[9000, 9000, 0], [9100, 9100, 100]])
        near = dict(copy_id='near', bounds_cm=[[2300, 1400, 1350], [2500, 1600, 1600]])
        extras = {'near': b'old'}
        outputs = [('A/far.umap', b'other', (), ''), ('B/near.umap', b'old', (), '')]

        def fit(raw, surface, counts):
            self.assertEqual(raw, b'old')
            self.assertLess(surface.offsets([[24., 15., 1.45*11]])[0], -.1)
            counts['plants'] += 1
            return b'new'

        with patch('camber_scenery.dress', side_effect=fit) as write:
            result.seat([far], outputs, {'cells': [near]}, extras)
        self.assertEqual(write.call_count, 1)
        self.assertEqual(outputs, [('A/far.umap', b'other', (), ''), ('B/near.umap', b'new', (), '')])
        self.assertEqual(extras, {'near': b'new'})
        self.assertEqual(near['sha256'], sha256(b'new').hexdigest())
        self.assertEqual(near['bounds_cm'][0][2], 1350-MAX_SHIFT*100.)
        self.assertEqual(near['bounds_cm'][1][2], 1600+MAX_SHIFT*100.)
        self.assertEqual(result.report['anchors'], {'plants': 1})

    def test_new_forest_edge_root_on_a_wide_repaired_survey(self):
        p, f, normals, soil, lane = bank()
        p[:, 1] += 9.
        result = repair(p, f, normals, soil, lane)
        root = [[24., 25., 17.4]]
        offset, = result.support().offsets(root)
        self.assertLess(offset, -.1)
        outer = dict(copy_id='edge', bounds_cm=[[2200, 2300, 1600], [2600, 2700, 3400]])
        outputs = [('cell/edge.umap', b'outer tree', (), '')]

        def plant(raw, support, counts):
            self.assertEqual(raw, b'outer tree')
            self.assertAlmostEqual(support.offsets(root)[0], offset)
            counts['trees'] += 1
            return b'seated'

        with patch('camber_scenery.dress', side_effect=plant) as write:
            result.seat([outer], outputs, None, None)
        self.assertEqual(write.call_count, 1)
        self.assertEqual(result.report['anchors'], {'trees': 1})
        self.assertEqual(outputs[0][1], b'seated')

    def test_limited_refinement_retains_a_closed_join(self):
        p, f, n, soil, lane = bank()
        with patch('desert_folds.MAX_INSERTS', 40):
            result = repair(p, f, n, soil, lane)
        self.assertEqual(result.report['added_vertices'], 40)
        np.testing.assert_array_equal(boundary(result.points, result.faces), boundary(p, f[result.replaced]))
        self.assertTrue((_areas(result.points, result.faces)[:, 2] > 0).all())

    def test_banking_interpolates_added_points_and_retains_original_physics(self):
        tri = np.array([[0., 0., 0.], [2., 0., 0.], [0., 2., 0.]])
        dz = np.array([.1, .2, .3])
        ground = Ground.__new__(Ground)
        ground._index(tri[None], dz[None])
        change = SimpleNamespace(points=tri.copy(), heights=dz.copy(), tree=cKDTree(tri))
        pts = np.array([[0., 0., -.1], [.5, .5, .13], [.25, .25, 11.]])
        out = _anchors(change, pts, ground)
        np.testing.assert_array_equal(change.points, tri)
        np.testing.assert_array_equal(change.heights, dz)
        np.testing.assert_allclose(out.heights, [0., .2, .3, .305])
        np.testing.assert_array_equal(out.points[[0, -1]], pts[:2])

    def test_upgrade_gravel_builds_and_keep_installed_camber(self):
        from new_stage_cook import writers
        from workflow import requires_rebuild
        for opts in ({}, {'forest': True, 'pavement': True}, {'driver_trial': True, 'wear': True}):
            self.assertNotIn('terrain_folds', writers(**opts))
        forest = writers(forest=True)
        self.assertEqual(forest['terrain_folds'], VERSION)
        self.assertNotIn('desert_cuts', forest)
        job = dict(stage='lidar-111111111111', writers=forest,
                   plan=dict(stage_version=dict(surround='forest_360')))
        with patch('stage_protection.policies', return_value={}), patch('workflow._showcase', return_value=None):
            self.assertFalse(requires_rebuild(job))
            previous = dict(job, writers={k: v for k, v in forest.items() if k != 'terrain_folds'})
            self.assertTrue(requires_rebuild(previous))
            self.assertFalse(requires_rebuild(dict(previous, camber={})))
            shipped = dict(previous['writers'], forest=11)
            shipped.pop('forest_skyline')
            shipped.pop('forest_banks')
            unversioned = {k: v for k, v in forest.items() if k != 'forest_banks'}
            self.assertTrue(requires_rebuild(dict(job, writers=unversioned)))
            self.assertFalse(requires_rebuild(dict(job, writers=unversioned, camber={})))
            self.assertTrue(requires_rebuild(dict(job, writers=shipped)))
            self.assertFalse(requires_rebuild(dict(job, writers=shipped, camber={})))
            self.assertTrue(requires_rebuild(dict(job, writers=dict(shipped, forest=12), camber={})))
        latest = writers(wear=True)
        old = latest.copy()
        self.assertEqual(old.pop('terrain_folds'), VERSION)
        job = dict(stage='lidar-111111111111', writers=old)
        with patch('stage_protection.policies', return_value={}), patch('workflow._showcase', return_value=None):
            self.assertTrue(requires_rebuild(job))
            self.assertFalse(requires_rebuild(dict(job, camber={})))
            self.assertFalse(requires_rebuild(dict(job, writers=latest)))
            future = dict(latest, terrain_folds=99)
            self.assertTrue(requires_rebuild(dict(job, writers=future, camber={})))
