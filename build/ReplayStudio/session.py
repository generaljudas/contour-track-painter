"""Temporary helper ownership and a bounded, post-drive replay connection."""
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import stat
import sys
import time

from reel import world_id, write_new

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'StageInspection'))
sys.path.insert(0, str(HERE.parents[1] / 'app'))
from bootstrap import game_info
from inspect_stage import running, window, check_window

HELPER = 'ContourReplayStudio'


def checked_folder(path):
    if not path.is_dir() or path.is_symlink() or path.is_junction() or path.resolve() != path:
        raise ValueError(f'Expected a real folder, not a redirect at {path}.')
    return path


def binary(game):
    folder = Path(game_info(game)['game']) / 'acr' / 'Binaries' / 'Win64'
    if not (checked_folder(folder) / 'acr.exe').is_file():
        raise ValueError('The verified Steam folder has no ACR executable.')
    return folder


def helper(game):
    mods = checked_folder(checked_folder(binary(game) / 'ue4ss') / 'Mods')
    if not (mods / 'CreatorRallySession' / 'Scripts' / 'main.lua').is_file():
        raise ValueError('A compatible Quick Drive setup is required.')
    return mods / HELPER


def payload(folder, info):
    # UE4SS on the supported Windows build opens narrow OS paths.
    path = folder.as_posix() + '/'
    if not path.isascii() or path.startswith('//') or any(ord(c) < 32 for c in path):
        raise ValueError('Choose a local capture folder with a simple ASCII path.')
    head = ('local cfg={world=' + json.dumps(world_id(info['world'])) + ',folder=' + json.dumps(path)
            + ',expires=' + str(int(info['expires'])) + ',key=' + json.dumps(info['key']) + '}\n')
    return head.encode('ascii') + (HERE / 'replay.lua').read_bytes()


def targets(folder, game):
    folder = folder.resolve()
    game = Path(game_info(game)['game'])
    if folder.is_relative_to(game):
        raise ValueError('Keep all rushes and communication files outside the game.')
    return folder, helper(game)


def prepare(folder, game, world, *, apply=False):
    folder, root = targets(folder, game)
    if folder.exists() or os.path.lexists(root):
        raise FileExistsError(f'Use a new folder and clear an existing {HELPER} installation through its owner.')
    if running():
        raise RuntimeError('Close ACR before preparing the helper.')
    info = dict(format='contour-replay-session/1', world=world_id(world), key=secrets.token_hex(16),
                expires=int(time.time()) + 5*3600)
    code = payload(folder, info)
    info['sha256'] = hashlib.sha256(code).hexdigest()
    files = (root / 'Scripts' / 'main.lua', root / 'enabled.txt')
    plan = dict(folder=str(folder), world=world, adds=list(map(str, files)), applied=False)
    if not apply:
        return plan
    folder.mkdir(parents=True)
    write_new(folder / 'session.json', info)
    if running():
        raise RuntimeError('ACR opened during preparation. No game files written.')
    root.mkdir()
    written = []
    try:
        (root / 'Scripts').mkdir()
        for path, data in zip(files, (code, b'')):
            with path.open('xb') as stream:
                stream.write(data)
            written.append(path)
        verify(folder, game)
    except BaseException:
        if not running():
            for path, data in zip(written, (code, b'')):
                if path.read_bytes() == data:
                    path.unlink()
            for p in (root / 'Scripts', root):
                if p.is_dir() and not any(p.iterdir()):
                    p.rmdir()
        raise
    return dict(plan, applied=True)


