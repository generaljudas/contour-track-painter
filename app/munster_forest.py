"""Paved forest planting. Only installed mesh references are stored in the draft."""
from collections import Counter

import numpy as np
from scipy.spatial import cKDTree

from forest_fill import MARK, lattice, rows, woodland
from ground_sampling import sample_heights
from habitat import noise, smooth
from munster_banks import outcrops, seat_rocks
from munster_understory import low_cover, renewal


def _tree(name):
    return '/Game/Foliage/Trees/'+name[:-2]+'/SM_'+name


MAPLE, BIRCH, SPRUCE, LARCH, PINE, YOUNG, SAPLING, DISTANT, RIDGE = range(9)
GRASS, WILLOW, HERBS, CLOVER, LEAVES, STONES, TWIGS, MEADOW = range(9, 17)
# Append optional assets so older indices keep their meaning.
CURLS, CHIPS, GRIT, FERN_A, FERN_B = range(17, 22)
ROOT = '/Game/Foliage/GroundCover/'
FLOWERS = ROOT+'FlowerPlant01/SM_Flowerplant01'
ASSETS = tuple(_tree(name) for name in (
    'Blackmaple01', 'Silverbirch01', 'Spruce02', 'Larch02', 'Blackpine01',
    'Silverbirch08', 'Blackmaple04', 'Silverbirch02', 'Larch06')) + (
    ROOT+'GreenGrassLong02/SM_GreengrassLong02',
    ROOT+'Willow/SM_Willow_01',
    ROOT+'Ribwort/SM_Ribwort_01',
    ROOT+'Sorrel/SM_Sorrel_01',
    ROOT+'DeadLeaves/SM_Dead_Leaves_01',
    '/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_001',
    '/Game/Props/Nature/DeadBranchesqjuwd/SM_DeadBranchesqjuwd01',
    ROOT+'GreenGrassLongExtended01/SM_Greengrass_Extended_long_01',
    ROOT+'DeadLeaves/SM_Dead_Leaves_02',
    '/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_004',
    '/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_006',
    ROOT+'Fern/Fern_01',
    ROOT+'Fern/Fern_02',
)
# These albedo/opacity maps use nonstandard suffixes in the local preview.
GRASS_TEXTURE = '/Game/Materials/General/SharedTextures/T_Wild_Grass_oilpa0_4K_D'
ATLAS = {ASSETS[GRASS]: GRASS_TEXTURE, ASSETS[MEADOW]: GRASS_TEXTURE,
         ASSETS[WILLOW]: ROOT+'Willow/T_Willow_A', ASSETS[CLOVER]: ROOT+'Sorrel/T_Sorrel_A'}

# Munster's 87 cm maple is groundcover in the installed GrassRegister.
# Keep its short-detail draw policy separate from the mature trees.
DETAIL = {ASSETS[i]: limits for i, limits in (
    (SAPLING, (100, 155)), (GRASS, (68, 100)), (WILLOW, (95, 150)),
    (HERBS, (52, 85)), (CLOVER, (42, 70)), (LEAVES, (35, 60)), (MEADOW, (75, 125)),
    (CURLS, (35, 60)), (CHIPS, (22, 40)), (GRIT, (22, 40)),
    (FERN_A, (58, 92)), (FERN_B, (58, 92)))}


DETAIL[FLOWERS] = (50, 82)


def mixture(xy, rng, *, mature=False):
    """Mixed-age deciduous stands with groups of conifers that span several tiles."""
    stand, age = woodland(xy)
    mosaic = noise(xy, 39., 198) + .4*noise(xy, 12., 347)
    choice = rng.random(len(xy))
    if mature:
        # Munster has smaller birches and pines interleaved with markedly
        # taller spruce and larch. Correlate age within a stand.
        broad = np.where(age+.48*(choice-.5) < -.06, BIRCH, MAPLE)
        evergreen = np.where(age > .02, SPRUCE, np.where(mosaic > .24, LARCH, PINE))
        species = np.where(mosaic+.55*(choice-.5) < -.14, broad, evergreen)
        centre = np.array([1.37, .81, 1.73, 2.04, 1.28])[species]
        size = centre*(1.+.21*noise(xy, 18., 442)+rng.uniform(-.19, .19, len(xy)))
        return stand, species, np.clip(size, .54, 2.28)
    broad = np.where(age + .45*choice < -.16, BIRCH, MAPLE)
    evergreen = np.where(age > .29, SPRUCE, np.where(mosaic > .55, LARCH, PINE))
    species = np.where(mosaic+.46*(choice-.5) < .23, broad, evergreen)
    size = np.clip(.98+.12*age+rng.uniform(-.16, .15, len(xy)), .73, 1.24)
    return .38+.62*stand, species, size


