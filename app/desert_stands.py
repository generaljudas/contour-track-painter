"""Blend the Elatia apron and middle hills into one uneven, spaced stand."""
import numpy as np
from scipy.spatial import cKDTree

from dune_fade import MOUNTAIN_MARK, MOUNTAIN_REACH
from forest_fill import lattice, rows
from habitat import noise, smooth

SHRUBS = ['/Game/Foliage/Trees/Boxthorn/SM_Boxthorn0'+n for n in '312']
PINE = '/Game/Foliage/Trees/AleppoPine/SM_AleppoPine06'


def _space(xy, spacing, score):
    """Discard a point if another proposal of higher priority claims its space."""
    take = np.ones(len(xy), bool)
    if len(xy) > 1:
        a, b = cKDTree(xy).query_pairs(spacing.max(), output_type='ndarray').T
        close = np.linalg.norm(xy[a]-xy[b], axis=1) < .5*(spacing[a]+spacing[b])
        a, b = a[close], b[close]
        take[np.where(score[a] < score[b], a, b)] = False
    return take


def _spacings(xy, d):
    # Match the branch tips at the survey rim, then open the gaps gradually.
    regional = noise(xy, 146., 749)
    open_ground = smooth((regional+.2)/.97)
    gap = np.interp(d, [20., 35., 85., 135., 180., 290., 450.],
                      [1.2, 3.3, 4.15, 4.42, 5.4, 6.01, 6.5])
    return gap*(.96+.27*open_ground+.15*noise(xy, 19., 772))


def _seeds(track, rng):
    xy = lattice(track, 4.65, MOUNTAIN_REACH, rng)
    d = track.index.query(xy)[0]
    grove = noise(xy, 55., 204)
    field = .62*grove+.38*noise(xy, 18., 51)+.23*noise(xy, 118., 43)
    falloff = smooth((MOUNTAIN_REACH-d)/(150.+85.*noise(xy, 95., 73)))
    density = np.interp(d, [20., 60., 110., 166., 270., 430.], [0., .62, .52, .37, .29, .24])
    density *= (.22+.94*smooth((field+.55)/.89))*falloff
    use = rng.random(len(d)) < density
    return xy[use], d[use], grove[use]


def hillside(track, apron, placed):
    """Return the hill population and the surviving outer survey scatter."""
    rng = np.random.default_rng(452709)
    xy, d, grove = _seeds(track, rng)
    n = len(xy)
    # Combine both procedural passes before testing neighbours. Keep all
    # editable trees and every hand placement, including along overlapping arms.
    outer = [i for i, p in enumerate(apron) if '/Trees/' in p['asset']]
    extra = np.array([[apron[i]['x'], apron[i]['y']] for i in outer]).reshape(-1, 2)
    points = np.vstack((xy, extra))
    dist = np.r_[d, track.index.query(extra)[0]]
    spacing = _spacings(points, dist)
    priority = rng.random(len(points))
    priority[n:] += .07
    keep = _space(points, spacing, priority)
    inner = [[p['x'], p['y']] for p in placed if '/Trees/' in p['asset']]
    if inner:
        keep &= cKDTree(inner).query(points)[0] > spacing*.82
    keep[dist < 23.] = True
    omit = set(np.asarray(outer, dtype=int)[~keep[n:]])
    band = [row for i, row in enumerate(apron) if i not in omit]
    xy, d, grove = xy[keep[:n]], d[keep[:n]], grove[keep[:n]]
    species = rng.choice(3, len(d), p=[.92, .065, .015])
    pine = rng.random(len(d)) < .031*smooth((grove-.2)/.6)*smooth((d-65.)/60.)
    species[pine] = 3
    # A mixture of growth stages even in the distance. Avoid a wall of
    # uniformly full-grown trees where the cheaper silhouettes take over.
    age = smooth((d-68.)/328.)
    mature = rng.random(len(d)) < np.interp(d, [35., 95., 170., 250., 450.], [0., .06, .22, .41, .64])
    size = rng.triangular(.61, .86, 1.17, len(d))*(1.+.24*age)
    size[mature] = rng.uniform(1.48, 2.04, mature.sum())
    size[pine] = rng.uniform(.56, .96, pine.sum())
    return rows(xy, species, size, rng, MOUNTAIN_MARK+'grove-', SHRUBS+[PINE]), band


def _lit_from_road(track, targets, ranges):
    """Find potentially visible tree bases behind a crest on either arm of a bend."""
    from ground_sampling import sample_heights

    # The close 32 m strip never enters this check. At a crest a high camera
    # can still see shade beside a trunk hidden from the driver. Leave room
    # above both ends and keep rays through missing ground open.
    count = int(np.ptp(track.station)/18.)+2
    stations = np.linspace(track.station[0], track.station[-1], count)
    eyes = np.column_stack([np.interp(stations, track.station, c) for c in track.points.T])
    eyes[:, 2] += 4.5
    points = targets.astype(float, copy=True)
    points[:, 2] += 2.
    cameras = cKDTree(eyes[:, :2])
    limit = float(np.max(ranges))+10.
    seen = np.zeros(len(points), dtype=bool)
    # Batch the sparse point pairs so a large or folded route stays bounded.
    for start in range(0, len(points), 1024):
        ts = points[start:start+1024]
        pairs = cKDTree(ts[:, :2]).sparse_distance_matrix(cameras, limit, output_type='ndarray')
        valid = pairs['v'] <= ranges[start+pairs['i']]+10.
        ids, views = start+pairs['i'][valid], pairs['j'][valid]
        # Shortest rays usually settle most trees in a single pass.
        order = np.lexsort((pairs['v'][valid], ids))
        if not len(order):
            continue
        first = np.r_[True, np.diff(ids[order]) != 0]
        for group in (order[first], order[~first]):
            active = group[~seen[ids[group]]]
            for t in (.26, .11, .50, .72, .84, .37, .18, .63, .06):
                if not len(active):
                    break
                ray = (1.-t)*eyes[views[active]]+t*points[ids[active]]
                z = sample_heights(track.ground, ray[:, :2])
                active = active[~np.isfinite(z) | (z <= ray[:, 2]+.5)]
            seen[ids[active]] = True
    return seen


