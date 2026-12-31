"""Stage-local virtual texture inputs for the two halves of ACR's gravel trim.

Use the installed material permutations. Supply original periodic control maps,
without transferring the donor road layout, shading or terrain tiles. Build 26756580 only.
"""
import hashlib
import io
import re
import struct

import numpy as np
from PIL import Image


SOURCE = '/Game/Environments/GreeceS3Elatia/'
WELSH = '/Game/Environments/WalesS4HafrenSouth/'
FOREST_ROAD = WELSH + 'GravelMaterial/MI_WalesS4HafrenSouthGravelRoad1'
FOREST_TRIM_PARENT = WELSH + 'GravelMaterial/MI_WalesS4HafrenSouthFirstChildRoadside'
FOREST_TRIM = WELSH + 'GravelMaterialInstances/MI_HafrenSouthGravelRoadside1003'
FOREST_SOIL = WELSH + 'TerrainMaterialInstances/MI_Terrain9MatBlend1003'
TRIM = SOURCE + 'RoadMaterialInstances/MI_ElatiaGravelRoadside1030'
TERRAIN = SOURCE + 'TerrainMaterialInstances/MI_ElatiaTerrainMatBlend1030'
INPUTS = {'MasksA (T2d)': 'M1', 'MasksB (T2d)': 'M2', 'Normal (T2d)': 'N'}
SIDE = 128
GUTTER = 4
PAGE_BYTES = (SIDE + 2 * GUTTER)**2
MIPS = 8


def control_maps(*, forest=False):
    """Low-frequency soil variation. The material supplies the fine grains.

    Use the active red/blue and red/alpha channel families observed on tile
    1030. Keep the stronger variation in the first mask. No baked lighting.
    """
    phase = (np.arange(SIDE) + .5) * (2 * np.pi / SIDE)
    u, v = np.meshgrid(phase, phase)
    broad = (.48*np.sin(2*u + v + .8*np.cos(3*v)) + .32*np.cos(u - 4*v)
             + .20*np.sin(5*u + 6*v))
    grain = (.51*np.sin(9*u - 5*v + 2*broad) + .31*np.cos(7*v + 3*u)
             + .18*np.sin(17*u + 11*v))
    a = np.zeros((SIDE, SIDE, 4), np.uint8)
    b = np.zeros_like(a)
    if forest:
        # Hafren's nine-layer shader uses a paired A-alpha/B-red blend.
        # Keep the rock layer low and interleave grass, moss and leaf litter.
        cover = np.clip(225 + 51*broad + 32*grain, 96, 255)
        a[..., 0] = np.rint(101 + 45*grain - 23*broad)
        a[..., 3] = b[..., 0] = np.rint(cover)
        b[..., 1] = np.rint(np.clip(22 + 70*grain - 34*broad, 0, 115))
        return {'M1': Image.fromarray(a), 'M2': Image.fromarray(b),
                'N': Image.new('RGB', (SIDE, SIDE), (128, 128, 255))}
    a[..., 0] = np.rint(99 + 55*broad + 24*grain)
    a[..., 2] = np.rint(115 - 49*broad + 29*grain)
    b[..., 0] = np.rint(40 + 21*broad - 15*grain)
    b[..., 3] = np.rint(73 - 42*broad - 21*grain)
    return {'M1': Image.fromarray(a), 'M2': Image.fromarray(b),
            'N': Image.new('RGB', (SIDE, SIDE), (128, 128, 255))}


def _pages(image, normal):
    """Eight single-page mip levels, including wrap borders on every level."""
    bulk = bytearray(4)
    codec, header, mode = ('BC5', 148, 'RGB') if normal else ('DXT5', 128, 'RGBA')
    # RGBA resampling would premultiply by alpha and destroy independent masks.
    for lod in range(MIPS):
        size = SIDE >> lod
        pixels = np.stack([np.asarray(band.resize((size, size), Image.Resampling.BOX))
                           for band in image.split()], axis=-1)
        sample = np.arange(-GUTTER, SIDE + GUTTER) % size
        page = pixels[sample[:, None], sample]
        stream = io.BytesIO()
        Image.fromarray(page).save(stream, format='DDS', pixel_format=codec)
        encoded = stream.getvalue()[header:]
        if len(encoded) != PAGE_BYTES:
            raise ValueError('Unexpected virtual texture page size.')
        decoded = np.asarray(Image.open(io.BytesIO(stream.getvalue())).convert(mode), dtype=float)
        channels = 2 if normal else 4
        if np.abs(decoded[..., :channels] - page[..., :channels]).mean() > 8:
            raise ValueError('The ground control map did not survive compression.')
        bulk.extend(encoded)
    return bytes(bulk)


