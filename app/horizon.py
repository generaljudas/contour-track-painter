"""Join a visual landscape to the survey while preserving the driving mesh."""
import math
from collections import Counter

import numpy as np
from scipy.spatial import Delaunay, cKDTree
from scipy.sparse import coo_matrix

FOREST_PRESET = 'forest_360'
GREECE_PRESET = 'elatia_360'
IMPERIAL_PRESET = 'imperial_360'
DUNE_LABEL = 'Desert Dunes Fill'
# Resolve saved IDs at build time. Never rewrite a shared draft or its revision.
DUNE_PRESETS = (GREECE_PRESET, 'wales_360', 'loutraki_360', 'continuous_dunes')
PRESETS = {key: dict(label=DUNE_LABEL) for key in DUNE_PRESETS}
PRESETS[FOREST_PRESET] = dict(label='Welsh Forest 360°')
PRESETS[IMPERIAL_PRESET] = dict(label='Imperial Dunes (LiDAR)')


def uses_dunes(value):
    return bool(value and value.get('preset') in PRESETS)


def _internal_seam(road, points, edge):
    """Accept a redundant short rim edge only if both sides have survey ground."""
    vertices, faces, offset = [], [], 0
    for mesh in [road['driving_mesh'], *road['terrain'].values()]:
        v, f = np.asarray(mesh['vertices'], float), np.asarray(mesh['triangles'], int)
        vertices.append(v); faces.append(f + offset); offset += len(v)
    v, f = np.vstack(vertices), np.vstack(faces)
    tri = v[f, :2]; a = tri[:, 0]; b = tri[:, 1] - a; c = tri[:, 2] - a
    det = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]; nonzero = np.abs(det) > 1e-10
    p = points[list(edge)]; tangent = p[1, :2] - p[0, :2]; length = np.linalg.norm(tangent)
    if not 1e-6 < length < 10: return False
    normal = np.array([-tangent[1], tangent[0]]) / length
    for q in np.linspace(.1, .9, 9):
        centre = (1-q)*p[0] + q*p[1]
        for side in (-1, 1):
            d = centre[:2] + side*.02*normal - a
            u = np.divide(d[:, 0]*c[:, 1]-d[:, 1]*c[:, 0], det, out=np.full(len(det), np.inf), where=nonzero)
            w = np.divide(b[:, 0]*d[:, 1]-b[:, 1]*d[:, 0], det, out=np.full(len(det), np.inf), where=nonzero)
            ids = np.flatnonzero((u >= -1e-8) & (w >= -1e-8) & (u+w <= 1+1e-8))
            if not len(ids): return False
            z = v[f[ids, 0], 2]*(1-u[ids]-w[ids])+v[f[ids, 1], 2]*u[ids]+v[f[ids, 2], 2]*w[ids]
            if np.min(np.abs(z-centre[2])) > .05: return False
    return True


def _inside(points, segments):
    """Even/odd membership in the closed survey rim, including holes."""
    result = np.zeros(len(points), dtype=bool)
    a, b = segments[:, 0], segments[:, 1]
    # Group horizontal rays by height. Only segments that straddle the group's
    # Y interval can cross a ray, including in loops and disjoint islands.
    order = np.argsort(points[:, 1])
    low = np.minimum(a[:, 1], b[:, 1])
    high = np.maximum(a[:, 1], b[:, 1])
    for start in range(0, len(points), 128):
        idx = order[start:start+128]
        q = points[idx]
        mask = (low <= q[-1, 1]) & (high > q[0, 1])
        if not mask.any():
            continue
        p, end = a[mask], b[mask]
        crosses = (p[None, :, 1] > q[:, None, 1]) != (end[None, :, 1] > q[:, None, 1])
        dy = end[:, 1]-p[:, 1]
        at = p[None, :, 0] + (q[:, None, 1]-p[None, :, 1]) * (end-p)[None, :, 0] / np.where(dy, dy, 1)[None, :]
        result[idx] = np.count_nonzero(crosses & (q[:, None, 0] < at), axis=1) % 2 == 1
    return result


