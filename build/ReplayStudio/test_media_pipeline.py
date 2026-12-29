"""Optional integration test. FFmpeg test patterns only, with no game or screen source."""
import csv
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import capture
import location
import media
import reel
from recording import Settings

FF = os.environ.get('CONTOUR_TEST_FFMPEG')
if os.environ.get('CONTOUR_STUDIO_MEDIA'):
    import sys
    sys.path.append(os.environ['CONTOUR_STUDIO_MEDIA'])


command = Settings.command


def pattern(self, ffmpeg, hwnd, path, duration):
    # Exercise the normal encoder settings and pipes. Replace only the Windows texture input.
    args = command(self, ffmpeg, hwnd, path, duration)
    i = args.index('-i')
    args[i:i+2] = ['-re', '-i', 'testsrc2=size=480x270:rate=60']
    args[args.index('-vf')+1] = 'format=yuv420p'
    return args


class SyntheticConnection:
    info = {'world': 'TestTrack'}
    expected = 70
    hwnd = 999
    started = None

    def __init__(self, root):
        self.clock = root/'clock.csv'

    def cue(self, shot):
        self.shot = shot
        self.started = None

    def command(self, cmd):
        assert cmd == 'roll take'
        self.started = time.monotonic()
        return '22'

    def check(self):
        now = time.monotonic()
        t = self.shot.start
        state, rate = 'cued', .001
        if self.started:
            t += (now - self.started) * self.shot.rate
            if t < self.shot.end:
                state, rate = 'rolling', self.shot.rate
            else:
                state, t = 'held', self.shot.end
        row = (now, int(time.time()), t, self.expected, rate, 0, t*1300, 2, 3, 4, 5, 6, 'TV', '22', state)
        with self.clock.open('a', newline='') as log:
            csv.writer(log).writerow(row)
        return row


