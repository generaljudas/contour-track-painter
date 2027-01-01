"""Expose Hafren grit through the turf of steep uphill cuts on a measured survey."""
import numpy as np
from scipy.spatial import cKDTree

from habitat import noise, smooth


def exposure(world, normals, faces, lane):
    """Return a continuous gravel weight per vertex, in the same frame as the lane.

    Only the soil outside the normal road transition participates. A steep
    valley floor on a different arm of a switchback must stay green. Pin all
    open edges, including holes and the seams to the original gravel and hills.
    """
    from desert_folds import _edges

    result = np.zeros(len(world))
    eligible = np.unique(faces)
    eligible = eligible[normals[eligible, 2] < .84]
    if not len(eligible):
        return result
    xy = lane[:, :2]
    distance, near = cKDTree(xy).query(world[eligible, :2], distance_upper_bound=26.)
    take = (distance < 26.) & (distance > .5)
    eligible, near, distance = eligible[take], near[take], distance[take]
    if not len(eligible):
        return result
    p, n = world[eligible], normals[eligible]
    toward = ((xy[near]-p[:, :2])*n[:, :2]).sum(axis=1)/distance
    rise = p[:, 2]-lane[near, 2]
    # Follow the measured grade and aspect. Interrupt exposed earth with
    # pockets of turf, leaving the flattest shelves and the back slope alone.
    field = p[:, :2]+p[:, 2:]*[.39, -.28]
    patch = .67*noise(field, 6.8, 735)+.33*noise(field, 2.8, 886)
    weight = smooth((.84-n[:, 2])/.32)*smooth((toward-.17)/.4)
    # The terrain layer projects from above. It streaks down a near-vertical
    # face, so let turf and its fitted tufts take over on the steepest ground.
    weight *= smooth((n[:, 2]-.49)/.16)
    weight *= smooth((rise-.7)/2.1)*smooth((26.-distance)/9.)
    result[eligible] = weight*(.48+.31*patch)

    # The two survey strips and the fold repair can repeat a boundary
    # with different vertex IDs. Test connectivity at identical XYZ only.
    active = (result[faces] > 0.).any(axis=1)
    if not active.any():
        return result
    ids, triangles = np.unique(faces[active], return_inverse=True)
    _, group = np.unique(world[ids], axis=0, return_inverse=True)
    group = group.ravel()
    edges, _, count = _edges(group[triangles.reshape(-1, 3)])
    rim = np.zeros(group.max()+1, bool)
    rim[edges[count != 2]] = True
    result[ids[rim[group]]] = 0.
    return result


def layer(records, faces, weight):
    """Use the existing road-edge shader on the original triangles, once."""
    from continuous_ground import _section
    from gravel_surface import DRY_GRAVEL, PITCH_M
    from gravel_uv import local_section

    ids, index = np.unique(faces, return_inverse=True)
    data = records[ids]
    # Use height in the projection to avoid stretching the stone grain
    # vertically on a steep face. Keep the fine and coarse repeats aligned.
    x, y, z = data['position'].T/100.
    along = .58*x-.81*y+.85*z
    phase = 1.-weight[ids]
    fine = np.rint(along/PITCH_M*128.)/128.
    coarse = np.rint(along/100.*2048.)/2048.
    lateral = .5+.33*np.sin(.37*x+.26*y+.29*z)
    data['uv'] = np.column_stack((phase, fine, .75+.25*phase, .5+.5*fine,
                                  lateral, coarse, 1.-lateral, coarse))
    data['color'] = DRY_GRAVEL
    return local_section(_section(data, index.reshape(-1, 3)), metres_per_tile=PITCH_M)[0]
