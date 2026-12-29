"""Windows Graphics Capture of one verified ACR window. No desktop or microphone fallback."""
import csv
import json
import math
import secrets
import shutil
import subprocess
import threading
import time
from dataclasses import asdict
from pathlib import Path

from recording import QUIET, Settings, installed
from reel import safe_name, shot as read_shot, write_new
from session import connected, latest

DEFAULTS = Settings()


def take_path(root, name):
    safe_name(name)
    for i in range(1, 1000):
        path = root / f'{name}-{i:03d}'
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue
    raise FileExistsError('Choose a new take name.')


def disk(folder, extra=0):
    usage = shutil.disk_usage(folder)
    if usage.free - extra < max(2_000_000_000, usage.total * .10):
        raise OSError('Not enough space for this take and the 10% free-space reserve.')


class Progress:
    """Pair FFmpeg media time with observed replay time, for automatic alignment and error diagnosis."""
    def __init__(self, pipe, path, clock):
        self.error, self.last, self.clock = None, -1, clock
        self.changed = time.monotonic()
        self.thread = threading.Thread(target=self.run, args=(pipe, path), daemon=True)
        self.thread.start()

    def run(self, pipe, path):
        try:
            with path.open('x', encoding='ascii', newline='') as f:
                w = csv.writer(f)
                for raw in pipe:
                    if not raw.startswith(b'out_time_us=') or b'N/A' in raw:
                        continue
                    stamp, unix = time.perf_counter_ns(), time.time_ns()
                    value = int(raw.split(b'=')[1])
                    row = latest(self.clock)
                    if row is not None and value > self.last:
                        w.writerow([stamp, unix, value, *row[:13]])
                        f.flush()
                        self.last, self.changed = value, time.monotonic()
        except Exception as exc:
            self.error = exc

    def check(self):
        if self.error:
            raise self.error
        if time.monotonic() - self.changed > 4:
            raise TimeoutError('The video encoder stopped delivering frames.')


def finish(proc, signal):
    if not proc:
        return None
    if proc.poll() is None:
        try:
            signal()
        except OSError:
            pass
    try:
        return proc.wait(timeout=16)
    except subprocess.TimeoutExpired:
        # Only our own child recorder is stopped. Never terminate ACR.
        proc.terminate()
        proc.wait(timeout=5)
        raise RuntimeError('Recorder timed out. Inspect the partial take.')


def record(session, shot, folder, ffmpeg, settings=DEFAULTS, sound_exe=None, cancel=lambda: False, on_time=None):
    disk(folder, settings.estimate(shot.duration))
    if shot.sound and (not sound_exe or not Path(sound_exe).is_file()):
        raise ValueError('Choose a trusted ACR process-only recorder or disable sound for this shot.')
    session.cue(shot)
    take = take_path(folder, shot.name)
    meta = dict(format='contour-take/1', shot=asdict(shot), fingerprint=shot.digest, world=session.info['world'],
                length=session.expected, **asdict(settings), complete=False)
    write_new(take / 'request.json', meta)
    video, audio, progress = None, None, None
    output = take / 'source.mkv'
    next_disk = 0

    def monitor():
        nonlocal next_disk
        if cancel() or (folder / 'STOP').exists():
            raise InterruptedError('Capture stopped. Partial media has been kept.')
        row = session.check()
        if row and row[5]:
            raise RuntimeError('Replay paused during recording.')
        if time.monotonic() >= next_disk:
            disk(folder)
            next_disk = time.monotonic() + 1
        if audio and audio.poll() is not None:
            raise RuntimeError('Audio recorder stopped. Inspect sound.log.')
        if video and video.poll() is not None:
            raise RuntimeError('Encoder stopped. Inspect video.log.')
        if progress:
            progress.check()
        return row

    try:
        monitor()
        if shot.sound:
            # AcrSound writes its sidecars beside the executable. Give this take its own directory.
            local = take / 'AcrSound.exe'
            shutil.copyfile(sound_exe, local)
            with (take / 'sound.log').open('xb') as log:
                audio = subprocess.Popen([local, 'record', str(session.pid), 'game', str(math.ceil(shot.duration + 30))],
                                         stdout=log, stderr=subprocess.STDOUT, creationflags=QUIET)
            deadline = time.monotonic() + 12
            while not (take / 'game.ready').exists():
                monitor()
                if time.monotonic() > deadline:
                    raise TimeoutError('Game audio did not become ready.')
                time.sleep(.025)
            stamp = json.loads((take / 'game.ready').read_bytes())
            if (stamp['pid'], stamp['rate'], stamp['channels']) != (session.pid, 48000, 2):
                raise RuntimeError('Wrong audio process or format.')
        monitor()
        with (take / 'video.log').open('xb') as log:
            video = subprocess.Popen(settings.command(ffmpeg, session.hwnd, output, shot.duration),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, creationflags=QUIET)
        progress = Progress(video.stdout, take / 'source.sync.csv', session.clock)
        while progress.last < 250_000:
            monitor()
            time.sleep(.02)
        meta['roll_ns'] = time.perf_counter_ns()
        ident = session.command('roll take')
        deadline = time.monotonic() + shot.duration * 1.5 + 6
        last, moved, acknowledged = shot.start, time.monotonic(), False
        next_update = 0
        while True:
            row = monitor()
            now = time.monotonic()
            if row and row[13] == ident:
                acknowledged = True
                if row[2] < last - .05 or row[2] > last + (now - moved) * shot.rate + .35:
                    raise RuntimeError('Unexpected replay seek. Review this take.')
                if row[2] > last:
                    last, moved = row[2], now
                if on_time and now >= next_update:
                    on_time(row[2])
                    next_update = now + .5
                if row[14] == 'held' and row[2] >= shot.end - .03:
                    meta.update(out_ns=time.perf_counter_ns(), actual_end=row[2])
                    break
                if row[14] != 'rolling' or abs(row[4] - shot.rate) > .025:
                    raise RuntimeError('Playback speed changed during the shot.')
            if now > deadline or now - moved > (2.5 if acknowledged else 1.5):
                raise TimeoutError('The replay clock did not advance as planned.')
            time.sleep(.024)
        until = time.monotonic() + .38
        while time.monotonic() < until:
            monitor()
            time.sleep(.025)
    except BaseException as exc:
        meta['error'] = str(exc) or type(exc).__name__
        raise
    finally:
        try:
            if audio:
                (take / 'game.stop').touch()
            def stop_video():
                video.stdin.write(b'q\n')
                video.stdin.flush()
            try:
                meta['video_exit'] = finish(video, stop_video)
            finally:
                if audio:
                    meta['audio_exit'] = finish(audio, lambda: (take / 'game.stop').touch())
                if progress:
                    progress.thread.join(timeout=2)
                if video:
                    video.stdin.close()
                    video.stdout.close()
                if shot.sound and (take / 'AcrSound.exe').is_file() and (not audio or audio.poll() is not None):
                    (take / 'AcrSound.exe').unlink()
            if 'error' not in meta:
                if (meta['video_exit'] != 0 or meta.get('audio_exit', 0) != 0 or not output.stat().st_size
                        or progress.error or progress.thread.is_alive() or progress.last / 1e6 < shot.duration * .8):
                    raise RuntimeError('Incomplete media or clock. Keep this take for inspection and retry.')
                identities = media_files(take, shot.sound)
                if shot.sound and identities['game.wav'][0] <= 44:
                    raise RuntimeError('Empty game recording. Inspect the partial take before retrying.')
                meta.update(files=identities, complete=True, bytes=output.stat().st_size)
        finally:
            write_new(take / 'take.json', meta)
    return take


