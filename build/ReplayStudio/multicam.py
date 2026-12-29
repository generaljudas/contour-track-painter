"""Identify overlapping, synchronized views of one drive without decoding their video."""
import json
import math
import wave
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from media import identify
from reel import sync_rows

MOVIES = {'.mkv', '.mp4', '.mov'}
RATES = (24, 25, 30, 50, 60)


def files(inputs):
    """Accept individual originals, legacy rushes or a session of separate take folders."""
    seen = set()
    for p in inputs:
        p = Path(p).resolve()
        items = ([p] if not p.is_dir() else
                 sorted([*p.glob('*/source.mkv'), *(x for x in p.iterdir() if x.suffix.lower() in MOVIES)]))
        for item in items:
            path = item.resolve()
            if path in seen:
                continue
            if not path.is_file() or path.suffix.lower() not in MOVIES:
                raise ValueError('Select local MKV, MOV or MP4 recordings.')
            seen.add(path)
            yield path


@dataclass
class Run:
    start: float
    end: float
    rate: float
    phase: float
    error: float
    samples: np.ndarray

    def media(self, replay):
        return (replay - self.phase) / self.rate

    def path(self, times):
        return np.stack([np.interp(times, self.samples[:, 5], self.samples[:, k])
                         for k in (9, 10, 11)], axis=1) / 100


def runs(rows):
    """Fit separate monotone clock runs. Never interpolate across a seek, pause or speed change."""
    if len(rows) < 4:
        raise ValueError('Missing clock samples')
    a = np.array([r[:15] for r in rows], dtype=float)
    pts, receipt, t = a[:, 2]/1e6, a[:, 0]/1e9, a[:, 5]
    if not np.isfinite(a).all() or np.any(np.diff(pts) < -.001) or np.any(np.diff(receipt) < 0):
        raise ValueError('Invalid or reversed recording clock')
    if np.ptp(a[:, 6]) > .03 or a[0, 6] <= 0:
        raise ValueError('Replay duration changed')
    epoch = float(np.percentile(receipt - pts, 15))
    x = receipt - epoch
    rates = np.round(a[:, 7], 4)
    live = (rates >= .095) & (rates <= 2.001) & (a[:, 8] == 0)
    # Wait for a fresh sample after a recorder stall. Short clock jumps split
    # the interval even when the same rate resumes after a seek.
    dt, dx = np.diff(t), np.diff(x)
    boundary = ((live[1:] != live[:-1]) | (rates[1:] != rates[:-1]) | (dt < -.001)
                | (dx > .7) | (np.abs(dt - dx*rates[:-1]) > .22))
    result = []
    for ids in np.split(np.arange(len(t)), np.flatnonzero(boundary)+1):
        if len(ids) < 4 or not live[ids[0]] or np.ptp(t[ids]) < .25:
            continue
        rate = float(rates[ids[0]])
        residual = t[ids] - rate*x[ids]
        phase = float(np.median(residual))
        p95 = float(np.percentile(abs(residual - phase), 95))*1000
        if p95 > 80:
            continue
        good = ids[np.abs(residual - phase) <= .1]
        if len(good) < 3:
            continue
        first = max(0., phase, float(t[good[0]]))
        last = min(float(a[0, 6]), float(t[good[-1]]))
        if last - first < .25:
            continue
        values = a[good]
        increasing = np.r_[True, values[1:, 5] > np.maximum.accumulate(values[:-1, 5])]
        result.append(Run(first, last, rate, phase, p95, values[increasing]))
    if not result:
        raise ValueError('No stable replay clock run')
    return result, round(epoch * 1e9)


