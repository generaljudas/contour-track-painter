"""Vary mature trees at cook time without changing the painted forest."""

import numpy as np

from habitat import noise
from munster_forest import ASSETS, BIRCH, LARCH, MAPLE, MARK, PINE, SPRUCE, _tree


BIRCHES = (ASSETS[BIRCH], _tree('Silverbirch02'), _tree('Silverbirch03'))
_CONIFERS = (ASSETS[SPRUCE], ASSETS[LARCH])
_MATURE = {ASSETS[i] for i in (MAPLE, BIRCH, SPRUCE, LARCH, PINE)}
# Full horizontal crown radii in metres, rounded up from the installed
# meshes. Even on a downhill bend no replacement needs the vehicle envelope.
_RADIUS = dict(zip(BIRCHES + _CONIFERS, (5.81, 9.44, 6.06, 3.21, 4.12), strict=True))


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
