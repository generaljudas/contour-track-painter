"""Continuous ground-cover intensities in physical XY. Tiles only schedule random draws."""
from collections import Counter
import math

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

from greece_soft_fill import (BLOCK_M, CLIFF_GRADE, MIN_CLEARANCE_M, WIDE_GRASS, STRAW,
                              CLUMP, PREFIX, _RoadProfiles)
from ground_sampling import sample_heights

VERSION = 2
MARK = PREFIX + 'v2-'
TILE = 8
TAIL = 54.
STEP = .5


def smooth(x):
    t = np.clip(x, 0., 1.)
    return t*t*t*(10 + t*(6*t-15))


def noise(xy, size, seed):
    """Continuous, independently rotated value noise. No texture or repeating tile."""
    angle = seed * 2.399963229728653
    c, s = math.cos(angle), math.sin(angle)
    uv = (xy @ np.array([[c, -s], [s, c]])) / size
    cell = np.floor(uv).astype(np.int64)
    u, v = smooth(uv-cell).T
    start = cell[:, 0]*73856093 + cell[:, 1]*19349663 + seed*83492791

    def at(offset):
        h = (start + offset) & 0xffffffff
        h = ((h ^ (h >> 16))*0x45d9f3b) & 0xffffffff
        h = ((h ^ (h >> 16))*0x45d9f3b) & 0xffffffff
        return h / 2147483648. - 1.

    return ((1-v)*((1-u)*at(0) + u*at(73856093))
            + v*((1-u)*at(19349663) + u*at(93205756)))


def lateral(samples, side, lo, hi, axis):
    """Unit mass per band. A lone observation only weakly refines the broad prior."""
    prior = ((axis >= lo) & (axis < hi)).astype(float)
    if not prior.any():
        return prior
    prior /= (hi-lo)/STEP
    values = [x for bank, _, x in samples if bank == side and lo <= x < hi]
    if values:
        empirical = np.histogram(values, np.arange(len(axis)+1)*STEP)[0] / len(values)
        independent = len(set(round(x, 1) for x in values))
        weight = independent/(independent+12.)
        prior = (1-weight)*prior + weight*empirical
    sigma = np.interp(lo, [0, 5, 10, 20, 40, 100], [.62, .95, 1.8, 4., 9., 18.])
    return gaussian_filter1d(prior, sigma/STEP, mode='reflect') / STEP


def intensity(profile, road, eligible, installed, trial=None):
    """Blend overlapping composition samples and a curvature-conditioned population mean."""
    assets = sorted((set(eligible)-{WIDE_GRASS}) | ({STRAW, CLUMP} & set(installed)))
    index = {asset: i for i, asset in enumerate(assets)}
    bands = profile['band_bounds']
    templates = profile['blocks']
    labels = np.array([b['class'] for b in templates])
    signs = np.array([b['turn_sign'] for b in templates])
    axis = (np.arange(320)+.5)*STEP
    keys, entries = {}, []
    for i, block in enumerate(templates):
        for asset, side, band, count in block['counts']:
            lo, hi = bands[band]
            if asset not in eligible or lo >= axis[-1]:
                continue
            key = asset, side, lo, hi or 250.
            entries.append((i, keys.setdefault(key, len(keys)), count))
    counts = np.zeros((len(templates), len(keys)))
    for i, j, count in entries:
        counts[i, j] += count
    middle = np.arange(road.start, road.end+BLOCK_M, BLOCK_M)
    rng = np.random.default_rng([681212, trial.seed] if trial else 681212)
    mixes = []
    for station in middle:
        turn = road.heading(min(station, road.end))
        bent, tight = smooth((abs(turn)-3)/18), smooth((abs(turn)-26)/36)
        weights = np.zeros(len(templates))
        for label, mass in [('gentle', 1-bent), ('bend', bent*(1-tight)), ('tight', tight)]:
            prob = (labels == label) * np.where(signs*turn >= 0, 1., .28)
            if prob.sum():
                weights += mass*prob/prob.sum()
        if not weights.sum():
            weights[:] = 1.
        weights /= weights.sum()
        if trial:
            # Reduce the association between the upcoming turn and the plant mix.
            weights = .55*weights + .45/len(weights)
        # Shared draws preserve the association between plant families. Even a
        # rare template cannot switch an entire population on at a single line.
        selected = rng.choice(len(weights), 2, p=weights)
        mixes.append(.28*(weights @ counts) + .72*counts[selected].mean(axis=0))
    mixes = gaussian_filter1d(np.array(mixes), 1.35, axis=0, mode='reflect')
    rates = np.zeros((2, len(middle), len(axis), len(assets)), dtype=np.float32)
    for (source, side, lo, hi), k in keys.items():
        curve = lateral(eligible[source]['samples'], side, lo, hi, axis)
        # Station is in physical metres. Count and width scale together.
        density = mixes[:, k, None]*curve[None, :]/BLOCK_M
        targets = [(STRAW, 2), (CLUMP, 1)] if source == WIDE_GRASS else [(source, 1)]
        for path, ratio in targets:
            if path in index:
                rates[int(side == 'right'), :, :, index[path]] += ratio*density
    # Empirical correction for valid-area loss from soft masks and spacing.
    return assets, rates*1.12


