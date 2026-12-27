"""Munster groundcover can vary on rebuild without touching authored paint."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import numpy as np

from forest_fill import MARK
from forest_grass import RIBWORT, TUNING, preview_gain, tuning
from munster_forest import ASSETS, FERN_A, FERN_B, FLOWERS, GRASS, MEADOW
from munster_groundcover import vary_cover


class Cover(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id=MARK+'bank-munster-0-'+str(i), scale=1., road_clearance_m=5.2,
                          mesh='grass', position=[float(i), 0., 0.]) for i in range(800)]
        self.assets = {'grass': dict(path=ASSETS[GRASS])}
        self.catalog = {path: dict(group='Grass', available=True, source=path.split('/')[-1])
                        for path in (*ASSETS, FLOWERS)}

    def cook(self, rows, grade=.2):
        def heights(ground, xy, grades):
            grades[:] = grade
            return np.zeros(len(xy))
        with patch('munster_groundcover.sample_heights', side_effect=heights):
            vary_cover(rows, self.assets, None, self.catalog)
        return {self.assets[row['mesh']]['path'] for row in rows}

    def test_mixed_colonies_keep_positions_and_repeat_without_relying_on_order(self):
        a, b = deepcopy(self.rows), deepcopy(self.rows[::-1])
        paths = self.cook(a)
        self.cook(b)
        self.assertEqual(a, b[::-1])
        self.assertEqual([p['position'] for p in a], [p['position'] for p in self.rows])
        self.assertTrue({ASSETS[FERN_A], ASSETS[FERN_B], ASSETS[MEADOW], FLOWERS} <= paths)
        self.assertTrue(any(2. < p['scale'] < 3. for p in a))

    def test_protected_groups_and_optional_assets(self):
        for i, changes in enumerate([dict(id='manual'), dict(road_clearance_m=.45),
                                     dict(id=MARK+'forest-1')]):
            self.rows[i].update(changes)
        before = deepcopy(self.rows[:3])
        self.catalog.pop(FLOWERS)
        paths = self.cook(self.rows, grade=1.1)
        self.assertEqual(before, self.rows[:3])
        self.assertFalse({ASSETS[MEADOW], FLOWERS} & paths)

    def test_untouched_welsh_tuning(self):
        self.assertEqual(tuning(RIBWORT, False)['Color Intensity'], (3.5, 1.15))
        self.assertEqual(tuning(RIBWORT, True)['Color Intensity'], (3.5, 3.5))
        self.assertEqual(preview_gain(RIBWORT, pavement=True), [1., 1., 1.])
        for mesh in TUNING.keys()-{RIBWORT}:
            self.assertEqual(tuning(mesh, True), tuning(mesh, False))
