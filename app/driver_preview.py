"""Read-only scene inputs for Driver view. No world, build or project writes."""
from functools import lru_cache
from copy import copy
import io
import hashlib
import tempfile
from pathlib import Path
import json
import struct

import numpy as np
from PIL import Image

from assets import display_model
from fence_orientation import X_AXIS_FENCES
from grass_alignment import SLOPE_ALIGNED_MESHES
from ground_contact import SUPPORTED_MESHES, apply_ground_contact
from native_foliage import overrides
import forest_grass
import forest_canopy
from project import catalog, locate_placements, PlacementError, validate
from textured_preview import material_texture, texture
from wales_ground import TEXTURES

# An albedo approximation for WebGL. ACR supplies the full virtual soil material.
GREECE_TEXTURE = '/Game/Environments/GreeceShared/GravelTextures/T_GreeceGravel1_C'


def packet(info, *arrays):
    """Length-prefixed UTF-8 header, padded to align the typed array views."""
    header = json.dumps(info, separators=(',', ':'), allow_nan=False).encode()
    header += b' ' * (-len(header) % 4)
    return b''.join((struct.pack('<I', len(header)), header, *(a.tobytes() for a in arrays)))


def section_material(path, material, greece, forest=False):
    choice = overrides(greece, forest).get(path)
    return choice[1] if choice and material == choice[0] else material


@lru_cache(32)
def model(path, greece, forest=False, *, pavement=False):
    asset = catalog()[path]
    if asset['group'] == 'Terrain':
        raise ValueError('Use ground colour for a terrain material.')
    m = display_model(path)
    vertices = np.column_stack((m['vertices'] / 100., m['normals'], m['uv'][:, 0])).astype('<f4')
    parts = [dict(material=section_material(path, p['material'], greece, forest), count=int(p['faces'].size))
             for p in m['sections']]
    if forest:
        for part in parts:
            source = part['material']
            if path in forest_canopy.SLOTS and source in forest_canopy.TUNING:
                part['foliageGain'] = forest_canopy.preview_gain(source)
            elif path in overrides(greece, forest) and source in forest_grass.TUNING:
                part['foliageGain'] = forest_grass.preview_gain(source, pavement=pavement)
    from landmark_assets import LIFT
    info = dict(vertices=len(vertices), parts=parts, quarterTurn=path in X_AXIS_FENCES,
                contact=path in SUPPORTED_MESHES, slope=path in SLOPE_ALIGNED_MESHES, sitePose=path in LIFT)
    return packet(info, vertices, np.concatenate([p['faces'] for p in m['sections']]).astype('<u4'))


