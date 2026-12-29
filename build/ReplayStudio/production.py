"""Offline handoff from a saved coverage plan to verified takes and a first cut."""
from collections import defaultdict
from dataclasses import asdict

import capture
import multicam
import reel


def details(data, settings):
    shots = reel.parse(data)
    if 'program' not in data:
        raise ValueError('Create a linked coverage plan first, or use Multicam for independent takes.')
    program = data['program']
    seconds = sum(s.duration for s in shots)
    master = next(s for s in shots if s.name == program['master'])
    return {'world': data['world'], 'length': data['length'], 'recording': asdict(settings),
            'program': program, 'sound': master.sound, 'frames': round(
                (program['end']-program['start'])*program['fps']),
            'takes': [s.name for s in shots], 'seconds': round(seconds, 3),
            'reserve_bytes': sum(settings.estimate(s.duration) for s in shots)}


def check_source(item, program, shot, length):
    if abs(item.duration-length) > .03:
        raise ValueError('The recorded clock length differs from the plan.')
    a, b, fps = program['start'], program['end'], program['fps']
    start, end = max(a, shot.start), min(b, shot.end)
    run = max(item.runs, key=lambda r: (min(b, r.end)-max(a, r.start), -r.error))
    if shot.name == program['master']:
        if run.start > a or run.end < b-1e-7:
            raise ValueError('The master clock needs to span the entire edit. Increase the extra footage.')
        if shot.sound and multicam.sound_start(item, run, a, round((b-a)*fps), fps) is None:
            raise ValueError('The master needs continuous synchronized game audio.')
    elif min(run.end, end) - max(run.start, start) < max(.25, .7*(end-start)):
        raise ValueError('The alternate clock covers too little of the requested shot.')
    return {'shot': shot.name, 'clip': str(item.path), 'camera': item.name, 'first': run.start, 'end': run.end,
            'clock_p95_ms': round(run.error, 3), 'sound': shot.sound}


def inventory(folder, data, settings):
    """Never infer take identity from a clip name. Recover the newest usable take per shot."""
    result = details(data, settings)
    shots = reel.parse(data)
    program = data['program']
    known = defaultdict(list)
    for digest, take in capture.candidates(folder, data['world'], data['length'], settings):
        known[digest].append(take)
    pending, ready, skipped, sources = [], [], [], []
    for shot in shots:
        for take in reversed(known[shot.digest]):
            try:
                item = multicam.source(take/'source.mkv')
                checked = check_source(item, program, shot, data['length'])
            except (ValueError, TypeError, OSError, KeyError, OverflowError) as error:
                skipped.append({'shot': shot.name, 'file': str(take), 'reason': str(error)})
            else:
                ready.append(checked)
                sources.append(item)
                break
        else:
            pending.append(shot)
    result.update(ready=ready, skipped=skipped, missing=[s.name for s in pending],
                  remaining_seconds=round(sum(s.duration for s in pending), 3),
                  remaining_bytes=sum(settings.estimate(s.duration) for s in pending),
                  matched=False, conflict=None)
    if len(sources)>1:
        try:
            # An incomplete batch can already be from different drives. If
            # the master is absent, isolated camera ranges may not overlap yet.
            if any(r['shot'] == program['master'] for r in ready):
                views, _, _, worst = multicam.match(sources, (program['start'], program['end']), program['fps'])
                if len(views) != len(sources):
                    raise ValueError('One of the angles could not be synchronized.')
                result.update(path_p90_m=worst, matched=not pending)
        except ValueError as error:
            result['conflict'] = str(error)
    return result


def remaining(folder, data, settings, shots, report):
    """Check usable clocks when resuming an edit. Plain shot lists can still be used without decoding."""
    if 'program' in data:
        status = inventory(folder, data, settings)
        report(inventory=status)
        if status['conflict']:
            raise ValueError(status['conflict'])
        return [s for s in shots if s.name in status['missing']]
    done = capture.completed(folder, data['world'], data['length'], settings)
    return [s for s in shots if s.digest not in done]


def assemble(folder, data, settings, out, ffmpeg, report, *, monitors=True, render=None):
    """Conform a complete coverage plan from disk with no game access."""
    import director

    status = inventory(folder, data, settings)
    report(inventory=status)
    if status['conflict']:
        raise ValueError(status['conflict'])
    if not status['matched']:
        raise ValueError('Check the session and recording settings. Missing usable takes for ' +
                         ', '.join(status['missing']))
    program = status['program']
    sound = next((row['camera'] for row in status['ready'] if row['sound']), 'off')
    response = director.prepare([r['clip'] for r in status['ready']], out, ffmpeg,
                                span=(program['start'], program['end']), fps=program['fps'], pace=program['pace'],
                                sound=sound, monitors=monitors, progress=report, require_all=True)
    reel.write_new(out/'recordings.json', status)
    report(**response)
    if render:
        report(**director.render(out/'angles.json', out/'Output', ffmpeg, quality=render, progress=report))
