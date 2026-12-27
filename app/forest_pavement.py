"""Apply the installed Munster surface to Contour's own measured forest road."""
from hashlib import sha256
import re
import struct
from types import SimpleNamespace

import numpy as np

ROOT = '/Game/Environments/AlsaceS2Munster/'
LANE = ROOT+'AsphaltMaterial/MI_MunsterAsphalt1'
INNER_PARENT = LANE+'SideFirstChildInner'
FOREST_INNER = INNER_PARENT+'Forest'
TRIM_U = .2
INNER_FRACTION = .52
EDGE_U = .68
# The survey can rise more than a metre across the first 90 cm.
# Limit the soil-facing end of the outer transition on the slope.
TRIM_HEIGHT = .12
EDGE_PARENT = LANE+'SideFirstChildOuter'
FOREST_EDGE = EDGE_PARENT+'Forest'
OUTER = ROOT+'AsphaltMaterialInstances/MI_MunsterAsphalt1Side1030OuterForest'
SOIL = ROOT+'TerrainMaterialInstances/MI_Terrain9MatBlend1030'
STYLE = 'forest-asphalt-v1'
# The gravel period leaves a transverse wet reflection seam. Both fine
# layers must advance whole multiples of the Munster wet mask (.04),
# patch mask (.2) and external trim (1.3) scales at the same boundary.
ASPHALT_PERIOD = 100


def _grass():
    """Munster's green grass and moss occupy different slots from the Welsh mix."""
    from ground_masks import SIDE
    from PIL import Image

    phase = (np.arange(SIDE)+.5)*(2*np.pi/SIDE)
    u, v = np.meshgrid(phase, phase)
    stands = .51*np.sin(3*u+v+.85*np.cos(v*5)) + .29*np.cos(4*v+u) + .2*np.sin(5*u-7*v)
    flecks = .6*np.sin(11*u+8*v+stands) + .4*np.cos(19*v-10*u)
    a = np.zeros((SIDE, SIDE, 4), np.uint8)
    b = np.zeros_like(a)
    a[..., 2] = 255
    # Small patches across a 350 m soil tile. Periodic slopes keep the
    # bump field continuous under texture wrapping, without fixed shade.
    clumps = np.sin(23*u+17*v+3*flecks)*np.cos(13*v-8*u+stands)
    b[..., 1] = np.rint(np.clip(194+59*stands+35*flecks+27*clumps, 109, 255))
    b[..., 2] = np.rint(np.clip(33-43*stands+26*flecks-16*clumps, 0, 85))
    relief = .49*flecks + .32*clumps
    n = np.full((SIDE, SIDE, 3), 255, dtype=np.uint8)
    for channel, axis in enumerate((1, 0)):
        delta = np.roll(relief, 1, axis)-np.roll(relief, -1, axis)
        n[..., channel] = np.rint(128+15*delta)
    return {'M1': Image.fromarray(a), 'M2': Image.fromarray(b), 'N': Image.fromarray(n)}


def _link_parent(art, source, parent, target):
    """Change only the parent package name, retaining its export and public hash."""
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    template, raw = art[asset_file(source)]
    original, data = art[asset_file(target)]
    base, linked = Package(raw), Package(data)
    refs = [i for i, obj in enumerate(base.imports)
            if obj >> 62 == 2 and import_path(base, -1-i) == parent]
    if (base.name != source or len(refs) != 1 or linked.name != target
            or original != asset_file(parent) or linked.exports[0].name != parent.rsplit('/', 1)[1]):
        raise ValueError('Unrecognized asphalt edge parent.')
    saved = Package(rename_package(raw, lambda n: target if n == parent else n))
    index = saved.imports[refs[0]] & 0xffffffff
    value, = struct.unpack_from('<Q', saved.d, saved.imported_hashes_off + 8*index)
    expected = [target if n == parent else n for n in base.imported_package_names()]
    if (saved.name != source or saved.imports != base.imports or not value
            or saved.imported_package_names() != expected
            or value != linked.exports[0].public_hash
            or saved.d[saved.header_size:] != base.d[base.header_size:]):
        raise ValueError('Local asphalt edge failed parent readback.')
    art[asset_file(source)] = (template, saved.d)