@lru_cache(32)
def _png(path, direct, *, cutout=False):
    pixels = texture(path) if direct else material_texture(path)
    if path.startswith('/Game/Data/Crowd/CrowdMeshes/') and path.endswith('_Generated'):
        pixels = pixels[:pixels.shape[0] // 2, :pixels.shape[1] // 2]
    image = Image.fromarray(pixels)
    if (direct and not cutout) or image.getchannel('A').getextrema() == (255, 255):
        image = image.convert('RGB')
    stream = io.BytesIO()
    image.save(stream, 'PNG', compress_level=1)
    return stream.getvalue()


def colour(path, slot, greece, forest=False):
    # Never accept arbitrary archive paths from the view. Resolve each material
    # through the same catalog and section index used to build the draw list.
    if forest and path == 'road':
        from ground_masks import FOREST_ROAD
        return _png(FOREST_ROAD, False)
    if forest and path == 'verge':
        return _png(TEXTURES[2][0], True)
    if path == 'road':
        from new_stage_cook import PALETTE
        try:
            return _png(PALETTE['road'], False)
        except ValueError:
            return _png(GREECE_TEXTURE, True)
    if path == 'verge':
        return _png(GREECE_TEXTURE if greece else TEXTURES[1][0], True)
    if catalog()[path]['group'] == 'Terrain':
        return _png(path, False)
    sections = display_model(path)['sections']
    if not 0 <= slot < len(sections):
        raise ValueError('Unknown material section.')
    if not sections[slot]['material']:
        raise ValueError('This preview section has geometry only.')
    material = section_material(path, sections[slot]['material'], greece, forest)
    if forest:
        from munster_forest import ATLAS
        if path in ATLAS:
            return _png(ATLAS[path], True, cutout=True)
    if forest and material == forest_canopy.SHRUB:
        return _png('/Game/Foliage/GroundCover/Willow/T_Willow4_A', True, cutout=True)
    if forest and material == forest_grass.RIBWORT:
        # This material uses an _A colour/opacity atlas instead of the
        # conventional _B suffix. Keep its cutout for both near and far views.
        return _png('/Game/Foliage/GroundCover/Ribwort/T_Ribwort_A', True, cutout=True)
    return _png(material, False)


def road_frame(t, xy):
    """Interpolate route station and signed lateral distance on adjacent segments."""
    nearest = t.index.query(xy)[1]
    segments = np.column_stack((np.maximum(0, nearest - 1), np.minimum(nearest, len(t.points) - 2)))
    start = t.points[segments, :2]
    delta = t.points[segments + 1, :2] - start
    length2 = np.maximum(1e-12, np.sum(delta * delta, axis=2))
    u = np.clip(np.sum((xy[:, None, :] - start) * delta, axis=2) / length2, 0, 1)
    gap = xy[:, None, :] - start - u[:, :, None] * delta
    best = np.arange(len(xy)), np.argmin(np.sum(gap * gap, axis=2), axis=1)
    i, f = segments[best], u[best]
    tangent = delta[best] / np.sqrt(length2[best])[:, None]
    right = np.sum(gap[best] * tangent[:, ::-1] * [-1, 1], axis=1)
    stations = np.r_[0., np.cumsum(np.linalg.norm(np.diff(t.points[:, :2], axis=0), axis=1))]
    station = stations[i] + f * (stations[i + 1] - stations[i])
    half = (t.width[i] + f * (t.width[i + 1] - t.width[i])) * .5
    return np.column_stack((right, station, np.abs(right) - half)).astype('<f4')


def sketch_frames(t, joined=False):
    """Use the same station, lane edge and texture limit as the cooker."""
    from continuous_ground import gravel_room, sketch_clearance
    n = len(t.points)
    station = np.r_[0., np.cumsum(np.linalg.norm(np.diff(t.points[:, :2], axis=0), axis=1))]
    lane = np.asarray(t.road['driving_mesh']['vertices']).reshape(n, 7, 3)
    for name, mesh in t.road['terrain'].items():
        side, edge = (-1, 0) if name.startswith('left-') else (1, -1)
        verge = t.road['terrain'][name.split('-')[0]+'-verge']
        rim = np.asarray(verge['vertices']).reshape(n, 6, 3)[:, edge]
        origin = lane[:, edge, :2]
        vertices = np.asarray(mesh['vertices'])
        xy = vertices.reshape(n, -1, 3)[:, :, :2]
        d = np.linalg.norm(xy-origin[:, None], axis=2)
        if joined:
            clearance = sketch_clearance(t.road, vertices).reshape(n, -1)
            outside = clearance[:, edge] if name.endswith('-verge') else sketch_clearance(t.road, rim)
        else:
            clearance = d
            outside = np.linalg.norm(rim[:, :2]-origin, axis=1)
        room = gravel_room(t.station, origin, outside)
        yield np.stack((side*(d+t.width[:, None]/2), np.broadcast_to(station[:, None], d.shape),
                        clearance, np.broadcast_to(room[:, None], d.shape)), axis=2).astype('<f4')


@lru_cache(2)
def surface(t, joined=False):
    road = t.road['driving_mesh']
    v = np.asarray(road['vertices'], dtype='<f4')
    f = np.asarray(road['triangles'], dtype='<u4')
    n, = struct.unpack_from('<I', t.geometry)
    ground = np.frombuffer(t.geometry, '<f4', 3*n, 8).reshape(-1, 3)
    sketch = (getattr(t, 'info', {}).get('source', {}).get('kind') == 'contour-sketch/1' and
              set(t.road['terrain']) == {'left-verge','right-verge','left-shoulder','right-shoulder'})
    frames = (list(sketch_frames(t, joined)) if sketch else
              [road_frame(t, ground[i:i+32768, :2]) for i in range(0, n, 32768)])
    # Match the non-uniform wheel columns of procmesh.write_section's first
    # road UV channel, including the actual width through camber changes.
    rows = np.asarray(road['vertices']).reshape(-1, t.road['driving_columns'], 3)
    mid = rows[:, rows.shape[1] // 2, :2]
    along = np.r_[0., np.cumsum(np.linalg.norm(np.diff(mid, axis=0), axis=1))]
    distance = np.linalg.norm(rows[:, :, :2] - rows[:, :1, :2], axis=2)
    across = (distance / distance[:, -1:] - .5) * np.linalg.norm(rows[:, -1] - rows[:, 0], axis=1)[:, None]
    frame = np.stack((across, np.broadcast_to(along[:, None], across.shape), np.zeros_like(across)), axis=2)
    info = dict(vertices=len(v), indices=f.size, ground=n)
    if sketch:
        info['sketch_room'] = True
        # The road, shoulder and verge have separate copies of each seam.
        # Use the same normals there and on the outer landscape.
        frames.append(_bank_normals(t, None).astype('<f4'))
        info['shared_normals'] = True
    return packet(info, v, f, frame.astype('<f4'), *frames)


@lru_cache(1)
def landscape(t, elatia=False):
    from dune_surround import prepare_terrain
    return prepare_terrain(t, elatia=True, ranges=True) if elatia else prepare_terrain(t)


def _bank_normals(t, rim):
    """Reproduce the native area-weighted normals before continuing the dune grade."""
    from scipy.spatial import cKDTree
    from continuous_ground import shared_normals

    def section(mesh):
        xyz = np.asarray(mesh['vertices'], float) * 100.
        faces = np.asarray(mesh['triangles'], int)
        a, b, c = xyz[faces.T]
        areas = np.cross(b-a, c-a)
        normal = np.zeros_like(xyz)
        for col in faces.T:
            np.add.at(normal, col, areas)
        normal /= np.maximum(1.e-12, np.linalg.norm(normal, axis=1))[:, None]
        return dict(position=xyz, normal=normal)

    lane = section(t.road['driving_mesh'])
    banks = [section(m) for m in t.road['terrain'].values()]
    ground = {k: np.vstack([bank[k] for bank in banks]) for k in lane}
    normals, _ = shared_normals(lane, ground)
    if rim is None:
        return np.vstack((lane['normal'], normals))
    points = np.vstack((lane['position'], ground['position']))
    error, indices = cKDTree(points).query(rim*100.)
    if error.max() > .002:
        raise ValueError('The visual ground no longer meets the measured dune rim.')
    return np.vstack((lane['normal'], normals))[indices]


@lru_cache(2)
def forest_landscape(t, pavement=False):
    from dune_surround import prepare_terrain
    # The draft selects the surface independently of the underlying survey.
    # Do not mutate the shared track while preparing a different style.
    styled = copy(t)
    styled.road = {**t.road, 'surface': 'asphalt' if pavement else 'fine_gravel'}
    return prepare_terrain(styled, forest=True, rim_normals=lambda rim: _bank_normals(styled, rim))(0)


@lru_cache(1)
def forest_preview(t):
    """Fit the same spruce stands to the same ridge mesh as a gravel build."""
    from dune_fade import fit_scene, wide_survey
    from forest_fill import outer_rows, REACH
    from horizon import _rim
    v, f, _, _ = forest_landscape(t)
    rows, scene, _ = fit_scene(t, (v, f, *_rim(t.road)), outer_rows(t), lambda _: None,
                               width=REACH, fill_apron=wide_survey(t))
    if not rows:
        return []
    return [dict(placement=row, position=p['position'], axes=p['axes'])
            for row, p in zip(rows, scene['instances'], strict=True)]


def _ridge_shapes(terrain, sites):
    """Show the fitted ridge silhouettes in Driver's untextured terrain pass."""
    from assets import native_mesh

    vertices, faces, normals = ([a] for a in terrain)
    start = len(vertices[0])
    for site in sites:
        mesh = native_mesh(site['mesh'])
        stretch = np.array([1., 1., site.get('height_scale', 1.)])
        xyz = mesh['vertices'] * (site['scale']/100.) * stretch
        vertices.append(xyz @ site['axes'] + site['position'])
        normal = (mesh['normals']/stretch) @ site['axes']
        normals.append(normal/np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1.e-8))
        # A single native mesh can use 16-bit indices. The whole range cannot.
        faces.extend(s['faces'].astype(np.uint32)+start for s in mesh['sections'])
        start += len(xyz)
    return np.vstack(vertices), np.vstack(faces), np.vstack(normals)


@lru_cache(1)
def surround(t, variation=0, imperial=False, forest=False, elatia=False, pavement=False):
    sites = []
    if forest:
        v, f, normal, _ = forest_landscape(t, pavement)
    elif imperial:
        from imperial_dunes import ensure_survey, terrain
        ensure_survey()
        v, f, normal, _ = terrain(t, preview=True, rim_normals=lambda rim: _bank_normals(t, rim))
    else:
        v, f, normal, report = landscape(t, elatia)(variation)
        if elatia:
            sites = report.get('mountain_sites', [])
    ground = v
    if sites:
        v, f, normal = _ridge_shapes((v, f, normal), sites)
    info = dict(vertices=len(v), indices=f.size)
    if sites:
        info['ridges'] = True
    data = [v.astype('<f4'), f.astype('<u4'), normal.astype('<f4')]
    if getattr(t, 'info', {}).get('source', {}).get('kind') == 'contour-sketch/1':
        from continuous_ground import sketch_clearance
        info['sketch_gravel'] = True
        distance = np.full(len(v), 1000., dtype='<f4')
        distance[:len(ground)] = sketch_clearance(t.road, ground)
        data.append(distance)
    return packet(info, *data)


def _habitat_file(t):
    from assets import preview_directory
    from greece_soft_fill import PROFILE_SHA256
    from imperial_dunes import SHA
    key = hashlib.sha256(json.dumps([t.hash, t.metadata['source'].get('simulation_derivation'),
                                     PROFILE_SHA256, SHA], sort_keys=True).encode())
    for name in ('habitat', 'greece_soft_fill', 'dune_fade', 'imperial_dunes', 'ground_contact',
                 'continuous_ground', 'ground_sampling', 'grass_alignment', 'horizon', 'driver_preview', 'project'):
        key.update(Path(__file__).with_name(name+'.py').read_bytes())
    return preview_directory()/('apron-'+key.hexdigest()+'.bin')


@lru_cache(1)
def habitat_preview(t):
    """Cache display transforms only. The native cook always rechecks the actual surface."""
    file = _habitat_file(t)
    try:
        raw = file.read_bytes()
        if hashlib.sha256(raw[32:]).digest() == raw[:32]:
            return json.loads(raw[32:])
    except (OSError, ValueError):
        pass
    rows = _fit_habitat(t)
    try:
        payload = json.dumps(rows, separators=(',', ':'), allow_nan=False).encode()
        file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=file.parent) as folder:
            tmp = Path(folder)/'poses'
            tmp.write_bytes(hashlib.sha256(payload).digest()+payload)
            tmp.replace(file)
    except OSError:
        pass
    return rows


