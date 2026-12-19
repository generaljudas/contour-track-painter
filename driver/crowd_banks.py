"""Additional spectator groups for the three community stage recipes only."""
import numpy as np
from scipy.spatial import cKDTree

from stage_dressing import SEED, escape_lane, spectator_height, survey_frame

# Measured along the timed road. Separate busy bends from quieter links.
RADIUS = 35
PEOPLE_PER_KM = 340


def highlights(track, start, finish):
    """Rank distinct turns and changes of pitch in metres along the route."""
    s = np.arange(start + 22, finish - 22)
    if not len(s):
        return

    def sample(delta):
        return np.column_stack([np.interp(s + delta, track.station, a) for a in track.points.T])

    def heading(delta):
        d = sample(delta + 3) - sample(delta - 3)
        return np.degrees(np.arctan2(d[:, 1], d[:, 0]))

    bend = (heading(22) - heading(-22) + 180) % 360 - 180
    # Difference between grades on the approach and exit. Flat straights
    # are deliberately left for the separate gap check.
    pitch = (2*sample(0)[:, 2] - sample(-18)[:, 2] - sample(18)[:, 2]) / 18
    score = np.maximum(abs(bend), 360 * abs(pitch))
    taken = np.zeros(len(s), bool)
    for i in np.argsort(-score, kind='stable'):
        if score[i] < 17:
            break
        if taken[i]:
            continue
        taken[max(0, i-55):i+56] = True
        target = 54 if score[i] >= 55 else 40 if score[i] >= 30 else 26
        yield s[i], (1 if bend[i] > 0 else -1), target


def quiet_stretches(start, finish, stations):
    """Break long empty stretches into short visits, keeping space between groups."""
    edges = sorted([start, finish, *(s for s in stations if start <= s <= finish)])
    for a, b in sorted(zip(edges, edges[1:]), key=lambda pair: pair[0] - pair[1]):
        if b-a < 76:
            break
        yield from np.linspace(a, b, int(np.ceil((b-a)/72)) + 1)[1:-1]


def fixed_sites(track, pavement, volumes, ribbons, runners):
    fixed = [v[:2] for v in volumes]
    for a, b in ribbons:
        fixed.extend(np.linspace(a[:2], b[:2], 14))
    for runner in runners:
        lane = escape_lane(track, pavement, runner['s'], runner['offset'])
        if lane is None:
            raise ValueError('Missing escape strip for a fitted runner.')
        fixed.extend(lane)
    return cKDTree(np.asarray(fixed).reshape(-1, 2))


def replay_clear(point, views):
    """Protect the entire cooked shot, including other legs of a switchback."""
    from replay_clearance import sight_edges, _eye_heights
    edges = sight_edges([[*point, .8, 2.48]], [])
    for eye, targets in views:
        if _eye_heights(eye[:2], targets, edges).max() > eye[2] + 1.e-6:
            return False
    return True


def supplement(track, start, finish, sizes, people, runners, poles, volumes, ribbons,
               views, clearance, excluded, pavement):
    """Fit whole standing groups after the original people, tape and runners."""
    rng = np.random.default_rng(SEED + 7)
    _, tangent, xy = survey_frame(track)
    fixed = fixed_sites(track, pavement, volumes, ribbons, runners)
    route = cKDTree(track.points[:, :2])
    cameras = [(np.minimum(shot.eye[:2], targets[:, :2].min(axis=0)),
                np.maximum(shot.eye[:2], targets[:, :2].max(axis=0)), shot.eye, targets)
               for shot, targets in views]
    along = [p['s'] for p in people]
    added = []
    # Bound both total workload and the number of people gathered at one turn.
    budget = int((finish-start) * PEOPLE_PER_KM / 1000) - len(along)

    def candidates(goal, side):
        # Stagger six rows behind the verge. A partially obstructed bank
        # can still fit a small group without moving any authored actor.
        row, col = np.indices((6, 33)).reshape(2, -1)
        s = goal + (col - 16)*1.12 + .51*(row % 2) + rng.uniform(-.06, .06, len(row))
        depth = 2.8 + row*1.07 + rng.uniform(-.16, .16, len(row))
        x = side * (np.interp(s, track.station, track.width)/2 + depth)
        valid = (s > start + 3) & (s < finish - 3) & ~excluded(s, side)
        for event in runners:
            if event['side'] == side:
                valid &= abs(s-event['s']) > 7
        for at, bank, offset in poles:
            if bank == side:
                valid &= (abs(s-at) > 11.7) | (abs(x) >= offset + 1.)
        s, x = s[valid], x[valid]
        if not len(s):
            return
        points = np.array([xy(a, b) for a, b in zip(s, x)])
        gap, segment = route.query(points)
        free = ((gap > track.width[segment]/2 + 1.25) & (clearance(points) > .05)
                & (fixed.query(points)[0] > 1.05))
        if added:
            free &= cKDTree(added).query(points)[0] > 1.05
        nearby = [(eye, targets) for low, high, eye, targets in cameras
                  if np.all(points.max(axis=0) + 1 >= low) and np.all(points.min(axis=0) - 1 <= high)]
        score = abs(s-goal) + 1.5*abs(x) + rng.uniform(0, 2, len(s))
        for i in np.argsort(score):
            if not free[i]:
                continue
            pt = points[i]
            # A tight inside corner can project onto a different leg. Check
            # the actual landing station as well as the requested station.
            station, _, _, _ = track.anchor(*pt)
            if abs(station-s[i]) > 2 or excluded(station, side):
                continue
            height = spectator_height(track, pt)
            if height is None:
                continue
            xyz = np.r_[pt, height]
            if not replay_clear(xyz, nearby):
                continue
            yaw = np.degrees(np.arctan2(*tangent(s[i])[::-1])) - side*(90 + rng.uniform(-6, 25))
            free &= np.linalg.norm(points-pt, axis=1) >= 1.
            yield s[i], x[i], xyz, (yaw + 180) % 360 - 180

    def audience(s):
        return sum(abs(s-p) <= RADIUS for p in along)

    def sites():
        bends = list(highlights(track, start, finish))
        yield from bends
        # A tight bend may have a cliff on the inside and a run-out on the
        # outside. Frame it from the approach and exit without lifting either veto.
        for s, side, target in bends:
            if target >= 40 and audience(s) < 12:
                for nearby in (s-54, s+54):
                    if start < nearby < finish:
                        yield nearby, side, 26
        for i, s in enumerate(quiet_stretches(start, finish, along)):
            yield s, (-1 if i % 2 else 1), 15

    for centre, inside, target in sites():
        if len(added) + min(sizes) > budget:
            break
        for shift, side in ((0, inside), (0, -inside), (-17, inside), (17, inside),
                            (-17, -inside), (17, -inside)):
            need = target - audience(centre)
            if need < 3:
                break
            limit = min(need + 3, budget-len(added))
            choices = rng.permutation(len(sizes))
            choices = [int(i) for i in choices if sizes[i] <= limit]
            if not choices:
                break
            largest = max(sizes[i] for i in choices)
            group = []
            for pose in candidates(centre + shift, side):
                group.append(pose)
                if len(group) >= largest:
                    break
            options = [i for i in choices if sizes[i] <= len(group)]
            if not options:
                continue
            # Prefer full-sized groups on open banks and use the four-person
            # templates only where the larger groups cannot stand together.
            index = next((i for i in options if sizes[i] > 4), options[0])
            group = sorted(group[:sizes[index]], key=lambda item: item[0])
            added.extend(point[:2] for _, _, point, _ in group)
            along.extend(s for s, _, _, _ in group)
            yield index, group