def evaluate(rates, side, station, distance):
    """Bilinear interpolation of rates, including species mix, before sampling."""
    s = np.clip(station/BLOCK_M, 0, rates.shape[1]-1.000001)
    d = np.clip(distance/STEP-.5, 0, rates.shape[2]-1.000001)
    i, j = s.astype(int), d.astype(int)
    u, v = (s-i)[:, None], (d-j)[:, None]
    bank = (side > 0).astype(int)
    a = rates[bank, i, j]*(1-v) + rates[bank, i, j+1]*v
    b = rates[bank, i+1, j]*(1-v) + rates[bank, i+1, j+1]*v
    return a*(1-u) + b*u


def ground_metres(road, station, side, offset):
    """Use arc length as context. Beyond a profile, extend its last usable excess."""
    i, a = road._rows(station)
    result = offset.copy()
    for sign, arc in road.cumulative.items():
        ids = np.flatnonzero(side == sign)
        d = np.minimum(offset[ids]/road.scale, arc.shape[1]-1)
        j = np.minimum(d.astype(int), arc.shape[1]-2)
        f = d-j
        def row_distance(row):
            return arc[row, j]*(1-f)+arc[row, j+1]*f
        z = row_distance(i[ids])*(1-a[ids])+row_distance(i[ids]+1)*a[ids]
        result[ids] += z-d*road.scale
    return result


def rim_index(track):
    from imperial_dunes import survey_rim, subdivide
    rim, edges = survey_rim(track.road)
    vertices, edges = subdivide(rim, np.zeros_like(rim), edges)
    return cKDTree(vertices[:, :2]), edges


def tiles(road, rim, exterior):
    """Cover the survey and both end caps. Sample open areas and tight bends once."""
    # Only cells near the outer rim can contribute to the apron. For inside
    # draws use the actual terrain index so broad surveys are not truncated.
    if exterior:
        radius = math.ceil(TAIL/TILE)+1
        shift = np.mgrid[-radius:radius+1, -radius:radius+1].reshape(2, -1).T
        border = np.unique(np.floor(rim.data/TILE).astype(int), axis=0)
        grid = np.unique((border[:, None]+shift).reshape(-1, 2), axis=0)
        return grid[rim.query((grid+.5)*TILE)[0] < TAIL+7]
    index = road.track.ground.index
    cells = set(index.cells)
    for i in index.large:
        a, b = np.floor(index.low[i]/index.cell_size).astype(int)
        c, d = np.floor(index.high[i]/index.cell_size).astype(int)
        cells.update((x, y) for x in range(a, c+1) for y in range(b, d+1))
    scale = int(index.cell_size/TILE)
    if scale*TILE != index.cell_size:
        raise ValueError('Incompatible terrain index spacing.')
    shifts = np.mgrid[0:scale, 0:scale].reshape(2, -1).T
    return (np.array(sorted(cells))[:, None]*scale + shifts).reshape(-1, 2)


def desert_context(distance):
    """Continue the 12-16 m verge community through twice the 16 m survey width."""
    return np.interp(distance, [0., 16., 24., 32., 54., 68.], [0., 16., 12., 16., 54., 68.])