def _fit_habitat(t):
    """Fit the read-only apron to the same full resolution triangles as the cook."""
    from dune_fade import fit_scene, habitat_rows
    from imperial_dunes import ensure_survey, survey_rim, terrain
    ensure_survey()
    vertices, faces, _, _ = terrain(t, rim_normals=lambda rim: _bank_normals(t, rim))
    rows, scene, _ = fit_scene(t, (vertices, faces, *survey_rim(t.road)),
                               habitat_rows(t, lambda _: None), lambda _: None)
    if not rows:
        return []
    return [dict(placement=row, position=p['position'], axes=p['axes'])
            for row, p in zip(rows, scene['instances'], strict=True)]


def poses(doc):
    """Refine a small visible batch with the same transforms as a full LiDAR cook."""
    if not isinstance(doc, dict) or not 0 < len(doc.get('added', [])) <= 512:
        raise ValueError('Expected up to 512 placements.')
    t = validate(doc)
    rows = doc['added']
    scene = dict(assets={}, instances=[])
    result = []
    for p, location in zip(rows, locate_placements(t.key, rows), strict=True):
        if isinstance(location, PlacementError):
            result.append(dict(error=location.issue['reason']))
            continue
        _, _, clear, z, axes = location
        if axes is None:
            raise ValueError('Only scenery needs a placement transform.')
        path = p['asset']
        scene['assets'][path] = dict(path=path)
        plant = dict(mesh=path, position=[p['x'], p['y'], z], axes=axes,
                     scale=p['scale'], road_clearance_m=clear)
        scene['instances'].append(plant)
        result.append(plant)
    apply_ground_contact(scene, t)
    return [p if 'error' in p else [p['position'][2], *np.asarray(p['axes']).ravel().tolist()]
            for p in result]


