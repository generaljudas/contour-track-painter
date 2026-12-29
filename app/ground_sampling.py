"""Batched vertical samples on the same ordered triangles used for placement."""

import threading
import weakref
from itertools import pairwise

import numpy as np

# Reserve a small auxiliary index only for repeated surveys. In particular, do
# not change the engine's 16 m grid, which also defines the foliage proposal area.
_STEP = 2.
_MAX_REFERENCES = 1 << 20
_MAX_BOX_PAIRS = 1 << 17
_CACHE = weakref.WeakKeyDictionary()
_LOCK = threading.Lock()


def _keys(x, y):
    return x * (1 << 32) + y


def _detail(index):
    """Map occupied 2 m cells to compact lists in original triangle order."""
    if index.large or not 0 < len(index.low) <= 300_000:
        return None
    low = np.floor(np.asarray(index.low, dtype=float) / _STEP)
    high = np.floor(np.asarray(index.high, dtype=float) / _STEP)
    if not (np.all(np.abs(low) < 2**29) and np.all(np.abs(high) < 2**29)):
        return None
    low, high = low.astype(np.int64), high.astype(np.int64)
    span = high - low + 1
    if span.min() < 1 or span.max() > 1024:
        return None
    width, height = span.T
    counts = width * height
    if counts.sum() > _MAX_REFERENCES:
        return None
    # Stable grouping is essential where faces overlap, including road seams.
    face = np.repeat(np.arange(len(low), dtype=np.int32), counts)
    cell = np.arange(len(face)) - np.repeat(np.cumsum(counts) - counts, counts)
    key = _keys(low[face, 0] + cell % width[face], low[face, 1] + cell // width[face])
    order = np.argsort(key, kind='stable')
    key = key[order]
    starts = np.r_[0, np.flatnonzero(key[1:] != key[:-1]) + 1, len(key)].astype(np.int32)
    if np.diff(starts).max() > 1024:
        return None
    return key[starts[:-1]], starts, face[order]


def _lookup(index, count):
    # The source engine indexes immutable bounds. Other adapters may provide
    # their own candidate order, so continue to use their exact cell lists.
    if count < 128:
        return None
    try:
        from triangle_index import TriangleIndex
    except ImportError:
        return None
    if type(index) is not TriangleIndex:
        return None
    with _LOCK:
        if index not in _CACHE and count >= 2048:
            _CACHE[index] = _detail(index)
        return _CACHE.get(index)


def _pairs(index, xy, found):
    detail = _lookup(index, len(xy))
    if detail is None:
        yield from _cell_pairs(index, xy, found)
        return
    keys, starts, triangles = detail
    for base in range(0, len(xy), 32768):
        rows = xy[base:base + 32768]
        x, y = np.floor(rows / _STEP).astype(np.int64).T
        query = _keys(x, y)
        bins = np.minimum(np.searchsorted(keys, query), len(keys) - 1)
        start = starts[bins]
        counts = np.where(keys[bins] == query, starts[bins + 1] - start, 0)
        if counts.sum() > 524288:
            # Too many overlapping faces for this group of queries.
            for point, face in _cell_pairs(index, rows, found[base:base + len(rows)]):
                yield point + base, face
            continue
        point = np.repeat(np.arange(len(rows)), counts)
        offset = np.arange(len(point)) - np.repeat(np.cumsum(counts) - counts, counts)
        face = triangles[start[point] + offset]
        x, y = rows[point].T
        keep = ((x >= index.low[face, 0]) & (x <= index.high[face, 0])
                & (y >= index.low[face, 1]) & (y <= index.high[face, 1]))
        yield point[keep] + base, face[keep]


def _cell_pairs(index, xy, found):
    """Short queries and large surfaces use bounded point by triangle boxes."""
    cells = np.floor(xy / index.cell_size).astype(np.int64)
    order = np.lexsort((cells[:, 1], cells[:, 0]))
    grouped = cells[order]
    changes = np.r_[0, np.flatnonzero(np.any(grouped[1:] != grouped[:-1], axis=1)) + 1, len(order)]
    points, faces, size = [], [], 0
    for start, end in pairwise(changes):
        local = index.cells.get(tuple(grouped[start]), [])
        if index.large:
            local = sorted(local + index.large)
        if not len(local):
            continue
        batch = max(1, _MAX_BOX_PAIRS // min(1024, len(local)))
        for i in range(start, end, batch):
            ids = order[i:min(end, i + batch)]
            for j in range(0, len(local), 1024):
                if j:
                    ids = ids[~found[ids]]
                    if not len(ids):
                        break
                q = xy[ids]
                x, y = q[:, 0, None], q[:, 1, None]
                group = np.asarray(local[j:j + 1024], dtype=np.intp)
                low, high = index.low[group], index.high[group]
                row, col = np.nonzero((x >= low[:, 0]) & (y >= low[:, 1])
                                      & (x <= high[:, 0]) & (y <= high[:, 1]))
                if len(row):
                    points.append(ids[row])
                    faces.append(group[col])
                    size += len(row)
                # Finish a split cell before revisiting any query point.
                if size >= 32768 or (len(local) > 1024 and size):
                    yield np.concatenate(points), np.concatenate(faces)
                    points, faces, size = [], [], 0
    if size:
        yield np.concatenate(points), np.concatenate(faces)


def _resolve(ground, xy, results, pairs):
    z, grades, gradients, found = results
    # Pairs for a query are contiguous, in the same order as Ground.sample.
    point, face = pairs
    if not len(point):
        return
    tri = ground.surfaces[face]
    a = tri[:, 0]
    ab = tri[:, 1] - a
    ac = tri[:, 2] - a
    det = ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]
    valid = np.abs(det) >= 1e-12
    det[~valid] = 1
    offset = xy[point] - a[:, :2]
    u = (offset[:, 0]*ac[:, 1] - offset[:, 1]*ac[:, 0])/det
    v = (ab[:, 0]*offset[:, 1] - ab[:, 1]*offset[:, 0])/det
    keep = np.flatnonzero(valid & (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8) & ~found[point])
    if not len(keep):
        return
    ids = point[keep]
    first = np.r_[True, ids[1:] != ids[:-1]]
    keep = keep[first]
    ids = point[keep]
    found[ids] = True
    z[ids] = a[keep, 2] + u[keep]*ab[keep, 2] + v[keep]*ac[keep, 2]
    if grades is not None or gradients is not None:
        nx = ab[keep, 1]*ac[keep, 2] - ab[keep, 2]*ac[keep, 1]
        ny = ab[keep, 2]*ac[keep, 0] - ab[keep, 0]*ac[keep, 2]
        if grades is not None:
            grades[ids] = np.hypot(nx, ny) / np.abs(det[keep])
        if gradients is not None:
            gradients[ids, 0] = -nx/det[keep]
            gradients[ids, 1] = -ny/det[keep]


def sample_heights(ground, xy, *, grades=None, gradients=None):
    """Sample the first containing triangle and optionally its rise per horizontal metre."""
    z = np.full(len(xy), np.nan)
    if grades is not None:
        grades.fill(np.nan)
    if gradients is not None:
        gradients.fill(np.nan)
    if len(xy):
        results = z, grades, gradients, np.zeros(len(xy), dtype=bool)
        for pairs in _pairs(ground.index, xy, results[3]):
            _resolve(ground, xy, results, pairs)
    return z
