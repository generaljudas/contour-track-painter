"""Local elevation-only tracing. Generate the survey and keep the truth out of the search."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy.spatial import cKDTree

import project  # Set up the installed authoring imports.
from automation import dispatch
from survey_review import _session
from test_survey_assist import grid


def centre(x):
    return 120+43*np.sin((x-80)/72)


def hillside(step=(1., 1.), grade=.027, width=9.):
    y, x = np.mgrid[0:240:step[1], 0:640:step[0]]
    side = y-centre(x)
    cut = side-np.clip(side, -width/2, width/2)
    return 245+grade*x+.34*cut+.012*side


class RoadSearch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'slope.tif'
        self.addCleanup(_session.clear)

    def load(self, values=None, step=(1., 1.)):
        grid(self.path, hillside(step) if values is None else values, step=step, nodata=-9999)
        self.token = dispatch('survey.open', dict(paths=[str(self.path)], assist=True))['token']

    def call(self, method='suggest_road', **params):
        return dispatch('survey.'+method, dict(token=self.token, **params))

    def test_no_points_to_accepted_spline(self):
        self.load()
        before = self.path.read_bytes()
        original = _session['terrain'].values.copy()
        result = self.call()
        self.assertTrue(result['choices'], result['message'])
        first = result['choices'][0]
        self.assertGreater(first['length'], 590)
        self.assertNotIn('version', _session)
        self.assertNotIn('offset', first)
        np.testing.assert_array_equal(original, _session['terrain'].values)
        args = dict(route_pixels=first['points'], follow=False)
        self.assertNotIn('warning', self.call('inspect_line', **args))
        with self.assertRaisesRegex(ValueError, 'Confirm'):
            self.call('fit', **args)
        fit = self.call('fit', **args, lidar_confirmed=True)
        x, y = np.array(fit['line'])[:, :2].T
        self.assertLess(np.percentile(abs(y-centre(x)), 95), 1.)
        self.assertAlmostEqual(fit['line'][-1][2], first['length'], delta=1)
        self.assertEqual(self.call(), result)
        self.assertEqual(fit['version'], _session['version'])
        self.assertEqual(self.path.read_bytes(), before)

    def test_one_pin_and_two_reverse_clicks_keep_their_direction(self):
        for step in ((1., 1.), (.5, 1.), (2., 2.)):
            self.load(step=step)
            for xs in ([135], [64, 568], [568, 235, 64]):
                with self.subTest(step=step, xs=xs):
                    pins = np.array([[x+2., centre(x)-3.] for x in xs])/step
                    r = self.call(route_pixels=pins.tolist(), bounds=[[105, 44], [148, 167]])
                    self.assertTrue(r['choices'], r['message'])
                    proposal = r['choices'][0]
                    xy = np.array(proposal['points'])*step
                    self.assertLess(np.linalg.norm(xy[0]-pins[0]*step), 10.)
                    self.assertLess(proposal['offset'], 10.)
                    if len(xs) > 1:
                        self.assertLess(np.linalg.norm(xy[-1]-pins[-1]*step), 10.)
                        self.assertGreater(proposal['length'], 530.)
                    self.assertLess(np.max(abs(xy[:,1]-centre(xy[:,0]))), 3.)

    def test_loose_stroke_shows_the_offset_and_respects_intermediate_turns(self):
        self.load()
        marks = [[x, centre(x)+21] for x in range(74, 590, 23)]
        self.assertFalse(self.call(route_pixels=marks)['choices'])
        choice = self.call(route_pixels=marks, snap_m=30)['choices'][0]
        self.assertTrue(18 <= choice['offset'] <= 30)
        x = np.arange(80., 565.)
        ref = np.column_stack([x, centre(x)])
        line = self.call('fit', route_pixels=choice['points'], lidar_confirmed=True, follow=False)['line']
        self.assertLess(np.percentile(cKDTree(np.array(line)[:,:2]).query(ref)[0], 95), 2.)
        marks[len(marks)//2][1] += 45
        self.assertFalse(self.call(route_pixels=marks, snap_m=30)['choices'])
        self.assertFalse(self.call(route_pixels=marks[:2])['choices'])

    def test_visible_area_and_gaps(self):
        self.load()
        view = self.call(bounds=[[210, 20], [505, 209]])['choices'][0]
        x = np.array(view['points'])[:,0]
        self.assertTrue(208 < min(x) < 230 and 480 < max(x) < 507)
        values = hillside()
        values[:,300:308] = -9999
        self.load(values)
        self.assertEqual(self.call(route_pixels=[[50, centre(50)], [570, centre(570)]])['choices'], [])
        separate = self.call()['choices']
        self.assertTrue(separate)
        for road in separate:
            self.assertNotIn('warning', self.call('inspect_line', route_pixels=road['points']))
            x = np.array(road['points'])[:,0]
            self.assertTrue(x.max()<300 or x.min()>308)

    def test_no_invention_on_flat_or_inadequate_ground(self):
        for terrain in (np.ones((160, 320)), hillside(grade=.44), hillside(width=.5)):
            self.load(terrain)
            for hints in ({}, dict(route_pixels=[[45, 82], [290, 115]])):
                result = self.call(**hints)
                self.assertFalse(result['choices'])
                self.assertTrue(result['message'])
        self.load(step=(3., 3.))
        with self.assertRaisesRegex(ValueError, '2 m'):
            self.call()

    def test_early_slope_location_matches_review_and_clears_after_an_edit(self):
        y, x = np.mgrid[0:240, 0:640]
        self.load(500+.015*x+np.maximum(y-120, 0)*.6)
        guide = [[70, 80], [220, 90], [302, 139], [472, 80]]
        check = self.call('inspect_line', route_pixels=guide)
        self.assertIn('cross slope', check['steep']['label'])
        self.assertGreater(check['pixel'][1], 120)
        fit = self.call('fit', follow=False, route_pixels=guide, lidar_confirmed=True)
        line = np.asarray(fit['line'])
        self.assertEqual(check['steep']['label'], f'{line[:,4].max():.1f}° cross slope')
        guide[2] = [302, 90]
        self.assertNotIn('steep', self.call('inspect_line', route_pixels=guide))
        self.load(500+.36*x+.01*y)
        self.assertIn('grade', self.call('inspect_line', route_pixels=guide)['steep']['label'])

    def test_guards(self):
        self.load()
        for kwargs in (dict(snap_m=70), dict(snap_m=True), dict(width_m=13),
                       dict(width_m=float('nan')), dict(route_pixels=[]),
                       dict(route_pixels=[[5, float('nan')]]), dict(route_pixels=[[-1, 40]]),
                       dict(bounds=[[250, 200], [50, 90]]), dict(bounds=[[45, 53], [46, 54]])):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.call(**kwargs)
        old = self.token
        self.load()
        with self.assertRaisesRegex(ValueError, 'survey changed'):
            dispatch('survey.suggest_road', dict(token=old))
