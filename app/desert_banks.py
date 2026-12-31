"""Grow Elatia limestone, short straw and shrubs together on a rising road cut."""
import numpy as np
from scipy.spatial import cKDTree

from ground_contact import FIELD_GRASS, LIMESTONE
from ground_sampling import sample_heights
from habitat import noise, smooth

SHRUB = '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn04'
FLOWER = '/Game/Foliage/GroundCover/Greece/Starwort/SM_Starwort_01'
ROCK = sorted(LIMESTONE)
# Enclose the full volume, even when an individual stone tips onto a steep face.
RADIUS = np.array([.18, .26, .24, .43, .25, .16])


def _outward(road, station, side):
    i, t = road._rows(station)
    centre = road.centres[i]+t[:, None]*road.segment[i]
    normal = road.right[i]*(1.-t[:, None])+road.right[i+1]*t[:, None]
    normal *= (side/np.maximum(1.e-8, np.linalg.norm(normal, axis=1)))[:, None]
    return centre, normal, np.interp(station, road.station, road.width)*.5


def _banks(road):
    """A cut has to rise away from the road, not just follow its grade."""
    samples = np.arange(road.start+1., road.end-1., 2.)
    if not len(samples):
        return samples, samples, samples
    station = np.tile(samples, 2)
    side = np.repeat([-1, 1], len(samples))
    centre, normal, edge = _outward(road, station, side)
    inner = centre+normal*(edge+1.)[:, None]
    outer = centre+normal*(edge+7.5)[:, None]
    toe, head = np.split(sample_heights(road.track.ground, np.vstack((inner, outer))), 2)
    z = np.interp(station, road.station, road.track.points[:, 2])
    grade = (head-toe)/6.5
    suitable = (toe < z+1.25) & (head > z+1.55) & (grade > .22) & (grade < 1.32)
    return station[suitable], side[suitable], grade[suitable]


