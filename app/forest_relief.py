"""Continue Forest Gravel surveys into rolling uplands, in local metres."""
import numpy as np
from scipy.spatial import cKDTree

from habitat import noise, smooth

VERSION = 7
FILTER_M = 47.


def _anchors(rim, xy, distance, local, samples):
    """Continue the outside of the survey, including gaps between measured hills."""
    # Reduce the weight of densely sampled road edges. A narrow road can
    # otherwise dominate whole hills on the far side of a switchback.
    _, ids = np.unique(np.floor(rim[:, :2]/9.), axis=0, return_inverse=True)
    mass = np.bincount(ids)
    points = np.column_stack([np.bincount(ids, v)/mass for v in rim[:, :3].T])
    count = 0 if samples is None else len(samples)
    if count:
        points = np.vstack((points, samples))
    tree = cKDTree(points[:, :2])
    nearest = np.minimum(distance, tree.query(xy)[0])
    result = local.copy()
    # Use a tapered kernel at the outside of the measured belt. The last
    # neighbour carries zero weight, so swapping neighbours is continuous.
    select = np.flatnonzero((nearest > 0.) & (nearest < 1500.))
    order = np.arange(1, min(80, len(points))+1)
    for offset in range(0, len(select), 4096):
        idx = select[offset:offset+4096]
        r, j = tree.query(xy[idx], k=order)
        w = (np.maximum(0., 1.-(r-r[:, :1])/np.maximum(r[:, -1:]-r[:, :1], .01))
             / np.maximum(r, 2.))**2
        target = np.sum(points[j, 2]*w, axis=1)/np.sum(w, axis=1)
        result[idx] += smooth((distance[idx]-1.)/10.)*(target-result[idx])
    if count:
        result[:count] = samples[:, 2]
        nearest[:count] = 0.
    return result, nearest


def elevations(track, rim, xy, distance, local, samples):
    """Use measured elevations in full. Introduce relief beyond their footprint."""
    edge, gap = _anchors(rim, xy, distance, local, samples)
    mid = float(np.median(track.points[:, 2]))
    # A broad fold can continue obliquely across several bends. Slow warps
    # split it into shorter spurs with intervening patches of open moor.
    uv = xy + np.column_stack([183*noise(xy, 796., 712), 132*noise(xy, 640., 629)])
    basin = noise(uv, 870., 640)
    moor = noise(uv, 430., 81)
    folds = noise(uv, 510., 212)+.19*noise(uv, 200., 72)
    shoulder = 1.-np.sqrt(folds**2+.014)
    distant = smooth((distance-920.)/1990.)
    field = (mid+23.+95.*distant+(73.+45.*distant)*basin+47.*moor
             +80.*(shoulder-.45)+16.*noise(uv, 174., 161)+5.*noise(uv, 93., 71))
    # Long climbs need room to approach regional elevation. Do not build a
    # vertical curtain where the survey runs out or nearest road arms swap.
    span = 720. + np.minimum(680., 1.7*np.abs(mid-edge))
    alpha = smooth(gap/span)
    low = (24.*noise(uv, 325., 121)+11.*noise(uv, 155., 132)+4.*noise(uv, 80., 77))
    # Irregular draws and broad shoulders between the stands and the far hills.
    spur = 55. + 39.*noise(uv, 610., 401) + 14.*noise(uv, 265., 749)
    rise = smooth(gap/510.)*(1.-smooth((distance-950.)/870.))
    return edge + (field-edge)*alpha + low*smooth(gap/230.)*(1.-alpha) + spur*rise
