"""Route-resident Elatia silhouettes fitted to the actual 360 terrain."""
import numpy as np

from forest_fill import lattice
from ground_sampling import sample_heights
from habitat import noise, smooth

REACH = 1500.


def candidates(track, ground, plane, *, elatia=False):
    rng = np.random.default_rng(90927 if plane else 24387)
    pitch = 12.2 if elatia else 9.
    xy = lattice(track, 21. if plane else pitch, REACH, rng)
    distance, index = track.index.query(xy)
    # Break up the outer edge in broad stands and leave gaps across valleys.
    patch = .6*noise(xy, 112., 27)+.4*noise(xy, 42., 19)
    start = smooth((distance-650.)/200.) if plane else smooth((distance-275.)/130.)
    end = smooth((REACH-distance)/(440.+190.*noise(xy, 185., 9)))
    cover = (.46 if plane else .76)*smooth((patch+.41)/.82)
    take = rng.random(len(xy)) < start*end*cover
    xy, index = xy[take], index[take]
    slopes = np.empty((len(xy), 2))
    z = sample_heights(ground, xy, gradients=slopes)
    grade = np.linalg.norm(slopes, axis=1)
    keep = np.isfinite(z) & (grade < (.68 if plane else .93))
    xy, index, z, slopes = (v[keep] for v in (xy, index, z, slopes))
    if plane:
        # Run each strip along the local contour. Orient its front toward the road.
        view = track.points[index, :2]-xy
        facing = np.arctan2(view[:, 1], view[:, 0])
        angle = np.arctan2(slopes[:, 1], slopes[:, 0])
        angle += np.where(np.cos(angle-facing)<0., np.pi, 0.)
        angle = np.where(np.abs(np.cos(angle-facing))<.55, facing, angle)+np.pi/2
        scale = rng.uniform(8., 14., len(xy))
        axis = np.column_stack([np.cos(angle),np.sin(angle)])
        tips = axis*scale[:, None]*.48
        zs = np.stack([sample_heights(ground, xy+tips), sample_heights(ground, xy-tips)])
        z = np.minimum(z, zs.min(axis=0))-.45
        z[zs.max(axis=0)-z > scale*.42] = np.nan
    else:
        if elatia:
            # On distant Elatia slopes large crowns are cheaper than many
            # tightly packed small proxies. Stagger the change across stands.
            d = np.linalg.norm(track.points[index, :2]-xy, axis=1)
            scale = rng.uniform(1.18, 1.83, len(xy))
            mature = rng.random(len(xy)) < .83*smooth((d-305.)/370.)
            scale[mature] = rng.uniform(1.84, 2.08, mature.sum())
        else:
            scale = rng.uniform(1.18, 1.83, len(xy))
        angle = rng.uniform(-np.pi, np.pi, len(xy))
        z -= .21
    return [dict(id=('treeline-' if plane else 'proxy-')+str(i), mesh=int(plane),
                 position=[float(x),float(y),float(h)], scale=float(size),
                 axes=[[float(c),float(s),0.],[-float(s),float(c),0.],[0.,0.,1.]])
            for i, ((x,y),h,size,c,s) in enumerate(zip(xy,z,scale,np.cos(angle),np.sin(angle)))
            if np.isfinite(h)]