def _sites(road, banks, family, manual, planted, rng):
    from desert_stands import _space

    # Spend the proposals only on rising banks. The band follows the width of
    # each bend and fades into the less dense outer hillside.
    count = {'stone': 104, 'grass': 122, 'shrub': 6, 'flower': 4}[family]
    s, sign, slope = (np.repeat(column, count) for column in banks)
    n = len(s)
    if family == 'stone':
        # Fractures leave groups of slabs with smaller debris downslope.
        # Keep enough space for isolated stones in the looser drifts.
        groups = n//8
        spread = rng.triangular(.115, .28, .82, groups).repeat(8)
        s += rng.uniform(-1., 1., groups).repeat(8)+rng.normal(0., spread)
        d = rng.triangular(1.6, 4.35, 9.7, groups).repeat(8)+rng.normal(0., spread*.73)
    else:
        s += rng.uniform(-1., 1., n)
        d = rng.uniform(1.45, 15.75, n) if family == 'grass' else rng.triangular(2., 6.9, 12.5, n)
    centre, normal, edge = _outward(road, s, sign)
    xy = centre+normal*(edge+d)[:, None]
    # Keep the projection bounded on a long hillside.
    rows = [road._project(q, sorted_candidates=True) for q in np.array_split(xy, n//16384+1)]
    station, side, _, clear = np.hstack(rows)
    grade = np.empty(n)
    z = sample_heights(road.track.ground, xy, grades=grade)
    rise = z-np.interp(station, road.station, road.track.points[:, 2])
    usable = ((abs(station-s) < 2.) & (side == sign) & (station >= road.start)
              & (station <= road.end) & np.isfinite(z) & (grade < .99))
    field = .74*noise(xy, 10., 917)+.49*noise(xy, 2., 74)
    rate = smooth((slope-.22)/.29)*smooth((rise-.06)/.78)
    rate *= smooth((grade-.08)/.27)*smooth((.99-grade)/.18)
    if family == 'stone':
        # A, C, D and F are mostly at original scale. B and E form large
        # blocks within the same seams, away from the wheel paths.
        species = rng.choice(6, n, p=[.27, .04, .23, .16, .04, .26])
        block = (rng.random(groups) < .35).repeat(8)
        species[block] = rng.choice(6, block.sum(), p=[.08, .37, .08, .08, .32, .07])
        scale = np.ones(n)
        b, e = species == 1, species == 4
        scale[b] = rng.triangular(1., 2.52, 4.7, b.sum())
        scale[e] = rng.uniform(1., 3., e.sum())
        radius = RADIUS[species]*scale
        rate *= .10+.87*smooth((field+.32)/.72)
        rate *= smooth((clear-1.)/1.24)*smooth((9.-clear)/2.)
        usable &= clear > radius+.95
        names = ROCK
    else:
        inside = side*np.interp(station, road.station, road.cover_turn)
        open_view = smooth((inside-3.)/16.)
        # Small plants in pockets of soil, denser above the lip. Preserve the
        # low sightline cap next to the gravel and on the inside of turns.
        soil = smooth((.5-field)/.76)
        rate *= .64+.34*soil if family == 'grass' else .21+.74*soil
        rate *= smooth((rise-.32)/1.1)*(1.-open_view)
        species = np.zeros(n, dtype=int)
        if family == 'grass':
            names = [FIELD_GRASS]
            height = .18+.11*smooth(clear/4.)+1.54*smooth((clear-3.83)/1.52)*(1.-open_view)
            scale = height*rng.uniform(.76, 1., n)/.33
            # Most field grass on exposed cuts sits 6 to 13 m from the centre.
            # Allow the stand to thin out gradually above the stone seam.
            rate *= (.56+.44*smooth((clear-2.)/3.))*(1.-.62*smooth((clear-9.6)/2.8))
            rate *= smooth((16.2-clear)/2.65)
            radius = .11*scale
            usable &= clear > radius+1.35
        elif family == 'flower':
            names = [FLOWER]
            height = .29+.66*smooth((clear-3.95)/2.2)*(1.-open_view)
            scale = height*rng.uniform(.7, 1., n)/.83
            radius = .62*scale
            usable &= clear > radius+1.35
        else:
            names = [SHRUB]
            scale = rng.triangular(.55, 1.27, 2.24, n)
            radius = .21*scale
            usable &= clear > radius+1.2+4.1*open_view
    if manual is not None:
        usable &= manual.query(xy)[0] > radius+.77
    ids = np.flatnonzero(usable & (rng.random(n) < rate))
    if not len(ids):
        return []
    if family == 'shrub' and planted is not None:
        keep = planted.query(xy[ids])[0] > .67+radius[ids]
        ids = ids[keep]
    if len(ids):
        if family == 'stone':
            span = np.maximum(.098, .26*radius[ids])
        elif family == 'shrub':
            span = .68+radius[ids]
        else:
            span = np.full(len(ids), .29 if family == 'grass' else .53)
        ids = ids[_space(xy[ids], span, rng.random(len(ids)))]
    angle = rng.uniform(-np.pi, np.pi, n)
    return [(j, names[species[j]], xy[j], scale[j], angle[j]) for j in ids]


def _toe(road, banks, fixed, installed, prefix):
    """Let small chips and leaf litter collect below the outcrops.

    Use the lane edge instead of centre-line distance. The inside verge
    of a narrow survey otherwise looks swept clean up to the rock face.
    """
    from desert_stands import _space
    from ground_contact import LITTER

    leaves = sorted(LITTER)
    if not set(leaves).issubset(installed):
        return []
    chips = [ROCK[i] for i in (0, 2, 3, 5)]
    names = chips+leaves+[FIELD_GRASS]
    radius = np.array([.18, .24, .43, .16, .15, .17, .17, .15, .23, .17, .11])
    rng = np.random.default_rng(721963)
    # Source patches span about half a metre. Keep one end loose, with
    # smaller fragments downhill. Large blocks stay higher up the bank.
    count = 44
    n = count*len(banks[0])
    s, sign, slope = (np.repeat(column, count) for column in banks)
    s += rng.uniform(-1., 1., n//4).repeat(4)+rng.normal(0., .29, n)
    species = rng.choice(len(names), n, p=[.115, .115, .04, .12, .03, .03, .03, .03, .11, .22, .16])
    chip = species < 4
    blade = species == len(names)-1
    patch = rng.triangular(-1., 0., 1., n//4).repeat(4)
    d = np.where(chip, 1.90+1.28*patch, 1.65+1.61*patch)+rng.normal(0., .21, n)
    centre, normal, edge = _outward(road, s, sign)
    xy = centre+normal*(edge+d)[:, None]
    station, side, _, clear = np.hstack([road._project(q, sorted_candidates=True)
                                         for q in np.array_split(xy, n//16384+1)])
    grades = np.empty(n)
    z = sample_heights(road.track.ground, xy, grades=grades)
    rise = z-np.interp(station, road.station, road.track.points[:, 2])
    field = .74*noise(xy, 10., 917)+.49*noise(xy, 2., 74)
    rate = (.22+.61*smooth((np.where(chip, field, -field)+.4)/.84))
    rate *= smooth((slope-.22)/.22)*smooth((.88-grades)/.25)
    rate *= smooth((rise+.24)/.40)*smooth((3.35-clear)/.79)
    # Keep the complete stone and branch inside the shoulder. The short
    # shoots obey the same low cap as the rest of the sightline strip.
    size = rng.triangular(1.4, 2.65, 3.95, n)
    size[(species >= 4) & (species < 8)] *= 1.38
    size[chip] = 1.
    size[blade] = (.18+.11*smooth(clear[blade]/4.))*rng.uniform(.76, 1., blade.sum())/.33
    span = radius[species]*size
    usable = ((abs(station-s) < 2.) & (side == sign) & (station >= road.start)
              & (station <= road.end) & np.isfinite(z) & (grades < .88)
              & (clear > np.where(chip, span+.72, np.maximum(span+.28, .72))))
    if fixed is not None:
        usable &= fixed.query(xy)[0] > span+.77
    ids = np.flatnonzero(usable & (rng.random(n) < rate))
    gap = np.where(chip[ids], .105, np.where(blade[ids], .23, .19))
    ids = ids[_space(xy[ids], gap, rng.random(len(ids)))]
    angle = rng.uniform(-np.pi, np.pi, n)
    return [dict(id=prefix+'bank-toe-'+str(j), asset=names[species[j]], x=float(xy[j, 0]),
                 y=float(xy[j, 1]), scale=float(size[j]), angle=float(angle[j]), radius=1.)
            for j in ids]


def grow(road, installed, manual, placements, prefix):
    """Leave existing editable rows in place. These additions have their own IDs."""
    if not {*ROCK, FIELD_GRASS, SHRUB}.issubset(installed):
        return []
    banks = _banks(road)
    if not len(banks[0]):
        return []
    trees = [(p['x'], p['y']) for p in placements if '/Trees/' in p['asset']]
    planted = cKDTree(trees) if trees else None
    fixed = cKDTree(manual) if len(manual) else None
    result = []
    families = ['stone', 'grass', 'shrub']
    if FLOWER in installed:
        families.append('flower')
    for i, family in enumerate(families):
        rng = np.random.default_rng(65240+i)
        sites = _sites(road, banks, family, fixed, planted, rng)
        result.extend(dict(id=prefix+'bank-'+family+'-'+str(j), asset=asset, x=float(p[0]), y=float(p[1]),
                           scale=float(size), angle=float(angle), radius=1.)
                      for j, asset, p, size, angle in sites)
    result.extend(_toe(road, banks, fixed, installed, prefix))
    return result
