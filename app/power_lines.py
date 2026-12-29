"""Opt-in power line geometry. All coordinates are survey metres until encoding."""

import math
import re
import struct
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from power_clearance import Unsuitable, measure

_GREECE = "/Game/Props/GreeceProps/GrePylon"
_MONTE = "/Game/Props/MonteCarloProps/MonPylonB/SM_MonPylonB"
DRY_THREE = tuple(_GREECE + "B/SM_GrePylonB" + n for n in ("2", "7"))
DRY_ONE = tuple(_GREECE + "C/SM_GrePylonC" + n for n in ("1", "2"))
WOODS_THROUGH = _MONTE + "4"
WOODS_END = (_MONTE + "8", _MONTE + "9")
WOODS_THREE = (WOODS_THROUGH, *WOODS_END)
WOODS_ONE = tuple(_MONTE + n for n in ("1", "11", "12", "15"))
DRY = frozenset((*DRY_ONE, *DRY_THREE))
WOODS = frozenset((*WOODS_ONE, *WOODS_THREE))
POLES = DRY | WOODS
MATERIAL = "/Game/Props/Utilities/MI_ElectricCable"
PATTERN = re.compile(
    r"^((?:welsh-forest-v2-(?:munster-)?|greece-soft-fill-v2-[is]-)site1-[qv][0-9a-f]{8}-power-([0-9a-f]{16})-)([0-4])$"
)
SOCKET_CLASS = 7800580028108262897
MIN_GAP = 5.0
ROAD_GAP = 6.35
MAX_OFFSET = 2.0


def split_id(key):
    """A copied or hand-placed pole without the original group ID stands alone."""
    return PATTERN.fullmatch(key) if isinstance(key, str) and "-power-" in key else None


def connected(rows):
    """Each surviving consecutive run is independent. Never bridge a deleted pole."""
    groups = defaultdict(dict)
    for row in rows:
        match = split_id(row["id"])
        if match:
            number = int(match[3])
            if number in groups[match[1]]:
                raise ValueError("A power line contains the same support twice.")
            groups[match[1]][number] = row
    for key, pieces in groups.items():
        run = []
        for number in range(max(pieces) + 2):
            if number in pieces:
                run.append(pieces[number])
            elif run:
                yield key, run
                run = []


def ports(path, start):
    if path in DRY_ONE:
        return ("Socket1",)
    if path in WOODS_ONE:
        return ("Socket3",)
    if path not in POLES or (path in WOODS_END and start):
        raise ValueError("Use a through pole before the last power-line support.")
    return tuple("Socket" + str(n) + ("out" if start else "in") for n in (1, 2, 3))


def checked_sockets(path, rows):
    expected = set(ports(path, False))
    if path not in WOODS_END:
        expected.update(ports(path, True))
    if not isinstance(rows, dict) or expected != set(rows):
        raise ValueError("Socket names changed on " + path)
    result = {}
    for name, value in rows.items():
        point = np.asarray(value)
        if (
            point.shape != (3,)
            or point.dtype.kind not in "fiu"
            or not np.isfinite(point).all()
            or np.max(abs(point[:2])) > MAX_OFFSET
            or not 6 < point[2] < 11
        ):
            raise ValueError("Unexpected power-line socket on " + path)
        result[name] = point.astype(float)
    return result


@lru_cache(maxsize=16)
def local_sockets(path):
    """Read only support points from the installed static mesh package."""
    import project
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    if path not in POLES or project.game().build != "26756580":
        raise ValueError("Use the supported game build and a compatible power-line model.")
    pk = Package(project.game().read("acr/Content/" + path[6:] + ".uasset"))
    data = {}
    for e in pk.exports:
        if e.class_index != SOCKET_CLASS:
            continue
        reader = Reader(pk.export_bytes(e))
        fields = reader.header()
        if fields not in ([0, 1], [0, 1, 2]):
            raise ValueError("Unexpected support socket layout on " + path)
        name = reader.fname(pk.names)
        if name in data:
            raise ValueError("Repeated socket " + name)
        # Orientation can follow the insulator. Only its origin is the endpoint.
        data[name] = np.array(struct.unpack("<3d", reader.raw(24))) / 100.0
    return checked_sockets(path, data)


