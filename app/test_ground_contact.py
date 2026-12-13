"""Check the build-time footprint fit against deterministic survey fixtures."""
import math
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from ground_contact import Footprint, VERSION, apply_ground_contact, footprint as mesh_footprint
from incremental_paint import _requires_ground_contact_cook
from project import Ground


CLUMP = '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01'
TALL_GRASS = '/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01'
UNTREATED = '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn01'
ROOTS = np.array([[-.4, -.4, 0.], [-.4, .4, 0.], [.4, -.4, 0.], [.4, .4, 0.]])


def footprint(root_z=0., height=.6):
    roots = ROOTS + [0., 0., root_z]
    design = np.column_stack((np.ones(len(roots)), roots[:, :2]))
    return Footprint(roots=roots, plane=np.linalg.pinv(design), height=height,
                     radius=float(np.linalg.norm(roots, axis=1).max()))


def survey(gx=0., gy=0., radius=8.):
    xy = [(-radius, -radius), (radius, -radius), (-radius, radius), (radius, radius)]
    triangles = dict(vertices=[[x, y, 10. + gx*x + gy*y] for x, y in xy],
                     triangles=[[0, 1, 2], [1, 3, 2]])
    road = dict(centre=[[0., 0., 10.], [10., 0., 10.]], station=[0., 10.],
                terrain={'verge': triangles})
    return SimpleNamespace(key='lidar-test', ground=Ground(road))


def plant(identity, *, mesh='clump', position=(0., 0., 10.), clearance=3., yaw=.38, scale=1.2):
    c, s = math.cos(yaw), math.sin(yaw)
    return dict(id=identity, mesh=mesh, position=list(position), axes=[[c, s, 0.], [-s, c, 0.], [0., 0., 1.]],
                scale=scale, station_m=12., road_clearance_m=clearance)


def scene(*plants):
    return dict(assets={'clump': {'path': CLUMP}, 'tall': {'path': TALL_GRASS}, 'other': {'path': UNTREATED}},
                instances=list(plants), terrain_paint=[])


def highest_gap(row, roots, gx, gy):
    roots = row['position'] + (roots * row['scale']) @ np.asarray(row['axes'])
    return float(np.max(roots[:, 2] - (10. + roots[:, 0]*gx + roots[:, 1]*gy)))


class GroundContactTests(unittest.TestCase):
    def test_rigid_fit_is_deterministic_and_preserves_layout_and_scale(self):
        for gx, gy in ((.42, .15), (-.42, -.15)):
            with self.subTest(slope=(gx, gy)):
                track = survey(gx, gy)
                original = scene(plant('near'))
                updated, repeated = deepcopy(original), deepcopy(original)
                support = footprint()
                with patch('ground_contact.footprint', return_value=support) as decode:
                    audit = apply_ground_contact(updated, track)
                    repeated_audit = apply_ground_contact(repeated, track)
                decode.assert_called_with(CLUMP)
                self.assertEqual(audit, repeated_audit)
                self.assertEqual(audit['adjusted'], 1)
                self.assertEqual(updated, repeated)
                self.assertEqual(updated['assets'], original['assets'])
                self.assertEqual(updated['terrain_paint'], original['terrain_paint'])
                before, = original['instances']
                after, = updated['instances']
                self.assertEqual({k: v for k, v in after.items() if k not in ('position', 'axes')},
                                 {k: v for k, v in before.items() if k not in ('position', 'axes')})
                self.assertEqual(after['position'][:2], before['position'][:2])
                axes = np.asarray(after['axes'])
                np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-12)
                self.assertAlmostEqual(np.linalg.det(axes), 1.)
                self.assertAlmostEqual(math.atan2(axes[0, 1], axes[0, 0]), .38)
                self.assertGreater(highest_gap(before, support.roots, gx, gy), .15)
                self.assertLess(highest_gap(after, support.roots, gx, gy), .005)

    def test_flat_or_unsafe_placements_keep_the_original_pose(self):
        examples = (
            (survey(), plant('flat')),
            (survey(.42), plant('too-far', clearance=10.01)),
            (survey(.42), plant('too-near', clearance=.1)),
            (survey(.42), plant('tall-too-near', mesh='tall', clearance=.1)),
            (survey(.42), plant('unknown', mesh='other')),
            (survey(.42, radius=1.), plant('outside-survey', position=(.9, 0., 10.378))),
            (survey(.42, radius=1.), plant('tall-outside-survey', mesh='tall', position=(.9, 0., 10.378))),
        )
        for track, row in examples:
            with self.subTest(placement=row['id']):
                actual = scene(row)
                original = deepcopy(actual)
                with patch('ground_contact.footprint', return_value=footprint()):
                    audit = apply_ground_contact(actual, track)
                self.assertEqual(audit['adjusted'], 0)
                self.assertEqual(actual, original)

    def test_unevaluable_stock_footprint_keeps_placement(self):
        actual = scene(plant('no-footprint'))
        original = deepcopy(actual)
        with patch('ground_contact.footprint', return_value=None):
            audit = apply_ground_contact(actual, survey(.42))
        self.assertEqual(audit['adjusted'], 0)
        self.assertEqual(actual, original)

    def test_untreated_or_distant_assets_do_not_decode_or_probe_terrain(self):
        actual = scene(plant('unknown', mesh='other'), plant('too-far', clearance=10.01))
        with patch('ground_contact.footprint') as decode, patch('ground_contact.sample_heights') as probe:
            audit = apply_ground_contact(actual, survey())
        self.assertEqual(audit['checked'], 0)
        decode.assert_not_called()
        probe.assert_not_called()

    def test_lowering_is_bounded_by_six_centimetres_and_mesh_height(self):
        for height, limit in ((.6, .06), (.12, .03)):
            with self.subTest(height=height):
                actual = scene(plant('lifted', scale=1.))
                with patch('ground_contact.footprint', return_value=footprint(.1, height)):
                    audit = apply_ground_contact(actual, survey())
                self.assertEqual(audit['adjusted'], 1)
                self.assertAlmostEqual(actual['instances'][0]['position'][2], 10. - limit)

    def test_millimetre_scale_gap_seats_tall_grass(self):
        actual = scene(plant('low', scale=1.), plant('tall', mesh='tall', scale=1.))
        before = deepcopy(actual['instances'])
        with patch('ground_contact.footprint', return_value=footprint(.0005)):
            audit = apply_ground_contact(actual, survey())
        self.assertEqual(audit['adjusted'], 1)
        self.assertEqual(actual['instances'][0], before[0])
        self.assertAlmostEqual(actual['instances'][1]['position'][2], 9.9955)

    def test_tall_grass_stays_upright_with_every_root_seated_on_steep_surveys(self):
        for gx, gy in ((.85, .15), (-.85, -.15)):
            with self.subTest(slope=(gx, gy)):
                before = plant('tall', mesh='tall', scale=1.5, yaw=.7)
                actual = scene(deepcopy(before))
                support = footprint()
                gap = highest_gap(before, support.roots, gx, gy)
                self.assertGreater(gap, .06)
                with patch('ground_contact.footprint', return_value=support):
                    audit = apply_ground_contact(actual, survey(gx, gy))
                self.assertEqual(audit['adjusted'], 1)
                tall = audit['by_mesh'][TALL_GRASS]
                self.assertEqual(tall['gaps_over_5cm_before_after'], [1, 0])
                self.assertEqual(tall['lowered_over_6cm'], 1)
                self.assertAlmostEqual(tall['max_lowering_m'], gap + .004)
                after, = actual['instances']
                self.assertEqual(after, dict(before, position=[*before['position'][:2], after['position'][2]]))
                self.assertAlmostEqual(after['position'][2], before['position'][2] - gap - .004)
                self.assertAlmostEqual(highest_gap(after, support.roots, gx, gy), -.004)

    def test_stock_tall_footprint_keeps_all_bottom_vertices(self):
        roots = [[40. * i, 40. * j, 0.] for i in range(4) for j in range(4)]
        triangles = []
        for i in range(3):
            for j in range(3):
                a = i * 4 + j
                triangles.extend(((a, a + 1, a + 4), (a + 1, a + 5, a + 4)))
        triangles.append((0, 1, 16))
        vertices = np.array([*roots, [0., 0., 60.]])
        mesh_footprint.cache_clear()
        self.addCleanup(mesh_footprint.cache_clear)
        with patch('assets.mesh', return_value=(None, None, None, vertices, np.array(triangles))):
            tall = mesh_footprint(TALL_GRASS)
            low = mesh_footprint(CLUMP)
        np.testing.assert_array_equal(tall.roots, np.array(roots) / 100)
        self.assertEqual(len(low.roots), 12)


