"""One local request from the WebView2 host. No web server or external services."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import uuid

HERE = Path(__file__).resolve().parent
if os.environ.get('CONTOUR_STUDIO_MEDIA'):
    sys.path.insert(0, os.environ['CONTOUR_STUDIO_MEDIA'])
sys.path.insert(0, str(HERE))
from studio import do, parser, report, game_root, DEFAULT_FF, DEFAULT_SOUND
from reel import parse, sync_rows, highlights
from session import connected, prepare, remove
from capture import roll
from recording import Settings, installed


def main(request):
    action = request['action']
    root = Path(os.environ.get('CONTOUR_RUSHES', Path.home() / 'Videos' / 'Contour'))
    game = lambda: game_root(parser().parse_args(['doctor']))
    if action in ('testEncoder', 'check', 'roll', 'cover', 'inventory', 'assemble'):
        settings = Settings(request.get('profile', 'edit'), request.get('height', 1080),
                            request.get('encoder', 'x264'), request.get('capture_fps', 120))
    if action == 'testEncoder':
        report(probe=settings.probe(installed(DEFAULT_FF, settings.encoder)))
    elif action == 'doctor':
        do(parser().parse_args(['doctor']))
    elif action == 'cover':
        import production
        from reel import cover

        plan = cover(request['world'], request['length'], request['span'], master=request['master'],
                     cameras=request['cameras'], rate=request['rate'], handles=request['handles'],
                     sound=request['sound'], fps=request['fps'], pace=request['pace'], full=request['full'],
                     settings=settings)
        report(sequence=plan, estimate=production.details(plan, settings))
    elif action in ('inventory', 'assemble'):
        import production
        folder = Path(request['folder']).resolve()
        if action == 'inventory':
            report(inventory=production.inventory(folder, request['plan'], settings))
        else:
            dest = root / ('Multicam-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:5])
            production.assemble(folder, request['plan'], settings, dest, DEFAULT_FF, report)
    elif action == 'roads':
        from stage_management import registry, KEY
        from application import settings as app_settings
        workspace = app_settings().get('workspace')
        roads = [dict(title=r['title'], world=r['level']) for key, r in registry()['stages'].items()
                 if KEY.fullmatch(key) and r.get('state') == 'installed' and r.get('level') and
                 workspace and Path(r.get('workspace','')).resolve() == Path(workspace).resolve()]
        roads.sort(key=lambda r:r['title'].casefold())
        report(roads=roads, root=str(root))
    elif action == 'addFolder':
        from multicam import files
        selected = list(files([request['directory']]))
        if not selected:
            raise ValueError('No video takes in this folder. Choose a session or a recording folder.')
        report(clips=[str(p) for p in selected])
    elif action in ('coverage', 'direct'):
        import multicam
        audio = Path(request['audioFolder']) if request.get('audioFolder') else None
        paths = [Path(p) for p in request['clips']]
        if action == 'coverage':
            sources, skipped = multicam.read(paths, audio)
            report(coverage=multicam.summary(sources, skipped, request['seconds']))
        else:
            import director
            dest = root / ('Multicam-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:5])
            report(**director.prepare(paths, dest, DEFAULT_FF, span=request['span'], fps=request['fps'],
                             pace=request['pace'], sound=request['sound'], audio=audio, progress=report))
    elif action == 'loadAngles':
        from director import read_project
        file = Path(request['file'])
        project, decision, _, _ = read_project(file, None)
        page = file.with_name('index.html')
        has_board = bool(project['monitors'] and page.is_file())
        report(project=str(file), board=str(page) if has_board else None, shots=len(decision['cuts']),
               cameras=len(project['cameras']), frames=project['frames'], fps=project['fps'],
               start=project['start'], end=project['start'] + project['frames']/project['fps'],
               sound=project['audio']['name'] if project['audio'] else None, warnings=project['warnings'])
    elif action == 'finish':
        from director import render
        dest = root / ('Program-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:5])
        cut = Path(request['file']) if request.get('file') else None
        report(**render(Path(request['project']), dest, DEFAULT_FF, cut=cut, quality=request['quality'],
                        height=request.get('height'), progress=report))
    elif action == 'review':
        from media import review
        paths = [Path(p) for p in request['clips']]
        dest = root / ('Review-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:5])
        paths = list(dict.fromkeys(paths))
        review(paths, dest, ffmpeg=DEFAULT_FF, proxy=True, realtime=request.get('realtime') is True,
               progress=lambda r:report(reviewed=r['name'], warnings=r['warnings']))
        report(gallery=str(dest / 'index.html'))
    elif action == 'export':
        from media import export
        dest = root / ('Cuts-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:5])
        files = export(Path(request['index']),Path(request['selects']),dest,DEFAULT_FF,
                       realtime=request.get('realtime') is True)
        report(cuts=str(dest),count=len(files))
    elif action == 'pickups':
        from pickups import suggest
        summary,plan = suggest(json.loads(Path(request['index']).read_bytes()),request['world'])
        report(pickups=plan,**summary)
    elif action == 'marks':
        rows = sync_rows(Path(request['sync']))
        report(marks=highlights(rows, count=8), length=rows[-1][6] if rows else None)
    elif action == 'check':
        shots = parse(request['plan'])
        report(checked=len(shots), seconds=sum(s.duration for s in shots),
               reserve_bytes=sum(settings.estimate(s.duration) for s in shots))
    elif action == 'preview':
        name = 'Replay-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:5]
        report(preview=prepare(root / name, game(), request['world']))
    else:
        folder = Path(request['folder']).resolve()
        if action == 'prepare':
            if folder.parent != root.resolve() or not folder.name.startswith('Replay-'):
                raise ValueError('Choose a new helper preview.')
            report(ready=prepare(folder, game(), request['world'], apply=True))
        elif action == 'remove':
            report(**remove(folder, game()))
        elif action == 'status':
            with connected(folder, game(), request['world']) as session:
                row = session.check()
                if not row:
                    raise RuntimeError('No fresh replay clock. Retry in offline playback.')
                report(length=session.expected, paused=bool(row[5]), time=row[2], camera=row[12])
        elif action == 'roll':
            data = request['plan']
            shots = parse(data)
            if request.get('resume') is True:
                import production
                shots = production.remaining(folder, data, settings, shots, report)
            cancel = threading.Event()
            def watch():
                os.read(sys.stdin.fileno(), 1)
                cancel.set()
            threading.Thread(target=watch, daemon=True).start()
            roll(data, shots, folder, game(), settings, DEFAULT_FF,
                 DEFAULT_SOUND,report,cancel.is_set)
        else:
            raise ValueError('Unknown Studio request.')


if __name__ == '__main__':
    try:
        main(json.loads(sys.stdin.readline()))
    except Exception as exc:
        report(error=str(exc) or type(exc).__name__)
        sys.exit(1)
