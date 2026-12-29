"""Record and review offline Free Practice replays. Only location --capture launches a session."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import subprocess

# The embedded interpreter can run with -I as well as in a normal Python environment.
sys.path.insert(0, str(Path(__file__).resolve().parent))
if os.environ.get('CONTOUR_STUDIO_MEDIA'):
    sys.path.insert(1, os.environ['CONTOUR_STUDIO_MEDIA'])
import recording
from reel import CAMERAS, parse, plan, highlights, sync_rows, write_new

ROOT = Path(__file__).resolve().parent
DEFAULT_FF = os.environ.get('CONTOUR_FFMPEG', 'ffmpeg')
DEFAULT_SOUND = os.environ.get('CONTOUR_ACR_SOUND')


def report(**fields):
    print(json.dumps(fields, allow_nan=False, ensure_ascii=True), flush=True)


def game_root(args):
    if args.game:
        return args.game.resolve()
    from session import game_info
    from application import settings
    path = settings().get('game')
    if not path:
        raise ValueError('Choose the Steam ACR root with --game or use Contour setup first.')
    return Path(game_info(path)['game'])


def selection(data, names):
    rows = parse(data)
    if not names:
        return rows
    by_name = {s.name:s for s in rows}
    if len(set(names)) != len(names) or not set(names) <= by_name.keys():
        raise ValueError('Use exact, distinct shot names from this plan.')
    return [by_name[n] for n in names]


def do(args):
    action = args.action
    if action == 'location':
        from location import run
        run(args)
    elif action == 'coverage':
        import multicam
        sources, skipped = multicam.read(args.clips, args.audio)
        report(**multicam.summary(sources, skipped, args.seconds))
    elif action == 'direct':
        from director import prepare, render
        result = prepare(args.clips, args.out, args.ffmpeg, span=args.span, seconds=args.seconds,
                         monitors=not args.no_monitors, audio=args.audio, sound=args.sound,
                         fps=args.fps, pace=args.pace, progress=report)
        report(**result)
        if args.render:
            report(**render(args.out/'angles.json', args.out/'Output', args.ffmpeg,
                            quality=args.render, progress=report))
    elif action == 'finish':
        from director import render
        report(**render(args.project, args.out, args.ffmpeg, cut=args.cut, quality=args.quality,
                        height=args.height, progress=report))
    elif action in ('cover', 'inventory', 'assemble'):
        import production
        import reel

        if action == 'cover':
            settings = recording.options(args)
            span, event = args.span, None
            if args.turns:
                span, event = reel.turn_span(sync_rows(args.turns), args.length, 10 if args.seconds is None else args.seconds,
                                             args.rank if args.rank is not None else 1)
            elif args.rank is not None or args.seconds is not None:
                raise ValueError('Use --rank and --seconds with --turns, or choose an explicit --span.')
            data = reel.cover(args.world, args.length, span, master=args.master, cameras=args.cameras,
                              rate=args.rate, handles=args.handles, sound=args.sound, fps=args.fps,
                              pace=args.pace, full=args.full, settings=settings)
            write_new(args.out, data)
            report(plan=str(args.out), turn=event, **production.details(data, settings))
        else:
            data = json.loads(args.plan.read_bytes())
            settings = recording.options(args, data)
            if action == 'inventory':
                report(inventory=production.inventory(args.session, data, settings))
            else:
                production.assemble(args.session, data, settings, args.out, args.ffmpeg, report,
                                    monitors=not args.no_monitors, render=args.render)
    elif action == 'plan':
        data = plan(args.world, args.length, args.marks, args.seconds, args.cameras, args.rate)
        write_new(args.out, data)
        report(plan=str(args.out), shots=len(data['shots']))
    elif action == 'pickups':
        from pickups import suggest
        summary, data = suggest(json.loads(args.index.read_bytes()), args.world, duration=args.seconds,
                                threshold=args.gap_frames, limit=args.count, cameras=args.cameras, rate=args.rate)
        if data:
            write_new(args.out, data)
        report(plan=str(args.out) if data else None, **summary)
    elif action == 'marks':
        rows = sync_rows(args.sync)
        report(marks=highlights(rows, args.count, args.gap))
    elif action == 'export':
        from media import export
        report(files=export(args.index,args.selects,args.out,args.ffmpeg,args.realtime))
    elif action == 'review':
        from media import review
        clips = []
        for path in args.clips:
            if path.is_dir():
                clips.extend(sorted(path.glob('*/source.mkv')))
                clips.extend(sorted(p for p in path.iterdir() if p.suffix.lower() in ('.mp4','.mov','.mkv')))
            else:
                clips.append(path)
        rows = review(clips, args.out, audio=args.audio, proxy=args.proxy or args.realtime,
                      realtime=args.realtime, ffmpeg=args.ffmpeg, span=args.span,
                      progress=lambda r:report(take=r['name'], warnings=r['warnings'], max_gap_ms=r['max_gap_ms']))
        report(gallery=str(args.out/'index.html'), takes=len(rows))
    elif action == 'test-encoder':
        settings = recording.options(args)
        report(probe=settings.probe(recording.installed(args.ffmpeg, settings.encoder)))
    elif action == 'doctor':
        from session import helper, running
        ff = recording.installed(args.ffmpeg)
        game = game_root(args)
        target = helper(game)
        report(game=str(game), helper=str(target), installed=target.exists(), running=bool(running()),
               ffmpeg=str(ff), review=importlib.util.find_spec('av') is not None,
               audio=bool(args.sound_exe and Path(args.sound_exe).is_file()))
    elif action == 'prepare':
        from session import prepare
        report(**prepare(args.session, game_root(args), args.world, apply=args.apply))
    elif action == 'remove':
        from session import remove
        report(**remove(args.session, game_root(args)))
    elif action == 'status':
        from session import connected
        info = json.loads((args.session / 'session.json').read_bytes())
        with connected(args.session, game_root(args), info['world']) as session:
            row = session.check()
            if not row:
                raise RuntimeError('No fresh replay clock.')
            report(world=info['world'], length=row[3], time=row[2], paused=bool(row[5]), camera=row[12])
    elif action in ('check', 'roll'):
        import production
        from capture import roll

        data = json.loads(args.plan.read_bytes())
        settings = recording.options(args, data)
        shots = selection(data, args.only)
        if action == 'roll':
            if args.assemble:
                production.details(data, settings)
                if args.assemble.exists():
                    raise FileExistsError('Choose a fresh destination for this edit.')
            elif args.render or args.no_monitors:
                raise ValueError('Choose an --assemble destination before specifying render options.')
            if args.resume:
                shots = production.remaining(args.session, data, settings, shots, report)
        size = sum(settings.estimate(s.duration) for s in shots)
        report(world=data['world'], length=data['length'], takes=[s.name for s in shots],
               seconds=round(sum(s.duration for s in shots), 3), reserve_bytes=size, recording=vars(settings))
        if action == 'check':
            return
        if shots:
            roll(data, shots, args.session, game_root(args), settings, args.ffmpeg, args.sound_exe, report)
        else:
            report(complete=0)
        if args.assemble:
            production.assemble(args.session, data, settings, args.assemble, args.ffmpeg, report,
                                monitors=not args.no_monitors, render=args.render)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest='action', required=True)
    def add(action, help_text, *, live=False, folder=False, ff=False, sound=False):
        q = modes.add_parser(action, help=help_text, description=help_text)
        if folder:
            q.add_argument('session', type=Path, help='Local session folder, outside the game')
        if live:
            q.add_argument('--game', type=Path, help='ACR folder. Defaults to Contour setup.')
        if ff:
            q.add_argument('--ffmpeg', default=DEFAULT_FF)
        if sound:
            q.add_argument('--sound-exe', type=Path, default=DEFAULT_SOUND, help='Trusted process-only AcrSound.exe')
        return q
    for action, text in [('coverage', 'Find common replay windows without decoding the videos.'),
                         ('direct', 'Match takes and assemble a cut with one continuous game track.')]:
        q = add(action, text, ff=action == 'direct')
        q.add_argument('clips', nargs='+', type=Path, help='Original recordings or session folders')
        q.add_argument('--audio', type=Path, help='Earlier same-stem process WAVs and ready clocks')
        q.add_argument('--seconds', type=float, default=10, help='Target length for automatic window suggestions')
    q.add_argument('--out', type=Path, required=True, help='New multicamera project folder')
    q.add_argument('--span', type=float, nargs=2, metavar=('REPLAY_IN', 'REPLAY_OUT'))
    q.add_argument('--sound', default='auto', help='auto, off, or a 1× take name with continuous game audio')
    q.add_argument('--pace', type=float, default=2.5, help='Target shot length in seconds')
    q.add_argument('--fps', type=int, choices=[24,25,30,50,60], default=60)
    q.add_argument('--no-monitors', action='store_true', help='Skip the interactive monitor videos')
    q.add_argument('--render', choices=['draft','master','prores'], help='Render the first cut immediately')
    q = add('finish', 'Render a multicamera decision list from the matched originals.', ff=True)
    q.add_argument('project', type=Path, help='Path to angles.json')
    q.add_argument('--cut', type=Path, help='Revised cut, or omit to render the initial version')
    q.add_argument('--out', type=Path, required=True, help='Fresh destination for this version')
    q.add_argument('--quality', choices=['draft','master','prores'], default='master')
    q.add_argument('--height', type=int, choices=[720,1080,1440,2160], help='Fit into this 16:9 canvas')
    recording.arguments(add('test-encoder', 'Test a generated texture and variable timing without capturing any window.', ff=True))
    q = add('location', 'Plan moving scenery shots. Only --capture starts and closes offline Free Practice.',ff=True)
    q.add_argument('stage',help='Managed Contour stage ID')
    q.add_argument('--out',type=Path,required=True)
    q.add_argument('--marks',type=float,nargs='+',help='Metres after the timing gate. Default picks bends and crests.')
    q.add_argument('--moves',nargs='+',choices=['glide','rise','orbit','pass'],default=['glide','rise','orbit'])
    q.add_argument('--seconds',type=float,default=5)
    q.add_argument('--rate',type=float,default=.5)
    recording.arguments(q)
    q.add_argument('--capture',action='store_true')
    q.add_argument('--quick-drive',type=Path)
    q.add_argument('--wet',action='store_true')
    q = add('cover', 'Plan a continuous master and full or staggered views of one event.')
    q.add_argument('out', type=Path)
    q.add_argument('--world', required=True)
    q.add_argument('--length', required=True, type=float)
    choose = q.add_mutually_exclusive_group(required=True)
    choose.add_argument('--span', nargs=2, type=float, metavar=('REPLAY_IN', 'REPLAY_OUT'))
    choose.add_argument('--turns', type=Path, help='Pick a turn in a continuous master sync log')
    q.add_argument('--seconds', type=float, help='Target edit duration around a turn, default 10')
    q.add_argument('--rank', type=int, help='Choose a separated turn by yaw rate, starting at 1')
    q.add_argument('--master', choices=['tv', 'cockpit', 'current'], default='cockpit')
    q.add_argument('--sound', action='store_true', help='Request continuous game audio on the master.')
    q.add_argument('--cameras', nargs='+', choices=CAMERAS, default=['trackside', 'chase', 'high', 'lead'])
    q.add_argument('--rate', type=float, default=.4, help='Alternate recording speed')
    q.add_argument('--handles', type=float, default=.65, help='Extra replay seconds on either side')
    q.add_argument('--full', action='store_true', help='Repeat the entire range with every camera')
    q.add_argument('--fps', type=int, default=60, help='Output frame rate')
    q.add_argument('--pace', type=float, default=2.5, help='Target edit length per shot')
    recording.arguments(q)

    def output_flags(cmd):
        cmd.add_argument('--no-monitors', action='store_true', help='Skip browser monitors')
        cmd.add_argument('--render', choices=['draft', 'master', 'prores'], help='Also render the first cut')

    q = add('inventory', 'Find usable takes in one session for a coverage plan. No game access.', folder=True)
    q.add_argument('plan', type=Path)
    recording.arguments(q, inherit=True)
    q = add('assemble', 'Make the planned edit from existing complete takes. No game access.', folder=True, ff=True)
    q.add_argument('plan', type=Path)
    q.add_argument('--out', type=Path, required=True)
    recording.arguments(q, inherit=True)
    output_flags(q)
    q = add('plan', 'Write a new shot list around replay marks. No game needed.')
    q.add_argument('out', type=Path)
    q.add_argument('--world', required=True)
    q.add_argument('--length', required=True, type=float)
    q.add_argument('--marks', nargs='+', type=float)
    q.add_argument('--seconds', type=float, default=4)
    q.add_argument('--cameras', nargs='+', choices=CAMERAS, default=['tv','chase','trackside'])
    q.add_argument('--rate', type=float, default=.5)
    q = add('pickups', 'Plan short retakes at frame gaps in one replay gallery. Does not record.')
    q.add_argument('index', type=Path)
    q.add_argument('--out', type=Path, required=True)
    q.add_argument('--world', required=True)
    q.add_argument('--seconds', type=float, default=3)
    q.add_argument('--count', type=int, choices=range(1,51), default=12)
    q.add_argument('--gap-frames', type=float, default=2, help='Minimum real-time gap in 60p frames')
    q.add_argument('--cameras', nargs='+', choices=CAMERAS)
    q.add_argument('--rate', type=float)
    q = add('marks', 'Suggest separated turning moments from one synced master.')
    q.add_argument('sync', type=Path)
    q.add_argument('--count', type=int, choices=range(1,21), default=5)
    q.add_argument('--gap', type=float, default=7.)
    add('doctor', 'Inspect prerequisites without changing ACR.', live=True, ff=True, sound=True)
    q = add('prepare', 'Preview the temporary helper. Use --apply only with ACR closed.', live=True, folder=True)
    q.add_argument('--world', required=True)
    q.add_argument('--apply', action='store_true')
    q = add('status', 'Check a replay after the driver hands over.', live=True, folder=True)
    q.add_argument('--after-finish', action='store_true', required=True)
    for action, label in [('check','Validate a plan without a game.'), ('roll','Record an open replay after driver handoff.')]:
        live = action == 'roll'
        q = add(action, label, live=live, folder=live, ff=live, sound=live)
        q.add_argument('plan', type=Path)
        q.add_argument('--only', nargs='+')
        recording.arguments(q, inherit=True)
        if live:
            q.add_argument('--after-finish', required=True, action='store_true')
            q.add_argument('--assemble', type=Path, help='After disconnect, cut this coverage plan into a new folder')
            output_flags(q)
            q.add_argument('--resume', action='store_true')
    q = add('export', 'Render full-size 60p clips for selected ranges, from the originals.', ff=True)
    q.add_argument('index', type=Path)
    q.add_argument('selects', type=Path)
    q.add_argument('--out', type=Path, required=True)
    q.add_argument('--realtime', action='store_true', help='Play slow takes at real speed. Speed changes are silent.')
    q = add('review', 'Scan local footage and publish a new private review folder.', ff=True)
    q.add_argument('clips', type=Path, nargs='+')
    q.add_argument('--out', type=Path, required=True)
    q.add_argument('--span', type=float, nargs=2, metavar=('REPLAY_IN', 'REPLAY_OUT'))
    q.add_argument('--audio', type=Path, help='Game WAV and .ready sidecar folder for earlier rushes')
    q.add_argument('--proxy', action='store_true', help='Include 60p previews at the recorded speed')
    q.add_argument('--realtime', action='store_true', help='Play slow takes at real speed. Speed changes are silent.')
    add('remove', 'Retire the exact temporary helper with ACR closed. Keep all footage.', live=True, folder=True)
    return p


if __name__ == '__main__':
    try:
        do(parser().parse_args())
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError, ImportError, KeyError, IndexError,
            TypeError, OverflowError, EOFError) as exc:
        report(error=str(exc))
        sys.exit(1)
