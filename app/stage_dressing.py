"""Saved stage dressing and deterministic planning in survey metres."""
import numpy as np

VERSION = 11
SEED = 20261214
# Metres between candidate banks and between reaction sites. The dense
# setting uses the spacing of the driven Hafren Crowd and Dirt Lab study.
SPACING = {'sparse': (155, 740), 'auto': (84, 475), 'dense': (49, 340)}


def defaults():
    return dict(density='auto', tape=True, officials=True)


def validate(value):
    if value is None:
        return
    if (not isinstance(value, dict) or value.keys() != defaults().keys()
            or not isinstance(value['density'], str) or value['density'] not in SPACING
            or type(value['tape']) is not bool or type(value['officials']) is not bool):
        raise ValueError('Choose a supported stage dressing density, tape and officials setting.')


# These ground-contact patches live in /Props/Rocks/. Only the ordinary
# autofill sizes are safe to ignore when fitting actors and ribbons.
FILL_PEBBLES = frozenset(f'/Game/Props/Rocks/SM_PebblesMerge_0{i}' for i in range(3))


def obstacles(placements, cameras):
    """Protect painted props, large plants and the planned replay views."""
    positions = []
    for item in placements:
        asset = item['asset']
        if (asset in FILL_PEBBLES and item.get('id', '').startswith('greece-soft-fill-')
                and item['scale'] <= 3.):
            continue
        name = asset.rsplit('/', 1)[-1]
        if name == 'SM_RallyGantry7m':
            from replay_cameras import _obstacles
            positions.extend((x, y, r + .8) for x, y, r in _obstacles([item]))
            continue
        if any(word in name for word in ('Boxthorn', 'Pine', 'Smoketree', 'Limestone')):
            radius = .65 if 'Limestone' in name else .9 if 'Boxthorn' in name else 1.6
            radius = radius * item['scale'] + .34
        elif 'HighGrass' in name:
            radius = .47 * item['scale']
        elif '/Props/' in asset and 'Pebbles' not in name:
            radius = 2.6 if ('Tent' in name or 'Gantry' in name) else 1.24
        elif any(word in asset for word in ('Tree', 'Bush', 'Rock', 'Building', 'Fence')):
            radius = max(1., float(item.get('radius', 1.))) * item['scale']
        else:
            continue
        positions.append((item['x'], item['y'], min(4., radius)))
    # On a bend the line to the car can cross a bank far from the tripod.
    # Reserve the five focus rays before fitting people and tape. The final
    # 3D clearance check still runs on the entire cooked spline.
    for shot in cameras:
        eye = np.asarray(shot.eye[:2])
        positions.append((*eye, 1.55))
        for target in shot.targets:
            end = target[:2]
            count = int(np.ceil(np.linalg.norm(end - eye)))
            positions.extend((*p, 1.55) for p in np.linspace(eye, end, count + 1)[1:])
    return np.asarray(positions, dtype=float).reshape(-1, 3)


def survey_frame(track):
    """Use the same station and signed setback for fitting and native output."""
    stations, points = np.asarray(track.station), np.asarray(track.points)

    def pos(s):
        return np.array([np.interp(s, stations, a) for a in points.T])

    def tangent(s):
        s = min(stations[-1], max(s, 0))
        v = pos(s + 2)[:2] - pos(s - 2)[:2]
        size = np.linalg.norm(v)
        if size <= 1.e-6:
            raise ValueError('Collapsed road tangent at a dressing site.')
        return v / size

    def xy(s, x):
        dx, dy = tangent(s)
        return pos(s)[:2] + np.array([-dy, dx]) * x

    return pos, tangent, xy


