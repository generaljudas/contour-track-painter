"""Apply the installed Munster surface to Contour's own measured forest road."""
from hashlib import sha256
import struct
from types import SimpleNamespace

import numpy as np

ROOT = '/Game/Environments/AlsaceS2Munster/'
LANE = ROOT+'AsphaltMaterial/MI_MunsterAsphalt1'
EDGE_PARENT = LANE+'SideFirstChildOuter'
OUTER = ROOT+'AsphaltMaterialInstances/MI_MunsterAsphalt1Side1005PhysGrass'
SOIL = ROOT+'TerrainMaterialInstances/MI_Terrain9MatBlend1005'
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
    b[..., 1] = np.rint(np.clip(203+46*stands+20*flecks, 135, 255))
    b[..., 2] = np.rint(np.clip(29-31*stands+23*flecks, 0, 85))
    return {'M1': Image.fromarray(a), 'M2': Image.fromarray(b),
            'N': Image.new('RGB', (SIDE, SIDE), (128, 128, 255))}


def _edge_parent(game, art, root, lane, trim):
    """Darken the installed aggregate locally, preserving both parent hashes."""
    from forest_material import override
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    local = root+EDGE_PARENT.rsplit('/', 1)[1]
    art.update(override(game, EDGE_PARENT, local, {
        'Base_Tint_Exterior': ((.6, .6, .6, 0.), (.155, .128, .108, 0.)),
        'Trim_SpecularExteriorNear': (.1, .045),
        'Trim_SpecularExteriorFar': (.05, .035),
    }))
    for source, parent, target in ((local, LANE, lane), (trim, EDGE_PARENT, local)):
        template, raw = art[asset_file(source)]
        base = Package(raw)
        linked = Package(art[asset_file(target)][1])
        refs = [i for i, obj in enumerate(base.imports)
                if obj >> 62 == 2 and import_path(base, -1-i) == parent]
        if base.name != source or len(refs) != 1 or linked.name != target:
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


def _materials(game, level):
    from ground_masks import _texture, _material, INPUTS
    from forest_material import override

    root = '/Game/Stagegen/' + level + '/ContinuousGround/'
    targets = {s: root+'T_Soil'+s for s in INPUTS.values()}
    art = {}
    for name, image in _grass().items():
        art.update(_texture(game, targets[name], image, name == 'N'))
    trim, soil = root+'MI_RoadEdge', root+'MI_Soil'
    for source, target in ((SOIL, soil), (OUTER, trim)):
        _material(game, source, target, targets, art, tile=ROOT+'TerrainMasks/T_Munster1005_')
    lane = root+LANE.rsplit('/', 1)[1]
    art.update(override(game, LANE, lane, {
        'Base_Tint': ((.5, .5, .5, 0.), (.365, .383, .4, 0.)),
        'AsphaltTyreMarks_PersistentTyreMarksIntensity': (.2, .055),
        'AsphaltTyreMarks_VertexColorRemapMiddleValue': (1.6, .46),
        'AsphaltTyreMarks_NormalBlendPower': (.6, .28),
    }))
    _edge_parent(game, art, root, lane, trim)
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


def _project(rows, x, s, span, tangent, bend, *, edge=None):
    """Fit four noncollapsed texture pairs to this survey, in metres.

    Keep U0 in 0..1 across the lane and restart it at both edges. The
    shoulder and verge share a single outward fade. The finer second
    material has approximately half a repeat across the asphalt. Use the
    surveyed bend for two independent wheel paths on the fourth pair.
    """
    if np.any(span <= 0) or not np.isfinite(span).all():
        raise ValueError('A measured asphalt strip has zero or invalid width.')
    u = x/span
    drift = .085*np.sin(.153*s) + .11*np.sin(.047*s + .5)
    wear = x - drift - .32*bend
    uv = rows['uv']
    uv[..., 0] = .5+u if edge is None else edge
    # U grows to the right. Increasing V points back down the route.
    # Across a shift the two local fine coordinates are both close to
    # +/-50 repeats, on the same half-precision grid.
    fine = -np.rint(s*32)/128
    uv[..., 1] = fine
    uv[..., 2] = .5+.4937*u
    uv[..., 3] = fine/2.
    uv[..., 4] = .5-wear/5.5
    coarse = -np.rint(s*20.48)/2048
    # At a seam the slow coordinate moves from +/-2 to -/+2. Quantize
    # only near those boundaries to the coarser of the two half grids.
    seam = abs(fine % ASPHALT_PERIOD - ASPHALT_PERIOD/2) < 1.
    uv[..., 5] = np.where(seam, np.rint(coarse*512)/512, coarse)
    uv[..., 6] = -.54*wear+.05+.04*np.cos(.09*s)
    uv[..., 7] = -(.565/.54)*uv[..., 6]+_separation(s)
    n = rows['normal']
    t = tangent-n*np.sum(tangent*n, axis=-1, keepdims=True)
    length = np.linalg.norm(t, axis=-1, keepdims=True)
    if np.any(length < 1.e-7):
        raise ValueError('A pavement tangent collapsed.')
    rows['tangent'] = t/length
    # Stock colour ranges are small. Vary the wear across corners while
    # leaving the soil-facing channels at zero in the open centre.
    patch = .5+.31*np.sin(.071*s)+.19*np.cos(.162*s)
    alpha = np.rint(18*patch).astype('<u4')
    red = np.rint(2*patch*np.maximum(0, 1-4*u*u)).astype('<u4')
    green = np.rint(76*np.clip(2*u*bend, 0, 1)**2).astype('<u4')
    if edge is not None:
        # The installed Munster outer edge ramps to about 240 alpha.
        # Retain the actual lane at the join and finish on a neutral verge.
        end = np.rint(214+36*patch).astype('<u4')
        alpha = np.where(edge == 1., end, alpha)
        green = np.where(edge == 1., 0, green).astype('<u4')
    rows['color'] = (alpha << 24) | (red << 16) | (green << 8)


