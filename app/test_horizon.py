"""Geometry and sharing invariants for a non-colliding 360-degree surround."""
import copy
import unittest

import numpy as np
from horizon import geometry, _inside, PRESETS
from far_away import validate_config
from collaboration import merge


def road():
    return dict(centre=[[-40, 0, 0], [40, 0, 2]], terrain={}, driving_mesh=dict(
        vertices=[[-50, -10, 0], [50, -10, 2], [50, 10, 2], [-50, 10, 0]],
        triangles=[[0, 1, 2], [0, 2, 3]]))


def source():
    return dict(vertices=np.array([[0, 0, 0], [1000, 0, 300], [1000, 1000, 200], [0, 1000, 0]]),
                uv=np.array([[[0, 0]]*2, [[1, 0]]*2, [[1, 1]]*2, [[0, 1]]*2]))


class HorizonTests(unittest.TestCase):
    def test_surround_has_no_holes_and_never_covers_the_survey(self):
        original = road(); frozen = copy.deepcopy(original)
        for preset in PRESETS:
            v, f, uv, report = geometry(original, preset, source())
            top = f[:-512]
            mid = v[top, :2].mean(axis=1)
            self.assertFalse(np.any((np.abs(mid[:, 0]) < 49.999) & (np.abs(mid[:, 1]) < 9.999)))
            self.assertEqual(report['open_survey_edges'], 0)
            self.assertEqual(report['coverage_degrees'], 360)
            self.assertFalse(report['collision'])
            self.assertEqual(uv.shape, (len(v), 2, 2))
            self.assertTrue(np.isfinite(v).all())
        self.assertEqual(original, frozen)

    def test_concave_footprint_and_interior_hole_remain_protected(self):
        r = road()
        r['driving_mesh'] = dict(vertices=[[0,0,0],[40,0,0],[40,10,0],[10,10,0],[10,40,0],[0,40,0]],
            triangles=[[0,1,3],[1,2,3],[0,3,5],[3,4,5]])
        _, _, _, report = geometry(r, 'wales_360', source())
        self.assertEqual(report['open_survey_edges'], 0)
        outer = np.array([[[0,0],[10,0]],[[10,0],[10,10]],[[10,10],[0,10]],[[0,10],[0,0]]])
        inner = np.array([[[3,3],[7,3]],[[7,3],[7,7]],[[7,7],[3,7]],[[3,7],[3,3]]])
        np.testing.assert_array_equal(_inside(np.array([[1,1],[5,5],[20,20]]), np.vstack([outer,inner])), [True,False,False])

    def test_background_choice_roundtrips_and_conflicts_explicitly(self):
        base = dict(format='elatia-painter/1', stage='lidar-0123456789ab', revision='fixture', added=[], removed=[])
        mine = dict(base, far_away={'preset':'wales_360'})
        incoming = dict(base, far_away={'preset':'elatia_360'})
        result = merge(base, mine, incoming)
        self.assertEqual(result['conflicts'][0]['id'], 'setting:far_away')
        resolved = merge(base, mine, incoming, {'setting:far_away':'incoming'})
        self.assertEqual(resolved['project']['far_away'], incoming['far_away'])
        for preset in PRESETS: validate_config({'preset':preset})
        for value in ({'preset':'untrusted'}, {'preset':'wales_360','distance_m':600}):
            with self.assertRaises(ValueError): validate_config(value)


if __name__ == '__main__': unittest.main()
