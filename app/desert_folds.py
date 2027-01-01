"""Round isolated wall creases on Forest Gravel and Desert Gravel soil meshes.

All calculations here are in metres. The original survey, lane, gravel blend,
outer rim and baked physics remain the reference for every subsequent build.
"""
from copy import copy
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree


VERSION = 2
MAX_SHIFT = .38
MAX_INSERTS = 32000


def _length(v):
    return np.linalg.norm(v, axis=-1)


def _edges(faces):
    pairs = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    a, b = pairs.astype(np.int64).T
    _, first, index, count = np.unique((a << 32) + b, return_index=True, return_inverse=True,
                                       return_counts=True)
    return pairs[first], index.reshape(-1, 3), count


def _areas(xyz, faces):
    a, b, c = xyz[faces].transpose(1, 0, 2)
    return np.cross(b-a, c-a)


def _creases(p, f, lane):
    """Find steep, long, rising shared edges with an abrupt change of normal."""
    pairs, index, count = _edges(f)
    start = (np.cumsum(count)-count)[count == 2]
    order = index.ravel().argsort()//3
    left, right = order[start], order[start+1]
    pairs = pairs[count == 2]
    normals = _areas(p, f)
    normals /= _length(normals)[:, None]
    cosine = np.sum(normals[left]*normals[right], axis=1)
    incline = np.minimum(normals[left, 2], normals[right, 2])
    edge = p[pairs[:, 0]]-p[pairs[:, 1]]
    span = _length(edge)

    def cos(angle):
        return np.cos(np.radians(angle))

    # A horizontal ridge, even a sharp one, cannot trigger the filter.
    hard = (cosine < cos(35)) & (incline < cos(48))
    long = (cosine < cos(23)) & (incline < cos(55)) & (span >= 4.5)
    mask = (hard | long) & (span >= 2.5) & (abs(edge[:, 2]) >= 1.55)
    ids = np.flatnonzero(mask)
    mid = p[pairs[ids]].mean(axis=1)
    _, near = cKDTree(lane[:, :2]).query(mid[:, :2])
    mask[ids] &= mid[:, 2] > lane[near, 2]+1.5
    # Round the ends too. Stopping exactly at the last vertical edge can
    # leave a conspicuous straight crease at the foot of the wall.
    ends = np.zeros(len(p), bool)
    ends[pairs[mask]] = True
    linked = ends[pairs].any(axis=1) & (cosine < cos(27)) & (incline < cos(45)) & (span > 1.6)
    return pairs[mask | linked], int(mask.sum())


def _split(points, faces, field, budget):
    """Bisect a shared edge on both sides or neither, keeping the perimeter fixed."""
    edges, index, count = _edges(faces)
    mid = points[edges].mean(axis=1)
    length = _length(points[edges[:, 0], :2]-points[edges[:, 1], :2])
    distance = field.query(mid[:, :2])[0]
    take = (count == 2) & (length > .45) & (distance < 1.8+.52*length)
    if take.sum() > budget:
        # Spend the last level on the coarsest remaining spans near the folds.
        ids = np.flatnonzero(take)
        priority = length[ids]/(1.+distance[ids])
        take[ids[np.argsort(-priority, kind='stable')[budget:]]] = False
    if not take.any():
        return points, faces
    where = np.full(len(edges), -1)
    where[take] = np.arange(len(points), len(points)+take.sum())
    points = np.vstack((points, mid[take]))
    split = where[index]
    number = (split >= 0).sum(axis=1)
    groups = [faces[number == 0]]
    for k in (1, 2, 3):
        vertices, mids = faces[number == k], split[number == k]
        if k < 3:
            # Rotate so AB (or AB and BC) are split. Never reverse winding.
            turn = np.argmax(mids >= 0, axis=1) if k == 1 else np.argmin(mids, axis=1)+1
            col = (turn[:, None]+np.arange(3)) % 3
            vertices, mids = (np.take_along_axis(m, col, axis=1) for m in (vertices, mids))
        a, b, c = vertices.T
        x, y, z = mids.T
        if k == 1:
            groups.extend((np.c_[a, x, c], np.c_[x, b, c]))
        elif k == 2:
            # Prefer the shorter diagonal across the remaining quadrilateral.
            alt = _length(points[a, :2]-points[y, :2]) < _length(points[c, :2]-points[x, :2])
            groups.extend((np.c_[x, b, y], np.c_[a, x, np.where(alt, y, c)],
                           np.c_[np.where(alt, a, x), y, c]))
        else:
            groups.extend((np.c_[a, x, z], np.c_[x, b, y], np.c_[z, y, c], np.c_[x, y, z]))
    return points, np.vstack(groups)