def audio_source(path, epoch):
    """Only process WAVs with a matching ready clock are eligible as a continuous track."""
    ready = path.with_suffix('.ready')
    if not path.is_file() or not ready.is_file():
        return None
    data = json.loads(ready.read_bytes())
    if data.get('format', 's16le') != 's16le' or data.get('rate') != 48000 or data.get('channels') != 2:
        raise ValueError('Expected a 48 kHz stereo process recording')
    offset = (epoch - int(data['perf_counter_ns']))/1e9
    if abs(offset) > 20:
        raise ValueError('Audio clock does not match the recording')
    with wave.open(str(path), 'rb') as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (2, 2, 48000):
            raise ValueError('Unsupported process WAV')
        total = wav.getnframes()
    return {'path': str(path.resolve()), 'original': identify(path), 'samples': total, 'offset': offset}


@dataclass
class Source:
    path: Path
    name: str
    role: str
    world: str
    duration: float
    runs: list
    audio: dict | None
    identity: dict
    sync: dict
    warning: str = ''


def source(path, audio=None):
    log = path.with_suffix('.sync.csv')
    if not log.is_file():
        raise ValueError('Missing .sync.csv')
    identity, sync = identify(path), identify(log)
    rows = sync_rows(log)
    sections, epoch = runs(rows)
    name = path.stem
    view = Counter(r[15] for r in rows).most_common(1)[0][0]
    role = 'TV' if view.startswith('TvCamera') else 'Cockpit' if view == 'FirstPerson' else 'External'
    wav = (audio or path.parent) / (name + '.wav')
    world, warning = '', ''
    if path.name.lower() == 'source.mkv':
        meta = path.parent / 'take.json'
        wav = path.parent / 'game.wav'
        name = path.parent.name
        if meta.is_file():
            info = json.loads(meta.read_bytes())
            if info.get('format') != 'contour-take/1' or not info.get('complete'):
                raise ValueError('Incomplete take, inspect in Review footage')
            world, shot = info['world'], info['shot']
            role = shot['camera']
            # Remove settling time, handles and any lead-in from the previous setup.
            for run in sections:
                run.start = max(run.start, shot['start'])
                run.end = min(run.end, shot['end'])
            sections = [r for r in sections if r.end - r.start >= .25 and abs(r.rate-shot['rate']) < .002]
            if not sections:
                raise ValueError('Requested shot missing from its reliable clock run')
        elif (path.parent / 'request.json').exists():
            raise ValueError('Take still open or interrupted')
    try:
        bed = audio_source(wav, epoch)
    except (OSError, ValueError, TypeError, KeyError, wave.Error, EOFError) as error:
        warning, bed = 'Game audio skipped. ' + str(error), None
    if identify(path) != identity or identify(log) != sync:
        raise ValueError('Recording changed during inspection')
    return Source(path, name, role, world, rows[0][6], sections, bed, identity, sync, warning)


def read(inputs, audio=None):
    sources, skipped = [], []
    for path in files(inputs):
        try:
            item = source(path, audio)
        except (OSError, ValueError, KeyError, TypeError) as error:
            skipped.append({'file': str(path), 'reason': str(error)})
        else:
            sources.append(item)
    if not sources:
        reason = skipped[0]['reason'] if skipped else 'No recordings'
        raise ValueError('Select takes with replay clocks. ' + reason)
    if (max(s.duration for s in sources) - min(s.duration for s in sources) > .03
            or len({s.world for s in sources if s.world}) > 1):
        raise ValueError('Different worlds or replay lengths. Select recordings from one drive.')
    if len({s.name.casefold() for s in sources}) < len(sources):
        raise ValueError('Two takes have the same name. Select unique take folders or stems.')
    return sources, skipped