def _edge_parent(game, art, root, lane, trim):
    """Follow the installed 1030 forest trim through both compiled parents."""
    from forest_material import override

    # Forest1 already has a darker, less uniform base than Gravel1. Tint
    # lives on the general outer parent. The forest child supplies the
    # forest-floor texture and overrides the exterior specular response.
    edge = root+EDGE_PARENT.rsplit('/', 1)[1]
    forest = root+FOREST_EDGE.rsplit('/', 1)[1]
    art.update(override(game, EDGE_PARENT, edge, {
        'Base_Tint_Exterior': ((.6, .6, .6, 0.), (.55, .56, .55, 0.)),
    }))
    art.update(override(game, FOREST_EDGE, forest, {
        'Trim_SpecularExteriorNear': (.5, .14),
        'Trim_SpecularExteriorFar': (.05, .035),
    }))
    _link_parent(art, edge, LANE, lane)
    _link_parent(art, forest, EDGE_PARENT, edge)
    _link_parent(art, trim, FOREST_EDGE, forest)


def _inner_edge(game, art, root, lane):
    """The stock forest inner strip has a lane parent and no terrain masks."""
    from forest_material import override
    from goldhill_bend_native import asset_file
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    local = root+INNER_PARENT.rsplit('/', 1)[1]
    art.update(override(game, INNER_PARENT, local, {
        'Base_Tint_Exterior': ((.6, .6, .6, 0.), (.55, .56, .55, 0.)),
        'Trim_SpecularExteriorNear': (.2, .10),
        'Trim_SpecularExteriorFar': (.05, .035),
    }))
    _link_parent(art, local, LANE, lane)
    path = root+'MI_RoadInner'
    base = Package(game.read(asset_file(FOREST_INNER)))
    names = {FOREST_INNER: path, FOREST_INNER.rsplit('/', 1)[1]: 'MI_RoadInner'}
    saved = Package(rename_package(base.d, lambda n: names.get(n, n)))
    if (base.name != FOREST_INNER or saved.name != path or saved.exports[0].name != 'MI_RoadInner'
            or saved.d[saved.header_size:] != base.d[base.header_size:]
            or saved.imported_package_names() != base.imported_package_names()):
        raise ValueError('Unexpected forest inner trim.')
    art[asset_file(path)] = (asset_file(FOREST_INNER), saved.d)
    _link_parent(art, path, INNER_PARENT, local)


def _materials(game, level):
    from ground_masks import _texture, _material, INPUTS
    from forest_material import override

    if not re.fullmatch(r'ContourLidar[0-9a-f]{12}', level) or game.build != '26756580':
        raise ValueError('Expected a local Contour survey on a supported build.')
    root = '/Game/Stagegen/' + level + '/ContinuousGround/'
    targets = {s: root+'T_Soil'+s for s in INPUTS.values()}
    art = {}
    for name, image in _grass().items():
        art.update(_texture(game, targets[name], image, name == 'N'))
    trim, soil = root+'MI_RoadEdge', root+'MI_Soil'
    for source, target in ((SOIL, soil), (OUTER, trim)):
        _material(game, source, target, targets, art, tile=ROOT+'TerrainMasks/T_Munster1030_')
    lane = root+LANE.rsplit('/', 1)[1]
    art.update(override(game, LANE, lane, {
        'Base_Tint': ((.5, .5, .5, 0.), (.495, .525, .568, 0.)),
        'AsphaltTyreMarks_PersistentTyreMarksIntensity': (.2, .13),
        'AsphaltTyreMarks_VertexColorRemapMiddleValue': (1.6, 1.2),
        'AsphaltTyreMarks_NormalBlendPower': (.6, .48),
    }))
    _edge_parent(game, art, root, lane, trim)
    _inner_edge(game, art, root, lane)
    if any(not target.startswith('acr/Content/'+root[6:]) or target == source
           for target, (source, _) in art.items()):
        raise ValueError('Pavement artwork escaped the local stage.')
    return art, lane, trim, soil, targets


def _separation(stations):
    """Keep the two worn trajectories independent through every survey row."""
    s = stations[:, 0]
    # Snap extrema to rows so a triangle cannot straddle both sides of
    # a turn and collapse the fourth pair back into a single line.
    steps = max(1, round((s[-1]-s[0])/32))
    pivots = np.unique(np.searchsorted(s, np.linspace(s[0], s[-1], steps+1)))
    phase = np.interp(s, s[pivots], np.arange(len(pivots)) % 2)-.5
    return (.22+.11*np.sin(np.pi*phase)+.12*phase)[:, None]


