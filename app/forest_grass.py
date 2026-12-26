"""Welsh undergrowth colours. Bind the local instances only in this stage's cells."""
import struct

WILD = '/Game/Foliage/GroundCover/WildGrass/MI_WildGrass03'
RIBWORT = '/Game/Foliage/GroundCover/Ribwort/MI_Ribwort_Var01'
STEMS = '/Game/Foliage/GroundCover/DryGrass09/MI_Drygrass09'

# Each pair is the expected installed value and its forest setting. Keep the
# texture alpha, variation scale, normal maps and compiled shader switches.
TUNING = {
    WILD: {
        'Color Intensity': (1.35, .63),
        'Color Modulate': ((1., 1., 1., 0.), (1.03, 1.15, .265, 0.)),
        'Subsurface Intensity': (1., .73),
        'Specular On Tip': (3., 1.),
    },
    RIBWORT: {
        'Color Intensity': (3.5, 1.15),
        'Color Modulate': ((.922124, 1., .852431, 1.), (1.13, .94, .53, 1.)),
    },
    STEMS: {'Color Intensity': (.4, .17)},
}


def preview_gain(material):
    """Approximate the linear parameter change on the editor's sRGB texture."""
    values = TUNING[material]
    old, new = values['Color Intensity']
    neutral = (1., 1., 1.)
    before, after = values.get('Color Modulate', (neutral, neutral))
    return [(new/old * b/a)**(1/2.2) for a, b in zip(before[:3], after[:3], strict=True)]


def destination(level, material):
    # The leaf name must stay identical. References use its public export hash.
    return '/Game/Stagegen/' + level + '/ForestGrass/' + material.rsplit('/', 1)[1]


def _parameters(body, names, values):
    """Only rewrite existing, uniquely identified global material parameters."""
    import math
    out = bytearray(body)
    for key, (expected, selected) in values.items():
        token = struct.pack('<IIBi', names.index(key), 0, 2, -1)
        if body.count(token) != 1:
            raise ValueError('Missing or ambiguous grass parameter ' + key)
        at = body.index(token) + len(token)
        vector = isinstance(expected, tuple)
        fmt = '<4f' if vector else '<f'
        before = expected if vector else (expected,)
        after = selected if vector else (selected,)
        if (len(body) < at + struct.calcsize(fmt)
                or any(not math.isclose(v, e, abs_tol=1.e-6)
                       for v, e in zip(struct.unpack_from(fmt, body, at), before, strict=True))):
            raise ValueError('Unexpected installed grass parameter ' + key)
        struct.pack_into(fmt, out, at, *after)
    return bytes(out)


def materials(game, level):
    from goldhill_bend_native import asset_file
    from stagegen.build.rename import rename_package
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    art = {}
    for source, values in TUNING.items():
        path = asset_file(source)
        target = destination(level, source)
        base = Package(game.read(path))
        export = base.exports[0]
        if base.name != source or export.name != source.rsplit('/', 1)[1] or not export.public_hash:
            raise ValueError('Unexpected grass material layout ' + source)
        body = _parameters(base.export_bytes(export), base.names, values)
        raw = rewrite_package(base, {0: body})
        saved = Package(rename_package(raw, lambda n: target if n == source else n))
        if (saved.name != target or saved.imported_package_names() != base.imported_package_names()
                or saved.exports[0].public_hash != export.public_hash
                or saved.export_bytes(saved.exports[0]) != body
                or any(saved.export_bytes(saved.exports[i]) != base.export_bytes(e)
                       for i, e in enumerate(base.exports) if i)):
            raise ValueError('Forest grass material failed readback ' + source)
        art[asset_file(target)] = path, saved.d
    return art
