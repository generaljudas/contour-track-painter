"""Survey-bound Welsh woodland, with a matching visual-only outer stand."""
from collections import Counter

import numpy as np
from scipy.spatial import cKDTree

from ground_sampling import sample_heights
from habitat import noise, smooth

MARK = 'welsh-forest-v1-'
REACH = 230.
TREES = ('SpruceWales05', 'SpruceWales02', 'SpruceWales06', 'SpruceWales08',
         'SpruceWales07', 'BeechBare03', 'SilverbirchWales07')
COVER = ('Willow_04a', 'WildGrass01', 'Ribwort_01', 'Drygrass09',
         'Stones_and_Pebbles_Pack_001', 'DeadBranchesqjuwd01')


def palette():
    from project import catalog
    paths = {a['source'][3:]: path for path, a in catalog().items()
             if a['available'] and path.startswith(('/Game/Foliage/', '/Game/Props/'))
             and '/DestructibleTrees/' not in path and a['source'].startswith('SM_')}
    missing = set(TREES + COVER) - paths.keys()
    if missing:
        raise ValueError('Missing installed Welsh scenery: '+', '.join(sorted(missing)))
    return [paths[name] for name in TREES + COVER]


def woodland(xy):
    """Correlated open clearings, mature plantations, regeneration and scrub."""
    stand = noise(xy, 92., 73) + .44*noise(xy, 31., 29)
    edge = stand + .24*noise(xy, 9., 42)
    age = noise(xy, 48., 102) + .33*noise(xy, 14., 77)
    return smooth((edge+.75)/.67), age


def trees(xy, rng, outer=False):
    density, age = woodland(xy)
    draw = rng.random(len(xy))
    young = age + .42*draw < -.12
    species = np.where(young, np.where(draw < .68, 3, 2),
                       np.where(draw < .39, 0, np.where(draw < .70, 1, 2)))
    if not outer:
        broad = noise(xy, 26., 64) + .35*rng.random(len(xy))
        species[broad > .84] = 5
    scale = np.clip(.97 + .16*age + rng.uniform(-.19, .19, len(xy)), .67, 1.29)
    return density, species, scale


def rows(xy, species, scale, rng, prefix, assets):
    angles = rng.uniform(-np.pi, np.pi, len(xy))
    return [dict(id=prefix+str(i), asset=assets[int(j)], x=float(x), y=float(y),
                 scale=float(s), angle=float(a), radius=1.)
            for i, ((x, y), j, s, a) in enumerate(zip(xy, species, scale, angles))]


def lattice(track, step, reach, rng):
    """Enumerate only occupied world tiles, including on long diagonal routes."""
    centres = track.points[:, :2]
    span = step*8
    tiles = np.unique(np.floor(centres/span).astype(int), axis=0)
    r = int(np.ceil(reach/span))
    cells = {(x+i, y+j) for x, y in tiles for i in range(-r, r+1) for j in range(-r, r+1)}
    origin = np.array(sorted(cells))*span
    grid = np.indices((8, 8)).reshape(2, -1).T
    xy = (origin[:, None, :] + step*grid).reshape(-1, 2)
    xy += step*rng.uniform(.13, .87, xy.shape)
    d = track.index.query(xy)[0]
    return xy[d < reach]