@unittest.skipUnless(FF and importlib.util.find_spec('av'), 'Set CONTOUR_TEST_FFMPEG and install PyAV.')
class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    @unittest.skipUnless(os.environ.get('CONTOUR_TEST_D3D11'), 'Opt in to the local D3D11 test.')
    def test_record_texture_clock_and_resume(self):
        # The only generated source used here replaces gfxcapture. Retain the
        # texture conversion, rate, child process, progress pipe and sidecars.
        import multicam

        def generated(settings, ffmpeg, hwnd, path, duration):
            args = command(settings, ffmpeg, hwnd, path, duration)
            i = args.index('-f')
            args[i:i+4] = ['-init_hw_device', 'd3d11va=gpu', '-filter_hw_device', 'gpu',
                           '-re', '-f', 'lavfi', '-i', 'testsrc2=size=1280x720:rate=60']
            i = args.index('-vf')+1
            args[i] = 'format=bgra,hwupload,' + args[i]
            return args

        for codec in os.environ['CONTOUR_TEST_D3D11'].split(','):
            with self.subTest(codec=codec):
                settings = Settings('proof', 720, codec, 60)
                session = SyntheticConnection(self.root)
                shot = reel.shot(dict(name='generated', start=5, end=6.5, camera='tv'), session.expected)
                with patch.object(Settings, 'command', generated):
                    saved = capture.record(session, shot, self.root, FF, settings)
                self.assertEqual(capture.completed(self.root, 'TestTrack', session.expected, settings),
                                 {shot.digest: saved})
                self.assertFalse(capture.completed(self.root, 'TestTrack', session.expected))
                take = multicam.source(saved/'source.mkv')
                self.assertTrue(any(r.start <= 5.4 and r.end >= 6.1 for r in take.runs))

    def test_record_then_reopen_and_assemble_without_game_access(self):
        from contextlib import nullcontext

        import production
        import studio

        session = SyntheticConnection(self.root)
        data = reel.cover('TestTrack', session.expected, (2.5, 3.5), cameras=['trackside'], master='tv',
                          rate=.5, handles=.45, fps=30, pace=.6)
        events = []
        with (patch.object(capture, 'connected', return_value=nullcontext(session)),
              patch.object(capture, 'installed', return_value=FF),
              patch.object(Settings, 'command', pattern)):
            capture.roll(data, reel.parse(data), self.root, None, Settings(), FF, None,
                         lambda **event: events.append(event))
        progress = [e['progress'] for e in events if 'progress' in e]
        self.assertGreaterEqual(len(progress), 4)
        self.assertEqual({r['index'] for r in progress}, {1, 2})
        self.assertEqual(progress[-1]['fraction'], 1.)
        self.assertEqual(progress[-1]['remaining_s'], 0.)
        self.assertEqual([r['fraction'] for r in progress], sorted(r['fraction'] for r in progress))
        status = production.inventory(self.root, data, Settings())
        self.assertTrue(status['matched'], status)
        self.assertEqual(status['missing'], [])
        file = self.root/'sequence.json'
        reel.write_new(file, data)
        args = studio.parser().parse_args(['roll', str(self.root), str(file), '--after-finish', '--resume',
                                           '--ffmpeg', str(FF), '--assemble', str(self.root/'edit'),
                                           '--no-monitors', '--render', 'draft'])
        with (patch.object(studio, 'game_root', side_effect=AssertionError('All takes are complete')),
              patch.object(capture, 'connected', side_effect=AssertionError('No live work')),
              patch.object(studio, 'report') as send):
            studio.do(args)
        self.assertTrue((self.root/'edit/recordings.json').is_file())
        self.assertTrue((self.root/'edit/Output/program.mp4').is_file())
        self.assertEqual(send.call_args.kwargs['source_frames_checked'], 30)
        with self.assertRaises(FileExistsError):
            studio.do(args)

    def test_synthetic_take_review_and_trim(self):
        import av
        session = SyntheticConnection(self.root)
        shot = reel.shot(dict(name='corner',start=2,end=3.2,camera='tv',rate=.5),session.expected)
        with patch.object(Settings, 'command', pattern):
            path = capture.record(session,shot,self.root,FF)
        self.assertEqual(capture.completed(self.root,'TestTrack',session.expected),{shot.digest:path})
        gallery = self.root/'gallery'
        data = media.review([path/'source.mkv'],gallery,proxy=True,ffmpeg=FF,span=[2.2,3.0])
        row = data[0]
        self.assertEqual(row['clock']['rate'],.5)
        self.assertGreater(row['frames'],70)
        self.assertTrue((gallery/'index.html').is_file())
        self.assertGreater((gallery/'001/preview.mp4').stat().st_size,1000)
        selects = dict(format='contour-selects/1',takes=[dict(status='pick',source=row['source'],
                       head=row['head']+.1,tail=row['tail']-.1)])
        reel.write_new(self.root/'picks.json',selects)
        cuts = media.export(gallery/'index.json',self.root/'picks.json',self.root/'cuts',FF,True)
        with av.open(cuts[0]) as video:
            frames = list(video.decode(video=0))
            self.assertEqual(frames[0].width,480)
            self.assertEqual(len(frames),42)

    def test_scenery_encoder_and_progress(self):
        scripts = self.root/'Scripts'
        scripts.mkdir()
        motion = location.Motion(FF, Settings('proof', 720))
        motion.seconds = 2.
        shot = dict(view='glide',metres=71)
        def signal(path, value):
            self.assertEqual(value,100001)
            (path/'progress.txt').write_text('begin 1\nend 1\n')
        with patch.object(location.inspection,'command',signal), patch.object(location.inspection,'check_window'), \
                patch.object(Settings, 'command', pattern):
            motion.take(1,shot,scripts,1,999,self.root)
        self.assertGreater(shot['bytes'],1000)
        self.assertGreaterEqual(shot['estimated_head_s'],.35)
        self.assertFalse(shot['streaming_interrupted'])
