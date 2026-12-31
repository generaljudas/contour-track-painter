"""Viewing banks and tree clearance on generated Elatia gravel stages."""
import numpy as np
from scipy.spatial import cKDTree


def applies(doc, placed):
    from dune_fade import sources
    from horizon import DUNE_PRESETS
    return ((doc.get('far_away') or {}).get('preset') in DUNE_PRESETS
            and any(sources(placed)))


def crown_test(placed, radius=None):
    """Reserve the entire horizontal canopy, even with smaller props beneath it."""
    if radius is None:
        from assets import mesh

        def radius(path):
            return np.max(np.linalg.norm(mesh(path)[3][:, :2], axis=1))/100.

    trees = [p for p in placed if '/Trees/' in p['asset']]
    if not trees:
        return lambda xy: np.ones(len(xy), bool)
    sizes = {path: radius(path) for path in {p['asset'] for p in trees}}
    reach = np.array([sizes[p['asset']]*p['scale']+.29 for p in trees])
    centres = cKDTree([(p['x'], p['y']) for p in trees])

    def clear(xy):
        keep = np.ones(len(xy), bool)
        # Query every possible overlap, including a wide tree behind a
        # closer, smaller shrub. Keep spectators out of low branches.
        candidates = cKDTree(xy).sparse_distance_matrix(centres, reach.max(), output_type='ndarray')
        blocked = candidates['v'] < reach[candidates['j']]
        keep[candidates['i'][blocked]] = False
        return keep

    return clear


def banks(start, finish, length, turn, rng, density):
    """Gather spectators in pockets with long stretches of open countryside."""
    if finish-start < 180:
        yield (start+finish)/2, 1
        return
    for s, side in ((start+30, 1), (finish-40, -1)):
        yield s, side
    if density != 'sparse':
        for s, side in ((start-4, 1), (start+48, -1), (finish-15, -1),
                        (finish+42, -1), (finish+90, 1)):
            if 3 < s < length-3:
                yield s, side

    # Search each window for places where a bend keeps the car in view.
    spacing, count = {'sparse': (520., 4), 'auto': (345., 8), 'dense': (257., 11)}[density]
    n = max(1, round((finish-start-145.)/spacing))
    bounds = np.linspace(start+80., finish-65., n+1)
    for lo, hi in zip(bounds, bounds[1:]):
        span = (hi-lo)*.24
        seats = np.arange(lo+span, hi-span, 5.)
        centre = max(seats, key=lambda s: abs(turn(s))+rng.uniform(0., 10.))
        change = turn(centre)
        side = (1 if change > 0 else -1) if abs(change) > 7 else int(rng.choice([-1, 1]))
        groups = int(rng.integers(count-1, count+2))
        for i in range(groups):
            bank = side if i % 3 != 2 else -side
            row = (i+1)//2
            delta = (1 if i % 2 else -1)*row*rng.uniform(10., 15.)
            s = centre+delta
            if start+55 < s < finish-55:
                yield s, bank
