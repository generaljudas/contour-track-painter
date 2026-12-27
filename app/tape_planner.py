"""Place crowd barriers and road guidance using the measured banks of a stage."""
import numpy as np
from scipy.ndimage import median_filter, maximum_filter1d

from ground_sampling import sample_heights
from stage_dressing import survey_frame


def bank_profile(track, start, finish):
    """Positive values mean a drop below the local lane, on the left and right."""
    stations = np.linspace(start, finish, max(2, int(np.ceil((finish-start)/4))+1))
    pos, tangent, _ = survey_frame(track)
    centre = np.array([pos(s) for s in stations])
    forward = np.array([tangent(s) for s in stations])
    right = np.column_stack((-forward[:, 1], forward[:, 0]))
    half = np.interp(stations, track.station, track.width)/2
    # Measure both the shoulder and the bank beyond it. A level shelf can
    # hide a steep drop. Don't extrapolate terrain beyond the survey.
    offsets = (half[:, None, None]+[2., 4., 6.]) * np.array([-1., 1.])[:, None]
    points = centre[:, None, None, :2] + right[:, None, None, :] * offsets[..., None]
    z = sample_heights(track.ground, points.reshape(-1, 2)).reshape(offsets.shape)
    drop = centre[:, None, None, 2] - z
    # Retain the strongest measured fall (or the rise on a climbing bank).
    # A single noisy sample along the road should not choose the bank.
    change = np.where(np.isfinite(drop), drop, 0.)
    relief = change.max(axis=2).clip(min=0.) + change.min(axis=2).clip(max=0.)
    return stations, median_filter(relief, size=(5, 1), mode='nearest')


def exposed_bank(left, right):
    """A clear drop takes priority over the usual outside of a bend."""
    if max(left, right) >= .65 and abs(left-right) >= .6:
        return -1 if left > right else 1
    return 0


def rail_overlap(reservations, side, start, stop):
    """Keep every span at least three metres from the ends of same-side rails."""
    return any(bank == side and start <= b + 3. and stop >= a - 3.
               for bank, a, b in reservations)


def clear_for_tape(track, placements, density, reservations):
    """Reserve only generated obstacles near likely ribbon runs before saving.

    Use the normal bend and drop priorities, without guessing the final crowd
    or camera positions. Cooking still tests every actual pole and span.
    """
    from math import atan2
    from scipy.spatial import cKDTree
    from stage_dressing import obstacles
    from native import contour_start_line
    from new_stage_cook import world_road

    road, _ = world_road(track)
    length = float(track.station[-1])
    start = contour_start_line(road) if road['contour_long_start'] else 16.
    runout = 25.
    if length >= 3041.:
        default = min(120., length - 3016.)
        runout = road.get('showcase_runout_m', road.get('authored_runout_m', default))
    finish = length - road.get('event_timing_runout_m', runout)
    _, tangent, xy = survey_frame(track)
    profile = bank_profile(track, 0., length)
    sites, samples = [], []

    def turn(s):
        a, b = (atan2(*tangent(t)[::-1]) for t in (s-14, s+14))
        return (np.degrees(b-a) + 180.) % 360. - 180.

    def reserve(s, side, spacing):
        stations = s + np.arange(-2, 3) * spacing
        if rail_overlap(reservations, side, stations[0], stations[-1]):
            return False
        sites.append((s, side, stations))
        return True

    plan_tape(start, finish, turn, density, [], reserve, profile)
    # Leave distinct wooded intervals between technical sites. The first
    # candidate in each neighbourhood is the strongest local bend or drop.
    separation = {'sparse': 220., 'auto': 140., 'dense': 95.}[density]
    selected = []
    for s, side, stations in sites:
        if any(abs(s-other) < separation for other in selected):
            continue
        offset = .5*np.max(np.interp(stations, track.station, track.width)) + 1.32
        poles = np.array([xy(t, side*offset) for t in stations])
        samples.extend(np.linspace(a, b, 10) for a, b in zip(poles, poles[1:]))
        selected.append(s)
    if not samples:
        return placements
    props = obstacles(placements, [])
    distance = cKDTree(np.vstack(samples)).query(props[:, :2])[0]
    # Allow the fitter a little lateral adjustment at the lip. Preserve
    # ordinary low ground cover, which produces no obstacle footprint.
    blocked = set(map(tuple, props[distance < props[:, 2]+.32, :2]))
    return [p for p in placements if (p['x'], p['y']) not in blocked]


