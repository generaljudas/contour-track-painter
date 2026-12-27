"""Plant mixed-age groves and vary mature tree meshes at cook time."""

import numpy as np
from scipy.spatial import cKDTree

from habitat import noise, smooth
from munster_forest import ASSETS, BIRCH, LARCH, MAPLE, MARK, PINE, SPRUCE, _tree, mixture


BIRCHES = (ASSETS[BIRCH], _tree('Silverbirch02'), _tree('Silverbirch03'))
_CONIFERS = (ASSETS[SPRUCE], ASSETS[LARCH])
_MATURE = {ASSETS[i] for i in (MAPLE, BIRCH, SPRUCE, LARCH, PINE)}
# Full horizontal crown radii in metres, rounded up from the installed
# meshes. Even on a downhill bend no replacement needs the vehicle envelope.
_RADIUS = dict(zip(BIRCHES + _CONIFERS, (5.81, 9.44, 6.06, 3.21, 4.12), strict=True))


def canopy_sites(track):
    """Thin a scattered seedbed into uneven groves on both sides of the road."""
    # Sample occupied world tiles, independent of the direction of travel.
    # Enumerate each tile once, even beside overlapping hairpin legs.
    rng = np.random.default_rng(35241)
    span = 40.
    tiles = np.unique(np.floor(track.points[:, :2]/span).astype(int), axis=0)
    neighbours = np.indices((3, 3)).reshape(2, -1).T-1
    origins = span*np.unique((tiles[:, None]+neighbours).reshape(-1, 2), axis=0)
    xy = np.repeat(origins, rng.poisson(60., len(origins)), axis=0)
    xy += rng.uniform(0., span, xy.shape)
    dist = track.index.query(xy)[0]
    xy, dist = xy[dist < 22.], dist[dist < 22.]
    stand, species, scale = mixture(xy, rng, mature=True)
    # Keep more low and intermediate crowns along the verge. The forest
    # recedes on the far side of an opening, never along a fixed offset.
    thicket = noise(xy, 27., 144)+.35*noise(xy, 8., 741)
    depth = 16.+8.*thicket
    opening = smooth((dist-depth+5.)/10.)
    chance = (.42+.58*stand)*(1.-opening*(.42-.17*thicket))
    # Do not let unplantable candidates in the carriageway thin the banks.
    chance *= smooth((dist-3.5)/2.)
    keep = rng.random(len(xy)) < chance
    xy, species, scale = xy[keep], species[keep], scale[keep]

    # Grow larger trees farther back, while retaining smaller edge trees.
    # Exact crown clearance is checked against all the road legs afterwards.
    scale = np.minimum(scale, .8+1.48*smooth((dist[keep]-5.)/8.))
    return _thin(xy, species, scale, thicket[keep], rng)


def apron_groves(track, xy, low, high, rng):
    """Break up the densely sampled first ring behind the editable trees."""
    # Scatter by more than half a lattice step. Drop sites that cross a band
    # edge instead of clamping them into a row along the contour.
    xy = xy + rng.normal(0., 2.9, xy.shape)
    distance = track.index.query(xy)[0]
    xy = xy[(distance >= low) & (distance < high)]
    _, species, scale = mixture(xy, rng, mature=True)
    thicket = noise(xy, 27., 144)+.35*noise(xy, 8., 741)
    # Mix young clusters into the stand instead of lining up the bases of
    # mature crowns at a common height across an exposed skyline.
    age = noise(xy, 13., 277)+.42*noise(xy, 3., 913)
    scale *= 1.-.47*smooth((age-.12)/.76)
    # Keep the ridge behind the verge slightly denser than the foreground.
    return _thin(xy, species, scale, thicket, rng, spacing=.86)


def _thin(xy, species, scale, thicket, rng, *, spacing=1.):
    # Suppress the lower priority seed of each pair inside its stand's
    # spacing radius. Compare across tile boundaries as well as within.
    radius = spacing*(2.95+3.3*smooth(.69-thicket)+.65*(scale-.9))
    a, b = cKDTree(xy).query_pairs(radius.max(initial=0.), output_type='ndarray').T
    close = np.linalg.norm(xy[a]-xy[b], axis=1) < (radius[a]+radius[b])*.5
    rank = rng.random(len(xy))
    survive = np.ones(len(xy), dtype=bool)
    survive[np.where(rank[a] > rank[b], a, b)[close]] = False
    return xy[survive], species[survive], scale[survive]


def vary_canopy(plants, assets):
    """Diversify only generated mature stands after their trunks are seated."""
    from project import catalog

    trees = [p for p in plants if p['id'].startswith(MARK+'canopy-munster-')
             and assets[p['mesh']]['path'] in _MATURE and .73 <= p['scale'] <= 1.24]
    if not trees:
        return
    library = catalog()
    keys = {entry['path']: key for key, entry in assets.items()}
    xy = np.array([p['position'][:2] for p in trees])
    # Keep the generated woodland boundaries. Within each deciduous stand
    # mix three distinct crowns in small groves, with a few mature maples.
    grove = noise(xy, 24., 427) + .34*noise(xy, 4., 61)
    variant = np.searchsorted([-.19, .19], grove)
    # Munster's three mature birches have median scales of .84 to .88.
    # Vary both the local cohort and individual tree, never enlarging one.
    size = np.clip(.91+.30*noise(xy, 15., 387)+.35*noise(xy, 2., 731), .51, 1.2)
    # Favour the existing spruce and larch groups over solitary black pine.
    evergreen = noise(xy, 36., 293) + .23*noise(xy, 7., 719)
    for i, tree in enumerate(trees):
        old = assets[tree['mesh']]['path']
        scale = tree['scale']
        if old in (ASSETS[MAPLE], ASSETS[BIRCH]):
            path = BIRCHES[variant[i]]
            scale = min(scale, float(size[i]))
        elif old == ASSETS[PINE] and abs(evergreen[i]) > .15:
            path = _CONIFERS[int(evergreen[i] > 0.)]
            scale = min(scale, .99)
        else:
            continue
        if tree['road_clearance_m'] < _RADIUS[path]*scale + .28:
            continue
        if path not in keys:
            if not library.get(path, {}).get('available') or path in assets:
                continue
            assets[path] = dict(path=path)
            keys[path] = path
        tree.update(mesh=keys[path], scale=scale)
