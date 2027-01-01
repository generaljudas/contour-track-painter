"""Opposite verges of a forest stage can have very different exposures."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import forest_banks as banks
import forest_fill as fill
from project import Ground


def survey(up=.72, down=-.65, shelf=3., span=22.):
    x = np.arange(201)*2.
    points = np.column_stack((x, x*0, x*0))
    offsets = np.unique([-span, -min(shelf, span), 0., min(shelf, span), span])
    mesh = dict(vertices=[[a, y, (up if y > 0 else down)*max(0., abs(y)-shelf)]
                          for y in offsets for a in (0., x[-1])],
                triangles=[face for i in range(0, 2*(len(offsets)-1), 2)
                           for face in ([i, i+1, i+2], [i+1, i+3, i+2])])
    road = dict(centre=points, station=x, road_right=[[0, 1]]*len(x),
                driving_mesh=mesh, terrain={'verge': mesh}, authored_runout_m=90.)
    return SimpleNamespace(ground=Ground(road), station=x, points=points, width=np.full(len(x), 4.6),
                           info={}, index=cKDTree(points[:, :2]), road=road)


class BankTests(TestCase):
    def test_sign_depends_on_terrain_rather_than_driving_direction(self):
        t = survey()
        strength = banks.profile(t)
        np.testing.assert_allclose(strength[:, 0], -1.)
        np.testing.assert_allclose(strength[:, 1], 1.)
        t.points = t.points[::-1]
        t.road['road_right'] = [[0, -1]]*len(t.points)
        np.testing.assert_array_equal(strength[::-1, ::-1], banks.profile(t))

    def test_level_shelf_and_gentle_high_ground_are_not_a_roadside_cut(self):
        t = survey(up=1., down=-.35, shelf=8.)
        b = banks.Banks(t)
        s = np.array([82., 83., 87.])
        d = np.array([1., 9., 20.])
        np.testing.assert_allclose(b.at(s, np.ones(3), d), [0., 1., 0.])
        np.testing.assert_allclose(b.at(s, -np.ones(3), d), 0.)
        self.assertFalse(banks.Banks(survey(up=.17, down=-.16)).active)
        self.assertFalse(banks.Banks(survey(span=6.)).active)

    def test_roadside_uses_the_horizontal_station_and_pins_lane_and_soil(self):
        t = survey()
        t.station *= 1.06
        marks, edge = banks.roadside(t)
        self.assertEqual(marks[-1], 400.)
        self.assertIsNone(banks.roadside(survey(up=.1, down=0.)))
        distance = np.tile(np.arange(7.), (3, 1))
        scale = np.full_like(distance, 2.30)
        phase = np.minimum(distance/scale, 1.)
        old = phase.copy()
        edge[-1] = 0.
        station = np.broadcast_to([[6.], [6.], [400.]], phase.shape)
        side = np.broadcast_to([[-1], [1], [1]], phase.shape)
        out = banks.transition(phase, distance, scale, station, side, (marks, edge))
        np.testing.assert_array_equal(out[2], phase[2])
        np.testing.assert_array_equal(out[:, [0, -1]], phase[:, [0, -1]])
        np.testing.assert_array_equal(old, phase)
        self.assertTrue((np.diff(out, axis=1) >= 0).all())
        self.assertGreater(out[0, 1], phase[0, 1])
        self.assertLess(out[1, 1], phase[1, 1])

    @staticmethod
    def generated(t):
        with patch('forest_fill.palette', return_value=fill.TREES+fill.COVER), \
                patch('project.catalog', return_value={banks.STONE: dict(available=True)}):
            return fill.generate(t, manual=[(144., 4.5), (153., 8.)])['placements']

    def test_banks_retain_low_cover_and_keep_fragments_clear_of_other_side_and_gates(self):
        t = survey()
        rows = self.generated(t)
        self.assertEqual(rows, self.generated(t))
        self.assertEqual(len(rows), len({p['id'] for p in rows}))
        self.assertTrue(all(p['id'].startswith(fill.MARK) for p in rows))
        self.assertTrue({p['asset'] for p in rows} <= set(fill.TREES+fill.COVER) | {banks.STONE})
        rock = [p for p in rows if p['asset'] == banks.STONE]
        self.assertGreater(len(rock), 60)
        for p in rock:
            self.assertGreater(p['y'], 2.3+.65)
            self.assertLess(p['y'], 2.3+4.45)
            self.assertTrue(45. <= p['x'] <= 368.)
            self.assertGreaterEqual(abs(p['x']-310.), 14.)
            self.assertGreaterEqual(abs(p['x']-210.), 6.)
        xy = np.asarray([[p['x'], p['y']] for p in rows])
        self.assertGreaterEqual(cKDTree(xy).query([[144., 4.5], [153., 8.]])[0].min(), .65)
        for side in (-1, 1):
            by_edge = [p for p in rows if 3. <= p['y']*side < 6.]
            self.assertTrue({'Ribwort_01', 'WildGrass01'} <= {p['asset'] for p in by_edge})
            self.assertFalse({p['asset'] for p in by_edge} & set(fill.TREES))
            self.assertFalse(any(p['scale'] > 1.8 and p['asset'] == 'WildGrass01' for p in by_edge))

    def test_broad_grass_finds_footing_on_a_convex_crest_only(self):
        from greece_soft_fill import _RoadProfiles

        # A planar cut reaches a flat shelf 10 m right of the centreline.
        # The mirrored hill drops away to the left.
        track = survey()
        y = [-22., -10., -3., 0., 3., 10., 22.]
        mesh = dict(vertices=[[x, d, .8*np.sign(d)*np.clip(abs(d)-3., 0., 7.)]
                              for d in y for x in (0., 400.)],
                    triangles=[f for i in range(0, 12, 2)
                               for f in ([i, i+1, i+2], [i+1, i+3, i+2])])
        track.road.update(terrain={'bank': mesh}, driving_mesh=mesh)
        track.ground = Ground(track.road)
        profile = banks.Banks(track)
        road = _RoadProfiles(track, measure=False)
        tufts = [dict(x=60., y=10.), dict(x=90., y=8.), dict(x=60., y=-10.)]
        original = [p.copy() for p in tufts]
        profile.fit_crests(track, road, tufts, None)
        self.assertEqual(tufts[1:], original[1:])
        self.assertAlmostEqual(abs(tufts[0]['y']-10.), 1.2)
        # Protect manual rows on both available patches of ground.
        blocked = [p.copy() for p in original]
        profile.fit_crests(track, road, blocked, cKDTree([[60., 8.1], [60., 11.9]]))
        self.assertEqual(blocked, original)

    def test_unchanged_verge_keeps_exact_placements_and_ids(self):
        # Same height magnitudes, with and without the bank adaptation.
        # Check the level half after an active cut consumes random values.
        t = survey(down=0.)
        rows = self.generated(t)
        with patch.object(banks, 'profile', return_value=np.zeros((len(t.points), 2, 3))):
            plain = self.generated(t)
        def left(items):
            return [p for p in items if p['y'] < 0]
        self.assertEqual(left(rows), left(plain))
        self.assertGreater(len(left(rows)), 1000)
        self.assertLess(len(rows), len(plain))

    def test_only_supported_tufts_extend_onto_a_steep_face(self):
        for grade in (1.6, 2.5, 3.4, 4.):
            rows = self.generated(survey(up=grade, down=0.))
            tufts = [p for p in rows if p['y'] > 0 and p['id'].startswith(fill.MARK+'slope')]
            self.assertEqual(bool(tufts), grade < 3.75)
            for p in tufts:
                self.assertEqual(p['asset'], 'WildGrass01')
                self.assertGreater(p['y']-2.3, 4.1)
                self.assertLess(p['scale'], 4.46)

    def test_wide_road_keeps_both_planting_bands_at_the_lane_edge(self):
        t = survey(shelf=6.)
        t.width[:] = 12.
        rows = self.generated(t)
        self.assertEqual(rows, self.generated(t))
        stone = [p['y']-6. for p in rows if p['asset'] == banks.STONE]
        slope = [abs(p['y'])-6. for p in rows if p['id'].startswith(fill.MARK+'slope')]
        self.assertTrue(all(.65 < d < 4.1 for d in stone))
        self.assertTrue(all(4.1 < d < 15. for d in slope))
        self.assertTrue(any(d > 2. for d in stone))
        self.assertTrue(any(d > 13. for d in slope))
