"""Portable, validated replay shot lists. Times are seconds on the ACR replay clock."""
from dataclasses import asdict, dataclass
import csv
import hashlib
import json
import math
from pathlib import Path
import re

FORMAT = 'contour-reel/1'
# Each end of a move is (forward, right, height) in metres, horizontal FOV and roll in degrees.
# The horizontal basis follows the car. A rail freezes that basis at the subject's mark.
RIGS = {
    'chase': ('follow', (-6, 1.4, 2.1, 62, 0), (-4.7, -1.5, 1.35, 69, 0)),
    'lead': ('follow', (7, -1.8, 1, 55, -1), (5.2, 1, 1.6, 66, 0)),
    'sweep': ('follow', (-3.6, 5.2, 2, 57, 0), (3.6, 5.2, .95, 59, 0)),
    'high': ('follow', (-9, -7, 12, 65, 0), (-5, -3, 7, 63, 0)),
    'trackside': ('rail', (0, 5.5, 1.7, 60, 0), (0, 5.5, 1.7, 60, 0)),
    'crane': ('rail', (-1, -8, 2.2, 60, 0), (4, -9, 9, 69, 0)),
}
CAMERAS = ('current', 'tv', 'cockpit', *RIGS)
NATIVE = {'current': 'keep', 'tv': 'tv', 'cockpit': 'cockpit'}


def number(v, low, high, label):
    if type(v) not in (float, int) or not low <= v <= high:
        raise ValueError(f'{label} must be a number from {low:g} to {high:g}.')
    return float(v)