def _texture_station(s):
    """Break up the wet motif without moving the lane or the worn paths.

    Keep the two fine layers in lockstep. The offset is bounded by 3.1 m
    and its derivative by .03206, so the map stays strictly increasing.
    """
    return s + 2.4*np.sin(.0084*s) + .7*np.sin(.017*s)


def _racing_line(station, bend, visual, shift):
    """Position the paired wheel paths on the visible asphalt, in metres."""
    from habitat import smooth

    s = station[:, 0]
    # At a route cap one of the two heading chords has zero length.
    # Extend the nearest measured heading rather than trusting atan2(0, 0).
    def turn(distance):
        return np.interp(s+distance, s[1:-1], bend[1:-1, 0])

    # Set up wide for a bend, clip its inside, then let the car run out.
    # In a linked sequence a following opposite turn reinforces the exit.
    here = (.25*turn(-3.)+.5*turn(0.)+.25*turn(3.))[:, None]
    ahead = (.25*turn(10.)+.5*turn(16.)+.25*turn(22.))[:, None]
    behind = (.25*turn(-10.)+.5*turn(-16.)+.25*turn(-22.))[:, None]
    apex = smooth((abs(here)-.11)/.72)
    braking = smooth((abs(ahead)-.28)/.53)
    load = np.maximum(apex, .65*braking)
    drift = .085*np.sin(.153*station)+.11*np.sin(.047*station+.5)
    target = 1.25*here+(1.-apex)*(drift-.49*ahead-.34*behind)
    # Keep the outside wheel and its footprint clear of the dirt when
    # the measured width pinches or a cut narrows one shoulder.
    room = np.maximum(0., visual/2.-1.)
    return shift+np.clip(target, -room, room), load


def _project(rows, x, s, span, tangent, bend, line, load, *, edge=None, damage=None):
    """Fit four noncollapsed texture pairs to this survey, in metres.

    Keep U0 in 0..1 across the lane and restart it at both edges. The
    shoulder and verge share a single outward fade. The finer second
    material has approximately half a repeat across the asphalt. Use the
    surveyed bend for two independent wheel paths on the fourth pair.
    """
    if np.any(span <= 0) or not np.isfinite(span).all():
        raise ValueError('A measured asphalt strip has zero or invalid width.')
    u = x/span
    wear = x-line
    uv = rows['uv']
    uv[..., 0] = .5+u if edge is None else edge
    # U grows to the right. Increasing V points back down the route.
    # Across a shift the two local fine coordinates are both close to
    # +/-50 repeats, on the same half-precision grid.
    fine = -np.rint(_texture_station(s)*8)/32
    uv[..., 1] = fine
    uv[..., 2] = .5+.4937*u
    uv[..., 3] = fine/2.
    uv[..., 4] = .5-wear/5.5
    coarse = -np.rint(s*20.48)/2048
    # The slow coordinate follows physical stations. After the phase
    # drift a duplicated row can straddle two different half grids near
    # +/-2. Use the coarser grid at the actual shifted boundaries, even
    # when the spacing between survey rows exceeds one fine repeat.
    origins = np.floor(fine/ASPHALT_PERIOD+.5+1.e-10)
    seam = np.zeros_like(fine, dtype=bool)
    seam[:-1] = origins[:-1] != origins[1:]
    uv[..., 5] = np.where(seam, np.rint(coarse*512)/512, coarse)
    separation = _separation(s)-.22
    uv[..., 6] = -.54*wear+(.5*.54/.565)*separation
    uv[..., 7] = .565*wear+.5*separation
    n = rows['normal']
    t = tangent-n*np.sum(tangent*n, axis=-1, keepdims=True)
    length = np.linalg.norm(t, axis=-1, keepdims=True)
    if np.any(length < 1.e-7):
        raise ValueError('A pavement tangent collapsed.')
    rows['tangent'] = t/length
    # Sampled Munster centre vertices reach about 200 alpha and 20 red
    # in tight corners. Keep the long straight runs substantially lighter.
    patch = .5+.31*np.sin(.071*s)+.19*np.cos(.162*s)
    alpha = np.rint(8+20*patch+(148+62*patch)*load).astype('<u4')
    red = (3*patch+20*load)*np.maximum(0, 1-4*u*u)
    green = 145*np.clip(2*u*bend, 0, 1)**2
    if damage is not None:
        # Use the same local mask as the physical depressions. Keep the
        # wheel paths and the shoulder blend independent of this patch.
        damage = np.asarray(damage, dtype=float)
        if (damage.shape != x.shape or not np.isfinite(damage).all()
                or np.any(damage < 0.) or np.any(damage > 1.)):
            raise ValueError('Expected pavement wear in [0, 1] at every lane vertex.')
        red = np.maximum(red, 24*damage)
        green = np.maximum(green, 198*damage)
    red = np.rint(red).astype('<u4')
    green = np.rint(green).astype('<u4')
    if edge is not None:
        # The installed Munster outer edge ramps to about 240 alpha.
        # Retain the actual lane at the join and finish on a neutral verge.
        end = np.rint(214+36*patch).astype('<u4')
        alpha = np.where(edge == 1., end, alpha)
        green = np.where(edge == 1., 0, green).astype('<u4')
    rows['color'] = (alpha << 24) | (red << 16) | (green << 8)


