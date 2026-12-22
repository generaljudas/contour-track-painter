"""One continuously shaded sand surface, including the full soil transition."""
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

FADE_M = 42.
RIM = np.array([165, 139, 103])
GOLD = np.array([222, 174, 108])
DETAIL_M = 265.
# Reserve finer texels for the stones immediately outside the survey.
DISTANCE = (0., 4., FADE_M, DETAIL_M)
COLUMNS = (.0625, .109375, .3125, .875)
GRAIN_M = 48.


def sand_maps(size):
    # Keep the gold tail clear of the wrapping edge. The first quarter
    # resolves the shoulder, the rest carries wind ripples up the faces.
    metres = np.interp((np.arange(size)+.5)/size, COLUMNS, DISTANCE).astype('f')
    u = metres/FADE_M
    t = np.clip(u, 0., 1.)
    t = t*t*(3.-2.*t)
    base = (1.-t[:, None])*RIM + t[:, None]*GOLD
    weight = np.maximum(0., 1.-np.clip(u, 0., 1.)*1.8)**2
    rgb = np.empty((size, size, 3), dtype='u1')
    normal = np.empty_like(rgb)
    rng = np.random.default_rng(2917)
    detail = np.zeros((size, size), dtype='f')
    for scale, gain in [(4, 15), (12, 8), (52, 3)]:
        level = rng.standard_normal((size//scale, size//scale), dtype='f')
        detail += gain*np.asarray(Image.fromarray(level).resize((size, size), Image.Resampling.BILINEAR))
    # Two scales of correlated drift interrupt parallel stripes without
    # changing the overall colour or introducing large dark patches.
    drift_map = np.zeros_like(detail)
    for width, height, gain in [(55, 14, .28), (164, 33, .11)]:
        level = rng.standard_normal((height, width), dtype='f')
        drift_map += gain*np.asarray(Image.fromarray(level).resize(
            (size, size), Image.Resampling.BICUBIC))
    fade = smoothstep((metres-4.)/23.)*smoothstep((DETAIL_M-metres)/65.)
    relief = fade*(1.-.76*smoothstep((metres-75.)/140.))
    stones = 1.-smoothstep(metres/6.)
    grit = np.random.default_rng(274)
    for start in range(0, size, 64):
        rows = detail[start:start+64]
        v = (np.arange(start, start+len(rows), dtype='f')[:, None]+.5)*GRAIN_M/size
        # Break and fork the crests where the two ripple trains meet.
        y = v*(2*np.pi/128.)
        offset = drift_map[start:start+len(rows)]
        angle = 2*np.pi*(metres/1.24 + .42*np.sin(6*y+.18*metres)
                         + .19*np.sin(17*y-.09*metres) + offset)
        secondary = 2*np.pi*(metres/1.03 - .27*np.sin(12*y+.31*metres) - offset*.6)
        drift = .72+.28*np.sin(y*9+metres*.37)
        ripple = (np.sin(angle)+.2*np.sin(2*angle))*drift + .45*np.sin(secondary)
        noise = rng.standard_normal(rows.shape, dtype='f')
        grain = (noise*16+rows*.27)*weight + fade*(ripple*7+noise*6+rows*.32)
        grain += stones*(noise*11+rows*.25)
        rgb[start:start+64] = np.clip(np.rint(base+grain[..., None]), 0, 255)
        slope = (np.cos(angle)+.4*np.cos(2*angle))*drift + .54*np.cos(secondary)
        channels = normal[start:start+64]
        dx = relief*(15*slope+noise*4)+weight*noise*9
        dy = relief*(5*slope+rows*.5)+weight*rows*.45
        for channel, value in enumerate((dx, dy)):
            value += stones*grit.standard_normal(rows.shape, dtype='f')*16
            channels[..., channel] = np.clip(np.rint(128+value), 0, 255)
        channels[..., 2] = 255
    return {'BaseColor': Image.fromarray(rgb), 'Normal': Image.fromarray(normal),
            'Packed': Image.new('RGB', (size, size), (255, 242, 0))}


def smoothstep(t):
    x = np.clip(t, 0., 1.)
    return x*x*(3.-2.*x)


def ease_hollow(normals, distance):
    """Limit the lighting slope through the steep return without flattening distant ridges."""
    n = normals.copy()
    ramp = smoothstep(distance / 10.)
    near = 1. - smoothstep((distance - 42.) / 63.)
    grade = np.linalg.norm(n[:, :2], axis=1) / np.maximum(n[:, 2], 1.e-8)
    # Fourth-order saturation keeps modest grades close to their measured slope.
    factor = (1. + (grade / .105)**4)**(-.25)
    blend = ramp * near
    active = blend > 0.
    n[active, :2] *= (1. + blend[active] * (factor[active] - 1.))[:, None]
    n[active] /= np.linalg.norm(n[active], axis=1, keepdims=True)
    return n


def grain_v(line, xy):
    """Run the grain along the route, keeping precision on long stages."""
    line = np.asarray(line)[:, :2]
    delta = np.diff(line, axis=0)
    length = np.r_[0., np.cumsum(np.linalg.norm(delta, axis=1))]

    def at(s):
        return np.column_stack([np.interp(s, length, col) for col in line.T])

    # A short chord ignores jitter between samples. Project the remaining
    # fraction of a station so successive vertices don't share a whole row.
    tangent = at(length+4.)-at(length-4.)
    tangent /= np.maximum(1.e-8, np.linalg.norm(tangent, axis=1, keepdims=True))
    idx = cKDTree(line).query(xy)[1]
    offset = xy-line[idx]
    along = length[idx]+np.einsum('ij,ij->i', offset, tangent[idx])
    # Wrap the projection around the ends where distance from the rim
    # already runs along the road. Mirror at tile boundaries to avoid jumps.
    side = np.abs(offset[:, 0]*tangent[idx, 1]-offset[:, 1]*tangent[idx, 0])
    over = along-np.clip(along, 0., length[-1])
    arc = np.hypot(side, over)*np.arctan2(over, side)
    station = along-over+arc
    # Mirror through the middle of a short stage to keep folds clear of the caps.
    return 1.-np.abs(((station-length[-1]*.5)/GRAIN_M) % 2.-1.)


def sand_uv(rim, points, normals, line, *, edges=None):
    """Fade colour first and then surface relief along both edges and caps."""
    if edges is not None:
        from imperial_dunes import project_rim, subdivide
        data, edges = subdivide(rim, np.zeros_like(rim), edges)
        rim = data[:, :3]
    distance = cKDTree(rim[:, :2]).query(points[:, :2])[0]
    if edges is not None:
        near = distance < 12.
        foot = project_rim(rim, edges, points[near, :2])
        distance[near] = np.linalg.norm(points[near, :2]-foot[:, :2], axis=1)
        distance[distance < 1.e-6] = 0.
    phase = np.clip(distance/FADE_M, 0., 1.)
    v = grain_v(line, points[:, :2])
    uv = np.c_[np.interp(distance, DISTANCE, COLUMNS), v]
    return np.stack((uv, uv), axis=1), phase


def bind(pk, track, art):
    """Add one stage-local material to the Forward mesh without re-encoding the road."""
    import project
    from cook import component
    from goldhill_bend_native import with_dependencies
    from goldhill_ground_native import SIZE, materials
    from native import add_materials

    root = '/Game/Stagegen/' + track.level + '/DuneSurround/'
    name = 'MI_HafrenDuneSand'
    images = sand_maps(SIZE)
    fs = project.game()
    art.update(materials(fs, images, lambda n: root+n, name))
    path = root+name
    resolver = SimpleNamespace(read=lambda key: art[key][1] if key in art else fs.read(key))
    enriched, refs = add_materials(pk, resolver, [path])
    idx = component(pk, True)[0]
    return with_dependencies(enriched, {idx: [refs[path]]}), path, refs[path]


# ACR 26756580. Both Wales sky lights sample the same donor volume.
# Keep all texture references and grid dimensions intact. Move the lighting
# volume below the stage so its forest occlusion cannot fall on the sand.
PROBE_SHIFT_CM = -1_000_000.
PROBE_HEIGHTS = (58700., 26300.)
SKY_PROBES = {'Captured Scene Sky Light': (41, 65), 'Cubemap Sky Light': (11, 53)}


def _shift_probes(body, name, resolve):
    import struct

    start, refs_at = SKY_PROBES[name]
    grid = struct.pack('<8i6d', 2, 8, 8, 4, 8, 8, 4, 2, 1400., 1400., 4000., 5600., 5600., 4000.)
    pos = start + len(grid)
    if body[start:pos] != grid or len(body) < pos + refs_at + 24:
        raise ValueError('Unsupported sky probe grid.')
    refs = struct.unpack_from('<ii', body, pos + refs_at)
    root = '/Game/Levels/WalesS4HafrenSouthBakedOcclusionTextures/'
    expected = (root + 'T_IndirectionTexture_M', root + 'T_ProbeColumnsHeightAtlas_M')
    if any(i >= 0 for i in refs) or tuple(map(resolve, refs)) != expected:
        raise ValueError('Unexpected sky probe textures.')
    pos += refs_at + 8
    moved = tuple(x + PROBE_SHIFT_CM for x in PROBE_HEIGHTS)
    bounds = struct.unpack_from('<2d', body, pos)
    if bounds == moved:
        return body
    if bounds != PROBE_HEIGHTS:
        raise ValueError('Unexpected Wales probe heights.')
    return body[:pos] + struct.pack('<2d', *moved) + body[pos+16:]


def isolate_sky(raw, build):
    """Keep the template's static occlusion volume clear of the surveyed sand."""
    from native import export_index, import_path
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    if build != '26756580':
        raise ValueError('Unsupported sky probe layout for this ACR build.')
    pk = Package(raw)
    changed = {}
    for name in SKY_PROBES:
        i = export_index(pk, name)
        export = pk.exports[i]
        if export.class_index != 0x697FBE5A3DBB9CC5:
            raise ValueError('Unexpected sky light class.')
        body = pk.export_bytes(export)
        shifted = _shift_probes(body, name, lambda ref: import_path(pk, ref))
        if shifted != body:
            changed[i] = shifted
    if not changed:
        return raw
    result = rewrite_package(pk, changed)
    after = Package(result)
    if (after.imported_package_names() != pk.imported_package_names()
            or len(after.exports) != len(pk.exports)
            or any(after.export_bytes(after.exports[i]) != (changed[i] if i in changed else pk.export_bytes(e))
                   for i, e in enumerate(pk.exports))):
        raise ValueError('Sky probe adjustment failed readback.')
    return result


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