def proposals(road, grid, exterior, *, imperial=True, trial=None):
    """Poisson proposals per square metre. Each world tile owns an independent stream."""
    distances = road.track.index.query((grid+.5)*TILE)[0]
    context = distances/road.scale
    if exterior and not imperial:
        context = desert_context(context)
    rates = np.interp(context, [0, 11, 18, 28, 50, 90],
                      [15., 14., 6., 2., .8, .42])
    if exterior and imperial:
        rates = np.minimum(rates, 1.5)
    batch, count = [], 0
    for k, ((x, y), rate) in enumerate(zip(grid, rates)):
        key = [831251, int(x)&0xffffffff, int(y)&0xffffffff]
        rng = np.random.default_rng(key + [trial.seed, 1] if trial else key)
        n = rng.poisson(rate*TILE*TILE)
        if n:
            values = rng.random((n, 8))
            values[:, :2] = (values[:, :2]+[x, y])*TILE
            values[:, 2] *= rate
            batch.append(values)
            count += n
        if count >= 16000 or k == len(grid)-1:
            if count:
                yield k, np.vstack(batch)
            batch, count = [], 0


def transition(depth, xy, woody, imperial):
    """Depth is positive on paintable ground and negative out on the sand."""
    width = 1 + .37*noise(xy, 23., 79) + .18*noise(xy, 6., 41)
    if not imperial:
        return smooth((depth + TAIL) / (np.where(woody, 22., 16.)*width))
    # Different crossover and runout for each layer. At the seam both paths
    # evaluate exactly the same function. Keep the hard support at 54 m.
    inner = np.where(woody, 20., 12.)*width
    reach = np.minimum(TAIL, np.where(woody, 24., 39.)*width)
    return smooth((depth+reach)/(inner+reach))**1.6


def neighbours(road, xy, s, side, offset, context, rates, density):
    """Crossfade ownership at switchbacks and terminal caps without double scattering."""
    # At an end, the sign flips along the outgoing tangent. Blend through it.
    end = np.flatnonzero((s < .01) | (s > road.end-.01))
    if len(end):
        i = np.where(s[end] < .01, 0, -1)
        lateral = np.abs(np.sum((xy[end]-road.centres[i])*road.right[i], axis=1))
        blend = .5*smooth(1-lateral/15.)
        opposite = evaluate(rates, -side[end], s[end]-road.start, context[end])
        density[end] += blend[:, None]*(opposite-density[end])
    # Look for competing, nonlocal route segments. A second arm must be close
    # enough to matter in XY and far enough away in station to be independent.
    ids = np.flatnonzero(offset > 6.)
    if not len(ids):
        return
    dist, nodes = road.arm_index.query(xy[ids], k=list(range(1, min(14, len(road.arm_ids))+1)))
    nodes = road.arm_ids[nodes]
    remote = np.abs(road.station[nodes]-s[ids, None]) > np.maximum(32., offset[ids, None]*1.3)
    remote &= dist < offset[ids, None]+12.
    take = remote.any(axis=1)
    ii = ids[take]
    if not len(ii):
        return
    j = nodes[take, remote[take].argmax(axis=1)]
    delta = xy[ii]-road.centres[j]
    d = np.linalg.norm(delta, axis=1)
    second = np.where((delta*road.right[j]).sum(axis=1) >= 0, 1, -1)
    weights = .5*smooth(1-(d-offset[ii])/10.)
    other = evaluate(rates, second, road.station[j]-road.start, context[ii])
    density[ii] += weights[:, None]*(other-density[ii])