def world_id(name):
    if not isinstance(name, str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{1,95}', name):
        raise ValueError('Use the exact Free Practice world ID, without a path or variant suffix.')
    return name


def safe_name(name):
    if (not isinstance(name, str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,47}', name)
            or re.fullmatch('con|prn|aux|nul|com[0-9]|lpt[0-9]', name, re.I)):
        raise ValueError('Name each shot with 1–48 letters, numbers, dashes or underscores. Start with a letter or number.')
    return name


def vector(row):
    limits = ((-30, 30), (-30, 30), (.15, 40), (15, 110), (-30, 30))
    if not isinstance(row, (list, tuple)) or len(row) != len(limits):
        raise ValueError('A pose needs forward, right, height, horizontal FOV and roll.')
    v = tuple(number(a, *b, 'Pose value') for a, b in zip(row, limits))
    if math.dist(v[:3], (0, 0, .75)) < 1.5:
        raise ValueError('Keep the lens at least 1.5 m from the aim point.')
    return v


@dataclass(frozen=True)
class Shot:
    name: str
    start: float
    end: float
    camera: str
    rate: float
    sound: bool
    mark: float
    poses: tuple = ()

    @property
    def duration(self):
        return (self.end - self.start) / self.rate

    @property
    def rig(self):
        return RIGS[self.camera][0] if self.camera in RIGS else NATIVE[self.camera]

    @property
    def digest(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()

    def cue(self, token):
        values = [self.start, self.end, self.rate, *(x for pose in self.poses for x in pose)]
        return ' '.join([token, 'cue', self.rig, *(f'{x:.7f}' for x in values)])


def shot(row, length):
    if not isinstance(row, dict) or set(row) - set(Shot.__annotations__):
        raise ValueError('Unknown shot field. Check name, start, end, camera, rate, sound, mark and poses.')
    name = safe_name(row.get('name'))
    start = number(row.get('start'), 0, length, 'In point')
    end = number(row.get('end'), start + .25, length - .25, 'Out point')
    camera = row.get('camera', 'current')
    if camera not in CAMERAS:
        raise ValueError('Choose a camera from ' + ', '.join(CAMERAS))
    rate = number(row.get('rate', 1), .1, 2, 'Playback speed')
    if (end - start) / rate > 1800:
        raise ValueError('Split this take into recordings of at most 30 minutes.')
    sound = row.get('sound', False)
    if type(sound) is not bool:
        raise ValueError('Use true or false for sound.')
    mark = number(row.get('mark', (start + end) / 2), start, end, 'Camera mark')
    poses = row.get('poses', [])
    if not isinstance(poses, (tuple, list)):
        raise ValueError('Use a pair of camera poses.')
    if camera not in RIGS:
        if poses or 'mark' in row and mark != (start + end) / 2:
            raise ValueError('Native cameras use the game framing.')
        return Shot(name, start, end, camera, rate, sound, mark)
    kind, a, b = RIGS[camera]
    if poses:
        if len(poses) != 2:
            raise ValueError('Use two poses for each camera move.')
        a, b = poses
    a, b = vector(a), vector(b)
    # Check the closest point on the entire segment, including custom reversed moves.
    delta = tuple(y - x for x, y in zip(a[:3], b[:3]))
    origin = (a[0], a[1], a[2] - .75)
    k = max(0, min(1, -sum(u*v for u, v in zip(delta, origin)) / max(1e-12, sum(u*u for u in delta))))
    if math.hypot(*(v + k*u for u, v in zip(delta, origin))) < 1.5:
        raise ValueError('The move crosses the subject. Move both ends to one side.')
    if kind == 'rail' and (a[1] * b[1] <= 0 or min(abs(a[1]), abs(b[1])) < 3.5):
        raise ValueError('Keep both rail endpoints at least 3.5 m to one side of the mark.')
    return Shot(name, start, end, camera, rate, sound, mark, (a, b))


def parse(data):
    if not isinstance(data, dict) or set(data) != {'format', 'world', 'length', 'shots'} or data['format'] != FORMAT:
        raise ValueError(f'Expected {FORMAT} with world, length and shots.')
    world_id(data['world'])
    length = number(data['length'], 1, 14400, 'Replay length')
    if not isinstance(data['shots'], list) or not 1 <= len(data['shots']) <= 100:
        raise ValueError('List between 1 and 100 shots.')
    shots = [shot(row, length) for row in data['shots']]
    if len({s.name.lower() for s in shots}) != len(shots):
        raise ValueError('Give each shot a distinct name, including on Windows.')
    return shots


def write_new(path, data):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write('\n')


def plan(world, length, marks, seconds=4, cameras=('tv', 'chase', 'trackside'), rate=.5):
    length = number(length, 1, 14400, 'Replay length')
    seconds = number(seconds, .5, length - .25, 'Shot length')
    if not marks:
        marks = [length / 2]
    rows = []
    for i, m in enumerate(marks, 1):
        m = number(m, 0, length - .25, 'Mark')
        a = max(0, min(m - seconds / 2, length - seconds - .25))
        for camera in cameras:
            row = dict(name=f'{i:02}-{camera}', start=round(a, 5), end=min(length - .25, round(a + seconds, 5)),
                       rate=rate, camera=camera)
            if camera in RIGS:
                row['mark'] = max(row['start'], min(row['end'], m))
            rows.append(row)
    data = dict(format=FORMAT, world=world, length=length, shots=rows)
    parse(data)
    return data


def sync_rows(path):
    """Read 16-column clock logs from Studio and earlier take folders."""
    records = []
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        for row in csv.reader(f):
            if not row or row[0] == 'qpc_ns':
                continue
            if len(row) != 16:
                raise ValueError(f'{path.name} contains an incomplete clock row.')
            values = [float(s) for s in row[:15]]
            if not all(map(math.isfinite, values)) or values[2] < 0:
                raise ValueError('Invalid media or game clock.')
            records.append((*values, row[-1]))
    return records


def highlights(samples, count=5, gap=7):
    """Find separated yaw changes in a continuous master. Reject seeks and paused/repeated times."""
    if not samples:
        raise ValueError('A synced replay master is required.')
    candidates = []
    j = 0
    for i, row in enumerate(samples):
        while j < i and row[5] - samples[j][5] > 1.3:
            j += 1
        if i and (row[5] < samples[i-1][5] - .04 or row[5] - samples[i-1][5] > .75):
            j = i
        dt = row[5] - samples[j][5]
        if dt < .85 or row[8] or samples[j][8]:
            continue
        angle = abs(math.remainder(row[13] - samples[j][13], 360))
        if angle > 8 and math.dist(row[9:12], samples[j][9:12]) > 400:
            candidates.append((angle / dt, (row[5] + samples[j][5]) / 2))
    picked = []
    for score, mark in sorted(candidates, reverse=True):
        if all(abs(mark - p['time']) >= gap for p in picked):
            picked.append(dict(time=round(mark, 3), degrees_per_second=round(score, 1)))
            if len(picked) == count:
                break
    return sorted(picked, key=lambda p: p['time'])
