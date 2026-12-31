"""Check the uphill population without shipping a survey or game asset."""
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import desert_banks as banks
from test_gravel_banks import straight


class CoverTests(TestCase):
    def setUp(self):
        self.road = straight()
        self.road.track.ground = None
        self.road.end = 311.
        self.road.cover_turn = np.where(self.road.station <= 130., 30., 0.)
        self.assets = {banks.FIELD_GRASS, banks.SHRUB, *banks.ROCK}
        self.manual = np.array([[180., 7.]])

    def grow(self, grade):
        def heights(ground, xy, grades=None):
            if grades is not None:
                grades[:] = grade
            return .04*xy[:, 0]+grade*np.maximum(xy[:, 1]-3., 0.)
        with patch('desert_banks.sample_heights', heights):
            return banks.grow(self.road, self.assets, self.manual, [], 'test-')

    def test_bare_when_flat_too_steep_or_incomplete(self):
        for grade in (0., -.4, .15, 1.1, 1.75):
            self.assertFalse(self.grow(grade))
        self.assets.remove(banks.ROCK[0])
        self.assertFalse(self.grow(.65))

    def test_cut_populations_leave_room_for_manual_props_and_tight_turns(self):
        rows = self.grow(.6)
        self.assertEqual(rows, self.grow(.6))
        self.assertEqual(len({p['id'] for p in rows}), len(rows))
        self.assertEqual({p['asset'] for p in rows}, self.assets)
        for p in rows:
            x, y, scale, asset = (p[k] for k in ('x', 'y', 'scale', 'asset'))
            self.assertGreater(y, 3.)
            self.assertTrue(.05 <= scale <= 10.)
            if asset in banks.ROCK:
                radius = banks.RADIUS[banks.ROCK.index(asset)]*scale
                self.assertGreater(y-2.5, radius+.95)
                if asset not in (banks.ROCK[1], banks.ROCK[4]):
                    self.assertEqual(scale, 1.)
            else:
                self.assertGreater(x, 130.)
                if asset == banks.FIELD_GRASS:
                    radius = .11*scale
                    if y-2.5 <= 3.7:
                        self.assertLessEqual(scale*.33, .29)
                else:
                    radius = .21*scale
                    self.assertGreater(y-2.5, radius+1.2)
            self.assertGreater(np.hypot(x-180., y-7.), radius+.77)
        blocks = [p for p in rows if p['asset'] == banks.ROCK[1] and p['scale'] > 2.]
        self.assertGreater(len(blocks), 60)

    def test_ground_cover_shares_rock_pockets_and_the_field_grass_stays_low(self):
        self.assets.add(banks.FLOWER)
        rows = self.grow(.56)
        groups = [p for p in rows if p['asset'] in (banks.ROCK[1], banks.ROCK[4])]
        self.assertTrue(any(p['asset'] == banks.FLOWER for p in rows))
        xy = np.array([(p['x'], p['y']) for p in groups])
        distances = banks.cKDTree(xy).query(xy, k=2)[0][:, 1]
        self.assertGreater(distances.min(), .09)
        self.assertLess(np.median(distances), .53)
        tall = []
        for p in rows:
            if p['asset'] not in (banks.FLOWER, banks.FIELD_GRASS):
                continue
            size = p['scale']
            height, radius = (.83, .62) if p['asset'] == banks.FLOWER else (.33, .11)
            clear = p['y']-2.5
            if clear-size*radius <= 3.7:
                self.assertLessEqual(size*height, .29)
            if size*height > 1.:
                tall.append(clear)
        self.assertTrue(tall)
        self.assertGreater(min(tall), 4.45)
        self.assertGreater(max(tall), 13.)
        self.assertLess(max(tall), 16.)

    def test_chips_and_litter_reach_the_foot_of_the_bank_without_entering_the_lane(self):
        from ground_contact import LITTER

        before = self.grow(.61)
        self.assets.update(LITTER)
        rows = self.grow(.61)
        self.assertEqual(rows[:len(before)], before)
        extra = rows[len(before):]
        self.assertGreater(len(extra), 280)
        self.assertEqual(len({p['id'] for p in rows}), len(rows))
        chips = []
        for p in extra:
            x, y, scale, asset = (p[k] for k in ('x', 'y', 'scale', 'asset'))
            self.assertTrue(p['id'].startswith('test-bank-toe-'))
            self.assertGreater(y-2.5, .7)
            self.assertLess(y-2.5, 3.36)
            self.assertGreater(np.hypot(x-180., y-7.), .77)
            if asset in banks.ROCK:
                self.assertNotIn(asset, [banks.ROCK[1], banks.ROCK[4]])
                self.assertEqual(scale, 1.)
                self.assertGreater(y-2.5, banks.RADIUS[banks.ROCK.index(asset)]+.72)
                chips.append(y-2.5)
            elif asset == banks.FIELD_GRASS:
                self.assertLessEqual(scale*.33, .29)
            else:
                self.assertIn(asset, LITTER)
        self.assertGreater(np.count_nonzero(np.array(chips) < 2.), 75)
