"""Fit continuous, collidable metal rails on exposed paved forest verges."""
import hashlib
import json
import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from ground_sampling import sample_heights
from tape_planner import bank_profile


ASSET = '/Game/Props/Guardrails/MetalGuardrailA/SM_MetalGuardrailASimple'
MATERIAL = '/Game/Data/Gameplay/PhysicalMaterials/PM_WallMetalGuardrail'
SETBACK = .60
POST = .24
WIDTH = .277
HEIGHT = .734


def _spans(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def _banks(track):
    # Keep clear of both timing gates, the flying-finish warning and runout.
    end = track.station[-1] - track.road.get('authored_runout_m', 120.) - 125.
    if end < 170.:
        return
    stations, relief = bank_profile(track, 140., end)
    for side, drop in zip((-1, 1), relief.T):
        sites = []
        for lo, hi in _spans(drop >= 1.1):
            if stations[hi-1] - stations[lo] < 16.:
                continue
            a, b = stations[lo]-6., stations[hi-1]+6.
            if sites and a - sites[-1][1] < 12.:
                sites[-1][1] = b
            else:
                sites.append([a, b])
        for start, stop in sites:
            yield side, start, stop, stations, drop


def _exposed(valid, drop, outside):
    """Choose continuous runs from the modules that can actually stand here.

    Survey-wide relief alone can put an orphaned beam on the inside of a
    switchback. Require an exposed outside turn or a deeper fall along a
    straight. Keep up to two sound panels of approach and exit beyond it.
    """
    exposed = ((drop >= 1.55) & (outside >= 10.)) | ((drop >= 2.35) & (outside >= -7.))
    # Never wrap a terminal round the inside of the next turn or uphill.
    for start, end in _spans(valid & (drop > .55) & (outside > -20.)):
        spans = []
        for a, b in _spans(exposed[start:end]):
            if b-a < 4:
                continue
            lo, hi = max(start, start+a-2), min(end, start+b+2)
            if spans and lo <= spans[-1][1]:
                spans[-1][1] = hi
            else:
                spans.append([lo, hi])
        for lo, hi in spans:
            mask = exposed[lo:hi]
            bend = outside[lo:hi][mask]
            # Reserve the shortest possible run for a sustained tight bend.
            if hi-lo < 7 and (hi-lo < 5 or np.count_nonzero(bend >= 35.) < 4):
                continue
            score = np.sum(np.minimum(drop[lo:hi][mask], 6.) + np.clip(bend, 0., 60.)/20.)
            yield lo, hi, score


def _offset(track, s, side, distance):
    centre = np.stack([np.interp(s, track.station, col) for col in track.points[:, :2].T], axis=1)
    normal = np.stack([np.interp(s, track.station, col)
                       for col in np.asarray(track.road['road_right']).T], axis=1)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    width = np.interp(s, track.station, track.width)
    return centre + (side*(width/2 + distance))[:, None]*normal, normal


def _pieces(track, side, start, stop):
    # Sample the actual post line before dividing the 3D arc into 4 m modules.
    # The mesh's +Y is its traffic face, so walk right-hand runs backwards.
    s = np.linspace(start, stop, int(np.ceil(stop-start)) + 1)[::-side]
    xy, normal = _offset(track, s, side, SETBACK)
    z = sample_heights(track.ground, xy + side*POST*normal) - .04
    for lo, hi in _spans(np.isfinite(z)):
        line = np.column_stack((xy[lo:hi], z[lo:hi]))
        arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        count = round(arc[-1]/4.)
        if count < 5:
            continue
        knots = np.linspace(0., arc[-1], count+1)
        points = np.stack([np.interp(knots, arc, col) for col in line.T], axis=1)
        yield np.interp(knots, arc, s[lo:hi]), points


def _clearance(track, a, b):
    """Bound clearance to every nearby road segment, including other legs of a hairpin."""
    road = track.points[:, :2]
    d = np.diff(road, axis=0)
    half = np.maximum(track.width[:-1], track.width[1:])/2.
    radius = np.linalg.norm(d, axis=1).max()/2 + half.max() + 4.
    neighbours = track.index.query_ball_point((a+b)[:, :2]/2, radius)
    runs = np.repeat(np.arange(len(a)), [len(row) for row in neighbours])
    ids = np.clip(np.concatenate(neighbours).astype(int), 0, len(d)-1)
    # Include segments either side of each vertex. Cover the full terminal
    # tips, pitch at the upper beam, and shifts of the posts behind the face.
    runs = np.tile(runs, 2)
    ids = np.r_[ids, np.maximum(0, ids-1)]
    probes = a[:, None, :2] + (b-a)[:, None, :2] * np.linspace(-.2, 1.2, 29)[None, :, None]
    rel = probes[runs] - road[ids, None]
    direction = d[ids, None]
    t = np.sum(rel*direction, axis=2) / np.maximum(1e-12, np.sum(direction**2, axis=2))
    dist = np.linalg.norm(rel-t.clip(0., 1.)[:, :, None]*direction, axis=2).min(axis=1)
    gap = np.full(len(a), np.inf)
    np.minimum.at(gap, runs, dist-half[ids])
    # Half a probe interval and half the width of a maximum-scale module.
    return gap - .12 - .16


def _fit(track, side, s, points):
    a, b = points[:-1], points[1:]
    length = np.linalg.norm(b-a, axis=1)
    x = (b-a)/np.maximum(1e-8, length[:, None])
    y = np.column_stack((-x[:, 1], x[:, 0], np.zeros(len(a))))
    y /= np.maximum(1e-8, np.linalg.norm(y, axis=1)[:, None])
    up = np.cross(x, y)
    scale = length/4.
    _, normal = _offset(track, (s[:-1]+s[1:])/2, side, SETBACK)
    inward = np.sum(y[:, :2]*normal, axis=1)*(-side)
    centre_shift = .5*WIDTH*y*scale[:, None]
    gap = _clearance(track, a-centre_shift, b-centre_shift)
    # Verify support under actual post positions and between them.
    feet = (a-POST*y*scale[:, None])[:, None] + (b-a)[:, None]*np.linspace(0., 1., 7)[None, :, None]
    seat = feet[:, :, 2] - sample_heights(track.ground, feet[:, :, :2].reshape(-1, 2)).reshape(len(a), -1)
    # A steep shoulder can put even a well-seated beam below wheel height.
    # Compare the full span and both potential terminals with the cambered edge.
    edge_index = 0 if side == -1 else -1
    edge = np.asarray(track.road['driving_mesh']['vertices']).reshape(len(track.station), -1, 3)
    t = np.linspace(-.15, 1.15, 11)
    edge_z = np.interp(s[:-1, None]+np.diff(s)[:, None]*t, track.station, edge[:, edge_index, 2])
    base = a[:, 2, None] + (b-a)[:, 2, None]*t - edge_z
    top = base + (HEIGHT*scale*up[:, 2])[:, None]
    valid = ((scale >= .9) & (scale <= 1.1) & (abs(x[:, 2]) < .22) & (inward > .95)
             & (top.min(axis=1) >= .42) & (base.max(axis=1) <= .18)
             & (gap >= .32) & (seat.max(axis=1) < .08) & (seat.min(axis=1) > -.19))
    # End the run before an abrupt kink could open a joint or cross its neighbour.
    valid[1:] &= np.sum(x[1:]*x[:-1], axis=1) > math.cos(math.radians(13.))
    return valid, gap, scale, np.stack((x, y, up), axis=1)


def _fixture(index, suffix, point, axes, scale, station, offset):
    x, y, up = axes
    yaw = math.atan2(x[1], x[0])
    placement = dict(id=f'course-guardrail-{index}', asset=ASSET+suffix, x=float(point[0]),
                     y=float(point[1]), angle=yaw, scale=scale, radius=1.)
    item = dict(placement=placement, position=point.tolist(), axes=axes.tolist(),
                station_m=float(station), right_m=float(offset))
    # Fixed wall collision, in the same frame and scale as the visible module.
    # Cover the turned-back tips and overlap the joints by a few centimetres.
    back = .5 if suffix == 'Begin' else .04
    ahead = .5 if suffix == 'End' else .04
    centre = point + scale*((2.+(ahead-back)/2)*x - .5*WIDTH*y + .5*HEIGHT*up)
    box = [*centre.tolist(), math.degrees(math.asin(x[2])), math.degrees(yaw), 0.,
           (4.+back+ahead)*scale, WIDTH*scale, HEIGHT*scale]
    return item, box


@dataclass
class _Run:
    side: int
    start: float
    stop: float
    score: float
    clearance: float
    stations: np.ndarray
    points: np.ndarray
    axes: np.ndarray
    scales: np.ndarray


def _runs(track):
    right = np.asarray(track.road['road_right'])
    heading = np.unwrap(np.arctan2(right[:, 1], right[:, 0]))
    candidates = []
    for side, start, stop, stations, drop in _banks(track):
        for s, points in _pieces(track, side, start, stop):
            valid, gap, scales, axes = _fit(track, side, s, points)
            mid = .5*(s[:-1]+s[1:])
            # Use the driving direction even on reverse-assembled right runs.
            change = np.interp(mid+12., track.station, heading) - np.interp(mid-12., track.station, heading)
            for lo, hi, score in _exposed(valid, np.interp(mid, stations, drop), -side*np.degrees(change)):
                a, b = sorted((float(s[lo]), float(s[hi])))
                candidates.append(_Run(side, a, b, score, float(gap[lo:hi].min()),
                                       s[lo:hi], points[lo:hi], axes[lo:hi], scales[lo:hi]))

    # Never bridge a failed support or a tight joint to manufacture a longer
    # run. If two pairs of terminals would be close, keep the stronger site.
    chosen = []
    for run in sorted(candidates, key=lambda c: -c.score):
        if not any(run.side == other.side and run.start < other.stop+24. and run.stop > other.start-24.
                   for other in chosen):
            chosen.append(run)
    return sorted(chosen, key=lambda c: (c.side, c.start))


def plan(track):
    if track.road['surface'] != 'asphalt':
        raise ValueError('Forest guardrails require a paved survey.')
    fixtures, boxes, reservations, gaps = [], [], [], []
    for run in _runs(track):
        reservations.append([run.side, run.start-1., run.stop+1.])
        gaps.append(run.clearance)
        for i, station in enumerate(run.stations):
            suffix = 'Begin' if not i else 'End' if i == len(run.stations)-1 else 'Center'
            offset = run.side*(np.interp(station, track.station, track.width)/2 + SETBACK)
            item, box = _fixture(len(fixtures), suffix, run.points[i], run.axes[i],
                                 float(run.scales[i]), station, offset)
            fixtures.append(item)
            boxes.append(box)
    result = dict(version=1, fixtures=fixtures, boxes=boxes, reservations=reservations)
    raw = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False)
    result['digest'] = hashlib.sha256(raw.encode()).hexdigest()
    result['audit'] = dict(runs=len(reservations), modules=len(fixtures), material=MATERIAL,
                           length_m=round(sum(f['placement']['scale']*4 for f in fixtures), 2),
                           minimum_clearance_m=round(min(gaps), 3) if gaps else None, digest=result['digest'])
    return result


