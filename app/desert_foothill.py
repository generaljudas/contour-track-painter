"""Seat a single middle-distance Elatia foothill beyond the planted slopes."""
from functools import lru_cache
import math
import struct
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from scipy.spatial import cKDTree

from desert_relief import MOUNT, _outline, _yaw
from ground_sampling import sample_heights
from habitat import noise, smooth


def _weights(xyz, normals):
    """Choose the installed rock and ground layers in local metres.

    Let the valley reach up on the sheltered slopes and along shallow
    gullies. Keep the upper face intact. One continuous field spans
    duplicated vertices at the material's UV seams.
    """
    xy, z = xyz[:, :2], xyz[:, 2]
    # Smooth the aspect across the low-poly triangles so neighbouring
    # faces read as one exposure, even along splits in the normals.
    cells = cKDTree(xy).query_ball_point(xy, 91.)
    aspect = np.array([np.mean(normals[ids, 0]) for ids in cells])
    slope = np.array([np.mean(np.abs(normals[ids, 2])) for ids in cells])
    edge = z+16.-aspect*92.+(1.-slope)*63.+noise(xy, 240., 742)*46.
    main = smooth((edge+26.)/54.)
    basin = noise(xy, 252., 937)+.29*noise(xy, 145., 391)
    pockets = smooth((basin-.41)/.39)*smooth((165.-z)/94.)
    pockets = np.maximum(pockets, (1.-main)*smooth((basin+.12)/.5))
    colors = np.zeros((len(xyz), 4), dtype=np.uint8)
    colors[:, 0] = 255
    colors[:, 1] = np.rint(main*255.)
    colors[:, 2] = np.rint(pockets*255.)
    return colors


def painted_tail(ident, mesh):
    """Serialize one LOD of generated BGRA weights for the scenery component."""
    weights = _weights(mesh['vertices']/100., mesh['normals'])
    count = len(weights)
    build = uuid5(NAMESPACE_URL, f'Contour/{ident}/lighting').bytes
    legacy = uuid5(NAMESPACE_URL, f'Contour/{ident}/legacy').bytes
    return (struct.pack('<iiiBB', 0, 0, 1, 5, 0) + build + legacy
            + struct.pack('<BBBIIII', 1, 5, 0, 4, count, 4, count)
            + weights.tobytes() + struct.pack('<ii', 1, 0))


def _tops(points, pitch):
    """Retain the high point of each square to score the exposed ridgeline."""
    cells = np.floor(points[:, :2]/pitch).astype(np.int32)
    _, inverse = np.unique(cells, axis=0, return_inverse=True)
    ids = inverse.ravel()
    heights = np.full(ids.max()+1, -np.inf)
    np.maximum.at(heights, ids, points[:, 2])
    return points[points[:, 2] == heights[ids]]


@lru_cache(1)
def _profile():
    from assets import native_mesh

    # The low edge of this landform slopes across both local axes. Take out
    # part of the tilt, leaving a rising bank on the far side of the valley.
    vertical = 1.06
    normal = np.array([-.086, .042, 1./vertical])
    normal /= np.linalg.norm(normal)
    right = np.cross(normal, [1., 0., 0.])
    right /= np.linalg.norm(right)
    basis = np.column_stack([np.cross(right, normal), right, normal])
    transform = basis * np.array([[1.], [1.], [vertical]])
    shape = native_mesh(MOUNT)['vertices']/100. @ transform
    _, rim = _outline(MOUNT, 2.5)
    border = rim @ transform
    centre = .5*(shape.min(axis=0)+shape.max(axis=0))
    centre[2] = border[:, 2].max()
    return shape-centre, border-centre, centre, basis, vertical


def _lookouts(track):
    # Rank sites from a spread of driving positions, with separate bearings
    # at each bend. Keep the workload bounded even for very long surveys.
    span = track.station[-1]-track.station[0]
    stations = np.linspace(track.station[0], track.station[-1], min(48, 2+int(span/105.)))
    def at(s):
        return np.column_stack([np.interp(s, track.station, a) for a in track.points.T])

    eyes = at(stations)
    eyes[:, 2] += 1.35
    heading = (at(stations+8.)-at(stations-2.))[:, :2]
    heading /= np.maximum(1.e-9, np.linalg.norm(heading, axis=1))[:, None]
    return eyes, heading


