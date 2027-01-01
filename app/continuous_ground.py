"""Use a continuous native dirt finish on the visible LiDAR ground."""
from hashlib import sha256
import struct
from types import SimpleNamespace

import numpy as np
from scipy.spatial import cKDTree

from horizon import DUNE_LABEL, GREECE_PRESET

STYLE = 'continuous-dirt-v1'
BAND_M = 2.
TILE_M = 350.
GROUND_COLOR = 0x0a008000  # Neutral channels used on the existing driving mesh.


def terrain_uv(world_cm):
    """One planar coordinate field for every terrain section, including dunes."""
    uv = world_cm[:, :2] / (100*TILE_M)
    return np.stack((uv, uv), axis=1)


def shared_normals(road, ground):
    """Smooth coincident ground vertices, using the protected road at its edge."""
    # A 0.01 mm tolerance in cm covers differing floating point origins.
    _, ids, group = np.unique(np.round(ground['position'], 3), axis=0,
                              return_index=True, return_inverse=True)
    grouped = np.zeros((len(ids), 3))
    np.add.at(grouped, group, ground['normal'])
    length = np.linalg.norm(grouped, axis=1)
    if np.any(length < 1e-8):
        raise ValueError('The surveyed ground has an undefined shading normal.')
    grouped /= length[:, None]
    distance, nearest = cKDTree(road['position']).query(ground['position'][ids])
    seam = distance < .001
    grouped[seam] = road['normal'][nearest[seam]]
    if not seam.any():
        raise ValueError('The ground does not meet the driving mesh.')
    return grouped[group], int(seam.sum())


def sketch_clearance(road, points):
    """Distance from either lane edge, including the ground beyond a pinched verge.

    Measure in 3D to avoid projecting a high road onto a lower switchback.
    Average clearance around the point to round off peaks between
    nearby lanes. The radius is bounded so wide bends stay open.
    """
    rows = np.asarray(road['driving_mesh']['vertices']).reshape(-1, 7, 3)
    edges = np.concatenate((rows[:, 0], rows[:, -1]))
    result = np.full(len(points), 16.)
    tree = cKDTree(edges)
    for start in range(0, len(points), 32768):
        p = points[start:start+32768]
        d, i = tree.query(p, distance_upper_bound=16.)
        keep = np.flatnonzero(d < 16.)
        i, xyz = i[keep], p[keep]
        row = i % len(rows)
        best = d[keep].copy()
        # Project onto both neighbouring segments, never across two edges.
        for j in (i-(row > 0), i+(row < len(rows)-1)):
            a = edges[i]
            step = edges[j]-a
            u = ((xyz-a)*step).sum(axis=1)/np.maximum(1.e-12, (step*step).sum(axis=1))
            projection = a+np.clip(u, 0., 1.)[:, None]*step
            distance = np.linalg.norm(xyz-projection, axis=1)
            best = np.minimum(best, distance)
        radius = np.minimum(.85*best, 4.)
        surrounding = np.zeros_like(best)
        for angle in np.arange(8)*np.pi/4:
            delta = radius[:, None]*[np.cos(angle), np.sin(angle), 0.]
            surrounding += tree.query(xyz+delta)[0]
        result[start+keep] = np.minimum(best, surrounding/8.)
    return result


def joined_width(track, doc):
    from horizon import uses_dunes
    if (not doc.get('pavement') and uses_dunes(doc.get('far_away')) and
            getattr(track, 'info', {}).get('source', {}).get('kind') == 'contour-sketch/1'):
        return doc.get('road_texture_width_m') or 0.
    return 0.


def gravel_phase(road, points, width):
    start = max(0., width-1.)
    distance = sketch_clearance(road, points)
    t = np.clip((distance-start)/(width+1.-start), 0., 1.)
    return t*t*(3.-2.*t)


