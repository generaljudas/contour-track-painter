"""Offline plan and inventory tests. No game access, screen source or original footage."""
import copy
import csv
import json
import tempfile
import unittest
import wave
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import capture
import desk
import production
import recording
import reel
import studio


class Planning(unittest.TestCase):
    def test_staggered_and_full(self):
        for full, seconds in ((False, 59.8), (True, 157.3)):
            plan = reel.cover('Example', 95., (20, 33), sound=True, full=full)
            shots = reel.parse(json.loads(json.dumps(plan)))
            self.assertEqual(production.details(plan, recording.Settings())['seconds'], seconds)
            self.assertEqual([s.name for s in shots if s.sound], ['master-cockpit'])
            self.assertEqual((shots[0].start, shots[0].end, shots[0].rate), (19.35, 33.65, 1.))
            self.assertEqual(shots[1].mark, 26.5 if full else 21.625)
            for i in range(780):
                t = 20+i/60
                n = sum(s.start+.64999 <= t <= s.end-.64999 for s in shots[1:])
                self.assertGreaterEqual(n, 4 if full else 1)

    def test_turn_rank_duration_and_master_identity(self):
        def row(t):
            yaw = 45 * min(1, max(0, t - 2)) + 80 * min(1, max(0, t - 14))
            return (0, 1, 2, 3, 4, t, 20, 1, 0, t*1000, 0, 0, 0, yaw, 0, 'TV')
        rows = [row(i/10) for i in range(195)]
        span, event = reel.turn_span(rows, 20, 6, rank=1)
        self.assertTrue(14.0 < event['time'] < 15.0)
        self.assertAlmostEqual(span[1]-span[0], 6)
        early, _ = reel.turn_span(rows, 20, 6, rank=2)
        self.assertAlmostEqual(early[0], .2)
        for length, rank in ((21, 1), (20, 0), (20, 3)):
            with self.assertRaises(ValueError):
                reel.turn_span(rows, length, 6, rank)

    def test_near_limits(self):
        for fps in reel.DELIVERY:
            plan = reel.cover('Test', 90.04, (.2, 89.59), fps=fps, cameras=['high']*8, handles=5.)
            shots = reel.parse(plan)
            self.assertEqual(shots[0].start, 0.)
            self.assertEqual(shots[0].end, 89.79)
            self.assertLessEqual(plan['program']['end'], 89.59+1e-6)
        for args in ({'cameras': []}, {'master': 'fly'}, {'cameras': ['unknown']}, {'fps': 44},
                     {'handles': .05}, {'pace': 100}, {'rate': 0}, {'sound': 1}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                reel.cover('Example', 90, (2, 13), **args)
        for span in ((0, 3), (3, 4), (2, 3), (8, 89.9), (5, 3), (2, float('nan'))):
            with self.subTest(span=span), self.assertRaises(ValueError):
                reel.cover('Example', 90, span)

    def test_detect_program_drift_before_recording(self):
        for target, override in (('program', {'master': 'absent'}), ('program', {'end': 28.001}),
                                 ('recording', {'encoder': 'other'}), ('data', {'extra': 1}),
                                 (0, {'rate': .5}), (0, {'start': 10}), (1, {'sound': True}),
                                 (2, {'start': 40, 'end': 41})):
            p = reel.cover('Demo', 60, (10, 28))
            group = (p if target == 'data' else p[target]) if isinstance(target, str) else p['shots'][target]
            group.update(override)
            with self.subTest(target=target, override=override), self.assertRaises(ValueError):
                reel.parse(p)

    def test_worker_saves_settings_and_cli_can_override(self):
        settings = recording.Settings('compact', 1440, 'amd', 60)
        from_host = dict(action='cover', world='Test', length=120., span=[41., 50.01], master='tv',
                         cameras=['high', 'sweep'], rate=.4, handles=.5, sound=False, fps=24,
                         pace=3., full=False, **asdict(settings))
        with patch.object(desk, 'report') as response:
            desk.main(from_host)
        data = response.call_args.kwargs['sequence']
        for command in (['check','file'], ['roll','session','file','--after-finish'],
                        ['inventory','session','file'], ['assemble','session','file','--out','edit']):
            args = studio.parser().parse_args(command)
            self.assertEqual(recording.options(args, data), settings)
            alt = studio.parser().parse_args(command+['--height','720'])
            self.assertEqual(recording.options(alt, data), recording.Settings('compact', 720, 'amd', 60))
        self.assertEqual(response.call_args.kwargs['estimate']['frames'], 216)
        self.assertEqual(data['program']['end'], 50.)


class Inventory(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        self.root = Path(stage.name)
        self.data = reel.cover('Demo', 30, (10.4, 11.6), cameras=['chase'], rate=.5, handles=.3,
                               sound=True, fps=30)
        self.shots = reel.parse(self.data)
        self.settings = recording.Settings()

    def take(self, which, drift=0, audio=5, offset=0):
        s = self.shots[which]
        path = capture.take_path(self.root, s.name)
        (path/'source.mkv').write_bytes(b'original')
        with (path/'source.sync.csv').open('w', newline='') as f:
            writer = csv.writer(f)
            for i in range(56):
                sec = i*.08
                t = 10+sec*s.rate+offset
                writer.writerow([int(1e11+sec*1e9), 0, i*80000, sec, 0., t, 30, s.rate, 0,
                                 t*1450+drift, 50., 4., 0., 30., 0., 'FirstPerson'])
        if s.sound:
            reel.write_new(path/'game.ready', {'rate': 48000, 'channels': 2, 'perf_counter_ns': 100000000000})
            with wave.open(str(path/'game.wav'), 'wb') as f:
                f.setparams((2,2,48000,0,'NONE','uncompressed'))
                f.writeframes(b'\x02\x00\x01\x00'*round(audio*48000))
        info = dict(format='contour-take/1', complete=True, shot=asdict(s), world='Demo', length=30,
                    fingerprint=s.digest, bytes=8, files=capture.media_files(path,s.sound), **asdict(self.settings))
        reel.write_new(path/'take.json', info)
        return path

    def status(self):
        return production.inventory(self.root, self.data, self.settings)

    def test_inventory_uses_last_valid_complete_revision(self):
        first = self.take(0)
        self.take(0, audio=.1)
        self.take(0, offset=.91)
        self.take(0, offset=-.3)
        # Latest matching receipt wins, including a previous valid take if a retake is interrupted.
        best = self.take(0)
        (capture.take_path(self.root, 'partial')/'take.json').write_text('{"incomplete"')
        second = self.take(1)
        self.take(1, offset=1.8)
        status = self.status()
        self.assertTrue(status['matched'], status)
        self.assertEqual([r['camera'] for r in status['ready']], [best.name, second.name])
        self.assertEqual(status['missing'], [])
        self.assertEqual(len(status['skipped']), 1)
        (best/'source.mkv').write_bytes(b'corrupt')
        (first/'game.wav').write_bytes(b'truncated')
        self.assertTrue(self.status()['matched'])

    def test_partial_and_clock_damage_only_requeue_the_affected_shot(self):
        self.take(0)
        failed = self.take(1)
        (failed/'source.sync.csv').write_text('partial')
        s = self.status()
        self.assertEqual(s['missing'], ['01-chase'])
        self.assertFalse(s['matched'])
        self.assertEqual(s['remaining_seconds'], 3.6)
        self.assertEqual(production.remaining(self.root, self.data, self.settings, self.shots, lambda **r: None),
                         self.shots[1:])
        self.take(1)
        modified = copy.deepcopy(self.data)
        modified['shots'][1]['rate'] = .3
        self.assertEqual(production.inventory(self.root, modified, self.settings)['missing'], ['01-chase'])
        other = recording.Settings(capture_fps=30)
        self.assertEqual(len(production.inventory(self.root,self.data,other)['missing']), 2)

    def test_disagreement_stops_resume_and_render(self):
        self.take(0)
        self.take(1, drift=120)
        self.assertIn('disagree', self.status()['conflict'])
        with self.assertRaisesRegex(ValueError, 'disagree'):
            production.remaining(self.root, self.data, self.settings, self.shots, lambda **r: None)
        with self.assertRaisesRegex(ValueError, 'disagree'):
            production.assemble(self.root, self.data, self.settings, self.root/'out', None, lambda **r: None)
        self.assertFalse((self.root/'out').exists())

    def test_no_silent_substitution_after_audio_or_master_failure(self):
        self.take(1)
        self.take(0, audio=.05)
        self.take(0, offset=.55)
        status = self.status()
        self.assertFalse(status['matched'])
        self.assertEqual(status['missing'], ['master-cockpit'])
        self.assertEqual(len(status['skipped']), 2)
        self.assertIn('audio', status['skipped'][-1]['reason'])
