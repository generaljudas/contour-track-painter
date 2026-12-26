"""Checked scalar and vector overrides for local forest material instances."""
import struct


def _parameters(body, names, values):
    """Only rewrite existing, uniquely identified global material parameters."""
    import math
    out = bytearray(body)
    for key, (expected, selected) in values.items():
        token = struct.pack('<IIBi', names.index(key), 0, 2, -1)
        if body.count(token) != 1:
            raise ValueError('Missing or ambiguous material parameter ' + key)
        at = body.index(token) + len(token)
        vector = isinstance(expected, tuple)
        fmt = '<4f' if vector else '<f'
        before = expected if vector else (expected,)
        after = selected if vector else (selected,)
        if (len(body) < at + struct.calcsize(fmt)
                or any(not math.isclose(v, e, abs_tol=1.e-6)
                       for v, e in zip(struct.unpack_from(fmt, body, at), before, strict=True))):
            raise ValueError('Unexpected installed material parameter ' + key)
        struct.pack_into(fmt, out, at, *after)
    return bytes(out)


def override(game, source, target, values):
    from goldhill_bend_native import asset_file
    from stagegen.build.rename import rename_package
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    path = asset_file(source)
    base = Package(game.read(path))
    export = base.exports[0]
    if base.name != source or export.name != source.rsplit('/', 1)[1] or not export.public_hash:
        raise ValueError('Unexpected material layout ' + source)
    body = _parameters(base.export_bytes(export), base.names, values)
    raw = rewrite_package(base, {0: body})
    saved = Package(rename_package(raw, lambda n: target if n == source else n))
    if (saved.name != target or saved.imported_package_names() != base.imported_package_names()
            or saved.exports[0].public_hash != export.public_hash
            or saved.export_bytes(saved.exports[0]) != body
            or any(saved.export_bytes(saved.exports[i]) != base.export_bytes(e)
                   for i, e in enumerate(base.exports) if i)):
        raise ValueError('Forest material failed readback ' + source)
    return {asset_file(target): (path, saved.d)}