def gravel_room(stations, lane, outside):
    """Taper by actual inside edge travel, which can nearly stop at an apex."""
    steps = np.minimum(np.diff(stations), np.linalg.norm(np.diff(lane[:, :2], axis=0), axis=1))
    room = outside.copy()
    for direction in (1, -1):
        edge = room[::direction]
        for i, step in enumerate(steps[::direction]):
            edge[i+1] = min(edge[i+1], edge[i]+.30*step)
    return room


def _profile(track, road, world, width, band_m=BAND_M):
    """Find each vertex by survey row, not by proximity to a neighbouring turn."""
    origin = np.asarray(track.fit['origin_ue_m'])
    rows = road.reshape(-1, 7)
    if len(rows) != len(track.points):
        raise ValueError('The gravel road does not match the surveyed stations.')
    position, fraction, coords = [], [], []
    # Vary the transition on each side, keeping both ends pinned to the
    # measured surface. Interpolation within faces keeps the mask continuous.
    for side, edge, inner, sign in (('left', 0, 1, -1), ('right', 6, 5, 1)):
        edge_xyz = rows['position'][:, edge] / 100 - origin
        edge_uv = rows['uv'][:, edge]
        step = edge_xyz - (rows['position'][:, inner] / 100 - origin)
        span = np.linalg.norm(step[:, :2], axis=1)
        if np.any(span < 1.e-6):
            raise ValueError('The measured road has a collapsed outer strip.')
        gradient = (edge_uv - rows['uv'][:, inner]) / span[:, None]

        def band(name):
            mesh = track.road['terrain'][side + '-' + name]
            return np.asarray(mesh['vertices']).reshape(len(rows), -1, 3)

        shoulder, verge = band('shoulder'), band('verge')
        outside = np.linalg.norm(verge[..., :2] - edge_xyz[:, None, :2], axis=2).max(axis=1)
        if (outside <= 0).any():
            raise ValueError('The surveyed verge has no space for a gravel transition.')
        s = track.station
        drift = .32*np.sin(.29*s + sign) + .16*np.cos(.83*s - 2*sign)
        if track.road.get('sketch_hills'):
            outside = gravel_room(s, edge_xyz, outside)
        end = np.minimum(outside, np.maximum(band_m, (width or 0.) + band_m/2 + drift))
        start = np.maximum(0., end - band_m)
        strip = np.concatenate((shoulder, verge), axis=1)
        distance = np.linalg.norm(strip[..., :2] - edge_xyz[:, None, :2], axis=2)
        distance[distance < 1e-5] = 0.
        phase = np.clip((distance - start[:, None]) / (end - start)[:, None], 0., 1.)
        uv = edge_uv[:, None, :] + distance[..., None]*gradient[:, None, :]
        # The stock inside edge meets U=0 modulo a whole texture repeat.
        # Spread the correction across the extension only, never the lane.
        join = np.where(phase == 0., distance, 0.).max(axis=1)
        last_u = edge_uv[:, 0] + join*gradient[:, 0]
        delta = np.rint(last_u) - last_u
        scale = np.divide(delta, join, out=np.zeros_like(join), where=join > 1.)
        uv[:, :, 0] += distance*scale[:, None]
        position.append(strip.reshape(-1, 3))
        fraction.append(phase.ravel())
        coords.append(uv.reshape(-1, 8))
    error, index = cKDTree(np.vstack(position)).query(world / 100 - origin)
    alpha = np.concatenate(fraction)[index]
    alpha[error > 1.e-5] = 1.  # Exterior surveys and optional backdrop geometry.
    return alpha, np.vstack(coords)[index]


def _section(vertices, faces):
    from stagegen.build.writers import _hdr_for
    ids, indices = np.unique(faces, return_inverse=True)
    xyz = vertices['position'][ids]
    return b''.join((_hdr_for([0, 1, 2, 4], [3]), struct.pack('<I', len(ids)),
                     vertices[ids].tobytes(), struct.pack('<I', indices.size),
                     indices.astype('<u4').tobytes(),
                     struct.pack('<6dBB', *xyz.min(axis=0), *xyz.max(axis=0), 1, 1)))