def _draw(road, rates, random, rim, boundary, woody, radii, sizes, imperial, exterior, trial=None, mixture=None):
    from horizon import _inside
    xy = random[:, :2]
    if exterior:
        take = (rim.query(xy)[0] <= TAIL+.1) & ~_inside(xy, boundary)
        random = random[take]
        xy = random[:, :2]
    if not len(xy):
        return None
    s, side, offset, clear = road._project(xy, sorted_candidates=True)
    ok = clear >= MIN_CLEARANCE_M
    if road.window:
        ok &= (s >= road.start) & (s <= road.end)
    s, side, offset, clear, random = (a[ok] for a in (s, side, offset, clear, random))
    xy = random[:, :2]
    dist = ground_metres(road, s, side, offset)/road.scale
    # Lose the road's influence gradually. Keep the outer mixture available
    # on caps, steep banks and long aprons without requiring a donor strip.
    far = smooth((dist-18.)/50.)
    context = dist - far*np.maximum(0., dist-68.)
    if exterior and not imperial:
        context = desert_context(context)
    density = evaluate(rates, side, s-road.start, context)
    neighbours(road, xy, s, side, offset, context, rates, density)
    if trial:
        trial.desert(xy, density, mixture)
    total = density.sum(axis=1)
    # Bound the random-field multiplier before the costlier terrain checks.
    keep = random[:, 2] < total*3.7
    if not keep.any():
        return None
    random, s, clear, far, density, total, dist, side = (
        a[keep] for a in (random, s, clear, far, density, total, dist, side))
    xy = random[:, :2]
    j = (density.cumsum(axis=1) < (random[:, 3]*total)[:, None]).sum(axis=1)
    j = np.minimum(j, len(woody)-1)
    size = sizes[j, 1]+(2*random[:, 4]-1)*np.where(random[:, 4] < .5,
        sizes[j, 1]-sizes[j, 0], sizes[j, 2]-sizes[j, 1])
    size = np.clip(size, .05, 10.)
    trees = woody[j]
    margin = clear-np.maximum(MIN_CLEARANCE_M, radii[j]*size)
    shoulder = smooth(margin/np.where(trees, 2.3, .36+.28*noise(xy, 5., 87)))
    if not imperial and not exterior:
        # A narrow line of low boxthorn grows a little nearer straights and
        # outside bends. Keep the whole crown clear of every arm. Retain the
        # original setback at the apex and avoid moving existing plants.
        ids = np.flatnonzero(trees & (clear < 5.5) & (radii[j]*size < 2.1) & (margin > .35))
        if len(ids):
            inside = side[ids]*np.interp(s[ids], road.station, road.cover_turn)
            limit = smooth((12.-inside)/12.) * smooth((5.5-clear[ids])/2.)
            closer = smooth((margin[ids]-.35)/1.05)
            shoulder[ids] += limit*np.maximum(0., 1.68*closer-shoulder[ids])
    depth = rim.query(xy)[0]
    near = depth < (TAIL+1.1 if exterior else 33.)
    if near.any():
        # Exact point-to-edge distance near the boundary avoids scallops.
        from imperial_dunes import project_rim
        foot = project_rim(rim.data, road.rim_edges, xy[near])
        depth[near] = np.linalg.norm(xy[near]-foot, axis=1)
    if exterior:
        depth = -depth
    fade = transition(depth, xy, trees, imperial)
    # A little independent, spatially coherent variation within shared patches.
    family = np.where(trees, noise(xy, 14., 332), noise(xy, 3.6, 553))
    patch = (.82*noise(xy, 32., 18) + 1.03*noise(xy, 8., 47)
             + .92*noise(xy, 1.9, 124) + .56*family)
    strength = .54 + .46*far
    multiplier = np.exp(np.minimum(1.3, patch*strength-.34*strength**2))
    keep = random[:, 2] < total*multiplier*shoulder*fade
    if not keep.any():
        return None
    return np.column_stack((xy, j, size, random[:, 5]*(2*math.pi)-math.pi,
                            random[:, 6], s, dist, random[:, 7], side))[keep]


def slope_weight(grade):
    return 1.-smooth((grade-.55)/.45)


def space(points, woody, radii, manual):
    """Local priority conflicts in metres across all cells, with variable crown spacing."""
    xy = points[:, :2]
    j = points[:, 2].astype(int)
    tall = woody[j]
    keep = np.ones(len(xy), bool)
    if len(manual):
        keep &= cKDTree(manual).query(xy)[0] > np.where(tall, 1.6, .32)
    ids = np.flatnonzero(tall & keep)
    if len(ids):
        r = np.clip(radii[j[ids]]*points[ids, 3]*.32, .32, 2.8)
        pairs = cKDTree(xy[ids]).query_pairs(2*r.max(), output_type='ndarray')
        a, b = pairs.T
        nearby = np.linalg.norm(xy[ids[a]]-xy[ids[b]], axis=1) < r[a]+r[b]
        a, b = ids[a[nearby]], ids[b[nearby]]
        keep[np.where(points[a, 5] < points[b, 5], a, b)] = False
    return points[keep]


# Full mesh heights in metres, rounded up for the installed Greece palette.
GRASS_HEIGHT = {'SM_HighGrass_01': 1.61, 'SM_FieldGrass_02': .33,
                'SM_DryStrawGrass_01': .38, 'SM_Drygrass05': .38,
                'SM_GrassClump_01': .20, 'SM_Starwort_01': .83, 'SM_Flowerplant01': .49}


def clear_sightlines(points, names, road):
    """Keep short verge cover and recover the original scale gradually beyond bends."""
    heights = np.array([GRASS_HEIGHT.get(a.rsplit('/', 1)[-1], 0.) for a in names])
    height = heights[points[:, 2].astype(int)]
    ids = np.flatnonzero(height > 0)
    if not len(ids):
        return points
    xy = points[ids, :2]
    clear = road._project(xy, sorted_candidates=True)[3]
    # Leave room for a wide gravel shoulder, including on the inside of switchbacks.
    reach = 5.5 + .85*noise(xy, 11., 478)
    cap = .18 + .11*smooth(clear/4.) + 2.7*smooth((clear-reach)/5.)
    points[ids, 3] = np.minimum(points[ids, 3], cap/height[ids])
    return points


