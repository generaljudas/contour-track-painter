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
from survey_source import guide, inspect_guide, probe, read, read_gpx, shade
from survey_ground import CloudGrid, Conversion, READ_ERRORS, coverage, diagnose, inspect_native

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


def corridor(terrain, line):
    offsets = np.arange(-16., 17.)
    xy = line[:, None, :] + normals(line)[:, None, :]*offsets[:, None]
    heights = probe(terrain, xy)
    return heights, xy


def gap_info(terrain, line, heights, xy):
    bad = ~np.isfinite(heights)
    indexes = np.flatnonzero(bad.any(axis=1))
    if not len(indexes):
        return None
    index = indexes[0]
    across = np.flatnonzero(bad[index])
    at = int(across[np.argmin(abs(across-16))])
    pos = terrain.pixels(xy[index, at])
    edge = bool(np.any(pos < 0) or np.any(pos > [terrain.width-1, terrain.height-1]))
    side = 'on the guide' if at == 16 else f'{abs(at-16)} m to the {"left" if at > 16 else "right"}'
    station = distances(line)
    count = int(1+np.sum(np.diff(indexes) > 1))
    end = np.flatnonzero(np.diff(indexes) > 1)
    last = indexes[end[0]] if len(end) else indexes[-1]
    return dict(at_m=round(station[index]), until_m=round(station[last]), side=side,
                kind='edge' if edge else 'NoData', gaps=count, pixel=pos.tolist())


def gap_message(gap):
    problem = 'the edge of the survey' if gap['kind'] == 'edge' else 'a hole in the elevation grid'
    return (f"Missing ground near {gap['at_m']} m, {gap['side']} at {problem}. "
            "Move the guide or add tiles to leave 16 m on both sides.")


def overlaps(line, station, width):
    """Advisory only. Bound the neighbour search even for dense repeated laps."""
    _, near = cKDTree(line).query(line, k=min(24, len(line)), distance_upper_bound=width)
    keep = near < len(line)
    near = np.minimum(near, len(line)-1)
    separated = station[:, None]-station[near] > max(2*width, 12.)
    # For a preview ending at j, omit any earlier pavement closer than
    # one road width. A prefix maximum gives the longest remaining slice.
    cut = np.where(keep & separated, near+1, 0).max(axis=1)
    found = np.flatnonzero(cut)
    if not len(found):
        return None, cut
    j = found[0]
    return dict(at_m=round(station[j]), earlier_m=round(station[cut[j]-1]), width_m=width), cut


def overlap_message(overlap):
    return (f"Possible overlap near {overlap['at_m']} m with the line at {overlap['earlier_m']} m. "
            f"Those stretches come within the {overlap['width_m']:g} m driving width. Check for a return leg or crossing.")


def continuous_slices(covered, station, cut):
    edges = np.flatnonzero(np.diff(np.r_[False, covered, False]))
    for a, b in edges.reshape(-1, 2):
        starts = np.maximum(a, np.maximum.accumulate(cut[a:b]))
        if starts[-1] == a:
            yield a, b-1
            continue
        end = int(np.argmax(station[a:b]-station[starts]))
        longest = starts[end], a+end
        opening = a, a+int(np.flatnonzero(starts > a)[0])-1
        finish = starts[-1], b-1
        yield from dict.fromkeys([longest, opening, finish])


def inspect_width(p):
    width = p.get('width_m', 4.2)
    if type(width) not in (float, int) or not 2 <= width <= 12:
        raise ValueError('Choose a driving width between 2 and 12 metres.')
    return width


