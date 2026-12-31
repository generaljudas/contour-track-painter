"""Route-resident Elatia silhouettes fitted to the actual 360 terrain."""
import numpy as np

from forest_fill import lattice
from ground_sampling import sample_heights
from habitat import noise, smooth

REACH = 1500.


def candidates(track, ground, plane):
    rng = np.random.default_rng(90927 if plane else 24387)
    xy = lattice(track, 24. if plane else 10., REACH, rng)
    distance, index = track.index.query(xy)
    # Break up the outer edge in broad stands and leave gaps across valleys.
    patch = .6*noise(xy, 112., 27)+.4*noise(xy, 42., 19)
    start = smooth((distance-650.)/200.) if plane else smooth((distance-275.)/130.)
    end = smooth((REACH-distance)/(440.+190.*noise(xy, 185., 9)))
    cover = (.26 if plane else .63)*smooth((patch+.32)/.72)
    take = rng.random(len(xy)) < start*end*cover
    xy, index = xy[take], index[take]
    slopes = np.empty((len(xy), 2))
    z = sample_heights(ground, xy, gradients=slopes)
    grade = np.linalg.norm(slopes, axis=1)
    keep = np.isfinite(z) & (grade < (.68 if plane else .93))
    xy, index, z, slopes = (v[keep] for v in (xy, index, z, slopes))
    if plane:
        # Run each strip along the local contour. Orient its front toward the road.
        view = track.points[index, :2]-xy
        facing = np.arctan2(view[:, 1], view[:, 0])
        angle = np.arctan2(slopes[:, 1], slopes[:, 0])
        angle += np.where(np.cos(angle-facing)<0., np.pi, 0.)
        angle = np.where(np.abs(np.cos(angle-facing))<.55, facing, angle)+np.pi/2
        scale = rng.uniform(8., 14., len(xy))
        axis = np.column_stack([np.cos(angle),np.sin(angle)])
        tips = axis*scale[:, None]*.48
        zs = np.stack([sample_heights(ground, xy+tips), sample_heights(ground, xy-tips)])
        z = np.minimum(z, zs.min(axis=0))-.45
        z[zs.max(axis=0)-z > scale*.42] = np.nan
    else:
        scale = rng.uniform(1.18, 1.83, len(xy))
        angle = rng.uniform(-np.pi, np.pi, len(xy))
        z -= .21
    return [dict(id=('treeline-' if plane else 'proxy-')+str(i), mesh=int(plane),
                 position=[float(x),float(y),float(h)], scale=float(size),
                 axes=[[float(c),float(s),0.],[-float(s),float(c),0.],[0.,0.,1.]])
            for i, ((x,y),h,size,c,s) in enumerate(zip(xy,z,scale,np.cos(angle),np.sin(angle)))
            if np.isfinite(h)]


def encode(track, mesh, fit, start, progress):
    from project import Ground
    from native_foliage import PROXY_TREE, TREELINE
    from new_stage_cook import encode_cells
    vertices, faces = mesh[:2]
    ground = Ground(dict(track.road, terrain={'skyline':dict(vertices=vertices, triangles=faces)}))
    trees = candidates(track, ground, False)
    planes = candidates(track, ground, True)
    assets = [dict(path=PROXY_TREE), dict(path=TREELINE)]
    records, cells = encode_cells(trees+planes, assets, fit, track, True, progress,
                                  index_start=start, exterior=True, proxies=True)
    if sum(r['instances'] for r in records) != len(trees)+len(planes):
        raise ValueError('Incomplete Elatia skyline.')
    return records, cells, dict(proxy_trees=len(trees), treeline_planes=len(planes), proxy_reach_m=REACH)