def _layers(road, ground, faces, normals, alpha, uv, *, joined=False, cuttings=False, painted=None):
    """Partition whole faces. The shared vertices carry each end of the blend."""
    from procmesh import write_section
    inside = (alpha[faces] == 0).all(axis=1)
    if joined:
        # A single edge material spans the full shoulder on sketches. Its
        # unwrapped stations must reach every row, including pinched turns.
        inside[:] = False
    outside = (alpha[faces] == 1).all(axis=1)
    trim = ~(inside | outside)
    if not trim.any():
        raise ValueError('No usable roadside blend on the survey.')
    world = ground['position']
    tangent = np.array([1., 0., 0.]) - normals*normals[:, :1]
    vertical = np.linalg.norm(tangent, axis=1) < 1.e-6
    tangent[vertical] = np.array([0., 1., 0.]) - normals[vertical]*normals[vertical, 1:2]
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    records = np.empty(len(ground), dtype=road.dtype)
    for field in ('vh', 'th', 'color'):
        records[field] = road[field][0]
    records['position'], records['normal'], records['tangent'] = world, normals, tangent
    records['uv'] = uv
    if inside.any():
        yield 'road', _section(records, faces[inside]), inside
    # Stock roadside U runs from 0 to 1 outwards on BOTH sides. Continue
    # the other coordinates from the actual seven-column driving section.
    records['uv'][:, 0] = alpha
    yield 'trim', _section(records, faces[trim]), trim
    cut = None
    if cuttings and outside.any():
        from forest_cuttings import exposure, layer
        # Keep the ordinary soil UVs and colours underneath every terrain
        # stroke, including a brush that crosses a future material boundary.
        eligible = outside if painted is None else outside & ~painted
        weight = exposure(world/100., normals, faces[eligible], road['position']/100.)
        selected = eligible & (weight[faces] > 0.).any(axis=1)
        if selected.any() and (outside & ~selected).any():
            cut = selected
            outside = outside & ~cut
    if outside.any():
        ids, inverse = np.unique(faces[outside], return_inverse=True)
        section = write_section(world[ids], inverse.reshape(-1, 3)[:, [0, 2, 1]],
                                source_uv=terrain_uv(world[ids]), source_normals=normals[ids],
                                source_tangents=tangent[ids], source_colors=records['color'][ids])
        yield 'soil', section, outside
    if cut is not None:
        yield 'cut', layer(records, faces[cut], weight), cut


