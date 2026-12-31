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


def _placements(road, gates, support, origin, *, upper=False, stations=None):
    """Scan both ends of the slope, then test every nearby arm of the road."""
    s = np.arange(gates[0]+30., gates[-1]-30., PITCH) if stations is None else stations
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


def _wall_ends(run, road, gates, support, origin, folds):
    """Let an upper cut end on easier ground if the gate buffer bisects a fold."""
    p, s, side, grade, dst = run
    for edge, direction in ((0, -1), (-1, 1)):
        stop = s[edge]
        if abs(stop-gates[edge]) > 30.+PITCH or grade[edge] < .85:
            continue
        if folds.query(p[edge, :, :2])[0].min() > 1.25:
            continue
        # Keep the original sampling phase. Search at most 19.2 m beyond
        # the stop and test the overlap with the same bend and clearance rules.
        window = stop+PITCH*np.arange(-40, 41)
        for q, at, bank, slope, reach in _placements(road, gates, support, origin,
                                                     upper=True, stations=window):
            if bank != side or not (at[0] < stop < at[-1]):
                continue
            add = direction*(at-stop) > PITCH/2
            if add.sum() < 6 or len(s)+add.sum() > 236:
                continue
            # Do not simply shift a straight line to another steep face.
            if slope[edge] > min(.8, grade[edge]-.12):
                continue

            def join(old, extra):
                return np.concatenate((extra[add], old) if edge == 0 else (old, extra[add]))

            p, s, grade, dst = join(p, q), join(s, at), join(grade, slope), join(dst, reach)
            break
    return p, s, side, grade, dst


def _all_runs(road, gates, support, origin, folds=None):
    yield from _placements(road, gates, support, origin)
    for run in _placements(road, gates, support, origin, upper=True):
        yield run if folds is None else _wall_ends(run, road, gates, support, origin, folds)


def _topology(points):
    """Triangulate with the shorter diagonal. Reject twisted or folded rows."""
    v = np.arange(np.prod(points.shape[:2])).reshape(points.shape[:2])
    a, b, c, d = [q.ravel() for q in (v[:-1, :-1], v[1:, :-1], v[:-1, 1:], v[1:, 1:])]
    p = points.reshape(-1, 3)
    split = np.sum((p[b]-p[c])**2, axis=1) < np.sum((p[d]-p[a])**2, axis=1)
    t = np.vstack((np.column_stack((a, b, np.where(split, c, d))),
                   np.column_stack((c, np.where(split, b, a), d))))
    left, right, back = p[t].transpose(1, 0, 2)
    z = np.cross(right-left, back-left)[:, 2]
    minimum = .036 if points.shape[1] == COLUMNS else .0036
    if not ((z > minimum).all() or (z < -minimum).all()):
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


def _integrate_edges(along, across):
    """Least-squares grid coordinates from edge lengths, with free borders."""
    from scipy.fft import dctn, idctn

    # The normal equations are the rectangular grid Laplacian. The cosine
    # basis solves both open boundaries without pinning a corner to the hill.
    rhs = np.zeros((across.shape[0], along.shape[1]))
    rhs[1:] += along
    rhs[:-1] -= along
    rhs[:, 1:] += across
    rhs[:, :-1] -= across
    modes = [(2.*np.sin(np.arange(n)*np.pi/(2*n)))**2 for n in rhs.shape]
    div = modes[0][:, None]+modes[1]
    div[0, 0] = 1.  # The constant offset is restored separately.
    return idctn(dctn(rhs, norm='ortho')/div, norm='ortho')


def _uv_area(uv, faces):
    a, b, c = uv[faces].transpose(1, 0, 2)
    ab, ac = b-a, c-a
    return ab[:, 0]*ac[:, 1]-ab[:, 1]*ac[:, 0]


def _wall_uv(p, tri, base):
    """Unroll the surface in metres, including changes of height along the road."""
    def unit(v):
        return v/np.maximum(1.e-10, np.linalg.norm(v, axis=2, keepdims=True))

    across = np.diff(p, axis=1)
    along = np.diff(p, axis=0)
    uphill = unit(np.gradient(p, axis=1))
    # A step along a bending wall can also climb. Count that component
    # towards V only, or the grain stretches diagonally at the corner.
    climb = np.sum(along*unit(uphill[:-1]+uphill[1:]), axis=2)
    run = np.sqrt(np.maximum(0., np.sum(along*along, axis=2)-climb**2))
    u = _integrate_edges(run, np.zeros(across.shape[:2]))
    v = _integrate_edges(climb, np.linalg.norm(across, axis=2))
    v *= np.sign(base[1, 1]-base[0, 1])
    proposed = np.column_stack((u.ravel(), v.ravel()))/69.+base.mean(axis=0)
    # A deeply folded survey may have no single flat mapping. Ease back
    # towards the monotone grid until all triangles survive GPU rounding.
    sign = np.sign(_uv_area(base, tri))
    for weight in (1., .75, .5, .25):
        uv = base+weight*(proposed-base)
        if ((_uv_area(uv, tri)*sign > 0.).all() and
                (_uv_area(uv.astype('f2').astype('f8'), tri)*sign > 0.).all()):
            return uv
    return base


