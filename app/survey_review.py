"""One disposable review per worker. Only survey.create writes a new track."""
import math
import threading
import uuid

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
from scipy.spatial import cKDTree

import imported_track
from survey_source import guide, inspect_guide, probe, read, shade

_lock = threading.Lock()
_session = {}


def distances(xyz):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(xyz, axis=0), axis=1))]


def resample(xy):
    d = distances(xy)
    if not 40 <= d[-1] <= 29000 or np.min(np.diff(d)) < .05:
        raise ValueError('Trace 40 m to 29 km without duplicate points. Use a shorter guide for longer surveys.')
    t = np.linspace(0, d[-1], math.ceil(d[-1]/1.5)+1)
    return CubicSpline(d, xy, axis=0, bc_type='natural')(t)


def normals(xy):
    n = np.gradient(xy, axis=0)[:, ::-1]*[-1, 1]
    length = np.linalg.norm(n, axis=1)
    if np.min(length) < .05:
        raise ValueError('The guide doubles back. Move the points farther apart around the bend.')
    return n/length[:, None]


def guide_report(terrain, path):
    """Spot holes between GPS fixes, including ground needed by the shoulders."""
    report = inspect_guide(terrain, path)
    options = []
    for section in report['choices']:
        try:
            line = resample(terrain.world(np.asarray(section['points'])))
            sides = normals(line)
        except ValueError as error:
            section['warning'] = str(error)
        else:
            heights = probe(terrain, line[:, None, :] + sides[:, None, :]*np.arange(-16, 17)[:, None])
            covered = np.isfinite(heights).all(axis=1)
            if not covered.all():
                station = distances(line)
                first_gap = station[np.flatnonzero(~covered)[0]]
                section['warning'] = (f'Missing ground near {first_gap:.0f} m. '
                                      'Move the guide or add tiles to leave 16 m on both sides.')
                # Keep the original for manual adjustment. Offer individual
                # covered portions without bridging an unsurveyed stretch.
                edges = np.flatnonzero(np.diff(np.r_[False, covered, False]))
                for a, b in edges.reshape(-1, 2):
                    length = station[b-1]-station[a]
                    if length < 80 or length > 29000:
                        continue
                    keep = np.linspace(a, b-1, min(b-a, 10000), dtype=int)
                    options.append(dict(segment=section['segment'], start_m=round(station[a]),
                                        length=round(length, 1), points=terrain.pixels(line[keep]).tolist()))
        options.append(section)
    options.sort(key=lambda c: (bool(c.get('warning')), -c['length']))
    report['available'] += len(options)-len(report['choices'])
    report['choices'] = options[:20]
    report['counts']['warnings'] = sum(bool(c.get('warning')) for c in options)
    if report['counts']['warnings']:
        report['clean'] = False
    return report


def follow_bench(terrain, xy, width):
    """Follow a continuous road bench near the guide using the Welsh starter fit."""
    normal = normals(xy)
    shifts = np.arange(-12., 12.01, .5)
    edge = width*.405
    offsets = np.array([-edge, -.85, 0, .85, edge])
    z = probe(terrain, xy[:, None, None, :] +
              normal[:, None, None, :]*(shifts[:, None]+offsets)[..., None])
    cost = (abs(z[:, :, 3]-z[:, :, 1])/.08 + np.ptp(z, axis=2)/.35
            + abs(z[:, :, 0]-2*z[:, :, 2]+z[:, :, -1])/.20 + .008*shifts**2)
    cost = np.nan_to_num(cost, nan=1e6)
    transition = 4*(shifts[:, None]-shifts)**2
    dp, parents = cost[0], []
    for row in cost[1:]:
        scores = dp[:, None]+transition
        parent = scores.argmin(axis=0)
        parents.append(parent)
        dp = row + scores[parent, np.arange(len(shifts))]
    selected = [int(dp.argmin())]
    for parent in reversed(parents):
        selected.append(parent[selected[-1]])
    shift = gaussian_filter1d(shifts[selected[::-1]], sigma=6.5)
    fitted = resample(xy + shift[:, None]*normal)
    return refine(terrain, fitted, width)