def power(doc):
    """Return wire sections in the exact survey pose, with local issues for edited sites."""
    import power_lines as lines
    from landmark_sites import road_index
    rows = doc.get('added') if isinstance(doc, dict) else None
    if (not isinstance(rows, list) or not 1 <= len(rows) <= 512
            or any(not isinstance(r, dict) or not lines.split_id(r.get('id'))
                   or r.get('asset') not in lines.POLES for r in rows)):
        raise ValueError('Expected up to 512 saved power-line supports.')
    t = validate(doc)
    if not t.info.get('new_stage'):
        raise ValueError('Use a surveyed LiDAR road for power lines.')
    road, edge = road_index(t)
    lane = lines.lane_surface(t)
    poses = dict(zip((p['id'] for p in rows), locate_placements(t.key, rows), strict=True))
    arrays, sections, issues = [], [], []
    for _, group in lines.connected(rows):
        run = []
        try:
            for p in group:
                location = poses[p['id']]
                if isinstance(location, PlacementError):
                    raise location
                s, _, _, z, axes = location
                run.append(dict(p, position=[p['x'],p['y'],z], axes=axes, station_m=s))
            spans, _ = lines.checked_run(run, t, road, edge, doc.get('road_texture_width_m') or 0., lane)
            for a, b, wire in zip(run[:-1],run[1:],spans,strict=True):
                xyz, indices, normals, _, uv = lines.section_geometry([wire])
                data = np.column_stack((xyz,normals,uv[:,0]))
                arrays.extend((data.astype('<f4'), indices.astype('<u4')))
                sections.append(dict(a=a['position'][:2], b=b['position'][:2], ids=[a['id'], b['id']],
                                     vertices=len(data), count=int(indices.size)))
        except (ValueError, KeyError) as exc:
            where = f" near {run[0]['station_m']/1000:.2f} km" if run else ''
            issues.append(f'Power line{where} · {exc}')
    return packet(dict(sections=sections,issues=issues), *arrays)


