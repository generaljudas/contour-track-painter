"""World-space wire and route measurements. Distances in the inputs are centimetres."""

from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree


@dataclass(frozen=True)
class Frame:
    position: np.ndarray
    rotation: np.ndarray
    scale: np.ndarray

    def apply(self, points):
        return (np.asarray(points) * self.scale) @ self.rotation.T + self.position

    def compose(self, child):
        if np.any(self.scale == 0) or np.any(child.scale == 0):
            raise ValueError("Collapsed support scale.")
        rotation = child.rotation
        if np.any(self.scale < 0):
            if np.ptp(abs(self.scale)) > 1e-6 and not np.allclose(rotation, np.eye(3)):
                raise ValueError("Unsupported nonuniform mirror and rotation.")
            reflect = np.diag(np.sign(self.scale))
            rotation = reflect @ rotation @ reflect
        return Frame(self.apply(child.position), self.rotation @ rotation, self.scale * child.scale)


@dataclass(frozen=True)
class Support:
    mesh: str
    position: np.ndarray
    sockets: dict[str, Frame]


@dataclass(frozen=True)
class Wire:
    source: tuple[int, int]
    name: str
    relative: Frame
    points: np.ndarray
    radius: float


def planar_cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def road_crossings(path, road, index):
    """Test every 2D segment intersection. Report vertical centreline separations."""
    # A candidate segment can start anywhere within half the wire length plus
    # the longest route sample interval of the horizontal midpoint.
    mid = (path[0, :2] + path[-1, :2]) * 0.5
    radius = np.linalg.norm(path[:, :2] - mid, axis=1).max() + index[1]
    rows = np.asarray(index[0].query_ball_point(mid, radius), dtype=int)
    if not len(rows):
        return []
    origin = path[:-1, None, :]
    delta = np.diff(path, axis=0)[:, None, :]
    start = road[rows]
    direction = road[rows + 1] - start
    diff = start - origin
    divisor = planar_cross(delta, direction)
    valid = np.abs(divisor) > 1e-8
    divisor = np.where(valid, divisor, 1.0)
    t = planar_cross(diff, direction) / divisor
    u = planar_cross(diff, delta) / divisor
    # Include shared vertices. A pair is counted only once and uses the lowest gap.
    mask = valid & (t >= 0) & (u >= 0) & (t <= 1) & (u <= 1)
    gap = origin[..., 2] + t * delta[..., 2] - (start[..., 2] + u * direction[..., 2])
    return gap[mask].tolist()


def sag(path):
    """Largest drop below the endpoint chord, projected onto horizontal progress."""
    span = path[-1] - path[0]
    length = np.linalg.norm(span[:2])
    if length < 1e-6:
        return float("nan")
    delta = path - path[0]
    t = delta[:, :2] @ span[:2] / length**2
    return max(0.0, float((t * span[2] - delta[:, 2]).max()))


def quantile(values, percentile):
    return round(float(np.percentile(values, percentile)), 3) if len(values) else ""


def analyse(key, supports, wires, road):
    names, points = [], []
    for idx, support in supports.items():
        for socket, pose in support.sockets.items():
            points.append(pose.position)
            names.append((idx, socket))
    index = cKDTree(points) if points else None
    segments = (cKDTree(road[:-1, :2]), np.linalg.norm(np.diff(road[:, :2], axis=0), axis=1).max())
    pairs = defaultdict(list)
    missing = ambiguous = same = external = named = displaced = mismatches = 0
    for wire in wires:
        if not wire.name:
            continue
        named += 1
        source = supports[wire.source].sockets[wire.name]
        path = source.compose(wire.relative).apply(wire.points)
        displaced += bool(np.linalg.norm(path[0] - source.position) > 0.1)
        candidates = index.query_ball_point(path[-1], 0.1)
        if not candidates:
            missing += 1
            continue
        if len(candidates) > 1:
            ambiguous += 1
            continue
        target, far = names[candidates[0]]
        if target == wire.source:
            same += 1
            continue
        mismatches += int(
            far.removesuffix("in").removesuffix("out") != wire.name.removesuffix("in").removesuffix("out")
        )
        external += int(target[0] != wire.source[0])
        pairs[tuple(sorted([wire.source, target]))].append(path)
    neighbours = defaultdict(set)
    for i, j in pairs:
        neighbours[i].add(j)
        neighbours[j].add(i)
    remaining = set(neighbours)
    sizes = []
    while remaining:
        pending = [remaining.pop()]
        size = 0
        while pending:
            node = pending.pop()
            size += 1
            other = neighbours[node] & remaining
            pending.extend(other)
            remaining -= other
        sizes.append(size)
    # Test a naive nearest-neighbour guess against observed links only.
    pole_ids = [idx for idx, support in supports.items() if "Pylon" in support.mesh]
    origins = np.asarray([supports[idx].position[:2] for idx in pole_ids])
    tested = wrong = ties = 0
    for i, idx in enumerate(pole_ids):
        if idx not in neighbours or len(pole_ids) < 2:
            continue
        distance = np.linalg.norm(origins - origins[i], axis=1)
        distance[i] = np.inf
        best = np.flatnonzero(distance <= distance.min() + 0.1)
        if len(best) > 1 or distance.min() < 0.1:
            ties += 1
            continue
        tested += 1
        wrong += int(pole_ids[best[0]] not in neighbours[idx])
    lengths, drops, grades, crossings, mixed = [], [], [], [], 0
    for (i, j), paths in pairs.items():
        mixed += int(supports[i].mesh != supports[j].mesh)
        gaps = [g for p in paths for g in road_crossings(p, road, segments)]
        if gaps:
            crossings.append(min(gaps) / 100)
        # One vote per pair. Exclude short internal links from span statistics.
        length = float(np.median([np.linalg.norm(p[-1, :2] - p[0, :2]) for p in paths]))
        if length >= 500:
            lengths.append(length / 100)
            drop = float(np.median([sag(p) for p in paths]))
            drops.append(drop / 100)
            grades.append(100 * drop / length)
    bundles = Counter(map(len, pairs.values()))
    answer = {
        "key": key,
        "wires": len(wires),
        "sockets": named,
        "unnamed": len(wires) - named,
        "missing": missing,
        "ambiguous": ambiguous,
        "same_support": same,
        "start_offset": displaced,
        "matched": sum(map(len, pairs.values())),
        "other_cell": external,
        "socket_mismatch": mismatches,
        "supports": len(neighbours),
        "networks": len(sizes),
        "largest": max(sizes, default=0),
        "pairs": len(pairs),
        "mixed": mixed,
        "single": bundles[1],
        "double": bundles[2],
        "triple": bundles[3],
        "more": sum(n for k, n in bundles.items() if k > 3),
        "junctions": sum(len(v) >= 3 for v in neighbours.values()),
        "nearest_tested": tested,
        "nearest_unconfirmed": wrong,
        "nearest_ties": ties,
        "spans": len(lengths),
        "crossings": len(crossings),
        "lowest_gap_m": round(min(crossings), 3) if crossings else "",
    }
    for title, values in [
        ("radius_cm", [w.radius for w in wires]),
        ("length_m", lengths),
        ("sag_m", drops),
        ("sag_pct", grades),
        ("crossing_m", crossings),
    ]:
        for p in (10, 50, 90):
            answer[f"{title}_{p}"] = quantile(values, p)
    return answer
