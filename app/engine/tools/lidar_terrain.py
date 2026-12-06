"""Join coarse surveyed surroundings to the exact boundary of the fine driving corridor."""
import sys

import numpy as np

from host import LOCAL
from scene import mesh


def inside_loop(points, loop):
    inside = np.zeros(len(points), dtype=bool)
    x, y = points.T
    for a, b in zip(loop, np.roll(loop, -1, axis=0)):
        if a[1] != b[1]:
            crosses = (a[1] > y) != (b[1] > y)
            inside ^= crosses & (x < a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]))
    return inside


def exterior(grid, footprint, origin, basis):
    # Use the same isolated SciPy distribution as the Remixer tooling.
    sys.path.insert(0, str(LOCAL/'remixer-python'))
    from scipy.spatial import Delaunay, cKDTree

    heights = np.asarray(grid['heights_m'], dtype=float)
    north, east = np.nonzero(np.isfinite(heights))
    east_step, north_step = (np.asarray(grid[k]) for k in ('step_e_local_xy','step_n_local_xy'))
    cell = max(np.linalg.norm(east_step), np.linalg.norm(north_step))
    if not 0 < cell <= 25 or abs(np.linalg.det(np.stack((east_step,north_step)))) < 1e-5:
        raise ValueError('Invalid survey terrain grid')
    xy = (np.asarray(grid['origin_local_xy']) + east[:,None]*east_step + north[:,None]*north_step
          - origin[:2]) @ basis.T
    vertices = np.c_[xy, heights[north,east] - origin[2]]
    # The survey tile can extend hundreds of metres down the mountainside.
    # Keep a measured 72 m setting around the route within the host physics bounds.
    centre = footprint[:,footprint.shape[1]//2,:2]
    near = cKDTree(centre).query(xy)[0] <= 72
    ring = np.concatenate((footprint[:,0], footprint[-1,1:], footprint[-2::-1,-1],
                           footprint[0,-2:0:-1]))
    vertices = vertices[near]
    vertices = vertices[~inside_loop(vertices[:,:2], ring[:,:2])]
    # Ignore near-duplicate samples if a coarse cell falls exactly on the seam.
    if len(vertices):
        dist, _ = cKDTree(ring[:,:2]).query(vertices[:,:2])
        vertices = vertices[dist > .05]
    if len(vertices) < 3:
        return None
    for attempt in range(12):
        points = np.vstack((ring,vertices))
        triangles = Delaunay(points[:,:2]).simplices
        edges = {tuple(sorted(pair)) for pair in
                 np.vstack((triangles[:,[0,1]],triangles[:,[1,2]],triangles[:,[2,0]]))}
        missing = [i for i in range(len(ring)) if
                   tuple(sorted((i,(i+1)%len(ring)))) not in edges]
        if not missing:
            break
        if attempt == 11:
            raise ValueError('Survey terrain does not meet the corridor boundary')
        # A midpoint has the exact linearly interpolated Z of the adjacent fine
        # edge. Splitting an edge here never changes the driven surface.
        next_ring = []
        split = set(missing)
        for i, a in enumerate(ring):
            next_ring.append(a)
            if i in split:
                next_ring.append((a + ring[(i+1)%len(ring)]) / 2)
        ring = np.asarray(next_ring)
    tri_xy = points[triangles,:2]
    outside = ~inside_loop(tri_xy.mean(axis=1),ring[:,:2])
    # A convex hull can bridge a whole unsurveyed valley. Clip large spans.
    longest = np.linalg.norm(tri_xy-np.roll(tri_xy,1,axis=1),axis=2).max(axis=1)
    # Sparse, rotated grid rows are collinear. Qhull can include numerical
    # slivers along a void which flip once the native float32 buffer is written.
    ab, ac = tri_xy[:,1]-tri_xy[:,0], tri_xy[:,2]-tri_xy[:,0]
    twice_area = ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0]
    triangles = triangles[outside & (longest <= 2.5*cell) & (twice_area > .00025*longest)]
    if not len(triangles):
        return None
    used, local = np.unique(triangles,return_inverse=True)
    return mesh(points[used],local.reshape(-1,3))
