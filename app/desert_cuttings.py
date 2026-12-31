"""Fit an exposed gravel cut to the grade on the rising side of an Elatia road."""
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.spatial import cKDTree

from gravel_banks import _sample, _segments, _reserved, _bury, _rims, _lane_contacts, _support
from habitat import smooth, noise

MATERIAL = '/Game/Props/GreeceProps/GreElaRockfaces/MI_GreElaRockfaceATrack0804'
PITCH = .48
COLUMNS = 19


def _panels(usable, grade):
    """End a long rock face on a gentler slope, keeping its UV range small."""
    for run in _segments(usable):
        start = run.start
        while run.stop-start > 236:
            # Allow 75–113 m of exposure and at least 24 m for the last piece.
            last = min(start+236, run.stop-50)
            first = start+156
            stop = first+np.argmin(gaussian_filter1d(grade[first:last], 5.))
            yield slice(start, stop)
            start = stop
        yield slice(start, run.stop)


def _placements(road, gates, support, origin, *, upper=False):
    """Scan both ends of the slope, then test every nearby arm of the road."""
    s = np.arange(gates[0]+30., gates[-1]-30., PITCH)
    if len(s) < 32:
        return
    for side in (-1, 1):
        centre, out, edge = _sample(road, s, side, 0.)
        # The exposed toe of an Elatia cut usually starts 4–5 m from centre.
        toe = np.maximum(edge+1.50, 3.96)
        # A separate high bank can rise behind a level turnout. Leave the
        # verge and its low outcrops intact, including their buried rim.
        if upper:
            toe += 7.8
        width = 14.4 if upper else 7.65
        reach = toe[:, None]+np.array([0., 4., 8.9, width] if upper else [0., 2.2, 4.6, width])
        probes = np.broadcast_to(centre[:, None, :]+origin, (len(s), 4, 3)).copy()
        probes[:, :, :2] += out[:, None, :]*reach[:, :, None]
        gap = np.empty(reach.shape)
        support.offsets(probes.reshape(-1, 3), gaps=gap.ravel())
        grade = (gap[:, 0]-gap[:, -1])/width
        mask = np.isfinite(gap).all(axis=1)
        if upper:
            mask &= (grade > .42) & (grade < 2.4) & (gap[:, 0] > -14.) & (gap[:, 2] < -2.2)
        else:
            mask &= (grade > .16) & (grade < 1.60) & (gap[:, 0] > -1.5) & (gap[:, 2] < -.75)
        typical = gaussian_filter1d(np.where(mask, grade, 0.), 4.)
        usable = np.isfinite(grade) & (typical > (.68 if upper else .31))
        index = np.flatnonzero(usable)
        if not len(index):
            continue
        # Reject switchback pinches, folds and steeply stretched samples.
        for pts in (probes[:, -1, :2], probes[:, 0, :2]):
            station, which, _, clear = road._project(pts[index]-origin[:2], sorted_candidates=True)
            usable[index] &= (abs(station-s[index]) < 4.) & (which == side) & (clear > 1.35)
            span = np.linalg.norm(np.diff(pts, axis=0), axis=1)
            ok = (span > .26) & (span < .82)
            usable[1:] &= ok
            usable[:-1] &= ok
        for run in _panels(usable, grade):
            dst = toe[run, None]+np.linspace(0., width, COLUMNS)
            p = np.broadcast_to(centre[run, None, :]+origin, dst.shape+(3,)).copy()
            p[:, :, :2] += out[run, None, :]*dst[:, :, None]
            xy = p[:, :, :2].reshape(-1, 2)-origin[:2]
            station, which, _, clear = road._project(xy, sorted_candidates=True)
            good = ((abs(station.reshape(dst.shape)-s[run, None]) < 4.) &
                    (which.reshape(dst.shape) == side) & (clear.reshape(dst.shape) >= 1.3))
            shift = np.empty_like(dst)
            support.offsets(p.reshape(-1, 3), gaps=shift.ravel())
            p[:, :, 2] -= shift
            for valid in _segments((good & np.isfinite(shift)).all(axis=1)):
                yield p[valid], s[run][valid], side, grade[run][valid], dst[valid]


