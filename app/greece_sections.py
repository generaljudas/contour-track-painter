"""Balance foreground clutter and fill gaps in the surveyed desert flanks."""

import math

import numpy as np
from scipy.spatial import cKDTree


def balance(placements):
    """Match the driven desert recipe without depending on track-specific rails."""
    rng = np.random.default_rng(7781)
    kept = []
    for row in placements:
        name = row['asset'].rsplit('/', 1)[-1]
        if 'Debri' in name:
            if rng.random() >= .24:
                continue
        elif 'Grass' in name or 'DryStraw' in name:
            if rng.random() >= .76:
                continue
        kept.append(row)
    return kept or placements


def section_fields(station, side, start, end, seed):
    """Independent, continuous density and species biases for the two slopes."""
    fields = np.empty((len(station), 3))
    for sign in (-1, 1):
        rng = np.random.default_rng([seed, int(sign > 0)])
        knots = [start]
        while knots[-1] < end:
            knots.append(knots[-1] + rng.uniform(95., 295.))
        values = rng.random((len(knots), 3))
        # Keep a mix of open and dense runs, without periodic alternation.
        values[:, 0] = np.clip((values[:, 0] - .23) * 1.9, 0., 1.)
        mask = side == sign
        for channel in range(3):
            fields[mask, channel] = np.interp(station[mask], knots, values[:, channel])
    return fields.T


def enrich(road, placements, eligible, tree_radii, seed=190317, progress=lambda _: None):
    """Return additions only. Keep existing foreground, ground and route intact."""
    from greece_soft_fill import _placement

    by_name = {path.rsplit('/', 1)[-1]: path for path in eligible}
    palette = [
        ['SM_GrassClump_01', 'SM_Starwort_01', 'SM_Drygrass05'],
        ['SM_FieldGrass_02', 'SM_DryStrawGrass_01', 'SM_HighGrass_01'],
        ['SM_Boxthorn01', 'SM_Boxthorn02', 'SM_Boxthorn03', 'SM_Boxthorn04', 'SM_Boxthorn05'],
    ]
    pools = [[by_name[name] for name in group if name in by_name] for group in palette]
    if not any(pools) or not placements or road.end <= road.start:
        return []
    rng = np.random.default_rng(seed)
    # Oversample empty patches. A whole-route XY check handles concave turns.
    count = max(1, math.ceil((road.end - road.start) * 2 * 50 / 8))
    station = rng.uniform(road.start, road.end, count)
    side = rng.choice([-1, 1], count)
    distance = rng.uniform(20., 71., count)
    density, grass, scrub = section_fields(station, side, road.start, road.end, seed)
    active = rng.random(count) < (.08 + .91*density**1.35)
    station, side, distance, grass, scrub = (v[active] for v in (station, side, distance, grass, scrub))
    samples = []
    for i in range(0, len(station), 5000):
        progress(f'Checking groups on the slopes {min(i+5000, len(station)):,} of {len(station):,}.')
        batch = slice(i, i+5000)
        samples.append(road.positions(station[batch], side[batch], distance[batch]*road.scale))
    if not samples:
        return []
    xy, clear = (np.concatenate(v) for v in zip(*samples))
    valid = np.flatnonzero(np.isfinite(clear) & (clear >= 15.*road.scale))
    if not len(valid):
        return []
    occupied = cKDTree([[p['x'], p['y']] for p in placements])
    separation = occupied.query(xy[valid])[0]
    additions = []
    used = {}
    for i, gap in zip(valid, separation):
        if gap < 1.65:
            continue
        group = 2 if rng.random() < (.05 + .29*scrub[i]**2) else int(rng.random() < grass[i])
        pool = pools[group] or next(p for p in pools if p)
        asset = pool[int(rng.integers(len(pool)))]
        scale = eligible[asset]['scale_proxy']
        median = scale['median']
        size = float(np.clip(np.interp(rng.random(), [0., .5, 1.],
                             [scale.get('p10', median), median, scale.get('p90', median)]), .05, 10.))
        radius = tree_radii.get(asset, 0.) * size
        if clear[i] < radius or gap < radius:
            continue
        # Keep a minimum distance between new plants even across section boundaries.
        x, y = np.floor(xy[i]/2.).astype(int)
        if any(np.sum((xy[i] - point)**2) < 1.65**2
               for a in range(x-1, x+2) for b in range(y-1, y+2)
               for point in used.get((a, b), ())):
            continue
        used.setdefault((x, y), []).append(xy[i])
        additions.append(_placement(f'greece-soft-fill-section-{i:07d}', asset, xy[i], size, rng))
    return additions
