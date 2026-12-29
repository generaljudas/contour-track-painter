"""Local, read-only VFR analysis and optional editing proxies. Never change a master file."""
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import wave

import numpy as np
from PIL import Image

from reel import highlights, sync_rows, write_new

HERE = Path(__file__).resolve().parent


def timing(rows, span=None):
    """Estimate replay = phase + media_pts * rate from a monotone run at the main playback speed."""
    if len(rows) < 3:
        return None
    a = np.array([r[:15] for r in rows])
    t = a[:, 2] / 1e6
    receipt = a[:, 0] / 1e9
    if min(np.diff(t)) < -.001 or min(np.diff(receipt)) < 0:
        raise ValueError('The video clock moved backwards. Inspect the sync log.')
    epoch = np.percentile(receipt - t, 15)
    x = receipt - epoch
    rate, replay = a[:, 7], a[:, 5]
    live = (rate >= .095) & (rate <= 2.01) & (a[:, 8] == 0)
    if np.count_nonzero(live) < 3:
        return None
    values, counts = np.unique(np.round(rate[live], 4), return_counts=True)
    scale = float(values[counts.argmax()])
    live &= abs(rate - scale) < .002
    residual = replay - scale*x
    breaks = np.flatnonzero((np.abs(np.diff(residual)) > .23) | (np.diff(x) > .7)
                             | (live[1:] != live[:-1])) + 1
    runs = [s for s in np.split(np.arange(len(rows)), breaks) if len(s)>=3 and live[s[0]]]
    if not runs:
        return None
    def score(s):
        # A seek can leave several independent fits. Prefer the run surrounding the requested event.
        covers = span is not None and replay[s[0]]-.24*scale <= span[0] and replay[s[-1]]+.24*scale >= span[1]
        return covers, len(s)
    segment = max(runs, key=score)
    if np.ptp(a[segment, 6]) > .03:
        raise ValueError('The replay length changed within the recorded interval.')
    phase = np.median(residual[segment])
    jitter = np.percentile(abs(residual[segment] - phase), 95)
    return dict(rate=scale, phase=round(float(phase), 6), p95_ms=round(float(jitter)*1000, 2),
                samples=len(segment), first=round(float(x[segment[0]]), 4),
                last=round(float(x[segment[-1]]), 4), epoch_ns=round(float(epoch)*1e9),
                length=float(a[segment[0], 6]), discontinuities=len(runs)-1, marks=highlights([rows[i] for i in segment]))


def inside(clock, seconds):
    return bool(clock and clock['first']-.24 <= seconds <= clock['last']+.24)


def identify(path):
    s = path.stat()
    return dict(bytes=s.st_size, modified_ns=str(s.st_mtime_ns))


def metrics(times, motion, dark, start, end):
    times, motion, dark = map(np.asarray, (times, motion, dark))
    if not len(times) or not (np.isfinite(times).all() and np.all(np.diff(times) > 0)):
        raise ValueError('Expected increasing presentation timestamps.')
    mask = (times >= start) & (times <= end)
    if np.count_nonzero(mask) < 2:
        raise ValueError('No playable frames within the selected interval.')
    t = times[mask]
    diffs = np.diff(t)
    # A low difference can also be intentional. Include leading and trailing holds.
    changed = motion[mask] >= .35
    changed[0] = True
    live = t[changed]
    holds = np.diff(np.r_[live, t[-1]])
    longest = np.argsort(-holds)[:6]
    gaps = [dict(at=round(float(live[i]), 4), ms=round(float(holds[i]*1000), 1))
            for i in longest if holds[i] >= .070]
    missing = [dict(at=round(float(t[i]), 4), ms=round(float(diffs[i]*1000), 1))
               for i in np.argsort(-diffs)[:40] if diffs[i] >= .01665]
    return dict(intervals=[d for d in missing if d['ms']>=50][:12], coverage=missing, frames=len(t), fps=round(float((len(t)-1)/(t[-1]-t[0])), 2),
                changes_per_second=round(float((len(live)-1)/(t[-1]-t[0])), 2),
                longest_ms=round(float(max(holds)*1000), 2), p99_ms=round(float(np.percentile(diffs, 99)*1000), 2),
                max_gap_ms=round(float(max(diffs)*1000), 2), still_frames=int((~changed).sum()),
                dark_frames=int(dark[mask].sum()), gaps=gaps)