def spectator_height(track, point, *, excluded=None):
    """Return ground Z only for a standable bank with a view of the lane."""
    station, offset, clearance, hit = track.anchor(*point)
    # Near a bend the nearest centreline segment can differ from the one
    # used to construct this slot. Test the final footprint before fitting it.
    if excluded is not None and excluded(station, offset):
        return None
    if hit is None or hit[1] > .46 or clearance < 1.2:
        return None
    centre = np.array([np.interp(station, track.station, axis) for axis in track.points.T])
    feet = hit[0]
    # Keep the eyes of a standing viewer at least half a metre above the road.
    # An uphill terrace can be considerably higher than a downhill one is low.
    if not -1.1 <= feet - centre[2] <= 2.45:
        return None
    outward = point - centre[:2]
    distance = np.linalg.norm(outward)
    outward /= distance
    # A level foothold can hide a steep cut just inside or outside the group.
    # Start beyond the lane seam and check the shoulder at sub-metre intervals.
    edge = distance - clearance + .1
    steps = max(2, int(np.ceil((distance - edge) / .75)))
    profile = np.linspace(edge, distance, steps + 1)
    previous = None
    for offset in (*profile, distance + .6):
        sample = track.ground.sample(*(centre[:2] + outward * offset))
        if sample is None:
            return None
        z = sample[0]
        if previous is None:
            if feet < z - 1.1:
                return None
        elif previous[1] - z > .38 * (offset - previous[0]):
            return None
        if offset < distance:
            line = centre[2] + .9 + (feet + 1.6 - centre[2] - .9) * offset / distance
            if z + .2 > line:
                return None
        previous = offset, z
    return feet


def adapt_layout(track, layout, edits, placed):
    """Keep a Dense copy's authored sites and refit only displaced people.

    Linked tape, boards, marshals and escape lanes are indivisible. Return
    None for a fresh plan if these are blocked or a bank runs out of space.
    """
    from scipy.spatial import cKDTree
    from replay_cameras import _obstacles

    changes = np.asarray([*obstacles(edits, []), *_obstacles(edits)])
    if not len(changes):
        return layout

    _, tangent, xy = survey_frame(track)

    # Reserve the entire escape path and ribbon chords, including between
    # poles. Samples overlap by at least the spacing between them.
    fixed = [pose[:2] for _, group in layout['cells'] for pose in group]
    fixed.extend(xy(s, x) for s, x in layout['signs'])
    for s, x, _ in layout['reactions']:
        depth = np.interp(s, track.station, track.width) / 2 + 3.6
        fixed.extend(np.linspace(xy(s, x), xy(s, np.sign(x) * depth), 25))
    for s, side, offset in layout['tape']:
        poles = [xy(s + i * 5.23, side * offset) for i in range(-2, 3)]
        for a, b in zip(poles, poles[1:]):
            fixed.extend(np.linspace(a, b, 32))
    if fixed:
        sites = cKDTree(fixed)
        if np.any(sites.query(changes[:, :2])[0] < changes[:, 2] + .8):
            return None

    people = layout['people'].copy()
    positions = np.array([xy(s, x) for s, x, _ in people])
    hits = cKDTree(positions).query_ball_point(changes[:, :2], changes[:, 2] + .8)
    displaced = sorted({index for group in hits for index in group})
    if displaced:
        # The original exclusions already include a standing margin. Give
        # new obstacles the same extra allowance as the displacement test.
        changes[:, 2] += .8
        reserved = [*obstacles(placed, []), *changes]
        reserved.extend((*v, 1.1) for v in fixed)
        reserved.extend((*shot['eye'][:2], 1.55) for shot in layout['shots'])
        props = np.asarray(reserved)
        index = cKDTree(props[:, :2])
        radius = props[:, 2].max()
        route = cKDTree(track.points[:, :2])
        positions[displaced] = np.inf
        # Search the same bank in increasing distance from each original.
        offsets = sorted(((ds, dx) for ds in range(-26, 27) for dx in range(-8, 9)),
                         key=lambda pair: pair[0]**2 + pair[1]**2)
        for i in displaced:
            station, offset, yaw = people[i]
            for ds, dx in offsets:
                s, x = station + ds, offset + np.sign(offset) * dx
                if s < 1 or s > track.station[-1] - 1 or offset * x <= 0 or abs(x) < 4.:
                    continue
                v = xy(s, x)
                nearby = props[index.query_ball_point(v, radius)]
                if np.any(np.linalg.norm(nearby[:, :2] - v, axis=1) < nearby[:, 2]):
                    continue
                gap, segment = route.query(v)
                if gap < track.width[segment] / 2 + 1.25 or np.min(np.linalg.norm(positions - v, axis=1)) < 1.:
                    continue
                if spectator_height(track, v) is None:
                    continue
                turn = np.arctan2(*tangent(s)[::-1]) - np.arctan2(*tangent(station)[::-1])
                people[i] = [s, x, (yaw + np.degrees(turn) + 180) % 360 - 180]
                positions[i] = v
                break
            else:
                return None
    return dict(layout, people=people, relocated=len(displaced))


