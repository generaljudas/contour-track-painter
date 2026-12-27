"""Only the baked pavement receives relief. Survey inputs remain editable."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

import numpy as np

from new_stage_cook import paved_track
from pavement_relief import apply


def survey(curve, length=2400):
    s = np.arange(0., length, .8)
    xy = np.column_stack([s, np.zeros_like(s)])
    if curve:
        xy = 38.*np.column_stack([np.sin(s/38.), -np.cos(s/38.)])
    lane = np.zeros((len(s), 7, 3))
    lane[:, :, :2] = xy[:, None, :]
    lane[:, :, 1] += np.linspace(-2.5, 2.5, 7)
    lane[:, :, 2] = np.linspace(.06, -.06, 7)+.03*s[:, None]
    return dict(surface='fine_gravel', station=s.tolist(),
                driving_mesh=dict(vertices=lane.reshape(-1, 3).tolist(), triangles=[]))


def delta(base, result):
    def positions(road):
        return np.array(road['driving_mesh']['vertices']).reshape(-1, 7, 3)
    return positions(result)-positions(base)


class Relief(unittest.TestCase):
    def test_repeatable_without_survey_drift(self):
        original = survey(True)
        track = SimpleNamespace(road=deepcopy(original))
        result = paved_track(track)
        self.assertEqual(original, track.road)
        self.assertEqual(result.road, paved_track(track).road)
        self.assertEqual(result.road, paved_track(result).road)
        self.assertTrue(result.road['forest_pavement_contact'])
        d = delta(original, result.road)
        self.assertFalse(d[..., :2].any())
        self.assertFalse(d[:, [0, 3, 6]].any())
        self.assertFalse(d[:10].any() or d[-10:].any())
        self.assertLess(np.abs(d).max(), .033)
        self.assertLess(np.max(abs(np.diff(d[..., 2], axis=0))), .025)

    def test_loaded_wheel_and_localised_damage(self):
        corner, straight = survey(True), survey(False)
        result = apply(corner)
        wear = np.asarray(result['pavement_wear'])
        self.assertGreater(wear[:, 4].max(), .82)
        self.assertFalse(wear[:, :4].any() or wear[:, 6].any())
        self.assertLess(np.mean(wear > 0.), .03)
        d = delta(corner, result)[..., 2]
        self.assertLess(np.mean(d[wear > .8]), -.008)
        load = np.std(np.diff(d[wear[:, 4] == 0., 4]))
        free = np.std(np.diff(delta(straight, apply(straight))[:, 4, 2]))
        self.assertGreater(load, free*1.25)

    def test_short_track_and_invalid_inputs(self):
        road = survey(False, 75)
        self.assertFalse(np.asarray(apply(road)['pavement_wear']).any())
        for key, bad in [('station', [3., 3.]), ('driving_mesh', {'vertices': [[0., 0., 0.]]})]:
            with self.assertRaises(ValueError):
                apply({**road, key: bad})
