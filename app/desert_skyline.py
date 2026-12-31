"""Route-resident Elatia silhouettes fitted to the actual 360 terrain."""
import numpy as np

from forest_fill import lattice
from ground_sampling import sample_heights
from habitat import noise, smooth

REACH = 1500.


def candidates(track, ground, plane):
    rng = np.random.default_rng(90927 if plane else 24387)
    xy = lattice(track, 21. if plane else 9., REACH, rng)
    distance, index = track.index.query(xy)
    # Break up the outer edge in broad stands and leave gaps across valleys.
    patch = .6*noise(xy, 112., 27)+.4*noise(xy, 42., 19)
    start = smooth((distance-650.)/200.) if plane else smooth((distance-275.)/130.)
    end = smooth((REACH-distance)/(440.+190.*noise(xy, 185., 9)))
    cover = (.4 if plane else .69)*smooth((patch+.32)/.72)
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


def outcrops(track, ground):
    """Break up steep bare faces outside the surveyed strip with limestone beds."""
    rng = np.random.default_rng(57213)
    xy = lattice(track, 5.7, 185., rng)
    slope = np.empty((len(xy), 2))
    z = sample_heights(ground, xy, gradients=slope)
    grade = np.linalg.norm(slope, axis=1)
    rock = .58*noise(xy, 29., 84)+.42*noise(xy, 12., 112)
    take = (np.isfinite(z) & (grade < 2.5)
            & (rng.random(len(xy)) < .55*smooth((grade-.47)/.41)*smooth((rock+.12)/.53)))
    # Scatter short shelves along the contour. Re-sample each stone rather
    # than projecting an entire group onto the plane of the first triangle.
    seeds = xy[take]
    direction = np.arctan2(slope[take, 1], slope[take, 0])+rng.normal(0., .24, len(seeds))
    axis = np.column_stack([np.cos(direction), np.sin(direction)])
    owner = np.repeat(np.arange(len(seeds)), rng.integers(4, 14, len(seeds)))
    xy = (seeds[owner]+axis[owner]*rng.normal(0., .44, (len(owner), 1))
          +axis[owner, ::-1]*[-1, 1]*rng.normal(0., 1.65, (len(owner), 1)))
    d, idx = track.index.query(xy)
    grade = np.empty(len(xy))
    z = sample_heights(ground, xy, grades=grade)
    take = (np.isfinite(z) & (d > np.asarray(track.width)[idx]/2+9.)
            & (grade > .42) & (grade < 2.5))
    xy, z = xy[take], z[take]
    scale = rng.uniform(1.45, 4.6, len(xy))
    angle = rng.uniform(-np.pi, np.pi, len(xy))
    sink = rng.uniform(.09, .17, len(xy))
    return [dict(id='desert-cut-'+str(i), mesh=0, position=[float(x), float(y), float(h-sink[i]*size)],
                 scale=float(size), axes=[[float(c), float(s), 0.], [-float(s), float(c), 0.], [0., 0., 1.]])
            for i, ((x,y), h, size, c, s) in enumerate(zip(xy, z, scale, np.cos(angle), np.sin(angle)))]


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
    rocks = outcrops(track, ground)
    if rocks:
        stone = '/Game/Props/GreeceProps/GreElaSmallStones/SM_GreElaSmallLimestoneD'
        groups, files = encode_cells(rocks, [dict(path=stone)], fit, track, True, progress,
                                     index_start=start+len(records), exterior=True)
        records.extend(groups)
        cells.extend(files)
    return records, cells, dict(rock_outcrops=len(rocks), proxy_trees=len(trees), treeline_planes=len(planes), proxy_reach_m=REACH)

def atmosphere(raw, build):
    """Tune the generated stage's dynamic haze. Keep the host weather controller."""
    import re
    import struct
    from native import export_index
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.build.zen_write import rewrite_package

    pk = Package(raw)
    if build != '26756580' or not re.fullmatch(r'/Game/Levels/ContourLidar[0-9a-f]{12}', pk.name):
        raise ValueError('Unsupported desert atmosphere host.')
    # Build-specific scalar and linear colour slots. Do not modify references,
    # precomputed lighting, visibility, weather animation or component transforms.
    layouts = {
        'HeightFog': (0x44b97178783a1431, [0,1,14,19,24,35,39,47,67,75], [4,66],
                      {0: (.0024, .0062, .040, .037, .033, .29)}),
        'SkyAtmosphere': (0x4ec31ff54fba6831, [6,7,9,13,15,16,18,21,28,32,40,60,68], [59],
                          {4: (.17, .40, 1., 1.), 20: (.0072,), 64: (3.01,)})}
    changes = {}
    for name, (kind, fields, zeros, updates) in layouts.items():
        idx = export_index(pk, name)
        component = pk.exports[idx]
        body = bytearray(pk.export_bytes(component))
        r = Reader(body)
        if component.class_index != kind or r.header_full() != (fields, zeros):
            raise ValueError('Unexpected desert atmosphere layout for '+name)
        for offset, values in updates.items():
            struct.pack_into('<'+str(len(values))+'f', body, r.p+offset, *values)
        changes[idx] = bytes(body)
    result = rewrite_package(pk, changes)
    saved = Package(result)
    if (len(saved.exports) != len(pk.exports) or saved.imported_package_names() != pk.imported_package_names()
            or any(saved.export_bytes(saved.exports[i]) != changes.get(i, pk.export_bytes(e))
                   for i, e in enumerate(pk.exports))):
        raise ValueError('Desert atmosphere failed readback.')
    return result