_profile = ContextVar("line_profile", default=None)


@contextmanager
def measured(sockets):
    """Bind a validated offline table to this study only. Never fall back to the game."""
    state = _profile.set(sockets)
    try:
        yield
    finally:
        _profile.reset(state)


def socket_points(item, start):
    path = item["asset"]
    profile = _profile.get()
    sockets = local_sockets(path) if profile is None else profile[path]
    points = np.array([sockets[name] for name in ports(path, start)])
    return points * item["scale"] @ item["axes"] + item["position"]


@dataclass(frozen=True)
class Span:
    paths: np.ndarray  # wires, ring centres, xyz
    radius: float
    drop: float
    width: float


def axes(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])


def support(row, height):
    return dict(row, position=np.array([row["x"], row["y"], height]), axes=axes(row["angle"]))


def span(a, b, key, ordinal):
    """Use the actual mounting points. Sag is shared by parallel wires on the span."""
    source, target = a["asset"], b["asset"]
    compatible = (DRY_ONE, DRY_THREE, WOODS_ONE, WOODS_THREE)
    if not any(source in group and target in group for group in compatible):
        raise ValueError("Choose matching poles with the same wiring arrangement.")
    delta = np.asarray(b["position"]) - np.asarray(a["position"])
    length = np.linalg.norm(delta[:2])
    if not 10 <= length <= 88 or abs(delta[2]) > length * 0.46:
        raise Unsuitable("Power poles are too close, too far apart or on a steep slope.")
    for row in (a, b):
        if not 0.85 <= row["scale"] <= 1.12:
            raise ValueError("Keep power pole scales between 85% and 112%.")
        if not np.isfinite(row["axes"]).all() or np.dot(row["axes"][0][:2], delta[:2]) < length * 0.68:
            raise ValueError("Turn the power poles along the line.")
    starts, ends = socket_points(a, True), socket_points(b, False)
    width = float(np.median(np.linalg.norm((ends - starts)[:, :2], axis=1)))
    radius = 0.012 if source in DRY else 0.017
    fraction = 0.022 + 0.012 * (((key >> (ordinal * 11)) & 2047) / 2047)
    drop = min(2.25, width * fraction)
    steps = max(10, 2 * math.ceil(width / 10))
    t = np.linspace(0.0, 1.0, steps + 1)
    paths = starts[:, None] + t[None, :, None] * (ends - starts)[:, None]
    paths[:, :, 2] -= 4 * drop * t * (1 - t)
    if not np.isfinite(paths).all():
        raise ValueError("Non-finite overhead line.")
    for i in range(len(paths)):
        for j in range(i):
            # Closest approach including the interior of each pair of segments.
            offset = paths[i] - paths[j]
            step = np.diff(offset, axis=0)
            where = -(step * offset[:-1]).sum(1) / np.maximum((step * step).sum(1), 1e-15)
            near = offset[:-1] + step * np.clip(where, 0, 1)[:, None]
            if np.min(np.linalg.norm(near, axis=1)) < 0.19:
                raise ValueError("The wires cross. Check pole angles and order.")
    return Span(paths, radius, drop, width)


def chain(items):
    keys = [split_id(p["id"]) for p in items]
    if (
        not 2 <= len(items) <= 5
        or not all(keys)
        or any(x[1] != keys[0][1] or int(x[3]) != int(keys[0][3]) + i for i, x in enumerate(keys))
    ):
        raise ValueError("Expected a consecutive run of power poles.")
    return [
        span(a, b, int(key[2], 16), int(key[3]))
        for a, b, key in zip(items[:-1], items[1:], keys[:-1], strict=True)
    ]