def guide_report(terrain, path, width=4.2):
    """Check the curved guide, including the shoulders and possible return legs."""
    report = inspect_guide(terrain, path)
    report['width_m'] = width
    options = []
    for section in report['choices']:
        try:
            line = resample(terrain.world(np.asarray(section['points'])))
            heights, xy = corridor(terrain, line)
            gap = gap_info(terrain, line, heights, xy)
            station = distances(line)
            overlap, cut = overlaps(line, station, width)
        except ValueError as error:
            section['warning'] = str(error)
        else:
            if overlap:
                section.update(overlap=overlap, warning=overlap_message(overlap))
                index = min(len(line)-1, np.searchsorted(station, overlap['at_m']))
                section['pixel'] = terrain.pixels(line[index]).tolist()
            if gap:
                section.update(gap=gap, warning=gap_message(gap))
            if gap or overlap:
                # Keep the original for manual adjustment. Recheck the actual
                # spline of each shorter proposal before calling it covered.
                covered = np.isfinite(heights).all(axis=1)
                for a, b in continuous_slices(covered, station, cut):
                    for margin in (0, 1, 3, 6):
                        lo, hi = a+margin, b-margin
                        if hi <= lo or not 80 <= station[hi]-station[lo] <= 29000:
                            break
                        keep = np.linspace(lo, hi, min(hi-lo+1, 10000), dtype=int)
                        pixels = terrain.pixels(line[keep])
                        try:
                            trimmed = resample(terrain.world(pixels))
                            d = distances(trimmed)
                            if (not np.isfinite(corridor(terrain, trimmed)[0]).all()
                                    or overlaps(trimmed, d, width)[0]):
                                continue
                        except ValueError:
                            continue
                        if d[-1] >= 80:
                            options.append(dict(segment=section['segment'], start_m=round(station[lo]),
                                                parentFirst=section['first'], parentLast=section['last'],
                                                after_gap=bool(section['after_gap'] or not covered[:lo].all()),
                                                before_gap=bool(section['before_gap'] or not covered[hi+1:].all()),
                                                length=round(float(d[-1]), 1), points=pixels.tolist()))
                        break
        options.append(section)
    options.sort(key=lambda c: (bool(c.get('warning')), -c['length']))
    report['available'] += len(options)-len(report['choices'])
    report['choices'] = options[:20]
    report['counts']['warnings'] = sum(bool(c.get('warning')) for c in options)
    if report['counts']['warnings']:
        report['clean'] = False
        report['warning'] = next(c['warning'] for c in options if c.get('warning'))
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


def route_pixels(terrain, p, minimum=2):
    pixels = np.asarray(p.get('route_pixels'), float)
    if (pixels.ndim != 2 or pixels.shape[1] != 2 or not minimum <= len(pixels) <= 10000
            or not np.isfinite(pixels).all() or np.any(pixels < 0)
            or np.any(pixels > [terrain.width-1, terrain.height-1])):
        raise ValueError('Mark at least two points within the survey.')
    return pixels


def inspect_line(terrain, p):
    # No terrain fit, stage mutation or approval. Use the same controls as
    # Review road, including any hand edits since opening the GPX.
    width = inspect_width(p)
    line = resample(terrain.world(route_pixels(terrain, p)))
    station = distances(line)
    heights, xy = corridor(terrain, line)
    gap = gap_info(terrain, line, heights, xy)
    overlap, _ = overlaps(line, station, width)
    result = dict(length=round(float(station[-1]), 1), width_m=width)
    if gap:
        result.update(warning=gap_message(gap), gap=gap)
    elif overlap:
        index = min(len(line)-1, np.searchsorted(station, overlap['at_m']))
        result.update(warning=overlap_message(overlap), overlap=overlap,
                      pixel=terrain.pixels(line[index]).tolist())
    else:
        # Mirror the Review road limits before an author leaves the map.
        # On the 1 m lateral samples, linear interpolation to ±0.85 m
        # gives the same wheel-to-wheel gradient as the adjacent samples.
        bank = np.degrees(np.arctan(abs(heights[:,17]-heights[:,15])/2))
        grade = np.r_[0., abs(np.diff(heights[:,16]))*100/np.diff(station)]
        score = np.maximum(bank/12, grade/30)
        index = int(score.argmax())
        if score[index] > 1:
            label = (f'{bank[index]:.1f}° cross slope' if bank[index]/12 >= grade[index]/30
                     else f'{grade[index]:.1f}% grade')
            result.update(steep=dict(at_m=round(station[index]), label=label),
                          pixel=terrain.pixels(line[index]).tolist())
    return result


def trim_trace_ends(points, terrain):
    """An unmarked search can stop partway into a ditch or at a tile edge.

    If the editable spline would show a high-risk curvature jump within 36 m
    of a free end, step back to a supported knot. Never move a user's marks.
    """
    xy = terrain.world(points)
    for _ in range(3):
        line = resample(xy)
        v = np.diff(line, axis=0)
        d = np.linalg.norm(v, axis=1)
        a, b = v[:-1], v[1:]
        divisor = d[:-1]*d[1:]*np.linalg.norm(a+b, axis=1)
        if np.min(divisor) < 1e-9:
            break
        # Match bendWarnings in survey_curve.js, in inverse square metres.
        curvature = 2*(a[:,0]*b[:,1]-a[:,1]*b[:,0])/divisor
        high = np.abs(np.diff(curvature))/d[1:-1] > .01
        if not high.any():
            break
        station, knots = distances(line), distances(xy)
        hot = station[2:-1][high]
        start, finish = hot[hot < 36], station[-1]-hot[hot > station[-1]-36]
        left = start.max()+4 if len(start) else 0
        right = finish.max()+4 if len(finish) else 0
        if not (left or right) or knots[-1]-left-right < 108:
            break
        keep = (knots >= left) & (knots <= knots[-1]-right)
        xy, points = xy[keep], points[keep]
    return points