def plan_tape(start, finish, turn, density, groups, fit, profile=None, *, paved=False, existing=()):
    """Fit barriers to real groups, then mark exposed edges and bend approaches."""
    if profile is None:
        profile = ([start, finish], np.zeros((2, 2)))
    stations, heights = profile
    placed = list(existing)

    def relief(s):
        return tuple(np.interp(s, stations, h) for h in heights.T)

    def try_run(goal, side, size=0):
        # Keep the native chain intact. Try narrower gaps on a paved
        # viewing bank before abandoning an otherwise suitable crowd.
        bend = abs(turn(goal))
        span = min(5.55, 4.45 + .08*size) if size else max(4., 5.55-.035*bend)
        shifts = (0, 3, -3, 6, -6)
        if paved and size:
            shifts += (1, -1, 2, -2, 4, -4, 5, -5, 7, -7, 8, -8, 9, -9)
        for spacing in (span, min(4.1, span-.25)):
            for shift in shifts:
                s = goal + shift
                if not start + 2*spacing + 2 <= s <= finish - 2*spacing - 2:
                    continue
                drop = exposed_bank(*relief(s))
                if size:
                    # Never move a barrier away from its spectators. Leave
                    # small clusters on the high bank out of a cliff section.
                    # Paved routes also test every pole against lane
                    # height. A short group on a low shelf is eligible.
                    if drop == -side and size < (3 if paved else 6):
                        continue
                    sides = (side,)
                elif drop:
                    # Search along the exposed edge if blocked. A marker on
                    # the uphill wall cannot delineate the opposite drop.
                    sides = (drop,)
                else:
                    sides = (side, -side)
                for bank in sides:
                    if any(sg == bank and abs(s-at) < 2*(spacing+step)+10
                           for at, sg, step in placed):
                        continue
                    if fit(s, bank, spacing):
                        placed.append((s, bank, spacing))
                        return True
        return False

    missed = 0
    for s, side, size in sorted(groups, key=lambda row: -row[2]):
        if start < s < finish and not any(side == sg and abs(s-at) < 11 for at, sg, _ in placed):
            if not try_run(s, side, size):
                missed += 1

    # Rank local peaks across the route instead of selecting one winner per
    # fixed interval. A barrier on the high bank does not mark a drop.
    sites = np.arange(start+13, finish-12, 4.)
    if not len(sites):
        return missed
    bends = np.array([turn(s) for s in sites])
    falls = np.array([relief(s) for s in sites])
    sides = np.array([exposed_bank(*v) for v in falls])
    score = np.minimum(abs(bends)/22., 2.) + np.clip(falls.max(axis=1)/2., 0., 2.)
    peaks = maximum_filter1d(score, size=9, mode='nearest')
    separation = {'sparse': 80., 'auto': 45., 'dense': 36.}[density]
    if paved:
        separation *= 2.
    for i in np.argsort(-score, kind='stable'):
        if score[i] < .6 or score[i] < peaks[i]:
            continue
        s, side = sites[i], sides[i]
        if any(abs(s-at) < separation and (not side or sg == side) for at, sg, _ in placed):
            continue
        try_run(s, side or (-1 if bends[i] > 0 else 1))

    # Cover remaining technical gaps. Prefer their most exposed bend, with
    # enough distance from the previous runs for a distinct visual cue.
    for i in np.argsort(-score, kind='stable'):
        if score[i] < .25:
            break
        s = sites[i]
        if any(abs(s-at) < separation*1.1 and (not sides[i] or sg == sides[i])
               for at, sg, _ in placed):
            continue
        try_run(s, sides[i] or (-1 if bends[i] > 0 else 1))
    return missed
