"""Frame selection shared by the multicamera monitors and the full-quality conform."""
import csv
import subprocess
import tempfile
import wave
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from media import identify
from multicam import MOVIES
from recording import SIGNAL
from reel import write_new


def original(record, audio=False):
    """Never pass project-provided media names to a shell or FFmpeg's URL parser."""
    p = Path(record['path'])
    if (not p.is_absolute() or p.suffix.lower() not in ({'.wav'} if audio else MOVIES)
            or not p.is_file() or identify(p) != record['original']):
        raise ValueError('Missing or changed original. Rebuild this camera project from the correct recording.')
    return p


def stamp(frame):
    if frame.pts is None:
        raise ValueError('A source frame has no presentation timestamp.')
    return float(frame.pts * frame.time_base)


def sample(path, targets):
    """Decode one interval only. Keep the closest real frame on each side of the edit grid."""
    import av
    with av.open(str(path), options={'protocol_whitelist': 'file'}) as container:
        video = container.streams.video[0]
        video.codec_context.thread_count = 3
        first = next(container.decode(video), None)
        if first is None:
            raise ValueError(f'Empty original {path.name}')
        origin = stamp(first)
        lo = float(targets[0])
        if lo > .6:
            container.seek(int((origin + lo - .45) / video.time_base), stream=video, backward=True)
            it = container.decode(video)
            prior = next(it, None)
            if prior is None or stamp(prior) > origin + lo + .001:
                raise ValueError(f'Cannot seek to the requested clock in {path.name}')
        else:
            container.seek(first.pts, stream=video)
            it = container.decode(video)
            prior = next(it)
        upcoming = next(it, None)
        for request in targets:
            wanted = origin + float(request)
            while upcoming is not None and stamp(upcoming) <= wanted:
                if upcoming.pts <= prior.pts:
                    raise ValueError('Non-increasing frame clock in ' + path.name)
                prior, upcoming = upcoming, next(it, None)
            best = prior
            if upcoming is not None and stamp(upcoming)-wanted < wanted-stamp(prior):
                best = upcoming
            if upcoming is None and wanted-stamp(prior) > .055:
                raise ValueError(f'Clock coverage extends past the picture in {path.name}')
            yield best, stamp(best)-origin