def _score(eyes, heading, peaks, points, query):
    """Favour low views ahead. Avoid covering the whole outer range."""
    delta = peaks[None, :, :]-eyes[:, None, :]
    distance = np.linalg.norm(delta[:, :, :2], axis=2)
    unit = delta[:, :, :2]/np.maximum(distance[:, :, None], 1.)
    facing = (unit*heading[:, None, :]).sum(axis=2)
    altitude = np.degrees(np.arctan2(delta[:, :, 2], distance))
    # Estimate visibility with the nearest vertices. Use the real triangles
    # later, before accepting a site. Avoid moving a crest into the road.
    offsets = np.array([108., 235., 390., 645., 910., 1170.])
    xy = eyes[:, None, None, :2]+offsets[:, None]*unit[:, :, None, :]
    z = points[query.query(xy.reshape(-1, 2))[1], 2].reshape(xy.shape[:-1])
    base = np.degrees(np.arctan2(z-eyes[:, None, 2:]+2.5, offsets)).max(axis=2)
    exposed = np.clip(altitude-base-.35, 0., 4.5)
    value = exposed*(.17+smooth((facing-.63)/.27))*smooth((8.-altitude)/2.5)
    return value.mean()+.09*value.mean(axis=1).max()


def _choice(track, points, centre, radius, variation, shape, border):
    eyes, heading = _lookouts(track)
    mid = eyes[:, :2].mean(axis=0)
    upper = np.percentile(eyes[:, 2], 55)+41.
    query = cKDTree(points[:, :2])
    arc = _tops(border, 42.)
    allowance = 55.+139.*smooth((arc[:, 0]+350.)/680.)
    # A few high points along the ridge suffice to compare the alternatives.
    crest = _tops(shape, 270.)
    crest = crest[crest[:, 2] >= np.percentile(crest[:, 2], 68)]
    best, winner = .05, None
    for m in range(20):
        angle = math.radians(18*m+variation*5.)
        forward = _yaw(angle)[0, :2]
        projection = (eyes[:, :2]-mid)@forward
        front = projection.max()
        line = np.average(eyes[:, :2], axis=0, weights=np.exp((projection-front)/900.))
        edge = line+forward*(front-(line-mid)@forward)
        # The open apron belongs on the driver's side. Limit the amount
        # of valley that can be pulled up against it. The opposite side
        # can rise farther, concealed behind the crest.
        for offset in (8., 19., 31.):
            turn = _yaw(angle+math.radians(offset))
            ring = arc @ turn
            start = (ring[:, :2]@forward).min()
            loc = edge+forward*(1630.-start)
            xy = ring[:, :2]+loc
            if np.linalg.norm(xy-centre, axis=1).max() > radius-320.:
                continue
            ground = points[query.query(xy)[1], 2]
            z = min(upper, (ground-ring[:, 2]+allowance).min())
            pos = np.r_[loc, z]
            value = _score(eyes, heading, crest@turn+pos, points, query)
            if value > best:
                best, winner = value, (turn, pos)
    return winner


def _support(vertices, distance, border):
    """Raise the underlying valley gently behind open mesh edges."""
    arc = _tops(border, 42.)
    use = (distance > 1090.) & (cKDTree(arc[:, :2]).query(vertices[:, :2])[0] < 1040.)
    ids = np.flatnonzero(use)
    for i in range(0, len(ids), 1024):
        rows = ids[i:i+1024]
        delta = vertices[rows, None, :2]-arc[None, :, :2]
        envelope = (arc[:, 2]-.00032*(delta*delta).sum(axis=2)).max(axis=1)
        gap = envelope+18.-vertices[rows, 2]
        fade = smooth((distance[rows]-1090.)/385.)
        vertices[rows, 2] += .5*(gap+np.hypot(gap, 8.))*fade


def place(track, points, faces, distance, centre, radius, variation):
    """Return a stock mesh reference only if the seam is entirely below ground."""
    from project import Ground

    shape, border, pivot, basis, height = _profile()
    choice = _choice(track, points, centre, radius, variation, shape, border)
    if choice is None:
        return []
    turn, pos = choice
    shoulder = shape@turn+pos
    if track.index.query(shoulder[:, :2])[0].min() < 1350.:
        return []
    rim = border@turn+pos
    vertices = points.copy()
    _support(vertices, distance, rim)
    nearby = np.linalg.norm(points[:, :2]-pos[:2], axis=1) < 1900.
    triangles = faces[nearby[faces].any(axis=1)]
    if not len(triangles):
        return []
    ground = Ground(dict(track.road, terrain={'hill': dict(vertices=vertices, triangles=triangles)}))
    depth = sample_heights(ground, rim[:, :2])-rim[:, 2]
    if not np.isfinite(depth).all() or depth.min() < -36.:
        return []
    pos[2] += min(0., depth.min()-7.)
    points[:, 2] = vertices[:, 2]
    return [dict(mesh=MOUNT, scale=1., axes=(basis@turn).tolist(), position=(pos-pivot@turn).tolist(),
                 height_scale=height)]


