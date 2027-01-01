"""Local, read-only road suggestions from elevation. No basemap or road database.

A likely hillside road is a long, smooth strip set into steeper surroundings.
Score that contrast at survey scale. Search connected pixels, then check the
editable spline against the original heights. Ambiguous ground can yield no line.
"""
import math

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import (find_objects, gaussian_filter, gaussian_filter1d,
                           label, map_coordinates, maximum_filter, minimum_filter)
from scipy.signal import savgol_filter
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

# Keep both image work and graph storage bounded on a 64M-cell mosaic.
MAX_AREA = 4_500_000
MAX_NODES = 300_000
DEFAULT_SNAP = 14.
NO_ROAD = ('I couldn’t pick out a continuous road here. Try zooming in on a hillside, '
           'clicking near the start and finish, or drawing a rough line.')
NO_JOIN = ('I couldn’t follow one road through those points. Move them closer to the road '
           'or add a point at the turn. Your line is unchanged.')


def _window(terrain, bounds, guide):
    """Use square metric cells. Keep the original pixel centres for conversion back."""
    step = max(1., *terrain.scale)
    if step > 2.:
        raise ValueError('Road search needs a grid of 2 m or finer. You can still draw, or load a finer survey.')
    extent = np.array([terrain.width-1, terrain.height-1])
    area = np.asarray(bounds if bounds is not None else [[0, 0], extent], float)
    if area.shape != (2, 2) or not np.isfinite(area).all() or (area[1] <= area[0]).any():
        raise ValueError('Choose an area of the survey to search.')
    scale = terrain.scale
    lo, hi = np.clip(area, 0, extent)
    if len(guide):
        # Search around the whole marked route even if one end is off screen.
        margin = np.clip(np.ptp(guide*scale, axis=0).max(), 220., 600.)/scale
        start, end = guide.min(axis=0)-margin, guide.max(axis=0)+margin
        lo, hi = np.minimum(lo, start), np.maximum(hi, end)
        # A switchback can go a long way outside the span of its endpoints.
        # Use the visible area when possible. Crop oversized scans only.
        if np.prod((np.minimum(hi, extent)-np.maximum(lo,0))*scale/step) > MAX_AREA:
            if len(guide) == 1:
                lo, hi = guide[0]-1030/scale, guide[0]+1030/scale
            else:
                lo, hi = start, end
    elif np.linalg.norm((hi-lo)*scale) < 80:
        raise ValueError('Zoom out so at least 80 m of the road is visible, or mark a start point.')
    # Include enough context outside the view for both verges.
    lo = np.maximum(0, np.floor(lo-18/scale))
    hi = np.minimum(extent, np.ceil(hi+18/scale))
    size = (hi-lo)*scale
    if min(size) < 36:
        raise ValueError('Zoom out to show more terrain around the road.')
    step = max(step, math.sqrt(float(np.prod(size))/(MAX_AREA*.99)))
    shape = np.floor(size/step)+1
    if step > 2 or np.prod(shape) > MAX_AREA:
        raise ValueError('This area is too large to search. Zoom in on a smaller part or mark a shorter section.')
    w, h = map(int, shape)
    stride = step/scale
    if (stride == 1).all():
        x, y = map(int, lo)
        z = terrain.values[y:y+h, x:x+w]
    else:
        z = np.empty((h, w), 'f4')
        for start in range(0, h, 200):
            rows, cols = np.mgrid[start:min(h,start+200), :w]
            z[start:start+len(rows)] = map_coordinates(terrain.values,
                [lo[1]+rows*stride[1], lo[0]+cols*stride[0]], order=1, cval=np.nan)
    return z, step, lo, stride