def _rim(road):
    """Weld the road and physical verge seams; keep only their outside edges."""
    vertices, faces, offset = [], [], 0
    for mesh in [road['driving_mesh'], *road['terrain'].values()]:
        v, f = np.asarray(mesh['vertices'], float), np.asarray(mesh['triangles'], int)
        vertices.append(v); faces.append(f+offset); offset += len(v)
    xyz, triangles = np.vstack(vertices), np.vstack(faces)
    # Multiple bands share vertices. Welding in XY also ignores vertical skirts.
    xy, first, inverse = np.unique(np.round(xyz[:, :2], 5), axis=0, return_index=True, return_inverse=True)
    z = np.full(len(xy), -np.inf)
    np.maximum.at(z, inverse, xyz[:, 2])
    triangles = inverse[triangles]
    area = np.cross(xy[triangles[:, 1]]-xy[triangles[:, 0]], xy[triangles[:, 2]]-xy[triangles[:, 0]])
    triangles = np.unique(np.sort(triangles[np.abs(area) > 1e-7], axis=1), axis=0)
    edges, counts = np.unique(np.sort(np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]), axis=1), axis=0, return_counts=True)
    boundary = edges[counts == 1]
    if np.any(counts > 2) or not len(boundary) or any(n != 2 for n in Counter(boundary.ravel()).values()):
        raise ValueError('The survey needs a closed terrain boundary for a 360° background.')
    used, remap = np.unique(boundary, return_inverse=True)
    return np.column_stack([xy[used], z[used]]), remap.reshape(-1, 2)


def _triangulate(rim, edges, outer, *, exterior_only=False):
    """Recover every survey edge before discarding triangles inside the survey."""
    points = np.vstack([rim, outer])
    constraints = edges.copy()
    original_segments = rim[edges, :2]
    for _ in range(16):
        tess = Delaunay(points[:, :2])
        tris = tess.simplices
        # Only edges with two survey vertices can be constraints. A long
        # surround can otherwise create millions of irrelevant Python tuples.
        marked = np.zeros(len(points), dtype=bool)
        marked[constraints] = True
        near = tris[marked[tris].sum(axis=1) >= 2]
        present = set(map(tuple, np.sort(np.vstack([near[:, [0, 1]], near[:, [1, 2]], near[:, [2, 0]]]), axis=1)))
        missing = [i for i, edge in enumerate(constraints) if tuple(sorted(edge)) not in present]
        if not missing:
            if not exterior_only:
                centres = points[tris, :2].mean(axis=1)
                return points, tris[~_inside(centres, original_segments)], constraints
            # Recovered edges prevent a triangle crossing the boundary.
            # All non-boundary points supplied by the caller are exterior.
            candidate = np.flatnonzero(marked[tris].all(axis=1))
            keep = np.ones(len(tris), dtype=bool)
            keep[candidate] = ~_inside(points[tris[candidate], :2].mean(axis=1), original_segments)
            return points, tris[keep], constraints
        split = set(missing)
        new_constraints, added = [], []
        lookup = {tuple(np.round(p[:2], 8)): i for i, p in enumerate(points)}
        for i, (a, b) in enumerate(constraints):
            if i not in split:
                new_constraints.append((a, b)); continue
            midpoint = (points[a]+points[b])/2
            key = tuple(np.round(midpoint[:2], 8))
            index = lookup.get(key)
            if index is None:
                index = len(points)+len(added)
                lookup[key] = index
                added.append(midpoint)
            else:
                points[index, 2] = midpoint[2]
            new_constraints.extend([(a, index), (index, b)])
        if added: points = np.vstack([points, added])
        constraints = np.asarray(new_constraints)
    raise ValueError('Could not join the 360° background safely to this survey boundary.')


def fit_grades(points, faces, free, *, exterior=False):
    """Spread a height difference across the available ground, fixing the lane.

    A face gradient is linear in the three elevations. Minimise excess slope
    on actual triangles with an area-weighted fit, so dense short edges do
    not dominate. Keep gentle grades as drawn, especially near the shoulder.
    """
    from scipy.sparse import diags
    from scipy.sparse.linalg import factorized

    if not free.any():
        return
    faces = faces[free[faces].any(axis=1)]
    xy = points[faces, :2]
    u, v = xy[:, 1]-xy[:, 0], xy[:, 2]-xy[:, 0]
    area = abs(u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0])
    if not len(area):
        return
    if (area < 1.e-12).any():
        raise ValueError('Collapsed hillside triangle.')
    # Rotate both gradient components by 90 degrees. Norms are unchanged.
    grad = np.stack((u-v, v, -u), 2)/area[:, None, None]
    g = grad.reshape(-1, 3)
    matrix = coo_matrix((g.ravel(), (np.repeat(np.arange(len(g)), 3),
                                   np.repeat(faces, 2, axis=0).ravel())),
                        shape=(len(g), len(points))).tocsr()
    original = matrix@points[:, 2]
    if not exterior:
        steep = np.linalg.norm(original.reshape(-1, 2), axis=1) > .65
        if not steep.any():
            return
        # A single steep corner must not relax gentle slopes along the
        # whole route. Fade the repair across the next two verge widths.
        sites = points[np.unique(faces[steep]), :2]
        distance = cKDTree(sites).query(points[:, :2], distance_upper_bound=36.)[0]
        free = free & (distance < 36.)
        fade = np.clip((distance[free]-12.)/24., 0., 1.)
    x = matrix[:, free]
    weighted = x.T.multiply(np.repeat(area, 2)).tocsr()
    mass = np.bincount(faces.ravel(), np.repeat(area/3, 3), minlength=len(points))[free]
    # A slope limit alone leaves a hard crease where a shallow bank meets
    # a steep gap. Penalise changes in slope over a few metres on both
    # sides of the rim. The area-normalised stiffness matrix approximates
    # the Laplacian. Fixed shoulder elevations still contribute to it.
    stiffness = weighted@x
    anchor = .001 if exterior else .001 + fade**4
    system = stiffness + diags(np.maximum(mass, .01)*anchor)
    bias = 0.
    if not exterior:
        bend = stiffness.T@diags(2.5**2/np.maximum(mass, .01))
        system = system + bend@stiffness
        bias = bend@(weighted@original)
        # Ease into the hill from the shoulder. Make a steep first strip
        # more expensive without pinning a second row or moving the road.
        shoulder = np.repeat((~free[faces]).any(axis=1), 2)
        entry = weighted[:, shoulder]*.5
        system = system + entry@x[shoulder]
        bias += entry@original[shoulder]
    solve = factorized(system.tocsc())
    gradient = original
    for _ in range(1 if exterior else 12):
        magnitude = np.linalg.norm(gradient.reshape(-1, 2), axis=1)
        target = 0 if exterior else gradient/np.repeat(np.maximum(1., magnitude/.45), 2)
        delta = solve(weighted@(target-original)-bias)
        gradient = original+x@delta
    if not np.isfinite(delta).all():
        raise ValueError('Could not fit the hillside between turns.')
    points[free, 2] += delta