def _move_verge(road, points, manual, ids, s, side, xy, reach, rng, *, clump=False):
    """Validate each new anchor against all road arms before changing its ID."""
    station, bank, offset, clearance = road._project(xy, sorted_candidates=True)
    grade = np.empty(len(xy))
    bed = sample_heights(road.track.ground, xy, grades=grade)
    ok = np.isfinite(bed) & (abs(s-station) < 3.) & (bank == side)
    ok &= (station >= road.start) & (station <= road.end)
    if clump:
        # Keep this layer in irregular pockets.
        cover = .6*noise(xy, 11., 791)+.4*noise(xy, 2., 214)
        rate = smooth((cover+.48)/.53)*smooth((.69-grade)/.32)
        ok &= (clearance > reach+.55) & (rng.random(len(s)) < rate)
    else:
        ok &= (clearance > reach+.16) & (grade < .58)
    if len(manual):
        ok &= cKDTree(manual).query(xy)[0] > reach+.38
    place = ids[ok]
    if len(place):
        points[place, :2] = xy[ok]
        points[place, 5] = rng.random(len(s))[ok]
        points[place, 6] = station[ok]
        points[place, 7] = ground_metres(road, station[ok], bank[ok], offset[ok])/road.scale
        points[place, 9] = bank[ok]


def verge_litter(road, names, points, manual):
    """Keep low litter and dark pebble groups in the transition to soil."""
    # A scaled survey spreads the same strip over more ground. Compress
    # only groups whose median is farther from the lane than on Elatia.
    # Measured centre-line median and 90th percentile, minimum edge offset and
    # mesh radius. Gravel width varies, especially on a narrow survey.
    rules = {'SM_PebblesMerge_01': (4.72, 6.17, 1.68, .15), 'SM_Drygrass05': (3.66, 4.28, 1.10, .81)}
    for i in range(1, 5):
        rules[f'SM_BranchDebri_0{i}'] = (7.79, 11.59, 4.86, .18)
    keys = [p.rsplit('/', 1)[-1] for p in names]
    tags = np.array([rules.get(k, (0., 0., 0., 0.)) for k in keys])
    if not len(tags):
        return
    index = points[:, 2].astype(int)
    ids = np.flatnonzero(tags[index, 0] > 0.)
    if not len(ids):
        return
    targets, far, verge, radius = tags[index[ids]].T
    s, side, offset, clear = road._project(points[ids, :2], sorted_candidates=True)
    amount = np.zeros(len(ids))
    for target in np.unique(targets):
        same = (targets == target) & (clear > 0.) & (clear < 13.)
        if same.sum() >= 32:
            width = np.median(offset[same]-clear[same])
            desired = np.maximum(verge[same], target-width)
            mid, end = np.percentile(clear[same], [50, 90])
            scale = np.clip(desired/mid, .58, 1.)
            tail = np.clip((far[same]-target)/max(end-mid, .01), .48, scale)
            # Keep the order within a patch and fade the shift on long banks.
            dist = clear[same]
            extra = np.maximum(0., dist-mid)
            move = (1.-scale)*dist+(scale-tail)*extra
            amount[same] = move*(1.-smooth((dist-10.)/3.))
    use = amount > .03
    if not use.any():
        return
    reach = radius[use]*points[ids[use], 3]
    ids, s, side = ids[use], s[use], side[use]
    i, t = road._rows(s)
    centre = road.centres[i]+t[:, None]*road.segment[i]
    inward = centre-points[ids, :2]
    alpha = amount[use]/np.maximum(1.e-6, np.linalg.norm(inward, axis=1))
    xy = points[ids, :2]+alpha[:, None]*inward
    _move_verge(road, points, manual, ids, s, side, xy, reach, np.random.default_rng(41740))


