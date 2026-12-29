"""Prepare a private multicamera timeline and render validated decisions from the originals."""
import csv
import json
import math
import shutil
import uuid
from itertools import pairwise
from pathlib import Path

import angle_media as media
import assembly
import multicam
import numpy as np
from reel import write_new

HERE = Path(__file__).resolve().parent
QUALITIES = ('draft', 'master', 'prores')


def room(path, estimate):
    while not path.exists():
        if path.parent == path:
            raise OSError('Output drive unavailable.')
        path = path.parent
    space = shutil.disk_usage(path)
    if space.free - estimate < max(2_000_000_000, space.total*.1):
        raise OSError('Choose another drive or a shorter cut to preserve 10% free space.')


def ready(folder, ffmpeg, estimate):
    if not shutil.which(str(ffmpeg)):
        raise FileNotFoundError('Select a trusted FFmpeg encoder.')
    if folder.exists():
        raise FileExistsError('Choose a new output folder. Originals and earlier edits are kept.')
    room(folder, estimate)
    folder.mkdir(parents=True)


def publish(folder, project, decision):
    # No source paths or executable code from the recording travel to the local player.
    fields = ('id', 'name', 'role', 'first', 'stop', 'p95_ms', 'rate', 'flags', 'worst_ms',
              'near_black', 'longest_hold')
    payload = {k: project[k] for k in ('id', 'fps', 'start', 'frames', 'path_error_m', 'pace')}
    payload['cameras'] = [{k: r[k] for k in fields} for r in project['cameras']]
    payload['sound'] = project['audio']['name'] if project['audio'] else None
    payload['cut'] = decision
    data = json.dumps(payload, ensure_ascii=True, allow_nan=False).replace('<', r'\u003c')
    template = (HERE / 'director.html').read_text(encoding='utf8')
    with (folder / 'index.html').open('x', encoding='utf8') as f:
        actions = (HERE / 'switches.js').read_text(encoding='utf8')
        f.write(template.replace('/*ACTIONS*/', actions).replace('/*PROJECT*/null', data))


def prepare(paths, folder, ffmpeg, *, span=None, fps=60, pace=2.5, sound='auto', audio=None,
            seconds=10., monitors=True, progress=None, require_all=False):
    sources, skipped = multicam.read(paths, audio)
    if span is None:
        suggestions = multicam.survey(sources, seconds)
        if not suggestions:
            raise ValueError('No shared window of that length. Try a shorter interval or supply in and out times.')
        span = [suggestions[0][k] for k in ('start', 'end')]
    views, frames, bed, worst = multicam.match(sources, span, fps, sound)
    if require_all and (skipped or len(views) != len(paths)):
        raise ValueError('A planned recording changed or lost its clock coverage. Check the take inventory.')
    start = span[0]
    if type(pace) not in (int, float) or not .5 <= pace <= 30:
        raise ValueError('Choose a target shot length between 0.5 and 30 seconds.')
    ready(folder, ffmpeg, sum(v.stop-v.first for v in views)*(70000 if monitors else 256) + 192000*frames/fps)
    warnings = [v.source.warning for v in views if v.source.warning]
    if bed:
        peak = media.write_audio(bed, frames, fps, folder/'game.wav')
        if peak == 0:
            warnings.append('The chosen game audio track contains only silence.')
        if peak >= 32767:
            warnings.append('Check the game audio for clipping.')
    elif sound != 'off':
        warnings.append('Silent edit. No synced 1× game track covers the whole range.')
    rows, costs = [], []
    for view in views:
        row = media.describe(view)
        if progress:
            progress(processing=row['name'], camera=row['id'], total=len(views))
        room(folder, 0)
        costs.append(media.inspect_angle(row, folder, start, fps, ffmpeg, monitor=monitors))
        rows.append(row)
    project = {'format': assembly.PROJECT, 'id': uuid.uuid4().hex, 'start': start, 'frames': frames,
               'fps': fps, 'cameras': rows, 'audio': bed, 'path_error_m': worst, 'skipped': skipped,
               'monitors': monitors, 'pace': pace, 'warnings': warnings}
    cuts = assembly.initial(rows, costs, frames, fps, pace)
    decision = assembly.edit(project, cuts)
    places = assembly.issues(assembly.validate(project, decision), fps, start)
    write_new(folder/'angles.json', project)
    write_new(folder/'cut.json', decision)
    if monitors:
        publish(folder, project, decision)
    return {'project': str(folder/'angles.json'), 'board': str(folder/'index.html') if monitors else None,
            'cut': str(folder/'cut.json'), 'shots': len(cuts), 'start': start, 'end': start+frames/fps,
            'frames': frames, 'fps': fps, 'cameras': len(rows), 'sound': bed['name'] if bed else None,
            'switches': [{'frame': c['frame'], 'name': rows[c['camera']-1]['name']} for c in cuts],
            'path_p90_m': worst, 'warnings': warnings, 'skipped': skipped,
            'flags': len(places), 'check': places[:12]}


