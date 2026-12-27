"""Sparse, non-barrier curve markers on paved forest surveys."""
import math

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.spatial import cKDTree

from course_markings import _fixture
from forest_fill import MARK
from forest_rails import rail_index
from stage_dressing import survey_frame
from tape_planner import rail_overlap


POST = '/Game/Props/AlsaceProps/BollardPlasticC/SM_BollardPlasticC1'
BOARD = '/Game/Props/FranceTrafficSigns/SM_TrafficSignFraCurveMarkerC'


def _bends(track, start, finish):
    # Reserve the approach, start sequence, finish warnings and entire runout.
    stations = np.arange(start+105., finish-155., 3.)
    if not len(stations):
        return
    points = track.points[:, :2]

    def bearing(where):
        delta = [np.interp(where+3., track.station, p)-np.interp(where-3., track.station, p)
                 for p in points.T]
        return np.degrees(np.arctan2(delta[1], delta[0]))

    turn = (bearing(stations+14.)-bearing(stations-14.)+180.) % 360. - 180.
    peaks = maximum_filter1d(abs(turn), size=15)
    for i in np.argsort(-np.abs(turn), kind='stable'):
        if 15. <= abs(turn[i]) <= 85. and abs(turn[i]) == peaks[i]:
            yield float(stations[i]), -1 if turn[i] > 0 else 1


def _obstacles(placed):
    from native_foliage import mesh_corners
    from project import category
    rows = []
    for p in placed:
        # Ground cover can grow around a post. Larger scenery and all
        # hand-painted meshes must leave room for the complete fixture.
        if p['id'].startswith((MARK+'bank', MARK+'verge', MARK+'litter')):
            continue
        if p['id'].startswith(MARK):
            radius = 1.25
        elif category(p['asset']) == 'Terrain':
            continue
        else:
            radius = np.linalg.norm(mesh_corners(p['asset'])[:, :2], axis=1).max()/100.
        rows.append((p['x'], p['y'], radius*p['scale']))
    if not rows:
        return lambda point, radius: False
    props = np.asarray(rows)
    tree = cKDTree(props[:, :2])
    reach = max(props[:, 2])

    def blocked(point, radius):
        nearby = props[tree.query_ball_point(point, radius+reach+.2)]
        return np.any(np.linalg.norm(nearby[:, :2]-point, axis=1) < nearby[:, 2]+radius+.2)

    return blocked


def _lane_test(track):
    """Include every nearby leg, including roads that return alongside a post."""
    road = track.points[:, :2]
    d = np.diff(road, axis=0)
    half = np.maximum(track.width[1:], track.width[:-1])/2
    reach = half.max() + np.linalg.norm(d, axis=1).max()/2

    def clear(point, radius):
        ids = track.index.query_ball_point(point, reach+radius+.3)
        if not ids:
            return True
        ids = np.clip(np.r_[ids, np.asarray(ids)-1], 0, len(d)-1)
        v = d[ids]
        delta = point-road[ids]
        t = np.sum(delta*v, axis=1) / np.maximum(np.sum(v*v, axis=1), 1e-10)
        distance = np.linalg.norm(delta-t.clip(0., 1.)[:, None]*v, axis=1)
        return np.all(distance > half[ids]+radius+.3)

    return clear


def plan(track, timing, placed, rails, *, layout=None):
    """Fit sparse groups before tape planning, or around an already fixed layout."""
    fixtures, reservations = [], []
    audit = dict(runs=0, posts=0, chevrons=0)
    result = dict(fixtures=fixtures, reservations=reservations, audit=audit)
    if track.road.get('surface') != 'asphalt':
        return result
    start, finish = timing[0], timing[-1]
    candidates = list(_bends(track, start, finish))
    if not candidates:
        return result
    pos, tangent, xy = survey_frame(track)
    blocked = _obstacles(placed)
    clear = _lane_test(track)
    barriers = rail_index(rails)
    budget = max(1, round((finish-start)/1000.))

    def fit(s, side, label, board=False):
        for shift in (0., -1.25, 1.25, -2., 2.):
            item = try_site(s+shift, side, label, board)
            if item:
                return item
        return None

    def try_site(s, side, label, board):
        # The native post's 5.7 cm below-pivot section must stay buried.
        radius = .76 if board else .085
        for gap in ((1.15, 1.38) if board else (.78, .62, 1.)):
            offset = side*(float(np.interp(s, track.station, track.width))/2.+gap)
            point = xy(s, offset)
            if not clear(point, radius) or blocked(point, radius):
                continue
            if barriers is not None and barriers.query(point)[0] < radius+1.:
                continue
            if layout is not None:
                from dressing_layout import clears_dressing
                if not clears_dressing(layout, np.array([[*point, radius]])):
                    continue
            hit = track.ground.sample(*point)
            if not hit or hit[1] > .5 or not -.38 < hit[0]-pos(s)[2] < .48:
                continue
            feet = [track.ground.sample(*(point+delta)) for delta in
                    ((.085, 0.), (-.085, 0.), (0., .085), (0., -.085))]
            if any(not q or abs(q[0]-hit[0]) > .055 for q in feet):
                continue
            # Match the stock two-way chevron. Its high panel faces +X.
            # The same board is reflected along local Y for right bends.
            x = pos(s-14.)[:2]-point if board else tangent(s)
            length = np.linalg.norm(x)
            if length < 1e-6:
                continue
            x = x / length
            y = np.array([-x[1], x[0]])*(side if board else 1.)
            axes = np.array([[*x, 0.], [*y, 0.], [0., 0., 1.]])
            return _fixture(label, BOARD if board else POST, s, offset, np.r_[point, hit[0]-.018],
                            axes, scale=1.67 if board else 1.)
        return None

    for s, side in candidates:
        if any(a-145. < s < b+145. for _, a, b in reservations):
            continue
        # Check the outer bank beyond the shoulder, not the opposite cut.
        edge = np.interp(s, track.station, track.width)/2
        bank = track.ground.sample(*xy(s, side*(edge+4.)))
        if not bank or bank[0] > pos(s)[2]-.3:
            continue
        if rail_overlap(rails['reservations'], side, s-27., s+16.):
            continue
        label = f'delineator-{len(reservations)}-'
        # Tighten spacing on the approach, then pick up the exit.
        items = [fit(s+delta, side, label+str(i), board=delta == 0.)
                 for i, delta in enumerate((-25., -16., -7.5, 0., 7., 14.))]
        if items[3] is None:
            items[3] = fit(s, side, label+'3')
        if any(not item for item in items[2:5]):
            continue
        if not items[1]:
            items[0] = None
        run = [item for item in items if item]
        if min(np.diff([item['station_m'] for item in run])) < 4.5:
            continue
        reservations.append([side, run[0]['station_m']-1., run[-1]['station_m']+1.])
        fixtures.extend(run)
        if len(reservations) >= budget:
            break
    boards = sum(f['placement']['asset'] == BOARD for f in fixtures)
    audit.update(runs=len(reservations), posts=len(fixtures)-boards, chevrons=boards)
    return result