def _silhouette(plane, k, xy, z, scale, angle):
    c, s = math.cos(angle), math.sin(angle)
    return dict(id=('treeline-ridge-' if plane else 'proxy-mount-')+str(k), mesh=int(plane),
                position=[float(xy[0]), float(xy[1]), float(z)], scale=float(scale),
                axes=[[c, s, 0.], [-s, c, 0.], [0., 0., 1.]])


def _jittered(points, pitch, rng):
    xy = points[:, :2]
    x, y = np.meshgrid(*(np.arange(low, high, pitch) for low, high in zip(xy.min(0), xy.max(0))))
    return np.column_stack([x.ravel(), y.ravel()])+rng.uniform(-.48*pitch, .48*pitch, (x.size, 2))


def _lower_stands(track, hill, ground, points):
    """Break up the contact with the valley in pockets on the lower slopes."""
    from desert_stands import _space
    rng = np.random.default_rng(9814)
    xy = _jittered(points, 10., rng)
    # Leave the back of the mountain bare. It is hidden from the route.
    eyes, _ = _lookouts(track)
    middle = (points[:, :2].max(0)+points[:, :2].min(0))*.5
    forward = middle-eyes[:, :2].mean(0)
    forward /= max(1., np.linalg.norm(forward))
    side = (xy-middle)@forward
    xy = xy[side < 170.]
    slope = np.empty(len(xy))
    z = sample_heights(hill, xy, grades=slope)
    use = np.isfinite(z) & (slope < .62)
    xy, z = xy[use], z[use]
    ground_slope = np.empty(len(xy))
    valley = sample_heights(ground, xy, grades=ground_slope)
    rise = z-valley
    patch = .68*noise(xy, 104., 67)+.32*noise(xy, 49., 418)
    density = .66*smooth((patch+.25)/.60)*smooth((55.-rise)/42.)*smooth((rise+17.)/16.)
    i = np.flatnonzero((rng.random(len(xy)) < density) & (ground_slope < .5))
    i = i[_space(xy[i], rng.uniform(5., 8., len(i)), rng.random(len(i)))]
    p = xy[i]
    angle = rng.uniform(-np.pi, np.pi, len(i))
    level = np.maximum(z[i], valley[i])-.54
    size = rng.uniform(1.02, 1.42, len(i))
    return [_silhouette(False, k, *values) for k, values in enumerate(zip(p, level, size, angle))]


