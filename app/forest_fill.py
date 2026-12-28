"""Survey-bound Welsh woodland, with a matching visual-only outer stand."""
from collections import Counter, deque

import numpy as np
from scipy.spatial import cKDTree

from ground_sampling import sample_heights
from habitat import noise, smooth

MARK = 'welsh-forest-v2-'
LITTER_MAX_SCALE = 1.58
REACH = 345.
OUTER_STEP = 10.4
TREES = ('SpruceWales05', 'SpruceWales02', 'SpruceWales06', 'SpruceWales08',
         'SpruceWales07', 'BeechBare03', 'SilverbirchWales07')
COVER = ('Willow_04a', 'WildGrass01', 'Ribwort_01', 'Drygrass09',
         'Stones_and_Pebbles_Pack_001', 'DeadBranchesqjuwd01')


def low_branch_litter(p):
    """Only surface debris from this recipe, within its generated scale range."""
    return (p['asset'] == '/Game/Props/Nature/DeadBranchesqjuwd/SM_DeadBranchesqjuwd01'
            and p.get('id', '').startswith(MARK + 'litter')
            and 0 < p['scale'] <= LITTER_MAX_SCALE)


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
    # Allow real breaks in the tree line. A persistent floor of scattered
    # full-size trees hides the view even where the stand field is lowest.
    return .025 + .975*smooth((edge+.60)/.51), age


def trees(xy, rng, outer=False):
    density, age = woodland(xy)
    draw = rng.random(len(xy))
    young = age + .42*draw < -.39
    species = np.where(young, np.where(draw < .68, 3, 2),
                       np.where(draw < .34, 0, np.where(draw < .78, 1, 2)))
    if not outer:
        broad = noise(xy, 26., 64) + .35*rng.random(len(xy))
        species[broad > .96] = 5
    scale = np.clip(1.04 + .13*age + rng.uniform(-.16, .16, len(xy)), .76, 1.31)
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


def generate(track, progress=lambda *_: None, *, manual=(), pavement=False):
    if pavement:
        from munster_forest import generate as paved
        return paved(track, progress, manual)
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

    xy = lattice(track, 3.05, 22., rng)
    density, species, scale = trees(xy, rng)
    keep = rng.random(len(xy)) < .98*density
    crown = np.array([5., 3.6, 3.5, 2.4, 1.8, 2.6, 1.3])[species]*scale
    add(xy[keep], species[keep], scale[keep], crown[keep]+.55, .92, 'canopy')
    xy = lattice(track, 1.79, 17., rng)
    density, age = woodland(xy)
    scrub = noise(xy, 6., 327)
    species = np.where(scrub > .23, 7, np.where(age < 0, 4, 6))
    keep = rng.random(len(xy)) < (.19+.53*smooth(scrub+.32))*(.56+.44*density)
    scale = rng.uniform(.55, 1.08, len(xy))
    add(xy[keep], species[keep], scale[keep], np.where(species[keep]==4, 2., 1.35), .96, 'scrub')

    # A low, broken carpet across the whole surveyed bank. Damp hollows
    # and the edges of clearings carry more grass than dense spruce stands.
    xy = lattice(track, 1.12, 18., rng)
    density, _ = woodland(xy)
    wet = noise(xy, 7., 583) + .43*noise(xy, 2.4, 375)
    keep = rng.random(len(xy)) < (.38+.57*smooth(wet+.55))*(1-.3*density)
    species = np.where(wet < -.54, 9, 8)
    size = rng.uniform(1.18, 1.72, len(xy))
    add(xy[keep], species[keep], size[keep], .85, 1.18, 'bank')

    # Sample by station for sub-metre shoulders, then recheck against all nearby bends.
    for layer, rate in [('verge', 38.), ('litter', 9.)]:
        count = int(rate*track.station[-1])
        st = rng.uniform(0, track.station[-1], count)
        i, u = profile._rows(st)
        def blend(a):
            return a[i]+(a[i+1]-a[i])*u[:, None]
        right = blend(profile.right)
        right /= np.maximum(np.linalg.norm(right, axis=1)[:, None], .0001)
        distance = rng.exponential(1.05 if layer=='litter' else 1.92, count)
        width = np.interp(st, track.station, track.width)
        sign = rng.choice([-1., 1.], count)
        xy = blend(profile.centres)+right*((width/2+distance+(.08 if layer=='litter' else .53))*sign)[:, None]
        patch = noise(xy, 2.5, 87)+.42*noise(xy, 9., 19)
        if layer=='litter':
            species = np.where((distance > .83) & (patch > .12), 12, 11)
            size = rng.uniform(.66, LITTER_MAX_SCALE, count)
            keep = patch > -.64
            clearance = .07
        else:
            species = np.where((distance > 1.35) & (patch > .56), 10,
                               np.where(noise(xy, 3., 741) > .55, 9, 8))
            # Short fine tufts at the wheel line, taller behind them.
            size = rng.uniform(1.03, 1.62, count)*np.where(species==10, .47, 1.)
            size *= .52 + .48*smooth(distance/1.05)
            keep = rng.random(count) < .62+.37*smooth(patch+.64)
            clearance = .49
        add(xy[keep], species[keep], size[keep], clearance, 1., layer)
    if not result:
        raise ValueError('No woodland fits this survey.')
    return dict(placements=result, stats=dict(recipe=MARK, placed=len(result), rejected_cliff=cliffs,
                asset_counts=dict(Counter(p['asset'] for p in result))))