def refine(terrain, xy, width):
    """Try small lateral corrections at the worst crossings of a bank or ditch."""
    def score(paths):
        tangent = np.gradient(paths, axis=1)
        length = np.linalg.norm(tangent, axis=2)
        unit = tangent/np.maximum(length[..., None], .01)
        right = unit[:, :, ::-1]*[-1, 1]
        # The authoring mesh interpolates the wheel heights at +/-0.85 m.
        z = probe(terrain, paths[:, :, None, :] + right[:, :, None, :]*np.array([-1.,0,1.])[:, None])
        camber = np.degrees(np.arctan(abs(z[:, :, 0]-z[:, :, 2])/2))
        spacing = np.linalg.norm(np.diff(paths, axis=1), axis=2)
        grade = abs(np.diff(z[:, :, 1], axis=1))/np.maximum(.01, spacing)
        bend = np.linalg.norm(np.diff(unit, axis=1), axis=2)
        quality = np.maximum(camber[:, 1:]/10, grade/.25)
        quality[(spacing < .6) | (bend*(width/2+.5) > spacing)] = np.inf
        return np.nan_to_num(quality, nan=np.inf)

    original = xy.copy()
    scores = score(xy[None])[0]
    # Budget work on noisy inputs. If the guide is far off, leave it for review.
    for _ in range(16):
        i = int(scores.argmax())+1
        if scores[i-1] <= 1:
            break
        lo, hi = max(0, i-60), min(len(xy), i+61)
        segment = xy[lo:hi]
        d = distances(segment)
        delta = d-d[i-lo]
        weights = np.exp(-.5*(delta/np.array([8., 16., 24.])[:, None])**2)
        weights *= taper((80-abs(delta))/12)
        moves = (np.arange(-3., 3.01, .25)[:, None, None]*weights).reshape(-1, len(d))
        paths = segment + moves[..., None]*normals(segment)
        cost = score(paths).max(axis=1) + .015*abs(moves).max(axis=1)
        cost[np.linalg.norm(paths-original[lo:hi], axis=2).max(axis=1) > 4] = np.inf
        best = cost.argmin()
        if np.isfinite(cost[best]) and cost[best] < score(segment[None]).max()-.01:
            xy[lo:hi] = paths[best]
            scores[lo:hi-1] = score(paths[best:best+1])[0]
        # Avoid chasing one outlier at the expense of other bends.
        scores[max(0, i-5):i+4] = 0.
    return xy


def fit(terrain, source, p):
    if p.get('lidar_confirmed') is not True:
        raise ValueError('Confirm this is LiDAR-derived ground with elevations in metres.')
    width = p.get('width_m', 4.2)
    if type(width) not in (float, int) or not 2 <= width <= 12:
        raise ValueError('Choose a driving width between 2 and 12 metres.')
    pixels = np.asarray(p.get('route_pixels'), float)
    if (pixels.ndim != 2 or pixels.shape[1] != 2 or not 2 <= len(pixels) <= 10000
            or not np.isfinite(pixels).all() or np.any(pixels < 0)
            or np.any(pixels > [terrain.width-1, terrain.height-1])):
        raise ValueError('Mark at least two points within the survey.')
    xy = resample(terrain.world(pixels))
    assisted = p.get('follow', True)
    if type(assisted) is not bool:
        raise ValueError('Choose whether to follow the road bench.')
    if assisted:
        xy = follow_bench(terrain, xy, width)
    offsets = np.arange(-16., 17.)
    heights = probe(terrain, xy[:, None, :] + normals(xy)[:, None, :]*offsets[:, None])
    invalid = np.flatnonzero(~np.isfinite(heights).all(axis=1))
    if len(invalid):
        at = distances(xy)[invalid[0]]
        raise ValueError(f'Missing ground near {at:.0f} m. Leave 16 m of clear survey on both sides or add adjacent tiles.')
    credit = p.get('credit', '').strip()
    if len(credit) > 350 or any(ord(ch) < 32 for ch in credit):
        raise ValueError('Use one line of up to 350 characters for source credits.')
    source = dict(source, credit=credit, source_origin_xy=xy[0].tolist(), horizontal_units='metres', vertical_units='metres',
                  source_type='user-confirmed LiDAR-derived bare-earth DTM', test_window=None,
                  guide_pixels=pixels.tolist(), fitted_to_bench=assisted)
    return dict(center=np.column_stack((xy-xy[0], heights[:, 16])).tolist(), offsets=offsets.tolist(),
                heights=heights.tolist(), width_m=width, source=source, surface='gravel')


