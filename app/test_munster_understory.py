"""Durable planting gaps and outside-wheel clearance for Forest Pavement."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from forest_fill import MARK
from munster_forest import ASSETS, CLOVER, GRASS, HERBS, LEAVES
from munster_understory import clear_wheel_path, grass_colonies, low_cover, renewal


class Understory(unittest.TestCase):
    def test_openings_cross_tile_boundaries_and_respond_to_layer(self):
        xy = np.column_stack((np.arange(1200.), np.full(1200, 6.)))
        field = grass_colonies(xy)
        np.testing.assert_array_equal(field, np.r_[grass_colonies(xy[:450]), grass_colonies(xy[450:])])
        self.assertGreater(np.mean((field[1:] > .13) == (field[:-1] > .13)), .8)
        self.assertTrue(.2 < np.mean(field > .13) < .65)
        kinds = np.full(len(xy), GRASS)
        scale = np.full(len(xy), 1.5)
        live = low_cover(kinds, scale, xy, 'bank-toe', np.full(len(xy), .41))
        np.testing.assert_array_equal(live, field >= .13)
        self.assertTrue(np.all(kinds == GRASS))
        live = low_cover(kinds, scale, xy, 'bank-cut', np.full(len(xy), .8))
        self.assertTrue(live.all())
        self.assertEqual(set(kinds), {GRASS, HERBS, CLOVER})
        self.assertTrue(np.all(.62*scale[kinds != GRASS]+.06 < .8))
        regeneration = renewal(xy)
        self.assertGreater(np.ptp(regeneration), .55)
        self.assertTrue(np.all((regeneration >= 0.) & (regeneration <= 1.)))

    def test_only_active_inside_verge_loses_vegetation(self):
        def row(i, mesh=GRASS):
            return dict(id=MARK+'verge-munster-0-'+str(i), asset=ASSETS[mesh], x=i, y=3.)
        plants = [row(0), row(1), row(2), row(3, LEAVES), dict(row(4), id='manual')]
        cuts = SimpleNamespace(apex=[10.], station=[9., 10., 11.], strength=np.array([0., 1., 0.]),
                               offset=[3., 3., 3.], half_width=[.3, .3, .3])
        with patch('munster_cuts.plan', return_value=cuts), patch('greece_soft_fill._RoadProfiles') as helper:
            helper.return_value._project.return_value = (np.array([10., 10., 24.]),
                                                        np.array([1., -1., 1.]), np.full(3, 3.), np.zeros(3))
            self.assertEqual(clear_wheel_path(None, plants), plants[1:])
        self.assertEqual(len(plants), 5)