def _smooth(p, faces, field):
    """Mean value coordinates reproduce a sloping plane even on irregular fans."""
    i = faces.ravel()
    j = np.roll(faces, -1, axis=1).ravel()
    k = np.roll(faces, 1, axis=1).ravel()
    a, b = p[j, :2]-p[i, :2], p[k, :2]-p[i, :2]
    x, y = _length(a), _length(b)
    cross = a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0]
    if np.any(cross <= 0.):
        raise ValueError('Refined soil contains an inverted triangle.')
    tan = cross/(x*y+np.sum(a*b, axis=1))
    matrix = coo_matrix((np.r_[tan/x, tan/y], (np.r_[i, i], np.r_[j, k])),
                        shape=(len(p), len(p))).tocsr()
    weights = matrix @ np.ones(len(p))
    spacing2 = np.bincount(i, tan*(x+y), minlength=len(p))/weights
    t = np.clip((2.-field.query(p[:, :2])[0])/1.25, 0., 1.)
    fade = t*t*(3.-2.*t)
    edges, _, count = _edges(faces)
    fade[edges[count != 2]] = 0.
    # About 42 cm of horizontal blur at the crease. Limit every step to
    # a convex combination and the total correction to the original wall.
    steps = 12
    rate = np.minimum(.76, 2*.42**2/(spacing2*steps))*fade
    original = p[:, 2]
    z = original.copy()
    for _ in range(steps):
        z += rate*((matrix @ z)/weights-z)
        z = np.clip(z, original-MAX_SHIFT, original+MAX_SHIFT)
    return z-original, fade


@dataclass
class Patch:
    replaced: np.ndarray
    points: np.ndarray
    faces: np.ndarray
    normals: np.ndarray
    dz: np.ndarray
    report: dict
    original: np.ndarray

    def insert(self, ground, faces, normals, alpha, uv):
        """Retain native coordinates at every join, including duplicate survey rows."""
        added = np.zeros(len(self.points), dtype=ground.dtype)
        added['position'] = self.points*100.
        n = len(self.original)
        source = ground['position'][self.original]
        added['position'][:n, :2] = source[:, :2]
        fixed = self.dz[:n] == 0
        added['position'][:n, 2][fixed] = source[fixed, 2]
        keep = np.ones(len(faces), bool)
        keep[self.replaced] = False
        final = np.vstack((faces[keep], self.faces[:, [0, 2, 1]]+len(ground)))
        return (np.concatenate((ground, added)), final, np.vstack((normals, self.normals)),
                np.r_[alpha, np.ones(len(added))], np.vstack((uv, np.zeros((len(added), uv.shape[1])))))

    def support(self):
        """Index only the changed triangles. The base of each shift is the old plane."""
        from camber_scenery import Ground

        original = self.points.copy()
        original[:, 2] -= self.dz
        result = Ground.__new__(Ground)
        result._index(original[self.faces], self.dz[self.faces])
        return result

    def seat(self, records, outputs, dressing, extras):
        """Fit encoded anchors locally with the same rules as a banked road."""
        from collections import Counter
        from hashlib import sha256
        from camber_scenery import dress

        shifts = self.support()
        # One bounding box per small group of nearby wall triangles. Do not
        # decode an entire stage to move the plants over a single short wall.
        centres = self.points[self.faces, :2].mean(axis=1)
        keys, group = np.unique(np.floor(centres/16.), axis=0, return_inverse=True)
        low = np.full((len(keys), 2), np.inf)
        high = -low
        np.minimum.at(low, group, self.points[self.faces, :2].min(axis=1)*100)
        np.maximum.at(high, group, self.points[self.faces, :2].max(axis=1)*100)
        inventory = {r['copy_id']: r for r in records}
        if dressing:
            inventory.update((r['copy_id'], r) for r in dressing['cells'])
        counts = Counter()
        for i, (path, raw, shaders, suffix) in enumerate(outputs):
            key = path.rsplit('/', 1)[-1].removesuffix('.umap')
            row = inventory.get(key)
            if row is None:
                continue
            a, b = np.asarray(row['bounds_cm'])[:, :2]
            if not ((a <= high) & (b >= low)).all(axis=1).any():
                continue
            fitted = dress(raw, shifts, counts)
            if fitted == raw:
                continue
            outputs[i] = path, fitted, shaders, suffix
            row['bounds_cm'][0][2] -= MAX_SHIFT*100.
            row['bounds_cm'][1][2] += MAX_SHIFT*100.
            if extras is not None and key in extras:
                extras[key] = fitted
                row['sha256'] = sha256(fitted).hexdigest()
        self.report['anchors'] = dict(counts)