def _all_runs(road, gates, support, origin):
    yield from _placements(road, gates, support, origin)
    yield from _placements(road, gates, support, origin, upper=True)


def _topology(points):
    """Triangulate with the shorter diagonal. Reject twisted or folded rows."""
    v = np.arange(len(points)*COLUMNS).reshape(-1, COLUMNS)
    a, b, c, d = [q.ravel() for q in (v[:-1, :-1], v[1:, :-1], v[:-1, 1:], v[1:, 1:])]
    p = points.reshape(-1, 3)
    split = np.sum((p[b]-p[c])**2, axis=1) < np.sum((p[d]-p[a])**2, axis=1)
    t = np.vstack((np.column_stack((a, b, np.where(split, c, d))),
                   np.column_stack((c, np.where(split, b, a), d))))
    left, right, back = p[t].transpose(1, 0, 2)
    z = np.cross(right-left, back-left)[:, 2]
    if not ((z > .036).all() or (z < -.036).all()):
        return None
    return t if z[0] > 0 else t[:, [0, 2, 1]]


def _cut(points, stations, side, grade, dst, origin, blocked):
    # The exposed part is widest where the cut rises quickly off the road.
    # Break the front along local height contours and leave soil between runs.
    p = points.copy()
    xy = p[:, :, :2].reshape(-1, 2)-origin[:2]
    def hill(pitch, seed):
        return noise(xy, pitch, seed).reshape(dst.shape)
    width = float(dst[0, -1]-dst[0, 0])
    upper = width > 10.
    slope = np.gradient(gaussian_filter(p[:, :, 2], (1.1, 1.5)), width/(COLUMNS-1), axis=1)
    broad = gaussian_filter1d(grade, 6.)[:, None]
    height = p[:, :, 2]-p[:, :1, 2]
    near = dst-dst[:, :1]
    distance = np.minimum(stations-stations[0], stations[-1]-stations)
    fade = smooth(distance[:, None]/5.8)
    fade = fade*smooth(near/1.8)*smooth((width-near)/1.9)
    if upper:
        envelope = smooth((.79*slope+.21*broad-.47)/.44)
    else:
        envelope = smooth((.58*slope+.42*broad-.23)/.34)
    envelope *= smooth((height+.19)/1.05)
    strength = smooth((hill(15., 349)+.38*(broad-.4)+.59)/.66)
    if upper:
        # Bare cliffs should remain continuous across bands of thinner soil.
        # Let the slope break the face into ledges, then leave the hollows
        # available for soil, grass and roots.
        outcrop = smooth((slope-.62)/.79)*smooth((broad-.52)/.42)
        strength = strength+(1.-strength)*outcrop*(.83+.16*hill(2.5, 181))
    # Leave pockets of soil around the roots of trees and event equipment.
    for tree, margin in blocked:
        clear = tree.query(xy, distance_upper_bound=margin+1.5)[0].reshape(dst.shape)
        fade *= smooth((clear-margin-.4)/.95)
    field = height+.19*(stations[:, None]-stations[0])+.45*hill(4.9, 250)
    ledge = np.abs(hill(1.8, 578)+.47*hill(.63, 80))
    bands = np.abs(np.sin(2.6*field+hill(2., 251)))
    depth = .173+.134*hill(2.6, 67)+.154*hill(.64, 302)+.100*hill(.39, 773)
    depth += .175*bands-.24*ledge
    if upper:
        depth = np.maximum(.08, 1.53*depth+.14*hill(3.4, 400))
    p[:, :, 2] += -.14+fade*envelope*strength*(.14+np.clip(depth, -.16, .83 if upper else .57))
    rise = p[:, :, 2]-points[:, :, 2]
    if np.max(rise) < .12 or (rise > .075).sum() < 64:
        return None
    t = _topology(p)
    if t is None:
        return None
    # UV pitch in surface metres follows the measured native cuts. Keep
    # their slope-dependent green and blue channels and solid alpha.
    along = np.linalg.norm(np.diff(p[:, COLUMNS//2], axis=0), axis=1)
    across = np.linalg.norm(np.diff(p, axis=1), axis=2)
    uv = np.empty((*dst.shape, 2))
    # Absolute road distance would round neighbouring rows to identical
    # half floats on longer stages, stretching the material into stripes.
    phase = (stations[0]/69.) % 1.-.5
    uv[:, :, 0] = (np.r_[0., np.cumsum(along)]-.5*along.sum())[:, None]/69.+phase
    uv[:, :, 1] = .25-side*np.cumsum(np.c_[dst[:, 0], across], axis=1)/69.
    return p.reshape(-1, 3), uv.reshape(-1, 2), t, rise


def _attributes(p, t, rise):
    a, b, c = p[t].transpose(1, 0, 2)
    normals = np.zeros_like(p)
    up = np.cross(b-a, c-a)
    for col in t.T:
        np.add.at(normals, col, up)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    degrees = np.degrees(np.arccos(np.clip(normals[:, 2], -1., 1.)))
    # Match low green in the steepest sections. The terrain masks and
    # all rock, mud and cliff detail come from the installed material.
    red = smooth((noise(p[:, :2], 2.7, 430)+.36)/.89)
    # Bring the warm mud layer up through the rim and the lowest pockets.
    exposed = smooth((rise.ravel()+.035)/.21)
    green = 1.-smooth((degrees-32.)/17.)*exposed
    blue = smooth((degrees-39.)/24.)*smooth((noise(p[:, :2], 1.6, 66)+.12)/.72)*.43*exposed
    colour = np.rint(np.column_stack((blue, green, red, np.ones(len(p))))*255.)
    return normals, colour.astype('u1').view('<u4').ravel()


def _collapsed(uv, faces):
    """Vertices use doubles on disk but UVs may reach the GPU as half floats."""
    a, b, c = uv.astype('f2').astype('f8')[faces].transpose(1, 0, 2)
    ab, ac = b-a, c-a
    return int(np.count_nonzero(ab[:, 0]*ac[:, 1] == ab[:, 1]*ac[:, 0]))


def _surface(points, triangles, uv, rise):
    from procmesh import write_section

    if _collapsed(uv, triangles):
        raise ValueError('Rock mapping collapses at half precision.')
    normals, colour = _attributes(points, triangles, rise)
    # Different runs may meet opposite sides of a crest. Use only
    # neighbouring vertices of each face to calculate the grain direction.
    a, b, c = points[triangles].transpose(1, 0, 2)
    x, y, z = uv[triangles].transpose(1, 0, 2)
    ab, ac = y-x, z-x
    determinant = ab[:, 0]*ac[:, 1]-ab[:, 1]*ac[:, 0]
    tangent = ((b-a)*ac[:, 1:2]-(c-a)*ab[:, 1:2])*np.sign(determinant)[:, None]
    grain = np.zeros_like(points)
    for col in triangles.T:
        np.add.at(grain, col, tangent)
    second = np.broadcast_to([0., 1.], uv.shape)
    return write_section(points*100., triangles, source_uv=np.stack((uv, second), axis=1),
                         source_normals=normals, source_tangents=grain, source_colors=colour)


def append(forward, track, gates, fit, placed, layout, report):
    from camber_scenery import Ground
    from cook import component
    from dune_surround import append_section
    from goldhill_bend_native import with_dependencies
    from greece_soft_fill import _RoadProfiles
    from native import add_materials
    from project import game
    from stagegen.extract.zen import Package

    if not np.allclose(fit['rotation'], np.eye(3)):
        return forward
    origin = np.array(fit['origin_ue_m'])
    support = Ground.visible(forward, forward)
    road = _RoadProfiles(track, measure=False)
    blocked = list(_reserved(placed, layout))
    stems = [(p['x'], p['y']) for p in placed if '/Trees/' in p['asset']]
    if stems:
        blocked.append((cKDTree(stems), .22))
    points, tex, faces, spans, heights = [], [], [], [], []
    first = 0
    upper_runs = 0
    for pts, s, side, grade, distance in _all_runs(road, gates, support, origin):
        value = _cut(pts, s, side, grade, distance, origin, blocked)
        if value is None:
            continue
        p, uv, tri, rise = value
        _bury(p, tri, support)
        points.append(p)
        tex.append(uv)
        heights.append(rise.ravel())
        faces.append(tri+first)
        spans.append([round(s[0], 2), round(s[-1], 2), side])
        first += len(p)
        upper_runs += int(distance[0, -1]-distance[0, 0] > 10.)
    if not first:
        return forward
    xyz, triangles = np.vstack(points), np.vstack(faces)
    pk = Package(forward)
    index, _, parts, *_ = component(pk, True)
    rim, gaps = _rims(xyz, triangles, support)
    if (gaps >= 0.).any() or _lane_contacts(xyz, rim, _support(parts[:1])):
        raise ValueError('Exposed rock edge or contact with the driving lane.')
    section = _surface(xyz, triangles, np.vstack(tex), np.concatenate(heights))
    annotated, materials = add_materials(pk, game(), [MATERIAL])
    annotated = with_dependencies(annotated, {index: [materials[MATERIAL]]})
    result = append_section(annotated, section, xyz*100., triangles, MATERIAL, materials[MATERIAL])
    report.update(cut_section=len(parts), cut_runs_m=spans, cut_faces=len(triangles), upper_cut_runs=upper_runs)
    return result


def _section(pk, section):
    from cook import component
    from native import import_path

    index, head, parts, _, box, refs, _ = component(pk, True)
    if section not in (len(parts)-1, len(parts)-2) or import_path(pk, refs[section]) != MATERIAL:
        raise ValueError('Expected the Elatia bank material.')
    return index, head, parts, box


def follow_banking(before, after, section):
    """Keep the exposed relief and anchor its perimeter to the fitted bank."""
    from camber_scenery import Ground
    from cook import arrays
    from elatia_road_shoulder import attrs
    from stagegen.extract.zen import Package

    pk = Package(after)
    index, head, parts, box = _section(pk, section)
    old = _section(Package(before), section)[2]
    xyz, faces, _ = arrays(old[section])
    p = xyz/100.
    p[:, 2] += Ground.visible(before, after).offsets(p)
    support = Ground.visible(after, after)
    _bury(p, faces, support)
    uv = attrs(old[section])['uv'][:, :2]
    rise = np.empty(len(p))
    support.offsets(p, gaps=rise)
    new = _surface(p, faces[:, [0, 2, 1]], uv, rise)
    actual, indices, _ = arrays(new)
    if (len(new) != len(parts[section]) or not np.array_equal(indices, faces)
            or np.any(abs(actual-box[:3]) > box[3:6]+1.e-5)):
        raise ValueError('Banked rock no longer fits its section.')
    offset = pk.exports[index].data_offset+len(head)+4+sum(map(len, parts[:section]))
    if after[offset:offset+len(new)] != parts[section]:
        raise ValueError('Cannot locate the fitted rock surface.')
    return after[:offset]+new+after[offset+len(new):]


def verify(raw, section):
    from camber_scenery import Ground
    from cook import arrays
    from elatia_road_shoulder import attrs
    from stagegen.extract.zen import Package

    parts = _section(Package(raw), section)[2]
    points, faces, _ = arrays(parts[section])
    points = points/100.
    support = Ground.visible(raw, raw)
    rim, gaps = _rims(points, faces, support)
    rise = np.empty(len(points))
    support.offsets(points, gaps=rise)
    uv = attrs(parts[section])['uv'][:, :2]
    return dict(samples=int(gaps.size), exposed=int((gaps >= 0.).sum()),
                collapsed_triangles=_collapsed(uv, faces),
                lane_contacts=_lane_contacts(points, rim, _support(parts[:1])),
                min_depth_mm=round(-float(gaps.max())*1000., 2),
                max_height_mm=round(float(np.nanmax(rise))*1000., 2),
                missing=int((~np.isfinite(rise)).sum()))