def _corner_exits(heading):
    """Yield outside-bank intervals along the one-metre survey grid.

    Include linked turns even when there was no straight before turn-in.
    Use a signed 8 m change of heading to smooth individual survey vertices.
    """
    curvature = np.pad(np.radians(heading[8:] - heading[:-8]) / 8., (4, 4), mode='edge')

    # Approximate approach speed solely for budgeting clear space. Limit the
    # speed by curvature (v²/r = 7.4 m/s²) and by acceleration and braking
    # distance in either direction (Δv² = 2a Δs). No car or telemetry needed.
    s = np.arange(len(heading))
    acceleration, braking = 3.6, 7.0  # m/s²
    v2 = np.minimum((165. / 3.6)**2, 7.4 / np.maximum(abs(curvature), 1.e-9))
    v2[0] = 0.
    v2 = np.minimum.accumulate(v2 - 2*acceleration*s) + 2*acceleration*s
    v2 = np.minimum.accumulate((v2 + 2*braking*s)[::-1])[::-1] - 2*braking*s

    for hand in (-1, 1):
        # Follow the entire arc down to a 250 m radius, including its easing
        # exit. Reserve sharp bends (60 m peak radius, 20° total or more).
        bending = hand * curvature > 1/250.
        limits = np.flatnonzero(np.diff(np.r_[False, bending, False]))
        for first, end in limits.reshape(-1, 2):
            arc = hand * curvature[first:end]
            if arc.max() < 1/60. or arc.sum() < np.radians(20):
                continue
            # Reserve one second of travel plus braking distance from the
            # fastest point in the 60 m approach. Keep this side clear even
            # when the next turn puts it on the inside of the new corner.
            peak = v2[max(0, first-60):first+1].max()
            recovery = int(np.ceil(np.sqrt(peak) + peak / (2*braking)))
            yield first, end + recovery, -hand


def viewing_exclusions(track, profile):
    """Mask each bank at 1 m intervals, including the run-wide zone after turn-in."""
    stations, drops = profile
    s = np.arange(int(np.ceil(track.station[-1])) + 1)
    forbidden = np.column_stack([np.interp(s, stations, bank) >= 1.15 for bank in drops.T])
    # Heading is positive to the right in survey coordinates. Unwrap before
    # measuring a fast approach so a turn through north isn't a false hairpin.
    points = np.stack([np.interp(s, track.station, a) for a in track.points[:, :2].T])
    if len(s) >= 9:
        dx, dy = points[:, 6:] - points[:, :-6]
        heading = np.pad(np.degrees(np.unwrap(np.arctan2(dy, dx))), (3, 3), mode='edge')
        for first, end, side in _corner_exits(heading):
            forbidden[first:end, int(side > 0)] = True
    if len(s) >= 96:
        approach = np.lib.stride_tricks.sliding_window_view(heading, 61)
        bend = heading[95:] - heading[60:-35]
        fast = np.ptp(approach[:len(bend)], axis=1) <= 14
        for i in np.flatnonzero(fast & (abs(bend) >= 24)):
            # Cover the approach, apex and exit, even on the flat side.
            forbidden[i+48:i+126, int(bend[i] < 0)] = True

    def excluded(station, side):
        at = np.clip(np.rint(station).astype(int), 0, len(s)-1)
        return forbidden[at, int(side > 0)]

    return excluded


def group_excluded(track, excluded, positions):
    """Reject the entire linked group if one member would stand in a reserved area."""
    for station, offset, point in positions:
        if excluded(station, offset):
            return True
        at, side, _, _ = track.anchor(*point[:2])
        if excluded(at, side):
            return True
    return False