def _clip_triangles(positions, faces, u, *, bank=False, lane=False):
    """Cut each visible or contact triangle in its plane, including shared diagonals."""
    # The optional first cut clips the entire pair of trim materials.
    # Outside U stores the reciprocal of the usable shoulder fraction.
    if lane:
        # Signed exterior distance in normalised lane coordinates.
        # Both new boundaries lie inside the outermost road columns.
        u = np.maximum(-u, u-1.)
    limit = 0. if lane else (1. if bank else TRIM_U)
    inside = u < limit
    counts = inside[faces].sum(axis=1)
    mixed = (counts == 1) | (counts == 2)
    if not mixed.any() or (not lane and (counts == 3).any()):
        raise ValueError('Expected a two-column asphalt shoulder.')
    # Rotate each face to put its lone inner or outer corner first.
    triangles = faces[mixed]
    lone = counts[mixed] == 1
    pivot = np.argmax(inside[triangles] == lone[:, None], axis=1)
    a, b, c = np.take_along_axis(triangles, (pivot[:, None]+np.arange(3)) % 3, axis=1).T
    # Store one crossing per undirected edge. Use the lane as the
    # interpolation origin so both sides of a precision seam agree.
    edges = np.vstack((np.stack([a, b], axis=1), np.stack([a, c], axis=1)))
    edges = np.where(inside[edges[:, :1]], edges, edges[:, ::-1])
    pairs, inverse = np.unique(edges, axis=0, return_inverse=True)
    i, j = pairs.T
    cut = u[j] > limit
    cross = j.copy()
    cross[cut] = len(positions)+np.arange(cut.sum())
    i, j = i[cut], j[cut]
    if lane:
        a0, a1 = u[i], u[j]
        fraction = -a0/(a1-a0)
    else:
        fraction = 1./u[j] if bank else np.full(len(i), INNER_FRACTION)
    shared = positions[i]+fraction[:, None]*(positions[j]-positions[i])
    xyz = np.concatenate((positions, shared))
    p, q = cross[inverse.ravel()].reshape(2, -1)
    apex = np.stack([a, p, q], axis=1)
    tail = np.stack([p, b, c], axis=1)
    base = np.stack([p, c, q], axis=1)
    # Every parent must retain its oriented area in its original plane.
    def area(ids):
        points = xyz[ids]
        return np.cross(points[:, 1]-points[:, 0], points[:, 2]-points[:, 0])

    original = area(triangles)
    children = area(apex)+area(tail)+area(base)
    if not np.allclose(original, children, atol=1.e-7, rtol=1.e-9):
        raise ValueError('Invalid shoulder partition.')

    # At an end cap the cut touches an existing vertex. Omit the
    # resulting zero-area child rather than exporting a degenerate face.
    def band(which):
        idx = np.vstack((apex[lone == which], tail[lone != which], base[lone != which]))
        idx = np.vstack((idx, faces[counts == (3 if which else 0)]))
        valid = np.all(idx != np.roll(idx, 1, axis=1), axis=1)
        return idx[valid]

    return xyz, i, j, fraction, band(True), band(False)