def _texture(game, path, image, normal):
    """Use a checked one-page VT layout. Replace its payload, hash and fallback."""
    from goldhill_bend_native import asset_file
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    original = '/Game/Props/MasterMaterials/VT_Placeholder_' + ('N' if normal else 'M')
    source = asset_file(original)
    template = game.read(source)
    old = game.read(source.replace('.uasset', '.ubulk'))
    fmt = b'PF_BC5\0' if normal else b'PF_DXT5\0'
    offsets = struct.pack('<9I', MIPS, *(4 + i*PAGE_BYTES for i in range(MIPS)))
    if (len(old) != 4 + MIPS*PAGE_BYTES or old[:4] != bytes(4)
            or template.count(offsets) != 1 or template.count(fmt) != 2):
        raise ValueError('Unsupported single-page ground texture template.')
    names = {original: path, original.split('/')[-1]: path.split('/')[-1]}
    raw = bytearray(rename_package(template, lambda n: names.get(n, n)))
    fallback = raw.rindex(fmt) + len(fmt)
    digest = fallback + 20
    if (raw[digest:digest+20] != hashlib.sha1(old).digest()
            or struct.unpack_from('<I', raw, fallback+16)[0] != 1
            or struct.unpack_from('<II', raw, digest+20) != (len(old), 4)):
        raise ValueError('Unsupported ground texture chunk table.')
    bulk = _pages(image, normal)
    color = (128, 128, 255, 255) if normal else np.mean(np.asarray(image), axis=(0, 1))
    struct.pack_into('<4f', raw, fallback, *(np.asarray(color)/255))
    raw[digest:digest+20] = hashlib.sha1(bulk).digest()
    saved = Package(bytes(raw))
    if saved.name != path or saved.exports[0].name != path.split('/')[-1]:
        raise ValueError('Ground texture identity did not round trip.')
    return {asset_file(path): (source, saved.d),
            asset_file(path).replace('.uasset', '.ubulk'): (source.replace('.uasset', '.ubulk'), bulk)}


def _material(game, source, path, targets, art, *, forest=False, tile=None):
    """Keep the compiled switches, changing only the three tile inputs."""
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    base = Package(game.read(asset_file(source)))
    names = {source: path, source.split('/')[-1]: path.split('/')[-1]}
    body = base.export_bytes(base.exports[0])
    if tile is None:
        tile = WELSH + 'TerrainMasks/T_HafrenSouth1003_' if forest else SOURCE + 'TerrainMasks/T_Elatia1030_'
    bindings = {}
    for slot, suffix in INPUTS.items():
        key = struct.pack('<IIBi', base.names.index(slot), 0, 2, -1)
        if body.count(key) != 1:
            raise ValueError('Missing ground input ' + slot)
        ref, = struct.unpack_from('<i', body, body.index(key) + len(key))
        original = import_path(base, ref)
        if original != tile + suffix:
            raise ValueError('Unrecognized ground material pairing.')
        names[original] = targets[suffix]
        bindings[ref] = targets[suffix]
    raw = bytearray(rename_package(base.d, lambda n: names.get(n, n)))
    renamed = Package(bytes(raw))
    for ref, target in bindings.items():
        texture = Package(art[asset_file(target)][1])
        index = renamed.imports[-ref-1] & 0xffffffff
        struct.pack_into('<Q', raw, renamed.imported_hashes_off + 8*index, texture.exports[0].public_hash)
    saved = Package(bytes(raw))
    if (saved.name != path or saved.export_bytes(saved.exports[0]) != body
            or set(saved.imported_package_names()) != {names.get(n, n) for n in base.imported_package_names()}):
        raise ValueError('The ground material changed outside its texture references.')
    for ref, target in bindings.items():
        index = saved.imports[-ref-1] & 0xffffffff
        value, = struct.unpack_from('<Q', saved.d, saved.imported_hashes_off + 8*index)
        if import_path(saved, ref) != target or value != Package(art[asset_file(target)][1]).exports[0].public_hash:
            raise ValueError('Ground texture binding did not round trip.')
    art[asset_file(path)] = (asset_file(source), saved.d)


