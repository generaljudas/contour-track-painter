"""Wheel paths across the inside verge of cuttable Forest Pavement bends."""
from types import SimpleNamespace

import numpy as np
from scipy.signal import find_peaks

from habitat import smooth
from pavement_relief import _bend


def plan(track):
    """Plan a single inner wheel trace in survey coordinates, in metres.

    Follow the *visible* asphalt edge. The narrow strip reserved from the
    measured road can otherwise hide an entire tyre track. Never continue
    around the back of a cutting or across the lip of a drop.
    """
    from forest_pavement import _lane_coordinates

    s = np.asarray(getattr(track, 'station', []), dtype=float)
    road = getattr(track, 'road', {})
    result = SimpleNamespace(station=s, side=np.zeros(len(s), dtype=int),
                             offset=np.zeros(len(s)), strength=np.zeros(len(s)),
                             half_width=np.zeros(len(s)), apex=[])
    if (len(s) < 3 or 'vertices' not in road.get('driving_mesh', {})
            or any('vertices' not in road.get('terrain', {}).get(name+'-shoulder', {})
                   for name in ('left', 'right'))):
        return result
    lane = np.asarray(road['driving_mesh']['vertices']).reshape(len(s), 7, 3)
    strips = np.stack([np.asarray(road['terrain'][name+'-shoulder']['vertices'])
                       .reshape(len(s), 2, 3) for name in ('left', 'right')])
    profile = _lane_coordinates(s, lane*100., strips*100.)
    sides = np.stack((lane[:, 0], lane[:, -1]))
    rim = strips[[0, 1], :, [0, 1]]
    width = np.linalg.norm(rim[:, :, :2]-sides[:, :, :2], axis=2)
    grade = np.abs(profile.rise)/np.maximum(width, .001)
    # Measure the inside of each turn over two car lengths. Sample turn
    # centres in metres, so a denser survey does not add more tyre paths.
    grid = np.arange(s[0], s[-1], .5)
    bend = np.interp(grid, s, _bend(s, lane[:, 3, :2]))
    peaks = find_peaks(abs(bend), height=np.radians(16.), distance=54)[0]
    for peak in peaks:
        at = grid[peak]
        if at < s[0]+42. or at > s[-1]-42.:
            continue
        sign = 1 if bend[peak] > 0. else -1
        i = int(sign > 0)
        degree = smooth((abs(bend[peak])-np.radians(16.))/np.radians(19.))
        reach = 7.5 + 3.*degree + .75*np.sin(.57*at)
        rows = np.flatnonzero(abs(s-at) <= reach+1.)
        if (len(rows) < 6 or np.max(grade[i, rows]) > .245
                or np.min(width[i, rows]) < .6 or np.min(profile.visual[rows]) < 3.):
            continue
        # Relate the shoulders to the actual width of exposed soil. Keep
        # the scuff below the same 12 cm bank limit as the outer trim.
        edge = profile.visual[rows, 0]/2.+sign*profile.shift[rows, 0]
        margin = profile.span[rows, 0]/2.-edge
        room = margin+np.minimum(width[i, rows], .115/np.maximum(grade[i, rows], .01))
        if room.min() < .87:
            continue
        t = (s[rows]-at-.45*np.sin(.213*at))/reach
        # A worn swath around a narrow polished centre. A shallower entry
        # eases out from the lane and the loaded wheel unwinds on exit.
        arc = np.maximum(0., 1.-t*t*(1.+.11*t))
        depth = min(np.median(margin)+.26+.14*degree+.08*np.cos(.34*at), room.min()-.18)
        outer = (depth+.16)*arc-.16 + .018*np.sin(s[rows]*1.31)
        pressure = (.75+.2*degree+.05*np.cos(.18*at))*smooth(arc/.78)
        active = pressure > 0.
        idx = rows[active]
        result.side[idx] = sign
        result.offset[idx] = sign*(edge+outer)[active]
        result.strength[idx] = pressure[active]
        result.half_width[idx] = (.25+.07*arc+.03*np.sin(.83*s[rows]))[active]
        result.apex.append(at)
    return result