def apply(raw, game, track, progress, width, *, band_m=BAND_M, forest=False, joined=False, elatia=False,
          on_repair=None, cuttings=False, terrain_marks=()):
    from cook import arrays, component
    from elatia_road_shoulder import attrs
    from goldhill_bend_native import with_dependencies
    from ground_masks import materials, forest_road, elatia_materials
    from native import add_materials, import_path
    from new_stage_cook import PALETTE
    from procmesh import read_component
    from road_appearance import validate_width
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    validate_width(width)
    progress('Building shared soil masks and the gravel transition.')
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    names = [import_path(pk, ref) for ref in refs]
    if (names[0] != PALETTE['road'] or len(parts) < 3
            or not set(names[1:]) <= {PALETTE['gravel'], PALETTE['soil']}):
        raise ValueError('Continuous dirt requires the original LiDAR gravel palette.')
    road = attrs(parts[0])
    if len(road) % 7 or road['uv'].shape[1] != 8 or not np.all(road['color'] == GROUND_COLOR):
        raise ValueError('Unsupported LiDAR gravel vertex layout.')
    records = [attrs(section) for section in parts[1:]]
    ground = np.concatenate(records)
    offsets = np.cumsum([0] + [len(a) for a in records[:-1]])
    faces = np.vstack([arrays(section)[1] + offset for section, offset in zip(parts[1:], offsets, strict=True)])
    normals, welded = shared_normals(road, ground)
    alpha, uv = _profile(track, road, ground['position'], width, band_m)
    if joined:
        local = ground['position']/100-np.asarray(track.fit['origin_ue_m'])
        alpha = gravel_phase(track.road, local, width)
    if not (np.isfinite(alpha).all() and np.isfinite(uv).all()):
        raise ValueError('Nonfinite road texture coordinates.')
    patch = None
    if elatia or forest:
        if (elatia and forest) or game.build != '26756580':
            raise ValueError('Unsupported gravel terrain pair.')
        from desert_folds import repair
        progress('Checking steep roadside terrain for angular folds.')
        outside = (alpha[faces] == 1).all(axis=1)
        # Never include the optional distant backdrop in the placement surface.
        outside[sum(len(m['triangles']) for m in track.road['terrain'].values()):] = False
        patch = repair(ground['position']/100., faces[:, [0, 2, 1]], normals, outside,
                       road['position'].reshape(-1, 7, 3)/100.)
        if patch is not None:
            ground, faces, normals, alpha, uv = patch.insert(ground, faces, normals, alpha, uv)
            if on_repair is not None:
                on_repair(patch)
    if elatia:
        # Reference both halves of the same installed material. The shared
        # world projection keeps stone and scrub continuous across the verge.
        art, trim, soil, masks = elatia_materials(game, track.level)
    else:
        art, trim, soil, masks = materials(game, track.level, forest=forest)
    resolver = SimpleNamespace(read=lambda path: art[path][1] if path in art else game.read(path))
    path = forest_road(soil) if forest else None
    enriched, added = add_materials(pk, resolver, [trim, soil] + ([path] if forest else []))
    enriched = with_dependencies(enriched, {index: list(added.values())})
    lane = added[path] if forest else refs[0]
    layer_refs = {'road': lane, 'trim': added[trim], 'soil': added[soil], 'cut': added[trim]}
    if cuttings and (not forest or joined or not width):
        raise ValueError('A measured Forest Gravel shoulder is required for cuttings.')
    painted = None
    if cuttings and terrain_marks:
        from cook import terrain_labels
        painted = terrain_labels(ground['position'], faces, np.asarray(track.fit['rotation']),
                                 np.asarray(track.fit['origin_ue_m']), terrain_marks) >= 0
    layers = list(_layers(road, ground, faces, normals, alpha, uv, joined=joined,
                          cuttings=cuttings, painted=painted))
    sections = [parts[0]] + [section for _, section, _ in layers]
    new_refs = [lane] + [layer_refs[name] for name, _, _ in layers]
    body = (head + struct.pack('<I', len(sections)) + b''.join(sections) + border
            + box.astype('<f8').tobytes() + struct.pack(f'<I{len(new_refs)}i', len(new_refs), *new_refs) + tail)
    result = rewrite_package(enriched, {index: body})
    after = Package(result)
    if forest and import_path(after, lane) != path:
        raise ValueError('Forest gravel material did not survive native readback.')
    meshes, actual_refs = read_component(after.export_bytes(after.exports[index]))
    if (actual_refs != new_refs or component(after, True)[2] != sections
            or any(after.export_bytes(after.exports[i]) != pk.export_bytes(e)
                   for i, e in enumerate(pk.exports) if i != index)):
        raise ValueError('Continuous dirt changed a protected section or gameplay export.')
    counts = {'road': 0}
    for (name, _, selected), (xyz, triangles) in zip(layers, meshes[1:], strict=True):
        np.testing.assert_array_equal(xyz[triangles], ground['position'][faces[selected]])
        counts[name] = len(triangles)
    if sum(counts.values()) != len(faces):
        raise ValueError('The ground partition lost or duplicated a face.')
    return result, art, dict(
        **({'joined_gravel_m': width} if joined else {}),
        **({'terrain_folds': patch.report} if patch is not None else {}),
        **({'forest_cuttings': True} if cuttings else {}),
        style=STYLE, material=soil, roadside_material=trim, shared_inputs=masks,
        road_section_sha256=sha256(parts[0]).hexdigest(), terrain_sections=len(layers),
        transition=dict(extra_width_per_side_m=width, nominal_blend_m=band_m,
                        shared_road_vertices=welded, triangles=counts, driving_section_unchanged=True,
                        terrain_triangles_unchanged=patch is None))


