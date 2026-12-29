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
    elif action == 'doctor':
        from capture import encoder
        from session import helper, running
        ff = encoder(args.ffmpeg)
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
        from capture import completed, estimate, roll
        data = json.loads(args.plan.read_bytes())
        shots = selection(data, args.only)
        if action == 'roll' and args.resume:
            done = completed(args.session, data['world'], data['length'], args.profile, args.height)
            shots = [s for s in shots if s.digest not in done]
        size = sum(estimate(s.duration, args.height, args.profile) for s in shots)
        report(world=data['world'], length=data['length'], takes=[s.name for s in shots],
               seconds=round(sum(s.duration for s in shots), 3), reserve_bytes=size)
        if action == 'check' or not shots:
            return
        roll(data, shots, args.session, game_root(args), args.profile, args.height, args.ffmpeg, args.sound_exe, report)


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
    q = add('location', 'Plan moving scenery shots. Only --capture starts and closes offline Free Practice.',ff=True)
    q.add_argument('stage',help='Managed Contour stage ID')
    q.add_argument('--out',type=Path,required=True)
    q.add_argument('--marks',type=float,nargs='+',help='Metres after the timing gate. Default picks bends and crests.')
    q.add_argument('--moves',nargs='+',choices=['glide','rise','orbit','pass'],default=['glide','rise','orbit'])
    q.add_argument('--seconds',type=float,default=5)
    q.add_argument('--rate',type=float,default=.5)
    q.add_argument('--profile',choices=['edit','compact','proof'],default='edit')
    q.add_argument('--height',type=int,choices=[720,1080,1440,2160],default=1080)
    q.add_argument('--capture',action='store_true')
    q.add_argument('--quick-drive',type=Path)
    q.add_argument('--wet',action='store_true')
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
        q.add_argument('--profile', choices=['edit','compact','proof'], default='edit')
        q.add_argument('--height', type=int, choices=[720,1080,1440,2160], default=1080)
        if live:
            q.add_argument('--after-finish', required=True, action='store_true')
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
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError, ImportError, KeyError, IndexError) as exc:
        report(error=str(exc))
        sys.exit(1)