def weight(cuts, along, signed_offset, *, radius=0.):
    """Coverage of the tread and crumbled sides, also used to clear plants."""
    if not cuts.apex:
        return np.zeros(np.broadcast(along, signed_offset).shape)

    def sample(values):
        return np.interp(along, cuts.station, values, left=0., right=0.)

    centre = sample(cuts.offset)
    d = np.maximum(0., np.abs(signed_offset-centre)-radius)
    width = np.maximum(.001, sample(cuts.half_width))
    return sample(cuts.strength)*smooth(1.-d/width)


def _refine(vertices, faces, active, lip):
    """Add samples across just the worn shoulders, on the original triangles.

    Each shared edge gets one set of points. An adjacent triangle with
    only one split edge fans out to its uncut corner. Never split a
    longitudinal seam with the lane or the bank.
    """
    u = vertices['uv'][:, 0]
    pairs = np.stack((faces, np.roll(faces, -1, axis=1)), axis=2)
    a, b = pairs.transpose(2, 0, 1)
    cross = (((u[a] == lip) & (u[b] == 1.)) | ((u[b] == lip) & (u[a] == 1.)))
    # A clipped diagonal can have as little as one half-float step in
    # the wet projection. Keep it intact and fan from its opposite
    # vertex, rather than exporting any constant-V child triangles.
    v = vertices['uv'][:, 1]
    divisions = 8
    n = divisions-1
    step = np.spacing(np.maximum(abs(v[a]), abs(v[b])).astype('f2')).astype(float)
    split = cross & (active[a] | active[b]) & ((v[a] == v[b]) | (abs(v[a]-v[b]) > divisions*step))
    if not split.any():
        return vertices, faces
    edges, mapping = np.unique(np.sort(pairs[split], axis=1), axis=0, return_inverse=True)
    # Eight intervals across a 90 cm shoulder resolve a pair of ruts.
    # Every shared diagonal stays on its original plane.
    i, j = edges.T
    new = vertices[np.repeat(i, n)].copy()
    fraction = np.tile(np.arange(1, divisions)/divisions, len(i))
    for key in ('position', 'normal', 'tangent', 'uv'):
        delta = vertices[key][j]-vertices[key][i]
        new[key] += fraction[:, None]*np.repeat(delta, n, axis=0)
    normal, tangent = new['normal'], new['tangent']
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    tangent -= normal*np.sum(normal*tangent, axis=1, keepdims=True)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    for shift in (0, 8, 16, 24):
        c = ((vertices['color'] >> shift) & 255).astype(float)
        values = np.repeat(c[i], n)+fraction*np.repeat(c[j]-c[i], n)
        if not shift:
            new['color'] = 0
        new['color'] |= np.rint(values).astype('<u4') << shift
    line = np.column_stack((i, np.arange(len(new)).reshape(-1, n)+len(vertices), j))
    ids = np.zeros_like(faces)
    ids[split] = mapping.ravel()
    count = split.sum(axis=1)
    result = [faces[count == 0]]

    def fan(p, q, r):
        result.append(np.stack((p, q, r), axis=-1).reshape(-1, 3))

    for splits in (1, 2):
        rows = np.flatnonzero(count == splits)
        if not len(rows):
            continue
        # With two cut edges rotate the lone corner to the front.
        first = np.argmax(split[rows], axis=1) if splits == 1 else (np.argmin(split[rows], axis=1)+2) % 3
        last = (first+2) % 3
        p = line[ids[rows, first]]
        p = np.where((p[:, 0] == faces[rows, first])[:, None], p, p[:, ::-1])
        if splits == 1:
            fan(p[:, :-1], p[:, 1:], np.repeat(faces[rows, last, None], divisions, axis=1))
        else:
            q = line[ids[rows, last]]
            q = np.where((p[:, 0] == q[:, 0])[:, None], q, q[:, ::-1])
            fan(p[:, :-1], p[:, 1:], q[:, 1:])
            fan(p[:, 1:-1], q[:, 2:], q[:, 1:-1])
    return np.concatenate((vertices, new)), np.vstack(result)