def repair(xyz, faces, normals, soil, road):
    """Return only the replacement patch, or None for ordinary terrain.

    Input triangles wind upwards. The seven-column lane is in the same
    coordinate frame. Exclude the full gravel blend and every nearby arm
    of the road, even when a lower bend is hidden behind the current one.
    """
    lane = road[:, 3]
    half = _length(road[:, [0, -1], :2]-lane[:, None, :2]).max()
    margin = half + .5*_length(np.diff(lane[:, :2], axis=0)).max()
    ids = np.flatnonzero(soil)
    corners = xyz[faces[ids], :2]
    centre = corners.mean(axis=1)
    radius = _length(corners-centre[:, None]).max(axis=1)
    distance = cKDTree(lane[:, :2]).query(centre)[0]
    # The bounding circle includes the interior as well as the vertices.
    close = (distance-radius > margin+3.) & (distance+radius < half+30.)
    ids = ids[close]
    area = _areas(xyz, faces[ids])
    ids = ids[area[:, 2] > np.maximum(.02, .015*radius[close]**2)]
    if not len(ids):
        return None
    # The side strip and the exterior survey duplicate their common edge.
    # Work on exact shared coordinates and never weld different elevations.
    used, local = np.unique(faces[ids], return_inverse=True)
    points, first, weld = np.unique(xyz[used], axis=0, return_index=True, return_inverse=True)
    triangles = weld[local]
    creases, seeds = _creases(points, triangles, lane)
    if not seeds:
        return None
    field = cKDTree(np.linspace(*points[creases, :2].transpose(1, 0, 2), 31).reshape(-1, 2))
    group = field.query(points[:, :2])[0][triangles].min(axis=1) < 3.5
    original, refined = np.unique(triangles[group], return_inverse=True)
    old = used[first[original]]
    # Interpolate the pre-existing shading field to retain it on the patch rim.
    samples = np.column_stack((xyz[old], normals[old]))
    for _ in range(4):
        samples, refined = _split(samples, refined, field, MAX_INSERTS-(len(samples)-len(old)))
    source = samples[:, :3]
    dz, fade = _smooth(source, refined, field)
    if not np.isfinite(dz).all():
        raise ValueError('Nonfinite height in repaired soil.')
    fixed = source.copy()
    fixed[:, 2] += dz
    area = _areas(fixed, refined)
    total = np.zeros_like(fixed)
    for col in refined.T:
        np.add.at(total, col, area)
    total /= _length(total)[:, None]
    prior = samples[:, 3:]
    shade = prior + .62*fade[:, None]*(total-prior)
    shade /= _length(shade)[:, None]
    report = dict(version=VERSION, folds=seeds, original_faces=int(group.sum()),
                  refined_faces=len(refined), added_vertices=len(source)-len(old),
                  max_shift_m=round(float(abs(dz).max()), 5))
    return Patch(ids[group], fixed, refined, shade, dz, report, old)


def banked_soil(change, world, paint, sections):
    """Carry the original triangle's banking to each added or rounded soil point.

    Retain the existing complete-coverage check for edited survey samples.
    Only paint uses these extra anchors. The world and tyre writers still see
    the original seven lane columns and the unmodified verge displacement.
    """
    from camber_geometry import sections as read_sections
    from camber_scenery import Ground
    from elatia_road_shoulder import attrs

    # A material stroke can partition the soil into more than one section.
    parts = [attrs(part) for part in read_sections(paint)[1:sections]]
    # Soil follows lane and shoulder. A Welsh cut reuses eight UV values
    # for the transition on some of that soil, after the first four-UV part.
    start = next(i for i, p in enumerate(parts) if p['uv'].shape[1] == 4)
    xyz = np.unique(np.vstack([p['position'] for p in parts[start:]]), axis=0)/100.
    return _anchors(change, xyz, Ground(world, change))


def _anchors(change, xyz, support):
    gap = np.empty(len(xyz))
    shift = support.offsets(xyz, gaps=gap)
    # At a stacked bend, never attach the other deck to the active bank.
    active = (abs(gap+shift) <= MAX_SHIFT+1.e-6) & (abs(shift) > 1.e-10)
    if not active.any():
        return change
    xyz, shift = xyz[active], shift[active]
    distance, index = cKDTree(change.points[:, :2]).query(xyz[:, :2])
    original = (distance < 1.e-6) & (abs(xyz[:, 2]-change.points[index, 2]) <= MAX_SHIFT+1.e-6)
    ix = index[original]
    if len(np.unique(ix)) != len(ix):
        raise ValueError('Ambiguous camber anchor on a repaired wall.')
    result = copy(change)
    result.points = np.vstack((change.points, xyz[~original]))
    result.heights = np.r_[change.heights, xyz[~original, 2]+shift[~original]]
    result.heights[ix] += xyz[original, 2]-result.points[ix, 2]
    result.points[ix] = xyz[original]
    result.tree = cKDTree(result.points)
    return result