def clear_crowns(species, scale, height, clearance):
    """Use slender birch where mature branches reach down into the drive."""
    # Rounded-out radii for the five mature meshes up to 3, 4, 5 m
    # and over the full crown. Include the 16 cm trunk seating offset.
    widths = np.array([[.4, 5.33, 6.43, 7.27], [4.55, 5.30, 5.61, 5.81],
                       [1.99, 2.29, 2.67, 3.21], [3.13, 3.77, 4.12, 4.12],
                       [1.46, 2.03, 2.03, 4.52]])
    band = np.searchsorted([3., 4., 5.], (3.25-height)/scale+.16)
    return np.where(clearance < widths[species, band]*scale+.28, YOUNG, species)


def slope_weight(grade):
    """Keep the full understory to 1.35 rise/run, then give way to the rock face."""
    return np.where(grade > 2.35, 0., 1.-.75*smooth(grade-1.35))


def _steep_patches(track):
    """Sample exposed cuts by face area. Plan-view spacing leaves gaps on a near-vertical wall."""
    rng = np.random.default_rng(19607)
    tri = track.ground.surfaces
    normal = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    horizontal = np.linalg.norm(normal[:, :2], axis=1)
    vertical = abs(normal[:, 2])
    steep = (horizontal > 2.*vertical) & (horizontal < 6.*vertical)
    faces = tri[steep]
    grade = horizontal[steep]/vertical[steep]
    # Keep remote ridges from absorbing the entire budget. Pad the
    # face centre by the footprint radius for long, narrow triangles.
    centre = faces[:, :, :2].mean(axis=1)
    radius = np.linalg.norm(faces[:, :, :2]-centre[:, None, :], axis=2).max(axis=1)
    distance, nearest = track.index.query(centre)
    near = distance < radius+track.width[nearest]/2+7.
    # Compensate for the missing surface up to a fixed budget per route.
    weight = .5*np.linalg.norm(normal[steep], axis=1)*smooth((grade-2.)/.84)
    weight[~near] = 0.
    count = int(min(1.2*track.station[-1], 1.15*weight.sum()))
    if not count:
        return np.empty((0, 2)), np.empty(0, dtype=int), np.empty(0)
    face = faces[rng.choice(len(faces), count, p=weight/weight.sum())]
    u, v = rng.random((2, count, 1))
    t = np.sqrt(u)
    point = (1.-t)*face[:, 0]+t*((1.-v)*face[:, 1]+v*face[:, 2])
    # Let patches vary with elevation too, avoiding vertical bands.
    xy = point[:, :2]
    level = point[:, 2:]-track.points[0, 2]
    patch = noise(xy+level*[.4, .9], 1.7, 609)+.47*noise(xy+level*[-.9, .4], .8, 931)
    keep = patch > -.35
    kinds = np.where(patch[keep] > .15, HERBS, CLOVER)
    return xy[keep], kinds, rng.uniform(.53, 1.12, keep.sum())


