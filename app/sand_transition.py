"""One continuously shaded sand surface, including the full soil transition."""
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

FADE_M = 42.
RIM = np.array([158, 131, 94])
GOLD = np.array([222, 174, 108])


def sand_colour(size):
    # Keep both endpoints away from the wrapping texture boundary. Mips blend
    # grains out gradually. A wide solid tail covers all distant elevations.
    u = ((np.arange(size, dtype='f')+.5)/size-.125)/.75
    t = np.clip(u, 0., 1.)
    t = t*t*(3.-2.*t)
    base = (1.-t[:, None])*RIM + t[:, None]*GOLD
    weight = np.maximum(0., 1.-np.clip(u, 0., 1.)*1.8)**2
    rgb = np.empty((size, size, 3), dtype='u1')
    rng = np.random.default_rng(2917)
    detail = np.zeros((size, size), dtype='f')
    for scale, gain in [(4, 15), (12, 8), (52, 3)]:
        level = rng.standard_normal((size//scale, size//scale), dtype='f')
        detail += gain*np.asarray(Image.fromarray(level).resize((size, size), Image.Resampling.BILINEAR))
    for start in range(0, size, 64):
        rows = detail[start:start+64]
        grain = (rng.standard_normal(rows.shape, dtype='f')*28+rows)*weight
        rgb[start:start+64] = np.clip(np.rint(base+grain[..., None]), 0, 255)
    return Image.fromarray(rgb)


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
    return 1.-np.abs((station/48.+.5) % 2.-1.)


def sand_uv(rim, points, normals, line):
    """Follow both edges and end caps. Reach full sand sooner on steep dunes."""
    distance = cKDTree(rim[:, :2]).query(points[:, :2])[0]
    slope = np.hypot(normals[:, 0], normals[:, 1])
    phase = np.clip(distance*(1.+np.minimum(.55, slope))/FADE_M, 0., 1.)
    v = np.zeros_like(phase)
    near = distance < FADE_M
    v[near] = grain_v(line, points[near, :2])
    uv = np.c_[.125+.75*phase, v]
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
    images = {'BaseColor': sand_colour(SIZE),
              'Normal': Image.new('RGB', (SIZE, SIZE), (128, 128, 255)),
              'Packed': Image.new('RGB', (SIZE, SIZE), (255, 242, 0))}
    fs = project.game()
    art.update(materials(fs, images, lambda n: root+n, name))
    path = root+name
    resolver = SimpleNamespace(read=lambda key: art[key][1] if key in art else fs.read(key))
    enriched, refs = add_materials(pk, resolver, [path])
    idx = component(pk, True)[0]
    return with_dependencies(enriched, {idx: [refs[path]]}), path, refs[path]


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