def _partition(section, *, bank=False, lane=False):
    """Cut the visible lane and interpolate its material attributes at each seam."""
    from cook import arrays
    from continuous_ground import _section
    from elatia_road_shoulder import attrs

    v, faces = attrs(section), arrays(section)[1]
    u = v['uv'][:, 0]
    xyz, i, j, fraction, inside, outside = _clip_triangles(
        v['position'], faces, u, lane=lane, bank=bank)
    left, right = v[i], v[j]
    shared = left.copy()
    shared['position'] = xyz[len(v):]
    for key in ('normal', 'tangent', 'uv'):
        shared[key] += fraction[:, None]*(right[key]-left[key])
    # Reserve distinct half-float V values along a diagonal. The lane's
    # detached margin has a second cut, so allow an additional step
    # towards its outside corner where the survey spacing permits.
    start, end = left['uv'][:, 1].astype('f2'), right['uv'][:, 1].astype('f2')
    low, high = np.nextafter(start, end), np.nextafter(end, start)
    if lane:
        next_high = np.nextafter(high, start)
        high = np.where((end-start)*(next_high-low) >= 0, next_high, high)
    coord = shared['uv'][:, 1]
    diagonal = (start != end) & ((end-start)*(high-low) >= 0)
    coord[diagonal] = np.clip(coord, np.minimum(low, high), np.maximum(low, high))[diagonal]
    if not lane and not bank:
        # An already split diagonal may only span a single half step.
        # Give the small outer triangle that step.
        one = (start != end) & ~diagonal
        coord[one] = start[one]
    shared['uv'][:, 3] = coord/2.
    if bank:
        # End the lane's shading influence at the cut, even on steep
        # faces. Both the forest floor and the outer strip use this normal.
        shared['normal'] = right['normal']
    normal, tangent = shared['normal'], shared['tangent']
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    tangent -= normal*np.sum(normal*tangent, axis=1, keepdims=True)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    shared['uv'][:, 0] = (shared['uv'][:, 0] > .5) if lane else (1. if bank else TRIM_U)
    colors = shared['color']
    colors[:] = 0
    for shift in (0, 8, 16, 24):
        x = (left['color'] >> shift) & 255
        y = (right['color'] >> shift) & 255
        value = x if lane else (y if bank else np.rint((1.-fraction)*x+fraction*y))
        colors |= value.astype('<u4') << shift
    vertices = np.concatenate([v, shared])
    if not np.isfinite(normal).all() or not np.isfinite(tangent).all():
        raise ValueError('Invalid shoulder partition.')

    inside_section = _section(vertices, inside) if len(inside) else None
    if lane:
        # Start a fresh shoulder coordinate on the detached margin.
        # Original outer corners are at 1, seam vertices at 0. Reuse
        # the cap vertex at the trim split to avoid a T-junction.
        vertices['uv'][:, 0] = 0.
        vertices['uv'][:len(v), 0] = np.where((u == 0.) | (u == 1.), TRIM_U, 1.)
    return inside_section, _section(vertices, outside) if len(outside) else None


def _bank_limit(height):
    """Bound the vertical change as well as the width of the two strips."""
    u = np.maximum(1., abs(height)/TRIM_HEIGHT)
    # Avoid slivers where a cut would almost coincide with the outer row.
    return np.where(u > 1.001, np.maximum(u, 1.025), 1.)