def _sections(parts, track):
    """Repaint the original triangles, splitting vertices only at texture seams."""
    from cook import arrays
    from continuous_ground import _section, shared_normals, terrain_uv
    from procmesh import write_section
    from elatia_road_shoulder import attrs
    from gravel_surface import _bend_wear
    from gravel_uv import local_section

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
    across = pos[:, -1:] - pos[:, :1]
    span = np.linalg.norm(across[..., :2], axis=2)/100
    x = np.linalg.norm((pos-pos[:, :1])[..., :2], axis=2)/100-span/2
    _, turn = _bend_wear(parts[0], np.repeat(s[:, 0], 7))
    bend = turn[:, None]
    _project(lane, x, s, span, across, bend)
    records = [attrs(p) for p in parts[1:]]
    all_ground = np.concatenate(records)
    normals, welded = shared_normals(lane.ravel(), all_ground)
    inner['normal'] = normals[:inner.size].reshape(2, len(s), 2, 3)
    ground = all_ground[inner.size:]
    normals = normals[inner.size:]
    offsets = np.cumsum([0]+[len(a) for a in records[1:-1]])
    faces = np.vstack([arrays(p)[1]+k for p, k in zip(parts[2:], offsets, strict=True)])
    # Finish the entire material fade on the first shoulder. A second
    # mask across the verge would paint gravel up the full height of a cut.
    for i, j, sign in ((0, 0, -1), (1, -1, 1)):
        edge = pos[:, [j]]
        strip = inner[i]
        np.testing.assert_allclose(strip['position'][:, 1-i], edge[:, 0], atol=.001, rtol=0)
        distance = np.linalg.norm((strip['position']-edge)[..., :2], axis=2)/100
        width = distance.max(axis=1, keepdims=True)
        if np.any(width < .001):
            raise ValueError('A shoulder has no width.')
        _project(strip, sign*(span/2+distance), s, span, across, bend, edge=distance/width)
    sections = []
    splits = []
    for vertices, part in zip((lane, inner), parts[:2], strict=True):
        original = _section(vertices.ravel(), arrays(part)[1])
        local, count = local_section(original, metres_per_tile=4., shift_last=False, period=ASPHALT_PERIOD)
        sections.append(local)
        splits.append(count)
    # The terrain and the end caps use a common planar soil texture.
    tangent = np.array([1., 0., 0.])-normals*normals[:, :1]
    steep = np.linalg.norm(tangent, axis=1) < 1.e-6
    tangent[steep] = np.array([0., 1., 0.])-normals[steep]*normals[steep, 1:2]
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    positions = ground['position']
    sections.append(write_section(positions, faces[:, [0, 2, 1]],
                                  source_uv=terrain_uv(positions), source_normals=normals,
                                  source_tangents=tangent,
                                  source_colors=np.full(len(positions), source['color'][0], dtype='<u4')))
    meshes = [arrays(section)[:2] for section in sections]
    for part, (p, f) in zip(parts[:2], meshes[:2], strict=True):
        xyz, tris, _ = arrays(part)
        np.testing.assert_array_equal(p[f], xyz[tris])
    p, f = meshes[2]
    np.testing.assert_array_equal(p[f], positions[faces])
    return sections, splits, dict(shoulder=len(meshes[1][1]), soil=len(f)), welded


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
    paths = [lane, trim, soil]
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
        road_material=lane, shoulder_material=trim, forest_sources=[LANE, EDGE_PARENT, OUTER, SOIL],
        asphalt_uv=dict(repeats=ASPHALT_PERIOD, split_vertices=splits, channels=4),
        road_section_sha256=sha256(sections[0]).hexdigest(), terrain_sections=len(sections)-1,
        transition=dict(extra_width_per_side_m=0., nominal_blend_m=.9,
                        shared_road_vertices=welded, triangles=counts, driving_section_unchanged=False,
                        driving_geometry_unchanged=True, terrain_triangles_unchanged=True))