def pocket_section(parts, world, faces, normals, phase):
    """Continue the native edge material on just the adjoining visual faces."""
    from elatia_road_shoulder import attrs
    selected = (phase[faces] < 1.).any(axis=1)
    if not selected.any():
        return None
    ids, index = np.unique(faces[selected], return_inverse=True)
    triangles = index.reshape(-1, 3)
    # Reuse the mapped eight-channel edge attributes, including vertices in
    # material-painted subsets. Do not pull tyre marks from the lane itself.
    strips = [a for a in map(attrs, parts[1:]) if a['uv'].shape[1] == 8]
    source = np.concatenate(strips)
    xyz = world[ids]
    gap, nearest = cKDTree(source['position']).query(xyz)
    data = source[nearest].copy()
    data['position'] = xyz
    data['normal'] = normals[ids]
    tangent = data['tangent']
    tangent -= (tangent*data['normal']).sum(axis=1)[:, None]*data['normal']
    tangent /= np.maximum(1.e-12, np.linalg.norm(tangent, axis=1)[:, None])
    interior = gap > .002
    blend = phase[ids[interior]]
    uv = data['uv']
    uv[interior, 0] = blend
    uv[interior, 2] = .5+np.sign(uv[interior, 2]-.5)*(.25+.25*blend)
    # Keep detail moving across the gap even where many points project
    # onto the same rim vertex. Preserve every shared vertex verbatim.
    offset = (xyz-source['position'][nearest])/100.
    uv[interior, 1::2] += offset[interior, :1]/[4.05, 8.1, 100., 100.]
    uv[interior, 4] += offset[interior, 1]/5.5
    uv[interior, 6] = 1.-uv[interior, 4]
    section = _section(data, triangles[:, [0, 2, 1]])
    return section, xyz, triangles, ~selected