def encode(track, mesh, fit, start, progress, *, elatia=False, mountain_sites=()):
    from project import Ground
    from native_foliage import PROXY_TREE, TREELINE
    from new_stage_cook import encode_cells
    vertices, faces = mesh[:2]
    ground = Ground(dict(track.road, terrain={'skyline':dict(vertices=vertices, triangles=faces)}))
    trees = candidates(track, ground, False, elatia=elatia)
    planes = candidates(track, ground, True)
    low, high = [], []
    if elatia and mountain_sites:
        from desert_foothill import foothill_plants
        from desert_relief import MOUNT
        mount = next((s for s in mountain_sites if s['mesh'] == MOUNT), None)
        if mount is not None:
            low, high = foothill_plants(track, mount, ground)
            trees.extend(low)
            planes.extend(high)
    assets = [dict(path=PROXY_TREE), dict(path=TREELINE)]
    records, cells = encode_cells(trees+planes, assets, fit, track, True, progress,
                                  index_start=start, exterior=True, proxies=True)
    if sum(r['instances'] for r in records) != len(trees)+len(planes):
        raise ValueError('Incomplete Elatia skyline.')
    report = dict(proxy_trees=len(trees), treeline_planes=len(planes), proxy_reach_m=REACH)
    if low or high:
        positions = np.array([p['position'][:2] for p in low+high])
        far = track.index.query(positions)[0].max()
        report.update(mountain_trees=len(low), mountain_treelines=len(high),
                      proxy_reach_m=max(REACH, int(np.ceil(far))))
    return records, cells, report


SKY = '/Game/Data/Environments/Common/BC_DMSky_Candidate'
GREECE_SKY = SKY + 'Greece'


