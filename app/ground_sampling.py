"""Batched height queries against the same triangles used for placement."""
import numpy as np


def sample_heights(ground, xy, *, grades=None, gradients=None):
    """Sample the first containing triangle and optionally its rise per horizontal metre."""
    z = np.full(len(xy), np.nan)
    if grades is not None:
        grades.fill(np.nan)
    if gradients is not None:
        gradients.fill(np.nan)
    if not len(xy):
        return z
    index = ground.index
    cells = np.floor(xy / index.cell_size).astype(np.int64)
    order = np.lexsort((cells[:, 1], cells[:, 0]))
    sorted_cells = cells[order]
    changes = np.r_[0, np.flatnonzero(np.any(sorted_cells[1:] != sorted_cells[:-1], axis=1)) + 1, len(order)]
    for start, end in zip(changes[:-1], changes[1:]):
        ids = order[start:end]
        candidates = index.cells.get(tuple(sorted_cells[start]), [])
        if index.large:
            candidates = sorted(candidates + index.large)
        for triangle_id in candidates:
            if not len(ids):
                break
            points = xy[ids]
            within = np.all(points >= index.low[triangle_id], axis=1) & np.all(points <= index.high[triangle_id], axis=1)
            if not within.any():
                continue
            triangle = ground.surfaces[triangle_id]
            edge_ab, edge_ac = triangle[1] - triangle[0], triangle[2] - triangle[0]
            det = edge_ab[0]*edge_ac[1] - edge_ab[1]*edge_ac[0]
            if abs(det) < 1e-12:
                continue
            candidates_in_box = np.flatnonzero(within)
            offset = points[within] - triangle[0, :2]
            u = (offset[:, 0]*edge_ac[1] - offset[:, 1]*edge_ac[0]) / det
            v = (edge_ab[0]*offset[:, 1] - edge_ab[1]*offset[:, 0]) / det
            hit = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8)
            accepted = candidates_in_box[hit]
            z[ids[accepted]] = triangle[0, 2] + u[hit]*edge_ab[2] + v[hit]*edge_ac[2]
            if (grades is not None or gradients is not None) and len(accepted):
                # Match Ground.sample, including reversed winding and overlapping surfaces.
                nx = edge_ab[1]*edge_ac[2] - edge_ab[2]*edge_ac[1]
                ny = edge_ab[2]*edge_ac[0] - edge_ab[0]*edge_ac[2]
                if grades is not None:
                    grades[ids[accepted]] = np.hypot(nx, ny) / abs(det)
                if gradients is not None:
                    gradients[ids[accepted]] = (-nx/det, -ny/det)
            keep = np.ones(len(ids), dtype=bool)
            keep[accepted] = False
            ids = ids[keep]
    return z
