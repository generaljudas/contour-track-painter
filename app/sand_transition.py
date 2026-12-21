"""Blend the existing stage-local soil into sand on the visual-only surround."""

import struct
from types import SimpleNamespace
import numpy as np
from scipy.spatial import cKDTree
from PIL import Image
import project
import continuous_ground as soil
import ground_masks
import horizon as dunes
from goldhill_bend_native import asset_file, with_dependencies
from goldhill_ground_native import SIZE
from stagegen.build.rename import rename_package
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.zen import Package
from native import import_path, add_materials
from elatia_road_shoulder import attrs
from cook import component
from procmesh import read_component

START, END = 3.0, 64.0
SAND_NAME = 'MI_HafrenDuneSand'


def parameter(names, body, name):
    sig = struct.pack('<IIBi', names.index(name), 0, 2, -1)
    if body.count(sig) != 1:
        raise ValueError(f'Expected one dune material slot for {name}.')
    return body.index(sig) + len(sig)


def match_sand(names, body, far):
    """Carry the distant sand response through all three gravel layer weights."""
    source = far.export_bytes(far.exports[0])
    offset = parameter(far.names, source, 'Simple_AlbedoControls')
    controls = struct.unpack_from('<4f', source, offset)
    if not np.isfinite(controls).all():
        raise ValueError('Invalid distant sand albedo controls.')
    for layer in range(1, 4):
        # The stock gravel layers have distinct gain and contrast, and the
        # third has a pink tint. Reusing just the texture leaves a bright rim.
        slot = parameter(names, body, f'Layer{layer}AlbedoControls')
        struct.pack_into('<4f', body, slot, *controls)
        slot = parameter(names, body, f'Layer{layer}Color')
        struct.pack_into('<3f', body, slot, 1., 1., 1.)


def clone(fs, original, path, mapping, art, *, far=None, template=None):
    # Keep the cooked permutation and the terrain side of the stock trim.
    key = asset_file(original)
    pk = Package(art[key][1] if key in art else fs.read(key))
    if not (pk.name == original and set(mapping) <= set(pk.imported_package_names())):
        raise ValueError('Unsupported dune material dependency.')
    names = {original: path, original.split('/')[-1]: path.split('/')[-1], **mapping}
    other = Package(rename_package(pk.d, lambda n: names.get(n, n)))
    raw = bytearray(other.d)
    checked = {}
    for i, ref in enumerate(pk.imports):
        if ref >> 62 != 2:
            continue
        old = import_path(pk, -i - 1)
        if old not in mapping:
            continue
        new = mapping[old]
        target = Package(art[asset_file(new)][1])
        (public,) = [
            e.public_hash for e in target.exports if e.name == new.split('/')[-1] and e.public_hash
        ]
        struct.pack_into('<Q', raw, other.imported_hashes_off + 8 * (ref & 0xFFFFFFFF), public)
        checked[old] = (-i - 1, new, public)
    if set(checked) != set(mapping):
        raise ValueError('Missing texture or parent reference in the dune material.')
    if far is not None:
        # All road layers sample the same distant sand textures, never a gravel
        # or wheel-rut normal. The nine terrain inputs on the child stay intact.
        body = bytearray(other.export_bytes(other.exports[0]))
        match_sand(other.names, body, far)

        def slot(n):
            return parameter(other.names, body, n)

        for dst, src in [('BaseColor', 'Color'), ('Normal', 'Normal'), ('Packed', 'Packed')]:
            ref = struct.unpack_from('<i', body, slot('Base_Tex' + src))[0]
            if ref not in [v[0] for v in checked.values()]:
                raise ValueError('Unsupported dune material dependency.')
            for layer in range(1, 4):
                struct.pack_into('<i', body, slot(f'Layer{layer}_' + dst), ref)
        raw = rewrite_package(Package(bytes(raw)), {0: bytes(body)})
    saved = Package(bytes(raw))
    expected = {mapping.get(n, n) for n in pk.imported_package_names()}
    if saved.name != path or set(saved.imported_package_names()) != expected:
        raise ValueError('Dune material imports changed during localization.')
    for ref, new, public in checked.values():
        if import_path(saved, ref) != new:
            raise ValueError('Unsupported dune material dependency.')
        if not (
            struct.unpack_from(
                '<Q', saved.d, saved.imported_hashes_off + 8 * (saved.imports[-ref - 1] & 0xFFFFFFFF)
            )[0]
            == public
        ):
            raise ValueError('Unsupported dune material dependency.')
    if far is not None and saved.export_bytes(saved.exports[0]) != body:
        raise ValueError('Dune material layer overrides failed to round-trip.')
    if asset_file(path) in art:
        raise ValueError('Duplicate dune material path.')
    art[asset_file(path)] = (asset_file(template or original), saved.d)