def section_geometry(spans):
    """Sweep four-sided tubes in survey metres with a UV seam along the top."""
    xyz, normals, tangents, uv, triangles = [], [], [], [], []
    offset = 0
    for wire in spans:
        for path in wire.paths:
            forward = np.gradient(path, axis=0)
            forward /= np.linalg.norm(forward, axis=1)[:, None]
            side = np.column_stack((-forward[:, 1], forward[:, 0], np.zeros(len(path))))
            side /= np.linalg.norm(side, axis=1)[:, None]
            up = np.cross(forward, side)
            ring = np.stack((up, side, -up, -side, up), axis=1)
            xyz.append((path[:, None, :] + wire.radius * ring).reshape(-1, 3))
            normals.append(ring.reshape(-1, 3))
            tangents.append(np.repeat(forward, 5, axis=0))
            distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
            layer = np.column_stack((np.repeat(distance * 2, 5), np.tile(np.linspace(0, 1, 5), len(path))))
            uv.append(np.stack((layer, np.zeros_like(layer)), axis=1))
            starts = np.arange((len(path) - 1) * 5).reshape(-1, 5)[:, :4].reshape(-1, 1)
            triangles.append((starts + [0, 5, 1, 5, 6, 1] + offset).reshape(-1, 3))
            offset += 5 * len(path)
    if not xyz:
        raise ValueError("At least one power-line span is required.")
    return tuple(np.concatenate(parts) for parts in (xyz, triangles, normals, tangents, uv))


def samples(wire, interval=0.5):
    """Subdivide the exact piecewise-linear tube axis, including its real low points."""
    distance = np.linalg.norm(np.diff(wire.paths[:, :, :2], axis=1), axis=2).max()
    n = max(1, math.ceil(distance / interval))
    step = np.arange(n)[None, None, :, None] / n
    points = wire.paths[:, :-1, None] + step * np.diff(wire.paths, axis=1)[:, :, None]
    return np.concatenate((points.reshape(len(wire.paths), -1, 3), wire.paths[:, -1:]), axis=1)


def lane_surface(track):
    """Ground intentionally omits the driving surface for vegetation painting."""
    from scene import Ground

    return Ground(
        {
            "centre": track.road["centre"],
            "station": track.road["station"],
            "terrain": {"lane": track.road["driving_mesh"]},
        }
    )


def clearance(wires, ground, road, edge, *, lane, verge=0.0, hands=None, manual=None):
    """Conservative gaps to measured terrain, all road branches and protected objects."""
    result = measure(wires, ground, lane, road, edge + max(2.0, verge) + 0.5)
    if result["gap_m"] < MIN_GAP or (result["road_gap_m"] is not None and result["road_gap_m"] < ROAD_GAP):
        raise Unsuitable("A power line would be too low above the ground or road.")
    q = np.vstack([samples(w).reshape(-1, 3) for w in wires])
    if hands is not None:
        # Include half of the longest 0.5 m interval in the reserve.
        nearby = hands.query_ball_point(q[:, :2], manual[:, 2].max() + 1.25)
        for p, ids in zip(q, nearby, strict=True):
            if ids and np.any(np.linalg.norm(manual[ids, :2] - p[:2], axis=1) < manual[ids, 2] + 1.25):
                raise Unsuitable("A power line conflicts with hand-painted scenery.")
    result["near_centre"] = bool(road.query(q[:, :2])[0].min() <= 0.8)
    return result


def checked_run(run, track, road, edge, verge, lane):
    """Recheck edited poles and wires in both the Driver preview and the cooker."""
    if any(item["asset"] not in POLES for item in run):
        raise ValueError("A tagged pole was replaced with an incompatible asset.")
    xy = np.asarray([item["position"][:2] for item in run])
    if (road.query(xy)[0] < edge + max(6.0, verge + 0.35)).any():
        raise ValueError("Move the support away from the road and its verge.")
    if len(run) == 1:
        return [], {}
    spans = chain(run)
    return spans, clearance(spans, track.ground, road, edge, lane=lane, verge=verge)