def taper(t):
    u = np.clip(t, 0, 1)
    return u**3*(10-15*u+6*u**2)


def repairs(sample, station):
    """Offer isolated sharp sags. Never silently smooth hills along the route."""
    center = np.asarray(sample['center'])
    heights = np.asarray(sample['heights'])
    offsets = np.asarray(sample['offsets'])
    spacing = np.linalg.norm(np.diff(center[:, :2], axis=0), axis=1)
    step = np.median(spacing)
    grade = np.diff(center[:, 2])/np.maximum(spacing, .05)
    size = max(2, round(9/step))
    # Compare the fall into a local low with the climb out, over a short window.
    lows, _ = find_peaks(-center[:, 2], distance=max(1, round(56/step)))
    changes = []
    for i in lows:
        start, end = station[i]-24, station[i]+28
        if start < 0 or end > station[-1]:
            continue
        fall, rise = grade[i-size:i].min(), grade[i:i+size].max()
        if not (fall < -.10 and rise > .10 and rise-fall > .36):
            continue
        a, b = np.searchsorted(station, [start, end])
        pad = math.ceil(32/step)
        lo, hi = max(0, a-pad), min(len(center), b+pad)
        z = heights[a:b]
        smoothed = gaussian_filter1d(heights[lo:hi], 7.5/step, axis=0)[a-lo:b-lo]
        along = taper((station[a:b]-start)/14)*taper((end-station[a:b])/16)
        across = taper((9-abs(offsets))/6)
        after = z+(smoothed-z)*along[:, None]*across
        middle = int(np.argmin(abs(offsets)))
        new_grade = np.diff(after[:, middle])/spacing[a:b-1]
        lift = after[i-a, middle]-z[i-a, middle]
        if lift < .15 or lift > 3 or abs(new_grade).max() >= max(-fall, rise):
            continue
        changes.append((dict(index=int(i), first=int(a), last=int(b-1), lift_m=float(lift),
                             before_pct=float(max(-fall, rise)*100), after_pct=float(abs(new_grade).max()*100),
                             profile=after[:, middle].tolist()), after))
    return changes


def review(sample, terrain):
    center = np.asarray(sample['center'])
    station = distances(center)
    changes = repairs(sample, station)
    pixels = (terrain.pixels(center[:, :2]+sample['source']['source_origin_xy']) if terrain
              else center[:, :2]*[1, -1])
    offsets = np.asarray(sample['offsets'])
    wheel = np.array([np.interp([-.85, .85], offsets, row) for row in sample['heights']])
    camber = np.degrees(np.arctan(abs(wheel[:, 1]-wheel[:, 0])/1.7))
    version = uuid.uuid4().hex
    _session.update(sample=sample, station=station, changes=changes, version=version)
    return dict(version=version, width=sample['width_m'], repairs=[c for c, _ in changes],
                line=np.column_stack((pixels, station, center[:, 2], camber)).round(4).tolist())


def hills(terrain, road, source, scale):
    """Retain nearby survey elevations for visual interpolation without retaining the tile."""
    from lidar_scene import projected_basis
    basis = projected_basis(road['survey_forward'])
    xy = np.array(road['centre'])[:, :2]
    # Visit only occupied neighbourhoods even for diagonal or long, narrow stages.
    step = max(14, math.ceil(road['station'][-1]/1100))
    n = math.ceil(420/step)
    offsets = np.mgrid[-n:n+1, -n:n+1].reshape(2, -1).T
    anchors = np.unique(np.floor(xy/250).astype(int), axis=0)
    cells = np.unique((np.rint((anchors+.5)*250/step).astype(int)[:, None]+offsets).reshape(-1, 2), axis=0)
    local = cells*step
    distance = cKDTree(xy).query(local)[0]
    local = local[(distance > 16*scale+1) & (distance <= 310)]
    world = source['source_origin_xy'] + local@basis/scale
    z = probe(terrain, world)*scale-road['survey_origin'][2]
    return np.column_stack((local, z))[np.isfinite(z)].round(3).tolist()