def image420(frame, size):
    """Fit the entire source. Preserve proportions, including an ultrawide game window."""
    w, h = size
    scale = min(w/frame.width, h/frame.height)
    sw = min(w, max(2, round(frame.width * scale / 2) * 2))
    sh = min(h, max(2, round(frame.height * scale / 2) * 2))
    data = frame.reformat(width=sw, height=sh, format='yuv420p').to_ndarray()
    if sw == w and sh == h:
        return data
    # Planes in a packed 4:2:0 array use half width and height for chroma.
    result = np.full((h+h//2, w), 128, dtype=np.uint8)
    result[:h] = 16
    x, y = ((w-sw)//4)*2, ((h-sh)//4)*2
    result[y:y+sh, x:x+sw] = data[:sh]
    result[h:].reshape(2, h//2, w//2)[:, y//2:(y+sh)//2, x//2:(x+sw)//2] = data[sh:].reshape(2, sh//2, sw//2)
    return result


@contextmanager
def encoder(ffmpeg, dest, size, fps, *, audio=None, quality='monitor'):
    """Write a new file. Consume only our raw frame pipe and the verified local PCM track."""
    w, h = size
    options = ['-an']
    if audio:
        options = ['-i', str(audio.resolve()), '-map', '0:v:0', '-map', '1:a:0',
                   '-c:a', 'pcm_s16le' if quality == 'prores' else 'aac']
        if quality != 'prores':
            options += ['-b:a', '256k']
    if quality == 'prores':
        video = ['-c:v', 'prores_ks', '-profile:v', '3', '-pix_fmt', 'yuv422p10le']
    else:
        crf = {'monitor': 19, 'draft': 20, 'master': 14}[quality]
        video = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', str(crf),
                 '-preset', 'veryfast' if quality != 'master' else 'fast', '-g', str(max(8, fps//2)),
                 '-movflags', '+faststart']
    cmd = [str(ffmpeg), '-v', 'error', '-n', '-nostdin', '-f', 'rawvideo', '-pixel_format', 'yuv420p',
           '-video_size', f'{w}x{h}', '-framerate', str(fps), '-i', 'pipe:0', *options, '-vf', SIGNAL, *video,
           '-threads', '4', '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709',
           '-color_range', 'tv', str(dest.resolve())]
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            try:
                yield proc.stdin
                proc.stdin.close()
            except BrokenPipeError:
                pass
            if proc.wait(timeout=90):
                log.seek(0)
                raise RuntimeError('Encoder failed. ' + log.read().decode('utf8', 'replace')[-512:])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if not proc.stdin.closed:
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass


def check_movie(path, count, size, fps, sound=False):
    """Verify output cadence, decoded picture count, dimensions and audio duration."""
    import av
    with av.open(str(path)) as c:
        s = c.streams.video[0]
        if (s.codec_context.width, s.codec_context.height) != tuple(size) or bool(c.streams.audio) != sound:
            raise ValueError('Output dimensions or sound stream differ.')
        if sound:
            a = c.streams.audio[0]
            if (a.codec_context.sample_rate != 48000 or a.codec_context.channels != 2 or a.duration is None
                    or abs(float(a.duration*a.time_base) - count/fps) > .002):
                raise ValueError('Output audio timing or format changed.')
        actual = 0
        s.codec_context.thread_count = 3
        for frame in c.decode(s):
            if abs(stamp(frame)-actual/fps) > .0002:
                raise ValueError('Uneven output timestamps.')
            actual += 1
        if actual != count:
            raise ValueError(f'Encoded {actual} frames, expected {count}.')


def write_audio(bed, frames, fps, dest):
    source = original(bed, audio=True)
    at, count = bed['first_sample'], frames * (48000//fps)
    if type(at) is not int or at < 0:
        raise ValueError('Invalid audio start.')
    peak = 0
    with wave.open(str(source), 'rb') as wav, dest.open('xb') as raw, wave.open(raw, 'wb') as out:
        if ((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (2, 2, 48000)
                or at + count > wav.getnframes()):
            raise ValueError('The process WAV cannot cover the complete edit.')
        out.setparams((2, 2, 48000, count, 'NONE', 'not compressed'))
        wav.setpos(at)
        for i in range(0, count, 48000):
            n = min(count-i, 48000)
            block = wav.readframes(n)
            if len(block) != n*4:
                raise ValueError('Truncated game audio.')
            peak = max(peak, int(np.abs(np.frombuffer(block, '<i2').astype(np.int32)).max()))
            out.writeframesraw(block)
    original(bed, audio=True)
    return peak


def targets(row, start, fps, low, high):
    return (start + np.arange(low, high, dtype=np.float64)/fps - row['phase']) / row['rate']


def describe(view):
    s, run = view.source, view.run
    return {'id': view.id, 'name': s.name, 'role': s.role, 'world': s.world, 'path': str(s.path),
            'original': s.identity, 'clock': s.sync, 'phase': run.phase, 'rate': run.rate,
            'p95_ms': round(run.error, 2), 'first': view.first, 'stop': view.stop}


def inspect_angle(row, root, start, fps, ffmpeg, monitor=True):
    """Score real frame gaps, holds, near-black frames and timing uncertainty on the output grid."""
    from contextlib import nullcontext
    source = original(row)
    folder = root / f"camera-{row['id']:03d}"
    folder.mkdir()
    clip = folder / 'monitor.mp4'
    size = (640, 360)
    low, high = row['first'], row['stop']
    desired = targets(row, start, fps, low, high)
    points, costs, prior, frozen = [], [], None, 0
    score = CounterStats()
    out = encoder(ffmpeg, clip, size, fps) if monitor else nullcontext()
    with out as pipe, (folder / 'frames.csv').open('x', encoding='utf8', newline='') as f:
        log = csv.writer(f)
        log.writerow(['frame', 'replay_s', 'source_pts', 'source_s', 'miss_ms', 'luma_delta', 'near_black'])
        for i, (frame, stamp_s) in enumerate(sample(source, desired)):
            if i == 0:
                row['width'], row['height'] = frame.width, frame.height
            if (frame.width, frame.height) != (row['width'], row['height']):
                raise ValueError('Changing video size in ' + source.name)
            data = image420(frame, size)
            if pipe:
                pipe.write(memoryview(data))
            gray = data[:size[1]:5, ::5].astype(np.int16)
            d = 255. if prior is None else float(np.abs(gray-prior).mean())
            dark = gray.mean() < 23 and gray.std() < 5
            miss = (stamp_s-desired[i])*row['rate']
            frozen = frozen+1 if d < .36 else 0
            penalty = 35.*dark + min(20., max(0., abs(miss)*fps-.55)*4) + min(7., max(0., frozen-1)*.8)
            score.add(miss, dark, frozen, penalty)
            log.writerow([low+i, round(start+(low+i)/fps, 7), frame.pts, round(stamp_s, 7),
                          round(float(miss)*1000, 3), round(d, 3), int(dark)])
            points.append(frame.pts)
            prior = gray
            costs.append(penalty)
    if monitor:
        check_movie(clip, high-low, size, fps)
    original(row)
    if identify(source.with_suffix('.sync.csv')) != row['clock']:
        raise ValueError('Clock changed while processing ' + row['name'])
    if len(points) != high-low:
        raise ValueError('Incomplete frame map')
    write_new(folder / 'pts.json', points)
    row.update(score.summary())
    return np.asarray(costs, dtype=float)


class CounterStats:
    def __init__(self):
        self.dark = self.hold = 0
        self.miss = 0.
        self.ranges = []

    def add(self, miss, dark, frozen, penalty):
        self.miss = max(self.miss, abs(float(miss)))
        self.dark += int(dark)
        self.hold = max(self.hold, frozen)
        self.ranges.append(float(penalty))

    def summary(self):
        return {'near_black': self.dark, 'longest_hold': self.hold, 'worst_ms': round(self.miss*1000, 2),
                'flags': [[int(a), int(b)] for a, b in np.flatnonzero(
                    np.diff(np.r_[False, np.asarray(self.ranges) >= 3.0, False])).reshape(-1, 2)]}
