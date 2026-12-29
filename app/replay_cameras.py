"""Plan automatic trackside replay shots in survey-local metres."""
from dataclasses import dataclass
import math

import numpy as np
from scipy.spatial import cKDTree


VERSION = 5
TRIAL_VERSION = 4
TARGET_HEIGHT = .8
# Cuts follow distance in ACR. At 100 km/h an open 240 m shot lasts 8.6 s.
# Aim for at least 4 s on bends, allowing less for visibility and runoff.
MAX_SHOT_M = 240.
TARGET_MIN_M = 110.
MIN_SHOT_M = 90.
# Start near the middle, then search more of the verge for a clear sight line.
PREFERRED = (.55, .42, .62, .5, .35)
POSITIONS = tuple(dict.fromkeys((*PREFERRED, .46, .58, .30, .67, .38, .52, .72, .25,
                                 *(i / 100 for i in range(22, 79, 2)))))


@dataclass(frozen=True)
class Shot:
    start: float
    end: float
    station: float
    eye: np.ndarray
    ground_z: float
    offset: float
    targets: np.ndarray
    blocked_rays: int
    scenery_rays: int

    @property
    def distances(self):
        return np.linalg.norm(self.targets - self.eye, axis=1)

    @property
    def knots(self):
        return _knots(self.start, self.station, self.end)


def _knots(start, station, end):
    return start, (start + station) / 2, station, (station + end) / 2, end


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _view_edges(xy, targets, edges):
    """Cull only edges wholly outside the rectangle enclosing the sight lines."""
    # Align the rectangle with the longest ray so short groups of car
    # positions can reject most of the survey strip, even on a diagonal.
    rays = targets[:, :2] - xy
    x, y = rays[np.argmax((rays*rays).sum(axis=1))]
    pad = 1.e-5 * np.hypot(x, y)
    ax, ay = edges[:, 0, 0] - xy[0], edges[:, 0, 1] - xy[1]
    bx, by = edges[:, 1, 0] - xy[0], edges[:, 1, 1] - xy[1]

    def overlaps(u, v):
        values = rays[:, 0]*u + rays[:, 1]*v
        low, high = min(0., values.min()) - pad, max(0., values.max()) + pad
        a, b = ax*u + ay*v, bx*u + by*v
        return (np.maximum(a, b) >= low) & (np.minimum(a, b) <= high)

    return edges[overlaps(x, y) & overlaps(-y, x)]


def _eye_heights(xy, targets, edges, *, floor=None):
    """Minimum eye elevation per sight line with 25 cm to spare.

    Along a straight ray, clearance over each triangle varies linearly. Test
    every crossed edge, including those of the driving surface at crests.
    The ray starts at the car, so its height at fraction t is z + t*(eye-z).
    Pass floor only when lower results will be clamped to that elevation.
    """
    if len(targets) * len(edges) > 20000:
        edges = _view_edges(xy, targets, edges)
    if floor is not None:
        # Put a grade-aligned plane below the eye and every target.
        # An edge with both ends 25 cm below the plane cannot obstruct
        # any ray. Keep a rounding margin near contact.
        slope = targets[-1] - targets[0]
        gradient = slope[:2] * (slope[2] / max(1., slope[:2] @ slope[:2]))
        residual = targets[:, 2] - (targets[:, :2] - xy) @ gradient
        bottom = min(floor, float(residual.min())) - .250001
        height = edges[:, :, 2] - (edges[:, :, :2] - xy) @ gradient
        edges = edges[np.maximum(height[:, 0], height[:, 1]) >= bottom]
    a, b = edges[:, 0], edges[:, 1]
    # Use separate arrays for the x and y differences over all ray/edge pairs.
    dx, dy = (xy - targets[:, :2]).T[:, :, None]
    px = a[:, 0] - targets[:, None, 0]
    py = a[:, 1] - targets[:, None, 1]
    spans = b - a
    sx, sy = spans[:, :2].T
    det = dx*sy - dy*sx
    with np.errstate(divide='ignore', invalid='ignore'):
        t = (px*sy - py*sx) / det
        u = (px*dy - py*dx) / det
    i, j = np.nonzero((t > 1e-7) & (t <= 1) & (u >= 0) & (u <= 1))
    z = a[j, 2] + spans[j, 2] * u[i, j]
    needed = np.full(len(targets), -np.inf)
    np.maximum.at(needed, i, targets[i, 2] + (z + .25 - targets[i, 2]) / t[i, j])
    return needed


def _rail_faces(boxes):
    """Top surfaces of fitted barriers, including pitched terminal boxes."""
    b = np.asarray(boxes, dtype=float)
    pitch, yaw = np.radians(b[:, 3:5].T)
    c, s = np.cos(yaw), np.sin(yaw)
    x = np.column_stack((c*np.cos(pitch), s*np.cos(pitch), np.sin(pitch)))
    y = np.column_stack((-s, c, np.zeros(len(s))))
    top = b[:, :3] + np.cross(x, y)*b[:, 8:9]*.5
    dx, dy = x*b[:, 6:7]*.5, y*b[:, 7:8]*.5
    corners = np.stack((top-dx-dy, top-dx+dy, top+dx+dy, top+dx-dy), axis=1)
    return corners[:, [[0,1,2], [2,3,0]]].reshape(-1,3,3)