def analyze(path, dest, audio=None, span=None):
    import av
    meta = path.parent / 'take.json'
    if not meta.is_file():
        meta = path.parent / 'request.json'
    take = json.loads(meta.read_bytes()) if meta.is_file() and path.name == 'source.mkv' else {}
    if take.get('format') != 'contour-take/1':
        take = {}
    identity = identify(path)
    sync = path.with_suffix('.sync.csv')
    clock = timing(sync_rows(sync), span) if sync.exists() else None
    warnings, times, motion, dark = [], [], [], []
    if take and not take.get('complete'):
        warnings.append('Interrupted take')
    if not clock:
        warnings.append('No reliable replay clock')
    elif clock['p95_ms'] > 50 or clock['discontinuities']:
        warnings.append('Check clock alignment')
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        stream.codec_context.thread_count = 3
        w, h = stream.codec_context.width, stream.codec_context.height
        prior = None
        for frame in container.decode(stream):
            if frame.pts is None:
                raise ValueError('Missing PTS. Remux a copy with a reliable clock.')
            stamp = float(frame.pts * frame.time_base)
            if not times:
                origin = stamp
            times.append(stamp - origin)
            plane = frame.reformat(width=192, height=108, format='gray').to_ndarray().astype(np.int16)
            motion.append(255 if prior is None else float(np.abs(plane - prior).mean()))
            dark.append(plane.mean() <= 7 and plane.std() <= 4)
            prior = plane
        if len(times) < 2:
            raise ValueError('The clip has fewer than two frames.')
        duration = times[-1] + float(np.median(np.diff(times)))
        a, b = 0., duration
        if take and clock:
            a, b = [(take['shot'][k] - clock['phase']) / clock['rate'] for k in ('start','end')]
            if a < -.05 or b > duration + .05 or abs(take['shot']['rate']-clock['rate']) > .01:
                warnings.append('Requested range incomplete')
                a,b = 0., duration
            a,b = max(0.,a), min(duration,b)
        if span is not None:
            if not clock or not 0 <= span[0] < span[1]:
                raise ValueError('Replay trim needs an ordered range and a synced take.')
            a,b = [(v - clock['phase'])/clock['rate'] for v in span]
            if a < 0 or b > duration or not inside(clock,a) or not inside(clock,b):
                raise ValueError('This replay interval is outside the reliable clock run in ' + path.name)
        if clock and not (inside(clock, a) and inside(clock, b)):
            warnings.append('Partial replay clock')
        result = metrics(times, motion, dark, a, b)
        if clock:
            for gap in result['coverage'] + result['gaps']:
                if inside(clock,gap['at']):
                    gap.update(replay=round(clock['phase'] + gap['at']*clock['rate'], 4),
                               realtime_ms=round(gap['ms'] * clock['rate'], 2))
        if result['max_gap_ms'] * (clock['rate'] if clock else 1) > 1000/30 + .01:
            warnings.append('Over two 60p frames at real time')
        if result['longest_ms'] >= 100:
            warnings.append('Check long holds')
        if result['dark_frames']:
            warnings.append('Check black frames')
        frames = np.linspace(a+.08*(b-a), b-.08*(b-a), 6)
        height = max(1, round(320*h/w))
        sheet = Image.new('RGB', (320*3, 2*height))
        for i, at in enumerate(frames):
            wanted = float(at) + origin
            container.seek(int(wanted / stream.time_base), stream=stream)
            for candidate in container.decode(stream):
                if float(candidate.pts * candidate.time_base) >= min(wanted, times[-1] + origin - .0001):
                    im = candidate.reformat(width=320, height=height, format='rgb24').to_image()
                    sheet.paste(im, ((i%3)*320, (i//3)*height))
                    break
            else:
                warnings.append('Seek unavailable')
        sheet.save(dest / 'contact.jpg', quality=91)
    with (dest / 'frames.csv').open('x', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['index', 'media_s', 'estimated_replay_s', 'luma_change', 'near_black'])
        for i, stamp in enumerate(times):
            replay = round(clock['phase'] + clock['rate']*stamp, 6) if inside(clock,stamp) else ''
            writer.writerow([i, round(stamp, 6), replay, round(motion[i], 4), int(dark[i])])
    wav = (audio / (path.stem + '.wav')) if audio else (path.parent / 'game.wav' if take else None)
    audio_info = None
    if wav and wav.is_file():
        with wave.open(str(wav), 'rb') as f:
            audio_info = dict(path=str(wav.resolve()), seconds=f.getnframes()/f.getframerate(),
                              channels=f.getnchannels(), hz=f.getframerate(), original=identify(wav))
        sound_log = wav.with_suffix('.json')
        if sound_log.is_file():
            log = json.loads(sound_log.read_bytes())
            if isinstance(log,dict) and log.get('format') == 's16le':
                if log.get('clipped_samples',0)>0:
                    warnings.append('Game audio clipped')
                if log.get('peak') == 0:
                    warnings.append('Silent game audio')
                if log.get('discontinuity_flags') or log.get('invalid_timestamps'):
                    warnings.append('Check game audio continuity')
        ready = wav.with_suffix('.ready')
        if clock and ready.is_file():
            origin_ns = json.loads(ready.read_bytes())['perf_counter_ns']
            audio_info['offset'] = round((clock['epoch_ns'] - origin_ns) / 1e9, 6)
            if abs(audio_info['offset']) > 20 or audio_info['seconds'] - audio_info['offset'] < b - .1:
                warnings.append('Check audio coverage')
                del audio_info['offset']
        else:
            warnings.append('No audio sync reference')
    elif take.get('shot', {}).get('sound'):
        warnings.append('Missing game audio')
    if identify(path) != identity:
        raise ValueError('The recording changed during review. Close the recorder before making a gallery.')
    return dict(original=identity, world=take.get('world'), name=take.get('shot', {}).get('name', path.stem), source=str(path.resolve()),
                camera=take.get('shot', {}).get('camera', ''), size=f'{w} × {h}',
                seconds=round(duration, 5), head=round(a, 5), tail=round(b, 5),
                clock=clock, audio=audio_info, warnings=warnings, **result)


def proxy_command(ffmpeg, row, dest, realtime=False, *, full=False):
    """Remap only the selected source span. Keep the full-resolution, VFR master intact."""
    a,b = row['head'],row['tail']
    rate = row['clock']['rate'] if realtime and row['clock'] else 1.
    frame_count = max(1,round((b-a)*rate*60))
    args = [str(ffmpeg), '-v', 'error', '-n', '-nostdin', '-threads', '3', '-i', row['source']]
    audio = row.get('audio') or {}
    if 'offset' in audio and rate == 1:
        offset = audio['offset'] + a
        args += ['-i', audio['path'], '-map', '0:v:0', '-map', '1:a:0',
                 '-af', f'atrim=start={max(0,offset):.7f},asetpts=PTS-STARTPTS,adelay={max(0,round(-offset*1000))}:all=1',
                 '-c:a', 'aac', '-b:a', '192k']
    else:
        args += ['-map', '0:v:0', '-an']
    size = "" if full else "scale='min(iw,1280)':-2,"
    # Anchor to the requested in point, not the first VFR timestamp after it. Use one interval
    # of lead-in for nearest-frame selection. Extend only the last real frame to the edit grid.
    filt = (f'setpts=PTS-STARTPTS,trim=start={max(0,a-.25):.7f}:end={b:.7f},setpts=(PTS-{a:.7f}/TB)*{rate:.7f},'
            + size + f'fps=60:start_time=0,tpad=stop_mode=clone:stop=-1,trim=end_frame={frame_count},format=yuv420p')
    return args + ['-t', f'{frame_count/60:.6f}', '-vf', filt, '-c:v', 'libx264', '-preset', 'veryfast',
                   '-threads', '4', '-crf', '13' if full else '18', '-movflags', '+faststart', str(dest)]


def export(index, selects, folder, ffmpeg, realtime=False):
    """Conform selected intervals against the original, locally verified review list."""
    rows = json.loads(index.read_bytes())
    data = json.loads(selects.read_bytes())
    if (not isinstance(rows,list) or data.get('format') != 'contour-selects/1'
            or len(data.get('takes',[])) != len(rows)):
        raise ValueError('Choose the index and selects from the same review.')
    jobs = []
    for i,(row,s) in enumerate(zip(rows,data['takes']),1):
        a,b = s['head'],s['tail']
        if (s['source'] != row['source'] or type(a) not in (int,float) or type(b) not in (int,float)
                or not row['head'] <= a < b <= row['tail']):
            raise ValueError('Original, order or trim mismatch at take ' + str(i))
        if s['status'] != 'pick':
            continue
        src = Path(row['source'])
        if not src.is_absolute() or not src.is_file() or src.suffix.lower() not in ('.mp4','.mkv','.mov'):
            raise ValueError('Missing original clip at take ' + str(i))
        if row.get('original',identify(src)) != identify(src):
            raise ValueError('The original recording changed at take ' + str(i))
        audio = row.get('audio') or {}
        if 'offset' in audio:
            wav = Path(audio['path'])
            if not wav.is_absolute() or not wav.is_file() or wav.suffix.lower() != '.wav':
                raise ValueError('Missing original WAV at take ' + str(i))
            if audio.get('original',identify(wav)) != identify(wav):
                raise ValueError('The original game audio changed at take ' + str(i))
        if realtime and row['clock'] and (not inside(row['clock'],a) or not inside(row['clock'],b)):
            raise ValueError('Trim the selection to the reliable replay clock at take ' + str(i))
        if not all(math.isfinite(t) for t in (a,b)):
            raise ValueError('Choose finite edit points.')
        jobs.append((row | dict(head=a,tail=b), folder / f'cut-{i:03d}.mp4'))
    if not jobs:
        raise ValueError('Select at least one take in the review.')
    folder.mkdir(parents=True)
    for row,dest in jobs:
        subprocess.run(proxy_command(ffmpeg,row,dest,realtime,full=True),check=True,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    write_new(folder / 'cuts.json', [dict(file=p.name,source=r['source'],head=r['head'],tail=r['tail'],
                                        realtime=realtime) for r,p in jobs])
    return [str(p) for _,p in jobs]


def publish(folder, rows):
    # No file names in generated HTML. Insert JSON as text, never as executable strings.
    data = json.dumps(rows, ensure_ascii=True, allow_nan=False).replace('<', r'\u003c')
    template = (HERE / 'review.html').read_text(encoding='utf8')
    (folder / 'index.html').write_text(template.replace('/*REEL_DATA*/[]', data), encoding='utf8')
    (folder / 'index.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf8')
    with (folder / 'takes.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['shot','source','head_s','out_s','playback_speed_percent','replay_rate','phase_s',
                         'audio_offset_s','fps','p99_ms','longest_hold_ms','review'])
        for row in rows:
            c, a = row['clock'] or {}, row['audio'] or {}
            safe = row['name']
            if safe.lstrip().startswith(('=', '+', '-', '@')):
                safe = "'" + safe
            writer.writerow([safe, row['source'], row['head'], row['tail'], round(100/c['rate'], 3) if c else '',
                             c.get('rate',''), c.get('phase',''), a.get('offset',''), row['fps'],row['p99_ms'],
                             row['longest_ms'], ' / '.join(row['warnings'])])


def review(sources, folder, *, audio=None, proxy=False, realtime=False, ffmpeg='ffmpeg', progress=None, span=None):
    if not sources or not all(p.is_file() and p.suffix.lower() in ('.mp4','.mkv','.mov') for p in sources):
        raise ValueError('Select one or more local MP4, MOV or MKV clips.')
    if proxy and not shutil.which(str(ffmpeg)):
        raise FileNotFoundError('Choose FFmpeg to make review copies.')
    folder.mkdir(parents=True)
    rows = []
    for i, source in enumerate(sources):
        dest = folder / f'{i+1:03d}'
        dest.mkdir()
        row = analyze(source, dest, audio, span)
        row['folder'] = dest.name
        row['speed'] = row['clock']['rate'] if realtime and row['clock'] else 1
        if proxy:
            subprocess.run(proxy_command(ffmpeg, row, dest/'preview.mp4', realtime), check=True,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            row['proxy'] = True
        rows.append(row)
        publish(folder, rows)
        if progress:
            progress(row)
    return rows
