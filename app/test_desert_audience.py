"""Elatia spectator siting without a running game or catalogue."""
from unittest import TestCase

import numpy as np

from desert_audience import applies, banks, crown_test
from greece_soft_fill import PREFIX


class DesertAudienceTests(TestCase):
    def test_only_generated_dune_scenes_select_this_recipe(self):
        generated = [dict(id=PREFIX+'1')]
        self.assertTrue(applies(dict(far_away=dict(preset='elatia_360')), generated))
        self.assertFalse(applies(dict(far_away=dict(preset='elatia_360')), [dict(id='hand')]))
        for preset in ('forest_360', 'imperial_360'):
            self.assertFalse(applies(dict(far_away=dict(preset=preset)), generated))
        self.assertFalse(applies({}, generated))

    def test_query_includes_a_wide_tree_behind_small_shrubs(self):
        small, large = '/Game/Foliage/Trees/A', '/Game/Foliage/Trees/B'
        placed = [dict(x=0., y=1., scale=.2, asset=small) for _ in range(20)]
        placed += [dict(x=0., y=3., scale=1.5, asset=large), dict(asset='/Game/Props/Pebbles')]
        clear = crown_test(placed, radius={small: 1., large: 2.}.__getitem__)
        sites = np.array([[0., 0.], [0., -.30], [0., -.25], [3.4, 3.], [0., 6.25]])
        np.testing.assert_array_equal(clear(sites), [False, True, False, True, False])
        self.assertTrue(crown_test([], radius=lambda _: 1.)(sites).all())

    def test_pockets_preserve_density_order_and_open_stretches(self):
        def plan(density, finish=3250.):
            return list(banks(40., finish, finish+100., lambda s: 18.*np.sin(s/32.),
                              np.random.default_rng(71), density))

        counts = []
        for mode in ('sparse', 'auto', 'dense'):
            result = plan(mode)
            self.assertEqual(result, plan(mode))
            self.assertTrue(all(3. < s < 3347. and side in (-1, 1) for s, side in result))
            self.assertGreater(max(np.diff(sorted(s for s, _ in result))), 130.)
            self.assertEqual(plan(mode, finish=140.), [(90., 1)])
            self.assertGreater(len(plan(mode, finish=220.)), 1)
            counts.append(len(result))
        self.assertLess(counts[0], counts[1])
        self.assertLess(counts[1], counts[2])