def generate(track, progress, manual):
    from greece_soft_fill import _RoadProfiles
    from project import catalog

    library = catalog()
    missing = [p for p in ASSETS[:CURLS] if not library.get(p, {}).get('available')]
    if missing:
        raise ValueError('Missing installed Munster scenery: '+', '.join(missing))
    optional = {i for i in range(CURLS, len(ASSETS)) if library.get(ASSETS[i], {}).get('available')}
    progress('Surveying the paved shoulders and forest banks.')
    profile = _RoadProfiles(track, measure=False)
    reserved = cKDTree(manual) if len(manual) else None
    length = track.station[-1]
    runout = min(120., length-3016.) if length >= 3041 else 25.
    finish = length-track.road.get('showcase_runout_m', track.road.get('authored_runout_m', runout))
    rng = np.random.default_rng(31927)
    result = []
    cliffs = 0

    def plant(layer, xy, kinds, size, margin, limit, *, cover=False):
        nonlocal cliffs
        for part, first in enumerate(range(0, len(xy), 32000)):
            progress('Fitting Munster '+layer+' to the surveyed terrain.')
            batch = slice(first, first+32000)
            q, j, scale = xy[batch], kinds[batch], size[batch]
            s, _, _, clearance = profile._project(q, sorted_candidates=True)
            keep = clearance >= np.broadcast_to(margin, len(xy))[batch]
            gate = (s < 48.) | (s > length-32.) | (abs(s-finish) < 14.) | (abs(s-finish+100.) < 6.)
            keep &= ~gate | (clearance > 5.) | ((j >= GRASS) & (j < FERN_A) & (j != WILLOW) & (j != TWIGS))
            if reserved is not None:
                radius = np.where(j <= YOUNG, 3., np.where(j >= FERN_A, 1.5, .7))
                keep &= reserved.query(q)[0] >= radius
            pick = np.flatnonzero(keep)
            grade = np.empty(len(pick))
            z = sample_heights(track.ground, q[pick], grades=grade)
            cliffs += int(np.sum(grade > limit))
            chance = slope_weight(grade) if cover else smooth((limit-grade)/.29)
            if layer == 'bank-toe':
                # Keep a narrow, irregular line of short blades at the foot
                # of uphill cuts. Leave the flat shoulder open for grit.
                rise = z - np.interp(s[pick], track.station, track.points[:, 2])
                chance *= smooth((rise-.06)/.14)*smooth((grade-.20)/.40)
            if layer == 'bank-patch':
                # The height query resolves overlapping faces on switchbacks.
                rise = z - np.interp(s[pick], track.station, track.points[:, 2])
                chance *= (rise > .4) & (clearance[pick] < 5.8) & (grade > 2.)
            ids = pick[np.isfinite(z) & (grade <= limit) & (rng.random(len(pick)) < chance)]
            chosen = j[ids]
            if layer == 'canopy':
                rise = z[np.searchsorted(pick, ids)]-np.interp(s[ids], track.station, track.points[:, 2])
                chosen = clear_crowns(chosen, scale[ids], rise, clearance[ids])
            sizes = scale[ids]
            live = low_cover(chosen, sizes, q[ids], layer, clearance[ids])
            result.extend(rows(q[ids][live], chosen[live], sizes[live], rng,
                               MARK+layer+'-munster-'+str(part)+'-', ASSETS))

    # Keep the trunk and low branches off every road leg. Mature maple
    # crowns can overhang the shoulder above the car.
    from munster_canopy import canopy_sites
    xy, species, scale = canopy_sites(track)
    margin = np.array([1.8, 4.5, 2.6, 3.2, 2.4])[species]*scale+.55
    plant('canopy', xy, species, scale, margin, 1.43)

    # The low maple and willow layers share damp pockets. Keep taller
    # birch regeneration in broken groups to retain views between trunks.
    xy = lattice(track, 1.25, 18., rng)
    group = noise(xy, 18., 71)+.26*rng.random(len(xy))
    species = np.where(group > .96, YOUNG, np.where(group > .02, SAPLING, WILLOW))
    keep = rng.random(len(xy)) < renewal(xy)
    scale = rng.uniform(.70, 1.25, len(xy))
    sapling = species == SAPLING
    scale[sapling] *= 1.30+.11*noise(xy[sapling], 7., 743)
    plant('scrub', xy[keep], species[keep], scale[keep],
          np.where(species[keep] == YOUNG, 1.85, np.where(sapling[keep], 2.6, 1.05)), 1.6)

    # Larger, less frequent clumps away from the verge leave a budget
    # for the fine layers. Preserve the random sequence of trees above.
    xy = lattice(track, 1.61, 15., rng)
    wet = noise(xy, 6.7, 237)+.46*noise(xy, 2., 177)
    keep = rng.random(len(xy)) < .34+.57*smooth(wet+.5)
    species = np.where(wet > .7, WILLOW, GRASS)
    plant('bank', xy[keep], species[keep], rng.uniform(.96, 1.67, keep.sum()), 1.12, 2.35, cover=True)
    xy = lattice(track, 1.98, 22., rng)
    meadow = noise(xy, 12., 433)+.44*noise(xy, 3.6, 755)
    xy = xy[meadow > -.24]
    plant('meadow', xy, np.full(len(xy), MEADOW), rng.uniform(.66, .94, len(xy)), 4., .57)

    # Thin broad patches on high grades, but carry smaller tufts past
    # the old 2.35 cutoff so the face does not become an empty green wall.
    xy = lattice(track, .835, 11., rng)
    grades = np.empty(len(xy))
    heights = sample_heights(track.ground, xy, grades=grades)
    wet = noise(xy, 4., 812)+.43*noise(xy, 1.4, 977)
    chance = smooth((grades-.46)/.62)*(.35+.63*smooth(wet+.5))
    keep = np.isfinite(heights) & (rng.random(len(xy)) < chance)
    # Pale, long grass projecting sideways reads as a row of bristles.
    # Break it into low drifts with leafy pockets on steep ground.
    grade = grades[keep]
    exposure = smooth((grade-1.45)/.85)
    species = np.where((wet[keep] > .1) & (grade < 1.85), WILLOW, GRASS)
    broad = (species == GRASS) & (noise(xy[keep], 2.5, 277) > 1.-1.27*exposure)
    species[broad] = np.where(wet[keep][broad] < -.1, CLOVER, HERBS)
    size = rng.uniform(.84, 1.48, len(species))
    size *= 1.-exposure*np.where(broad, .19, .37)
    # Keep the full radius of every new leafy clump inside the 80 cm margin.
    size[broad] = np.minimum(size[broad], (.80-.06)/.62)
    plant('bank-cut', xy[keep], species, size, .80, 3.85)

    # Only use the two verified ferns when supported by the installed
    # catalog. Their broad fronds need more space than ordinary tufts.
    if {FERN_A, FERN_B} <= optional:
        fern_rng = np.random.default_rng(45231)
        fern = np.isfinite(heights) & (grades < 1.32) & (wet > .36)
        fern &= fern_rng.random(len(xy)) < .047
        kinds = fern_rng.choice([FERN_A, FERN_B], fern.sum())
        plant('fern', xy[fern], kinds, fern_rng.uniform(.53, .92, len(kinds)), 2.25, 1.55)

    # In Munster, separate drifts of leaves touch the asphalt, pebbles
    # concentrate near 0.43 m and ribwort and sorrel peak around 1.9 m.
    for layer, rate in (('verge', 10.9), ('bank-toe', 5.4), ('litter', 6.6)):
        s = rng.uniform(0., length, int(length*rate))
        i, t = profile._rows(s)
        def blend(a):
            return a[i]+(a[i+1]-a[i])*t[:, None]
        right = blend(profile.right)
        right /= np.maximum(1e-8, np.linalg.norm(right, axis=1)[:, None])
        if layer == 'litter':
            kinds = rng.choice([LEAVES, CURLS, STONES, CHIPS, GRIT, TWIGS], len(s),
                               p=[.23, .12, .34, .14, .09, .08])
            for extra, base in ((CURLS, LEAVES), (CHIPS, STONES), (GRIT, STONES)):
                if extra not in optional:
                    kinds[kinds == extra] = base
            leaf = (kinds == LEAVES) | (kinds == CURLS)
            gap = np.where(leaf, .1+rng.exponential(.18, len(s)),
                           np.clip(rng.normal(.435, .15, len(s)), .11, 1.))
            branch = kinds == TWIGS
            gap[branch] = rng.uniform(2.3, 6.4, branch.sum())
            size = rng.uniform(.84, 1.13, len(s))
            for kind, scale in ((LEAVES, .85), (STONES, .51), (CHIPS, .80), (GRIT, .92)):
                size[kinds == kind] *= scale
            margin, limit = .09, 1.08
        elif layer == 'verge':
            # The visible asphalt can be well inside the survey. Move the
            # leaf line inward on broader roads, keeping its whole footprint clear.
            width = np.interp(s, track.station, track.width)
            shift = .55*smooth((width-4.)/1.2)
            gap = np.maximum(.52, .72 + rng.gamma(3.3, .39, len(s))-shift)
            size = np.minimum(rng.uniform(.80, 1.31, len(s)), (gap-.08)/.62)
            margin, limit = .51, 3.45
        else:
            gap = rng.uniform(.26, .98, len(s))
            size = np.minimum(rng.uniform(.42, .86, len(s)), (gap-.06)/.57)
            kinds = np.full(len(s), GRASS)
            margin, limit = .25, 3.65
        offset = (np.interp(s, track.station, track.width)/2+gap)*rng.choice([-1., 1.], len(s))
        xy = blend(profile.centres) + right*offset[:, None]
        patch = noise(xy, 3., 871)+.52*noise(xy, 1., 513)
        keep = patch > -.68
        if layer == 'verge':
            kinds = np.where(patch < -.12, CLOVER, HERBS)
        # Also check the nearest other leg of a hairpin. Bound the entire
        # tuft, including blades that tilt toward the pavement.
        if layer == 'verge':
            margin = np.maximum(margin, .62*size[keep]+.06)
        elif layer == 'bank-toe':
            margin = np.maximum(margin, .57*size[keep]+.055)
        plant(layer, xy[keep], kinds[keep], size[keep], margin, limit)
    plant('bank-patch', *_steep_patches(track), .80, 6.)
    result.extend(outcrops(track, profile, reserved))
    if not result:
        raise ValueError('No woodland fits this paved survey.')
    return dict(placements=result, stats=dict(recipe='munster-forest-v4', placed=len(result),
                rejected_cliff=cliffs, asset_counts=dict(Counter(p['asset'] for p in result))))