def suggest_road(terrain, p):
    """Try the spline that Review road will actually sample, not the search pixels."""
    from survey_trace import suggestions, DEFAULT_SNAP, NO_ROAD, NO_JOIN
    width = inspect_width(p)
    snap_m = p.get('snap_m', DEFAULT_SNAP)
    if type(snap_m) not in (int, float) or not DEFAULT_SNAP <= snap_m <= 40:
        raise ValueError('Choose a search tolerance between 14 and 40 metres.')
    guide = route_pixels(terrain, p, 1) if 'route_pixels' in p else np.empty((0, 2))

    def validate(points):
        try:
            if not len(guide):
                points = trim_trace_ends(points, terrain)
            line = resample(terrain.world(points))
            station = distances(line)
            if not 80 <= station[-1] <= 29000:
                return None
            heights, _ = corridor(terrain, line)
            if not np.isfinite(heights).all() or overlaps(line, station, width)[0]:
                return None
            # With no endpoints to corroborate it, a narrow bench could be
            # a ditch rim, levee or footpath. Look for a consistently broad
            # tread. A pair of marks can still guide a narrower dirt route.
            if len(guide) < 2:
                relief = np.abs(heights[:,13:20]-heights[:,16:17]).max(axis=1)
                # An almost level shelf with the terrain on the same side
                # of it at both edges is also common around ponds and fields.
                left, right = heights[:,2]-heights[:,16], heights[:,30]-heights[:,16]
                level_rim = np.ptp(heights[:,16]) < 1 and np.mean(left*right < 0) < .5
                if level_rim or np.percentile(relief, 90) > .32:
                    return None
            slope = np.abs(np.diff(heights[:,16])/np.diff(station))
            bank = np.abs(heights[:,17]-heights[:,15])/2
            # Sample the chosen width exactly. Rounding the two half-widths of a
            # 4.2 m road up to 3 m can put both probes on the cut banks.
            lateral = normals(line)
            edge = lateral * (width/2)
            across = np.abs(probe(terrain, line+edge)-probe(terrain, line-edge))/width
            if (not np.isfinite(across).all() or np.percentile(slope,95) > .19 or np.max(slope) > .38 or
                    np.percentile(bank,95) > .16 or np.max(bank) > .42 or
                    np.percentile(across,95) > .20 or np.max(across) > .45):
                return None
            change = np.linalg.norm(np.diff(lateral, axis=0), axis=1)/np.diff(station)
            if change.max()*width/2 >= .85:
                return None
        except ValueError:
            return None
        choice = dict(points=points.tolist(), length=round(float(station[-1]), 1),
                      rise=round(float(heights[-1,16]-heights[0,16]), 1),
                      # Match the 1.5 m spline sampling in guideCurve. A cut can
                      # climb even when the end of the original is downhill.
                      elevation_m=np.round(heights[:,16].astype(float), 2).tolist())
        if len(guide):
            offset = cKDTree(line).query(terrain.world(guide))[0].max()
            if offset > snap_m:
                return None
            choice['offset'] = round(float(offset), 1)
        return choice

    choices = list(suggestions(terrain, guide, p.get('bounds'), snap_m, width, validate))
    if len(guide):
        choices = sorted(choices, key=lambda c: c['offset'])[:1]
    choices.sort(key=lambda c: -c['length'])
    if choices:
        # A short nearby terrace is rarely a useful alternative to a long road.
        choices = [c for c in choices if c['length'] >= min(250., .2*choices[0]['length'])]
    return dict(choices=choices[:3], message='' if choices else NO_JOIN if len(guide) else NO_ROAD)