def escape_lane(track, pavement, station, offset):
    """Sample a strip for horizontal root motion, not just the destination."""
    _, tangent, xy = survey_frame(track)
    forward = tangent(station)
    across = np.array([-forward[1], forward[0]]) * np.sign(offset)
    begin = xy(station, offset)
    start = pavement.sample(*begin)
    if start is None:
        return None
    half = np.interp(station, track.station, track.width) / 2
    distance = max(5., half + 3.6 - abs(offset))
    depths = np.linspace(0., distance, int(np.ceil(distance / .4)) + 1)
    # Cover the five-degree skew in the body yaw and a foot on either side.
    path = begin + depths[:, None] * (across + forward * np.tan(np.radians(5)))
    strip = path[:, None, :] + np.array([-.42, 0., .42])[:, None] * forward
    for point in strip.reshape(-1, 2):
        hit = pavement.sample(*point) or track.ground.sample(*point)
        if hit is None or abs(hit[0] - start[0]) > .20 or hit[1] > .28:
            return None
    return strip.reshape(-1, 2)


def banks(start, finish, length, turn, rng, density):
    """Concentrate viewers near timing lines and try the inside bank first."""
    step, _ = SPACING[density]
    if finish - start < 180:
        yield (start + finish) / 2, 1
        return
    for at, side in ((start+30, 1), (finish-40, -1)):
        yield at, side
    if density != 'sparse':
        for at, side in ((start-4, 1), (start+48, -1), (finish-15, -1),
                         (finish+42, -1), (finish+90, 1)):
            if 3 < at < length - 3:
                yield at, side
    for lo in np.arange(start+80, finish-74, step):
        s = max(np.arange(lo, lo+39, 3), key=lambda st: abs(turn(st)) + rng.uniform(0, 6))
        bend = turn(s)
        side = (1 if bend > 0 else -1) if abs(bend) > 7 else int(rng.choice([-1, 1]))
        yield s, side
        if density != 'sparse' and (abs(bend) > 19 or rng.random() < .32):
            yield s, -side
        if density == 'dense' and abs(bend) > 26:
            yield s+19, side


def paved_banks(start, finish, turn, profile, excluded, reservations):
    """Rank clear, nearly level shelves at inside bends before open straights."""
    from tape_planner import rail_overlap
    stations, drops = profile
    candidates = []
    for at in np.arange(start + 18., finish - 17., 4.):
        bend = turn(at)
        window = at + np.array([-5., 0., 5.])
        for side in (-1, 1):
            if (side * bend < -15. or excluded(at, side)
                    or rail_overlap(reservations, side, at-8., at+8.)):
                continue
            bank = np.interp(window, stations, drops[:, int(side > 0)])
            # A low terrace is preferable to standing on a cliff or in a ditch.
            if np.min(bank) > 1.1 or np.max(bank) < -4.5:
                continue
            score = min(28., side * bend) - 12.*np.mean(abs(bank+.22)) - 6.*np.ptp(bank)
            candidates.append((score, at, side))
    for _, at, side in sorted(candidates, reverse=True):
        yield at, side


def group_barrier(stations, side, fit):
    """Keep everyone inside the end posts even after sliding the net to fit."""
    lo, hi = min(stations), max(stations)
    for spacing in (5.05, 4.15, 5.3):
        reach = 1.5 * spacing * 1.1 - .55
        for shift in (0., 1., -1., 2., -2., 3., -3., 4., -4.):
            at = (lo+hi)/2. + shift
            if at - reach <= lo and hi <= at + reach and fit(at, side, spacing):
                return True
    return False


def reactions(start, finish, density, officials):
    """Keep triggers downstream of green and actors clear of the finish."""
    _, step = SPACING[density]
    for i, goal in enumerate(np.arange(start+108, finish-110, step)):
        lead = (52, 65, 80, 72, 92, 58)[i % 6]
        # The sign template contains a linked marshal group and slip reaction.
        if officials and i % 7 == 3 and goal + 440 < finish:
            yield 'signs', goal, -1, lead
        elif officials and i % 2:
            yield 'marshals', goal, 1, lead
        else:
            yield ('group' if i % 4 == 2 else 'pair'), goal, -1, lead
