"""Fit visible event fixtures to the game's measured timing lines."""

from functools import lru_cache
import math

import numpy as np

from stage_dressing import survey_frame


ROOT = '/Game/Props/RallyProps/'
GANTRY = ROOT + 'Gantries/SM_RallyGantry7m'
CONE = ROOT + 'TrafficConeA/SM_TrafficConeA'


@lru_cache(1)
def _gantry_geometry():
    from assets import mesh

    _, _, _, vertices, triangles = mesh(GANTRY)
    vertices = vertices / 100
    # The low stay anchors are separate from the two feet on the verge.
    x, y, z = np.abs(vertices.T)
    feet = np.unique(vertices[(z < .02) & (y < .35) & (x >= 3.45) & (x <= 4.6)], axis=0)
    if not len(feet) or min(feet[:, 0]) >= 0 or max(feet[:, 0]) <= 0:
        raise ValueError('Could not locate the rally gantry supports.')
    return feet, vertices, triangles


def _fixture(label, asset, station, offset, position, axes, scale=1.):
    angle = math.atan2(axes[0, 1], axes[0, 0])
    placement = dict(id='course-' + label, asset=asset, x=float(position[0]),
                     y=float(position[1]), angle=angle, scale=scale, radius=1.)
    return dict(placement=placement, position=position.tolist(), axes=axes.tolist(),
                station_m=float(station), right_m=float(offset))


def _gantry(track, centre, across, forward, station, label):
    """Fit both pads, then check the opening across the driven width."""
    from ground_sampling import sample_heights

    feet, vertices, triangles = _gantry_geometry()
    half = float(np.interp(station, track.station, track.width)) / 2
    scale = max(1., (half + .65) / 3.45)
    pads = feet * scale
    heights = sample_heights(track.ground, centre[:2] + pads[:, :2] @ np.array([across, forward]))
    if not np.isfinite(heights).all():
        return None
    left = pads[:, 0] < 0
    rise = np.median(heights[~left]) - np.median(heights[left])
    run = pads[~left, 0].mean() - pads[left, 0].mean()
    horizontal = np.r_[across, rise / run]
    horizontal /= np.linalg.norm(horizontal)
    facing = np.r_[forward, 0.]
    axes = np.array([horizontal, facing, np.cross(horizontal, facing)])
    relative = pads @ axes
    supports = centre[:2] + relative[:, :2]
    ground = sample_heights(track.ground, supports)
    if not np.isfinite(ground).all() or min(track.anchor(*v)[2] for v in supports) < .3:
        return None
    base = float(np.min(ground - relative[:, 2])) - .02
    burial = float(np.max(ground - relative[:, 2]) - base)
    position = np.r_[centre[:2], base]
    world = (vertices * scale) @ axes + position
    offsets = ((world[:, :2] - centre[:2]) @ across)[triangles]
    over_lane = (offsets.min(axis=1) <= half + .2) & (offsets.max(axis=1) >= -half - .2)
    clearance = float(world[triangles[over_lane], 2].min() - centre[2])
    if clearance < 3. or burial > .7:
        return None
    return dict(_fixture(label, GANTRY, station, 0., position, axes, scale),
                clearance_m=clearance, leg_burial_m=burial)