def verify(folder, game):
    folder, root = targets(folder, game)
    checked_folder(folder)
    info = json.loads((folder / 'session.json').read_bytes())
    checked_folder(root)
    scripts = checked_folder(root / 'Scripts')
    entry, enabled = scripts / 'main.lua', root / 'enabled.txt'
    if (set(root.iterdir()) != {scripts, enabled} or set(scripts.iterdir()) != {entry}
            or any(not p.is_file() or p.is_symlink() or p.stat().st_nlink != 1 or
                   getattr(p.stat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                   for p in (entry, enabled))):
        raise RuntimeError('Unexpected files or links. Leave the helper in place for manual review.')
    content = entry.read_bytes()
    if (info.get('format') != 'contour-replay-session/1' or enabled.stat().st_size
            or hashlib.sha256(content).hexdigest() != info.get('sha256')
            or content != payload(folder, info)):
        raise RuntimeError('Helper ownership check failed. Keep this folder and its original Studio source.')
    return info


def remove(folder, game):
    if running():
        raise RuntimeError('Close ACR normally before cleanup. Studio never closes your replay.')
    info = verify(folder, game)
    root = helper(game)
    if running():
        raise RuntimeError('ACR opened during cleanup.')
    (root / 'enabled.txt').unlink()
    (root / 'Scripts' / 'main.lua').unlink()
    (root / 'Scripts').rmdir()
    root.rmdir()
    return dict(removed=str(root), world=info['world'])


def publish(path, value):
    temp = path.with_name('.' + path.name + '-' + secrets.token_hex(5))
    try:
        with temp.open('x', encoding='ascii') as f:
            f.write(value + '\n')
        for attempt in range(15):
            try:
                temp.replace(path)
                return
            except PermissionError:
                if attempt == 14:
                    raise
                time.sleep(.01)
    finally:
        temp.unlink(missing_ok=True)


def latest(path):
    try:
        with path.open('rb') as f:
            f.seek(max(0, f.seek(0, 2) - 1024))
            rows = f.read().split(b'\n')[:-1]
        if not rows:
            return None
        fields = rows[-1].rstrip(b'\r').decode('ascii').split(',')
        if len(fields) != 15:
            raise RuntimeError('Unexpected replay clock format.')
        values = list(map(float, fields[:12]))
        if not all(map(math.isfinite, values)):
            raise RuntimeError('Nonfinite replay clock.')
        return (*values, *fields[12:])
    except (FileNotFoundError, PermissionError):
        return None


class Connection:
    def __init__(self, folder, game, world):
        self.folder = folder.resolve()
        info = verify(self.folder, game)
        if info['world'] != world or time.time() >= info['expires']:
            raise ValueError('Wrong world or expired session. Close ACR before replacing a helper.')
        self.info = info
        self.pid, self.hwnd = window(binary(game))
        self.beat = 0
        self.clock = self.folder / 'clock.csv'
        self.last = None
        self.changed = time.monotonic()
        self.expected = None

    def check(self):
        check_window(self.pid, self.hwnd)
        now = time.monotonic()
        if now >= self.beat:
            publish(self.folder / 'heartbeat', str(int(time.time())))
            self.beat = now + .4
        row = latest(self.clock)
        if row is not None and row[0] != self.last:
            self.last, self.changed = row[0], now
        if self.expected is not None:
            if now - self.changed > .65:
                raise RuntimeError('Lost the replay clock. Check offline playback, window and events.log.')
            if row is None:
                return None
            if abs(self.expected - row[3]) > .03 or abs(row[1] - time.time()) > 2:
                raise RuntimeError('Replay changed or the clock is stale.')
        return row

    def wait(self, identifier, state, *, at=None, timeout=5):
        deadline = time.monotonic() + timeout
        settled = None
        while time.monotonic() < deadline:
            row = self.check()
            if row and row[13:] == (identifier, state) and abs(row[1] - time.time()) <= 2:
                if at is None:
                    return row
                if abs(row[2] - at) <= .12:
                    if settled is None:
                        settled = time.monotonic()
                    if time.monotonic() - settled >= .42:
                        return row
                else:
                    settled = None
            time.sleep(.025)
        raise TimeoutError(f'No confirmation for {state}. Check the replay, camera and events.log.')

    def connect(self):
        identifier = str(time.time_ns())
        publish(self.folder / 'control', '')
        self.check()
        publish(self.folder / 'handoff', self.info['key'] + ' ' + identifier)
        row = self.wait(identifier, 'ready', timeout=8)
        self.expected = row[3]
        return row

    def command(self, body):
        identifier = str(time.time_ns())
        publish(self.folder / 'control', identifier + ' ' + body)
        return identifier

    def cue(self, shot):
        if shot.end > self.expected - .15:
            raise ValueError(f'{shot.name} runs past the end of this replay.')
        if shot.rig == 'rail':
            self.wait(self.command(f'pin rail {shot.mark:.7f}'), 'pin', at=shot.mark)
            self.wait(self.command('mark rail'), 'marked')
        identifier = str(time.time_ns())
        publish(self.folder / 'control', shot.cue(identifier))
        row = self.wait(identifier, 'cued', at=shot.start)
        if row[5]:
            raise RuntimeError('Resume playback in the ACR replay page, then retry.')
        return row

    def close(self):
        publish(self.folder / 'handoff', '')
        # No keys, window messages, launcher changes or exit requests.
        time.sleep(.18)


@contextmanager
def connected(folder, game, world):
    import msvcrt
    folder, _ = targets(folder,game)
    verify(folder,game)
    with (folder / 'operator.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        session = Connection(folder, game, world)
        try:
            session.connect()
            yield session
        finally:
            session.close()