def controller(raw, fs):
    """Use the game's Greece weather blueprint on our generated actor.

    Each component template has its own public export hash. Renaming only
    the package would leave every such reference pointing at a missing object.
    Keep the actor, its properties, the time controls and the probe isolation.
    """
    import re
    import struct
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    before = Package(raw)
    paths = before.imported_package_names()
    if (fs.build != '26756580' or not re.fullmatch(r'/Game/Levels/ContourLidar[0-9a-f]{12}', before.name)
            or paths.count(SKY) != 1 or GREECE_SKY in paths):
        raise ValueError('Unexpected desert lighting host.')

    def public(path):
        asset = Package(fs.read('acr/Content/'+path[6:]+'.uasset'))
        if asset.name != path:
            raise ValueError('Unexpected sky blueprint.')
        return {e.name: e.public_hash for e in asset.exports if e.public_hash}

    old, new = public(SKY), public(GREECE_SKY)
    names = {name: name.replace('BC_DMSky_Candidate', 'BC_DMSky_CandidateGreece') for name in old}
    if len(old) != 8 or set(names.values()) != set(new):
        raise ValueError('Incompatible Greece weather components.')
    targets = {old[k]: new[v] for k, v in names.items()}
    slots, other = set(), set()
    for ref in before.imports:
        if ref >> 62 == 2:
            used = slots if paths[(ref >> 32) & 0x3fffffff] == SKY else other
            used.add(ref & 0xffffffff)
    hashes = struct.Struct('<'+'Q'*((before.import_map_off-before.imported_hashes_off)//8))
    values = list(hashes.unpack_from(raw, before.imported_hashes_off))
    if (slots & other or len(slots) != len(targets) or max(slots) >= len(values)
            or {values[i] for i in slots} != targets.keys()):
        raise ValueError('Unexpected shared or missing desert sky references.')
    for i in slots:
        values[i] = targets[values[i]]
    renamed = rename_package(raw, lambda n: GREECE_SKY if n == SKY else n)
    data = bytearray(renamed)
    hashes.pack_into(data, Package(renamed).imported_hashes_off, *values)
    result = bytes(data)
    saved = Package(result)
    paths[paths.index(SKY)] = GREECE_SKY
    if (saved.imported_package_names() != paths or saved.imports != before.imports
            or hashes.unpack_from(result, saved.imported_hashes_off) != tuple(values)
            or len(saved.exports) != len(before.exports)
            or any(saved.export_bytes(saved.exports[i]) != before.export_bytes(e)
                   for i, e in enumerate(before.exports))):
        raise ValueError('Greece weather controller failed readback.')
    return result


# Latitude, longitude, local UTC offset, and the Elatia summer reference date.
# Runtime time of day, cloud cover, wetness and weather stay under ACR control.
SUN_TRACK = (41., 24., 2., 2026, 6, 26)


def _summer(body):
    """Set the solar path on our local sky actor (26756580)."""
    import struct
    from stagegen.build.writers import _hdr_for
    from stagegen.extract.unversioned import Reader

    r = Reader(body)
    fields, zeros = r.header_full()
    # The reference host omits the zero time zone from the payload. Include
    # the double when changing it, in order, without touching the time clock.
    if (len(body) != 11450 or r.p != 96 or zeros != [25, 269, 307]
            or 114 in fields or 443 in fields or 115 not in fields or 462 not in fields
            or [k for k in fields if 267 <= k <= 272] != [267, 268, 270, 271, 272]
            or struct.unpack_from('<ddiii', body, 228) != (52.28, -3.4, 2025, 11, 3)
            or struct.unpack_from('<d', body, 212)[0] != 1.5
            or body[9975:9981] != b'\x01\x05\0\0\x008'):
        raise ValueError('Unexpected host calendar. Check the installed game version.')
    fields = sorted([*fields, 114, 269, 443])
    zeros = [25, 307]
    header = _hdr_for(fields, zeros)
    # DayPhaseAndWeatherBasedFloat.Day, then the sun calculation's location
    # and calendar. Keep the live component links and transient caches.
    day = _hdr_for([4])+struct.pack('<f', 2.)
    calendar = struct.pack('<dddiii', *SUN_TRACK)
    ao = _hdr_for([415])+struct.pack('<f', .6)
    result = (header+body[r.p:212]+day+body[212:228]+calendar+body[256:9975]+ao+body[9975:])
    check = Reader(result)
    if (check.header_full() != (fields, zeros)
            or struct.unpack_from('<dddiii', result, check.p+132+len(day)) != SUN_TRACK
            or result[check.p:check.p+116] != body[96:212]):
        raise ValueError('Desert sun settings failed readback.')
    return result


# An installed renderer plug-in material used by both Greek stages.
MESH_BLEND = '/dmrender/Data/Materials/Materials/MI_MeshBlendPostProcess_HIGH'


def _post_settings(body, material):
    """Write local camera settings. Retain the host's dynamic post effect."""
    import struct
    from stagegen.build.writers import _hdr_for
    from stagegen.extract.unversioned import Reader

    reader = Reader(body)
    if (len(body) != 228 or reader.header_full() != ([0, 7, 39, 47], [38])
            or reader.p != 9 or material >= 0):
        raise ValueError('Unexpected camera component.')
    fields, zero = reader.header_full()
    expected = [30, 40, 41, 42, 65, 67, 74, 77, 78, 80, 81, 84, 98, 104, 107, 108, 110, 123, 125,
                126, 188, 189, 192, 196, 214, 284, 314, 315, 338, 348, 358, 370, 371, 383, 391,
                393, 402, 415, 417, 419, 461, 462, 504]
    if (fields != expected or zero != [321, 389] or reader.p != 80 or body[80] != 1
            or body[105:109] != struct.pack('<f', .5)
            or body[146:154] != struct.pack('<ff', .474, .9)
            or body[170:182] != _hdr_for([0])+struct.pack('<i', 1)+_hdr_for([0, 1])+struct.pack('<f', 1.)
            or struct.unpack_from('<i', body, 182)[0] <= 0):
        raise ValueError('Unexpected camera settings.')
    # Restore the normal film toe. Add the minimum and maximum exposure in
    # EV, followed by the Greece vignette and ambient occlusion intensities.
    fields = sorted((set(fields)-{30, 284}) | {368, 369})
    header = _hdr_for(fields, zero)
    blend = _hdr_for([0, 1])+struct.pack('<fi', 1., material)
    result = (body[:9]+header+body[81:105]+body[109:126]+struct.pack('<ff', -8., 3.8)
              +body[126:146]+struct.pack('<ff', .42, .60)+body[154:172]+struct.pack('<i', 2)
              +body[176:186]+blend+body[186:])
    check = Reader(result, 9)
    if (check.header_full() != (fields, zero) or len(result) != 237
            or result[117:125] != struct.pack('<ff', -8., 3.8)
            or struct.unpack_from('<i', result, 171)[0] != 2 or result[185:195] != blend):
        raise ValueError('Camera settings failed readback.')
    return result


def post_process(raw, fs):
    """Enable the installed Greek contact blend on this generated world only."""
    import re
    from types import SimpleNamespace
    from goldhill_bend_native import with_dependencies
    from native import add_materials, export_index, import_path
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package
    from zen_dependency_edit import groups

    pk = Package(raw)
    index = export_index(pk, 'PostProcess')
    if (fs.build != '26756580' or not re.fullmatch(r'/Game/Levels/ContourLidar[0-9a-f]{12}', pk.name)
            or pk.exports[index].class_index != 0x474e6f862b9cf61a
            or MESH_BLEND in pk.imported_package_names()):
        raise ValueError('Unexpected desert post-process host.')
    # Its mount point is outside /Game. Resolve the single reference from
    # the installed renderer without adding a local material to the package.
    path = 'Engine/Plugins/darkmatter/dmrender/Content/'+MESH_BLEND[len('/dmrender/'):]+'.uasset'
    asset = fs.read(path)
    if Package(asset).name != MESH_BLEND:
        raise ValueError('Unexpected mesh blend material.')
    extended, refs = add_materials(pk, SimpleNamespace(read=lambda _: asset), [MESH_BLEND])
    ref = refs[MESH_BLEND]
    extended = with_dependencies(extended, {index: [ref]})
    camera = _post_settings(pk.export_bytes(pk.exports[index]), ref)
    result = rewrite_package(extended, {index: camera})
    seen = Package(result)
    if (import_path(seen, ref) != MESH_BLEND or ref not in groups(
            seen.d, seen.dep_hdr_off, seen.dep_entries_off, index)[2]
            or seen.imported_package_names() != [*pk.imported_package_names(), MESH_BLEND]
            or any(seen.export_bytes(seen.exports[i]) != (camera if i == index else pk.export_bytes(e))
                   for i, e in enumerate(pk.exports))):
        raise ValueError('Mesh blend failed readback.')
    return result


def atmosphere(raw, build, *, summer=False):
    """Tune the generated stage's dynamic haze. Keep the host weather controller."""
    import re
    import struct
    from native import export_index
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.build.zen_write import rewrite_package

    pk = Package(raw)
    if build != '26756580' or not re.fullmatch(r'/Game/Levels/ContourLidar[0-9a-f]{12}', pk.name):
        raise ValueError('Unsupported desert atmosphere host.')
    # Build-specific scalar and linear colour slots. Do not modify references,
    # precomputed lighting, visibility, weather animation or component transforms.
    layouts = {
        'HeightFog': (0x44b97178783a1431, [0,1,14,19,24,35,39,47,67,75], [4,66],
                      {0: (.0024, .0062, .040, .037, .033, .29)}),
        'SkyAtmosphere': (0x4ec31ff54fba6831, [6,7,9,13,15,16,18,21,28,32,40,60,68], [59],
                          {4: (.17, .40, 1., 1.), 20: (.0072,), 64: (3.01,)})}
    changes = {}
    if summer:
        actor, = [i for i, e in enumerate(pk.exports) if e.name.startswith('BC_DMSky_Candidate_C_UAID_')]
        changes[actor] = _summer(pk.export_bytes(pk.exports[actor]))
    for name, (kind, fields, zeros, updates) in layouts.items():
        idx = export_index(pk, name)
        component = pk.exports[idx]
        body = bytearray(pk.export_bytes(component))
        r = Reader(body)
        if component.class_index != kind or r.header_full() != (fields, zeros):
            raise ValueError('Unexpected desert atmosphere layout for '+name)
        for offset, values in updates.items():
            struct.pack_into('<'+str(len(values))+'f', body, r.p+offset, *values)
        changes[idx] = bytes(body)
    result = rewrite_package(pk, changes)
    saved = Package(result)
    if (len(saved.exports) != len(pk.exports) or saved.imported_package_names() != pk.imported_package_names()
            or any(saved.export_bytes(saved.exports[i]) != changes.get(i, pk.export_bytes(e))
                   for i, e in enumerate(pk.exports))):
        raise ValueError('Desert atmosphere failed readback.')
    return result
