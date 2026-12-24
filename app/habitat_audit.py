"""Point-pattern diagnostics for the actual accepted layout, before manual save."""
import numpy as np
from scipy.spatial import cKDTree

from greece_soft_fill import CLUMP, STRAW


def screen(points, names, start, end, scale):
    """Scan both banks and all orientations. These are review flags, not deletions."""
    if not len(points):
        return dict(windows=[], flags=0)
    # Prefer the outer band on broad surveys. Exclude the actual road verge
    # on narrow banks so its natural alignment cannot dominate the check.
    grass = np.isin(points[:, 2].astype(int), [i for i, name in enumerate(names) if name in (CLUMP, STRAW)])
    st = points[:, 6]
    offset = points[:, 7]*scale
    windows = []
    for sign in (-1, 1):
        ids = np.flatnonzero(grass & (points[:, 9] == sign) & (offset >= 8*scale) & (offset < 72.2*scale))
        order = ids[np.argsort(st[ids])]
        station = st[order]
        for lo in np.arange(start, end, 150.):
            a, b = np.searchsorted(station, [lo, lo+300])
            if b-a < 200:
                continue
            bank = order[a:b]
            outer = offset[bank] >= 40*scale
            narrow = bool(np.count_nonzero(outer) < 200)
            group = bank[~outer if narrow else outer]
            if len(group) < 200:
                continue
            y = offset[group]
            mass = max(np.sort(np.unique(np.floor(y+shift), return_counts=True)[1])[-3:].sum()
                       for shift in (0, .5))/len(y)
            # A narrow survey can put most of the grass in just a few metres
            # without any artificial rows. Scale its concentration threshold
            # by the actual occupied width, keeping both direction tests.
            limit = .25
            if narrow:
                span = np.ptp(np.percentile(y, [2., 98.]))
                limit = max(limit, min(.85, 6./max(1., span)))
            # Direction of all local pairs, modulo 180 degrees, in both road
            # coordinates and XY. Bound dense cases with a fixed neighbour count.
            xy = points[group, :2]
            d, j = cKDTree(xy).query(xy, k=12, distance_upper_bound=4.)
            i, k = np.where((d >= 1.) & (d <= 4.))
            other = j[i, k]
            if len(i) < 100:
                continue
            delta = xy[i]-xy[other]
            angle = np.arctan2(delta[:, 1], delta[:, 0])
            alignment = abs(np.exp(2j*angle).mean())
            tangent = np.mean(np.abs(y[i]-y[other]) < d[i, k]*np.sin(np.pi/12))
            windows.append(dict(from_m=float(lo), side=sign, count=len(group), narrow=narrow,
                                top_three=float(mass), tangent=float(tangent), directional=float(alignment),
                                review=bool(mass > limit or tangent > .30 or alignment > .42)))
    return dict(windows=windows, flags=sum(w['review'] for w in windows),
                first_metre=int(np.sum((st > start+1.e-6) & (st < start+1))),
                last_metre=int(np.sum((st >= end-1) & (st < end-1.e-6))))