def _insets(station, span, edges, rise):
    """Reserve a strip of the measured surface before each bank starts.

    Work in metres along the route, independently on the two sides. On
    wide roads reserve more earth, particularly where the shoulder runs
    into a cut. Keep the centre of very narrow tracks open, and never
    move the new seam past the first transverse column.
    """
    from scipy.ndimage import gaussian_filter1d

    s = station-station[0]
    if (not np.isfinite(edges).all() or np.any(edges <= .001)
            or not np.isfinite(rise).all() or np.any(span <= 0)):
        raise ValueError('Invalid pavement cross section.')
    limit = np.minimum(.86*edges, np.maximum(.06*span, .5*(span-2.9)))
    room = np.clip((span-3.4)/2., 0., 1.)
    bank = np.clip((np.abs(rise)-.06)/.48, 0., 1.)
    half = span/2
    # Let the two edges breathe independently over several car lengths,
    # even on constant-width surveys. Retain the full reserve on steep cuts.
    phase = np.array([[0.], [1.9]])
    drift = (.093*np.sin(.084*s+phase)+.077*np.sin(.177*s-1.3*phase)
             +.058*np.cos(.261*s+.74*phase))
    desired = half-(.24+.46*room+.24*bank+room*(1.-bank)*drift)
    # Filter the visible half width, not the margin. Otherwise a brief
    # narrowing of the survey can put a kink in the edge of the asphalt.
    grid = np.linspace(0., s[-1], max(2, int(np.ceil(s[-1]*2))+1))
    values = np.array([np.interp(grid, s, side) for side in desired])
    smooth = gaussian_filter1d(values, 4./max(.5, grid[1]), axis=1, mode='nearest')
    target = np.array([np.interp(s, grid, side) for side in smooth])
    ramp = .045*s

    def envelope(x):
        # Lower envelope of the allowable tapers in both directions.
        forward = np.minimum.accumulate(x-ramp, axis=1)+ramp
        return np.minimum.accumulate((forward+ramp)[:, ::-1], axis=1)[:, ::-1]-ramp

    # A survey pinch may be too abrupt for any feasible smooth line
    # within one column. Respect the original cross section there.
    end = np.minimum(ramp, ramp[-1]-ramp)
    minimum = np.minimum(limit, np.minimum(.06*span, end))
    lo = half-np.minimum(limit, end)
    hi = half-minimum
    visible = np.maximum(envelope(np.minimum(target, hi)), -envelope(-lo))
    result = half-np.clip(visible, lo, hi)
    result[:, [0, -1]] = 0.
    return result


def _verge(lane, shoulder, cuts, survey):
    """Lay both bands on the pavement margin, then fade into the soil."""
    from cook import arrays
    from continuous_ground import _section
    from elatia_road_shoulder import attrs
    from munster_cuts import scuff

    centre, margin = _partition(lane, lane=True)
    inner, outer = _partition(margin)
    # Both sides of the old lane edge use the same UV, colour and
    # tangent frame. The road no longer reaches the climbing part.
    v, w = attrs(outer).copy(), attrs(shoulder).copy()
    v['uv'][:, 0] = np.where(v['uv'][:, 0] == 1., EDGE_U, TRIM_U)
    w['uv'][:, 0] = np.where(w['uv'][:, 0] == 0., EDGE_U, w['uv'][:, 0])
    faces = np.vstack((arrays(outer)[1], arrays(shoulder)[1]+len(v)))
    # Weld the former material boundary within this section. Preserve
    # separate copies at the longitudinal precision boundaries.
    joined = np.concatenate((v, w))
    keys = np.column_stack((joined['position'], joined['uv'][:, 1]))
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    remap = first[inverse.ravel()]
    joined, faces = scuff(joined, remap[faces], cuts, survey, EDGE_U)
    return centre, inner, _section(joined, faces)



def _lane_coordinates(station, pos, shoulders):
    """Shared visual and tyre-contact widths from the same world-space survey."""
    across = pos[:, -1:] - pos[:, :1]
    span = np.linalg.norm(across[..., :2], axis=2)/100
    x = np.linalg.norm((pos-pos[:, :1])[..., :2], axis=2)/100-span/2
    lip = pos[:, [0, -1], 2].T
    rise = (shoulders[[0, 1], :, [0, 1], 2]-lip)/100
    edge_width = np.vstack((x[:, 1]-x[:, 0], x[:, -1]-x[:, -2]))
    inset = _insets(station, span[:, 0], edge_width, rise)
    visual = span-inset.sum(axis=0)[:, None]
    shift = (inset[0]-inset[1])[:, None]/2.
    u = .5+(x-shift)/visual
    u[[0, -1], 0] = 0.
    u[[0, -1], -1] = 1.
    return SimpleNamespace(x=x, across=across, span=span, visual=visual, shift=shift, u=u, rise=rise)


