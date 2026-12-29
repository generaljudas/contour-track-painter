"""Offline recorder setup, variable timestamps and adapter checks. No desktop source."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import capture
import desk
import studio
from recording import Settings


class Encoding(unittest.TestCase):
    def test_shared_options_and_defaults(self):
        flags = ['--encoder', 'amd', '--capture-fps', '90', '--profile', 'compact', '--height', '1440']
        preset = Settings('compact', 1440, 'amd', 90)
        for base in (['check', 'shots.json'], ['roll', 'session', 'shots.json', '--after-finish'],
                     ['test-encoder'], ['location', 'road', '--out', 'demo']):
            p = studio.parser()
            self.assertEqual(studio.recording.options(p.parse_args(base)), Settings())
            self.assertEqual(studio.recording.options(p.parse_args(base + flags)), preset)

    def test_texture_path_only_one_window(self):
        preset = Settings('edit', 1080, 'amd', 60)
        cmd = preset.command('encoder', 101, 'source.mkv', 3.5)
        self.assertEqual(cmd.count('-i'), 1)
        self.assertEqual(cmd[cmd.index('-i')+1],
                         'gfxcapture=hwnd=101:capture_cursor=0:max_framerate=60:'
                         'resize_mode=scale_aspect:width=1920:height=1080')
        self.assertEqual(cmd[cmd.index('-c:v')+1], 'h264_amf')
        self.assertNotIn('hwdownload', ' '.join(cmd))
        self.assertIn('range=limited', cmd[cmd.index('-vf')+1])
        self.assertEqual(cmd[cmd.index('-qp_p')+1], '14')
        self.assertEqual(cmd[cmd.index('-bf')+1], '0')
        self.assertEqual(cmd[cmd.index('-enc_time_base')+1], '1:1000')
        self.assertIn('vfr', cmd)
        self.assertIn('-an', cmd)
        self.assertIn('-n', cmd)

    def test_budget_validates_modes(self):
        for args in [{'capture_fps': 1000}, {'height': 100}, {'encoder': 'other'}, {'profile': 'other'}]:
            with self.assertRaises(ValueError):
                Settings(**args)
        limit = Settings(capture_fps=60).estimate(10)
        self.assertEqual(Settings().estimate(10), 2*limit)
        self.assertGreater(limit, 39.47e6*15)
        self.assertLess(Settings('compact', 1080, 'amd', 60).estimate(10), limit)
        self.assertEqual(Settings(height=2160).estimate(10), 8*limit)

    def test_failed_device_check_cannot_cue_a_replay(self):
        demo = {'world': 'Demo', 'length': 23.}
        settings = Settings(encoder='amd')
        with (tempfile.TemporaryDirectory() as root, patch.object(capture, 'disk'),
              patch.object(capture, 'installed', return_value='ffmpeg'),
              patch.object(capture, 'connected') as live,
              patch.object(Settings, 'probe', side_effect=RuntimeError('test failed'))):
            with self.assertRaisesRegex(RuntimeError, 'test failed'):
                shots = studio.parse(studio.plan('Demo', 23, [7]))
                capture.roll(demo, shots, Path(root), None, settings,
                             'ffmpeg', None, lambda **r: None)
            live.assert_not_called()
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_worker_and_cli_share_the_probe(self):
        settings = Settings('proof', 720, 'amd', 30)
        with (patch.object(Settings, 'probe', autospec=True, return_value={'frames': 45}) as probe,
              patch.object(desk, 'installed', return_value='checked'),
              patch.object(desk, 'report') as response):
            desk.main(dict(action='testEncoder', **vars(settings)))
            response.assert_called_once_with(probe={'frames': 45})
            probe.assert_called_once_with(settings, 'checked')

    @unittest.skipUnless(os.environ.get('CONTOUR_TEST_FFMPEG') and os.environ.get('CONTOUR_TEST_D3D11'),
                         'Opt in to local hardware verification.')
    def test_generated_texture(self):
        ff = os.environ['CONTOUR_TEST_FFMPEG']
        for name in os.environ['CONTOUR_TEST_D3D11'].split(','):
            with self.subTest(name=name):
                report = Settings('proof', 720, name, 60).probe(ff)
                self.assertEqual(report['frames'], 45)
                self.assertLess(report['max_miss_ms'], .51)
                self.assertTrue(report['generated'])
                json.dumps(report, allow_nan=False)
