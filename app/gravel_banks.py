"""Local deposits of loose surface gravel. The driving mesh stays unchanged."""
import math

import numpy as np
from scipy.spatial import cKDTree

from habitat import noise, smooth

MATERIAL = '/Game/Props/GreeceProps/GreRoadsideGravelMounds/MI_GreElatiaRoadsideGravelMounds'
PITCH = .37
COLUMNS = 11


def _reserved(placed, layout):
    from greece_soft_fill import PREFIX

    xy = [[p['x'], p['y']] for p in placed if not p['id'].startswith(PREFIX)]
    if xy:
        yield cKDTree(xy), .85
    if layout:
        for k, r in [('people', .8), ('marshals', .5), ('runners', 6.), ('signs', .6)]:
            if layout[k]:
                yield cKDTree(np.asarray(layout[k])[:, :2]), r
        if layout['tape']:
            stations = []
            for a, b in np.asarray(layout['tape'])[:, :, :2]:
                stations.extend(np.linspace(a, b, 2+math.ceil(np.linalg.norm(b-a)/.5)))
            yield cKDTree(stations), .44


def _sample(road, s, sign, extra):
    i, t = road._rows(s)
    centre = road.track.points[i]*(1.-t[:, None])+road.track.points[i+1]*t[:, None]
    right = road.right[i]*(1.-t[:, None])+road.right[i+1]*t[:, None]
    right *= sign/np.maximum(np.linalg.norm(right, axis=1, keepdims=True), 1.e-9)
    edge = np.interp(s, road.station, road.width)*.5+extra
    return centre, right, edge


