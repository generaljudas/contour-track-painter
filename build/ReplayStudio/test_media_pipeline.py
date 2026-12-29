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

FF = os.environ.get('CONTOUR_TEST_FFMPEG')
if os.environ.get('CONTOUR_STUDIO_MEDIA'):
    import sys
    sys.path.append(os.environ['CONTOUR_STUDIO_MEDIA'])


def pattern(ffmpeg, hwnd, path, duration, profile, height):
    # Exercise the normal encoder settings and pipes. Replace only the Windows texture input.
    args = capture.video_command(ffmpeg, hwnd, path, duration, profile, height)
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
        row = (now, int(time.time()), t, self.expected, rate, 0, 1, 2, 3, 4, 5, 6, 'TV', '22', state)
        with self.clock.open('a', newline='') as log:
            csv.writer(log).writerow(row)
        return row


@unittest.skipUnless(FF and importlib.util.find_spec('av'), 'Set CONTOUR_TEST_FFMPEG and install PyAV.')
class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_synthetic_take_review_and_trim(self):
        import av
        session = SyntheticConnection(self.root)
        shot = reel.shot(dict(name='corner',start=2,end=3.2,camera='tv',rate=.5),session.expected)
        original = capture.video_command
        def source(*args):
            with patch.object(capture,'video_command',original):
                return pattern(*args)
        with patch.object(capture,'video_command',source):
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
            self.assertAlmostEqual(len(frames),42,delta=2)

    def test_scenery_encoder_and_progress(self):
        scripts = self.root/'Scripts'
        scripts.mkdir()
        motion = location.Motion(FF,720,'proof')
        motion.seconds = 2.
        shot = dict(view='glide',metres=71)
        def signal(path, value):
            self.assertEqual(value,100001)
            (path/'progress.txt').write_text('begin 1\nend 1\n')
        with patch.object(location.inspection,'command',signal), patch.object(location.inspection,'check_window'), \
                patch.object(location,'video_command',pattern):
            motion.take(1,shot,scripts,1,999,self.root)
        self.assertGreater(shot['bytes'],1000)
        self.assertGreaterEqual(shot['estimated_head_s'],.35)
        self.assertFalse(shot['streaming_interrupted'])