def generate(track, progress=lambda *_: None, *, manual=()):
    from greece_soft_fill import _RoadProfiles
    assets = palette()
    rng = np.random.default_rng(71259)
    progress('Mapping the verge and steep cuts on the survey.')
    profile = _RoadProfiles(track)
    reserved = cKDTree(manual) if len(manual) else None
    length = track.station[-1]
    runout = min(120., length-3016.) if length >= 3041 else 25.
    finish = length-track.road.get('showcase_runout_m', track.road.get('authored_runout_m', runout))
    result = []
    cliffs = 0

    def add(xy, species, scale, margin, limit, layer):
        nonlocal cliffs
        for part, ix in enumerate(np.array_split(np.arange(len(xy)), max(1, (len(xy)+31999)//32000))):
            progress('Planting '+layer+' on surveyed faces.')
            q, j, size = xy[ix], species[ix], scale[ix]
            st, _, _, clear = profile._project(q, sorted_candidates=True)
            keep = clear >= np.broadcast_to(margin, len(xy))[ix]
            # Leave sightlines and working space for start/finish furniture.
            near_gate = (st < 45.) | (st > length-32.) | (abs(st-finish) < 14.) | (abs(st-finish+100) < 6.)
            keep &= ~near_gate | (clear > 5.) | ((j >= 8) & (j != 12) & (j != 10))
            if reserved is not None:
                keep &= reserved.query(q)[0] >= np.where(j < 7, 2.7, .65)
            ix2 = np.flatnonzero(keep)
            grades = np.empty(len(ix2))
            z = sample_heights(track.ground, q[ix2], grades=grades)
            cliffs += int(np.sum(grades >= 1.))
            ok = np.isfinite(z) & (grades < limit)
            ok &= rng.random(len(ok)) < smooth((limit-grades)/.35)
            ids = ix2[ok]
            result.extend(rows(q[ids], j[ids], size[ids], rng, MARK+layer+str(part)+'-', assets))

    xy = lattice(track, 3.55, 22., rng)
    density, species, scale = trees(xy, rng)
    keep = rng.random(len(xy)) < .92*density
    crown = np.array([5., 3.6, 3.5, 2.4, 1.8, 2.6, 1.3])[species]*scale
    add(xy[keep], species[keep], scale[keep], crown[keep]+.55, .92, 'canopy')
    xy = lattice(track, 1.63, 17., rng)
    density, age = woodland(xy)
    scrub = noise(xy, 6., 327)
    species = np.where(scrub > .51, 7, np.where(age < 0, 4, 6))
    keep = rng.random(len(xy)) < (.14+.58*smooth(scrub+.32))*(.48+.52*density)
    scale = rng.uniform(.55, 1.08, len(xy))
    add(xy[keep], species[keep], scale[keep], np.where(species[keep]==4, 2., 1.35), .96, 'scrub')

    # Sample by station for sub-metre shoulders, then recheck against all nearby bends.
    for layer, rate in [('verge', 33.), ('litter', 12.)]:
        count = int(rate*track.station[-1])
        st = rng.uniform(0, track.station[-1], count)
        i, u = profile._rows(st)
        def blend(a):
            return a[i]+(a[i+1]-a[i])*u[:, None]
        right = blend(profile.right)
        right /= np.maximum(np.linalg.norm(right, axis=1)[:, None], .0001)
        distance = rng.exponential(1.05 if layer=='litter' else 2.25, count)
        width = np.interp(st, track.station, track.width)
        sign = rng.choice([-1., 1.], count)
        xy = blend(profile.centres)+right*((width/2+distance+(.08 if layer=='litter' else .49))*sign)[:, None]
        patch = noise(xy, 2.5, 87)+.42*noise(xy, 9., 19)
        if layer=='litter':
            species = np.where((distance > .83) & (patch > .12), 12, 11)
            size = rng.uniform(.66, 1.58, count)
            keep = patch > -.64
            clearance = .07
        else:
            species = np.where((distance > 1.) & (patch > .37), 10,
                               np.where(noise(xy, 2., 741) > .23, 9, 8))
            size = rng.uniform(.64, 1.26, count)*np.where(species==10, .68, 1.)
            keep = rng.random(count) < .28+.71*smooth(patch+.64)
            clearance = .48
        add(xy[keep], species[keep], size[keep], clearance, 1., layer)
    if not result:
        raise ValueError('No woodland fits this survey.')
    return dict(placements=result, stats=dict(recipe=MARK, placed=len(result), rejected_cliff=cliffs,
                asset_counts=dict(Counter(p['asset'] for p in result))))


def outer_rows(track):
    rng = np.random.default_rng(8043)
    chunks = []
    assets = palette()
    for band, (low, high, step) in enumerate(((0., 47., 4.1), (47., 104., 6.3), (104., REACH, 10.))):
        xy = lattice(track, step, high, rng)
        d = track.index.query(xy)[0]
        density, species, scale = trees(xy, rng, outer=True)
        # Recede into open moor in irregular fingers instead of a fixed radius.
        edge = smooth((REACH-d+40*noise(xy, 87., 231))/100.)
        keep = (d >= low) & (rng.random(len(d)) < density*edge)
        chunks.extend(rows(xy[keep], species[keep], scale[keep], rng, 'forest-edge-'+str(band)+'-', assets))
    return chunks
