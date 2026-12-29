"""Clock, camera, trimming and frame-level tests using synthetic captures only."""
import copy
import csv
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import assembly
import director
import multicam
import numpy as np

FF = os.environ.get('CONTOUR_TEST_FFMPEG')


def samples(rate=1., start=10., drift=0., n=51):
    rows = []
    for i in range(n):
        t = i*.08
        replay = start+t*rate
        rows.append([int(1e11+t*1e9), 0, i*80000, t, 0., replay, 85., rate, 0,
                     replay*1200+drift, 50., 4., 0., 30., 0., 'FirstPerson'])
    return rows


def item(name, rows):
    runs, _ = multicam.runs(rows)
    return multicam.Source(Path(name), name, 'Cockpit', 'a', 85., runs, None, {}, {})


def wav_data(file):
    with wave.open(str(file), 'rb') as w:
        return w.readframes(w.getnframes())


class Matching(unittest.TestCase):
    def test_seek_pause_speed_and_malformed_clock(self):
        rows = samples()
        rows[10][8] = 1
        for i in range(25, 51):
            rows[i][5] = 30. + (i-25)*.04
            rows[i][7] = .5
        parts, epoch = multicam.runs(rows)
        self.assertEqual(epoch, 100000000000)
        self.assertEqual(len(parts), 3)
        self.assertEqual([p.rate for p in parts], [1, 1, .5])
        self.assertAlmostEqual(parts[-1].media(30.6), 3.2)
        rows[8][2] = 0
        with self.assertRaisesRegex(ValueError, 'reversed'):
            multicam.runs(rows)
        with self.assertRaisesRegex(ValueError, 'duration'):
            bad = samples()
            bad[4][6] = 90.
            multicam.runs(bad)

    def test_reject_other_car_path_even_at_same_world_and_length(self):
        s = item('one', samples())
        different = item('other', samples(drift=2400))
        with self.assertRaisesRegex(ValueError, 'positions'):
            multicam.match([s, different], [10.5, 12.])
        late = item('two', samples(.5, start=12.5))
        with self.assertRaisesRegex(ValueError, 'overlap|common'):
            multicam.match([item('early', samples(.5)), late], [10., 14.])
        with self.assertRaisesRegex(ValueError, 'view at'):
            multicam.match([s, late], [9., 13.])
        with self.assertRaisesRegex(ValueError, 'range'):
            multicam.match([s, late], [float('nan'), 13.])

    def test_partial_angle_and_exact_audio_selection(self):
        s = item('pilot', samples())
        s.audio = {'offset': .1, 'samples': 48000*4}
        alt = item('high', samples(.5, start=11.))
        views, count, bed, error = multicam.match([s, alt], [10.5, 13.5], 30)
        self.assertEqual(count, 90)
        self.assertEqual((views[1].first, views[1].stop), (15, 75))
        self.assertEqual(bed['first_sample'], 28800)
        self.assertLess(error, .01)
        self.assertEqual(multicam.survey([s, alt], 1.)[0]['angles'], 2)
        proposed = multicam.survey([s, alt])[0]
        self.assertAlmostEqual(proposed['end']-proposed['start'], 119/60, places=5)
        with self.assertRaisesRegex(ValueError, 'game audio'):
            multicam.match([s, alt], [10.5, 13.5], sound='high')
        self.assertIsNone(multicam.match([s, alt], [10.5, 13.5], sound='off')[2])

    def test_prefer_launch_to_the_wait_at_the_gate(self):
        rows = samples(n=160)
        for r in rows:
            r[9] = 1200*max(0., r[5]-19.)
        sources = [item('1', rows), item('2', rows)]
        choice = multicam.survey(sources, 10.)[0]
        self.assertTrue(18.3 < choice['start'] <= 19.)
        self.assertGreater(choice['moving'], .8)

    def test_edit_solver_covers_every_frame_avoids_gaps_and_keeps_originals(self):
        a = {'id': 1, 'role': 'tv', 'first': 0, 'stop': 240, 'p95_ms': 12, 'flags': [[90, 150]]}
        b = dict(a, id=2, first=40, stop=160, flags=[])
        p = {'format': assembly.PROJECT, 'id': 'abc', 'frames': 240, 'cameras': [a,b], 'audio': None}
        costs = [np.r_[np.zeros(90), np.full(60, 24.), np.zeros(90)], np.zeros(120)]
        rows = p['cameras']
        first = assembly.initial(rows, costs, 240, 60, 1.5)
        self.assertEqual(first, assembly.initial(rows, costs, 240, 60, 1.5))
        data = assembly.edit(p, first)
        intervals = assembly.validate(p, data)
        self.assertEqual(sum(y-x for x,y,_ in intervals), 240)
        self.assertFalse(assembly.issues(intervals, 60, 0.))
        bad = assembly.edit(p, [{'frame': 0, 'camera': 1}])
        issue, = assembly.issues(assembly.validate(p, bad), 60, 0.)
        self.assertEqual(issue['frames'], 60)
        self.assertEqual(issue['first'], 90)

    def test_wrong_project_or_bad_camera_cut(self):
        rows = [{'id': 1, 'first': 0, 'stop': 24}, {'id': 2, 'first': 6, 'stop': 20}]
        p = {'format': assembly.PROJECT, 'id': 'abc', 'frames': 24, 'cameras': rows, 'audio': None}
        base = assembly.edit(p, [{'frame': 0, 'camera': 1}])
        for update in ({'project': 'def'}, {'out': 25}, {'in': True}, {'out': None}, {'sound': True},
                       {'cuts': []}, {'cuts': [{'frame': 1, 'camera': 1}]},
                       {'cuts': [{'frame': 0, 'camera': 2}]}, {'cuts': [{'frame': -2, 'camera': 1}]},
                       {'cuts': [{'frame': 0, 'camera': 1}, {'frame': 5, 'camera': 2}]}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                assembly.validate(p, base | update)

    def test_index_blocks_markup_in_names_and_hides_local_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            cam = dict.fromkeys(('id','role','first','stop','p95_ms','rate','flags','worst_ms',
                                 'near_black','longest_hold'), 1)
            cam.update(name='</script><svg>', path='PRIVATE_SOURCE_FOLDER')
            p = {'id': 'abc', 'fps': 60, 'start': 1., 'frames': 60, 'path_error_m': 0,
                 'pace': 2, 'cameras': [cam], 'audio': None}
            director.publish(dest, p, {})
            text = (dest/'index.html').read_text(encoding='utf8')
            self.assertNotIn('</script><svg>', text)
            self.assertNotIn('PRIVATE_SOURCE_FOLDER', text)
            self.assertNotIn('/*PROJECT*/null', text)


@unittest.skipUnless(FF and importlib.util.find_spec('av'), 'Set CONTOUR_TEST_FFMPEG and install PyAV.')
class FilePipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = self.root = Path(temp.name)
        raw = root/'sessions'
        for i, rate in enumerate((1, .5)):
            folder = raw/f'Take {i}'
            folder.mkdir(parents=True)
            cmd = [FF, '-hide_banner', '-v', 'error', '-nostdin', '-n', '-f', 'lavfi', '-i',
                   f"testsrc2=size={320 if i == 0 else 400}x180:rate=30", '-frames:v', '120',
                   '-c:v', 'libx264', '-threads', '2', '-crf', '18', '-g', '15', str(folder/'source.mkv')]
            subprocess.run(cmd, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            with (folder/'source.sync.csv').open('x', newline='') as stream:
                csv.writer(stream).writerows(samples(rate))
            meta = {'format': 'contour-take/1', 'complete': True, 'world': 'test',
                    'shot': {'camera': ['cockpit', 'crane'][i], 'start': 10.1, 'end': 11.9, 'rate': rate}}
            (folder/'take.json').write_text(json.dumps(meta))
        folder = raw/'Take 0'
        (folder/'game.ready').write_text(json.dumps({'rate': 48000, 'channels': 2, 'perf_counter_ns': 100000000000}))
        self.wav = folder/'game.wav'
        with wave.open(str(self.wav), 'wb') as f:
            f.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
            f.writeframes(np.random.default_rng(17).integers(-33, 34, (48000*4, 2), dtype='<i2').tobytes())

    def test_pictures_clock_trim_timestamp_and_sound_roundtrip(self):
        work = self.root/'Board'
        paths = [self.root/'sessions']
        result = director.prepare(paths, work, FF, span=[10.3, 11.8], fps=30, pace=.7)
        self.assertEqual((result['cameras'], result['frames'], result['sound']), (2, 45, 'Take 0'))
        initial = json.loads((work/'cut.json').read_bytes())
        self.assertTrue((work/'camera-002/monitor.mp4').is_file())
        self.assertTrue((work/'index.html').is_file())
        cut = self.root/'alt.json'
        revised = copy.deepcopy(initial)
        revised.update({'in': 2, 'out': 42, 'cuts': [{'frame': 0, 'camera': 1}, {'frame': 12, 'camera': 2}]})
        cut.write_text(json.dumps(revised))
        out = self.root/'Output'
        export = director.render(work/'angles.json', out, FF, cut=cut)
        self.assertEqual(export['source_frames_checked'], 40)
        self.assertEqual(export['shots'], 2)
        self.assertEqual(export['size'], (320, 180))
        self.assertEqual(export['frames'], 40)
        import av
        with av.open(str(out/'program.mp4')) as encoded:
            picture = next(encoded.decode(video=0))
            self.assertEqual((picture.color_range, picture.colorspace, picture.color_primaries, picture.color_trc),
                             (1, 1, 1, 1))
        self.assertTrue((out/'render.json').is_file())
        with (out/'timeline.csv').open(newline='') as f:
            log = list(csv.DictReader(f))
        self.assertEqual([int(x['camera']) for x in log], 10*[1]+30*[2])
        stored = json.loads((work/'camera-002/pts.json').read_bytes())
        self.assertEqual([int(x['source_pts']) for x in log[10:]], stored[12:42])
        start = int(.3*48000) + 2*1600
        self.assertEqual(wav_data(out/'game.wav'), wav_data(self.wav)[start*4:(start+40*1600)*4])
        with self.assertRaises(FileExistsError):
            director.render(work/'angles.json', out, FF)
        with self.assertRaises(FileExistsError):
            director.prepare(paths, work, FF, span=[10.3, 11.8])
        revised['sound'] = False
        cut.write_text(json.dumps(revised))
        silent = director.render(work/'angles.json', self.root/'Silent', FF, cut=cut, quality='prores')
        self.assertIsNone(silent['sound'])
        self.assertTrue((self.root/'Silent'/'program.mov').is_file())
        source = paths[0]/'Take 1/source.mkv'
        with source.open('ab') as changed:
            changed.write(b'test')
        with self.assertRaisesRegex(ValueError, 'changed original'):
            director.render(work/'angles.json', self.root/'Changed', FF, cut=cut)
        self.assertFalse((self.root/'Changed').exists())

    def test_bad_source_map_cannot_publish_a_movie(self):
        work = self.root/'quick'
        director.prepare([self.root/'sessions'], work, FF, span=[10.3, 11.8], fps=25,
                         monitors=False, sound='off')
        self.assertFalse((work/'index.html').exists())
        used = json.loads((work/'cut.json').read_bytes())['cuts'][0]['camera']
        path = work/f'camera-{used:03d}'/'pts.json'
        frames = json.loads(path.read_bytes())
        path.write_text(json.dumps([i+1 for i in frames]))
        with self.assertRaisesRegex(ValueError, 'frame differs'):
            director.render(work/'angles.json', self.root/'Error', FF)
        self.assertFalse((self.root/'Error/program.mp4').exists())