class _SightLines:
    def __init__(self, track, placements, rail_boxes=()):
        mesh = track.road['driving_mesh']
        drive = np.asarray(mesh['vertices'])[mesh['triangles']]
        self.faces = np.concatenate((track.ground.surfaces, drive))
        self.rails = None
        if len(rail_boxes):
            from forest_rails import ASSET, rail_index
            self.rails = rail_index({'boxes':rail_boxes})
            # Keep the fitted rail off the tripod footprint and test its
            # height along each ray, just like a crest. Hand-painted props
            # retain their original full-height obstruction checks.
            self.faces = np.concatenate((self.faces, _rail_faces(rail_boxes)))
            placements = (p for p in placements if not (
                p.get('id','').startswith('course-guardrail-') and p['asset'].startswith(ASSET)))
        self.low = self.faces[:, :, :2].min(axis=1)
        self.high = self.faces[:, :, :2].max(axis=1)
        mid = (self.low + self.high) / 2
        self.index = cKDTree(mid)
        self.radius = float(np.max(self.high - mid))
        # The brush radius is not a mesh bound. Use conservative footprints
        # only to prefer open views, never to remove the author's placements.
        # The forest writer seats fallen twigs on the ground. Their generic
        # prop footprint would treat them as upright walls at camera height.
        # Keep their ordinary exclusion areas for people and course markers.
        from forest_fill import low_branch_litter
        upright = (p for p in placements if not low_branch_litter(p))
        self.props = np.asarray(list(_obstacles(upright)))
        self.prop_index = cKDTree(self.props[:, :2]) if len(self.props) else None

    def nearby(self, targets):
        low = targets[:, :2].min(axis=0) - 16.
        high = targets[:, :2].max(axis=0) + 16.
        mid = (low + high) / 2
        radius = float(np.max(high - mid))
        idx = np.asarray(self.index.query_ball_point(mid, radius + self.radius, p=np.inf), dtype=int)
        idx = idx[((self.high[idx] >= low) & (self.low[idx] <= high)).all(axis=1)]
        faces = self.faces[idx]
        edges = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2, 3)
        props = self.props
        if self.prop_index is not None:
            props = props[self.prop_index.query_ball_point(mid, radius + 12., p=np.inf)]
        return edges, props


def _obstacles(placements):
    from landmark_assets import HARD, generated, obstacles
    for p in placements:
        asset = p['asset']
        if asset in HARD and generated(p):
            yield from obstacles(p)
        elif asset.endswith('/SM_RallyGantry7m'):
            # The stock opening spans local X from -3.5 to +3.5 m.
            # Keep the posts clear without treating the lane as a wall.
            for side in (-1, 1):
                x = side * 4. * p['scale']
                yield (p['x'] + x * math.cos(p['angle']), p['y'] + x * math.sin(p['angle']),
                       .75 * p['scale'])
        elif radius := _footprint(asset):
            yield p['x'], p['y'], radius * p['scale']


def _footprint(asset):
    # The widest vertex is 0.257 m from the pole axis. The generic prop
    # radius rejects clear camera positions beside painted course markers.
    if asset.endswith('/SM_PlasticTapePoleA'):
        return .30
    if asset.endswith('/SM_TrafficConeA'):
        return .25
    if '/GroundCover/' in asset or 'Pebbles' in asset or 'SmallLimestone' in asset:
        return 0.
    if 'Building' in asset or 'House' in asset or 'Cabin' in asset:
        return 6.
    if 'Boxthorn' in asset:
        return .7
    if '/Trees/' in asset:
        return 1.4
    if '/Props/' in asset or '/Foliage/' in asset:
        return 1.
    return 0.


def _scenery(xy, targets, props, *, max_radius=12.):
    if not len(props):
        return 0, False
    delta = props[:, :2] - xy
    radii = np.clip(props[:, 2], .15, max_radius)
    rays = targets[:, :2] - xy
    t = (rays @ delta.T) / np.maximum((rays**2).sum(axis=1, keepdims=True), 1e-9)
    distance = np.abs(_cross(rays[:, None], delta)) / np.linalg.norm(rays, axis=1)[:, None]
    hits = (t > 0) & (t < 1) & (distance < radii)
    return int(hits.any(axis=1).sum()), bool((np.linalg.norm(delta, axis=1) < radii + .5).any())