def _shoulder_projection(lane, station):
    """Use the same adjacent road segments as plant clearance, in render space."""
    from scipy.spatial import cKDTree
    from greece_soft_fill import _RoadProfiles

    # The two nearest samples can be on different legs of a switchback,
    # or on the same side of a point at a change in survey spacing.
    centre = lane[:, 3]/100.
    across = (lane[:, -1, :2]-lane[:, 0, :2])/100.
    width = np.linalg.norm(across, axis=1)
    route = SimpleNamespace(points=centre, index=cKDTree(centre[:, :2]), station=station,
                            width=width, road={'road_right': across/width[:, None]}, info={})
    profile = _RoadProfiles(route, measure=False)

    def project(xy):
        along, offset = np.empty((2, len(xy)))
        for start in range(0, len(xy), 32000):
            rows = slice(start, start+32000)
            s, side, distance, _ = profile._project(xy[rows], sorted_candidates=True)
            along[rows], offset[rows] = s, side*distance
        return along, offset

    return project


def _passes(cuts, along, offset):
    """Offset two overlapping inner-wheel passes through the churned fringe."""
    centre = np.interp(along, cuts.station, cuts.offset)
    side = np.sign(centre)
    x = (offset-centre)*side
    # A later driver clips a little farther in. Vary the difference
    # slowly over the arc. Each compressed track has a rounded lip.
    first = (x+.102+.032*np.sin(.51*along))/.092
    second = (x-.126-.043*np.sin(.61*along))/.087
    a = np.exp(-.5*first**2)
    b = np.exp(-.5*second**2)*(.71+.21*np.cos(.63*along))
    envelope = weight(cuts, along, offset, radius=.16)
    # Shade shallow ruts in the verge without lowering the contact mesh.
    slope = envelope*(.29*first*a+.26*second*b)
    return envelope*np.maximum(a, b), side*slope


def _relief(vertices, worn, slope):
    normal = vertices['normal'][worn]
    tangent = vertices['tangent'][worn]
    normal -= slope[worn, None]*tangent
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    tangent -= normal*np.sum(normal*tangent, axis=1, keepdims=True)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    vertices['normal'][worn] = normal
    vertices['tangent'][worn] = tangent


def scuff(vertices, faces, cuts, lane, lip):
    """Expose the forest floor along the loaded wheel, fading into grass."""
    if not cuts.apex:
        return vertices, faces
    project = _shoulder_projection(lane, cuts.station)

    along, offset = project(vertices['position'][:, :2]/100.)
    active = weight(cuts, along, offset, radius=1.) > .01
    old = len(vertices)
    vertices, faces = _refine(vertices, faces, active, lip)
    s, x = project(vertices['position'][old:, :2]/100.)
    along, offset = np.r_[along, s], np.r_[offset, x]
    # A broader churned fringe softens the tread. Retain both material
    # boundaries and never sample the lane side of the forest trim.
    u = vertices['uv'][:, 0]
    core = weight(cuts, along, offset)
    fringe = weight(cuts, along, offset, radius=.17)
    passes, slope = _passes(cuts, along, offset)
    pressure = (.29*core+.21*fringe+.5*passes)*(.94+.06*np.cos(3.4*along+.73*np.sin(1.7*along)))
    worn = (pressure > 0.) & (u >= lip) & (u < 1.)
    _relief(vertices, worn, slope)
    f = pressure[worn]
    u[worn] += f*(.28-u[worn])
    color = vertices['color'][worn]
    alpha = (color >> 24).astype(float)
    color = np.rint(alpha+f*(85.-alpha)).astype('<u4') << 24
    color |= np.rint(23*f).astype('<u4') << 16
    color |= np.rint(121*f).astype('<u4') << 8
    vertices['color'][worn] = color
    return vertices, faces
