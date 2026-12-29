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


PROGRAM = 'contour-reel/2'
DELIVERY = (24, 25, 30, 50, 60)


def validate_program(program, shots, length):
    """Keep a saved edit portable. Selection of takes is bound to the current shot digests."""
    if not isinstance(program, dict) or set(program) != {'start', 'end', 'fps', 'pace', 'master'}:
        raise ValueError('The program needs a start, end, frame rate, pace and master shot name.')
    fps = program['fps']
    if type(fps) is not int or fps not in DELIVERY:
        raise ValueError('Select 24, 25, 30, 50 or 60 output frames per second.')
    number(program['pace'], .5, 30, 'Target shot length')
    a = number(program['start'], 0, length, 'Program in')
    b = number(program['end'], a+.5, length-.25, 'Program out')
    frames = round((b-a)*fps)
    if frames < math.ceil(fps*.5) or abs(b-a-frames/fps) > 1e-6:
        raise ValueError('Use an exact number of output frames for the program.')
    master = next((s for s in shots if s.name == program['master']), None)
    if (not master or master.rate != 1 or master.start > a-.19999 or master.end < b+.19999):
        raise ValueError('Use one named 1× master with at least 0.2 s extra at both ends, or detach the program.')
    if len(shots) < 2:
        raise ValueError('Keep at least one angle besides the master.')
    for shot in shots:
        if shot != master and shot.sound:
            raise ValueError('Record the continuous game audio on the master only.')
        if min(shot.end,b)-max(a,shot.start) < .24999:
            raise ValueError(f'{shot.name} falls outside the program. Adjust the times or detach the program.')
    return master


def cover(world, length, span, *, cameras=('trackside', 'chase', 'high', 'lead'),
          master='cockpit', rate=.4, handles=.65, sound=False, fps=60, pace=2.5, full=False, settings=None):
    """Plan contiguous sound and picture plus full or staggered alternate views."""
    length = number(length, 1, 14400, 'Replay length')
    if not isinstance(span, (tuple,list)) or len(span) != 2:
        raise ValueError('Choose both replay endpoints.')
    if type(fps) is not int or fps not in DELIVERY or type(full) is not bool:
        raise ValueError('Check output frame rate and coverage style.')
    if not isinstance(cameras, (tuple,list)) or not 1 <= len(cameras) <= 99:
        raise ValueError('Choose from 1 to 99 alternate views.')
    if master not in ('tv','cockpit','current') or any(c not in CAMERAS for c in cameras):
        raise ValueError('Select a native master and valid alternate views.')
    a = number(span[0], .2, length-.95, 'Program in')
    end = number(span[1], a+.5, length-.45, 'Program out')
    frames = round((end-a)*fps)
    if frames < math.ceil(fps*.5):
        frames += 1
    if a + frames/fps > length-.45 + 1e-7:
        frames -= 1
    b = a + frames/fps
    n = len(cameras)
    if not full and frames < n*math.ceil(fps*.5):
        raise ValueError('Give each angle at least half a second, use fewer angles or choose full coverage.')
    handles = number(handles, .2, 5, 'Extra footage per side')
    rate = number(rate, .1, 2, 'Alternate speed')
    number(pace, .5, 30, 'Target shot length')

    def take(name, camera, start, end, speed, audio=False):
        row = dict(name=name, start=max(0., round(start-handles, 7)), end=min(length-.25, round(end+handles, 7)),
                   camera=camera, rate=speed, sound=audio)
        if camera in RIGS and RIGS[camera][0] == 'rail':
            row['mark'] = round((start+end)/2, 7)
        return row
    lead = take('master-'+master, master, a, b, 1., sound)
    rows = [lead]
    for i, camera in enumerate(cameras):
        lo = a if full else a + round(frames*i/n)/fps
        hi = b if full else a + round(frames*(i+1)/n)/fps
        rows.append(take(f'{i+1:02}-{camera}', camera, lo, hi, rate))
    program = dict(start=a, end=b, fps=fps, pace=pace, master=lead['name'])
    from recording import Settings
    data = dict(format=PROGRAM, world=world, length=length, shots=rows, program=program,
                recording=asdict(settings or Settings()))
    parse(data)
    return data


def parse(data):
    fields = {'format', 'world', 'length', 'shots'}
    if not (isinstance(data, dict) and ((data.get('format') == FORMAT and set(data) == fields)
            or (data.get('format') == PROGRAM and set(data) == fields | {'program', 'recording'}))):
        raise ValueError('Expected a Studio reel with world, length and shots, or a reel with a program.')
    world_id(data['world'])
    length = number(data['length'], 1, 14400, 'Replay length')
    if not isinstance(data['shots'], list) or not 1 <= len(data['shots']) <= 100:
        raise ValueError('List between 1 and 100 shots.')
    shots = [shot(row, length) for row in data['shots']]
    if len({s.name.lower() for s in shots}) != len(shots):
        raise ValueError('Give each shot a distinct name, including on Windows.')
    if 'program' in data:
        from recording import from_plan
        from_plan(data['recording'])
        validate_program(data['program'], shots, length)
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



def turn_span(samples, length, seconds=10, rank=1):
    """Choose a separated turn by its yaw rate. Leave room for master handles at both boundaries."""
    length = number(length, 1.5, 14400, 'Replay length')
    seconds = number(seconds, .5, length-.65, 'Program duration')
    if type(rank) is not int or not 1 <= rank <= 50:
        raise ValueError('Select a turn rank between 1 and 50.')
    if not samples or any(abs(row[6]-length) > .03 for row in samples):
        raise ValueError('The clock log must come from a master with the planned replay length.')
    events = highlights(samples, gap=max(1., seconds), count=50)
    events.sort(key=lambda m: (-m['degrees_per_second'], m['time']))
    if len(events) < rank:
        raise ValueError(f'Only {len(events)} distinct turns. Choose a lower rank or enter --span.')
    event = events[rank-1]
    start = max(.2, min(event['time'] - seconds / 2, length - .45 - seconds))
    return (start, min(length-.45, start+seconds)), event
