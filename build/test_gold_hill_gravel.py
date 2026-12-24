"""Synthetic tests for the Gold Hill lane and shoulder join."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import GoldHillGravel as lab
from continuous_ground import _layers, _profile, _section, shared_normals
from cook import arrays
from elatia_road_shoulder import attrs
from test_continuous_ground import sample


def fixture():
    track, road, ground, faces = sample()
    normals, _ = shared_normals(road, ground)
    alpha, uv = _profile(track, road, ground['position'], 5.5, 6.)
    layers = {name: part for name, part, _ in _layers(road, ground, faces, normals, alpha, uv)}
    start = np.arange(len(road)).reshape(-1, 7)[:-1, :-1].ravel()
    triangles = start[:, None, None] + np.array([[0, 1, 7], [7, 1, 8]])
    return _section(road, triangles.reshape(-1, 3)), layers['road'], layers['trim']


class GoldHillTests(unittest.TestCase):
    def test_lateral_mapping_preserves_every_other_byte_and_both_joins(self):
        control, _ = lab.trial(*fixture(), np.zeros(4))
        result, stats = lab.lateral_bands(*control)
        for name in ('inner', 'outer'):
            self.assertEqual(stats[name], dict(edges=22, max_repeat_error=0.))
        for i, (old, new) in enumerate(zip(control, result, strict=True)):
            expected = attrs(old)['uv'][:, 2]
            u = attrs(new)['uv'][:, 2]
            if i == 0:
                np.testing.assert_allclose(u, .25 + .5*expected)
            else:
                self.assertTrue(np.all((u >= 0) & (u <= 1)))
                self.assertTrue(np.all(u[expected < .5] <= .25))
                self.assertTrue(np.all(u[expected > .5] >= .75))
                self.assertTrue(np.all(np.ptp(lab.half(u)[arrays(new)[1]], axis=1) > 0))
            restored = bytearray(new)
            attrs(restored)['uv'][:, 2] = expected
            self.assertEqual(bytes(restored), old)
        self.assertEqual((u.min(), u.max()), (0, 1))
        with self.assertRaisesRegex(ValueError, 'full-width'):
            lab.lateral_bands(*result)

    def test_lateral_mapping_rejects_a_detached_verge(self):
        control, _ = lab.trial(*fixture(), np.zeros(4))
        fade = bytearray(control[2])
        attrs(fade)['uv'][:, 2] += .01
        with self.assertRaisesRegex(ValueError, 'verge U1'):
            lab.lateral_bands(*control[:2], fade)

    def test_shared_phase_and_same_footprint(self):
        lane, shoulder, trim = fixture()
        for factor in (0., .5, 1., 2., 3.):
            with self.subTest(km=7.2*factor):
                offset = lab.OFFSET*factor
                sections, stats = lab.trial(lane, shoulder, trim, offset)
                self.assertEqual(stats['after']['edges'], 22)
                self.assertEqual(stats['after']['max_repeat_error'], 0.)
                if factor:
                    self.assertGreater(stats['before']['max_repeat_error'], .2)
                self.assertEqual(sections[2], lab.advance(trim, offset))
                for original, trial in zip((lane, shoulder, trim), sections, strict=True):
                    old, new = (attrs(s)[arrays(s)[1]] for s in (original, trial))
                    np.testing.assert_array_equal(old['position'], new['position'])
                    np.testing.assert_array_equal(old['uv'][..., ::2], new['uv'][..., ::2])

    def test_missing_join_and_different_shading_stop_the_trial(self):
        lane, shoulder, trim = fixture()
        for field in ('position', 'normal'):
            changed = bytearray(shoulder)
            attrs(changed)[field][:, 2] += 10.
            with self.assertRaises(ValueError):
                lab.trial(lane, changed, trim, np.zeros(4))

    def test_outer_fade_must_be_separate(self):
        lane, shoulder, _ = fixture()
        with self.assertRaisesRegex(ValueError, 'No space'):
            lab.trial(lane, shoulder, shoulder, np.zeros(4))

    def test_uneven_gravel_boundary_returns_to_original_shoulder(self):
        lane, shoulder, trim = fixture()
        a, b, c = map(attrs, (lane, shoulder, trim))
        # Reproduce a full-gravel triangle reaching into the first blend row.
        faces = arrays(trim)[1]
        radius = np.abs(c['uv'][:, 2]-.5)
        face = int(np.argmin(radius[faces].max(axis=1)))
        enlarged = _section(np.concatenate((b, c)),
                            np.vstack((arrays(shoulder)[1], faces[face]+len(b))))
        remaining = _section(c, np.delete(faces, face, axis=0))
        solid, fade, restored = lab.natural_bands(lane, enlarged, remaining)
        self.assertEqual(restored, 1)
        self.assertEqual(len(arrays(solid)[1]), len(arrays(shoulder)[1]))
        self.assertEqual(len(arrays(fade)[1]), len(faces))
        self.assertTrue(np.all(np.ptp(attrs(fade)['uv'][arrays(fade)[1], 0], axis=1) > 0))
        sections, stats = lab.trial(lane, solid, fade, np.zeros(4))
        self.assertEqual(stats['after']['max_repeat_error'], 0.)
        np.testing.assert_array_equal(attrs(sections[0])['uv'][arrays(sections[0])[1], ::2],
                                      a['uv'][arrays(lane)[1], ::2])


if __name__ == '__main__':
    unittest.main()
