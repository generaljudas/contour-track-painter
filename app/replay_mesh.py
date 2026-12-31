"""Estimate painted scenery coverage on the car's path, in survey metres.

Each query has one camera and many target points. Return one flag per ray
regardless of how many overlapping triangles or instances it crosses.
"""

from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _slabs(eye, rays, low, high):
    """Intersect finite segments with boxes. A parallel ray inside a slab stays inside."""
    enter, leave = 0.0, 1.0
    for axis in range(3):
        lo = low[..., axis] - eye[..., axis]
        hi = high[..., axis] - eye[..., axis]
        speed = rays[..., axis]
        parallel = speed == 0.0
        divisor = np.where(parallel, 1.0, speed)
        a, b = lo / divisor, hi / divisor
        stationary = np.where((lo <= 0.0) & (hi >= 0.0), 0.0, np.inf)
        enter = np.maximum(enter, np.where(parallel, stationary, np.minimum(a, b)))
        leave = np.minimum(leave, np.where(parallel, 1.0, np.maximum(a, b)))
    return enter <= leave


class Mesh:
    """Share one hierarchy and one set of local UVs across all copies of a model."""

    def __init__(self, vertices, faces, *, uv=None, sections=None, alpha=None):
        self.faces = faces
        self.uv = uv
        self.sections = sections
        self.alpha = alpha
        triangles = vertices[faces]
        low, high = triangles.min(axis=1), triangles.max(axis=1)
        self.low, self.high = low, high
        centres = (low + high) / 2.0
        self.levels = []
        indices = np.arange(len(triangles))[None]
        while True:
            left = low[indices].min(axis=1)
            right = high[indices].max(axis=1)
            self.levels.append((left, right))
            if indices.shape[1] <= 12:
                break
            axis = (right - left).argmax(axis=1)
            order = np.argsort(centres[indices, axis[:, None]], axis=1, kind="stable")
            indices = np.take_along_axis(indices, order, axis=1)
            # All nodes in a level have the same width. Pad by repeating
            # one face. Ray results are a union, never a hit count.
            if indices.shape[1] % 2:
                indices = np.column_stack((indices, indices[:, -1]))
            indices = indices.reshape(2 * len(indices), -1)
        self.leaves = indices
        self.origin = triangles[:, 0].copy()
        b, c = triangles[:, 1] - self.origin, triangles[:, 2] - self.origin
        self.normal = np.cross(b, c)
        area2 = np.maximum(_dot(self.normal, self.normal), 1.0e-32)[:, None]
        self.u = np.cross(c, self.normal) / area2
        self.v = np.cross(self.normal, b) / area2

    def _pairs(self, eye, rays):
        ray = np.arange(len(rays))
        node = np.zeros(len(rays), dtype=int)
        for low, high in self.levels[1:]:
            child = 2 * node[:, None] + [0, 1]
            select, side = np.nonzero(_slabs(eye[ray, None], rays[ray, None], low[child], high[child]))
            if not len(select):
                return select, side
            ray, node = ray[select], child[select, side]
        indices = self.leaves[node]
        i, j = np.nonzero(_slabs(eye[ray, None], rays[ray, None], self.low[indices], self.high[indices]))
        return ray[i], indices[i, j]

    def blocked(self, eye, rays):
        """Two-sided triangles with nearest wrapped alpha, as in the preview swatches."""
        ray, face = self._pairs(eye, rays)
        delta = eye[ray] - self.origin[face]
        d, n = rays[ray], self.normal[face]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -_dot(delta, n) / _dot(d, n)
            point = delta + d * t[:, None]
            u = _dot(point, self.u[face])
            v = _dot(point, self.v[face])
        hit = (t > 1.0e-7) & (t < 1.0 - 1.0e-7) & (u >= -1.0e-9) & (v >= -1.0e-9) & (u + v <= 1.0 + 1.0e-9)
        ray, face = ray[hit], face[hit]
        opaque = np.ones(len(face), dtype=bool)
        if self.alpha is not None and len(face):
            uv = self.uv[self.faces[face]]
            at = uv[:, 0] + (uv[:, 1] - uv[:, 0]) * u[hit, None] + (uv[:, 2] - uv[:, 0]) * v[hit, None]
            slots = self.sections[face]
            for slot in np.unique(slots):
                texture = self.alpha(int(slot))
                if texture is not None:
                    take = slots == slot
                    h, w = texture.shape
                    x, y = (np.floor(at[take] * [w, h]).astype(int) % [w, h]).T
                    opaque[take] = texture[y, x] >= 90
        result = np.zeros(len(rays), dtype=bool)
        result[ray[opaque]] = True
        return result


