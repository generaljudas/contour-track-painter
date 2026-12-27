"""Only the baked pavement receives relief. Survey inputs remain editable."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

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
        # The deepest dip on this constant bend changes by 26.1 mm over
        # a sample. Keep the added grade under 3.4% at 0.8 m spacing.
        self.assertLess(np.max(abs(np.diff(d[..., 2], axis=0))), .027)

    def test_gain_follows_every_wheel_column_on_wider_switchbacks(self):
        from lidar_scene import build_scene

        # Scale the survey like a 120% import while keeping the wheel lines
        # at the actual car's offsets, including on the inside of each bend.
        x = np.arange(1501)*.8
        offsets = np.arange(-9., 10.)
        sample = dict(center=1.2*np.column_stack((x, 6.*np.sin(.054*x), .04*x)),
                      heights=1.2*(.04*x[:, None]+.018*offsets), offsets=1.2*offsets,
                      widths=1.2*(5.15+.13*np.cos(.07*x)), surface='asphalt')
        road, _ = build_scene(sample, decorate=False)
        with patch('pavement_relief.RELIEF_GAIN', 1.):
            baseline = apply(road)
        result = apply(road)
        d = delta(road, result)
        np.testing.assert_allclose(d, 1.30*delta(road, baseline), rtol=0, atol=1.e-13)
        self.assertEqual(result['pavement_wear'], baseline['pavement_wear'])
        self.assertFalse(d[..., :2].any() or d[:, [0, 3, 6]].any())
        # Each driven column retains texture in every stretch between the
        # approach and runout, even where no individual defect was placed.
        columns = d[30:-30, [1, 2, 4, 5], 2]
        for span in np.array_split(columns, 36):
            self.assertGreater(np.ptp(span, axis=0).min(), .002)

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
