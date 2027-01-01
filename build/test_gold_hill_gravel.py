"""Synthetic tests for the Gold Hill lane and shoulder join."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import GoldHillGravel as lab
from continuous_ground import _layers, _profile, _section, shared_normals
from cook import arrays
from elatia_road_shoulder import attrs
from test_continuous_ground import sample


def fixture():
    track, road, ground, faces = sample()
    normals, _ = shared_normals(road, ground)
    alpha, uv = _profile(track, road, ground['position'], 5.5, 6.)
    layers = {name: part for name, part, _ in _layers(road, ground, faces, normals, alpha, uv)}
    start = np.arange(len(road)).reshape(-1, 7)[:-1, :-1].ravel()
    triangles = start[:, None, None] + np.array([[0, 1, 7], [7, 1, 8]])
    return _section(road, triangles.reshape(-1, 3)), layers['road'], layers['trim']


class GoldHillTests(unittest.TestCase):
    def test_repaint_inherits_only_the_installed_trial(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from banked_paint import Unbanked
        from gravel_surface import PROFILE_ID, PROFILE_NAME, VERSION
        base = object.__new__(Unbanked)
        base.forest_cuttings = False
        base.audit = dict(ground_style={})
        old = dict(ground_style=dict(road_section_sha256='lane'), build_inputs={})
        base.parent = SimpleNamespace(audit=old)
        with patch('camber.Installed.original', return_value=('paint', b'fresh')), \
                patch('gravel_surface.apply', return_value=(b'trial', 'lane')) as apply:
            self.assertEqual(base.original('paint', '', None)[1], b'fresh')
            old['build_inputs']['surface_trial'] = VERSION
            with self.assertRaisesRegex(ValueError, 'Unsupported'):
                base.original('paint', '', None)
            old['ground_style']['surface_trial'] = dict(version=VERSION, sections=[0, 1, 2])
            self.assertEqual(base.original('world', '', None)[1], b'fresh')
            self.assertEqual(base.original('paint', '', None), ('paint', b'trial'))
            from gravel_surface import BLEND_PROFILE
            apply.assert_called_once_with(b'fresh', {}, forest=False, wear=False, wear_profile=BLEND_PROFILE)
            trial = old['ground_style']['surface_trial']
            trial.update(profile=PROFILE_ID, label=PROFILE_NAME)
            for value in (None, 'unknown'):
                old['build_inputs']['surface_profile'] = value
                with self.assertRaisesRegex(ValueError, 'profile'):
                    base.original('paint', '', None)
            old['build_inputs']['surface_profile'] = PROFILE_ID
            trial['label'] = 'unknown'
            with self.assertRaisesRegex(ValueError, 'profile'):
                base.original('paint', '', None)
            trial['label'] = PROFILE_NAME
            self.assertEqual(base.original('paint', '', None), ('paint', b'trial'))
            apply.assert_called_with(b'fresh', {}, forest=False, wear=True, wear_profile=PROFILE_ID)
            from gravel_surface import FOREST_PROFILE, FOREST_LABEL
            base.audit.update(horizon=dict(preset='forest_360'))
            with self.assertRaisesRegex(ValueError, 'profile'):
                base.original('paint', '', None)
            trial.update(profile=FOREST_PROFILE, label=FOREST_LABEL, sections=[0, 1])
            base.audit['ground_style'] = dict(transition=dict(triangles=dict(road=0)))
            old['build_inputs']['surface_profile'] = FOREST_PROFILE
            self.assertEqual(base.original('paint', '', None), ('paint', b'trial'))
            apply.assert_called_with(b'fresh', base.audit['ground_style'], forest=True, wear=False,
                                     wear_profile=FOREST_PROFILE)
            old['ground_style']['road_section_sha256'] = 'other'
            with self.assertRaisesRegex(ValueError, 'lane'):
                base.original('paint', '', None)

    def test_surface_remains_detailed_at_large_station_offsets(self):
        from gravel_surface import DRY_GRAVEL, _join, _map, stations
        from gravel_uv import local_section
        for shift in (0, .5, 1, 2, 3, 100):
            lane, shoulder, trim = [lab.advance(part, shift*lab.OFFSET) for part in fixture()]
            lane = local_section(lane)[0]
            source = [lane, shoulder, trim]
            d = stations(source)
            result = [_map(part, n == 0, d[n]) for n, part in enumerate(source)]
            self.assertEqual(result, [_map(part, n == 0, d[n]) for n, part in enumerate(source)])
            _join(result)
            for n, (old, new) in enumerate(zip(source, result, strict=True)):
                before = attrs(old)[arrays(old)[1]]
                after = attrs(new)[arrays(new)[1]]
                self.assertTrue(np.all(after['color'] == DRY_GRAVEL))
                for key in ('position', 'normal', 'tangent'):
                    np.testing.assert_array_equal(before[key], after[key])
                uv = after['uv']
                self.assertTrue(np.all(np.ptp(lab.half(uv[:, :, 1]), axis=1) > 0))
                self.assertLess(np.max(abs(uv[:, :, 1])), 10)
                np.testing.assert_allclose(uv[:, :, 3], .5 + .5*uv[:, :, 1])
                np.testing.assert_allclose(uv[:, :, 6], 1-uv[:, :, 4])
                if n:
                    self.assertTrue(np.all(abs(uv[:, :, 2]-.5) >= .25-1e-7))
                    self.assertTrue(np.all(abs(uv[:, :, 6]-.5) >= .55-.083-1e-7))
                else:
                    self.assertEqual((uv[:, :, 2].min(), uv[:, :, 2].max()), (.25, .75))
            self.assertEqual(lab.seam(*result[:2])['max_repeat_error'], 0.)
            self.assertEqual(lab.seam(*result[1:], outer_edges=22)['max_repeat_error'], 0.)

    def test_forest_wear_follows_the_bend_and_preserves_both_joins(self):
        from gravel_surface import _bend_wear, _forest_tracks, _map, _join, stations, DRY_GRAVEL
        from gravel_uv import local_section
        for shift in (0, 3):
            source = [lab.advance(part, shift*lab.OFFSET) for part in fixture()]
            source[0] = local_section(source[0])[0]
            d = stations(source)
            bends = _bend_wear(source[0], d[0])
            self.assertGreater(np.ptp(bends[1]), .1)
            parts = [_map(part, i == 0, d[i], forest=True, bends=bends)
                     for i, part in enumerate(source)]
            _join(parts)
            lane = attrs(parts[0])
            self.assertGreater(np.ptp(lane['color'] >> 24), 2)
            for i, part in enumerate(parts):
                original = attrs(source[i])[arrays(source[i])[1]]
                current = attrs(part)[arrays(part)[1]]
                for key in ('position', 'normal', 'tangent'):
                    np.testing.assert_array_equal(original[key], current[key])
                if i:
                    np.testing.assert_array_equal(current['color'], DRY_GRAVEL)
        distance = np.arange(800)
        line = _forest_tracks(distance, np.zeros(800), np.full(800,.5))
        turn = _forest_tracks(distance, np.full(800,.84), np.full(800,.5))
        self.assertGreater(np.mean(turn >> 24), np.mean(line >> 24))

    def test_shared_vertices_must_agree_after_half_precision_rounding(self):
        from gravel_surface import _join, _map, stations
        lane, shoulder, trim = fixture()
        d = stations([lane, shoulder, trim])
        result = [_map(s, i == 0, d[i]) for i, s in enumerate((lane, shoulder, trim))]
        _join(result)
        buf = bytearray(result[1])
        attrs(buf)['uv'][:, 1] += .125
        with self.assertRaisesRegex(ValueError, 'shared vertex'):
            _join([result[0], bytes(buf), result[2]])
        wrong = bytearray(lane)
        attrs(wrong)['uv'][:, 5] += .125
        with self.assertRaisesRegex(ValueError, 'origin'):
            stations([bytes(wrong), shoulder, trim])


    def test_surface_rejects_double_mapping_or_wrong_section(self):
        from gravel_surface import _map
        lane, shoulder, _ = fixture()
        d = attrs(lane)['uv'][:, 1]*3.6
        with self.assertRaisesRegex(ValueError, 'unmodified'):
            _map(_map(lane, True, d), True, d)
        with self.assertRaisesRegex(ValueError, 'overlaps'):
            _map(lane, False, d)
        buf = bytearray(shoulder)
        attrs(buf)['uv'][0, 6] = np.nan
        with self.assertRaisesRegex(ValueError, 'coordinates'):
            _map(buf, False, d)

    def test_lateral_mapping_preserves_every_other_byte_and_both_joins(self):
        control, _ = lab.trial(*fixture(), np.zeros(4))
        result, stats = lab.lateral_bands(*control)
        for name in ('inner', 'outer'):
            self.assertEqual(stats[name], dict(edges=22, max_repeat_error=0.))
        for i, (old, new) in enumerate(zip(control, result, strict=True)):
            expected = attrs(old)['uv'][:, 2]
            u = attrs(new)['uv'][:, 2]
            if i == 0:
                np.testing.assert_allclose(u, .25 + .5*expected)
            else:
                self.assertTrue(np.all((u >= 0) & (u <= 1)))
                self.assertTrue(np.all(u[expected < .5] <= .25))
                self.assertTrue(np.all(u[expected > .5] >= .75))
                self.assertTrue(np.all(np.ptp(lab.half(u)[arrays(new)[1]], axis=1) > 0))
            restored = bytearray(new)
            attrs(restored)['uv'][:, 2] = expected
            self.assertEqual(bytes(restored), old)
        self.assertEqual((u.min(), u.max()), (0, 1))
        with self.assertRaisesRegex(ValueError, 'full-width'):
            lab.lateral_bands(*result)

    def test_lateral_mapping_rejects_a_detached_verge(self):
        control, _ = lab.trial(*fixture(), np.zeros(4))
        fade = bytearray(control[2])
        attrs(fade)['uv'][:, 2] += .01
        with self.assertRaisesRegex(ValueError, 'verge U1'):
            lab.lateral_bands(*control[:2], fade)

    def test_shared_phase_and_same_footprint(self):
        lane, shoulder, trim = fixture()
        for factor in (0., .5, 1., 2., 3.):
            with self.subTest(km=7.2*factor):
                offset = lab.OFFSET*factor
                sections, stats = lab.trial(lane, shoulder, trim, offset)
                self.assertEqual(stats['after']['edges'], 22)
                self.assertEqual(stats['after']['max_repeat_error'], 0.)
                if factor:
                    self.assertGreater(stats['before']['max_repeat_error'], .2)
                self.assertEqual(sections[2], lab.advance(trim, offset))
                for original, trial in zip((lane, shoulder, trim), sections, strict=True):
                    old, new = (attrs(s)[arrays(s)[1]] for s in (original, trial))
                    np.testing.assert_array_equal(old['position'], new['position'])
                    np.testing.assert_array_equal(old['uv'][..., ::2], new['uv'][..., ::2])

    def test_missing_join_and_different_shading_stop_the_trial(self):
        lane, shoulder, trim = fixture()
        for field in ('position', 'normal'):
            changed = bytearray(shoulder)
            attrs(changed)[field][:, 2] += 10.
            with self.assertRaises(ValueError):
                lab.trial(lane, changed, trim, np.zeros(4))

    def test_outer_fade_must_be_separate(self):
        lane, shoulder, _ = fixture()
        with self.assertRaisesRegex(ValueError, 'No space'):
            lab.trial(lane, shoulder, shoulder, np.zeros(4))

    def test_uneven_gravel_boundary_returns_to_original_shoulder(self):
        lane, shoulder, trim = fixture()
        a, b, c = map(attrs, (lane, shoulder, trim))
        # Reproduce a full-gravel triangle reaching into the first blend row.
        faces = arrays(trim)[1]
        radius = np.abs(c['uv'][:, 2]-.5)
        face = int(np.argmin(radius[faces].max(axis=1)))
        enlarged = _section(np.concatenate((b, c)),
                            np.vstack((arrays(shoulder)[1], faces[face]+len(b))))
        remaining = _section(c, np.delete(faces, face, axis=0))
        solid, fade, restored = lab.natural_bands(lane, enlarged, remaining)
        self.assertEqual(restored, 1)
        self.assertEqual(len(arrays(solid)[1]), len(arrays(shoulder)[1]))
        self.assertEqual(len(arrays(fade)[1]), len(faces))
        self.assertTrue(np.all(np.ptp(attrs(fade)['uv'][arrays(fade)[1], 0], axis=1) > 0))
        sections, stats = lab.trial(lane, solid, fade, np.zeros(4))
        self.assertEqual(stats['after']['max_repeat_error'], 0.)
        np.testing.assert_array_equal(attrs(sections[0])['uv'][arrays(sections[0])[1], ::2],
                                      a['uv'][arrays(lane)[1], ::2])


if __name__ == '__main__':
    unittest.main()