def request(method, path, query, body, get_track):
    if method=='POST' and path=='habitat':
        from landmark_assets import HARD, generated
        from landmarks import clear_apron
        forest = query.get('forest') == ['1']
        if not isinstance(body, list) or any(not isinstance(p, dict) or
                not isinstance(p.get('asset'), str) or (not forest and (not generated(p) or p['asset'] not in HARD))
                for p in body):
            raise ValueError('Expected saved placements for the landscape edge.')
        t = get_track(query['key'][0])
        if not t.info.get('new_stage') or t.revision!=query['revision'][0]:
            raise ValueError('Reopen the LiDAR route to refresh the survey.')
        validate(dict(format='elatia-painter/1',stage=t.key,revision=t.revision,added=body,removed=[]))
        cached = forest_preview(t) if forest else habitat_preview(t)
        retained = [r['placement'] for r in cached]
        if forest:
            from dune_fade import wide_survey, _clear_paint
            if wide_survey(t):
                retained = _clear_paint(t, body, retained, measured_only=True)
        retained = clear_apron(body, retained)
        ids = {p['id'] for p in retained}
        return [r for r in cached if r['placement']['id'] in ids]
    if method == 'POST' and path == 'power':
        return 'application/octet-stream', power(body)
    if method == 'POST' and path == 'poses':
        return poses(body)
    if method != 'GET':
        raise ValueError('Unknown preview request.')
    greece = query.get('greece') == ['1']
    if path in ('surface', 'surround', 'habitat'):
        t = get_track(query['key'][0])
        if not t.info.get('new_stage') or t.revision != query['revision'][0]:
            raise ValueError('Reopen the LiDAR route to refresh the survey.')
        if path == 'habitat':
            return forest_preview(t) if query.get('forest') == ['1'] else habitat_preview(t)
        return 'application/octet-stream', (surface(t, greece) if path == 'surface' else surround(
            t, int(query.get('variation', ['0'])[0]), query.get('imperial') == ['1'], query.get('forest') == ['1'],
            query.get('elatia') == ['1'], query.get('pavement') == ['1']))
    asset = query['asset'][0]
    if path == 'model':
        return 'application/octet-stream', model(
            asset, greece, query.get('forest') == ['1'], pavement=query.get('pavement') == ['1'])
    if path == 'colour':
        return 'image/png', colour(asset, int(query.get('slot', ['0'])[0]), greece, query.get('forest') == ['1'])
    raise ValueError('Unknown preview request.')