def _sections(parts, track):
    """Retain the surveyed surface while splitting the two shoulder materials."""
    from cook import arrays
    from continuous_ground import _section, shared_normals
    from munster_banks import bank_uv
    from procmesh import write_section
    from elatia_road_shoulder import attrs
    from gravel_surface import _bend_wear
    from gravel_uv import local_section
    from munster_cuts import plan

    s = np.asarray(track.station)[:, None]
    source = attrs(parts[0])
    if (len(source) != 7*len(s) or source['uv'].shape[1] != 8
            or len(s) < 3 or np.any(np.diff(s[:, 0]) <= 0) or not np.isfinite(s).all()):
        raise ValueError('Expected seven driving columns and strictly increasing stations.')
    lane = source.reshape(len(s), 7).copy()
    inner = np.empty((2, len(s), 2), dtype=lane.dtype)
    inner[:] = lane[0, 0]
    inner['position'] = attrs(parts[1])['position'].reshape(2, len(s), 2, 3)
    pos = lane['position']
    profile = _lane_coordinates(s[:, 0], pos, inner['position'])
    x, across, span = profile.x, profile.across, profile.span
    visual, shift = profile.visual, profile.shift
    _, turn = _bend_wear(parts[0], np.repeat(s[:, 0], 7))
    bend = turn[:, None]
    line, load = _racing_line(s, bend, visual, shift)
    cuts = plan(track)
    # Lead the inner tyre onto the scuffed line, retaining the ordinary
    # road-bound trajectory on the approach and on uncuttable bends.
    line += cuts.strength[:, None]*(cuts.offset[:, None]-.78*cuts.side[:, None]-line)
    _project(lane, x, s, span, across, bend, line, load, damage=track.road.get('pavement_wear'))
    lane['uv'][..., 0] = profile.u
    records = [attrs(p) for p in parts[1:]]
    all_ground = np.concatenate(records)
    normals, welded = shared_normals(lane.ravel(), all_ground)
    inner['normal'] = normals[:inner.size].reshape(2, len(s), 2, 3)
    ground = all_ground[inner.size:]
    normals = normals[inner.size:]
    offsets = np.cumsum([0]+[len(a) for a in records[1:-1]])
    faces = np.vstack([arrays(p)[1]+k for p, k in zip(parts[2:], offsets, strict=True)])
    # The original surveyed edge is now part-way through the fade.
    # Keep the exterior alpha continuous on both sides of this seam.
    for i, j, sign in ((0, 0, -1), (1, -1, 1)):
        edge = pos[:, [j]]
        strip = inner[i]
        np.testing.assert_allclose(strip['position'][:, 1-i], edge[:, 0], atol=.001, rtol=0)
        distance = np.linalg.norm((strip['position']-edge)[..., :2], axis=2)/100
        width = distance.max(axis=1, keepdims=True)
        if np.any(width < .001):
            raise ValueError('A shoulder has no width.')
        _project(strip, sign*(span/2+distance), s, span, across, bend, line, load, edge=distance/width)
        # Break up the moist soil line over shorter distances than the
        # road width. Give both copies of this shared row the same mask.
        along = s[1:-1, 0]
        coverage = EDGE_U+.078*np.sin(.78*along+sign)+.054*np.cos(1.75*along-2*sign)
        fade = np.rint((strip['color'][1:-1, i] >> 24)*coverage).astype('<u4') << 24
        strip['color'][1:-1, 1-i] = fade
        lane['color'][1:-1, j] = fade
        # Use the same fraction on every edge incident to an outer
        # corner. On its diagonal this clips the interpolated rise above
        # the road edge just as on a transverse edge.
        strip['uv'][:, i, 0] = _bank_limit((strip['position'][:, i, 2]-edge[:, 0, 2])/100)
        # Use existing lane vertices at the start and finish caps.
        strip['uv'][[0, -1], i, 0] = 1.
        strip['uv'][[0, -1], 1-i, 0] = TRIM_U
    sections = []
    splits = []
    for vertices, part in zip((lane, inner), parts[:2], strict=True):
        original = _section(vertices.ravel(), arrays(part)[1])
        local, count = local_section(original, metres_per_tile=4., shift_last=False, period=ASPHALT_PERIOD)
        sections.append(local)
        splits.append(count)
    for part, section in zip(parts[:2], sections, strict=True):
        xyz, tris, _ = arrays(part)
        p, f, _ = arrays(section)
        np.testing.assert_array_equal(p[f], xyz[tris])
    # The soil material takes over above the shortened shoulder. Reuse
    # original triangles on flat sections, including the two survey caps.
    if inner['uv'][..., 0].max() > 1.:
        sections[1], bank = _partition(sections[1], bank=True)
        wall = attrs(bank)
        faces = np.vstack((faces, arrays(bank)[1]+len(ground)))
        normals = np.vstack((normals, wall['normal']))
        positions = np.vstack((ground['position'], wall['position']))
    else:
        positions = ground['position']
    # Unfold the soil on measured banks, retaining the shared edge and rim.
    tangent = np.array([1., 0., 0.])-normals*normals[:, :1]
    steep = np.linalg.norm(tangent, axis=1) < 1.e-6
    tangent[steep] = np.array([0., 1., 0.])-normals[steep]*normals[steep, 1:2]
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    sections.append(write_section(positions, faces[:, [0, 2, 1]],
                                  source_uv=bank_uv(positions, faces, attrs(sections[1])['position'], normals), source_normals=normals,
                                  source_tangents=tangent,
                                  source_colors=np.full(len(positions), source['color'][0], dtype='<u4')))
    p, f, _ = arrays(sections[2])
    np.testing.assert_array_equal(p[f], positions[faces])
    sections[:2] = _verge(*sections[:2], cuts, pos)
    # Both strips inherit the lane's precision boundaries.
    splits.append(splits[-1])
    return sections, splits, dict(inner=len(arrays(sections[1])[1]),
                                  shoulder=len(arrays(sections[2])[1]), soil=len(f)), welded


