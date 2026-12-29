"""Local tests. No game, desktop, microphone or credentials required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import capture
import media
import pickups
import reel
import session
import location
import numpy as np
import studio
from recording import Settings

try:
    from lupa.lua54 import LuaRuntime
except ImportError:
    LuaRuntime = None

HERE = Path(__file__).resolve().parent


class PlanTests(unittest.TestCase):
    def test_marks_at_both_ends_and_custom_poses(self):
        data = reel.plan('DemoWorld', 54, [0, 53.75], cameras=reel.CAMERAS)
        rows = reel.parse(data)
        self.assertEqual(len(rows), len(reel.CAMERAS)*2)
        self.assertEqual((rows[0].start, rows[-1].end), (0, 53.75))
        self.assertEqual(rows[-1].rig, 'rail')
        self.assertEqual(len(rows[-1].cue('1').split()), 16)
        self.assertTrue(all(s.duration==8 for s in rows))
        self.assertEqual(studio.selection(data, [rows[1].name, rows[0].name]), [rows[1], rows[0]])
        with self.assertRaises(ValueError):
            studio.selection(data, ['missing'])
        with self.assertRaises(ValueError):
            studio.selection(data, ['01-tv','01-tv'])

    def test_reject_unusable_plans_before_touching_replay(self):
        row = dict(name='hero', start=1, end=5)
        poses = [[-4,0,1,60,0],[4,0,1,60,0]]
        for bad in [dict(rate=0), dict(rate=True),dict(end=float('nan')),dict(start=-1),
                    dict(end=7),dict(rate=.001),dict(name='../x'),dict(name='con'),dict(name=''),
                    dict(sound='no'),dict(camera='typo'),dict(camera='lead',poses=poses),
                    dict(camera='crane',poses=poses),dict(makr=4),dict(camera='tv',poses=poses)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reel.shot(row | bad, 7)
        with self.assertRaises(ValueError):
            reel.parse(dict(format=reel.FORMAT, world='Demo', length=7, shots=[row,row|{'name':'Hero'}]))
        for word in ('', '../game','world"', 'test\n'):
            with self.assertRaises(ValueError):
                reel.world_id(word)

    def test_turns_ignore_seeks_and_angle_wrap(self):
        def sample(t, yaw):
            return [1,2,3,4,5,t,100,1,0,t*1100,0,0,0,yaw,0,'tv']
        flat = [sample(i/5,179 if i%2 else -179) for i in range(9)]
        self.assertEqual(reel.highlights(flat), [])
        turns = [sample(i/5, 30*i) for i in range(9)]
        self.assertEqual(len(reel.highlights(flat+turns)), 1)
        self.assertEqual(reel.highlights([sample(0,0),sample(1.2,70)]), [])

    def test_clock_alignment_and_real_gap(self):
        # Capture begins with held frames, then one uninterrupted move at half speed.
        rows = [[(i+60)*1e8,0,i*100000,2,0,8+i*.05,60,.5,0,0,0,0,0,0,0,'tv'] for i in range(20)]
        fit = media.timing(rows)
        self.assertAlmostEqual(fit['phase'], 8)
        self.assertAlmostEqual(fit['rate'], .5)
        self.assertAlmostEqual(fit['epoch_ns']/1e9,6)
        self.assertIsNone(media.timing(rows[:2]))
        with self.assertRaises(ValueError):
            media.timing(rows[::-1])
        result = media.metrics([0,.04,.08,.12,.32,.36],[1,0,0,1,1,1],[0,1,1,0,0,0],0,.36)
        self.assertEqual(result['intervals'],[dict(at=.12,ms=200)])
        self.assertEqual(result['dark_frames'],2)
        self.assertEqual(result['still_frames'],2)
        with self.assertRaises(ValueError):
            media.metrics([0,0], [1,1], [0,0], 0, 1)

    def test_stable_run_for_requested_trim(self):
        rows = [[(i+10)*1e8,0,i*100000,2,0,10+i*.1 if i<9 else 30+i*.1,60,1,0,0,0,0,0,0,0,'tv']
                for i in range(40)]
        fit = media.timing(rows)
        self.assertAlmostEqual(fit['phase'],30)
        self.assertFalse(media.inside(fit,0))
        self.assertEqual(fit['discontinuities'],1)
        self.assertAlmostEqual(media.timing(rows,[10.1,10.7])['phase'],10)

    def test_pickups_deduplicate_and_ignore_unsynced_gaps(self):
        gallery = [dict(name='a',camera='lead',world='Demo',clock=dict(p95_ms=9,rate=.5,length=40),
                        intervals=[dict(replay=21,realtime_ms=70),dict(replay=4,realtime_ms=39),
                                   dict(replay=22,realtime_ms=80),dict(replay=35,realtime_ms=21),dict(at=.1)]),
                   dict(name='b',clock=None)]
        summary,data = pickups.suggest(gallery,'Demo')
        self.assertEqual([p['time'] for p in summary['moments']],[22.04,4.0195])
        self.assertEqual(summary['unscored'],['b'])
        self.assertEqual([(s.name,s.rate) for s in reel.parse(data)],[('pickup-01-lead',.25),('pickup-02-lead',.25)])
        self.assertIsNone(pickups.suggest(gallery,'Demo',threshold=8)[1])
        with self.assertRaises(ValueError):
            pickups.suggest(gallery,'Demo2')
        with self.assertRaises(ValueError):
            pickups.suggest(gallery+[dict(gallery[0],clock=dict(p95_ms=20,length=60))],'Demo')

    def test_sound_alignment_and_speed(self):
        row = dict(head=2, tail=8, clock=dict(rate=.5),source='clip.mkv',audio=dict(path='game.wav',offset=.2))
        args = media.proxy_command('ffmpeg',row,'out.mp4')
        self.assertIn('atrim=start=2.2000000',args[args.index('-af')+1])
        self.assertNotIn('-an',args)
        fast = media.proxy_command('ffmpeg',row,'out.mp4',True)
        self.assertIn('-an',fast)
        self.assertEqual(fast[fast.index('-t')+1],'3.000000')
        self.assertIn('-n',fast)

    def test_record_only_the_selected_window(self):
        cmd = Settings().command('ffmpeg', 72, 'source.mkv', 4.5)
        src = cmd[cmd.index('-i')+1]
        self.assertIn('gfxcapture=hwnd=72:capture_cursor=0', src)
        self.assertNotIn('monitor',src)
        self.assertIn('-an',cmd)
        self.assertIn('vfr',cmd)
        with self.assertRaises(ValueError):
            Settings('proof', 720).command('ffmpeg', 0, 'out', 10)
        with patch.object(capture.shutil,'disk_usage',return_value=type('Disk',(),dict(free=9e9,total=100e9))()):
            with self.assertRaises(OSError):
                capture.disk('.',10)

    def test_handoff_and_explicit_write_flags(self):
        with patch('sys.stderr'):
            with self.assertRaises(SystemExit):
                studio.parser().parse_args(['roll','session','plan.json'])
        self.assertFalse(studio.parser().parse_args(['prepare','session','--world','Demo']).apply)


class Scenery(unittest.TestCase):
    def setUp(self):
        self.d = np.arange(600.)
        self.p = np.column_stack((-self.d, 6*np.sin(self.d/25), 2*np.cos(self.d/15)))
        self.gates = [20,560]

    def test_continuous_moves_across_wrap_and_gate_limits(self):
        shots = location.paths(self.p,self.d,self.gates,[0,270,540],location.MOVES)
        self.assertEqual(len(shots),12)
        for shot in shots:
            points = np.array(shot['move'])
            self.assertEqual(points.shape,(151,7))
            self.assertEqual(shot['pose'],shot['move'][0])
            self.assertLess(abs(np.diff(np.unwrap(np.radians(points[:,4])))).max(),.26)
            self.assertLess(np.linalg.norm(np.diff(points[:,:3],axis=0),axis=1).max(),70)
        marks = location.features(self.p,self.d,self.gates)
        self.assertEqual(len(marks),3)
        self.assertGreater(min(np.diff(marks)),110)
        for marks in ([-1],[600],[0,10,20,30]):
            with self.assertRaises(ValueError):
                location.paths(self.p,self.d,self.gates,marks,location.MOVES)

    @unittest.skipUnless(LuaRuntime,'Install Lupa to exercise replay mock.')
    def test_film_starts_only_after_streaming_and_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = location.inspection.HERE
            lua = LuaRuntime()
            lua.execute((script/'fixture.lua').read_text())
            shots = location.paths(self.p,self.d,self.gates,[244],['glide'])
            info = dict(level='ContourLidar000000000001',shots=shots,seconds=5,rate=.5)
            cfg = location.Motion(None, Settings()).configure(location.inspection.config(info,1),info)
            (root/'run.lua').write_text(cfg)
            (root/'main.lua').write_bytes((script/'main.lua').read_bytes())
            location.inspection.command(root,1)
            lua.globals().dofile((root/'main.lua').as_posix())
            lua.execute('online=false; uploads=false; duration=37; step(0); step(37); step(39); step(40); step(42)')
            lua.execute('loaded=true; step(43); step(45)')
            self.assertEqual(location.inspection.wait_ready(root,1,1),'present')
            location.inspection.command(root,100001)
            lua.execute('step(46); step(51)')
            self.assertAlmostEqual(lua.globals().anchor.X,shots[0]['move'][75][0],places=4)
            lua.execute('step(56.1)')
            self.assertIn('end 1',(root/'progress.txt').read_text())
            location.inspection.command(root,0)
            lua.execute('assert(step(57)); assert(restored and disabled and destroyed)')


class Files(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.folder = self.base / 'session'

    def test_clock_tail_and_partial_line(self):
        p = self.base / 'clock.csv'
        self.assertIsNone(session.latest(p))
        p.write_text(('1,2,3,4,5,0,7,8,9,10,11,12,Bumper,17,held\n'*80) + '12,18,')
        self.assertEqual(session.latest(p)[12:],('Bumper','17','held'))

    def test_revision_bound_resume_and_no_overwrite(self):
        shot = reel.shot(dict(name='A', start=2, end=6), 40)
        take = capture.take_path(self.base,'A')
        self.assertNotEqual(take,capture.take_path(self.base,'A'))
        reel.write_new(take/'take.json',dict(format='contour-take/1',complete=True,shot=dict(name='A', start=2, end=6),
            world='World',length=40,fingerprint=shot.digest,bytes=1,height=1080,profile='edit'))
        with self.assertRaises(FileExistsError):
            reel.write_new(take/'take.json',{})
        (take/'source.mkv').write_bytes(b'.')
        self.assertFalse(capture.completed(self.base,'World',40))
        (take/'source.sync.csv').write_text('clock')
        self.assertFalse(capture.completed(self.base, 'World', 40, Settings('proof')))
        self.assertFalse(capture.completed(self.base, 'World', 40, Settings(encoder='amd')))
        self.assertFalse(capture.completed(self.base, 'World', 40, Settings(capture_fps=60)))
        self.assertIn(shot.digest,capture.completed(self.base,'World',40))
        self.assertFalse(capture.completed(self.base,'AnotherWorld',40))
        self.assertFalse(capture.completed(self.base,'World',42))
        (take/'source.mkv').write_bytes(b'')
        self.assertFalse(capture.completed(self.base,'World',40))

    def test_export_uses_originals_and_rejects_mixed_or_changed_media(self):
        video = self.base/'a.mkv'
        video.write_bytes(b'video')
        row = dict(name='a',head=1,tail=2,source=str(video),original=media.identify(video))
        index = self.base/'index.json'
        reel.write_new(index,[row])
        def run(tag,source=str(video),head=1.1):
            selection = self.base/(tag+'.json')
            reel.write_new(selection,dict(format='contour-selects/1',takes=[
                dict(status='pick',head=head,tail=1.8,source=source)]))
            return media.export(index,selection,self.base/tag,'ffmpeg')
        with patch.object(media.subprocess,'run') as encoder:
            with self.assertRaises(ValueError):
                run('different','a.mkv')
            with self.assertRaises(ValueError):
                run('early',head=.9)
            self.assertFalse(encoder.called)
            self.assertEqual(len(run('valid')),1)
            self.assertIn(str(video),encoder.call_args.args[0])
            video.write_bytes(b'this is a different clip')
            with self.assertRaisesRegex(ValueError,'changed'):
                run('changed')

    def installation(self):
        game = self.base/'steamapps/common/TestACR'
        binary = game/'acr/Binaries/Win64'
        mods = binary/'ue4ss/Mods'
        other = mods/'CreatorRallySession/Scripts/main.lua'
        other.parent.mkdir(parents=True)
        other.write_text('preserve')
        (game/'acr/Content/Paks').mkdir(parents=True)
        (binary/'acr.exe').touch()
        (game.parent.parent/'appmanifest_3917090.acf').write_text(
            '"appid" "3917090"\n"installdir" "TestACR"\n"buildid" "26756580"\n')
        return game, mods, other

    def test_desktop_previews_then_adds_and_removes_its_own_helper(self):
        import desk
        game, mods, other = self.installation()
        request = dict(world='DemoWorld')
        with (patch.dict('os.environ', CONTOUR_RUSHES=str(self.folder)),
              patch.object(session, 'running', return_value=[]),
              patch.object(desk, 'game_root', return_value=game),
              patch.object(desk, 'report') as response):
            desk.main(dict(request, action='preview'))
            preview = response.call_args.kwargs['preview']
            self.assertFalse(preview['applied'])
            self.assertFalse(self.folder.exists())
            self.assertFalse((mods/session.HELPER).exists())
            request['folder'] = preview['folder']
            desk.main(dict(request, action='prepare'))
            ready = response.call_args.kwargs['ready']
            self.assertTrue(ready['applied'])
            self.assertEqual(ready['adds'], preview['adds'])
            self.assertTrue(all(Path(p).is_file() for p in ready['adds']))
            desk.main(dict(request, action='remove'))
            self.assertFalse((mods/session.HELPER).exists())
            self.assertTrue((Path(preview['folder'])/'session.json').is_file())
            self.assertEqual(other.read_text(), 'preserve')

    def test_ownership_closed_game_and_cleanup(self):
        game, mods, other = self.installation()
        with patch.object(session, 'running', return_value=[]) as processes:
            args = (self.folder,game,'DemoWorld')
            self.assertFalse(session.prepare(*args)['applied'])
            self.assertFalse(self.folder.exists())
            processes.return_value=['open']
            with self.assertRaises(RuntimeError):
                session.prepare(*args,apply=True)
            processes.return_value=[]
            with self.assertRaises(ValueError):
                session.prepare(game/'rushes',game,'DemoWorld',apply=True)
            root=mods/session.HELPER
            self.assertTrue(session.prepare(*args,apply=True)['applied'])
            with self.assertRaises(FileExistsError):
                session.prepare(*args,apply=True)
            processes.return_value=['open']
            with self.assertRaises(RuntimeError):
                session.remove(self.folder,game)
            processes.return_value=[]
            (root/'extra').touch()
            with self.assertRaises(RuntimeError):
                session.remove(self.folder,game)
            (root/'extra').unlink()
            entry=root/'Scripts/main.lua'
            original=entry.read_bytes()
            entry.write_text('other')
            with self.assertRaises(RuntimeError):
                session.remove(self.folder,game)
            entry.write_bytes(original)
            session.remove(self.folder,game)
            self.assertFalse(root.exists())
            self.assertEqual(other.read_text(),'preserve')
            self.assertTrue((self.folder/'session.json').is_file())


@unittest.skipUnless(LuaRuntime,'Install Lupa to exercise replay mock.')
class Replay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute((HERE/'fixture.lua').read_text())
        code = session.payload(self.folder,dict(world='DemoWorld',expires=10100,key='test'))
        self.lua.execute(code.decode())
        self.g = self.lua.globals()

    def put(self,key,line):
        session.publish(self.folder/key,line)

    def connect(self,n='42'):
        self.put('heartbeat','10000')
        self.put('handoff','test '+n)
        self.assertFalse(self.g.advance(.3))

    def read(self):
        return session.latest(self.folder/'clock.csv')

    def command(self,cmd):
        self.put('control',cmd)
        self.assertFalse(self.g.advance(.06))

    def test_inert_before_handoff_and_outside_replay(self):
        self.g.advance(4)
        self.assertEqual(self.g.finds,0)
        self.assertIsNone(self.read())
        for setup in ['online=true','online=false; standalone=false','standalone=true; mode="TimeAttack"',
                      'mode="DefaultFreePractice"; settings.bTimeUploadAllowed=true',
                      'settings.bTimeUploadAllowed=false; active=false','active=true; page.dead=true',
                      'page.dead=false; world.name="OtherWorld"']:
            self.lua.execute(setup)
            self.put('heartbeat',str(int(self.g.now)+10000))
            self.put('handoff','test 88')
            self.assertFalse(self.g.advance(.25))
            self.assertIsNone(self.read())

    def test_seek_mark_rail_and_reconnect(self):
        self.connect()
        self.assertEqual(self.read()[13:], ('42','ready'))
        self.command('1 pin rail 5')
        self.g.advance(.3)
        self.command('2 mark rail')
        shot = reel.shot(dict(name='test',camera='trackside',start=3,end=7,rate=.5),70)
        self.command(shot.cue('3'))
        self.g.advance(.3)
        self.assertAlmostEqual(self.g.lens.pos.X,500,delta=1)
        self.assertAlmostEqual(self.g.lens.pos.Y,550,delta=1)
        self.command('4 roll take')
        for i in range(10):
            self.put('heartbeat',str(int(self.g.now)+10000))
            self.assertFalse(self.g.advance(1))
        self.assertEqual(self.read()[-1],'held')
        self.assertEqual(self.g.speed,.001)
        self.put('handoff','')
        self.g.advance(.05)
        self.assertEqual(self.g.cam.i,1)
        self.assertEqual(self.g.speed,1)
        self.assertEqual(self.g.lens.FieldOfView,76)
        self.assertFalse(self.g.lens.bAbsoluteLocation)
        self.put('control','')
        self.put('handoff','test 99')
        self.put('heartbeat',str(int(self.g.now)+10000))
        self.g.advance(.3)
        self.assertEqual(self.read()[-2:], ('99','ready'))

    def test_leave_camera_on_loss_of_session_and_operator(self):
        self.connect()
        self.command(reel.shot(dict(name='test',camera='high',start=1,end=10),70).cue('1'))
        self.assertEqual(self.g.cam.i,3)
        self.assertTrue(self.g.advance(.1) is False)
        self.g.online=True
        self.assertTrue(self.g.advance(.1))
        self.assertEqual(self.g.cam.i,1)
        self.assertFalse(self.g.lens.bAbsoluteLocation)

    def test_stale_handoff_remains_idle(self):
        self.put('handoff','test 42')
        self.put('heartbeat','9990')
        self.g.advance(.3)
        self.assertIsNone(self.read())
        self.assertEqual(self.g.finds,0)

    def test_current_uses_original_camera_after_a_rig(self):
        self.connect()
        self.command(reel.shot(dict(name='move',camera='lead',start=3,end=9),70).cue('1'))
        self.assertTrue(self.g.lens.bAbsoluteLocation)
        self.command('2 cue keep 3 8 1')
        self.assertFalse(self.g.lens.bAbsoluteLocation)
        self.assertEqual(self.g.cam.i,1)
        self.assertEqual(self.g.lens.FieldOfView,76)

    def test_heartbeat_watchdog(self):
        self.connect()
        self.command('9 cue cockpit 4 6 1')
        self.assertEqual(self.g.cam.i,2)
        self.g.advance(6)
        self.assertEqual(self.g.cam.i,1)
        self.assertEqual(self.g.speed,1)

    def test_wrong_replay_page_stops_without_reacquisition(self):
        self.connect()
        self.lua.execute('page=object()')
        self.assertTrue(self.g.advance(.3))
        self.assertIn('stopped', (self.folder/'events.log').read_text())


if __name__ == '__main__':
    unittest.main()