def sound_start(item, run, start, frames, fps):
    if not item.audio or run.rate != 1 or run.start > start or run.end < start + frames/fps:
        return None
    at = round(48000 * (run.media(start) + item.audio['offset']))
    if at < 0 or at + frames * (48000//fps) > item.audio['samples']:
        return None
    return at


def survey(sources, seconds=10):
    """Suggest long, complementary views with continuous game audio when available."""
    if not math.isfinite(seconds) or not .5 <= seconds <= 14400:
        raise ValueError('Choose a window of at least half a second.')
    spans = [(i, s, r) for i, s in enumerate(sources) for r in s.runs]
    points = set()
    for _, _, r in spans:
        points.update((v, seconds) for v in (r.start, r.end-seconds, (r.start+r.end-seconds)/2))
        t = np.linspace(r.start, r.end, min(12000, max(3, math.ceil((r.end-r.start)*5)+1)))
        velocity = np.diff(r.path(t), axis=0) / (t[1]-t[0])
        speed = np.linalg.norm(velocity, axis=1)
        motion = np.flatnonzero(speed > 2.)
        if len(motion):
            # Prefer the launch over a long wait. Leave a small lead-in so the first
            # motion is visible even if the longest synchronized overlap is short.
            launch = t[motion[0]] - .36
            if launch > r.start+.5:
                available = (math.floor((r.end-launch)*60)-1)/60
                if available >= .5:
                    points.add((float(launch), min(seconds, available)))
        if r.end - r.start > seconds:
            # Estimate recent changes of heading on the measured path in radians.
            moving = (speed[1:] > 3.) & (speed[:-1] > 3.)
            yaw = np.arctan2(velocity[:, 1], velocity[:, 0])
            turns = np.abs(np.diff(np.unwrap(yaw))) * moving
            peaks = []
            for j in np.argsort(-turns):
                if len(peaks) >= 8 or turns[j] < .025:
                    break
                mark = float(t[j+1])
                if all(abs(mark-other) > .6*seconds for other in peaks):
                    peaks.append(mark)
                    points.add((max(r.start, mark-seconds/2), seconds))
    choices = []
    for point, duration in sorted(points):
        start = math.ceil(max(0., point)*60) / 60
        end = start + duration
        if end > sources[0].duration:
            continue
        active = [(i, s, r, max(0., min(r.end, end)-max(r.start, start)))
                  for i, s, r in spans if r.end > start and r.start < end]
        full = [(s, r) for _, s, r, _ in active if r.start <= start and r.end >= end]
        if not full:
            continue
        sound = [s.name for s, r in full if sound_start(s, r, start, round(duration*60), 60) is not None]
        angles = {i for i, _, _, t in active if t >= min(.65, duration/2)}
        if len(angles) < 2:
            continue
        _, control = min(full, key=lambda entry: entry[1].error)
        grid = np.linspace(start, end, min(240, max(5, math.ceil(duration*6)+1)))
        distance = np.linalg.norm(np.diff(control.path(grid), axis=0), axis=1)
        moving = float(np.mean(distance > 2*(grid[1]-grid[0])))
        if distance.sum() < 2 or moving < .2:
            continue
        roles = {s.role for _, s, _, t in active if t >= min(.8, duration/2)}
        value = sum(t / duration * (1-min(.5, r.error/160)) for _, _, r, t in active)
        score = (value + .18*len(angles) + .25*len(roles) + 1.5*bool(sound) + 4*moving
                 - 2.5*(1-duration/seconds))
        choices.append((score, {'start': round(start, 6), 'end': round(end, 6), 'angles': len(angles),
                                'roles': sorted(roles), 'sound': sound, 'moving': round(moving, 3)}))
    selected = []
    for _, candidate in sorted(choices, key=lambda c: -c[0]):
        if all(abs(c['start'] - candidate['start']) >= .85*seconds for c in selected):
            selected.append(candidate)
        if len(selected) >= 10:
            break
    if not selected and seconds > .5:
        # A short recording list should offer the actual overlap even when the
        # default ten-second request is longer than every usable take.
        longest = max((min(x.end, y.end)-max(x.start, y.start)
                       for i, _, x in spans for j, _, y in spans if i < j), default=0.)
        safe = (math.floor(longest*60)-1)/60
        if .5 <= safe < seconds - 1e-6:
            return survey(sources, safe)
    return selected


def summary(sources, skipped, seconds=10):
    return {'length': sources[0].duration, 'world': next((s.world for s in sources if s.world), ''),
            'suggestions': survey(sources, seconds), 'skipped': skipped,
            'takes': [{'name': s.name, 'role': s.role, 'sound': bool(s.audio), 'warning': s.warning,
                       'runs': [{'start': round(r.start, 4), 'end': round(r.end, 4),
                                 'rate': r.rate, 'p95_ms': round(r.error, 2)} for r in s.runs]}
                      for s in sources]}


@dataclass
class View:
    source: Source
    run: Run
    first: int
    stop: int
    id: int


def _verify_path(views, start, fps):
    """Require a connected overlap graph. Movement distinguishes drives of equal length."""
    neighbors = [set() for _ in views]
    worst, moving = 0., 0
    for i, a in enumerate(views):
        for j, b in enumerate(views[:i]):
            lo, hi = max(a.first, b.first), min(a.stop, b.stop)
            if (hi - lo) / fps < .18:
                continue
            times = start + np.linspace(lo, hi-1, min(401, hi-lo)) / fps
            p, q = a.run.path(times), b.run.path(times)
            delta = np.linalg.norm(p-q, axis=1)
            distance = float(np.percentile(delta, 90))
            worst = max(worst, distance)
            if distance > .85 or float(np.median(delta)) > .4:
                raise ValueError(f'Car positions disagree between {a.source.name} and {b.source.name}. '
                                 'Use the same drive throughout.')
            moving += int(np.linalg.norm(np.ptp(p, axis=0)) > 2)
            neighbors[i].add(j)
            neighbors[j].add(i)
    reached, pending = set(), [0]
    while pending:
        i = pending.pop()
        if i not in reached:
            reached.add(i)
            pending.extend(neighbors[i] - reached)
    if len(reached) != len(views):
        raise ValueError('Angles lack common clock samples. Include a continuous master or shorten the interval.')
    if not moving:
        raise ValueError('The car stayed still during the overlaps. Include part of the drive for matching.')
    return round(worst, 4)


def match(sources, span, fps=60, sound='auto'):
    if type(fps) is not int or fps not in RATES or len(span) != 2:
        raise ValueError('Check the frame rate and replay range.')
    start, end = span
    if (any(type(x) not in (int, float) or not math.isfinite(x) for x in span)
            or not 0 <= start < end <= min(14400, sources[0].duration + .01)):
        raise ValueError('Choose an ordered range within this replay.')
    frames = round((end - start)*fps)
    if frames < math.ceil(fps*.5):
        raise ValueError('Use at least half a second.')
    stop_time = start + frames/fps
    views, beds = [], []
    for item in sources:
        # Repeated seeks sometimes include a glimpse of the same event before the real take.
        # Keep the longest reliable overlap from this recording. A second pass is a new file.
        run = max(item.runs, key=lambda r: (min(stop_time, r.end)-max(start, r.start), -r.error))
        first = max(0, math.ceil((run.start-start)*fps-1e-6))
        stop = min(frames, math.floor((run.end-start)*fps+1e-6))
        if (stop-first)/fps < .25:
            continue
        views.append(View(item, run, first, stop, len(views)+1))
        at = sound_start(item, run, start, frames, fps)
        if at is not None and sound != 'off' and sound.casefold() in ('auto', item.name.casefold()):
            priority = (item.role.lower() != 'cockpit', run.error)
            track = {**item.audio, 'first_sample': at, 'camera': views[-1].id, 'name': item.name}
            beds.append((priority, track))
    if len(views) < 2:
        raise ValueError('Include at least two takes covering the same event.')
    worst = _verify_path(views, start, fps)
    coverage = np.zeros(frames+1, dtype=int)
    for v in views:
        coverage[v.first] += 1
        coverage[v.stop] -= 1
    gaps = np.flatnonzero(np.cumsum(coverage[:-1]) == 0)
    if len(gaps):
        raise ValueError(f'No eligible view at {start+gaps[0]/fps:.3f} s. Include a master or adjust the range.')
    if sound not in ('off', 'auto') and not beds:
        raise ValueError('The named sound take needs continuous, synced 1× game audio through the entire range.')
    bed = min(beds, key=lambda entry: entry[0])[1] if beds else None
    return views, frames, bed, worst
