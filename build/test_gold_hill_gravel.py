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
                lab.trial(lane, changed, trim)

    def test_outer_fade_must_be_separate(self):
        lane, shoulder, _ = fixture()
        with self.assertRaisesRegex(ValueError, 'No space'):
            lab.trial(lane, shoulder, shoulder)


if __name__ == '__main__':
    unittest.main()