def transition(fs, track, art):
    root = '/Game/Stagegen/' + track.level + '/'
    sand = root + 'DuneSurround/'
    dest = sand + 'MI_Fade'
    trim = root + 'ContinuousGround/MI_RoadEdge'
    base = ground_masks.SOURCE + 'GravelMaterial/MI_ElatiaGravel1'
    edge = base + 'RoadsideParent'

    def replacements(path, suffixes):
        paths = Package(fs.read(asset_file(path))).imported_package_names()
        result = {}
        for suffix, channel in zip(suffixes, ['BaseColor', 'Normal', 'Packed'], strict=True):
            (orig,) = [n for n in paths if n.endswith('/T_GreeceGravel1' + suffix)]
            result[orig] = sand + 'T_GoldHillGround_' + channel
        return result

    far = Package(art[asset_file(sand + SAND_NAME)][1])
    clone(fs, base, dest + 'Base', replacements(base, ['_C', '_N', '_L']), art, far=far)
    remap = replacements(edge, ['Gravel3_C', 'Gravel3_N', 'Gravel3_L'])
    clone(fs, edge, dest + 'Parent', {**remap, base: dest + 'Base'}, art)
    clone(fs, trim, dest, {edge: dest + 'Parent'}, art, template=ground_masks.TRIM)
    return dest


def sand(fs, track, art):
    from goldhill_ground_native import materials

    root = '/Game/Stagegen/' + track.level + '/DuneSurround/'
    images = {
        name: Image.new('RGB', (SIZE, SIZE), c)
        for name, c in [
            ('BaseColor', (222, 174, 108)),
            ('Packed', (255, 242, 0)),
            ('Normal', (128, 128, 255)),
        ]
    }
    mat = SAND_NAME
    art.update(materials(fs, images, lambda n: root + n, mat))
    return root + mat


