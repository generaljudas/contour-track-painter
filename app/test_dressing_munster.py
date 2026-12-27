"""Munster road barriers, independent of an ACR installation."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import project  # Locate the bundled reader.
from dressing_munster import particles, pole_pivots, treatment
from dressing_native import Decode


def example(rows):
    q = np.linspace(0., 1., 11)
    result = np.tile(q[:, None]*[397., -2., 54.], (rows, 1, 1))
    result[:, :, 2] -= np.arange(rows)[:, None]*40. + 19.*np.sin(np.pi*q)
    return result.reshape(-1, 3)


class MunsterTests(TestCase):
    def test_woodland_viewing_shelves_prefer_inside_and_respect_reserved_banks(self):
        from stage_dressing import paved_banks

        stations = np.arange(111.)
        profile = np.zeros((len(stations), 2))
        profile[55:76, 0] = -5.6
        profile[55:76, 1] = 1.8
        def turn(s):
            return 24. if 35. <= s <= 45. else 0.
        def exclude(s, side):
            return (s >= 80.) & (side == -1)

        def choices(rails):
            return list(paved_banks(0., 110., turn, (stations, profile), exclude, rails))

        sites = choices([])
        self.assertIn(sites[0], [(38., 1), (42., 1)])
        self.assertFalse(any(35 <= s <= 45 and side < 0 for s, side in sites))
        self.assertFalse(any(60 <= s <= 70 for s, side in sites))
        self.assertFalse(any(s >= 80 and side == -1 for s, side in sites))
        self.assertFalse(any(25 <= s <= 55 and side == 1 for s, side in choices([(1, 35., 45.)])))

    def test_net_must_cover_every_spectator_with_room_at_both_ends(self):
        from stage_dressing import group_barrier
        attempts = []

        def fit(s, side, spacing):
            reach = 1.5 * spacing * 1.1
            self.assertLessEqual(s-reach, 70.-.55)
            self.assertGreaterEqual(s+reach, 80.+.55)
            self.assertEqual(side, -1)
            attempts.append(s)
            return s == 74.

        self.assertTrue(group_barrier([80., 70., 73.], -1, fit))
        self.assertEqual(attempts, [75., 76., 74.])
        self.assertFalse(group_barrier([61., 84.], -1, fit))
        self.assertFalse(group_barrier([70., 80.], 1, lambda *_: False))

    def test_automatic_bend_ribbon_does_not_overlap_reserved_spectator_net(self):
        from tape_planner import plan_tape
        sites = []
        nets = [(80., -1, 5.2)]
        plan_tape(20., 150., lambda s: 32 if 76 < s < 84 else 0, 'auto', [],
                  lambda s, side, step: sites.append((s, side)) or True,
                  paved=True, existing=nets)
        self.assertFalse(any(side < 0 and abs(s-80) < 24 for s, side in sites))
        self.assertEqual(nets, [(80., -1, 5.2)])

    def test_crowd_net_and_bend_markings(self):
        sites = np.arange(12)*165. + 15.
        for side in (-1, 1):
            crowd = [treatment(True, s, side) for s in sites]
            cues = [treatment(False, s, side) for s in sites]
            self.assertEqual(set(crowd), {'orange', 'blue'})
            self.assertTrue(crowd.count('orange') > crowd.count('blue'))
            self.assertEqual(cues.count('ribbon'), 9)
            self.assertEqual(cues, [treatment(False, s+3, side) for s in sites])

    def test_both_mesh_origins_put_feet_in_the_ground(self):
        feet = np.array([[1., 2., 10.1], [-4., 3., 9.55]])
        for style, origin in [('ribbon', 0.), ('orange', .52832306), ('blue', .52832306)]:
            placed = pole_pivots(feet, style)
            np.testing.assert_allclose(placed[:, :2], feet[:, :2])
            np.testing.assert_allclose(placed[:, 2]-origin, feet[:, 2]-.03)

    def test_only_paving_retries_narrow_gaps_on_the_spectator_bank(self):
        from tape_planner import plan_tape

        def trial(paved, size, target):
            found = []

            def fit(station, side, spacing):
                if station != target or side != -1:
                    return False
                found.append(station)
                return True

            plan_tape(0., 150., lambda s: 0., 'auto', [(70., -1, size)], fit, paved=paved)
            return found

        self.assertEqual(trial(False, 14, 62.), [])
        self.assertEqual(trial(True, 14, 62.), [62.])
        self.assertEqual(trial(False, 4, 70.), [70.])
        self.assertEqual(trial(True, 4, 70.), [70.])

    def test_sag_and_width_on_a_steep_descending_span(self):
        delta = np.array([345., -413., -111.])
        for rows in (1, 3):
            new = particles(delta, example(rows)).reshape(rows, 11, 3)
            for i, line in enumerate(new):
                np.testing.assert_allclose(line[0], [0., 0., -40.*i])
                np.testing.assert_allclose(line[-1], delta - [0., 0., 40.*i])
                np.testing.assert_allclose(line[5], delta*.5 - [0., 0., 40.*i+19.])
        with self.assertRaises(ValueError):
            particles(delta, example(2))

    def test_readback_checks_every_attachment_of_the_net(self):
        post = 'StaticMeshComponent0'
        entries = [SimpleNamespace(name=name, outer=owner) for name, owner in [
            ('Root', 5), (post, 6), (post, 7), ('BC_LargeTapeActor_C_1', 8), ('Tape', 3)]]
        delta = np.array([456., 111., -17.])
        link = dict(AttachParent=2, AttachEndToActor=8, AttachEndToPathToComponent=post,
                    RelativeLocation=[0., 0., 52.83], EndLocation=[0., 0., 52.83],
                    InitialParticlesPositions=particles(delta, example(3)), TapeLength=np.linalg.norm(delta))
        values = [dict(RelativeLocation=[3., 0., 1.]),
                  dict(AttachParent=1, RelativeLocation=[0., 0., 0.]),
                  dict(AttachParent=1, RelativeLocation=delta), {}, link]
        decode = Decode(SimpleNamespace(exports=entries))
        with patch.object(decode, 'read', side_effect=lambda e, cls: values[entries.index(e)]):
            span = decode.tape(entries[-1])
            self.assertAlmostEqual(span['length'], span['nominal'])
            link['InitialParticlesPositions'][21, 2] += 2.
            with self.assertRaises(AssertionError):
                decode.tape(entries[-1])
