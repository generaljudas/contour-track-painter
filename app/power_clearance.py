"""Continuous vertical wire clearance over projected survey and driving triangles."""

import numpy as np


class Unsuitable(ValueError):
    """Reject this candidate without invalidating the survey."""


def _cross(p, q):
    return p[..., 0] * q[..., 1] - p[..., 1] * q[..., 0]


def _triangles(segments, surface):
    """Shortlist every face whose XY rectangle intersects a segment's XY rectangle."""
    index = surface.index
    lo = segments[:, :, :2].min(axis=1)
    hi = segments[:, :, :2].max(axis=1)
    keys = set()
    for (x0, y0), (x1, y1) in zip(
        np.floor(lo / index.cell_size).astype(int), np.floor(hi / index.cell_size).astype(int), strict=True
    ):
        keys.update((i, j) for i in range(x0, x1 + 1) for j in range(y0, y1 + 1))
    ids = set(index.large)
    for key in keys:
        ids.update(index.cells.get(key, ()))
    subset = np.fromiter(ids, dtype=np.intp)
    for offset in range(0, len(subset), 2048):
        face = subset[offset : offset + 2048]
        a, b = index.low[face], index.high[face]
        i, j = np.nonzero(
            (lo[:, 0, None] <= b[:, 0])
            & (hi[:, 0, None] >= a[:, 0])
            & (lo[:, 1, None] <= b[:, 1])
            & (hi[:, 1, None] >= a[:, 1])
        )
        if len(i):
            yield i, surface.surfaces[face[j]]


def _clip(segments, indices, triangles):
    """Clip each projected segment to its triangle via linear barycentric coordinates.

    Overlap in XY is an interval. A straight wire segment and planar surface give
    a linear vertical gap there, so both extrema occur at the clipped endpoints.
    """
    a = triangles[:, 0]
    b = triangles[:, 1] - a
    c = triangles[:, 2] - a
    det = _cross(b, c)
    valid = abs(det) >= 1e-12
    det[~valid] = 1.0
    delta = segments[indices] - a[:, None, :]
    u = _cross(delta, c[:, None, :]) / det[:, None]
    v = _cross(b[:, None, :], delta) / det[:, None]
    weights = np.stack((u, v, 1 - u - v), axis=2)
    start = weights[:, 0]
    slope = weights[:, 1] - start
    # All three weights must stay nonnegative. Parallel edges impose either
    # no limit or an empty interval. Include touches at shared edges.
    parallel = np.abs(slope) < 1e-13
    valid &= ~np.any(parallel & (start < -1e-10), axis=1)
    boundary = -start / np.where(parallel, 1.0, slope)
    low = np.where(slope > 1e-13, boundary, 0.0).max(axis=1).clip(min=0.0)
    high = np.where(slope < -1e-13, boundary, 1.0).min(axis=1).clip(max=1.0)
    valid &= low <= high + 1e-10
    gap = delta[:, :, 2] - u * b[:, 2, None] - v * c[:, 2, None]
    slope = gap[:, 1] - gap[:, 0]
    minimum = gap[:, 0] + np.minimum(low * slope, high * slope)
    return indices[valid], low[valid], high[valid], minimum[valid]


def measure(wires, ground, lane, road, margin):
    """Require support under every segment and use the highest face on overlaps."""
    ends = np.vstack([np.stack((w.paths[:, :-1], w.paths[:, 1:]), axis=2).reshape(-1, 2, 3) for w in wires])
    radius = max(w.radius for w in wires)
    intervals = []
    ground_gap = road_gap = lane_gap = float("inf")
    for surface in (ground, lane):
        for indices, triangles in _triangles(ends, surface):
            seg, left, right, gap = _clip(ends, indices, triangles)
            if not len(seg):
                continue
            intervals.append((seg + left, seg + right))
            gap = gap - radius
            ground_gap = min(ground_gap, float(gap.min()))
            if surface is lane:
                lane_gap = min(lane_gap, float(gap.min()))
                road_gap = min(road_gap, lane_gap)
            else:
                a = ends[seg, 0, :2]
                delta = ends[seg, 1, :2] - a
                centre = a + delta * ((left + right) * 0.5)[:, None]
                reach = np.linalg.norm(delta, axis=1) * (right - left) * 0.5
                # If any part might enter the verge, check the entire interval.
                near = road.query(centre)[0] <= margin + reach
                if near.any():
                    road_gap = min(road_gap, float(gap[near].min()))
    if not intervals:
        raise Unsuitable("A wire leaves surveyed ground.")
    # Translate the intervals on segment i from [0,1] to [i,i+1]. A single
    # union sweep detects holes, also between a bank and the driving mesh.
    starts, stops = map(np.concatenate, zip(*intervals))
    order = np.argsort(starts)
    tolerance = 1e-7
    if (
        starts[order[0]] > tolerance
        or stops.max() < len(ends) - tolerance
        or (starts[order[1:]] - np.maximum.accumulate(stops[order])[:-1] > tolerance).any()
    ):
        raise Unsuitable("A wire leaves surveyed ground.")
    return {
        "gap_m": ground_gap,
        "road_gap_m": road_gap if np.isfinite(road_gap) else None,
        "lane_gap_m": lane_gap if np.isfinite(lane_gap) else None,
    }