def plan(track, timing, placed):
    """Return generated poses only. Showcases already supply fitted scenery."""
    from hafren_dressing import poses
    from replay_cameras import _obstacles
    from scipy.spatial import cKDTree

    if poses(track) or 'event_timing_start_m' in track.road:
        return []
    start, finish = float(timing[0]), float(timing[-1])
    pos, tangent, xy = survey_frame(track)
    props = np.asarray(list(_obstacles(placed)))
    index = cKDTree(props[:, :2]) if len(props) else None
    objects = []

    def clear(point, margin):
        if index is not None:
            nearby = props[index.query_ball_point(point, 12. + margin)]
            if np.any(np.linalg.norm(nearby[:, :2] - point, axis=1) < nearby[:, 2] + margin):
                return False
        return all(np.linalg.norm(point - obj['position'][:2]) > .65 for obj in objects)

    def roadside(label, asset, station, side, gap):
        half = np.interp(station, track.station, track.width) / 2
        # Fit both sides independently on irregular verges. Avoid placing
        # a board across a switchback or inside the adjacent lane.
        for delta in (0., -1., 1., -2., 2., -3., 3.):
            s = station + delta
            if not 1 < s < track.station[-1] - 1:
                continue
            forward = tangent(s)
            right = np.array([-forward[1], forward[0]])
            axes = np.array([[*right, 0.], [*(-forward), 0.], [0., 0., 1.]])
            for extra in (0., .45, .9, 1.35):
                offset = side * (half + gap + extra)
                point = xy(s, offset)
                _, _, width, hit = track.anchor(*point)
                radius = .2 if asset == CONE else .4
                if not hit or hit[1] > .55 or width < radius + .12 or not clear(point, radius):
                    continue
                if not -.55 <= hit[0] - pos(s)[2] <= .8:
                    continue
                if any(np.linalg.norm(point - post) < radius + .6 for post in posts):
                    continue
                return _fixture(label, asset, s, offset, np.r_[point, hit[0] - .025], axes)
        return None

    posts = []
    for label, station, facing in (('start', start, 1), ('flying-finish', finish, -1)):
        forward = tangent(station) * facing
        across = np.array([forward[1], -forward[0]])
        arch = _gantry(track, pos(station), across, forward, station, label + '-gantry')
        if arch:
            scale = arch['placement']['scale']
            centre = np.asarray(arch['position'][:2])
            supports = [centre + side * 4. * scale * across for side in (-1, 1)]
            if all(clear(point, .35 * scale) for point in supports):
                objects.append(arch)
                posts.extend(supports)

    def pair(label, asset, station, gap=.82):
        sides = [roadside(label + '-' + name, asset, station, side, gap)
                 for side, name in ((-1, 'left'), (1, 'right'))]
        if all(sides):
            objects.extend(sides)
            return True
        return False

    for label, station, name in (('start', start, 'Start'), ('flying-finish', finish, 'FlyingFinish')):
        boards = pair(label, ROOT + 'Signs/SM_Race' + name, station - .5)
        if not boards and not any(obj['placement']['id'] == 'course-' + label + '-gantry' for obj in objects):
            # On a steep paved cut the uphill bank may have no level shelf.
            # Keep one fully checked timing board on the open side. Never
            # relocate the trigger or relax contact and traffic clearances.
            if track.road.get('surface') == 'asphalt':
                single = next((item for side, edge in ((-1, 'left'), (1, 'right'))
                               if (item := roadside(label + '-' + edge, ROOT + 'Signs/SM_Race' + name,
                                                    station - .5, side, .82)) is not None), None)
                if single:
                    objects.append(single)
                    continue
            raise ValueError(f'No clear {label} gate at {station:.0f} m. Choose a wider, flatter section when trimming.')
    if finish - start > 125.:
        pair('finish-warning', ROOT + 'Signs/SM_RacePreFlyingFinish', finish - 100.5)
    pair('stop-control', ROOT + 'Signs/SM_RaceStopControl', track.station[-1] - 5.)
    for i, delta in enumerate((-8., -4., 2.4, 7., 11.5)):
        if start + delta < finish - 5.:
            pair(f'start-cone-{i+1}', CONE, start + delta, .58)
    return objects


def encode(objects, fit, track, greece, progress, index_start, *, legacy_order=False):
    from new_stage_cook import encode_cells
    assets = {}
    instances = []
    for obj in objects:
        item = obj['placement']
        path = item['asset']
        assets[path] = dict(path=path)
        instances.append(dict(id=item['id'], mesh=path, position=obj['position'],
                              axes=obj['axes'], scale=item['scale'], station_m=obj['station_m']))
    records, cells = encode_cells(instances, assets, fit, track, greece, progress, index_start=index_start,
                                  legacy_order=legacy_order)
    ids = [item for record in records for item in record['placement_ids']]
    if sorted(ids) != sorted(item['id'] for item in instances):
        raise ValueError('The native stage lost a course marking.')
    return records, cells
