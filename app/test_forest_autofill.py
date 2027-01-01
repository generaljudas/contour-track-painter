"""Forest Gravel through the editor's worker, without a game or a saved painting."""
from collections import Counter
from copy import deepcopy
import time
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import project
import automation
import forest_banks
import forest_fill
import greece_fill_jobs
from test_forest_banks import survey


class ForestAutofillTests(TestCase):
    def autofill(self, route, **options):
        request = dict(stage=route.key, revision=route.revision, forest=True, **options)
        original = request.copy()
        before = deepcopy((route.info, route.road, route.width))
        with patch.object(project, 'track', return_value=route):
            start = automation.dispatch('greece_fill.start', request)
            job = dict(id=start['id'])
            try:
                self.assertEqual(start['far_away'], {'preset': 'forest_360'})
                deadline = time.monotonic() + 20
                while True:
                    state = automation.dispatch('greece_fill.status', job)
                    if state['status'] != 'running':
                        break
                    self.assertLess(time.monotonic(), deadline, state['message'])
                    time.sleep(.01)
                self.assertEqual(state['status'], 'ready', state['message'])
                self.assertEqual(state['far_away'], start['far_away'])
                self.assertGreater(state['total'], greece_fill_jobs.PAGE_SIZE)
                if options:
                    self.assertEqual(state['summary']['wildshift']['seed'], options['wildshift_seed'])
                rows = []
                while True:
                    page = automation.dispatch('greece_fill.page', dict(job, offset=len(rows)))
                    self.assertEqual(page['total'], state['total'])
                    self.assertTrue(page['placements'])
                    rows.extend(page['placements'])
                    if page['next_offset'] is None:
                        break
                    self.assertEqual(page['next_offset'], len(rows))
                    self.assertLess(len(rows), state['total'])
                self.assertEqual(len(rows), state['total'])
                self.assertEqual(len({p['id'] for p in rows}), len(rows))
                self.assertEqual(state['summary']['asset_counts'], Counter(p['asset'] for p in rows))
            finally:
                automation.dispatch('greece_fill.close', job)
        self.assertEqual(request, original)
        np.testing.assert_equal((route.info, route.road, route.width), before)
        return rows

    def test_forest_gravel_uses_only_the_preset_and_survey(self):
        catalog = {'/Game/Foliage/SM_' + name: dict(available=True, source='SM_' + name)
                   for name in forest_fill.TREES + forest_fill.COVER}
        catalog[forest_banks.STONE] = dict(available=True, source=forest_banks.STONE.split('/')[-1])
        with patch.object(project, 'catalog', return_value=catalog), patch.object(greece_fill_jobs, 'PAGE_SIZE', 257):
            for cut, terrain in ((True, {}), (False, dict(up=.1, down=-.08))):
                with self.subTest(terrain=terrain):
                    expected = forest_fill.generate(survey(**terrain))
                    self.assertEqual(forest_banks.STONE in expected['stats']['asset_counts'], cut)
                    for key in ('lidar-111111111111', 'lidar-abcdef012345'):
                        route = survey(**terrain)
                        route.key = key
                        route.revision = key[-1] * 64
                        route.info.update(key=key, revision=route.revision, plants=[])
                        if cut and key.endswith('1'):
                            trial = self.autofill(route, wildshift_seed=0)
                            self.assertEqual(trial, self.autofill(route, wildshift_seed=0))
                            self.assertNotEqual(trial, self.autofill(route, wildshift_seed=1))
                            self.assertNotEqual(trial, expected['placements'])
                        rows = self.autofill(route)
                        for actual, generated in zip(rows, expected['placements'], strict=True):
                            self.assertEqual(actual, generated)