def rail_index(plan):
    """Return a spatial index of complete beams for dressing and camera checks."""
    if not plan['boxes']:
        return None
    # Probe both terminals and the full beam. A 30 cm margin covers the
    # half-width of the box plus half a step between samples.
    b = np.asarray(plan['boxes'])
    yaw = np.radians(b[:, 4])
    axis = np.column_stack((np.cos(yaw), np.sin(yaw)))
    samples = b[:, None, :2] + (b[:, 6, None]*axis)[:, None]*np.linspace(-.5, .5, 23)[None, :, None]
    return cKDTree(samples.reshape(-1, 2))


def clear(placements, plan):
    """Keep the low grassy shoulder. Clear stems and scrub near guardrails."""
    if not placements or not plan['boxes']:
        return list(placements)
    from forest_fill import MARK

    distance = rail_index(plan).query([(p['x'], p['y']) for p in placements])[0]
    keep = []
    for p, d in zip(placements, distance):
        if p['id'].startswith((MARK+'bank', MARK+'verge', MARK+'litter')):
            keep.append(p)
        elif d >= .30 + max(1., p['radius'])*p['scale']:
            keep.append(p)
    return keep


def check_manual(placements, plan):
    """Reject hand-painted overlaps using mesh bounds, independent of brush size."""
    if not placements or not plan['boxes']:
        return
    from fence_orientation import X_AXIS_FENCES
    from native_foliage import mesh_corners
    from project import category

    tree = rail_index(plan)
    for p in placements:
        if category(p['asset']) == 'Terrain':
            continue
        corners = mesh_corners(p['asset'])[:, :2] * p['scale']/100.
        pivot = np.array([p['x'], p['y']])
        ids = tree.query_ball_point(pivot, np.linalg.norm(corners, axis=1).max() + .45)
        if not ids:
            continue
        angle = p['angle'] + (math.pi/2 if p['asset'] in X_AXIS_FENCES else 0.)
        c, s = math.cos(angle), math.sin(angle)
        local = (tree.data[ids] - pivot) @ np.array([[c, -s], [s, c]])
        if np.any(np.all((local >= corners.min(axis=0)-.30) & (local <= corners.max(axis=0)+.30), axis=1)):
            raise ValueError(f"Move {p['asset']} at ({p['x']:.1f}, {p['y']:.1f}) away from the guardrail.")


def encode(plan, fit, track, progress, index_start):
    from new_stage_cook import encode_cells
    placed, instances, assets = [], [], {}
    for item in plan['fixtures']:
        p = item['placement']
        placed.append(p)
        assets[p['asset']] = dict(path=p['asset'])
        instances.append(dict(id=p['id'], mesh=p['asset'], position=item['position'],
                              axes=item['axes'], scale=p['scale'], station_m=item['station_m']))
    records, cells = encode_cells(instances, assets, fit, track, False, progress,
                                  index_start=index_start, forest=True)
    ids = [item for record in records for item in record['placement_ids']]
    if sorted(ids) != sorted(p['id'] for p in placed) or len(ids) != len(plan['boxes']):
        raise ValueError('Guardrail visuals and physical barriers differ.')
    return records, cells, placed