def _seat_wall(xyz, tri, depth, support):
    """Keep dirt from piercing a solid face between its corner samples."""
    # The ground can change grade across an edge or inside a triangle.
    # Leave intentional crossings alone. Move shallow triangles only in
    # the direction that keeps their three corners on the same side.
    rise = depth.ravel()
    gap = rise[tri]
    shallow = np.min(np.abs(gap), axis=1) < .18
    faces = tri[shallow & ((gap > 0.).all(axis=1) | (gap < 0.).all(axis=1))]
    samples = np.array([[.5, .5, 0.], [.5, 0., .5], [0., .5, .5], [1./3]*3])
    delta = np.zeros(len(xyz))
    for start in range(0, len(faces), 4096):
        batch = faces[start:start+4096]
        points = (samples @ xyz[batch]).reshape(-1, 3)
        gaps = np.empty(len(points))
        support.offsets(points, gaps=gaps)
        if not np.isfinite(gaps).all():
            return False
        sign = np.sign(rise[batch[:, :1]])
        clearance = (gaps.reshape(-1, 4)*sign).min(axis=1)
        adjust = np.clip(.008-clearance, 0., .14)
        for column in batch.T:
            np.maximum.at(delta, column, adjust)
    correction = np.minimum(np.sign(rise)*delta, .83-rise)
    xyz[:, 2] += correction
    rise += correction
    return True


def _refine_wall(points, uv, rise, support, origin, blocked):
    """Fit relief to the actual soil triangles between the coarse cut samples."""
    from scipy.ndimage import map_coordinates

    rows, cols = rise.shape
    grid = np.mgrid[0:rows-1:complex(0, 2*rows-1), 0:cols-1:complex(0, 5*cols-4)]

    def refine(field):
        return map_coordinates(field, grid, order=1)

    def interpolate(field):
        channels = field.reshape(rows, cols, -1).transpose(2, 0, 1)
        return np.stack([refine(channel) for channel in channels], axis=-1)

    p = interpolate(points)
    xyz = p.reshape(-1, 3)
    gap = np.empty(len(xyz))
    support.offsets(xyz, gaps=gap)
    if not np.isfinite(gap).all():
        return None
    xyz[:, 2] -= gap

    # Retain the large ledges. Soften shallow pockets and vary the contour
    # independently of the rows of the survey and of the road spline.
    xy = xyz[:, :2]-origin[:2]
    depth = refine(rise)
    body = gaussian_filter(depth, (2.3, 1.9))
    lip = (noise(xy, 1.61, 614)+.42*noise(xy, .63, 615)).reshape(depth.shape)
    border = np.maximum(0., 1.-np.abs(body)/.17)
    depth = .63*gaussian_filter(depth, .85)+.37*body+border*(.043+.078*lip)
    for tree, margin in blocked:
        clear = tree.query(xy, distance_upper_bound=margin+1.5)[0].reshape(depth.shape)
        depth = np.minimum(depth, -.14+.97*smooth((clear-margin-.4)/.95))
    depth[[0, -1], :] = -.14
    depth[:, [0, -1]] = -.14
    p[:, :, 2] += depth
    tri = _topology(p)
    if tri is None:
        return None
    if not _seat_wall(xyz, tri, depth, support):
        return None
    return xyz, _wall_uv(p, tri, interpolate(uv).reshape(-1, 2)), tri, depth


def _wall_blend(p, rise, degrees):
    """Measure the width of the transition along the bank, including height."""
    buried = p[rise <= .015]
    if not len(buried):
        return np.ones(len(p))
    # Soil can spill over a rounded crest before the mesh meets the hill.
    # Follow the vertical face as well as the plan view to avoid straight
    # bands on cliffs which are nearly vertical.
    distance = cKDTree(buried).query(p, distance_upper_bound=4.)[0]
    flats = p[degrees < 29.]
    if len(flats):
        ledge = cKDTree(flats).query(p, distance_upper_bound=1.7)[0]
        distance = np.minimum(distance, .53+1.48*ledge)
    face = np.column_stack((p[:, 0]+.7*p[:, 1], p[:, 2]))
    width = 2.16+.78*noise(face, 1.62, 289)+.39*noise(face, .78, 295)
    # Uneven shelves of soil reach into the exposed ends. Vary the
    # setback along height, even where the slope runs parallel to the road.
    shelf = noise(face*[.55, 1.], 1.73, 451)+.32*noise(face, .92, 452)
    reach = 0.84*smooth((shelf+.32)/1.05)*smooth((degrees-39.)/19.)
    return smooth((distance-.31-reach)/width)