def finish(raw, track, art, report):
    fs = project.game()
    pk = Package(raw)
    idx, head, parts, border, box, refs, tail = component(pk, True)
    if import_path(pk, refs[-1]) != report['material']:
        raise ValueError('Expected the same soil on the verge and the survey rim.')
    meshes, _ = read_component(pk.export_bytes(pk.exports[idx]))
    verts = attrs(parts[-1])
    faces = meshes[-1][1]
    if len(faces) != report['triangles']:
        raise ValueError('Dune face count changed before applying sand.')
    local = (verts['position'] / 100 - track.fit['origin_ue_m']) @ np.asarray(track.fit['rotation']).T
    from imperial_dunes import subdivide
    rim, edges = dunes._rim(track.road)
    rim, _ = subdivide(rim, np.zeros_like(rim), edges)
    sample = cKDTree(rim[:, :2]).query(local[:, :2])[0]
    t = np.clip((sample - START) / (END - START), 0, 1)
    mix = t * t * (3 - 2 * t)
    inner = (mix[faces] == 0).all(axis=1)
    outer = (mix[faces] == 1).all(axis=1)
    blend = ~(inner | outer)
    if not (inner.any() and outer.any() and blend.any()):
        raise ValueError('Unsupported dune fade geometry.')
    far = sand(fs, track, art)
    material = transition(fs, track, art)
    subset = np.unique(faces[blend])
    bridge = np.empty(len(subset), dtype=attrs(parts[0]).dtype)
    if bridge['uv'].shape[1] != 8:
        raise ValueError('Unsupported dune material layout.')
    for field in ('vh', 'th'):
        bridge[field] = attrs(parts[0])[field][0]
    for field in ('position', 'normal', 'tangent'):
        bridge[field] = verts[field][subset]
    bridge['color'] = soil.GROUND_COLOR
    bridge['uv'] = np.tile(verts['uv'][subset], (1, 2))
    bridge['uv'][:, 0] = 1 - mix[subset]
    # Remap the transition faces only. Retain all original positions and normals.
    blocks = [
        soil._section(verts, faces[inner]),
        soil._section(bridge, np.searchsorted(subset, faces[blend])),
        soil._section(verts, faces[outer]),
    ]

    def read(path):
        return art[path][1] if path in art else fs.read(path)

    enriched, added = add_materials(pk, SimpleNamespace(read=read), [material, far])
    enriched = with_dependencies(enriched, {idx: list(added.values())})
    sections = parts[:-1] + blocks
    slots = [*refs, added[material], added[far]]
    body = (
        head
        + struct.pack('<I', len(sections))
        + b''.join(sections)
        + border
        + struct.pack('<7d', *box)
        + struct.pack(f'<I{len(slots)}i', len(slots), *slots)
        + tail
    )
    output = rewrite_package(enriched, {idx: body})
    saved = Package(output)
    if component(saved, True)[2] != sections:
        raise ValueError('Dune section geometry changed during material assignment.')
    if any(pk.export_bytes(e) != saved.export_bytes(saved.exports[i])
           for i, e in enumerate(pk.exports) if i != idx):
        raise ValueError('The sand transition changed a protected gameplay export.')
    drawn, actual = read_component(saved.export_bytes(saved.exports[idx]))
    if (actual != slots or import_path(saved, actual[-2]) != material
            or import_path(saved, actual[-1]) != far):
        raise ValueError('Unsupported dune material dependency.')
    for (xyz, tri), mask in zip(drawn[-3:], (inner, blend, outer), strict=True):
        ids, inverse = np.unique(faces[mask], return_inverse=True)
        np.testing.assert_array_equal(xyz, verts['position'][ids])
        np.testing.assert_array_equal(tri, inverse.reshape(-1, 3))
    band = attrs(blocks[1])
    if not (band['uv'][:, 0].min() == 0 and band['uv'][:, 0].max() == 1):
        raise ValueError('Unsupported dune material layout.')
    return output, dict(
        report,
        preset=dunes.IMPERIAL_PRESET,
        label=dunes.PRESETS[dunes.IMPERIAL_PRESET]['label'],
        precomputed_sun_shadows=False,
        smoothing='Survey pyramid and area-weighted mesh normals with a shared rim',
        material=far,
        near_material=report['material'],
        blend_material=material,
        transition_triangles=int(blend.sum()),
        texture_fade_m=[START, END],
        matched_sand_albedo=True,
        mapping='Gravel to native soil then native trim to uniform sand',
        added_bytes=report['added_bytes'] + len(output) - len(raw),
    )


# DirectionalLightComponent fields in the verified Wales template.
SUN_FIELDS = {
    17: ('LightSourceAngle', (3,), 1),
    18: ('LightSourceSoftAngle', (3,), 1),
    19: ('bUsePrecomputedShadows', (1,), 1),
}


def _sun(pk):
    from native import export_index
    from stagegen.extract.unversioned import Reader

    i = export_index(pk, 'Sun')
    export = pk.exports[i]
    body = pk.export_bytes(export)
    reader = Reader(body)
    present, zero = reader.header_full()
    enabled = 19 in present
    if (
        export.class_index != 0x602E8BE94FF98FBB
        or present[:2] != [17, 18]
        or enabled == (19 in zero)
        or (enabled and body[reader.p + 8 : reader.p + 9] != b'\x01')
    ):
        raise ValueError('Unsupported native Sun component layout.')
    return i, body, enabled


def sunlight(raw, build, enabled):
    """Change one property, then verify the flag, imports and other exports."""
    from lidar_host import bool_slot
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    if build != '26756580':
        raise ValueError('Dynamic sun needs a supported ACR build.')
    pk = Package(raw)
    i, body, old = _sun(pk)
    if old == enabled:
        return raw
    changed = bool_slot(body, SUN_FIELDS, 'bUsePrecomputedShadows', enabled)
    result = rewrite_package(pk, {i: changed})
    after = Package(result)
    if (
        _sun(after) != (i, changed, enabled)
        or bool_slot(changed, SUN_FIELDS, 'bUsePrecomputedShadows', old) != body
        or pk.imported_package_names() != after.imported_package_names()
        or len(pk.exports) != len(after.exports)
        or any(
            pk.export_bytes(e) != after.export_bytes(after.exports[j])
            for j, e in enumerate(pk.exports)
            if j != i
        )
    ):
        raise ValueError('Sun revision changed a protected world export.')
    return result