def _crown(track, hill, ground, points):
    """Find forest along the visible crest, leaving the main face exposed."""
    from scipy.ndimage import maximum_filter1d
    from desert_stands import _space

    rng = np.random.default_rng(33784)
    xy = _jittered(points, 14., rng)
    z = sample_heights(hill, xy)
    ok = np.isfinite(z) & (z > np.percentile(points[:, 2], 48))
    xy, z = xy[ok], z[ok]
    if not len(xy):
        return []
    # Follow contours as seen from several parts of the road. For each
    # direction, measure how far below the silhouette a strip would lie.
    eyes, _ = _lookouts(track)
    mid = xy.mean(0)
    below = np.full(len(xy), np.inf)
    for eye in eyes[::max(1, len(eyes)//5)]:
        heading = mid-eye[:2]
        length = np.linalg.norm(heading)
        offset = xy-eye[:2]
        forward = offset@heading
        across = offset@np.array([-heading[1], heading[0]])
        s = np.arctan2(across, forward)*length
        col = np.floor((s-s.min())/18.).astype(int)
        distance = np.linalg.norm(offset, axis=1)
        elevation = (z-eye[2])/np.maximum(1., distance)
        top = np.full(col.max()+1, -np.inf)
        np.maximum.at(top, col, elevation)
        ridge = maximum_filter1d(top, 3)
        below = np.minimum(below, (ridge[col]-elevation)*distance)
    key = noise(xy, 195., 481)+.39*noise(xy, 73., 297)
    density = .44*smooth((key+.38)/.71)*smooth((12.-below)/11.)
    i = np.flatnonzero(rng.random(len(xy)) < density)
    selected = _space(xy[i], rng.uniform(5., 9., len(i)), rng.random(len(i)))
    i = i[selected]
    xy, z = xy[i], z[i]
    view = eyes[:, :2].mean(0)-xy
    angle = np.arctan2(view[:, 1], view[:, 0])-np.pi/2+rng.uniform(-1.15, 1.15, len(xy))
    size = rng.uniform(8., 10., len(xy))
    tall = rng.random(len(xy)) < .12
    size[tall] = rng.uniform(10., 14., tall.sum())
    tips = .5*size[:, None]*np.column_stack([np.cos(angle), np.sin(angle)])
    end = np.stack([sample_heights(hill, xy+tips), sample_heights(hill, xy-tips)])
    level = np.minimum(z-1.96, end.min(axis=0)-.24)
    valley = sample_heights(ground, xy)
    return [_silhouette(True, k, xy[k], h, size[k], angle[k])
            for k, h in enumerate(level) if np.isfinite(h)
            and max(valley[k], z[k], end[0, k], end[1, k])-h < .59*size[k]]


def foothill_plants(track, site, ground):
    """Reuse the skyline's two no-shadow components for a single far hill."""
    from assets import native_mesh
    from project import Ground

    mesh = native_mesh(site['mesh'])
    stretch = np.array([1., 1., site['height_scale']])
    points = (mesh['vertices']/100.*stretch)@site['axes']*site['scale']+site['position']
    faces = np.vstack([s['faces'] for s in mesh['sections']])
    hill = Ground(dict(track.road, terrain={'hill': dict(vertices=points, triangles=faces)}))
    return _lower_stands(track, hill, ground, points), _crown(track, hill, ground, points)


def valley_lift(track, points, distance, variation):
    """Use the skyline of the valley to choose the elevation of a planted spur."""
    from scipy.ndimage import maximum_filter1d, gaussian_filter1d
    xy, z = points[:, :2], points[:, 2]
    lift = np.zeros(len(z))
    use = np.flatnonzero((distance > 165.) & (distance < 1090.))
    background = points[distance > 920.]
    if not len(use) or not len(background):
        return lift
    eyes, _ = _lookouts(track)
    p = xy[use]
    d = distance[use]
    goal = np.zeros(len(d))
    total = np.zeros(len(d))
    spread = np.zeros(len(d))
    bins = 192
    # Each driver view contributes the elevation of the highest far
    # ground in narrow bearing intervals. Nearby sections of the road
    # get more weight where several switchbacks share a slope.
    for eye in eyes:
        sight = background[:, :2]-eye[:2]
        r = np.linalg.norm(sight, axis=1)
        col = np.floor(np.arctan2(sight[:, 1], sight[:, 0])*(bins/(2.*np.pi))).astype(np.int32)
        tan = (background[:, 2]-eye[2])/np.maximum(1., r)
        ridge = np.full(bins, -.35)
        np.maximum.at(ridge, col, tan)
        ridge = gaussian_filter1d(maximum_filter1d(ridge, 3, mode='wrap'), 2., mode='wrap')
        delta = p-eye[:2]
        radius = np.linalg.norm(delta, axis=1)
        local = (radius-d)/440.
        weight = np.exp(-local*local)
        aim = np.arctan2(delta[:, 1], delta[:, 0])*(bins/(2.*np.pi))
        a = np.floor(aim).astype(int)
        slope = ridge[a]+(ridge[a+1]-ridge[a])*(aim-a)
        height = eye[2]+np.minimum(.053, slope)*radius
        goal += height*weight
        spread += height*height*weight
        total += weight
    # Keep a few low saddles open. Other patches screen the valley floor
    # from nearby views but leave the next row of mountains visible.
    uv = p+np.array([73., 52.])*variation
    crest = 593.+83.*noise(uv, 436., 512)
    phase = np.minimum((d-165.)/(crest-165.), (1090.-d)/(1090.-crest))
    gate = .5-.5*np.cos(np.pi*phase)
    margin = .72+1.7*noise(uv, 445., 179)+.91*noise(uv, 157., 990)
    mean = goal/np.maximum(total, 1.e-6)
    deviation = np.sqrt(np.maximum(0., spread/np.maximum(total, 1.e-6)-mean*mean))
    target = mean+.68*np.minimum(deviation, 28.)-np.radians(margin)*d
    gap = np.clip(target-z[use], 0., 146.)
    lift[use] = gap*gate*smooth(gap/21.)*smooth(total/.25)
    return lift