def fit(terrain, source, p):
    if p.get('lidar_confirmed') is not True:
        raise ValueError('Confirm this is LiDAR-derived ground with elevations in metres.')
    width = inspect_width(p)
    pixels = route_pixels(terrain, p)
    xy = resample(terrain.world(pixels))
    assisted = p.get('follow', True)
    if type(assisted) is not bool:
        raise ValueError('Choose whether to follow the road bench.')
    if assisted:
        xy = follow_bench(terrain, xy, width)
    offsets = np.arange(-16., 17.)
    heights, samples = corridor(terrain, xy)
    gap = gap_info(terrain, xy, heights, samples)
    if gap:
        if assisted:
            original = resample(terrain.world(pixels))
            if np.isfinite(corridor(terrain, original)[0]).all():
                raise ValueError(gap_message(gap) + ' The original guide has coverage. Turn off Follow flatter ground nearby and review again.')
        raise ValueError(gap_message(gap))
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


def prepare_ground(p):
    """Keep the current terrain, guide report and any fitted road until acceptance."""
    cloud = _session.get('cloud')
    recording = _session.get('recording')
    prior = _session['terrain']
    details = {}
    next_plan = None
    if 'grid_m' in p or 'measured_only' in p:
        if cloud is None or not prior or p.get('height_unit') is not None:
            raise ValueError('Choose a usable classified cloud. Check height units separately from grid size.')
        original = _session['source']
        spacing = p.get('grid_m', original['resolution_m'][0])
        measured = p.get('measured_only', original['cloud_grid']['measured_only'])
        width = inspect_width(p)
        trace = p.get('trace') is True
        controls = prior.world(route_pixels(prior, p, 1 if trace else 2)) if 'route_pixels' in p else None
        plan = cloud
        terrain, source, next_plan = cloud.prepare(original, spacing, measured)
        if 'area' in original:
            source['area'] = original['area']
        if terrain.epsg != prior.epsg or not np.array_equal(terrain.offset, prior.offset):
            raise ValueError('The grid origin or projection changed. Open the point cloud again.')
        if controls is not None:
            points = terrain.pixels(controls)
            if np.any(points < 0) or np.any(points > [terrain.width-1, terrain.height-1]):
                raise ValueError('The current guide is too close to the edge for this spacing. Keep the finer grid.')
            if len(points) >= 2:
                details['line'] = inspect_line(terrain, dict(route_pixels=points, width_m=width))
        if trace and spacing <= 2:
            # Re-run the last search over the same real-world view. The old
            # terrain remains active until the user accepts this grid.
            request = dict(width_m=width)
            if 'bounds' in p:
                request['bounds'] = terrain.pixels(prior.world(p['bounds']))
            if controls is not None:
                request.update(route_pixels=points)
                if 'snap_m' in p:
                    request['snap_m'] = p['snap_m']
            try:
                details['search'] = suggest_road(terrain, request)
            except ValueError as error:
                details['search'] = dict(choices=[], message=str(error))
        if recording:
            details['report'] = guide_report(terrain, recording, width)
    else:
        plan = _session.get('conversion')
        if not plan:
            raise ValueError('There is no pending height or coordinate conversion for this source.')
        terrain, source = plan.prepare(p.get('height_unit'))
        source = dict(source, coverage=coverage(terrain), height_unit='metres')
        if isinstance(plan, Conversion) and plan.kind == 'cloud':
            cloud = CloudGrid.open(plan.path, plan)
    preview = shade(terrain.values, terrain.scale)
    revision = uuid.uuid4().hex
    next_state = dict(terrain=terrain, source=source, conversion=next_plan, cloud=cloud, recording=recording,
                      browser=_session.get('browser'))
    _session['candidate'] = revision, plan, next_state
    return dict(revision=revision, source=source, preview=preview, **details)


def browser_area(browser, p, method):
    """Scouting and previewing other areas leave the current guide and fit live."""
    from survey_browser import NoGround
    search = method == 'survey.search_area'
    if not search:
        # Another preview attempt supersedes the last one even if the new
        # area has no ground or the two marks cannot be joined.
        _session.pop('candidate', None)
    try:
        if method == 'survey.open_area' and p.get('whole') is True:
            terrain, source, plan, cloud = browser.whole()
        else:
            terrain, source, plan = browser.read_area(p.get('bounds'))
            cloud = browser.area_cloud(source['area'])
    except NoGround:
        if search:
            return dict(choices=[], empty=True)
        raise
    if search:
        return suggest_road(terrain, dict(width_m=inspect_width(p)))
    state = dict(browser=browser, terrain=terrain, source=source, conversion=plan, cloud=cloud)
    if method == 'survey.preview_area':
        result = {}
        if p.get('trace') is True:
            hints = {key: p[key] for key in ('route_pixels', 'snap_m', 'width_m') if key in p}
            result = suggest_road(terrain, hints)
            if not result['choices']:
                if (len(hints.get('route_pixels', [])) == 2 and
                        40 <= distances(terrain.world(hints['route_pixels']))[-1] <= 29_000):
                    check = inspect_line(terrain, hints)
                    if (check.get('gap') or {}).get('kind') == 'NoData':
                        result['message'] = ('I couldn’t connect A and B. There’s a gap in the ground along the '
                                             'straight line between them. Pick a shorter section or open the area to adjust the line.')
                if cloud and source['coverage']['missing']:
                    result['message'] += ' Open the area to try a 2 m grid.'
                return result
        preview = shade(terrain.values, terrain.scale)
        revision = uuid.uuid4().hex
        _session['candidate'] = revision, browser, state
        return dict(revision=revision, source=source, preview=preview, **result)
    preview = shade(terrain.values, terrain.scale)
    token = uuid.uuid4().hex
    _session.clear()
    _session.update(token=token, **state)
    return dict(token=token, source=source, preview=preview)