def _run_mask(road, xy, s, width, extra):
    """Reject a pinch or a crossing before generating any faces."""
    a, b, middle = (xy[:, i] for i in (0, -1, COLUMNS//2))
    ok = np.ones(len(s), bool)
    for edge in (a, b):
        # Check between stations too. The chord along the inside toe can
        # cut across a driving edge on a sharply hooked return.
        for t in (0., .5):
            station, _, _, clear = road._project(
                (1.-t)*edge+t*np.roll(edge, -1, axis=0), sorted_candidates=True)
            safe = (clear > extra+.025) & (abs(station-s) < 4.)
            ok &= safe
            if t:
                ok[1:] &= safe[:-1]
    da, db = np.diff(a, axis=0), np.diff(b, axis=0)
    along = np.linalg.norm(np.diff(middle, axis=0), axis=1)
    bad = ((along < .20) | (along > .78) | (np.sum(da*db, axis=1) < .032)
           | (np.abs(np.diff(width)) > .12))
    ok[:-1] &= ~bad
    ok[1:] &= ~bad
    return ok


def _segments(mask):
    starts, stops = np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2).T
    for start, stop in zip(starts, stops):
        if stop-start >= 32:
            yield slice(start, stop)


def _strip(rows, first):
    index = np.arange(rows*COLUMNS).reshape(rows, COLUMNS)+first
    a, b, c, d = (v.ravel() for v in (index[:-1, :-1], index[1:, :-1],
                                      index[:-1, 1:], index[1:, 1:]))
    return np.vstack((np.column_stack((a, b, c)), np.column_stack((c, b, d))))


def _support(sections, fitted=None):
    """Only the actual road, shoulder and connected verge can support a bank."""
    from camber_scenery import Ground
    from cook import arrays

    tri, delta = [], []
    for index, part in enumerate(sections[:3]):
        v, f, _ = arrays(part)
        tri.append(v[f]/100.)
        if fitted is None:
            delta.append(np.zeros(f.shape))
        else:
            after, faces, _ = arrays(fitted[index])
            if not np.array_equal(faces, f) or not np.array_equal(after[:, :2], v[:, :2]):
                raise ValueError('Expected identical road triangles after banking.')
            delta.append((after[f, 2]-v[f, 2])/100.)
    result = Ground.__new__(Ground)
    result._index(np.vstack(tri), np.vstack(delta), whole_route=True)
    return result


def _deposits(road, gates, support, origin, reserved, extra):
    """Build short, intermittent raised edges along the length of either shoulder."""
    s = np.arange(gates[0]+40., gates[-1]-40., PITCH)
    if len(s) < 40:
        return
    across = np.linspace(-1., 1., COLUMNS)
    for sign in (-1, 1):
        centre, outward, edge = _sample(road, s, sign, extra)
        field = np.column_stack([s, np.full(len(s), sign*180.)])
        slow = noise(field, 68., 65)
        variation = noise(field, 9., 236)
        # Keep the buried toe close to the loose edge. A fixed centre creates
        # a second parallel path whenever the width narrows on a downhill bank.
        width = 1.39+.30*variation+.16*noise(field, 3.7, 23)
        toe = .073+.026*noise(field, 7., 287)+.015*noise(field, 3., 83)
        radius = edge+toe+width*.5
        dist = radius[:, None]+across*width[:, None]*.5
        xy = centre[:, None, :2]+dist[:, :, None]*outward[:, None, :]
        take = _run_mask(road, xy, s, width, extra)
        for tree, margin in reserved:
            take &= tree.query(xy[:, COLUMNS//2])[0] > width*.5+margin+.43
        # Avoid regular ribbons on both sides. Vary the active length, crest
        # height and cross section at independent scales.
        take &= slow+.18*variation > .15
        take[[0, -1]] = False
        for span in _segments(take):
            points = np.empty((len(xy[span]), COLUMNS, 3))
            points[:, :, :2] = xy[span]+origin[:2]
            points[:, :, 2] = centre[span, None, 2]+origin[2]
            gap = np.empty(points.shape[:2])
            support.offsets(points.reshape(-1, 3), gaps=gap.ravel())
            points[:, :, 2] -= gap
            grade = np.abs(np.diff(points[:, :, 2], axis=1)).max(axis=1)*(COLUMNS-1)/width[span]
            viable = np.isfinite(gap).all(axis=1) & (grade < .59)
            for piece in _segments(viable):
                p = points[piece].copy()
                length = len(p)
                v = np.arange(length)
                fade = smooth(np.minimum(v, length-1-v)*PITCH/5.)
                f = field[span][piece]
                # The steeper side of the deposit faces the wheels. Vary the
                # crest independently of the outside edge and let parts of it
                # disappear into the underlying gravel between sections.
                crest = .112+.071*noise(f, 10., 443)+.063*noise(f, 2.5, 665)
                crest += .031*noise(f, 1.08, 506)
                fade *= .42+.58*smooth((noise(f, 6.2, 704)+.57)/.66)
                peak = (.284+.070*noise(f, 4.2, 211)+.040*noise(f, 1.65, 288))[:, None]
                delta = (across+1.)*.5-peak
                x = delta/np.where(delta < 0., peak, 1.-peak)
                shape = np.clip(1.-x*x, 0., 1.)**1.25
                rough = noise(p[:, :, :2].reshape(-1, 2), .38, 917).reshape(length, COLUMNS)
                # Intersect the ground sooner on the lane side so that a line
                # of bare earth cannot separate a bank from the loose gravel.
                depth = .095-.046*fade[:, None]*(1.-smooth(delta/.28))
                rise = -depth+fade[:, None]*shape*(crest[:, None]+depth+.047*rough)
                if np.count_nonzero(rise.max(axis=1) > .04) < 8:
                    continue
                p[:, :, 2] += rise
                uv = np.empty((length, COLUMNS, 2))
                uv[:, :, 0] = .28+.26*across*sign
                run = np.linalg.norm(np.diff(p[:, COLUMNS//2], axis=0), axis=1)
                uv[:, :, 1] = np.r_[0., np.cumsum(run)][:, None]/3.51
                yield p, uv, s[span][piece], sign


def _surface(world, faces, uv):
    """Shade the new surface only. Indices here are in local upward winding."""
    from procmesh import write_section

    a, b, c = world[faces].transpose(1, 0, 2)
    up = np.cross(b-a, c-a)
    normals = np.zeros_like(world)
    for col in faces.T:
        np.add.at(normals, col, up)
    # A camber-only edit may start from the earlier nine-column deposit.
    row = np.flatnonzero(uv[:, 1] != uv[0, 1])
    if not len(row) or row[0] not in (9, COLUMNS) or len(world) % row[0]:
        raise ValueError('Unexpected gravel bank row width.')
    columns = int(row[0])
    tangent = np.gradient(world.reshape(-1, columns, 3), axis=1).reshape(-1, 3)
    tangent *= np.sign(np.gradient(uv[:, 0].reshape(-1, columns), axis=1)).reshape(-1, 1)
    return write_section(world, faces, source_uv=np.stack((uv, uv), axis=1),
                         source_normals=normals, source_tangents=tangent,
                         source_colors=np.full(len(world), 0xffffffff, dtype=np.uint32))


def _outcrops(road, gates, support, origin, reserved, extra):
    """Fit occasional bedrock to a rising verge. Stay clear of every lane."""
    from gravel_marks import OUTCROP

    rng = np.random.default_rng(13891)
    centre = gates[0]+rng.uniform(80., 155.)
    while centre < gates[-1]-64.:
        # Prefer one short cluster on the rising side of a cut. Where the
        # ground falls away or has a sharp crease, leave the gravel alone.
        candidates = []
        for side in (-1, 1):
            for i in range(2):
                s = centre+11.6*i
                run, width = rng.uniform(7., 10.4), rng.uniform(1.7, 2.48)
                offset, curve = rng.uniform(1.57, 2.18), rng.uniform(-7., 6.)
                samples = s+np.linspace(-.5, .5, 9)*run
                c, out, edge = _sample(road, samples, side, extra)
                chord = c[-1, :2]-c[0, :2]
                distance = np.linalg.norm(chord)
                if distance < .93*run:
                    continue
                along = chord/distance
                normal = np.array([-along[1], along[0]])
                normal *= np.sign(out[4] @ normal)
                xy = (c[4, :2]+normal*(edge[4]+offset)+(samples-s)[:, None]*along)
                grid = xy[:, None, :]+np.array([-.5, 0., .5])[None, :, None]*width*normal
                world = np.empty((9, 3, 3))
                world[:, :, :2] = grid+origin[:2]
                world[:, :, 2] = c[:, None, 2]+origin[2]
                footprint = grid.reshape(-1, 2)
                station, branch, _, clear = road._project(footprint, sorted_candidates=True)
                if (np.min(clear) < extra+.34 or np.any(branch != side)
                        or np.max(abs(station.reshape(9, 3)-samples[:, None])) > 3.
                        or any(tree.query(footprint)[0].min() < margin+.82 for tree, margin in reserved)):
                    continue
                gap = np.empty((9, 3))
                support.offsets(world.reshape(-1, 3), gaps=gap.ravel())
                if not np.isfinite(gap).all():
                    continue
                z = world[:, :, 2]-gap
                height = z.mean()
                slope = (samples-s) @ (z.mean(axis=1)-height)/np.sum((samples-s)**2)
                error = abs(z-height-(samples-s)[:, None]*slope)
                gain = (z[:, -1]-z[:, 0]).mean()
                if gain < .018 or abs(slope) > .32 or error.max() > .36:
                    continue
                mark = dict(station=float(s), position=np.r_[xy[4], height-origin[2]],
                            material=OUTCROP, curve=curve, force=2., priority=0,
                            length=run*math.hypot(1., slope), width=width,
                            heading=math.atan2(*along[::-1]), grade=math.atan(slope))
                candidates.append((gain, side, mark))
        if candidates:
            best = max(candidates, key=lambda item: item[0])[1]
            for _, direction, mark in candidates:
                if direction == best:
                    yield mark
        centre += rng.uniform(204., 322.)


def _deposit_offset(extra):
    # Joined sketch gravel fades across two metres centred on the selected
    # extension. Seat the deposit at the start of that blend. Its buried
    # lip takes about 20 cm to emerge. A separate strip beyond the fade
    # leaves a narrow line of grass between loose and compacted gravel.
    return max(0., extra-1.20)


def append(forward, track, gates, fit, placed, layout, extra, report):
    from cook import component
    from dune_surround import append_section
    from goldhill_bend_native import with_dependencies
    from greece_soft_fill import _RoadProfiles
    from native import add_materials
    from project import game
    from stagegen.extract.zen import Package

    pk = Package(forward)
    index, _, sections, *_ = component(pk, True)
    support = _support(sections)
    road = _RoadProfiles(track, measure=False)
    origin = np.asarray(fit['origin_ue_m'])
    blocked = list(_reserved(placed, layout))
    outcrops = list(_outcrops(road, gates, support, origin, blocked, extra))
    xyz, uv, faces, runs = [], [], [], []
    first = 0
    for p, coords, s, side in _deposits(road, gates, support, origin, blocked, _deposit_offset(extra)):
        tri = _strip(len(p), first)
        x = p.reshape(-1, 3)
        a, b, c = x[tri-first].transpose(1, 0, 2)
        normal = np.cross(b-a, c-a)
        if np.min(np.abs(normal[:, 2])) < .01 or np.any(normal[:, 2]*normal[0, 2] <= 0.):
            continue
        faces.append(tri if normal[0, 2] > 0 else tri[:, [0, 2, 1]])
        xyz.append(x)
        uv.append(coords.reshape(-1, 2))
        runs.append([round(s[0], 2), round(s[-1], 2), side])
        first += len(x)
    if not runs:
        return forward, outcrops
    fs = game()
    extended, added = add_materials(pk, fs, [MATERIAL])
    extended = with_dependencies(extended, {index: [added[MATERIAL]]})
    points, tri = np.vstack(xyz), np.vstack(faces)
    _bury(points, tri, support)
    world = points*100.
    section = _surface(world, tri, np.vstack(uv))
    result = append_section(extended, section, world, tri, MATERIAL, added[MATERIAL])
    report.update(gravel_banks_m=runs, gravel_bank_section=len(sections), gravel_bank_faces=len(tri))
    return result, outcrops


def _rims(points, triangles, support):
    edges = np.sort(triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    pairs, n = np.unique(edges, axis=0, return_counts=True)
    rim = pairs[n == 1]
    # Sample lifted chords as well as vertices at the two buried ends.
    blend = np.arange(9)/9.
    a, b = points[rim].transpose(1, 0, 2)
    samples = a[:, None, :]+(b-a)[:, None, :]*blend[None, :, None]
    gaps = np.empty(samples.shape[:2])
    support.offsets(samples.reshape(-1, 3), gaps=gaps.ravel())
    if not np.isfinite(gaps).all():
        raise ValueError('A gravel bank extends beyond the shoulder.')
    return rim, gaps


def _bury(points, faces, support):
    rim, gaps = _rims(points, faces, support)
    depth = gaps.max(axis=1)+.03
    if depth.max() > 0.:
        drop = np.zeros(len(points))
        for column in rim.T:
            np.maximum.at(drop, column, depth)
        points[:, 2] -= drop


def _lane_contacts(points, rim, lane):
    """Check the final lane triangles as well as the design centreline."""
    middle = points[rim].mean(axis=1)
    probes = np.vstack((points, middle))
    gaps = np.empty(len(probes))
    lane.offsets(probes, gaps=gaps)
    return int(np.isfinite(gaps).sum())


def test_rims(raw):
    from cook import arrays, component
    from native import import_path
    from stagegen.extract.zen import Package

    pk = Package(raw)
    _, _, sections, _, _, refs, _ = component(pk, True)
    if import_path(pk, refs[-1]) != MATERIAL:
        raise ValueError('Missing gravel bank material.')
    support = _support(sections)
    world, faces, _ = arrays(sections[-1])
    rim, gaps = _rims(world/100., faces, support)
    contacts = _lane_contacts(world/100., rim, _support(sections[:1]))
    rise = np.empty(len(world))
    support.offsets(world/100., gaps=rise)
    return dict(samples=int(gaps.size), exposed=int((gaps >= 0.).sum()), lane_contacts=contacts,
                min_depth_mm=round(-float(gaps.max())*1000., 2),
                max_height_mm=round(float(np.nanmax(rise))*1000., 2),
                missing=int((~np.isfinite(rise)).sum()))


def follow_banking(before, after, section):
    """Transfer the change in underlying shoulder height to the visual cap."""
    from cook import arrays, component
    from elatia_road_shoulder import attrs
    from native import import_path
    from stagegen.extract.zen import Package

    pk = Package(after)
    index, head, parts, _, box, refs, _ = component(pk, True)
    old = component(Package(before), True)[2]
    if section != len(parts)-1 or len(old) != len(parts) or import_path(pk, refs[section]) != MATERIAL:
        raise ValueError('Unexpected gravel bank section.')
    xyz, triangles, _ = arrays(old[section])
    points = xyz/100.
    points[:, 2] += _support(old, parts).offsets(points)
    _bury(points, triangles, _support(parts))
    uv = attrs(old[section])['uv'][:, :2]
    new = _surface(points*100., triangles[:, [0, 2, 1]], uv)
    actual, indices, _ = arrays(new)
    if (len(new) != len(parts[section]) or not np.array_equal(indices, triangles)
            or np.any(abs(actual-box[:3]) > box[3:6]+1.e-5)):
        raise ValueError('Banked gravel no longer fits its section.')
    offset = pk.exports[index].data_offset+len(head)+4+sum(map(len, parts[:section]))
    if after[offset:offset+len(new)] != parts[section]:
        raise ValueError('Cannot locate gravel bank section.')
    return after[:offset]+new+after[offset+len(new):]
