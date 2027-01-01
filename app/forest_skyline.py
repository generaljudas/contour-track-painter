"""Welsh treelines on the distant, non-driving Forest Gravel hills."""
from collections import Counter

import numpy as np

from forest_canopy import SPRUCE_MESHES
from forest_fill import lattice
from forest_background import REACH, projection
from ground_sampling import sample_heights
from habitat import noise, smooth

LINE = '/Game/Environments/RallyShared/MaterialInstances/M_Treeline_Wales'
MATERIALS = (LINE, LINE+'_SmallFar')
# Full paths confirmed on live instances in both Hafren levels, build 26756580.
HILLSIDE = ('/Game/Foliage/Trees/SpruceWales/SM_SpruceWales05',
            '/Game/Foliage/Trees/SpruceWales/SM_SpruceWales06')
SPRUCE_START_M = 205.
PANEL_LIMIT = 10400
SPRUCE_LIMIT = 16500


def separate_outer(track, plants, assets):
    """Keep every tree. Use the stock billboard for distant automatic spruce only."""
    if not plants:
        return [], []
    xy = np.asarray([p['position'][:2] for p in plants])
    distance = track.index.query(xy)[0]
    near, far = [], []
    for plant, d in zip(plants, distance, strict=True):
        distant = (plant['id'].startswith('forest-edge-2-') and d >= SPRUCE_START_M
                   and assets[plant['mesh']]['path'] in SPRUCE_MESHES)
        (far if distant else near).append(plant)
    return near, far


def _spruce(track, ground, light):
    """Plantations between the editable forest and more distant silhouettes."""
    rng = np.random.default_rng(8461)
    xy = lattice(track, 9.1, 815., rng)
    distance, road = track.index.query(xy)
    tone = light(xy)
    # Follow broad, dark woodland patches. Keep pale rides and fields open.
    stand = .65*noise(xy, 206., 423)+.35*noise(xy, 56., 502)
    cover = smooth((69.-tone+20.*stand)/26.)
    # Overlap the existing forest at the material join. On steep slopes
    # across a valley, allow fingers of trees to continue into the nearest
    # clearings. Keep the same open fields on distant and level ground.
    fade = smooth((distance-187.)/60.)*(1.-smooth((distance-460.)/355.))
    edge = distance + 67.*noise(xy, 78., 719)
    shoulder = smooth((474.-edge)/165.)*smooth((125.-tone)/22.)
    roll = rng.random(len(xy))
    take = (distance >= SPRUCE_START_M) & (roll < np.maximum(cover, shoulder)*fade*.83)
    xy, road = xy[take], road[take]
    slope = np.empty_like(xy)
    z = sample_heights(ground, xy, gradients=slope)
    facing = np.sum(slope*(xy-track.points[road, :2]), axis=1)/distance[take]
    climb = shoulder[take]*smooth((facing-.046)/.19)
    planted = roll[take] < np.maximum(cover[take], climb)*fade[take]*.83
    keep = np.flatnonzero(planted & np.isfinite(z) & (facing >= -.18) & (np.linalg.norm(slope, axis=1) < .67))
    if len(keep) > SPRUCE_LIMIT:
        keep = np.sort(rng.choice(keep, SPRUCE_LIMIT, replace=False))
    xy = xy[keep]
    size = np.clip(1.23+.22*noise(xy, 80., 747)+rng.uniform(-.17, .17, len(xy)), .83, 1.65)
    angle = rng.uniform(-np.pi, np.pi, len(xy))
    # Mix younger trees with the large crowns. The narrow, bare-trunked
    # model stands out as a line of bright posts at these distances.
    variety = rng.random(len(xy))+.24*noise(xy, 84., 265)
    young = variety > .81
    roots = z[keep]-np.where(young, 1.5, 2.05)*size
    return [dict(id='forest-spur-'+str(i), mesh=int(young[i]), scale=float(k),
                 position=[float(x), float(y), float(h)],
                 axes=[[float(c), float(s), 0.], [-float(s), float(c), 0.], [0., 0., 1.]])
            for i, ((x, y), h, k, c, s) in enumerate(zip(xy, roots, size, np.cos(angle), np.sin(angle)))]


def _stands(track, ground, rng, light):
    """Start broken stands on slopes visible from the driving corridor."""
    xy = lattice(track, 55., REACH, rng)
    distance, road = track.index.query(xy)
    grade = np.empty_like(xy)
    z = sample_heights(ground, xy, gradients=grade)
    # A sheltered clearing or a large open moor should continue across
    # successive folds. Prefer uphill faces, without ruling out a crest.
    stand = noise(xy, 239., 781)+.42*noise(xy, 112., 158)
    slope = np.sum(grade*(xy-track.points[road, :2]), axis=1)/np.maximum(distance, 1.)
    visible = .12+.88*smooth((slope+.22)/.32)
    tone = light(xy)
    cover = .45*smooth((stand+.49)/.78)*visible*(.27+.73*smooth((91.-tone)/46.))
    fade = smooth((REACH-distance)/780.)*smooth((distance-435.)/250.)
    take = np.isfinite(z) & (rng.random(len(xy)) < cover*fade)
    take &= np.linalg.norm(grade, axis=1) < .58
    ids = np.flatnonzero(take)
    limit = min(PANEL_LIMIT, 4350+int(.84*track.station[-1]))//10
    if len(ids) > limit:
        ids = np.sort(rng.choice(ids, limit, replace=False))
    return xy[ids], grade[ids], road[ids]


