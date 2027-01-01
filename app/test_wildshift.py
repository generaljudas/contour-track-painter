from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from wildshift import Profile, inspect_route, validate_history


class WildshiftTests(TestCase):
    def test_limits(self):
        for invalid in (True, -1, 2147483648, 1.5, "1"):
            with self.assertRaises(ValueError):
                Profile(invalid)
        for invalid in (['9'], [0], ['0']*21, ['0'*8193], '123'):
            with self.assertRaises(ValueError):
                validate_history(invalid)

    def test_forward_views_and_history(self):
        x = np.arange(0., 201.)
        track = SimpleNamespace(station=x, points=np.column_stack((x, 0*x)))
        rows = [dict(x=i*25+10, y=sign*5, scale=1., asset='/Game/Foliage/Trees/Oak')
                for i, sign in enumerate([1, -1, -1, 1, 1, -1, 1, -1]) for _ in range(0 if i == 2 else 24 if i == 4 else 12)]
        result = inspect_route(track, rows, 0)
        self.assertGreaterEqual(len(set(result['sequence'])), 3)
        dense = [dict(x=i*25+10, y=sign*4, scale=1., asset='/Game/Foliage/Trees/Oak')
                 for i in range(8) for sign in (-1, 1) for _ in range(32)]
        self.assertGreaterEqual(len(set(inspect_route(track, rows+dense, 0)['sequence'])), 3)
        self.assertFalse(result['repeats_m'])
        self.assertFalse(result['cues_m'])
        again = inspect_route(track, rows, 0, [result['sequence']])
        self.assertIn(0., again['repeats_m'])
        self.assertEqual(again['compared'], 1)
        self.assertEqual(inspect_route(track, [], 0)['sequence'], '0'*8)

    def test_repeated_approach_to_bends(self):
        s = np.arange(0., 1001.)
        angle = s/130.
        track = SimpleNamespace(station=s, points=130*np.column_stack((np.sin(angle), -np.cos(angle))))
        rows = [dict(x=x, y=y, scale=1., asset='/Game/Foliage/Trees/Pine')
                for x, y in track.points[90::200]*.95 for _ in range(20)]
        self.assertTrue(inspect_route(track, rows, 5)['cues_m'])