def hillside_shadows(plants, assets, track, distant):
    """Keep useful shadows under prominent trees up to the middle hills.

    The near strip is already protected. Farther out, the same tree has a
    smaller effect seen from the road. Keep larger canopies for longer.
    Proxies and treeline planes never enter this pass.
    """
    candidates = [p for p in plants if p['id'] in distant]
    if not candidates:
        return set()
    xyz = np.array([p['position'] for p in candidates])
    distance = track.index.query(xyz[:, :2])[0]
    limits = {SHRUBS[0]: 139., SHRUBS[1]: 78., SHRUBS[2]: 101., PINE: 145.}
    reach = np.minimum(174., [limits.get(assets[p['mesh']]['path'], 0.)*p['scale'] for p in candidates])
    selected = np.flatnonzero(distance <= reach)
    if not len(selected):
        return set()
    visible = _lit_from_road(track, xyz[selected], reach[selected])
    return {candidates[i]['id'] for i in selected[visible]}


def small_shrubs(road, names, radii, points, manual, prefix):
    """Low groups on the outer verge, with room to see across each turn."""
    from ground_sampling import sample_heights

    palette = SHRUBS+['/Game/Foliage/Trees/Boxthorn/SM_Boxthorn04']
    if not set(palette).issubset(names):
        return []
    rng = np.random.default_rng(929072)
    n = int(6.8*(road.end-road.start))
    if n == 0:
        return []
    s = rng.uniform(road.start, road.end, n)
    i, t = road._rows(s)
    normal = road.right[i]*(1.-t[:, None])+road.right[i+1]*t[:, None]
    normal /= np.maximum(1.e-9, np.linalg.norm(normal, axis=1, keepdims=True))
    species = rng.choice(len(palette), n, p=[.55, .20, .17, .08])
    broad = species == 0
    spread = rng.uniform(np.where(broad, 2.85, 1.5), np.where(broad, 6.05, 7.3))
    offset = .5*np.interp(s, road.station, road.width)+spread
    xy = road.centres[i]+t[:, None]*road.segment[i]+normal*(offset*rng.choice([-1, 1], n))[:, None]
    station, side, _, clear = road._project(xy, sorted_candidates=True)
    radius = np.array([radii[names.index(a)] for a in palette])
    size = rng.uniform([.37, .39, .29, .95], [.64, .57, .40, 1.87], (n, 4))[np.arange(n), species]
    # Fit the widest crown behind the verge. The turn clearance below still
    # applies to its full radius, including across neighbouring road arms.
    room = (clear[broad]-1.68)/max(radius[0], 1.e-6)
    size[broad] = np.minimum(size[broad], np.maximum(.37, room))
    crown = radius[species]*size
    margin = clear-crown
    inside = side*np.interp(station, road.station, road.cover_turn)
    open_view = smooth((inside-4.)/16.)
    take = (margin > 1.2+4.1*open_view) & (abs(station-s) < 3.)
    take &= (station >= road.start) & (station <= road.end)
    if len(manual):
        take &= cKDTree(manual).query(xy)[0] > crown+.95
    planted = np.array(['/Trees/' in a for a in names])[points[:, 2].astype(int)]
    if planted.any():
        dist, index = cKDTree(points[planted, :2]).query(xy)
        neighbour = points[planted][index]
        reach = radii[neighbour[:, 2].astype(int)]*neighbour[:, 3]
        take &= dist > np.clip(.47*(reach+crown), 1.22, 3.5)
    grade = np.empty(n)
    height = sample_heights(road.track.ground, xy, grades=grade)
    take &= np.isfinite(height) & (grade < .76)
    # Leave some short shoulders completely open, even away from bends.
    cover = .71*noise(xy, 24., 429)+.51*noise(xy, 6., 96)
    rate = smooth((cover+.41)/.75)*smooth((.76-grade)/.27)*smooth((8.4-clear)/2.1)
    rate *= smooth((margin-1.2)/.87)*(1.-open_view)
    ids = np.flatnonzero(take & (rng.random(n) < rate*.74))
    if not len(ids):
        return []
    keep = _space(xy[ids], np.maximum(1.34, crown[ids]*1.15), rng.random(len(ids)))
    angles = rng.uniform(-np.pi, np.pi, n)
    return [dict(id=prefix+'grove2-'+str(j), asset=palette[species[j]], x=float(xy[j, 0]),
                 y=float(xy[j, 1]), scale=float(size[j]), angle=float(angles[j]), radius=1.)
            for j in ids[keep]]