def supported_spruces(rows):
    """Keep the outer spruce fringe in stands, after slope and clearance tests.

    A final thinning pass can strand a tree that originally had neighbours.
    Peel those leaves until each survivor has at least two other live crowns
    within one diagonal lattice step. The denser middle band anchors the edge.
    """
    keep = np.ones(len(rows), dtype=bool)
    ids = np.array([i for i, p in enumerate(rows) if p['id'].startswith(('forest-edge-1-', 'forest-edge-2-'))],
                   dtype=int)
    if not len(ids):
        return keep
    xy = [(rows[i]['x'], rows[i]['y']) for i in ids]
    outer = np.array([rows[i]['id'].startswith('forest-edge-2-') for i in ids])
    links = cKDTree(xy).query_ball_point(xy, OUTER_STEP*np.sqrt(2.), workers=1)
    degree = np.array([len(neighbours)-1 for neighbours in links])
    pending = deque(np.flatnonzero(outer & (degree < 2)))
    while pending:
        i = pending.popleft()
        keep[ids[i]] = False
        for j in links[i]:
            if outer[j] and keep[ids[j]]:
                degree[j] -= 1
                if degree[j] == 1:
                    pending.append(j)
    return keep


def outer_rows(track, *, pavement=False):
    if pavement:
        from munster_forest import fringe
        return fringe(track)
    rng = np.random.default_rng(8043)
    chunks = []
    assets = palette()
    for band, (low, high, step) in enumerate(((0., 48., 3.55), (48., 120., 5.9), (120., REACH, OUTER_STEP))):
        xy = lattice(track, step, high, rng)
        d = track.index.query(xy)[0]
        density, species, scale = trees(xy, rng, outer=True)
        # Recede into open moor in irregular fingers instead of a fixed radius.
        edge = smooth((REACH-d+68*noise(xy, 87., 231))/145.)
        # Retain mature stands at middle distance. Let exposed treetops
        # taper naturally into the moor instead of magnifying the last row.
        far = smooth((d-48.)/140.)
        fringe = smooth((d-180.)/(REACH-180.))
        scale *= 1. + .32*far - .54*fringe
        density += .24*far*(1.-density)
        keep = (d >= low) & (rng.random(len(d)) < density*edge)
        chunks.extend(rows(xy[keep], species[keep], scale[keep], rng, 'forest-edge-'+str(band)+'-', assets))
    # Break up the transition behind the last row of hand-editable trees.
    # Short young spruce fill only part of the visible strip beyond the rim.
    xy = lattice(track, 3.2, 39., rng)
    d = track.index.query(xy)[0]
    stand, age = woodland(xy)
    patch = smooth(.38 + noise(xy, 11., 311) - .3*age)
    keep = rng.random(len(xy)) < stand*patch*smooth((39.-d)/17.)
    saplings = xy[keep]
    if len(saplings):
        chunks.extend(rows(saplings, np.full(len(saplings), 4), rng.uniform(.66, 1.3, len(saplings)),
                           rng, 'forest-edge-scrub-', assets))
    # A clearing should open the canopy, not strip the ground bare. Carry
    # the bank's damp patches across the survey rim. Let the terrain fitter
    # clip the inner boundary, including on wider surveys and hairpins.
    for layer, step, reach in [('willow', 2.35, 62.), ('grass', 1.72, 35.)]:
        xy = lattice(track, step, reach, rng)
        d = track.index.query(xy)[0]
        stand, _ = woodland(xy)
        wet = noise(xy, 7., 583) + .43*noise(xy, 2.4, 375)
        if layer == 'willow':
            clump = smooth(.41 + noise(xy, 6., 327) + .28*wet)
            chance = (.14 + .59*clump)*(1.-.54*stand)
            index, size = 7, (1., 1.62)
        else:
            chance = (.34 + .53*smooth(wet+.55))*(1.-.50*stand)
            index, size = 8, (1.16, 1.82)
        fade = smooth((reach-d)/(.56*reach))
        keep = rng.random(len(d)) < chance*fade
        if np.any(keep):
            count = int(keep.sum())
            chunks.extend(rows(xy[keep], np.full(count, index), rng.uniform(*size, count),
                               rng, 'forest-edge-'+layer+'-', assets))
    return chunks