def roll(data, shots, folder, game, settings, ffmpeg, sound, report, cancel=lambda: False):
    if not shots:
        report(complete=0)
        return
    if (folder/'STOP').exists():
        raise ValueError('Move the STOP file aside after reviewing the interruption.')
    if any(s.sound for s in shots) and not (sound and Path(sound).is_file()):
        raise ValueError('Select a trusted process-only sound recorder or disable game audio.')
    disk(folder, sum(settings.estimate(s.duration) for s in shots))
    ff = installed(ffmpeg, settings.encoder)
    if settings.encoder == 'amd':
        report(probe=settings.probe(ff))
    if cancel() or (folder/'STOP').exists():
        raise InterruptedError('Recording cancelled.')
    with connected(folder,game,data['world']) as session:
        if abs(session.expected-data['length'])>.03:
            raise ValueError(f'This replay lasts {session.expected:.5f} seconds. Check the replay and plan.')
        write_new(folder / ('roll-' + secrets.token_hex(10) + '.json'),data)
        total = sum(s.duration for s in shots)
        done = 0.
        for i, shot in enumerate(shots, 1):
            if cancel() or (folder/'STOP').exists():
                raise InterruptedError('Recording cancelled.')
            def update(replay, index=i, take=shot, before=done):
                elapsed = before + min(take.duration, max(0., (replay-take.start)/take.rate))
                report(progress={'index': index, 'total': len(shots), 'shot': take.name, 'replay_s': replay,
                                 'fraction': min(1., elapsed/total), 'remaining_s': round(max(0., total-elapsed), 2)})

            report(rolling=shot.name, camera=shot.camera)
            saved = record(session, shot, folder, ff, settings, sound, cancel, update)
            update(shot.end)
            done += shot.duration
            report(saved=str(saved/'source.mkv'))
    report(complete=len(shots))


def media_files(folder, sound):
    """Bind new take receipts to local sizes and modification times without reading large originals."""
    names = ['source.mkv', 'source.sync.csv']
    if sound:
        names.extend(('game.ready', 'game.wav'))
    result = {}
    for name in names:
        p = folder / name
        if not p.is_file() or p.is_symlink():
            raise ValueError('Missing recording or sidecar.')
        stat = p.stat()
        if not stat.st_size:
            raise ValueError('Empty recording or sidecar.')
        result[name] = [stat.st_size, str(stat.st_mtime_ns)]
    return result


def candidates(folder, world, length, settings=DEFAULTS):
    """Ignore broken attempts while retaining any previous, matching complete recording."""
    for file in sorted(folder.glob('*/take.json')):
        try:
            data = json.loads(file.read_bytes())
            if (not isinstance(data, dict) or data.get('format') != 'contour-take/1'
                    or data.get('complete') is not True or data.get('world') != world
                    or not abs(data['length'] - length) <= .03
                    or data.get('height') != settings.height or data.get('profile') != settings.profile
                    or data.get('encoder', 'x264') != settings.encoder
                    or data.get('capture_fps', 120) != settings.capture_fps):
                continue
            shot = read_shot(data['shot'], length)
            if data['fingerprint'] != shot.digest:
                continue
            identities = media_files(file.parent, shot.sound)
            if (data['bytes'] != identities['source.mkv'][0] or (shot.sound and identities['game.wav'][0] <= 44)
                    or ('files' in data and data['files'] != identities)):
                continue
        except (OSError, KeyError, TypeError, ValueError, OverflowError):
            continue
        yield shot.digest, file.parent


def completed(folder, world, length, settings=DEFAULTS):
    return dict(candidates(folder, world, length, settings))
