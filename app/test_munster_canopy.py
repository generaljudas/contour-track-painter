from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from munster_canopy import BIRCHES, _CONIFERS, _RADIUS, canopy_sites, vary_canopy
from munster_forest import ASSETS, BIRCH, LARCH, MAPLE, MARK, PINE, SPRUCE, YOUNG, fringe


class Canopy(TestCase):
    def setUp(self):
        self.assets = {k: dict(path=ASSETS[k]) for k in (MAPLE, BIRCH, PINE, YOUNG)}
        self.library = {path: dict(available=True) for path in _RADIUS}

    def stand(self, kind):
        return [dict(id=MARK+'canopy-munster-0-'+str(i), mesh=kind, scale=1.,
                     position=[4.6*(i % 32), 4.6*(i // 32), -1.2], road_clearance_m=13.)
                for i in range(1024)]

    def test_groves_vary_spacing_and_height_and_meet_the_fringe(self):
        points = np.column_stack((np.arange(3201.), np.zeros((3201, 2))))
        track = SimpleNamespace(points=points, index=cKDTree(points[:, :2]))
        xy, species, scale = canopy_sites(track)
        # Reversing the survey or filling a missing part of its rim should
        # produce one continuous set of candidates, with no grid restart.
        track.points = points[::-1]
        for a, b in zip((xy, species, scale), canopy_sites(track), strict=True):
            np.testing.assert_array_equal(a, b)
        np.testing.assert_array_equal(xy, [(p['x'], p['y']) for p in fringe(track)])
        nearest = cKDTree(xy).query(xy, k=2)[0][:, 1]
        self.assertGreater(nearest.min(), 2.6)
        self.assertTrue(5. < np.median(nearest) < 8.)
        self.assertGreater(np.percentile(nearest, 90)-np.percentile(nearest, 10), 3.5)
        self.assertGreater(np.sum(abs(xy[:, 1]) < 9.), len(xy)*.15)
        self.assertGreater(np.sum(abs(xy[:, 1]) > 17.), len(xy)*.15)
        outer = abs(xy[:, 1]) > 13.
        self.assertLess(np.median(scale[outer & (species == BIRCH)]), 1.)
        self.assertGreater(np.median(scale[outer & np.isin(species, [LARCH, SPRUCE])]), 1.5)

    def test_mature_stands_vary_independent_of_order_and_preserve_anchors(self):
        for source, expected in ((MAPLE, BIRCHES), (PINE, _CONIFERS)):
            trees = self.stand(source)
            saved = deepcopy(trees)
            reverse = deepcopy(trees[::-1])
            with patch('project.catalog', return_value=self.library):
                vary_canopy(trees, self.assets)
                vary_canopy(reverse, self.assets)
            self.assertEqual(trees, reverse[::-1])
            paths = [self.assets[t['mesh']]['path'] for t in trees]
            for path in expected:
                self.assertGreater(paths.count(path), 100)
            for tree, before in zip(trees, saved, strict=True):
                self.assertEqual(tree, dict(before, mesh=tree['mesh'], scale=tree['scale']))
                self.assertTrue(.51 <= tree['scale'] <= before['scale'])
            if source == MAPLE:
                self.assertGreater(sum(t['scale'] < .8 for t in trees), 100)

    def test_manual_young_and_roadside_trees_are_untouched(self):
        original = self.stand(MAPLE)[0]
        trees = [dict(original, id='painted'), dict(original, mesh=YOUNG),
                 dict(original, id=MARK+'scrub-munster-1-1'), dict(original, scale=1.6),
                 dict(original, road_clearance_m=2.5)]
        saved = deepcopy(trees)
        with patch('project.catalog', return_value=self.library):
            vary_canopy(trees, self.assets)
        self.assertEqual(trees, saved)

    def test_missing_variant_keeps_original_and_replacements_clear_whole_crown(self):
        trees = self.stand(MAPLE)
        for i, tree in enumerate(trees):
            tree['road_clearance_m'] = i % 13
        del self.library[BIRCHES[1]]
        with patch('project.catalog', return_value=self.library):
            vary_canopy(trees, self.assets)
        self.assertNotIn(BIRCHES[1], self.assets)
        for tree in trees:
            if tree['mesh'] != MAPLE:
                path = self.assets[tree['mesh']]['path']
                self.assertGreaterEqual(tree['road_clearance_m'], _RADIUS[path]*tree['scale']+.28)