def _evidence(z, step, narrow=False):
    def blur(a, metres):
        return gaussian_filter(a, metres/step)

    # A missing cell cannot contribute a road edge. Full corridor validation
    # on the original grid catches small holes skipped during downsampling.
    valid = np.isfinite(z)
    covered = minimum_filter(valid, 2*math.ceil(16/step)+3, mode='constant', cval=0)
    if not valid.all():
        z = np.where(valid, z, 0.)
    # A narrow dirt road may disappear when the filter includes both banks.
    # Only attempt this smaller neighbourhood with explicit start and finish.
    sigma = .65 if narrow else 1.06
    gy, gx = np.gradient(blur(z, .55 if narrow else .82), step)
    slope = np.hypot(gx, gy)
    local = blur(slope, .7 if narrow else 1.04)
    variance = blur(gx**2+gy**2, sigma)-blur(gx, sigma)**2-blur(gy, sigma)**2
    rough = np.sqrt(np.maximum(0, variance))
    # A flat field by itself is weak evidence. Look for a flatter, steadier
    # surface than the neighbourhood on the scale of a cut bank.
    contrast = np.clip((blur(np.minimum(slope, .55), 6)-local)/.09, 0, 1)
    tilt, texture, threshold = (.19, .085, .17) if narrow else (.16, .065, .141)
    cost = (local/tilt)**2+(rough/texture)**2
    raw = contrast*np.exp(-.55*cost)
    core = blur(raw, 1.6)
    evidence = .6*raw+.4*core
    nearby = maximum_filter(core, 2*math.ceil(2.25/step)+1) > threshold
    viable = covered & (local < .38) & (rough < .18) & nearby
    return 1+1.15*cost+65*(1-evidence)**5, evidence, viable