def fringe(track):
    """Fill only the gap between a narrow survey and the 22 m canopy limit."""
    from munster_canopy import canopy_sites
    rng = np.random.default_rng(4671)
    xy, species, scale = canopy_sites(track)
    return rows(xy, species, scale, rng, 'forest-edge-paved-fringe-', ASSETS)


# Height offsets in survey metres at scale 1. Keep the broad clumps embedded,
# but let paper-thin leaf meshes follow the local surface.
OFFSET = {ASSETS[i]: z for i, z in (
    (GRASS, -.018), (WILLOW, -.027), (CLOVER, .002), (LEAVES, .002),
    (HERBS, -.012), (TWIGS, -.016), (STONES, -.009), (MEADOW, -.095),
    (CURLS, .002), (CHIPS, -.006), (GRIT, -.005), (FERN_A, -.03), (FERN_B, -.03))}


OFFSET[FLOWERS] = -.018


def _apex_drift(stations, lane, along, side, xy):
    """Find the inside verge of a tight turn and a short trail out of it."""
    from scipy.signal import find_peaks

    # Use a distance grid so closer survey rows do not create more patches.
    # Positive heading change turns towards the right in the survey frame.
    grid = np.arange(stations[0], stations[-1], .5)

    def centre(offset):
        return np.column_stack([np.interp(grid+offset, stations, axis) for axis in lane[:, 3, :2].T])

    mid = centre(0.)
    a, b = mid-centre(-12.), centre(12.)-mid
    turn = np.arctan2(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0], (a*b).sum(axis=1))
    peaks = find_peaks(abs(turn), height=np.radians(16.), distance=56)[0]
    peaks = peaks[(grid[peaks] > stations[0]+32.) & (grid[peaks] < stations[-1]-32.)]
    if not len(peaks):
        return along, np.zeros_like(along)

    # Use only nearby anchors from the same side and road leg, even where
    # a hairpin brings an unrelated stretch of road within a few metres.
    right = np.searchsorted(grid[peaks], along).clip(0, len(peaks)-1)
    left = np.maximum(right-1, 0)
    nearest = np.where(along*2 < grid[peaks[left]]+grid[peaks[right]], left, right)
    apex = peaks[nearest]
    delta = along-grid[apex]
    strength = smooth((abs(turn[apex])-np.radians(16.))/np.radians(19.))
    reach = 7.+6.*strength
    inside = ((turn[apex] > 0) == side) & (abs(delta) < reach)
    # Keep the denser part of the spill near the point a tyre clips the
    # inside edge. A sparse tail follows the car out of the bend.
    bias = noise(mid[apex], 5., 793)
    trail = delta*(.065+.22*(delta/reach)**2)+.55*noise(xy, .39, 831)
    target = grid[apex]+.6+1.4*bias+np.where(trail < 0., .62*trail, trail)
    return target, inside*(.55+.45*strength)