def _attributes(p, t, rise, upper=0):
    a, b, c = p[t].transpose(1, 0, 2)
    normals = np.zeros_like(p)
    up = np.cross(b-a, c-a)
    for col in t.T:
        np.add.at(normals, col, up)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    degrees = np.degrees(np.arccos(np.clip(normals[:, 2], -1., 1.)))
    # Match low green in the steepest sections. The terrain masks and
    # all rock, mud and cliff detail come from the installed material.
    mud = noise(p[:, :2], 2.7, 430)+.36
    red = smooth(mud/.89)
    # Bring the warm mud layer up through the rim and the lowest pockets.
    exposed = smooth((rise.ravel()+.035)/.21)
    if upper:
        wall = p[-upper:]
        rim = _wall_blend(wall, rise.ravel()[-upper:], degrees[-upper:])
        exposed[-upper:] *= rim
        # A plan-view mask alone leaves long vertical stripes on a steep
        # face. Vary mud coverage along the strata as well as across them.
        strata = np.column_stack((wall[:, 0]-.6*wall[:, 1], wall[:, 2]))
        weather = noise(strata, 1.98, 432)+.48*noise(strata, .83, 433)
        red[-upper:] = smooth((mud[-upper:]+.24*weather)/.89)*rim
    green = 1.-smooth((degrees-32.)/17.)*exposed
    blue = smooth((degrees-39.)/24.)*smooth((noise(p[:, :2], 1.6, 66)+.12)/.72)*.43*exposed
    colour = np.rint(np.column_stack((blue, green, red, np.ones(len(p))))*255.)
    return normals, colour.astype('u1').view('<u4').ravel()


def _collapsed(uv, faces):
    """Vertices use doubles on disk but UVs may reach the GPU as half floats."""
    return int(np.count_nonzero(_uv_area(uv.astype('f2').astype('f8'), faces) == 0.))


def _surface(points, triangles, uv, rise, upper=0):
    from procmesh import write_section

    if _collapsed(uv, triangles):
        raise ValueError('Rock mapping collapses at half precision.')
    normals, colour = _attributes(points, triangles, rise, upper)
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


def append(forward, track, gates, fit, placed, layout, report, *, repair=None):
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
    upper_runs = upper_vertices = 0
    folds = None if repair is None else cKDTree(repair.points[abs(repair.dz) > .05, :2])
    for pts, s, side, grade, distance in _all_runs(road, gates, support, origin, folds):
        value = _cut(pts, s, side, grade, distance, origin, blocked)
        if value is None:
            continue
        if distance[0, -1]-distance[0, 0] > 10.:
            value = _refine_wall(value[0], value[1], value[3], support, origin, blocked)
            if value is None:
                continue
            upper_vertices += len(value[0])
            upper_runs += 1
        p, uv, tri, rise = value
        _bury(p, tri, support)
        points.append(p)
        tex.append(uv)
        heights.append(rise.ravel())
        faces.append(tri+first)
        spans.append([round(s[0], 2), round(s[-1], 2), side])
        first += len(p)
    if not first:
        return forward
    xyz, triangles = np.vstack(points), np.vstack(faces)
    pk = Package(forward)
    index, _, parts, *_ = component(pk, True)
    rim, gaps = _rims(xyz, triangles, support)
    if (gaps >= 0.).any() or _lane_contacts(xyz, rim, _support(parts[:1])):
        raise ValueError('Exposed rock edge or contact with the driving lane.')
    section = _surface(xyz, triangles, np.vstack(tex), np.concatenate(heights), upper_vertices)
    annotated, materials = add_materials(pk, game(), [MATERIAL])
    annotated = with_dependencies(annotated, {index: [materials[MATERIAL]]})
    result = append_section(annotated, section, xyz*100., triangles, MATERIAL, materials[MATERIAL])
    report.update(cut_section=len(parts), cut_runs_m=spans, cut_faces=len(triangles),
                  upper_cut_runs=upper_runs, upper_cut_vertices=upper_vertices)
    return result


def _section(pk, section):
    from cook import component
    from native import import_path

    index, head, parts, _, box, refs, _ = component(pk, True)
    if section not in (len(parts)-1, len(parts)-2) or import_path(pk, refs[section]) != MATERIAL:
        raise ValueError('Expected the Elatia bank material.')
    return index, head, parts, box


def follow_banking(before, after, section, upper=0):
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
    new = _surface(p, faces[:, [0, 2, 1]], uv, rise, upper)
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