def _graph(weight, mask):
    """One undirected edge per pair. The component has a one-cell border."""
    w = mask.shape[1]
    keys = np.flatnonzero(mask)
    indices = np.full(mask.size, -1, 'i4')
    indices[keys] = np.arange(len(keys), dtype='i4')
    values = weight.ravel()
    rows, cols, cost = [], [], []
    for jump, distance in [(1, 1.), (w, 1.), (w-1, math.sqrt(2)), (w+1, math.sqrt(2))]:
        a = keys[indices[keys+jump] >= 0]
        b = a+jump
        rows.append(indices[a])
        cols.append(indices[b])
        cost.append((values[a]+values[b])*(.5*distance))
    graph = csr_matrix((np.concatenate(cost), (np.concatenate(rows), np.concatenate(cols))),
                       shape=(keys.size,)*2)
    return graph, np.column_stack([keys % w, keys//w]), values[keys]


def _chain(parent, start, end):
    chain = [end]
    while end != start:
        end = parent[end]
        if end < 0:
            raise ValueError(NO_JOIN)
        chain.append(end)
    return chain[::-1]


def _stretch(graph, xy, evidence, start, passes):
    """Select by supported length along least-cost paths. A difficult route
    has high cost, so the farthest cost alone tends to end on a hillside."""
    support = np.clip((evidence-.42)/.21, -3., 1.)
    for _ in range(passes):
        distance, parent = dijkstra(graph, directed=False, indices=start, return_predecessors=True)
        prev = parent.copy()
        prev[prev < 0] = start
        score = np.linalg.norm(xy-xy[prev], axis=1)*support
        # Sum the evidence along every branch in logarithmically many passes.
        while (prev != start).any():
            score += score[prev]
            prev = prev[prev]
        score[~np.isfinite(distance)] = 0
        start, end = int(score.argmax()), start
    return xy[_chain(parent, end, start)]


def _marked(graph, xy, weight, evidence, guide, step, snap_m):
    # A roughly drawn line contains many noisy intermediate points. Obey
    # endpoints first, then add a via point only when we missed a bend.
    tree = cKDTree(xy)
    distance, nearest = tree.query(guide)
    # Treat a line already placed on the road differently from a loose
    # sketch. An isolated near-hit on a verge is not enough to switch.
    precise = np.mean((distance*step <= 1.5) & (weight[nearest] < 30)) >= 2/3

    def snap(p):
        near = tree.query_ball_point(p, snap_m/step)
        if not near:
            raise ValueError(NO_JOIN)
        distance = np.linalg.norm((xy[near]-p)*step, axis=1)
        # A quadratic penalty can force a sharp hook into the bank at an
        # imprecise finish. Prefer a supported surface inside the tolerance.
        penalty = .65*distance**2 if precise else .3*distance
        return near[np.argmin(penalty+weight[near])]

    first = snap(guide[0])
    if len(guide) == 1:
        return _stretch(graph, xy, evidence, first, 1)
    pins = {0:first, len(guide)-1:snap(guide[-1])}
    legs = {}
    for _ in range(8):
        route = []
        indices = sorted(pins)
        for a, b in zip(indices, indices[1:]):
            if (a,b) not in legs:
                parent = dijkstra(graph, directed=False, indices=pins[a], return_predecessors=True)[1]
                legs[a,b] = _chain(parent, pins[a], pins[b])
            route.extend(legs[a,b][:-1])
        route.append(pins[indices[-1]])
        if len(route) != len(set(route)):
            raise ValueError(NO_JOIN)
        path = xy[route]
        if len(guide) == 2:
            return path
        road = cKDTree(path)
        delta, where = road.query(guide)
        if delta.max()*step <= snap_m:
            if (np.maximum.accumulate(where)-where).max()*step > 35:
                # On a switchback the nearest pixel can jump to the parallel
                # leg. Check that we can visit every mark in driving order.
                last = 0
                for point in guide:
                    nearby = road.query_ball_point(point, snap_m/step)
                    last = min((i for i in nearby if i >= last), default=None)
                    if last is None:
                        raise ValueError(NO_JOIN)
            return path
        i = int(delta.argmax())
        if i in pins:
            break
        pins[i] = snap(guide[i])
    raise ValueError(NO_JOIN)


def _distance(xy):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]


def _uniform(xy):
    d = _distance(xy)
    sample = np.linspace(0, d[-1], max(2, 1+round(d[-1])))
    return np.column_stack([np.interp(sample, d, col) for col in xy.T])


def _smooth(path):
    """All distances are metres. Remove grid stair steps without cutting
    across tight bends. Re-space before smoothing each remaining corner."""
    line = _uniform(gaussian_filter1d(path, 3.4, axis=0, mode='nearest'))
    gentle = gaussian_filter1d(line, 9, axis=0, mode='nearest')
    detail = gaussian_filter1d(line, 2, axis=0, mode='nearest')
    delta = gentle-detail
    mix = gaussian_filter1d(np.minimum(1, 2.2/np.maximum(.001, np.linalg.norm(delta, axis=1))), 2)
    sm = _uniform(detail+delta*mix[:,None])
    for _ in range(3):
        if len(sm) < 35:
            raise ValueError(NO_JOIN)
        # Counter the inward drift of tight hairpins from repeated smoothing.
        pull = sm-gaussian_filter1d(sm, 6, axis=0, mode='nearest')
        pull[:10] = pull[-10:] = 0.
        amount = np.clip(np.linalg.norm(pull, axis=1)/1.5, 0, 1)
        sm = _uniform(savgol_filter(sm+.12*pull*amount[:,None], 29, 3, axis=0))
    # The centreline can fit the bank yet demand an abrupt steering change.
    # Ease changes in heading near tight turns. Keep the correction local,
    # otherwise integrating the new headings would move the whole next leg.
    if _turn(sm).max() > .04:
        for _ in range(2):
            v = np.diff(sm, axis=0)
            theta = np.unwrap(np.arctan2(v[:,1], v[:,0]))
            yaw = gaussian_filter1d(theta, 4.1, mode='nearest')
            direction = np.column_stack([np.cos(yaw), np.sin(yaw)])
            change = direction*np.linalg.norm(v, axis=1)[:,None]-v
            drift = np.vstack(([0.,0.], np.cumsum(change, axis=0)))
            sm = _uniform(sm+drift-gaussian_filter1d(drift, 43, axis=0, mode='nearest'))
    return sm


def _turn(line):
    v = np.diff(line, axis=0)
    return np.abs(np.diff(np.unwrap(np.arctan2(v[:,1], v[:,0]))))


def _controls(line):
    """Use few editable handles on straights, more where a spline needs them."""
    d = _distance(line)
    keep = np.linspace(0, len(line)-1, max(3, 1+int(d[-1]/17)), dtype=int)
    # A small error in the apex is amplified by the spline on either side.
    tolerance = np.where(np.r_[0., _turn(line), 0.] > .03, .032, .26)
    for _ in range(3):
        t = _distance(line[keep])
        if np.min(np.diff(t)) < .05:
            raise ValueError(NO_JOIN)
        cubic = CubicSpline(t, line[keep], bc_type='natural')
        miss = np.linalg.norm(cubic(np.interp(d, d[keep], t))-line, axis=1)
        split = np.maximum.reduceat(miss/tolerance, keep)[:-1] > 1
        extra = (keep[:-1]+keep[1:])[split & (np.diff(keep)>3)]//2
        if not len(extra):
            break
        keep = np.sort(np.r_[keep,extra])
    return line[keep]


def _components(viable, guide, step, snap_m):
    regions, n = label(viable, np.ones((3,3)))
    if not n:
        return
    areas = np.bincount(regions.ravel())
    boxes = find_objects(regions)
    if len(guide):
        ids = None
        pad = math.ceil(snap_m/step)
        for x,y in np.rint(guide[[0,-1]]).astype(int):
            near = regions[max(0,y-pad):y+pad+1, max(0,x-pad):x+pad+1]
            seen = set(np.unique(near))-{0}
            ids = seen if ids is None else ids & seen
        order = sorted(ids, key=lambda i: -areas[i])
    else:
        order = np.argsort(-areas[1:])+1
    remaining = 2*MAX_NODES
    for i in order[:14]:
        # The graph uses a border, guaranteed by the ground coverage check.
        y,x = boxes[i-1]
        if areas[i] < 80/step or areas[i] > MAX_NODES or areas[i] > remaining:
            continue
        remaining -= areas[i]
        box = (slice(y.start-1,y.stop+1),slice(x.start-1,x.stop+1))
        yield box, regions[box] == i


def _stretches(path, support, step, guided):
    """Try the complete road first, then strong continuous portions only on
    a blank map. Never shorten or split a marked route without permission."""
    yield path, support
    if guided or len(path)*step < 300:
        return
    steady = gaussian_filter1d(support, 6/step) > .4
    cuts = np.flatnonzero(np.diff(np.r_[False, steady, False])).reshape(-1, 2)
    if len(cuts) < 2:
        return
    for first, end in sorted(cuts, key=lambda ab: ab[0]-ab[1])[:3]:
        if (end-first)*step >= 180:
            yield path[first:end], support[first:end]


def _align_start(line, mark, snap_m):
    # A rough click can lie to the side of a well-supported road. Project
    # onto the terminal stretch only, so we never jump across a switchback.
    window = line[:min(len(line)//3, 1+round(snap_m))]
    index = int(np.linalg.norm(window-mark, axis=1).argmin())
    if index:
        return line[index:]
    # Filtering draws the endpoint inward. Restore a few metres along the
    # tangent, without adding a hook towards an off-centre click.
    direction = line[0]-line[5]
    direction /= max(.01, np.linalg.norm(direction))
    reach = min(8., (mark-line[0]) @ direction)
    return np.vstack([line[0]+direction*reach, line]) if reach > 1 else line


def _path_choices(path, evidence, hints, step, snap_m, narrow):
    for part, support in _stretches(path, evidence, step, len(hints)):
        if not 80 <= _distance(part)[-1]*step <= 32000:
            continue
        low, middle = np.percentile(support, [10,50])
        # Weak, short terraces in rough ground are frequently false hits.
        if len(hints) < 2:
            if middle < .56 or low < .31 or (len(part)*step < 230 and (middle < .7 or low < .45)):
                continue
        elif middle < .34 or low < .14 or (narrow and (middle < .5 or low < .25)):
            continue
        try:
            line = _smooth(part*step)
            if len(hints):
                line = _align_start(line, hints[0]*step, snap_m)
                if len(hints) > 1:
                    line = _align_start(line[::-1], hints[-1]*step, snap_m)[::-1]
                line = _uniform(line)
            route = _controls(line)
        except ValueError:
            continue
        if len(hints):
            ends = [0, -1] if len(hints) > 1 else [0]
            if np.max(np.linalg.norm(route[ends]-hints[ends]*step, axis=1)) > snap_m:
                continue
        yield route


def _routes(z, hints, step, snap_m, narrow):
    cost, score, viable = _evidence(z, step, narrow)
    for box, mask in _components(viable, hints, step, snap_m):
        graph, xy, weights = _graph(cost[box], mask)
        xy += [box[1].start,box[0].start]
        evidence = score[xy[:,1],xy[:,0]]
        try:
            if len(hints):
                path = _marked(graph, xy, weights, evidence, hints, step, snap_m)
            else:
                path = _stretch(graph, xy, evidence, int(weights.argmin()), 2)
        except ValueError:
            continue
        yield _path_choices(path, score[path[:,1],path[:,0]], hints, step, snap_m, narrow)


def suggestions(terrain, guide, bounds, snap_m, width, validate):
    """Offer at most one verified line per connected region. Validation
    works on original survey pixels, even if the search grid is coarser."""
    z, step, origin, stride = _window(terrain, bounds, guide)
    hints = (guide-origin)/stride
    for narrow in (False, True):
        if narrow and (len(guide) < 2 or width > 6 or step > 1.25):
            return
        found = False
        for routes in _routes(z, hints, step, snap_m, narrow):
            for route in routes:
                choice = validate(origin+route/terrain.scale)
                if choice is not None:
                    found = True
                    yield choice
                    break
        if found:
            return