def _overlap(eye, points, centre, extent):
    """Reject boxes outside the ray bundle in axes aligned to its longest segment."""
    delta = points - eye
    x, y, z = delta[np.argmax(_dot(delta, delta))]
    axes = np.array([[x, y, z], [y, -x, 0.0], [x * z, y * z, -x * x - y * y]]).T
    proj = delta @ axes
    low = np.minimum(0.0, proj.min(axis=0))
    high = np.maximum(0.0, proj.max(axis=0))
    gap = np.abs((centre - eye) @ axes - (low + high) * 0.5)
    return (gap <= extent @ np.abs(axes) + (high - low) * 0.5 + 1.0e-7).all(axis=1)


class RayScene:
    """Trace through a final scene without expanding the instanced geometry."""

    def __init__(self, positions, matrices, models, bounds, load):
        self.positions, self.models = positions, models
        self.load = lru_cache(24)(load)
        low, high = bounds[:, 0], bounds[:, 1]
        centres = (low + high) * 0.5
        extent = (high - low) * 0.5
        self.low, self.high = low, high
        self.centres = positions + np.einsum("ni,nij->nj", centres[models], matrices)
        self.extent = np.einsum("ni,nij->nj", extent[models], np.abs(matrices)) + 1.0e-7
        # Native instances use row vectors and may contain nonuniform scales.
        self.inverse = np.linalg.inv(matrices)
        self.tree = cKDTree(self.centres[:, :2])
        # A handful of kilometre-wide background meshes must not expand
        # every local ray query to include hundreds of thousands of shrubs.
        radius = self.extent[:, :2].max(axis=1)
        self.large = np.flatnonzero(radius > 64.)
        self.radius = radius[radius <= 64.].max(initial=0.0)

    def _near(self, eye, points):
        low = np.minimum(eye, points.min(axis=0))
        high = np.maximum(eye, points.max(axis=0))
        middle = (low + high) / 2.0
        size = high - middle
        ids = np.asarray(self.tree.query_ball_point(middle[:2], self.radius + size[:2].max(), p=np.inf), int)
        if len(self.large):
            ids = np.union1d(ids, self.large)
        keep = (np.abs(self.centres[ids] - middle) <= self.extent[ids] + size).all(axis=1)
        ids = ids[keep]
        return ids[_overlap(eye, points, self.centres[ids], self.extent[ids])]

    def _trace(self, eye, points, mask, rays, ids):
        matrix = self.inverse[ids]
        local = np.einsum("ni,nij->nj", eye - self.positions[ids], matrix)
        delta = np.einsum("ni,nij->nj", points[rays] - eye, matrix)
        models = self.models[ids]
        keep = _slabs(local, delta, self.low[models], self.high[models])
        for model in np.unique(models[keep]):
            candidates = np.flatnonzero(keep & (models == model) & ~mask[rays])
            if not len(candidates):
                continue
            mesh = self.load(int(model))
            if mesh is None:
                mask[rays[candidates]] = True
                continue
            batch = min(1536, max(1, 4_000_000 // len(mesh.faces)))
            for i in range(0, len(candidates), batch):
                tests = candidates[i : i + batch]
                hit = mesh.blocked(local[tests], delta[tests])
                mask[rays[tests[hit]]] = True

    def blocked(self, eye, points):
        """Union all estimated obstructions, preserving the input's sample grid."""
        eye, points = np.asarray(eye, dtype=float), np.asarray(points, dtype=float)
        result = np.zeros(points.shape[:-1], dtype=bool)
        if not result.size or not len(self.positions):
            return result
        mask, points = result.ravel(), points.reshape(-1, 3)
        nearby = self._near(eye, points)
        for start in range(0, len(nearby), 2048):
            pool = nearby[start : start + 2048]
            low, high = self.centres[pool] - self.extent[pool], self.centres[pool] + self.extent[pool]
            rays, ids, count = [], [], 0
            for i in range(0, len(points), 96):
                group = points[i : i + 96]
                take = np.flatnonzero(_overlap(eye, group, self.centres[pool], self.extent[pool]))
                if not len(take):
                    continue
                row, col = np.nonzero(_slabs(eye, (group - eye)[:, None], low[take], high[take]))
                if len(row):
                    rays.append(row + i)
                    ids.append(pool[take[col]])
                    count += len(row)
                    # Bound scratch space even when many placements overlap
                    # or a close camera sits under a very dense canopy.
                    if count >= 24_576:
                        self._trace(eye, points, mask, np.concatenate(rays), np.concatenate(ids))
                        rays, ids, count = [], [], 0
            if rays:
                self._trace(eye, points, mask, np.concatenate(rays), np.concatenate(ids))
        return result
