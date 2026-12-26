"""Stage-local virtual texture inputs for the two halves of ACR's gravel trim.

Use the installed material permutations. Supply original periodic control maps,
not Elatia's road layout, shading or terrain tiles. Build 26756580 only.
"""
import hashlib
import io
import struct

import numpy as np
from PIL import Image


SOURCE = '/Game/Environments/GreeceS3Elatia/'
TRIM = SOURCE + 'RoadMaterialInstances/MI_ElatiaGravelRoadside1030'
TERRAIN = SOURCE + 'TerrainMaterialInstances/MI_ElatiaTerrainMatBlend1030'
INPUTS = {'MasksA (T2d)': 'M1', 'MasksB (T2d)': 'M2', 'Normal (T2d)': 'N'}
SIDE = 128
GUTTER = 4
PAGE_BYTES = (SIDE + 2 * GUTTER)**2
MIPS = 8


def control_maps():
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


def _forest_parent(game, source, path, art):
    """Redirect complete colour, normal and layer sets in a stage-local parent."""
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    original = Package(game.read(asset_file(source)))
    names = {source: path, source.split('/')[-1]: path.split('/')[-1]}
    families = {'T_SoilAndGravel_00': 'T_MossyGround_00',
                'T_SoilAndGravel_01': 'T_GravelOnSoil_00',
                'T_GrassDried_01': 'T_LowGrass_00',
                'T_TrampledSoil': 'T_TallGrass_00',
                'T_GroundGravel_00': 'T_CoarseRocks_00'}
    refs = {}
    for i, obj in enumerate(original.imports):
        if obj >> 62 != 2:
            continue
        old = import_path(original, -1-i)
        stem, _, channel = old.rsplit('/', 1)[-1].rpartition('_')
        if stem not in families or channel not in ('BC', 'N', 'L'):
            continue
        target = '/Game/Environments/WalesShared/TerrainTextures/'+families[stem]+'_'+channel
        names[old] = target
        refs[i] = (target, Package(game.read(asset_file(target))).exports[0].public_hash)
    if len(refs) != len(families)*3 or len(original.exports) != 1:
        raise ValueError('The installed ground texture families changed.')
    raw = bytearray(rename_package(original.d, lambda key: names.get(key, key)))
    local = Package(bytes(raw))
    for i, (_, value) in refs.items():
        index = local.imports[i] & 0xffffffff
        struct.pack_into('<Q', raw, local.imported_hashes_off + 8*index, value)
    saved = Package(bytes(raw))
    if (saved.name != path or saved.export_bytes(saved.exports[0]) != original.export_bytes(original.exports[0])
            or any(import_path(saved, -1-i) != target or struct.unpack_from(
                '<Q', saved.d, saved.imported_hashes_off+8*(saved.imports[i] & 0xffffffff))[0] != value
                   for i, (target, value) in refs.items())):
        raise ValueError('Forest material references failed readback.')
    art[asset_file(path)] = (asset_file(source), saved.d)


def _material(game, source, path, targets, art, *, forest=False):
    """Keep the compiled switches, changing only the three tile inputs."""
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    base = Package(game.read(asset_file(source)))
    names = {source: path, source.split('/')[-1]: path.split('/')[-1]}
    body = base.export_bytes(base.exports[0])
    bindings = {}
    if forest:
        parent, = [s for s in base.imported_package_names() if s.endswith('Parent')]
        local = path + 'Parent'
        _forest_parent(game, parent, local, art)
        ref, = [-1-i for i, obj in enumerate(base.imports)
                if obj >> 62 == 2 and import_path(base, -1-i) == parent]
        names[parent] = local
        bindings[ref] = local
    for slot, suffix in INPUTS.items():
        key = struct.pack('<IIBi', base.names.index(slot), 0, 2, -1)
        if body.count(key) != 1:
            raise ValueError('Missing ground input ' + slot)
        ref, = struct.unpack_from('<i', body, body.index(key) + len(key))
        original = import_path(base, ref)
        if original != SOURCE + 'TerrainMasks/T_Elatia1030_' + suffix:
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


def materials(game, level, *, forest=False):
    root = '/Game/Stagegen/' + level + '/ContinuousGround/'
    targets = {suffix: root + 'T_Soil' + suffix for suffix in INPUTS.values()}
    art = {}
    for suffix, image in control_maps().items():
        art.update(_texture(game, targets[suffix], image, suffix == 'N'))
    trim, terrain = root + 'MI_RoadEdge', root + 'MI_Soil'
    _material(game, TRIM, trim, targets, art, forest=forest)
    _material(game, TERRAIN, terrain, targets, art, forest=forest)
    return art, trim, terrain, targets