def verge_cover(road, names, points, manual):
    """Bring a share of the short clumps inward without adding instances."""
    # The size cap runs after this pass. A displaced clump gets a new ID.
    if CLUMP not in names:
        return
    ids = np.flatnonzero(points[:, 2] == names.index(CLUMP))
    if not len(ids):
        return
    original = points[ids, :2]
    s, side, _, clear = road._project(original, sorted_candidates=True)
    # Elatia has roughly twice as many short tufts at 1–5 m as at 5–15 m.
    # Keep the whole initial population and skip banks that are already dense.
    near = np.count_nonzero((clear >= 1.) & (clear < 5.))
    outer = np.count_nonzero((clear >= 5.) & (clear < 15.))
    surplus = (2.*outer-near)/3.
    if surplus <= 0.:
        return
    rng = np.random.default_rng(61458)
    budget = smooth((clear-5.)/1.2)*smooth((11.5-clear)/3.)
    probability = min(.82, 1.16*surplus/max(budget.sum(), 1.))
    move = rng.random(len(ids)) < probability*budget
    if not move.any():
        return
    ids, s, side = ids[move], s[move], side[move]
    i, t = road._rows(s)
    centre = road.centres[i]+t[:, None]*road.segment[i]
    direction = points[ids, :2]-centre
    direction /= np.maximum(1.e-6, np.linalg.norm(direction, axis=1, keepdims=True))
    width = .5*np.interp(s, road.station, road.width)
    margin = rng.triangular(.78, 2., 4.95, len(s))
    xy = centre+direction*(width+margin)[:, None]
    reach = .43*points[ids, 3]
    _move_verge(road, points, manual, ids, s, side, xy, reach, rng, clump=True)


def cut_banks(road, assets, manual, prefix):
    """Collect small talus at the foot of cuts. Leave exposed walls clear."""
    rng = np.random.default_rng(67191)
    count = int(25*(road.end-road.start))
    station = rng.uniform(road.start, road.end, count)
    i, u = road._rows(station)
    centre = road.centres[i]+u[:, None]*road.segment[i]
    side = rng.choice([-1., 1.], count)
    xy = centre + road.right[i]*(side*rng.uniform(3., 16., count))[:, None]
    grade = np.empty(count)
    z = sample_heights(road.track.ground, xy, grades=grade)
    road_z = np.interp(station, road.station, road.track.points[:, 2])
    steep = np.isfinite(z) & (grade > .21) & (grade < .63) & (z > road_z+.25)
    xy, grade = xy[steep], grade[steep]
    if not len(xy):
        return []
    clear = road._project(xy, sorted_candidates=True)[3]
    bed = .61*noise(xy, 8., 47)+.39*noise(xy, 2.8, 25)
    chance = smooth((grade-.21)/.19)*smooth((.63-grade)/.16)*(.03+.58*smooth((bed+.07)/.46))
    size = rng.uniform(.57, 1.45, len(xy))
    radius = .38*size
    keep = (clear > radius+.55) & (rng.random(len(xy)) < chance)
    if len(manual):
        keep &= cKDTree(manual).query(xy)[0] > radius+.65
    stone = rng.choice(assets, len(xy), p=[.15,.24,.46,.15])
    angle = rng.uniform(-np.pi, np.pi, len(xy))
    return [dict(id=prefix+'cut-'+str(j), asset=str(stone[j]), x=float(xy[j, 0]),
                 y=float(xy[j, 1]), scale=float(size[j]), angle=float(angle[j]), radius=1.)
            for j in np.flatnonzero(keep)]


