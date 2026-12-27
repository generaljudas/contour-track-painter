"""Paved bend delineators, with synthetic bends and no installed content."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import forest_posts as posts
from stage_dressing import survey_frame


TIMING = [40., 675.]
EMPTY = dict(boxes=[], reservations=[])


def bend(direction=1., *, drop=.8, grade=.05):
    s = np.arange(701.)
    angle = direction*np.radians(24.)*(1.+np.tanh((s[:-1]-349.)/16.))
    points = np.column_stack((np.r_[0., np.cumsum(np.cos(angle))],
                              np.r_[0., np.cumsum(np.sin(angle))], np.zeros(len(s))))
    index = cKDTree(points[:, :2])

    def sample(x, y):
        return (-drop if index.query((x, y))[0] > 5. else 0.), grade

    return SimpleNamespace(station=s, points=points, width=np.full(len(s), 4.), index=index,
                           road=dict(surface='asphalt'), ground=SimpleNamespace(sample=sample))


class ForestPosts(TestCase):
    def test_forward_approach_outside_each_bend(self):
        for direction in (-1, 1):
            track = bend(direction)
            plan = posts.plan(track, TIMING, [], EMPTY)
            self.assertEqual(plan, posts.plan(track, TIMING, [], EMPTY))
            self.assertEqual(plan['audit'], dict(runs=1, posts=5, chevrons=1))
            bank, start, end = plan['reservations'][0]
            self.assertEqual(bank, -direction)
            self.assertGreater(start, TIMING[0]+70.)
            self.assertLess(end, TIMING[-1]-130.)
            stations = [f['station_m'] for f in plan['fixtures']]
            self.assertGreaterEqual(min(np.diff(stations)), 4.5)
            for item in plan['fixtures']:
                self.assertGreater(bank*item['right_m'], 2.5)
                self.assertAlmostEqual(item['position'][2], -.018)
                if item['placement']['asset'] == posts.BOARD:
                    incoming = survey_frame(track)[0](item['station_m']-14.)-item['position']
                    self.assertGreater(incoming @ item['axes'][0], 10.)
                    self.assertAlmostEqual(np.linalg.det(item['axes']), bank)
                else:
                    self.assertEqual(item['placement']['asset'], posts.POST)

    def test_no_markers_on_gravel_flats_bad_seats_or_preroll(self):
        gravel = bend()
        gravel.road['surface'] = 'fine_gravel'
        for track in (gravel, bend(0.), bend(drop=0.), bend(grade=.8)):
            self.assertEqual(posts.plan(track, TIMING, [], EMPTY)['fixtures'], [])
        self.assertEqual(posts.plan(bend(), [310., 675.], [], EMPTY)['fixtures'], [])
        self.assertEqual(posts.plan(bend(), [40., 450.], [], EMPTY)['fixtures'], [])

    def test_existing_tape_rails_and_hand_placed_props_take_priority(self):
        track = bend()
        xy = survey_frame(track)[2]
        span = [xy(s, -2.8).tolist() for s in range(315, 380, 2)]
        layout = dict(people=[], runners=[], marshals=[], signs=[], tape=list(zip(span, span[1:])))
        self.assertEqual(posts.plan(track, TIMING, [], EMPTY, layout=layout)['fixtures'], [])
        reserved = dict(EMPTY, reservations=[[-1, 325., 375.]])
        self.assertEqual(posts.plan(track, TIMING, [], reserved)['fixtures'], [])
        x, y = xy(349., -2.8)
        boxes = dict(EMPTY, boxes=[[x, y, 0., 0., 20., 0., 12., .28, .74]])
        self.assertEqual(posts.plan(track, TIMING, [], boxes)['fixtures'], [])
        prop = dict(id='paint-one', asset='rock', x=x, y=y, radius=.1, scale=1.)
        with patch('native_foliage.mesh_corners', return_value=np.array([[500., 0., 0.]])):
            self.assertEqual(posts.plan(track, TIMING, [prop], EMPTY)['fixtures'], [])

    def test_return_leg_crosses_an_otherwise_clear_shoulder(self):
        track = bend()
        point = survey_frame(track)[2](349., -2.8)
        self.assertTrue(posts._lane_test(track)(point, .085))
        track.points = np.vstack((track.points, [[*point, 0.]]))
        track.width = np.full(len(track.points), 4.)
        track.index = cKDTree(track.points[:, :2])
        self.assertFalse(posts._lane_test(track)(point, .085))