# The local stage has no baked sky occlusion from the original forest.
# Reduce diffuse return without changing the layer hue, alpha or wear map.
GRAVEL_RETURN = .64
_GRAVEL_COLORS = {'Layer1Color': (1., .968724, .85, 1.),
                  'Layer2Color': (1., .745294, .705372, 1.)}


def gravel_parameters():
    return {k: (v, tuple(c*GRAVEL_RETURN for c in v[:3]) + v[3:]) for k, v in _GRAVEL_COLORS.items()}


def forest_road(soil):
    if not re.fullmatch(r'/Game/Stagegen/ContourLidar[0-9a-f]{12}/ContinuousGround/MI_Soil', soil):
        raise ValueError('Expected the local forest ground namespace.')
    return soil.rsplit('/', 1)[0]+'/'+FOREST_ROAD.rsplit('/', 1)[1]


# Keep the irregular moss margin outside the measured lane. The original
# tile can expose a straight cut through wet gravel at the material boundary.
FOREST_EDGE_BLEND = (.62, .62, 1.24, 1.86)


def _forest_roadside(game, art, trim, road):
    """Let both sides of the seam inherit the same local gravel colours.

    Hafren's tile inherits through a separate roadside instance. Keep the
    export names of both parents so their public import hashes stay valid.
    """
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    from forest_material import override

    parent = road.rsplit('/', 1)[0] + '/' + FOREST_TRIM_PARENT.rsplit('/', 1)[1]
    art.update(override(game, FOREST_TRIM_PARENT, parent,
                        {'ExternalBlendingParams': ((1., 1., 2., 3.), FOREST_EDGE_BLEND)}))
    for source, original, local in ((parent, FOREST_ROAD, road), (trim, FOREST_TRIM_PARENT, parent)):
        template, raw = art[asset_file(source)]
        base = Package(raw)
        linked = Package(art[asset_file(local)][1])
        refs = [i for i, obj in enumerate(base.imports)
                if obj >> 62 == 2 and import_path(base, -1-i) == original]
        if (base.name != source or len(refs) != 1 or linked.name != local
                or linked.exports[0].name != original.rsplit('/', 1)[1]
                or not linked.exports[0].public_hash):
            raise ValueError('Unexpected forest roadside parent for ' + source)
        saved = Package(rename_package(raw, lambda n: local if n == original else n))
        index = saved.imports[refs[0]] & 0xffffffff
        value, = struct.unpack_from('<Q', saved.d, saved.imported_hashes_off + 8*index)
        if (saved.name != source or saved.imports != base.imports
                or saved.imported_package_names() != [local if n == original else n for n in base.imported_package_names()]
                or value != linked.exports[0].public_hash
                or saved.d[saved.header_size:] != base.d[base.header_size:]):
            raise ValueError('Forest roadside parent did not round trip for ' + source)
        art[asset_file(source)] = (template, saved.d)


# Contour uses one procedural component for the survey and its surroundings.
# A single Elatia split is only 350 m wide. Keeping the full material pair
# while widening the large-scale soil mask leaves gravel grain at native pitch.
ELATIA_FIELD_M = 1850.
TILE_PARAMETER = 'TileSize(meters) (S)'
SINGLE_PARAMETER = '/Game/Materials/General/SharedInstances/MI_TireSidewallBlurDefault'


