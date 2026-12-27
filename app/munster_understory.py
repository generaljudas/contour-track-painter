"""Habitat bands for newly generated Munster woodland."""
import numpy as np

from habitat import noise, smooth


def grass_colonies(xy):
    """Share openings across the bank and toe without repeating tile boundaries."""
    pocket = noise(xy, 19., 847)+.36*noise(xy, 5.7, 179)
    return pocket+.16*noise(xy, 1.6, 701)


def renewal(xy):
    """Group young trees in thickets with occasional clearings between them."""
    thicket = noise(xy, 9., 237)+.42*noise(xy, 2.8, 202)
    gaps = noise(xy, 26., 119)+.37*noise(xy, 6., 388)
    return (.07+.83*smooth(thicket+.56))*(.38+.62*smooth(gaps+.67))


def low_cover(kinds, scale, xy, layer, clearance):
    """Keep grass in colonies. Carry ground-hugging leaves through steep openings."""
    from munster_forest import GRASS, CLOVER, HERBS
    if layer not in ('bank', 'bank-cut', 'bank-toe') or not len(kinds):
        return np.ones(len(kinds), dtype=bool)
    pasture = grass_colonies(xy)
    opening = (kinds == GRASS) & (pasture < .13)
    if layer == 'bank-toe':
        return ~opening
    # The larger leaf footprint must also clear the other leg of a hairpin.
    leaf = opening & (clearance < 5.8) & (clearance > .76)
    spot = noise(xy, 3.2, 884)
    kinds[leaf] = np.where(spot[leaf] < -.08, CLOVER, HERBS)
    scale[leaf] = np.minimum(scale[leaf], np.minimum(1.22, (clearance[leaf]-.07)/.62))
    # The long-grass strip used to continue through the entire understory.
    # Leave the maple and broad meadow layers visible in the gaps.
    return ~opening | leaf


def clear_wheel_path(track, plants):
    """Thin only automatic verge growth in the wheel path, before saving autofill."""
    from forest_fill import MARK
    from greece_soft_fill import _RoadProfiles
    from munster_forest import ASSETS, CLOVER, HERBS, GRASS, WILLOW, SAPLING

    sources = {ASSETS[i] for i in (CLOVER, HERBS, GRASS, WILLOW, SAPLING)}
    group = [p for p in plants if p.get('id', '').startswith(MARK)
             and '-munster-' in p['id'] and p.get('asset') in sources]
    if not group:
        return plants
    from munster_cuts import plan, weight
    cuts = plan(track)
    if not np.any(cuts.strength):
        return plants
    profile = _RoadProfiles(track, measure=False)
    cleared = set()
    for start in range(0, len(group), 32000):
        batch = group[start:start+32000]
        xy = np.array([(p['x'], p['y']) for p in batch])
        s, side, distance, _ = profile._project(xy, sorted_candidates=True)
        wear = weight(cuts, s, side*distance, radius=.28)
        threshold = .16+.09*noise(xy, .54, 901)
        cleared.update(p['id'] for p, hit in zip(batch, wear > threshold, strict=True) if hit)
    return [p for p in plants if p['id'] not in cleared]