def bank_grass(road, installed, manual, prefix):
    """Broken tufts where the survey rises away from the gravel."""
    from ground_contact import FIELD_GRASS
    names = [STRAW, CLUMP, FIELD_GRASS]
    if not all(a in installed for a in names):
        return []
    rng = np.random.default_rng(76929)
    n = int(19*(road.end-road.start))
    station = rng.uniform(road.start, road.end, n)
    i, t = road._rows(station)
    axis = road.right[i]*(1.-t[:, None])+road.right[i+1]*t[:, None]
    axis /= np.maximum(1.e-6, np.linalg.norm(axis, axis=1, keepdims=True))
    offset = np.interp(station, road.station, road.width)*.5 + rng.uniform(.7, 8., n)
    xy = road.centres[i]+t[:, None]*road.segment[i] + axis*(offset*rng.choice([-1, 1], n))[:, None]
    grade = np.empty(n)
    ground = sample_heights(road.track.ground, xy, grades=grade)
    height = ground-np.interp(station, road.station, road.track.points[:, 2])
    rise = np.isfinite(ground) & (height > .05) & (grade > .12) & (grade < .93)
    if not rise.any():
        return []
    xy, grade, height = xy[rise], grade[rise], height[rise]
    clear = road._project(xy, sorted_candidates=True)[3]
    # Keep the toes of the steepest cuts and the other arms of turns clear.
    cover = .66*noise(xy, 7.7, 116)+.34*noise(xy, 1.5, 721)
    rate = smooth((grade-.12)/.24)*smooth((.93-grade)/.22)*smooth(height/.42)
    rate *= smooth((clear-.75)/.9)*smooth((8.-clear)/2.5)*smooth((cover+.22)/.54)
    species = rng.choice(len(names), len(xy), p=[.39, .43, .18])
    cap = .18+.11*smooth(clear/4.)+.23*smooth((clear-5.5)/2.4)
    limits = np.array([GRASS_HEIGHT[a.rsplit('/', 1)[-1]] for a in names])
    size = cap*rng.uniform(.57, 1., len(xy))/limits[species]
    reach = np.array([.45, .43, .11])[species]*size
    keep = (clear > reach+.36) & (rng.random(len(xy)) < rate*.87)
    if len(manual):
        keep &= cKDTree(manual).query(xy)[0] > reach+.38
    angle = rng.uniform(-np.pi, np.pi, len(xy))
    return [dict(id=prefix+'tuft-'+str(j), asset=names[species[j]], x=float(xy[j, 0]),
                 y=float(xy[j, 1]), scale=float(size[j]), angle=float(angle[j]), radius=1.)
            for j in np.flatnonzero(keep)]


def shoulder_gravel(points, names):
    """Budget the outer scatter separately from stone drifts in the travel lane."""
    # Direct counts on Elatia include both shoulders and the driving surface.
    # Avoid spending that total again on the flat outer terrain. Use a draw
    # independent of the angle, scale and position so the patches stay intact.
    rates = {'SM_PebblesMerge_02': .41, 'SM_PebblesMerge_00': .34}
    chance = np.array([rates.get(a.rsplit('/', 1)[-1], 1.) for a in names])
    return points[points[:, 5] < chance[points[:, 2].astype(int)]]


def verge_stones(road, installed, manual, prefix, *, imperial=False):
    """Irregular pebble drifts near the gravel edge and larger limestone on banks."""
    rng = np.random.default_rng(331721)
    assets = ['/Game/Props/Rocks/SM_PebblesMerge_0'+i for i in '201']
    assets += ['/Game/Props/GreeceProps/GreElaSmallStones/SM_GreElaSmallLimestone'+i for i in 'ACDF']
    if not all(a in installed for a in assets):
        return []
    count = int(19*(road.end-road.start))
    st = rng.uniform(road.start, road.end, count)
    i, u = road._rows(st)
    pos = road.centres[i]+u[:, None]*road.segment[i]
    right = road.right[i]*(1-u[:, None])+road.right[i+1]*u[:, None]
    right /= np.maximum(np.linalg.norm(right, axis=1, keepdims=True), 1.e-6)
    species = rng.choice(len(assets), count, p=[.59,.1,.16,.05,.04,.02,.04])
    rock = species >= 3
    size = rng.uniform(.76, 1.45, count)*np.where(species == 2, 1.6, 1.)
    width = np.interp(st, road.station, road.width)
    offset = np.where(rock, 1.1+rng.gamma(2.1,1.6,count),
                      .08+rng.exponential(np.where(species==2,1.65,.65),count))
    xy = pos+right*((width/2+offset)*rng.choice([-1,1],count))[:,None]
    clear = road._project(xy, sorted_candidates=True)[3]
    grade = np.empty(count)
    z = sample_heights(road.track.ground, xy, grades=grade)
    drifts = noise(xy, 4., 304)+.46*noise(xy, 1.1, 713)
    chance = np.where(rock, .31+.7*grade, .58)+.5*drifts
    ok = (np.isfinite(z) & (clear > np.where(rock,.8,.04)) & (grade < .60)
          & (rng.random(count) < chance))
    if len(manual):
        ok &= cKDTree(manual).query(xy)[0] > .65
    angles = rng.uniform(-np.pi, np.pi, count)
    if not imperial:
        # The dark, larger stones already have a separate outer population.
        ok &= (species != 2) | (rng.random(count) < .10)
    return [dict(id=prefix+'stone-'+str(j), asset=assets[species[j]], x=float(xy[j,0]),
                 y=float(xy[j,1]), scale=float(size[j]), angle=float(angles[j]), radius=1.)
            for j in np.flatnonzero(ok)] + cut_banks(road, assets[3:], manual, prefix)


