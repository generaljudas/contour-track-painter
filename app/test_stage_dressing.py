"""Dressing settings, saved identity and planning without a game installation."""
import struct
import unittest
from types import SimpleNamespace
import numpy as np

import project  # Load the bundled reader.
from collaboration import merge
from dressing_native import _fields, replace_unique
from stage_dressing import SEED, banks, defaults, obstacles, reactions, validate
from stagegen.build.writers import _hdr_for
from stagegen.extract.unversioned import Reader


class DressingTests(unittest.TestCase):
    def test_only_supported_settings(self):
        validate(None)
        for key in ('sparse', 'auto', 'dense'):
            validate(dict(defaults(), density=key, tape=False))
        for value in (True, {}, 'dense', dict(defaults(), density='custom'),
                      dict(defaults(), tape=1), dict(defaults(), officials=None),
                      dict(defaults(), seed=23)):
            with self.assertRaises(ValueError):
                validate(value)

    def test_old_draft_off_and_collaboration_preserves_target(self):
        old = dict(format='elatia-painter/1', stage='lidar-0123456789ab',
                   revision='x', added=[], removed=[])
        new = dict(old, stage_dressing=defaults())
        for target, source in ((old, new), (new, old)):
            combined = merge(old, target, source)
            self.assertEqual(combined['project'], target)
            self.assertEqual(combined['summary']['kept_settings'], ['stage_dressing'])
        with self.assertRaises(ValueError):
            merge(old, old, dict(new, stage_dressing={'untrusted': True}))

    def test_test_window_cannot_receive_dressing(self):
        from new_stage_cook import _inputs
        t = SimpleNamespace(level='ContourLidar0123456789ab',
                            road=dict(surface='fine_gravel', station=[0., 100.]), instances={},
                            metadata={'test_window':{'from_m':25.,'to_m':40.}})
        with self.assertRaisesRegex(ValueError,'full LiDAR'):
            _inputs(dict(stage_dressing=defaults()),t)

    def test_density_repeatability_and_timing_limits(self):
        def zones(density):
            return list(banks(16, 6041, 6161, lambda s: 9., np.random.default_rng(SEED), density))
        self.assertLess(len(zones('sparse')), len(zones('auto')))
        self.assertLess(len(zones('auto')), len(zones('dense')))
        self.assertEqual(zones('dense'), zones('dense'))
        self.assertEqual(list(reactions(16, 70, 'dense', True)), [])
        self.assertEqual(len(list(banks(16, 70, 90, None, None, 'sparse'))), 1)
        for officials in (True,False):
            opportunities = list(reactions(16, 6041, 'dense', officials))
            self.assertEqual(any(k=='signs' for k,*_ in opportunities), officials)
            self.assertEqual(any(k=='marshals' for k,*_ in opportunities), officials)
            for kind, station, side, lead in opportunities:
                self.assertGreater(station-lead,16.)
                self.assertLess(station+32+14,6041.)
                if kind=='signs':
                    self.assertLess(station+32+405,6041.)

    def test_bank_side_follows_road_direction(self):
        for sign in (1, -1):
            zones = list(banks(16., 2000., 2120., lambda s: sign*12, np.random.default_rng(SEED), 'sparse'))
            self.assertTrue(all(side == -sign for _,side in zones[2:]))

    def test_clearance_inputs_include_cameras_and_plants(self):
        self.assertEqual(obstacles([], []).shape, (0, 3))
        item = dict(asset='/Game/Trees/Tree', x=1., y=2., scale=2., radius=1.)
        positions = obstacles([item], [SimpleNamespace(eye=[4.,5.,7.], targets=[])])
        np.testing.assert_allclose(positions, [[1.,2.,2.], [4.,5.,1.55]])

    def test_bank_on_a_distant_replay_ray_is_reserved(self):
        shot = SimpleNamespace(eye=np.array([0., 0., 8.]),
                               targets=np.array([[80., 11., -5.], [-70., 12., 3.]]))
        sites = obstacles([], [shot])
        for target in shot.targets:
            bank = .9 * target[:2]
            self.assertLess(np.min(np.linalg.norm(sites[:, :2] - bank, axis=1) - sites[:, 2]), -1.)
        self.assertGreater(np.min(np.linalg.norm(sites[:, :2] - [0., 8.], axis=1) - sites[:, 2]), 0.)

    def test_fill_pebble_patches_leave_room_for_tape(self):
        patches = [dict(id=f'greece-soft-fill-{n:07d}', asset=f'/Game/Props/Rocks/SM_PebblesMerge_0{n}',
                        x=float(n), y=2., scale=2.94, radius=1.) for n in range(3)]
        self.assertEqual(obstacles(patches, []).shape, (0, 3))
        for item in (dict(patches[0], scale=4.), dict(patches[0], id='hand-placed'),
                     dict(patches[0], asset='/Game/Props/Rocks/SM_Limestone')):
            self.assertEqual(obstacles([item], []).shape, (1, 3))

    def test_field_insertion_preserves_zero_mask_and_native_tail(self):
        blob = _hdr_for([1,6],[3])+struct.pack('<ii', 12, -4)+b'tail'
        r = Reader(blob)
        new = _fields(r, {1:('child',r.i32)}, insert=(4,struct.pack('<d',1.)))
        r = Reader(new)
        self.assertEqual(r.header_full(),([1,4,6],[3]))
        self.assertEqual((r.i32(),r.f64(),r.i32(),r.raw(4)),(12,1.,-4,b'tail'))
        with self.assertRaises(ValueError):
            _fields(Reader(new),{},insert=(3,b'X'))
        with self.assertRaises(ValueError):
            replace_unique(bytes(16), [0.], [2.])


if __name__ == '__main__':
    unittest.main()
