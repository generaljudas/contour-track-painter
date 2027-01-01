"""Wildshift trial. Only the surveyed gravel planting uses this profile."""
from collections import defaultdict

import numpy as np
from scipy.spatial import cKDTree


class Profile:
    def __init__(self, seed):
        if type(seed) is not int or not 0 <= seed <= 2147483647:
            raise ValueError('Wildshift needs a whole seed from 0 to 2147483647.')
        self.seed = seed
        rng = np.random.default_rng([seed, 8173])
        self.shift = rng.uniform(-8000., 8000., 2)
        self.frequency = rng.uniform(.73, 1.34)
        self.age = rng.uniform(-.16, .16)
        self.cover = rng.uniform(-.09, .09)
        self.scrub = rng.uniform(-.10, .10)

    def field(self, xy):
        return xy*self.frequency + self.shift

    def desert(self, xy, density, mixture):
        from habitat import noise
        q = self.field(xy)
        # Broad dry/open stretches, smaller patches within them. Retain
        # zero weights and let the original spacing and slope tests decide.
        envelope = .34*noise(q, 97., 213) + .19*noise(q, 26., 315)
        density *= np.clip(1. + self.cover + envelope, .58, 1.36)[:, None]
        density *= mixture


def validate_history(history):
    if not isinstance(history, (list, tuple)) or len(history) > 20:
        raise ValueError('Supply up to 20 Wildshift sequences.')
    for sequence in history:
        if not isinstance(sequence, str) or len(sequence) > 8192 or set(sequence)-set('012345678'):
            raise ValueError('Invalid Wildshift sequence.')


def inspect_route(track, rows, seed, history=()):
    """Sample a forward fan every 25 m. A proxy for review, without visibility or occlusion."""
    validate_history(history)
    station = np.asarray(track.station)
    points = np.asarray(track.points)[:, :2]
    s = np.arange(station[0], station[-1]-8., 25.)

    def path(offset):
        return np.column_stack([np.interp(s+offset, station, axis) for axis in points.T])

    eye = path(0)
    direction = path(8)-eye
    direction /= np.maximum(1.e-6, np.linalg.norm(direction, axis=1))[:, None]
    plants = [p for p in rows if '/Foliage/' in p['asset']]
    xy = np.array([(p['x'], p['y']) for p in plants]).reshape(-1, 2)
    weight = np.array([p['scale']*(1. if '/Trees/' in p['asset'] else .009) for p in plants])
    tree = cKDTree(xy)
    views = []
    for origin, forward in zip(eye, direction):
        ids = np.asarray(tree.query_ball_point(origin, 55.), dtype=int)
        v = xy[ids]-origin
        along = v @ forward
        across = v @ [-forward[1], forward[0]]
        inside = (along > 3.) & (abs(across) < along*1.25)
        mass = weight[ids]*inside*(1.-along/65.)
        views.append((mass[across < 0].sum(), mass[across >= 0].sum()))
    # Compare relative openings, including very dense stands. A minimum
    # contrast keeps isolated grass tufts from dominating sparse terrain.
    views = np.asarray(views).reshape(-1, 2)
    centre = max(3., float(np.median(views))) if len(views) else 3.
    spread = max(1., .10*centre)
    bands = np.searchsorted([centre-spread, centre+spread], views)
    sequence = ''.join(map(str, bands[:, 0]+3*bands[:, 1]))
    # Ignore uniform runs. Match six successive views, including both banks.
    def passages(seq):
        for i in range(len(seq)-5):
            part = seq[i:i+6]
            if len(set(part)) >= 3:
                yield i, part

    known = {part for previous in history for _, part in passages(previous)}
    matches = []
    seen = {}
    for i, part in passages(sequence):
        if part in known or i-seen.setdefault(part, i) >= 6:
            matches.append(float(s[i]))

    # Compare recurring three-view cues with the subsequent heading change.
    # Never feed the bend back into planting or show its direction to a driver.
    future = path(100)-path(40)
    turn = np.arctan2(direction[:, 0]*future[:, 1]-direction[:, 1]*future[:, 0],
                      (direction*future).sum(axis=1))
    cues = defaultdict(list)
    for i in range(2, len(s)):
        cue = sequence[i-2:i+1]
        if len(set(cue)) < 2 or s[i]+100 > station[-1]:
            continue
        if not cues[cue] or i-cues[cue][-1][0] >= 6:
            cues[cue].append((i, int(np.sign(turn[i])) if abs(turn[i]) >= .35 else 0))
    flags = [float(s[i]) for group in cues.values()
             if len(group) >= 3 and group[0][1] and len({sign for _, sign in group}) == 1
             for i, _ in group]
    return dict(seed=seed, sequence=sequence, compared=len(history),
                repeats_m=matches, cues_m=sorted(flags))