SKETCH_HILLS_VERSION = 2


def fit_sketch_hills(road):
    """Connect facing verges before freezing Free Draw terrain and collision."""
    # Build a temporary skin across gaps. Use the actual strip triangles on
    # each side and the Delaunay neighbours across the open ground between.
    meshes = [road['terrain'][side+'-verge'] for side in ('left', 'right')]
    points = np.vstack([m['vertices'] for m in meshes])
    count = len(points)//2
    faces = np.vstack([np.asarray(m['triangles'])+i*count for i, m in enumerate(meshes)])
    ids = np.arange(len(points)).reshape(2, -1, 6)
    edges = np.r_[ids[0, :, 0], ids[1, :, -1]]
    outer = np.zeros(len(points), bool)
    outer[edges] = True
    triangles = Delaunay(points[:, :2]).simplices
    bridge = triangles[outer[triangles].all(axis=1)]
    # Do not pull across distant valleys or the unbounded convex hull.
    xy = points[bridge, :2]
    lengths = np.linalg.norm(xy-np.roll(xy, 1, axis=1), axis=2)
    u, v = xy[:, 1]-xy[:, 0], xy[:, 2]-xy[:, 0]
    area = abs(u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0])
    bridge = bridge[lengths.prod(axis=1) < 100*area]
    free = np.ones(len(points), bool)
    free[ids[0, :, -1]] = free[ids[1, :, 0]] = False
    fit_grades(points, np.vstack((faces, bridge)), free)
    for mesh, vertices in zip(meshes, np.split(points, 2)):
        mesh['vertices'] = vertices.round(6).tolist()
    road['sketch_hills'] = SKETCH_HILLS_VERSION


def _adjacency(faces, count):
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    rows, cols = np.r_[edges[:, 0], edges[:, 1]], np.r_[edges[:, 1], edges[:, 0]]
    adjacency = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(count, count)).tocsr()
    adjacency.data[:] = 1
    return adjacency, np.maximum(np.asarray(adjacency.sum(axis=1)).ravel(), 1)


def _normals(xyz, faces, adjacency, counts):
    tri = xyz[faces]; areas = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    normals = np.zeros_like(xyz)
    for column in faces.T: np.add.at(normals, column, areas)
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    for _ in range(3):
        normals = .5*normals + .5*(adjacency@normals)/counts[:, None]
        normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    return normals


def apply(raw, track, value, progress, *, ground_material=None, ground_art=None, on_sand=None, gravel=None):
    """Use the material already built for the verge, including on older drafts."""
    # Only Imperial Dunes needs additional stage-local materials.
    if not uses_dunes(value):
        return raw, None
    from continuous_ground import surround
    if value['preset'] == FOREST_PRESET:
        return surround(raw, track, progress, ground_material, forest=True, on_sand=on_sand, gravel=gravel)
    if value['preset'] == IMPERIAL_PRESET:
        from imperial_dunes import terrain
        progress('Fitting surveyed dunes around the full route.')
        return surround(raw, track, progress, ground_material, terrain=terrain, ground_art=ground_art, on_sand=on_sand, gravel=gravel)
    return surround(raw, track, progress, ground_material, variation=value.get('variation', 0), gravel=gravel, on_sand=on_sand)
