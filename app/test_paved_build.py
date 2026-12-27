"""Forest pavement identity, surface switching and gate clearance."""
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import project
from new_stage_cook import paved_track, writers
from new_stage_menu import _road_surface


class Variants:
    names = ['Gravel', 'GravelOnly', 'Tarmac', 'TarmacSnow', 'SurfaceTypes', 'TireCompoundsSets']

    def fname(self, token):
        return struct.pack('<ii', self.names.index(token), 0)

    def link(self, field, value):
        return b'\x00\x05' + self.fname(field) + self.fname(value)

    def handles(self, row, field):
        return [v for v in self.names for _ in range(row.count(self.link(field, v)))]


class PavedBuild(unittest.TestCase):
    def test_reversible_menu_switch_only_edits_the_six_reviewed_handles(self):
        t = Variants()
        original = b'header' + t.link('SurfaceTypes', 'Gravel') * 5 + t.link('TireCompoundsSets', 'GravelOnly') + b'end'
        row = bytearray(original)
        for state in [True, True, False, False]:
            _road_surface(t, row, state)
            self.assertEqual(t.handles(row, 'TireCompoundsSets'), ['TarmacSnow' if state else 'GravelOnly'])
            self.assertEqual(t.handles(row, 'SurfaceTypes'), ['Tarmac' if state else 'Gravel'] * 5)
        self.assertEqual(row, original)
        with self.assertRaises(ValueError):
            _road_surface(t, row + t.link('SurfaceTypes', 'Tarmac'), True)

    def test_paved_draft_never_mutates_the_cached_survey(self):
        t = SimpleNamespace(road={'surface':'fine_gravel'})
        copy = paved_track(t)
        self.assertEqual(t.road['surface'], 'fine_gravel')
        self.assertEqual(copy.road['surface'], 'asphalt')
        signature = writers(forest=True, pavement=True)
        self.assertIn('forest_pavement', signature)
        self.assertNotIn('gravel_surface', signature)
        self.assertNotIn('forest_pavement', writers(forest=True))
        self.assertNotIn('forest_shadow', writers())
        with self.assertRaises(ValueError):
            writers(pavement=True)
        with self.assertRaises(ValueError):
            writers(pavement=True, forest=True, driver_trial=True)

    def test_one_side_of_mountain_start_requires_safe_footing(self):
        import course_markings
        def frame(_):
            return (lambda s: np.array([s, 0., 0.]), lambda s: np.array([1., 0.]),
                    lambda s, offset: np.array([s, offset]))
        road = SimpleNamespace(road={'surface':'asphalt'}, station=np.array([0.,300.]),
                               width=np.array([5.,5.]), anchor=lambda x,y: (0., 0., 2., (0., 0.)))
        with patch('hafren_dressing.poses', return_value=None), patch.object(
                course_markings, 'survey_frame', frame), patch.object(course_markings, '_gantry', return_value=None):
            def plan():
                return course_markings.plan(road, [40.,270.], [])
            road.anchor = lambda x,y: (0., 0., 2., (0., 0.)) if x > 50 or y < 0 else (0., 0., 2., (2., 0.))
            self.assertEqual([m['placement']['id'] for m in plan() if 'SM_RaceStart' in m['placement']['asset']],
                             ['course-start-left'])
            road.road['surface'] = 'fine_gravel'
            with self.assertRaisesRegex(ValueError, 'start gate'):
                plan()
            road.road['surface'] = 'asphalt'
            road.anchor = lambda x,y: (0., 0., 2., (2., 0.))
            with self.assertRaisesRegex(ValueError, 'start gate'):
                plan()

    def test_install_requires_matching_paved_signature_and_approval(self):
        from contextlib import nullcontext
        from forest_pavement import STYLE
        import workflow
        signature = writers(forest=True, pavement=True)
        self.assertEqual(signature['ground'], STYLE)
        version = dict(writers=signature, surround='forest_360', extension_m=0.)
        job = dict(stage='lidar-123456789abc', status='ready', writers=signature,
                   plan=dict(plan_id='approved', stage_version=version), ground_style=STYLE)
        with (patch.object(workflow, 'locked', return_value=nullcontext()),
              patch.object(workflow, 'status', return_value=job),
              patch.object(workflow, '_idle'), patch.object(workflow, 'emit'),
              patch('stage_protection.confirm'), patch.object(workflow, 'spawn') as spawn):
            with self.assertRaisesRegex(ValueError, 'exact displayed'):
                workflow.install('job', 'another')
            for key, bad in (('writers', writers()), ('surround', 'elatia_360'), ('extension_m', .1)):
                with patch.dict(version, {key: bad}), self.assertRaises(ValueError):
                    workflow.install('job', 'approved')
            with patch.dict(job, ground_style='continuous-dirt-v1'), self.assertRaises(ValueError):
                workflow.install('job', 'approved')
            spawn.assert_not_called()
            workflow.install('job', 'approved')
            spawn.assert_called_once_with('job', 'install')
