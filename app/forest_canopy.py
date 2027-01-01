"""Welsh Forest colour controls for tree LODs and willow. No global replacements."""
import struct

WILLOW = '/Game/Foliage/GroundCover/Willow/SM_Willow_04a'
SHRUB = '/Game/Foliage/GroundCover/Willow/MI_Willow4'
# Static mesh material indices, including the slots beyond the first LOD.
LEAF_FIRST = ('SpruceWales05', 'SpruceWales02', 'SpruceWales06', 'SpruceWales08')
BARK_FIRST = ('SpruceWales07', 'BeechBare03', 'SilverbirchWales07')


def _slots(name):
    root = '/Game/Foliage/Trees/'+name[:-2]+'/'
    pair = ('LeafMat', 'BarkMat') if name in LEAF_FIRST else ('BarkMat', 'LeafMat')
    suffixes = (*pair, *(k+'Transition' for k in pair), 'ImpostorTransition', 'Impostor', 'Billboard')
    return root+'SM_'+name, tuple(root+'MI_'+name+k for k in suffixes)


SLOTS = dict(_slots(n) for n in LEAF_FIRST+BARK_FIRST)
SLOTS[WILLOW] = (SHRUB,)


def _values(source):
    if source == SHRUB:
        return {'Color Intensity': .61}
    if 'BarkMat' in source:
        return {}
    distant = 'Impostor' in source or source.endswith('Billboard')
    return {'BaseColorIntensity': 1.39 if distant else 1.15,
            'Subsurface Intensity': .80 if distant else .72}


TUNING = {s: _values(s) for group in SLOTS.values() for s in group if _values(s)}


SPRUCE_MESHES = tuple(_slots(n)[0] for n in LEAF_FIRST)
# The fourth LOD is lit more brightly than the adjacent treeline panels.
# Only the explicitly distant components use this separate stage-local set.
HILL_TUNING = {SLOTS[mesh][-1]: {'BaseColorIntensity': .96, 'Subsurface Intensity': .62}
               for mesh in SPRUCE_MESHES}


def preview_gain(source):
    # The installed tree masters use 2.0, grass uses 1.0. The editor is unlit.
    values = TUNING[source]
    scale = values['Color Intensity'] if source == SHRUB else values['BaseColorIntensity']/2.
    return [scale**(1/2.2)]*3


def destination(level, source, *, skyline=False):
    folder = 'ForestHills' if skyline and source in HILL_TUNING else 'ForestCanopy'
    return '/Game/Stagegen/'+level+'/'+folder+'/'+source.rsplit('/', 1)[-1]


def _scalars(body, names, values):
    """Prepend instance overrides to the scalar array. Preserve the compiled tail."""
    from stagegen.extract.unversioned import Reader

    r = Reader(body)
    fields, zeros = r.header_full()
    if zeros or [k for k in fields if k <= 20] not in ([10, 20], [10, 13, 20]):
        raise ValueError('Unsupported forest canopy material header.')
    if r.i32() >= 0 or (13 in fields and r.u8() != 1):
        raise ValueError('Unsupported forest canopy parent.')
    pos = r.p
    count = r.u32()
    if not 1 <= count <= 32 or r.p+count*17 > len(body):
        raise ValueError('Unsupported forest canopy scalar array.')
    names = list(names)
    extra = bytearray()
    for key, value in values.items():
        if key in names:
            raise ValueError('Forest canopy parameter already present: '+key)
        # FScalarParameterValue with global parameter info and no editor GUID.
        extra.extend(struct.pack('<HHIIBif16x', 0x700, 0x700, len(names), 0, 2, -1, value))
        names.append(key)
    return body[:pos]+struct.pack('<I', count+len(values))+extra+body[r.p:], names


def materials(game, level, *, skyline=False):
    from goldhill_bend_native import asset_file
    from stagegen.build.rename import rename_package
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    if game.build != '26756580':
        raise ValueError('Unsupported Welsh canopy material build.')
    art = {}
    tuning = HILL_TUNING if skyline else TUNING
    for source, values in tuning.items():
        path = asset_file(source)
        target = destination(level, source, skyline=skyline)
        base = Package(game.read(path))
        export = base.exports[0]
        if base.name != source or export.name != source.rsplit('/', 1)[1] or not export.public_hash:
            raise ValueError('Unexpected forest canopy material layout.')
        body, names = _scalars(base.export_bytes(export), base.names, values)
        raw = rewrite_package(base, {0: body}, names=names)
        saved = Package(rename_package(raw, lambda n: target if n == source else n))
        if (saved.name != target or saved.imported_package_names() != base.imported_package_names()
                or saved.exports[0].public_hash != export.public_hash or saved.export_bytes(saved.exports[0]) != body
                or saved.names[-len(values):] != list(values)
                or any(saved.export_bytes(saved.exports[i]) != base.export_bytes(e)
                       for i, e in enumerate(base.exports) if i)):
            raise ValueError('Forest canopy material failed readback.')
        art[asset_file(target)] = path, saved.d
    return art
