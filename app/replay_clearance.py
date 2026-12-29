"""Check the single exported plan against the fitted scene and cooked centre spline."""
from dataclasses import replace
import math
import numpy as np
from scipy.spatial import cKDTree

from replay_cameras import Shot, POSITIONS, TARGET_HEIGHT, _eye_heights, _knots, _scenery, _SightLines


def authored_shots(layout):
    return [Shot(**{**s, 'eye': np.asarray(s['eye']), 'targets': np.asarray(s['targets'])})
            for s in layout['shots']]


def sight_edges(volumes, ribbons):
    # Conservative head/umbrella heights and straight chords above sagging tape.
    # Each person or post contributes four top edges in survey-local metres.
    v = np.asarray(volumes, dtype=float).reshape(-1, 5)
    centres = v[:, :3].copy()
    centres[:, 2] += v[:, 4]
    offsets = np.array([[-1,-1,0], [-1,1,0], [1,1,0], [1,-1,0], [-1,-1,0]])
    corners = centres[:, None] + v[:, 3, None, None] * offsets
    edges = np.stack((corners[:, :-1], corners[:, 1:]), axis=2)
    return np.concatenate((edges.reshape(-1, 2, 3), np.asarray(ribbons).reshape(-1, 2, 3)))


def adjust(shot, targets, edges, volumes):
    """Preserve the protected footprint and cuts. Only raise a camera within its tripod budget."""
    if len(volumes) and (np.linalg.norm(volumes[:, :2]-shot.eye[:2], axis=1) < volumes[:, 3]+.55).any():
        raise ValueError(f'Replay position occupied near {shot.station:.0f} m. Try sparser dressing.')
    height = shot.eye[2]
    for i in range(0, len(targets), 48):
        required = _eye_heights(shot.eye[:2], targets[i:i+48], edges)
        height = max(height, float(required.max()))
    if height > shot.eye[2] + 4.:
        raise ValueError(f'Replay view blocked near {shot.station:.0f} m. Try sparser dressing.')
    return replace(shot, eye=np.r_[shot.eye[:2], height])


def runner_blocks_view(track, shots, station, position):
    """Reject a new reaction site early enough to try the next one.

    A runner can stand in the lane in front of a car near a cut, even
    when the whole escape path on the bank is clear. Include adjacent
    shots within 12 m. Final verification still uses the cooked spline.
    """
    volumes = np.array([[*position, .48, 2.]])
    edges = sight_edges(volumes, [])
    for shot in shots:
        if shot.start - 12 < station < shot.end + 12:
            count = math.ceil((shot.end - shot.start) * 2) + 1
            at = np.linspace(shot.start, shot.end, count)
            targets = np.column_stack([np.interp(at, track.station, v) for v in track.points.T])
            targets[:, 2] += TARGET_HEIGHT
            try:
                adjust(shot, targets, edges, volumes)
            except ValueError:
                return True
    return False


def refit(track, shot, targets, terrain, props, edges, volumes, rails=None):
    # Hold the cut. Search both banks with the actual final crowd in place,
    # so changing the view cannot silently invalidate its exclusion area.
    def sample(s):
        return np.stack([np.interp(s, track.station, v) for v in track.points.T], axis=-1)

    right = np.asarray(track.road['road_right'])
    for fraction in POSITIONS:
        station = shot.start + fraction * (shot.end-shot.start)
        centre = sample(station)
        normal = np.array([np.interp(station, track.station, v) for v in right.T])
        normal /= np.linalg.norm(normal)
        half = np.interp(station, track.station, track.width) / 2
        # A clear gap can sit between two preferred setbacks on a tight
        # bank. Keep the full interval and the existing offset limits.
        for extra in (3., 1.5, 5.5, .5, .1, *np.arange(.45, 5.5, .35)):
            for side in (np.sign(shot.offset), -np.sign(shot.offset)):
                offset = side * (half+extra)
                xy = centre[:2] + offset*normal
                if rails is not None and rails.query(xy)[0] < .8:
                    continue
                if len(volumes) and (np.linalg.norm(volumes[:, :2]-xy, axis=1) < 1.55).any():
                    continue
                # Try a subset spanning the whole cut before checking
                # every target. Only the full pass can accept a view.
                if len(targets) > 48 and any(_scenery(xy, targets[::math.ceil(len(targets)/32)], props)):
                    continue
                if any(any(_scenery(xy, targets[i:i+48], props)) for i in range(0, len(targets), 48)):
                    continue
                _, _, clearance, hit = track.anchor(*xy)
                if not hit or clearance < .04:
                    continue
                base = max(hit[0]+2.4, centre[2]+max(2.1, TARGET_HEIGHT+math.sqrt(max(0., 36.-offset**2))))
                z = base
                for i in range(0, len(targets), 48):
                    q = targets[i:i+48]
                    z = max(z, float(_eye_heights(xy, q, edges).max()),
                            float(_eye_heights(xy, q, terrain).max()))
                    if z > base+4.:
                        break
                else:
                    focus = sample(_knots(shot.start, station, shot.end))
                    focus[:, 2] += TARGET_HEIGHT
                    return Shot(shot.start, shot.end, station, np.r_[xy,z], hit[0], offset, focus, 0, 0)
    return None