def close_session():
    if _session.get('browser'):
        _session['browser'].close()
    _session.clear()


def dispatch(method, p):
    with _lock:
        if method == 'survey.open':
            close_session()
            token = uuid.uuid4().hex
            if 'id' in p:
                entry, meta, sample, _ = imported_track.read_starter(p['id'])
                sample['source'] = meta['source']
                _session.update(token=token, terrain=None)
                return dict(token=token, name=entry['name'], route=review(sample, None))
            paths = p.get('paths')
            assist = p.get('assist') is True
            plan = None
            if p.get('browse'):
                from survey_browser import open_browser
                browser = open_browser(paths, p['browse'])
                if browser:
                    _session.update(token=token, browser=browser, terrain=None)
                    try:
                        return dict(token=token, **browser.overview())
                    except Exception:
                        close_session()
                        raise
            try:
                terrain, source = read(paths)
            except READ_ERRORS as error:
                if not (assist and isinstance(paths, list) and 1 <= len(paths) <= 32 and
                        all(isinstance(f, str) for f in paths)):
                    raise
                # The normal reader remains strict. A blocked source can only
                # be inspected, replaced, or converted in this transient session.
                reason = str(error) if isinstance(error, ValueError) else 'Check the original survey file.'
                terrain, source = None, dict(view_only=reason)
            if terrain:
                if assist:
                    source, plan = inspect_native(paths, terrain, source)
                if source.get('view_only'):
                    terrain, preview = None, None
                else:
                    preview = shade(terrain.values, terrain.scale)
            else:
                preview = source.pop('preview_png', None)
                if assist:
                    advice, plan = diagnose(paths, source['view_only'], source)
                    source.update(advice=advice, view_only=advice['summary'])
                    source.setdefault('filename', '')
            cloud = CloudGrid.open(paths[0]) if assist and terrain and source.get('cloud_grid') else None
            _session.update(token=token, terrain=terrain, source=source, conversion=plan, cloud=cloud)
            return dict(token=token, source=source, preview=preview)
        if not _session or p.get('token') != _session['token']:
            raise ValueError('The survey changed. Open the source again.')
        if method == 'survey.close':
            close_session()
            return {}
        browser = _session.get('browser')
        if browser and method == 'survey.overview':
            try:
                return dict(token=_session['token'], **browser.overview())
            except Exception:
                close_session()
                raise
        if browser and method == 'survey.map_detail':
            return browser.map_detail(p.get('bounds'))
        if browser and method in ('survey.search_area', 'survey.preview_area', 'survey.open_area'):
            return browser_area(browser, p, method)
        terrain = _session['terrain']
        if method == 'survey.prepare_ground':
            _session.pop('candidate', None)
            return prepare_ground(p)
        if method == 'survey.use_ground':
            ready = _session.get('candidate')
            if not ready or p.get('revision') != ready[0]:
                raise ValueError('The ground preview changed. Preview the conversion again.')
            ready[1].verify()
            if browser:
                browser.verify()
            token = uuid.uuid4().hex
            _session.clear()
            _session.update(token=token, **ready[2])
            return dict(token=token)
        if method == 'survey.suggest_road' and terrain:
            return suggest_road(terrain, p)
        if method == 'survey.inspect_line' and terrain:
            return inspect_line(terrain, p)
        if method == 'survey.inspect_guide' and terrain:
            _session.pop('candidate', None)
            _session.pop('recording', None)
            recording = read_gpx(p['path'])
            result = guide_report(terrain, recording, inspect_width(p))
            if _session.get('cloud'):
                _session['recording'] = recording
            return result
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