def _litter_drift(batch, assets, track, positions, gradient):
    """Fit leaf edges and small spills of grit to the actual lane surface."""
    from forest_pavement import _insets
    from project import Ground

    leaves = (ASSETS[LEAVES], ASSETS[CURLS])
    # Bound the size of all three pebble meshes to their generated scale.
    # No branches, boulders or hand-painted objects enter the lane.
    limits = {ASSETS[STONES]: .58, ASSETS[CHIPS]: .91, ASSETS[GRIT]: 1.04}
    rows = []
    for i, (p, _) in enumerate(batch):
        if not p['id'].startswith(MARK+'litter-munster-'):
            continue
        path = assets[p['mesh']]['path']
        leaf = path in leaves
        if (.09 <= p['road_clearance_m'] <= (.42 if leaf else .76)
                and 0. < p['scale'] <= (1.13 if leaf else limits.get(path, 0.))):
            rows.append((i, leaf, p['station_m'], p['offset_m'] > 0))
    if not rows:
        return
    ids, leaf, along, side = (np.asarray(col) for col in zip(*rows))
    road = track.road
    stations = track.station
    lane = np.asarray(road['driving_mesh']['vertices']).reshape(len(stations), 7, 3)
    xy = positions[ids, :2]
    target_s, apex = _apex_drift(stations, lane, along, side, xy)
    # Keep the leaf drifts of straights and outside edges. On the inside
    # of a bend bring a few more groups across the seam with the gravel.
    drift = apex*smooth(1.-abs(target_s-along)/7.)
    patch = noise(xy, 2.7, 418)+.38*noise(xy, 1.2, 932)
    keep = np.where(leaf, patch > .08-.85*drift, (apex > 0.) & (patch > -.64))
    if not keep.any():
        return
    along = np.where(leaf, along, target_s)[keep]
    ids, leaf, side, drift = ids[keep], leaf[keep], side[keep].astype(int), drift[keep]
    sides = np.stack((lane[:, 0], lane[:, -1]))
    outer = np.stack([np.asarray(road['terrain'][name+'-shoulder']['vertices'])
                      .reshape(-1, 2, 3)[:, i] for i, name in enumerate(('left', 'right'))])
    widths = np.linalg.norm(sides[1, :, :2]-sides[0, :, :2], axis=1)
    columns = np.linalg.norm((sides-np.stack((lane[:, 1], lane[:, -2])))[:, :, :2], axis=2)
    margins = _insets(stations, widths, columns, outer[:, :, 2]-sides[:, :, 2])
    margin = np.choose(side, [np.interp(along, stations, m) for m in margins])
    scatter = noise(positions[ids, :2], .29, 157)
    leaf_inset = -.09-.16*scatter+.24*drift
    grit_inset = .11+.33*scatter+.15*drift
    inward = margin+np.where(leaf, np.clip(leaf_inset, -.29, -.015+.29*drift),
                             np.clip(grit_inset, -.12, .44))
    half = np.interp(along, stations, widths)*.5
    row = np.clip(np.searchsorted(stations, along)-1, 0, len(stations)-2)
    t = (along-stations[row])/(stations[row+1]-stations[row])
    edge = sides[side, row]*(1.-t[:, None])+sides[side, row+1]*t[:, None]
    centre = lane[row, 3]*(1.-t[:, None])+lane[row+1, 3]*t[:, None]
    target = edge+(centre-edge)*(inward/half)[:, None]
    eligible = ((inward > .07) & (half-inward > np.where(leaf, 1.52, 1.40))
                & (np.linalg.norm(target[:, :2]-positions[ids, :2], axis=1)
                   < np.where(leaf, 1.05, 14.)))
    # Query the actual lane triangle, including cross slope. Keep the
    # original anchor if the queried height differs by 6 cm or more.
    ground = Ground(dict(road, terrain={'lane': road['driving_mesh']}))
    slope = np.empty((len(ids), 2))
    z = sample_heights(ground, target[:, :2], gradients=slope)
    valid = eligible & (abs(z-target[:, 2]) < .06) & (np.linalg.norm(slope, axis=1) < .60)
    target[:, 2] = z
    gradient[ids[valid]] = slope[valid]
    for index, point in zip(ids[valid], target[valid], strict=True):
        batch[index][0]['position'] = point.tolist()


