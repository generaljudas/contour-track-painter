"""Choose sparse runs on surveyed ground and verify the whole line before accepting any pole."""

import itertools
import math

import numpy as np
import power_lines as lines
from scipy.spatial import cKDTree


def palettes(forest, library):
    """Models with only incoming sockets belong at the last pole."""
    banks = [lines.WOODS_THREE, lines.WOODS_ONE] if forest else [lines.DRY_THREE, lines.DRY_ONE]
    choices = []
    for bank in banks:
        end = [m for m in bank if m in library]
        through = [m for m in end if m not in lines.WOODS_END]
        if through:
            choices.append((through, end))
    return choices


def roadside(track, stations, signed_offsets):
    def interpolate(value):
        return np.column_stack([np.interp(stations, track.station, v) for v in np.asarray(value)[:, :2].T])

    road = interpolate(track.points)
    right = interpolate(track.road["road_right"])
    right /= np.maximum(0.001, np.linalg.norm(right, axis=1))[:, None]
    return road + signed_offsets[:, None] * right


def along(survey, site, rng, forest):
    """Follow one bank through a shallow bend or on an oblique approach."""
    steps = int(rng.choice([1, 2, 3, 4], p=[0.12, 0.53, 0.27, 0.08]))
    typical = rng.uniform(23.0, 43.0) if forest else rng.uniform(33.0, 66.0)
    gaps = rng.uniform(0.83, 1.18, steps) * min(typical, 126.0 / steps)
    stations = np.r_[0.0, np.cumsum(gaps)]
    stations += site.station - stations[steps // 2]
    if stations[0] < survey.start or stations[-1] > survey.end:
        return None
    offsets = site.offset + rng.uniform(-1.8, 1.8, len(stations))
    offsets[steps // 2] = site.offset
    q = roadside(survey.track, stations, site.side * offsets)
    return q if rng.random() < 0.5 else q[::-1]


def change_banks(survey, site, rng, forest):
    """Cross on the diagonal with an approach or departure along one or both banks."""
    approach = rng.random() < 0.62
    exit_bank = not approach or rng.random() < 0.45
    other = rng.uniform(11.7, 17.5)
    width = site.offset + other
    traverse = max(38.0, width * rng.uniform(1.3, 1.85))
    if math.hypot(width, traverse) > 81.0:
        return None
    stations = [0.0, traverse]
    offsets = [site.offset, -other]
    reach = 34.0 if forest else 46.0
    if approach:
        stations.insert(0, -rng.uniform(23.0, reach))
        offsets.insert(0, site.offset + rng.uniform(0.0, 2.5))
    if exit_bank:
        stations.append(traverse + rng.uniform(23.0, reach))
        offsets.append(-other - rng.uniform(0.0, 2.5))
    stations = site.station + np.asarray(stations) * rng.choice([-1, 1])
    if stations.min() < survey.start or stations.max() > survey.end:
        return None
    return roadside(survey.track, stations, site.side * np.asarray(offsets))


def across(site, rng):
    """Cross obliquely with a support off the road on each side."""
    angle = site.yaw + rng.uniform(-0.63, 0.63)
    delta = np.array([math.cos(angle), math.sin(angle)])
    length = (site.offset + rng.uniform(12.0, min(29.0, max(14.0, site.depth)))) / math.cos(angle - site.yaw)
    if length > 77:
        return None
    return np.stack([site.xy, site.xy + length * delta])


def directions(xy):
    segments = np.diff(xy, axis=0)
    length = np.linalg.norm(segments, axis=1)
    if length.min() < 12.0 or length.max() > 85.0 or length.sum() > 155.0:
        return None
    segments /= length[:, None]
    # Keep anchors facing forwards. Avoid kinks, U-turns and sharp return arms.
    if (segments @ segments.T).min() < 0.76:
        return None
    axes = np.vstack([segments[0], segments[:-1] + segments[1:], segments[-1]])
    return np.arctan2(axes[:, 1], axes[:, 0])


def compose(survey, site, library, forest, rng):
    from landmark_layout import Group

    banks = palettes(forest, library)
    if not banks:
        return None
    # A short crossing succeeds much more often than a long chain in the same
    # search budget. Give most ground to the longer, less conspicuous runs.
    draw = rng.random()
    cross = draw < 0.23
    if draw < (0.035 if forest else 0.05):
        xy = across(site, rng)
    elif cross:
        xy = change_banks(survey, site, rng, forest)
    else:
        xy = along(survey, site, rng, forest)
    if xy is None or not survey.clear(xy, 0.25, hard=True).all():
        return None
    heading = directions(xy)
    if heading is None:
        return None
    # Prefer three conductors. Lower single-wire models are most effective on the same bank.
    primary = len(banks) == 1 or rng.random() < (0.88 if cross else (0.74 if forest else 0.68))
    through, end = banks[0 if primary else 1]
    group = Group(site, "power")
    poles = []
    for i, (point, yaw) in enumerate(zip(xy, heading, strict=True)):
        choices = end if i == len(xy) - 1 else through
        if i == len(xy) - 1 and len(choices) > len(through):
            choices = [p for p in end if p not in through]
        path = choices[int(rng.integers(len(choices)))]
        z = group.put(survey, path, point, yaw)
        if z is None:
            return None
        poles.append(lines.support(group.pieces[-1], z))
    try:
        spans = [lines.span(a, b, site.key, k) for k, (a, b) in enumerate(itertools.pairwise(poles))]
        status = lines.clearance(
            spans,
            survey.track.ground,
            survey.road,
            survey.edge,
            lane=survey.lane,
            verge=survey.verge,
            hands=survey.hands,
            manual=survey.manual,
        )
    except lines.Unsuitable:
        return None
    if cross and (status["lane_gap_m"] is None or not status["near_centre"]):
        return None
    group.line = cKDTree(np.vstack([lines.samples(s).reshape(-1, 3)[:, :2] for s in spans]))
    group.wires = dict(
        status,
        spans=len(spans),
        conductors=len(spans[0].paths),
        length_m=round(sum(s.width for s in spans), 2),
    )
    return group
