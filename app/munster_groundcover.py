"""Small Munster verge colonies derived from existing automatic placements."""
import numpy as np

from forest_fill import MARK
from habitat import noise
from ground_sampling import sample_heights
from munster_forest import ASSETS, CLOVER, FERN_A, FERN_B, FLOWERS, GRASS, HERBS, MEADOW, WILLOW

# Use only automatic bank and verge layers. Positions survive rebuilds and
# removing a plant in the draft still removes its particular cooked instance.
LAYERS = tuple(MARK+k+'-munster-' for k in ('verge', 'bank', 'scrub'))
SOURCES = {ASSETS[i] for i in (GRASS, HERBS, WILLOW)}


def vary_cover(plants, assets, ground, catalog=None):
    """Redistribute a small part of the existing budget into fronds and flowers."""
    rows = [p for p in plants if p['id'].startswith(LAYERS)
            and assets[p['mesh']]['path'] in SOURCES and p['road_clearance_m'] >= 1.4]
    if not rows:
        return
    if catalog is None:
        import project
        catalog = project.catalog()
    xy = np.array([p['position'][:2] for p in rows])
    shade = noise(xy, 8., 419)+.37*noise(xy, 2.8, 208)
    gaps = noise(xy, 1.4, 117)
    size = noise(xy, 2.8, 177)
    grade = np.empty(len(rows))
    sample_heights(ground, xy, grades=grade)
    grove = noise(xy, 12., 39)+.34*noise(xy, 3.9, 401)
    # Farther from the road, put larger fronds under trees. A few flower
    # colonies occupy the lighter gaps. The radii enclose tilted mesh bounds.
    for i, p in enumerate(rows):
        clearance = p['road_clearance_m']
        if shade[i] > .58 and gaps[i] > .24 and clearance >= 2.25:
            path = ASSETS[FERN_A if size[i] > 0 else FERN_B]
            scale, radius = .73+.17*gaps[i], 1.60
        elif shade[i] < -.68 and gaps[i] > .17 and clearance >= 1.5:
            path = FLOWERS
            scale, radius = .74+.18*size[i], .84
        elif grade[i] < .7 and assets[p['mesh']]['path'] == ASSETS[GRASS]:
            # A few tall, continuous drifts with low growth between them.
            # Keep the broad six-metre meadow mesh on the gentler slopes.
            if clearance > 4.7 and grade[i] < .42 and grove[i] < -.28:
                path, scale, radius = ASSETS[MEADOW], .79+.055*size[i], 4.67
            elif clearance > 2.65 and grove[i] > .29:
                path, scale, radius = ASSETS[GRASS], 2.24+.51*size[i], .71
            elif clearance < 5.5:
                path = ASSETS[CLOVER if gaps[i] < -.25 else HERBS]
                scale, radius = 1.03+.28*size[i], .78
            else:
                path, scale, radius = ASSETS[WILLOW], 1.27+.4*size[i], .82
        elif grade[i] < .55 and assets[p['mesh']]['path'] == ASSETS[WILLOW] and clearance >= 3.:
            path, scale, radius = ASSETS[WILLOW], 1.36+.4*size[i], .82
        else:
            continue
        entry = catalog.get(path)
        if not entry or not entry['available'] or entry['group'] != 'Grass':
            continue
        key = entry['source']
        if key in assets and assets[key]['path'] != path:
            key = path
        assets.setdefault(key, dict(path=path))
        p['mesh'] = key
        p['scale'] = float(min(scale, (clearance-.1)/radius))