def surround(raw, track, progress, material, *, variation=0, forest=False, terrain=None,
             ground_art=None, on_sand=None, gravel=None):
    from cook import component
    from dune_surround import _terrain, append_section, describe
    from elatia_road_shoulder import attrs
    from native import import_path
    from procmesh import write_section
    from stagegen.extract.zen import Package

    progress('Continuing the surveyed soil and lighting onto the surround.')
    pk = Package(raw)
    parts = component(pk, True)[2]
    # Even if the author painted every soil face, the original import remains.
    reference, = [-(i+1) for i, obj in enumerate(pk.imports)
                  if obj >> 62 == 2 and import_path(pk, -(i+1)) == material]
    origin = np.asarray(track.fit['origin_ue_m'])
    rotation = np.asarray(track.fit['rotation'])

    def boundary(rim):
        sections = [attrs(p) for p in parts]
        tree = cKDTree(np.vstack([a['position'] for a in sections]))
        error, indices = tree.query((rim @ rotation + origin)*100)
        if error.max() > .002:
            raise ValueError('The visual ground no longer meets the measured dune rim.')
        return np.vstack([a['normal'] for a in sections])[indices] @ rotation.T

    if forest:
        from dune_surround import prepare_terrain
        from horizon import FOREST_PRESET, PRESETS, _rim
        points, faces, normals, report = prepare_terrain(track, rim_normals=boundary, forest=True)(0)
        report.update(preset=FOREST_PRESET, label=PRESETS[FOREST_PRESET]['label'],
                      material=material, tile_m=TILE_M)
        if on_sand is not None:
            on_sand((points, faces, *_rim(track.road)))
    elif terrain is None:
        if on_sand is None:
            points, faces, normals, report = _terrain(track, rim_normals=boundary, variation=variation)
        else:
            from dune_surround import prepare_terrain
            points, faces, normals, report = prepare_terrain(track, rim_normals=boundary, elatia=True, ranges=True)(variation)
        if on_sand is not None:
            from imperial_dunes import survey_rim
            from ground_masks import ELATIA_FIELD_M
            report['soil_field_m'] = ELATIA_FIELD_M
            on_sand((points, faces, *survey_rim(track.road)))
        report.update(preset=GREECE_PRESET, label=DUNE_LABEL,
                      material=material, mapping='Shared world-space soil and survey rim normals',
                      tile_m=TILE_M)
    else:
        from horizon import IMPERIAL_PRESET, PRESETS
        from imperial_dunes import survey_rim
        from sand_transition import bind, sand_uv, ease_hollow, DISTANCE, COLUMNS, FADE_M, DETAIL_M
        points, faces, normals, report = terrain(track, rim_normals=boundary)
        rim, edges = survey_rim(track.road)
        if on_sand is not None:
            on_sand((points, faces, rim, edges))
        uv, phase = sand_uv(rim, points, normals, track.road['centre'], edges=edges)
        normals = ease_hollow(normals, np.interp(uv[:, 0, 0], COLUMNS, DISTANCE))
        near = material
        pk, material, reference = bind(pk, track, ground_art)
        report.update(preset=IMPERIAL_PRESET, label=PRESETS[IMPERIAL_PRESET]['label'],
                      material=material, near_material=near, continuous_sand=True,
                      wind_ripples=True, detail_fade_m=DETAIL_M,
                      sand_lighting=2, precomputed_sun_shadows=False, texture_fade_m=[0., FADE_M],
                      transition_triangles=int((phase[faces] < 1).any(axis=1).sum()),
                      mapping='Single sand material with gradually fading soil colour and grain')
    world = (points @ rotation + origin)*100
    if gravel:
        width, trim = gravel
        phase = gravel_phase(track.road, points, width)
        pocket = pocket_section(parts, world, faces, normals @ rotation, phase)
        if pocket is not None:
            section, xyz, triangles, remaining = pocket
            edge_ref, = [-(i+1) for i, obj in enumerate(pk.imports)
                         if obj >> 62 == 2 and import_path(pk, -(i+1)) == trim]
            pk = Package(append_section(pk, section, xyz, triangles, trim, edge_ref))
            report['joined_gravel_triangles'] = len(triangles)
            faces = faces[remaining]
    if report.get('elatia_ridges') and on_sand is not None:
        from desert_relief import add_valley
        pk, world, faces, normals = add_valley(pk, points, world, faces, normals, rotation, track, report)
    if forest and track.road.get('surface') != 'asphalt':
        from dune_surround import split_background
        from forest_background import BACKGROUND, partition, projection
        atlas = projection(track)
        xy = points[:, :2]
        far = partition(xy, faces, track.index.query(xy)[0], atlas.light(xy))
        hills = atlas.material(track, ground_art)
        pk, world, faces, normals = split_background(
            pk, world, faces, normals, rotation, far, atlas.uv(xy), hills, ground_art)
        report.update(woodland_material=BACKGROUND, woodland_span_m=atlas.span,
                      woodland_offset_m=atlas.offset.tolist(), woodland_triangles=int(far.sum()))
    section = write_section(world, faces, source_uv=terrain_uv(world) if terrain is None else uv,
                            source_normals=normals @ rotation,
                            source_tangents=np.broadcast_to(rotation[0], world.shape),
                            source_colors=np.full(len(world), GROUND_COLOR, dtype=np.uint32))
    result = append_section(pk, section, world, faces, material, reference)
    report = describe(report, parts, len(result)-len(raw))
    if forest:
        report['smoothing'] = 'Smooth woodland relief and shared survey rim normals'
    if terrain is not None:
        report['smoothing'] = 'Survey pyramid and area-weighted mesh normals with a shared rim'
    return result, report