def apply(raw, game, track, progress):
    from cook import component
    from goldhill_bend_native import with_dependencies
    from native import add_materials, import_path
    from new_stage_cook import PALETTE
    from procmesh import read_component
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    if track.road['surface'] != 'asphalt' or game.build != '26756580':
        raise ValueError('Unsupported pavement surface or game build.')
    progress('Laying forest asphalt and blending the verge.')
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    names = [import_path(pk, ref) for ref in refs]
    if names[:3] != [LANE, PALETTE['gravel'], PALETTE['soil']] or set(names[3:]) - {PALETTE['soil']}:
        raise ValueError('Expected a fresh measured forest road.')
    sections, splits, counts, welded = _sections(parts, track)
    art, lane, trim, soil, masks = _materials(game, track.level)
    resolver = SimpleNamespace(read=lambda path: art[path][1] if path in art else game.read(path))
    inner = trim.rsplit('/', 1)[0]+'/MI_RoadInner'
    paths = [lane, inner, trim, soil]
    enriched, added = add_materials(pk, resolver, paths)
    enriched = with_dependencies(enriched, {index: list(added.values())})
    refs = [added[p] for p in paths]
    body = (head + struct.pack('<I', len(sections)) + b''.join(sections) + border
            + box.astype('<f8').tobytes() + struct.pack(f'<I{len(refs)}i', len(refs), *refs) + tail)
    result = rewrite_package(enriched, {index: body})
    after = Package(result)
    meshes, actual = read_component(after.export_bytes(after.exports[index]))
    if (len(meshes) != len(sections) or actual != refs or [import_path(after, r) for r in refs] != paths
            or component(after, True)[2] != sections
            or any(after.export_bytes(after.exports[i]) != pk.export_bytes(e)
                   for i, e in enumerate(pk.exports) if i != index)):
        raise ValueError('Pavement altered a protected export or material.')
    return result, art, dict(
        style=STYLE, material=soil, roadside_material=trim, shared_inputs=masks,
        road_material=lane, shoulder_material=trim, inner_material=inner,
        forest_sources=[LANE, INNER_PARENT, FOREST_INNER, EDGE_PARENT, FOREST_EDGE, OUTER, SOIL],
        asphalt_uv=dict(repeats=ASPHALT_PERIOD, split_vertices=splits, channels=4),
        road_section_sha256=sha256(sections[0]).hexdigest(), terrain_sections=len(sections)-1,
        transition=dict(extra_width_per_side_m=0., nominal_blend_m=.9, trim_height_m=TRIM_HEIGHT,
                        target_edge_rate=.045, lane_subdivided=True,
                        shared_road_vertices=welded, triangles=counts, driving_section_unchanged=False,
                        driving_geometry_unchanged=True, terrain_triangles_unchanged=True, shoulder_subdivided=True))