def _field_payload(parent, size):
    """A fresh, scalar-only material instance for ACR 26756580."""
    from stagegen.build.writers import _hdr_for
    # Parent, one global scalar and the cooked material interface. The scalar
    # has no editor expression GUID. Inherit all other properties and shaders.
    fields = _hdr_for([10, 20, 39]) + struct.pack('<ii', parent, 1)
    parameter = _hdr_for([0, 1], [2]) + _hdr_for([0, 1, 2])
    scalar = struct.pack('<IIBif', 0, 0, 2, -1, size)
    cooked = struct.pack('<BIIIBIB', 1, 0, 0, 1, 0, 3, 0)
    return fields + parameter + scalar + cooked


def elatia_materials(game, level):
    """Link the installed pair. Both new exports contain just a scale setting."""
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    # Use the header layout with exactly one parent and one parameter name.
    # No donor properties, texture pages, static permutations or shader maps.
    shell = asset_file(SINGLE_PARAMETER)
    pk = Package(game.read(shell))
    if (game.build != '26756580' or len(pk.exports) != 1 or len(pk.names) != 3
            or pk.name != SINGLE_PARAMETER or pk.names[0] != 'RefractionDepthBias'
            or [i for i, v in enumerate(pk.imports) if v >> 62 == 2] != [1]
            or pk.imports[1] != 2 << 62 or len(pk.imported_package_names()) != 1):
        raise ValueError('Unexpected single-parameter material layout.')
    old, = pk.imported_package_names()
    root = '/Game/Stagegen/' + level + '/ContinuousGround/'
    trim, terrain = root+'MI_RoadEdge', root+'MI_Soil'
    payload = _field_payload(-2, ELATIA_FIELD_M)
    template = rewrite_package(pk, {0: payload})
    art = {}
    for source, target in ((TRIM, trim), (TERRAIN, terrain)):
        base = Package(game.read(asset_file(source)))
        token = struct.pack('<IIBif', base.names.index(TILE_PARAMETER), 0, 2, -1, 350.)
        if (base.name != source or len(base.exports) != 1 or not base.exports[0].public_hash
                or base.exports[0].class_index != pk.exports[0].class_index
                or base.export_bytes(base.exports[0]).count(token) != 1):
            raise ValueError('Unexpected Elatia parent material.')
        names = {pk.name: target, pk.exports[0].name: target.rsplit('/', 1)[1],
                 old: source, pk.names[0]: TILE_PARAMETER}
        raw = bytearray(rename_package(template, lambda n: names.get(n, n)))
        at = Package(bytes(raw)).imported_hashes_off
        struct.pack_into('<Q', raw, at, base.exports[0].public_hash)
        child = Package(bytes(raw))
        if (child.name != target or child.exports[0].name != target.rsplit('/', 1)[1]
                or child.imported_package_names() != [source] or import_path(child, -2) != source
                or child.names[0] != TILE_PARAMETER or child.export_bytes(child.exports[0]) != payload):
            raise ValueError('Elatia material link failed readback.')
        art[asset_file(target)] = (shell, child.d)
    return art, trim, terrain, {key: SOURCE+'TerrainMasks/T_Elatia1030_'+key for key in INPUTS.values()}


def materials(game, level, *, forest=False):
    root = '/Game/Stagegen/' + level + '/ContinuousGround/'
    targets = {suffix: root + 'T_Soil' + suffix for suffix in INPUTS.values()}
    art = {}
    for suffix, image in control_maps(forest=forest).items():
        art.update(_texture(game, targets[suffix], image, suffix == 'N'))
    trim, terrain = root + 'MI_RoadEdge', root + 'MI_Soil'
    _material(game, FOREST_TRIM if forest else TRIM, trim, targets, art, forest=forest)
    _material(game, FOREST_SOIL if forest else TERRAIN, terrain, targets, art, forest=forest)
    if forest:
        from forest_material import override
        if game.build != '26756580':
            raise ValueError('Unsupported forest gravel material build.')
        road = forest_road(terrain)
        art.update(override(game, FOREST_ROAD, road, gravel_parameters()))
        _forest_roadside(game, art, trim, road)
    return art, trim, terrain, targets