class ReplaySpline:
    """Distances match cooked Hermite cuts, including the float start of each component."""
    def __init__(self, pk, track):
        from replay_native import _spline_stations
        from stagegen.extract.splines import sample_spline, read_spline_curve

        origin = np.asarray(track.fit['origin_ue_m'])
        self.knots = _spline_stations(pk, track, origin)
        self.station = track.station
        self.points = sample_spline(read_spline_curve(pk, 'CenterSpline'), step_cm=50) / 100 - origin
        segments = np.linalg.norm(np.diff(self.points, axis=0), axis=1)
        self.distances = np.r_[0., np.cumsum(segments)]
        self.points[:, 2] += TARGET_HEIGHT

    def cuts(self, stations):
        return np.interp(stations, self.station, self.knots).astype('<f4').astype(float) / 100

    def sample(self, shot):
        start, end = self.cuts([shot.start, shot.end])
        lo = self.distances.searchsorted(start-.3)
        hi = self.distances.searchsorted(end+.3, side='right')
        if lo >= hi:
            raise ValueError('Missing replay spline samples.')
        return self.points[lo:hi], self.distances[lo:hi]


def spline_views(pk, track, shots):
    """Sample the actual cuts once for both site selection and final verification."""
    line = ReplaySpline(pk, track)
    return [(shot, line.sample(shot)[0]) for shot in shots], len(line.points)


def blocks_dressing_view(views, station, bodies, tape=()):
    """Try another site while an obstructing group can still be moved."""
    edges = sight_edges(bodies, tape)
    for shot, targets in views:
        if shot.start - 15 <= station <= shot.end + 15:
            required = _eye_heights(shot.eye[:2], targets, edges)
            if required.max() > shot.eye[2] + 4.:
                return True
    return False


def verify(pk, track, placements, shots, volumes, ribbons, *, authored=False, sampled=None, rail_boxes=()):
    views, sample_count = sampled or spline_views(pk, track, shots)
    volumes = np.asarray(volumes).reshape(-1, 5)
    edges = sight_edges(volumes, ribbons)
    index = cKDTree(edges[:, :, :2].mean(axis=1))
    scene = _SightLines(track, placements, rail_boxes)
    result = []
    moved = 0
    for shot, targets in views:
        middle = (targets[:, :2].min(axis=0) + targets[:, :2].max(axis=0)) / 2
        radius = np.abs(targets[:, :2]-middle).max() + 20.
        local = edges[index.query_ball_point(middle, radius, p=np.inf)]
        terrain, props = scene.nearby(targets)
        try:
            adjusted = adjust(shot, targets, local, volumes)
        except ValueError:
            alternative = None if authored else refit(track, shot, targets, terrain, props, local, volumes, scene.rails)
            if alternative is None:
                raise
            result.append(alternative)
            moved += 1
            continue
        # A higher view clears additional terrain too. Retain the planner's
        # warnings for estimates where a painted footprint might occlude the car.
        blocked = scenery = 0
        occupied = scene.rails is not None and scene.rails.query(shot.eye[:2])[0] < .8
        for i in range(0, len(targets), 48):
            sample = targets[i:i+48]
            required = _eye_heights(shot.eye[:2], sample, terrain)
            blocked += int((required > adjusted.eye[2]+.001).sum())
            hits, overlap = _scenery(shot.eye[:2], sample, props)
            occupied |= overlap
            scenery += hits
        scenery += int(occupied)
        if authored and adjusted.eye[2] > shot.eye[2]+.001:
            raise ValueError('A verified showcase camera elevation has changed.')
        if (blocked or scenery) and not authored:
            alternative = refit(track, shot, targets, terrain, props, local, volumes, scene.rails)
            if alternative is not None:
                result.append(alternative)
                moved += 1
                continue
        if occupied:
            raise ValueError(f'Replay position occupied by scenery near {shot.station:.0f} m.')
        result.append(replace(adjusted, blocked_rays=blocked, scenery_rays=scenery))
    return result, dict(samples=sample_count, moved=moved, volumes=len(volumes), ribbons=len(ribbons),
                        raised=sum(int(a.station == b.station and a.eye[2] > b.eye[2]+.001) for a,b in zip(result,shots)))