def _bank_cover(batch, assets, positions, gradient):
    """Keep tall grass and willow in pockets among shorter growth on cuts."""
    # These two long clumps sit normal to the terrain. At full height on
    # a bank, their pale tips form conspicuous rows pointing at the road.
    # Apply this only to generated cover, keeping the small herbs, rocks,
    # tree sizes and the short tufts at the foot of the slope unchanged.
    prefixes = (MARK+'bank-munster-', MARK+'bank-cut-munster-', MARK+'scrub-munster-')
    ids = [i for i, (p, _) in enumerate(batch) if p['id'].startswith(prefixes)
           and assets[p['mesh']]['path'] in (ASSETS[GRASS], ASSETS[WILLOW])]
    if not ids:
        return
    grade = np.linalg.norm(gradient[ids], axis=1)
    steep = smooth((grade-.32)/.72)
    xy = positions[ids, :2]
    patch = noise(xy, 3.9, 977)+.45*noise(xy, 1.25, 127)
    reduction = steep*(.63-.46*smooth((patch+.05)/.88))
    for i, factor in zip(ids, 1.-reduction, strict=True):
        if factor < 1.:
            batch[i][0]['scale'] *= float(factor)


def seat(plants, assets, track):
    """Seat just this recipe's floor cover on the triangles used by the survey."""
    seat_rocks(plants, assets, track)
    floor = []
    for item in plants:
        if not item['id'].startswith(MARK) or '-munster-' not in item['id']:
            continue
        path = assets[item['mesh']]['path']
        if path in OFFSET:
            floor.append((item, OFFSET[path]))
        elif path in ASSETS:
            # The pivot on the maple trunk is only two centimetres underground.
            item['position'][2] -= (.035 if path == ASSETS[SAPLING] else .16)*item['scale']
    for start in range(0, len(floor), 96000):
        batch = floor[start:start+96000]
        positions = np.asarray([p['position'] for p, _ in batch])
        gradient = np.empty((len(batch), 2))
        z = sample_heights(track.ground, positions[:, :2], gradients=gradient)
        if not np.isfinite(z).all() or np.max(abs(z-positions[:, 2])) > .002:
            raise ValueError('The paved bank no longer matches its placement survey.')
        _bank_cover(batch, assets, positions, gradient)
        _litter_drift(batch, assets, track, positions, gradient)
        forward = np.array([p['axes'][0] for p, _ in batch], dtype=float)
        up = np.column_stack((-gradient, np.ones(len(batch))))
        up /= np.linalg.norm(up, axis=1)[:, None]
        # Rotate local vertical onto the normal by the shortest arc. Projecting
        # yaw down the slope would align unrelated clumps on steep faces.
        forward[:, 2] = -np.sum(up[:, :2]*forward[:, :2], axis=1)
        forward[:, :2] += up[:, :2]*forward[:, 2:]/(1.+up[:, 2:])
        forward /= np.linalg.norm(forward, axis=1)[:, None]
        axes = np.stack((forward, np.cross(up, forward), up), axis=1)
        for (p, offset), frame in zip(batch, axes, strict=True):
            p['axes'] = frame.tolist()
            p['position'][2] += offset*p['scale']
