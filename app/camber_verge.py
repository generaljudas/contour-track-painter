"""Blend banked ground across compressed turn interiors without moving the lane."""
import math

import numpy as np
from scipy.sparse import coo_matrix, eye
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree


def fit(rows, dz):
    """Penalize *added* grade on the actual triangles, preserving measured relief.

    Opposite side strips have opposite diagonals when reflected, so also
    reverse station order. A 7 cm shoulder cannot absorb a 40 cm drop.
    Only release the outer constraint when there is under 1.5 m to blend.
    """
    if rows.shape[1] != 19:
        return
    for side in (1, -1):
        strip = rows[::side, ::side, :][:, :7]
        height = dz[::side, ::side][:, :7]
        idx = np.arange(height.size).reshape(height.shape)
        a, b, c, d = (x.ravel() for x in (idx[:-1, :-1], idx[1:, :-1], idx[:-1, 1:], idx[1:, 1:]))
        tris = np.vstack((np.stack([a, b, c], 1), np.stack([d, c, b], 1)))
        xy = strip.reshape(-1, 3)[tris, :2]
        u, v = xy[:, 1]-xy[:, 0], xy[:, 2]-xy[:, 0]
        det = u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]
        if np.any(abs(det) < 1e-12):
            raise ValueError('A verge triangle has no usable width.')
        # Rotated XY gradient of a linear height field. Its norm is grade.
        grad = np.stack([u-v, v, -u], 2) / det[:, None, None]
        target = height.ravel()
        steep = np.linalg.norm((grad*target[tris][:, None, :]).sum(axis=2), axis=1) > .35
        if not steep.any():
            continue
        affected = np.zeros(len(rows), bool)
        affected[tris[steep]//7] = True
        affected[1:] |= affected[:-1].copy()
        affected[:-1] |= affected[1:].copy()
        free = np.zeros_like(height, bool)
        free[affected & (height[:, -1] != 0), :6] = True
        free[:, 0] &= np.linalg.norm(strip[:, 0, :2]-strip[:, -1, :2], axis=1) < 1.5
        active = free.ravel()[tris].any(axis=1)
        if not active.any():
            continue
        indices = tris[active]
        g = grad[active].reshape(-1, 3)
        matrix = coo_matrix((g.ravel(), (np.repeat(np.arange(len(g)), 3),
                                        np.repeat(indices, 2, axis=0).ravel())),
                            shape=(len(g), height.size)).tocsr()
        # Least squares with a soft anchor to the requested shoulder shape.
        x = matrix[:, free.ravel()]
        # In a pinched fan even the unbanked surface can have needle-like
        # facets. Smooth the final grade there, retaining the fixed lane and
        # surrounding heights. Elsewhere preserve the survey's original slope.
        pinch = free[:, 0][indices//7].any(axis=1)
        grade = matrix@target
        if pinch.any():
            grade += np.repeat(pinch, 2)*(matrix@strip[:, :, 2].ravel())
        shift = spsolve((x.T@x + eye(x.shape[1])*.8).tocsc(), -x.T@grade)
        if not np.isfinite(shift).all():
            raise ValueError('Unable to fit the banked verge.')
        height[free] += shift


def rim(rows, dz):
    """Include the intermediate vertices inserted by imperial_dunes.subdivide."""
    splits, notches = [], []
    if rows.shape[1] != 19:
        return splits, notches
    for side in (1, -1):
        edge = rows[::side, ::side][:, 0]
        offsets = dz[::side, ::side][:, 0]
        for i in np.flatnonzero((offsets[1:] != 0) | (offsets[:-1] != 0)):
            length = np.linalg.norm(edge[i+1, :2]-edge[i, :2])
            if length > 2.1:
                ends = np.column_stack((edge[i:i+2], offsets[i:i+2]))
                splits.extend(np.linspace(*ends, math.ceil(length/2)+1)[1:-1])
        for i in np.flatnonzero(offsets):
            if i == 0 or i == len(edge)-1 or offsets[i-1] or offsets[i+1]:
                continue
            a, b, c = edge[i-1:i+2]
            # A concave notch open to the outside of this strip.
            if np.cross(b-a, c-a)[2] < -.01:
                notches.append((edge[i-1:i+2], offsets[i]))
    return splits, notches


def caps(xyz, faces, notches):
    """Only bridge an exact, already rendered, planar triangular cutout."""
    if not notches:
        return []
    tree = cKDTree(xyz)
    result = []
    for tri, drop in notches:
        a, b, c = tri
        if np.max(tree.query(tri)[0]) > 1e-5:
            continue
        ids = tree.query_ball_point(b, max(np.linalg.norm(b-a), np.linalg.norm(b-c))+.001)
        # Verify full area coverage by triangles on the three original edges.
        inside = np.zeros(len(xyz), bool)
        for p, q in ((a, b), (b, c), (c, a)):
            t = np.clip((xyz[ids]-p)@(q-p)/np.dot(q-p, q-p), 0, 1)
            gap = np.linalg.norm(xyz[ids]-p-t[:, None]*(q-p), axis=1)
            inside[np.asarray(ids)[gap < 1e-5]] = True
        patch = faces[inside[faces].all(axis=1)]
        if len(patch) == 0:
            continue
        p, q, r = xyz[patch].transpose(1, 0, 2)
        area = abs(np.cross(q-p, r-p)[:, 2]).sum()
        if abs(area - abs(np.cross(b-a, c-a)[2])) > .0002:
            continue
        normal = np.cross(b+[0, 0, drop]-a, c-a)
        if np.linalg.norm(normal[:2]) < .6*abs(normal[2]):
            result.append(tri)
    return result


def bridge(mesh, notches):
    """Reuse the two open tyre edges and the existing verge contact material."""
    if not notches:
        return []
    tree = cKDTree(mesh.vertices)
    faces = mesh.indices.reshape(-1, 3)
    added = []
    for tri in notches:
        native = tri[:, [0, 2, 1]].astype('<f4')
        distance, indices = tree.query(native)
        if distance.any():
            continue
        a, b, c = indices
        if any(np.count_nonzero((faces == u).any(1) & (faces == v).any(1)) != expected
               for u, v, expected in ((a, b, 1), (b, c, 1), (a, c, 0))):
            continue
        if np.cross(native[1]-native[0], native[2]-native[0])[1] <= 0:
            continue
        added.append(indices)
    return added