def generate(track, profile, installed, tree_radius, scale, progress, *, imperial=False,
             exterior=False, manual=(), select_candidates=None, trial=None):
    eligible = {a: m for a, m in profile['assets'].items() if a in installed}
    if not eligible:
        raise ValueError('The installed catalog has no Greece fill assets.')
    progress('Measuring ground and overlapping vegetation communities.')
    road = _RoadProfiles(track, scale)
    if not imperial and not exterior:
        road.cover_turn = np.array([road.heading(s) for s in road.station])
    road.arm_ids = np.unique(np.minimum(len(road.station)-1, np.searchsorted(
        road.station, np.arange(road.start, road.end+8., 8.))))
    road.arm_index = cKDTree(road.centres[road.arm_ids])
    for sign, arc in road.cumulative.items():
        # Extend the last known excess instead of snapping to a band at profile ends.
        excess = arc-np.arange(arc.shape[1])*scale
        road.cumulative[sign] = np.maximum.accumulate(np.nan_to_num(excess), axis=1)+np.arange(arc.shape[1])*scale
    names, rates = intensity(profile, road, eligible, installed, trial)
    if not names:
        raise ValueError('No compatible ground cover in the game catalog.')
    woody = np.array(['/Trees/' in a for a in names])
    radii = np.array([tree_radius(a) if tall else 0. for a, tall in zip(names, woody)])
    sizes = []
    for name in names:
        model = profile['assets'].get(name, {}).get('scale_proxy', {'median': 1.})
        sizes.append([model.get(q, model['median']) for q in ('p10', 'median', 'p90')])
    sizes = np.array(sizes)
    rim, road.rim_edges = rim_index(track)
    boundary = rim.data[road.rim_edges]
    grid = tiles(road, rim, exterior)
    parts = []
    mixture = None
    if trial:
        mixture = np.random.default_rng([trial.seed, 538]).uniform(.86, 1.14, len(names))
    for k, random in proposals(road, grid, exterior, imperial=imperial, trial=trial):
        progress(f'Growing foliage across the terrain · {int(100*(k+1)/len(grid))}%')
        points = _draw(road, rates, random, rim, boundary, woody, radii, sizes, imperial, exterior, trial, mixture)
        if points is not None:
            parts.append(points)
    points = np.vstack(parts) if parts else np.empty((0, 10))
    progress('Checking actual faces, cliffs and neighbourhood spacing.')
    cliffs = 0
    if not exterior:
        grades = np.empty(len(points))
        heights = sample_heights(track.ground, points[:, :2], grades=grades)
        cliffs = int(np.sum(grades >= CLIFF_GRADE))
        viable = np.isfinite(heights) & (grades < CLIFF_GRADE)
        viable &= points[:, 8] < slope_weight(grades)
        points = points[viable]
        if not imperial:
            points = shoulder_gravel(points, names)
            verge_cover(road, names, points, manual)
            verge_litter(road, names, points, manual)
    points = clear_sightlines(space(points, woody, radii, manual), names, road)
    prefix = 'dune-edge-v2-' if exterior else MARK+('i-' if imperial else 's-')
    placements = [dict(id=prefix+f'{int(priority*2**53):014x}{int(slope_roll*2**32):08x}', asset=names[int(j)],
                       x=float(x), y=float(y), scale=float(size), angle=float(angle), radius=1.)
                  for x, y, j, size, angle, priority, _, _, slope_roll, _ in points]
    if not exterior:
        placements.extend(verge_stones(road, installed, manual, prefix, imperial=imperial))
        if not imperial:
            from desert_banks import grow as bank_cover
            from desert_stands import small_shrubs
            placements.extend(bank_grass(road, installed, manual, prefix))
            placements.extend(small_shrubs(road, names, radii, points, manual, prefix))
            placements.extend(bank_cover(road, installed, manual, placements, prefix))
    if select_candidates is not None:
        placements = select_candidates(placements)
    if not placements and select_candidates is None and not exterior:
        raise ValueError('No foliage fits the usable ground on this survey.')
    stats = dict(recipe=VERSION, placed=len(placements), rejected_cliff=cliffs,
                 survey_scale=scale, missing_assets=sorted(set(profile['assets'])-set(eligible)),
                 asset_counts=dict(Counter(row['asset'] for row in placements)))
    if not exterior and select_candidates is None:
        from habitat_audit import screen
        progress('Checking for concentrated rows and directional patterns.')
        stats['screen'] = screen(points, names, road.start, road.end, scale)
    return dict(placements=placements, stats=stats)