class IncrementalGroundContactTests(unittest.TestCase):
    def setUp(self):
        self.contact = {'id': 'old-patch', 'asset': CLUMP}
        self.other = {'id': 'other', 'asset': UNTREATED}
        self.painting = {'added': [self.contact, self.other]}
        material = '/Game/Stage/MI_ContourGreeceGround'
        self.wales = {'ground_style': {'style': 'wales-fresh-v2'}, 'horizon': None}
        self.greece = {'ground_style': {'style': 'greece-gravel-v1', 'material': material},
                       'horizon': {'material': material, 'experimental_mapping': '96 m repeating planar Greek gravel'}}

    def test_older_standard_cook_with_retained_contact_meshes_rebuilds_once(self):
        for audit in (self.wales, self.greece):
            with self.subTest(style=audit['ground_style']['style']):
                self.assertTrue(_requires_ground_contact_cook(audit, self.painting, ()))
                self.assertTrue(_requires_ground_contact_cook(audit, self.painting, (self.other,)))
                current = dict(audit, ground_contact_version=VERSION)
                self.assertFalse(_requires_ground_contact_cook(current, self.painting, ()))

    def test_contact_meshes_already_processed_by_edit_need_no_full_cook(self):
        self.assertFalse(_requires_ground_contact_cook(self.wales, self.painting, (self.contact,)))
        self.assertFalse(_requires_ground_contact_cook(self.wales, {'added': [self.other]}, ()))

    def test_retained_tall_grass_migrates_from_the_tilting_policy(self):
        old_audit = dict(self.wales, ground_contact_version=1)
        tall = {'id': 'tall', 'asset': TALL_GRASS}
        mixed = {'added': [self.contact, tall, self.other]}
        self.assertFalse(_requires_ground_contact_cook(old_audit, self.painting, ()))
        self.assertTrue(_requires_ground_contact_cook(old_audit, mixed, ()))
        self.assertTrue(_requires_ground_contact_cook(old_audit, mixed, (self.contact,)))
        self.assertFalse(_requires_ground_contact_cook(old_audit, mixed, (tall,)))

    def test_custom_ground_or_surround_keeps_the_legacy_incremental_path(self):
        horizon = dict(self.greece['horizon'], material='/Game/Stage/MI_CustomDunes')
        for audit in (dict(self.greece, horizon=horizon), dict(self.wales, experimental_notice='Custom stage'),
                      {'ground_style': {'style': 'experimental-greece-gravel'}, 'horizon': None}):
            with self.subTest(audit=audit):
                self.assertFalse(_requires_ground_contact_cook(audit, self.painting, ()))


if __name__ == '__main__':
    unittest.main()