def _cut_planner(points, station):
    """Spend less distance per camera on tight curves and changing grades."""
    # Smooth small survey variations. Dense sampling shouldn't cause fast cuts.
    station_grid = np.linspace(0, station[-1], max(3, math.ceil(station[-1] / 8) + 1))
    points = np.stack([np.interp(station_grid, station, v) for v in points.T], axis=-1)
    station = station_grid
    delta = np.diff(points, axis=0)
    heading = np.unwrap(np.arctan2(delta[:, 1], delta[:, 0]))
    grade = delta[:, 2] / np.diff(station)
    weights = np.diff(station) + np.r_[0., 37 * abs(np.diff(heading)) + 85 * abs(np.diff(grade))]
    cost = np.r_[0., np.cumsum(weights)]
    length = float(station[-1])

    def next_cut(start):
        remaining = length - start
        # Retain two distinct views for the short introductory route.
        if start == 0. and 68. < length <= MAX_SHOT_M:
            return length / 2
        if remaining <= 2 * TARGET_MIN_M:
            return length
        end = float(np.interp(np.interp(start, station, cost) + MAX_SHOT_M, cost, station))
        if end >= length:
            return length
        if end > length - TARGET_MIN_M:
            return (start + length) / 2
        return max(start + TARGET_MIN_M, end)
    return next_cut


def _protect_gates(start, end, length, timing):
    """Hold the opening and the flying finish when there is room on both sides."""
    if timing is None or end == length or length <= MAX_SHOT_M:
        return end
    for low, high in ((timing[0] - 30., timing[0] + 60.), (timing[-1] - 60., timing[-1] + 30.)):
        if low < end < high:
            for cut in sorted((low, high), key=lambda s: abs(s - end)):
                if MIN_SHOT_M <= cut - start <= MAX_SHOT_M and length - cut >= MIN_SHOT_M:
                    return cut
    return end


def plan(track, placements=(), *, timing=None, rail_boxes=()):
    """Cover the whole physical route, including approach and finish runoff."""
    points = np.asarray(track.points)
    station = np.asarray(track.station)
    if (len(station) < 2 or points.shape != (len(station), 3) or station[0] != 0 or
            not np.isfinite(points).all() or not np.isfinite(station).all() or
            np.any(np.diff(station) <= 0)):
        raise ValueError('Replay cameras require a finite, ordered route.')
    right = np.asarray(track.road['road_right'])
    views = _SightLines(track, placements, rail_boxes)
    shots = []

    def sample(s):
        return np.stack([np.interp(s, station, v) for v in points.T], axis=-1)

    def choose(start, end):
        targets = sample(np.linspace(start, end, math.ceil((end - start) / 6) + 1))
        targets[:, 2] += TARGET_HEIGHT
        edges, props = views.nearby(targets)
        preferred = 1 if len(shots) % 2 else -1
        best = None
        for i, fraction in enumerate(POSITIONS):
            s = start + fraction * (end - start)
            centre = sample(s)
            normal = np.array([np.interp(s, station, v) for v in right.T])
            normal /= np.linalg.norm(normal)
            half = np.interp(s, station, track.width) / 2
            for extra in (5.5, 3., 1.5, .5, .1):
                for side in (preferred, -preferred):
                    offset = side * (half + extra)
                    xy = centre[:2] + normal * offset
                    if views.rails is not None and views.rails.query(xy)[0] < .8:
                        continue
                    # All remaining score terms are non-negative. Reject an
                    # uncompetitive footprint before fitting the ground.
                    scenery, occupied = _scenery(xy, targets, props)
                    penalty = 30 * occupied + 10. * scenery
                    if best and penalty >= best[0]:
                        continue
                    _, _, clearance, hit = track.anchor(*xy)
                    if not hit or clearance < .04:
                        continue
                    ground = hit[0]
                    # A narrow verge needs a higher view so the passing car
                    # still fits the widest lens and the pan stays manageable.
                    rise = math.sqrt(max(0., 36. - offset**2))
                    base = max(ground + 2.4, centre[2] + max(2.1, TARGET_HEIGHT + rise))
                    required = _eye_heights(xy, targets, edges, floor=base)
                    z = max(base, min(float(required.max()), base + 4.))
                    blocked = int((required > z + .001).sum())
                    score = (100 * blocked + penalty + (z - base)
                             + .45 * abs(z - centre[2] - 3.) + .55 * (side != preferred)
                             + .5 * (5.5 - extra) + 4 * abs(fraction - .55))
                    if best is None or score < best[0]:
                        focus = sample(_knots(start, s, end))
                        focus[:, 2] += TARGET_HEIGHT
                        best = score, Shot(start, end, s, np.r_[xy, z], ground, offset, focus, blocked, scenery)
                if best and (best[0] < 1. or (extra <= 3. and best[0] < 3.)):
                    break
            if best and (best[0] < 1. or (i + 1 >= len(PREFERRED) and best[0] < 10.)):
                break
        if best is None:
            raise ValueError(f'No surveyed roadside replay position near {start:.0f} m.')
        return best[1]

    next_cut = _cut_planner(points, station)
    start, length = 0., float(station[-1])
    while start < length:
        end = _protect_gates(start, next_cut(start), length, timing)
        shot = choose(start, end)
        # If necessary bring the cut forward, then plan afresh from there.
        # Halving both sides of every obstructed shot creates rapid pairs.
        while shot.blocked_rays or shot.scenery_rays:
            shorter = min(start + max(MIN_SHOT_M, (end - start) * .8), length - MIN_SHOT_M)
            if shorter < start + MIN_SHOT_M or shorter >= end:
                break
            end = shorter
            shot = choose(start, end)
        shots.append(shot)
        start = shot.end
    return shots