def read_project(file, cut):
    project = json.loads(file.read_bytes())
    selection = json.loads((cut or file.with_name('cut.json')).read_bytes())
    if (not isinstance(project, dict) or project.get('format') != assembly.PROJECT
            or type(project.get('fps')) is not int or project['fps'] not in multicam.RATES
            or type(project.get('frames')) is not int or not 1 <= project['frames'] <= 14400*project['fps']
            or type(project.get('start')) not in (int, float) or not 0 <= project['start'] <= 14400
            or not isinstance(project.get('cameras'), list) or len(project['cameras']) < 2):
        raise ValueError('Choose an intact angles.json file.')
    for i, row in enumerate(project['cameras'], 1):
        if (not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] != i
                or not all(type(row.get(k)) is int for k in ('width', 'height', 'first', 'stop'))
                or not 2 <= row['width'] <= 16384 or not 2 <= row['height'] <= 8640
                or not 0 <= row['first'] < row['stop'] <= project['frames']
                or not all(type(row.get(k)) in (int, float) and math.isfinite(row[k]) for k in ('phase', 'rate'))
                or abs(row['phase']) > 100000 or not .095 <= row['rate'] <= 2.001):
            raise ValueError('Invalid camera metadata.')
    intervals = assembly.validate(project, selection)
    points = {}
    for _, _, row in intervals:
        i = row['id']
        if i not in points:
            source = media.original(row)
            if media.identify(source.with_suffix('.sync.csv')) != row['clock']:
                raise ValueError('The original sync log changed. Run the match again.')
            pts = json.loads((file.parent / f'camera-{i:03d}' / 'pts.json').read_bytes())
            if (not isinstance(pts, list) or len(pts) != row['stop']-row['first']
                    or not all(type(q) is int for q in pts)
                    or any(b < a for a, b in pairwise(pts))):
                raise ValueError('Camera frame map changed.')
            points[i] = pts
    return project, selection, intervals, points


def render(file, folder, ffmpeg, *, cut=None, quality='master', height=None, progress=None):
    if quality not in QUALITIES or height not in (None, 720, 1080, 1440, 2160):
        raise ValueError('Select a render quality and frame size.')
    project, selection, intervals, points = read_project(file, cut)
    start, fps = project['start'], project['fps']
    frames = selection['out'] - selection['in']
    first = intervals[0][2]
    if height is None and quality == 'draft':
        height = min(720, first['height'])
    if height:
        size = (round(height*8/9)*2, height)
    else:
        size = (first['width']//2*2, first['height']//2*2)
    # Estimate encoded size including headroom for difficult, high-motion vegetation.
    rate = 65e6 if quality == 'prores' else 20e6 if quality == 'master' else 7e6
    ready(folder, ffmpeg, rate * size[0]*size[1] / (1920*1080) * frames/60)
    audio = None
    if selection['sound']:
        bed = dict(project['audio'])
        bed['first_sample'] += selection['in'] * (48000//fps)
        audio = folder/'game.wav'
        media.write_audio(bed, frames, fps, audio)
    name = 'program.mov' if quality == 'prores' else 'program.mp4'
    dest = folder / name
    pending = folder / ('partial-' + name)
    misses = []
    with media.encoder(ffmpeg, pending, size, fps, audio=audio, quality=quality) as out, (
            folder/'timeline.csv').open('x', encoding='utf8', newline='') as stream:
        log = csv.writer(stream)
        log.writerow(['program_frame', 'replay_s', 'camera', 'source_pts', 'source_s', 'miss_ms'])
        for i, (a, b, row) in enumerate(intervals, 1):
            if progress:
                progress(processing=row['name'], shot=i, total=len(intervals))
            path = media.original(row)
            times = media.targets(row, start, fps, a, b)
            room(folder, 0)
            number = 0
            for j, (frame, source_time) in enumerate(media.sample(path, times)):
                k = a+j
                if (points[row['id']][k-row['first']] != frame.pts or frame.width != row['width']
                        or frame.height != row['height']):
                    raise ValueError('Original frame differs from its preview. Rebuild the camera project.')
                out.write(memoryview(media.image420(frame, size)))
                delta = (source_time-times[j])*row['rate']*1000
                misses.append(abs(float(delta)))
                log.writerow([k-selection['in'], round(start+k/fps, 7), row['id'], frame.pts,
                              round(source_time, 7), round(float(delta), 3)])
                number += 1
            if number != b-a:
                raise ValueError('Partial shot.')
            media.original(row)
    media.check_movie(pending, frames, size, fps, bool(audio))
    write_new(folder/'used-cut.json', selection)
    places = assembly.issues(intervals, fps, start)
    write_new(folder/'flags.json', places)
    result = {'flags': len(places), 'check': places[:12], 'p95_miss_ms': round(float(np.percentile(misses, 95)), 3),
              'max_miss_ms': round(max(misses), 3), 'movie': str(dest), 'frames': frames, 'fps': fps,
              'size': size, 'shots': len(intervals),
              'sound': project['audio']['name'] if audio else None, 'source_frames_checked': frames,
              'timeline': str(folder/'timeline.csv'), 'in': start+selection['in']/fps,
              'out': start+selection['out']/fps}
    write_new(folder/'render.json', result)
    pending.rename(dest)
    return result