def _angle(xy, grade, road):
    # Keep the bases near level except where a contour would be edge-on
    # to the road. The width axis of the centred 1 m panel is local X.
    face = np.arctan2(road[:, 1]-xy[:, 1], road[:, 0]-xy[:, 0])
    normal = np.arctan2(grade[:, 1], grade[:, 0])
    # Use the shorter turn toward either direction of the contour. Never
    # let its bearing turn a treeline into a sliver from the nearest bend.
    turn = (normal-face+np.pi/2) % np.pi-np.pi/2
    bias = smooth(np.linalg.norm(grade, axis=1)/.16)
    return face+np.pi/2+np.clip(turn, -.48, .48)*bias


def candidates(track, ground, light):
    rng = np.random.default_rng(63351)
    centres, grad, road = _stands(track, ground, rng, light)
    n = len(centres)
    angle = _angle(centres, grad, track.points[road])+rng.uniform(-.32, .32, n)
    count = rng.integers(6, 15, n)
    group = np.repeat(np.arange(n), count)
    size = len(group)
    along = np.arange(size)-(np.cumsum(count)-(count+1)*.5)[group]
    along = (along+rng.uniform(-.26, .26, size))*rng.uniform(7.5, 11., n)[group]
    across = rng.normal(0., 5.6, size)
    c, s = np.cos(angle[group]), np.sin(angle[group])
    xy = centres[group]+np.column_stack((c*along-s*across, s*along+c*across))
    distance, road = track.index.query(xy)
    grade = np.empty_like(xy)
    z = sample_heights(ground, xy, gradients=grade)
    angle = _angle(xy, grade, track.points[road])+rng.uniform(-.22, .22, size)
    c, s = np.cos(angle), np.sin(angle)
    tone = light(xy)
    small = rng.random(n)[group] < .04+.39*smooth((tone-56.)/44.)
    width = np.where(small, rng.uniform(5., 9., size), rng.uniform(12., 21., size))
    height = rng.uniform(16., 26., n)[group]*rng.uniform(.85, 1.14, size)
    height[small] = rng.uniform(4.5, 7.5, small.sum())
    # Seat the whole strip. At a triangle boundary the lowest point is
    # not necessarily under its centre, even for a moderate slope.
    tips = np.column_stack([c, s])*width[:, None]
    levels = np.stack([z]+[sample_heights(ground, xy+tips*a) for a in (-.5, -.25, .25, .5)])
    base = levels.min(axis=0)-.095*height
    keep = np.isfinite(base) & (np.linalg.norm(grade, axis=1) < .66)
    keep &= (levels.max(axis=0)-base < height*.42)
    keep &= (distance >= 390.) & (distance <= REACH) & ((tone < 100.) | small)
    result = {m: [] for m in MATERIALS}
    ids = np.flatnonzero(keep)
    if len(ids) > PANEL_LIMIT:
        ids = np.sort(rng.choice(ids, PANEL_LIMIT, replace=False))
    for i in ids:
        result[MATERIALS[int(small[i])]].append(dict(
            id='forest-line-'+str(i), mesh=0, scale=float(width[i]),
            position=[float(xy[i, 0]), float(xy[i, 1]), float(base[i])],
            axes=[[float(c[i]), float(s[i]), 0.], [-float(s[i]), float(c[i]), 0.],
                  [0., 0., float(height[i]/width[i])]]))
    return result


def encode(track, mesh, fit, start, progress):
    from native_foliage import TREELINE
    from new_stage_cook import encode_cells
    from project import Ground

    vertices, faces = mesh[:2]
    inside = track.index.query(vertices[:, :2])[0] <= REACH+100.
    surface = dict(vertices=vertices, triangles=faces[inside[faces].any(axis=1)])
    ground = Ground(dict(track.road, terrain={'skyline': surface}))
    light = projection(track).light
    stands = candidates(track, ground, light)
    spruce = _spruce(track, ground, light)
    assets = [dict(path=path) for path in HILLSIDE]
    records, cells = encode_cells(spruce, assets, fit, track, False, progress,
                                   index_start=start, exterior=True, proxies=True, forest=True)
    models = Counter({path: 0 for path in HILLSIDE})
    for record in records:
        models[record['mesh']] += record['instances']
    expected = Counter(HILLSIDE[p['mesh']] for p in spruce)
    if models != expected or models.keys() != set(HILLSIDE):
        raise ValueError('Incomplete Welsh hillside stands.')
    trees = len(records)
    for material, plants in stands.items():
        if not plants:
            continue
        group, data = encode_cells(plants, [dict(path=TREELINE)], fit, track, False, progress,
                                   index_start=start+len(records), exterior=True, proxies=True,
                                   forest=True, welsh_line=material)
        if sum(r['instances'] for r in group) != len(plants):
            raise ValueError('Incomplete Welsh treeline.')
        records.extend(group)
        cells.extend(data)
    return records, cells, dict(welsh_treelines={k: len(v) for k, v in stands.items()},
                                treeline_cells=len(records)-trees, treeline_reach_m=REACH,
                                spruce_proxies=len(spruce), spruce_cells=trees, welsh_spruce=dict(models))