def create(p):
    sample = _session['sample']
    station = _session['station']
    a, b = p.get('first', 0), p.get('last', len(station)-1)
    scale = p.get('scale', 1)
    reverse = p.get('reverse', False)
    name = p.get('name', '').strip()
    if not 1 <= len(name) <= 70 or any(ord(c) < 32 for c in name):
        raise ValueError('Give the route a name of 1 to 70 characters.')
    if type(scale) not in (int, float) or not 1 <= scale <= 1.5 or type(reverse) is not bool:
        raise ValueError('Choose a direction and a uniform scale from 100% to 150%.')
    if type(a) is not int or type(b) is not int or not 0 <= a < b < len(station) or b-a < 4:
        raise ValueError('Choose a continuous section of the surveyed road.')
    chosen = p.get('repairs', [])
    options = {c['index']: (c, z) for c, z in _session['changes']}
    if not isinstance(chosen, list) or any(type(i) is not int or i not in options for i in chosen):
        raise ValueError('Review the suggested repairs again.')
    heights = np.array(sample['heights'], float)
    center = np.array(sample['center'], float)
    offsets = np.array(sample['offsets'], float)
    corrections = []
    for i in sorted(set(chosen)):
        c, z = options[i]
        if c['first'] < a or c['last'] > b:
            raise ValueError('Keep the entire repair inside the selected section.')
        heights[c['first']:c['last']+1] = z
        corrections.append(dict(station_m=float(station[i]), lift_m=c['lift_m']))
    center[:, 2] = heights[:, np.argmin(abs(offsets))]
    center, heights = center[a:b+1], heights[a:b+1]
    if reverse:
        center, heights, offsets = center[::-1], heights[::-1, ::-1], -offsets[::-1]
    source = sample['source'].copy()
    source['source_origin_xy'] = (np.array(source['source_origin_xy']) + center[0, :2]).tolist()
    source['simulation_derivation'] = dict(xyz_scale=float(scale), reverse=reverse,
        source_range_m=[float(station[a]), float(station[b])], first=a, last=b, repairs=corrections)
    center[:, :2] -= center[0, :2].copy()
    key = 'lidar-'+uuid.uuid4().hex[:12]
    derived = dict(sample, id=key, name=name, source=source, center=(center*scale).tolist(),
                   offsets=(offsets*scale).tolist(), heights=(heights*scale).tolist(),
                   width_m=sample['width_m']*scale)
    import project
    from lidar_scene import build_scene
    try:
        road, _ = build_scene(derived, decorate=False)
    except ValueError as exc:
        raise ValueError(f'{exc} Adjust the guide around tight bends, narrow the road or trim that section.') from exc
    if road['station'][-1] < 80:
        raise ValueError('Keep at least 80 m for the approach, timing and runoff.')
    if _session['terrain']:
        road['survey_hills'] = hills(_session['terrain'], road, source, scale)
    return imported_track._store(key, name, 'full', dict(sample=derived, road=road, source_metadata=source))


def dispatch(method, p):
    with _lock:
        if method == 'survey.open':
            _session.clear()
            token = uuid.uuid4().hex
            if 'id' in p:
                entry, meta, sample, _ = imported_track.read_starter(p['id'])
                sample['source'] = meta['source']
                _session.update(token=token, terrain=None)
                return dict(token=token, name=entry['name'], route=review(sample, None))
            terrain, source = read(p.get('paths'))
            if terrain:
                source = dict(source, preview_png=shade(terrain.values, terrain.scale))
            preview = source.pop('preview_png')
            _session.update(token=token, terrain=terrain, source=source)
            return dict(token=token, source=source, preview=preview)
        if not _session or p.get('token') != _session['token']:
            raise ValueError('The survey changed. Open the source again.')
        if method == 'survey.close':
            _session.clear()
            return {}
        terrain = _session['terrain']
        if method == 'survey.inspect_guide' and terrain:
            return guide_report(terrain, p['path'])
        if method == 'survey.guide' and terrain:
            return guide(terrain, p['path'])
        if method == 'survey.fit' and terrain:
            _session.pop('version', None)
            return review(fit(terrain, _session['source'], p), terrain)
        if method == 'survey.create' and p.get('version') and p['version'] == _session.get('version'):
            result = create(p)
            _session.clear()
            return result
        raise ValueError('Review the fitted road before opening a new track.')
