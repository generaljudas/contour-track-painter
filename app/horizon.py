"""Locally build a closed, visual-only landscape from the owner's ACR terrain.

The survey, road, collision and gameplay remain byte-for-byte unchanged. A
constrained triangulation joins the measured outer rim to a coarse surround.
Only preset IDs are saved/shared; source meshes and textures stay in ACR.
"""
import math
from collections import Counter

import numpy as np
from scipy.spatial import Delaunay, cKDTree

PRESETS = {
    'wales_360': dict(label='Wales · rolling hills',
        asset='/Game/Environments/WalesS4HafrenSouth/Backgrounds/SM_S4HafrensSouthBG',
        material='/Game/Environments/WalesS4HafrenSouth/Backgrounds/M_HafrenSouthBGSatMapSimpleBG',
        height_m=180, wavelength_m=2800),
    'elatia_360': dict(label='Elatia · dry mountains',
        asset='/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountA',
        height_m=420, wavelength_m=3200),
    'loutraki_360': dict(label='Loutraki · rugged mountains',
        asset='/Game/Props/GreeceProps/GreLouMount/SM_GreeLouMountA',
        height_m=700, wavelength_m=4000),
}


def _inside(points, segments):
    """Even/odd membership in the closed survey rim, including holes."""
    result = np.zeros(len(points), dtype=bool)
    a, b = segments[:, 0], segments[:, 1]
    for start in range(0, len(points), 128):
        q = points[start:start+128]
        crosses = (a[None, :, 1] > q[:, None, 1]) != (b[None, :, 1] > q[:, None, 1])
        dy = b[:, 1]-a[:, 1]
        at = a[None, :, 0] + (q[:, None, 1]-a[None, :, 1]) * (b-a)[None, :, 0] / np.where(dy, dy, 1)[None, :]
        result[start:start+len(q)] = np.count_nonzero(crosses & (q[:, None, 0] < at), axis=1) % 2 == 1
    return result


def _rim(road):
    """Weld the road and physical verge seams; keep only their outside edges."""
    vertices, faces, offset = [], [], 0
    for mesh in [road['driving_mesh'], *road['terrain'].values()]:
        v, f = np.asarray(mesh['vertices'], float), np.asarray(mesh['triangles'], int)
        vertices.append(v); faces.append(f+offset); offset += len(v)
    xyz, triangles = np.vstack(vertices), np.vstack(faces)
    # Multiple bands share vertices. Welding in XY also ignores vertical skirts.
    xy, first, inverse = np.unique(np.round(xyz[:, :2], 5), axis=0, return_index=True, return_inverse=True)
    z = np.full(len(xy), -np.inf)
    np.maximum.at(z, inverse, xyz[:, 2])
    triangles = inverse[triangles]
    area = np.cross(xy[triangles[:, 1]]-xy[triangles[:, 0]], xy[triangles[:, 2]]-xy[triangles[:, 0]])
    triangles = np.unique(np.sort(triangles[np.abs(area) > 1e-7], axis=1), axis=0)
    edges, counts = np.unique(np.sort(np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]), axis=1), axis=0, return_counts=True)
    boundary = edges[counts == 1]
    if np.any(counts > 2) or not len(boundary) or any(n != 2 for n in Counter(boundary.ravel()).values()):
        raise ValueError('The survey needs a closed terrain boundary for a 360° background.')
    used, remap = np.unique(boundary, return_inverse=True)
    return np.column_stack([xy[used], z[used]]), remap.reshape(-1, 2)


def _triangulate(rim, edges, outer):
    """Recover every survey edge before discarding triangles inside the survey."""
    points = np.vstack([rim, outer])
    constraints = edges.copy()
    original_segments = rim[edges, :2]
    for _ in range(16):
        tess = Delaunay(points[:, :2])
        tris = tess.simplices
        present = set(map(tuple, np.sort(np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)))
        missing = [i for i, edge in enumerate(constraints) if tuple(sorted(edge)) not in present]
        if not missing:
            centres = points[tris, :2].mean(axis=1)
            return points, tris[~_inside(centres, original_segments)], constraints
        split = set(missing)
        new_constraints, added = [], []
        lookup = {tuple(np.round(p[:2], 8)): i for i, p in enumerate(points)}
        for i, (a, b) in enumerate(constraints):
            if i not in split:
                new_constraints.append((a, b)); continue
            midpoint = (points[a]+points[b])/2
            key = tuple(np.round(midpoint[:2], 8))
            index = lookup.get(key)
            if index is None:
                index = len(points)+len(added)
                lookup[key] = index
                added.append(midpoint)
            else:
                points[index, 2] = midpoint[2]
            new_constraints.extend([(a, index), (index, b)])
        if added: points = np.vstack([points, added])
        constraints = np.asarray(new_constraints)
    raise ValueError('Could not join the 360° background safely to this survey boundary.')


def geometry(road, preset, source):
    """Return a watertight coarse land surround and interpolated stock UVs."""
    config = PRESETS[preset]
    rim, edges = _rim(road)
    centre = (rim[:, :2].min(axis=0)+rim[:, :2].max(axis=0))/2
    radius = float(np.linalg.norm(rim[:, :2]-centre, axis=1).max()+6000)
    step = max(160., radius/45)
    axis = np.arange(-radius, radius+step/2, step)
    x, y = np.meshgrid(axis, axis)
    grid = np.column_stack([x.ravel(), y.ravel()])
    grid = grid[np.linalg.norm(grid, axis=1) < radius-step/2]+centre
    grid = grid[~_inside(grid, rim[edges, :2])]
    angles = np.arange(256)*2*math.pi/256
    circle = centre+radius*np.column_stack([np.cos(angles), np.sin(angles)])
    outer = np.vstack([grid, circle])
    nearest = cKDTree(rim[:, :2])
    distance, index = nearest.query(outer)
    keep = distance > .01
    # The outer circle is thousands of metres away and always retained.
    grid = grid[keep[:len(grid)]]
    outer, distance, index = outer[keep], distance[keep], index[keep]
    # Reflect rather than wrap the source patch so opposite tile edges meet.
    source_xyz = np.asarray(source['vertices'])/100
    xy, first = np.unique(source_xyz[:, :2], axis=0, return_index=True)
    sample = np.abs(((outer-centre)/config['wavelength_m']+.37) % 2-1)
    low, high = xy.min(axis=0), xy.max(axis=0)
    query = low+(high-low)*(.08+.84*sample)
    triangulation = Delaunay(xy)
    simplex = triangulation.find_simplex(query)
    safe = np.maximum(simplex, 0)
    bary = np.einsum('nij,nj->ni', triangulation.transform[safe, :2], query-triangulation.transform[safe, 2])
    bary = np.column_stack([bary, 1-bary.sum(axis=1)])
    ids = first[triangulation.simplices[safe]]
    outside = simplex < 0
    if outside.any():
        closest = cKDTree(xy).query(query[outside])[1]
        ids[outside] = first[closest, None]
        bary[outside] = [1, 0, 0]
    height = np.einsum('ni,ni->n', source_xyz[ids, 2], bary)
    height = (height-source_xyz[:, 2].min())/max(float(np.ptp(source_xyz[:, 2])), 1e-6)
    base = float(np.median(np.asarray(road['centre'])[:, 2]))-35
    blend = np.clip(distance/1100, 0, 1)
    blend = blend*blend*(3-2*blend)
    z = rim[index, 2]*(1-blend)+(base+height*config['height_m'])*blend
    outer3 = np.column_stack([outer, z])
    points, faces, constraints = _triangulate(rim, edges, outer3)
    # Recovered boundary midpoints get UVs from the nearest original source
    # sample. Full UV interpolation is retained across the coarse exterior.
    uv_outer = np.einsum('ni,nijk->njk', bary, np.asarray(source['uv'])[ids])
    uv = uv_outer[cKDTree(outer).query(points[:, :2])[1]]
    signed = np.cross(points[faces[:, 1], :2]-points[faces[:, 0], :2], points[faces[:, 2], :2]-points[faces[:, 0], :2])
    faces[signed < 0] = faces[signed < 0, ::-1]
    # Close the far silhouette below eye level. The top joins the same vertices.
    start = len(rim)+len(grid)
    upper = start+np.arange(len(circle))
    lower = np.column_stack([circle, np.full(len(circle), min(z.min(), rim[:, 2].min())-2000)])
    lower_ids = len(points)+np.arange(len(circle))
    skirt = np.vstack([np.column_stack([upper, lower_ids, np.roll(upper, -1)]),
                       np.column_stack([np.roll(upper, -1), lower_ids, np.roll(lower_ids, -1)])])
    points = np.vstack([points, lower]); uv = np.concatenate([uv, uv[upper]])
    faces = np.vstack([faces, skirt])
    edge_counts = Counter(map(tuple, np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)))
    expected = set(map(tuple, np.sort(constraints, axis=1))) | set(map(tuple, np.sort(np.column_stack([lower_ids, np.roll(lower_ids, -1)]), axis=1)))
    if {edge for edge, count in edge_counts.items() if count == 1} != expected or any(n > 2 for n in edge_counts.values()):
        raise ValueError('The 360° background contains a gap or overlapping boundary.')
    if not np.isfinite(points).all():
        raise ValueError('The 360° background contains invalid coordinates.')
    return points, faces, uv, dict(preset=preset, label=config['label'], source_asset=config['asset'],
        vertices=len(points), triangles=len(faces), coverage_degrees=360, radius_m=round(radius, 2),
        joined_survey_edges=len(constraints), open_survey_edges=0, collision=False,
        game_test='pending')


def apply(raw, track, value, progress):
    """Append non-colliding land to the always-loaded Forward visual component."""
    if not value or value.get('preset') not in PRESETS:
        return raw, None
    from assets import native_mesh
    from cook import component
    from native import add_materials, import_path
    from goldhill_bend_native import with_dependencies
    from procmesh import write_section
    from project import game
    from stagegen.extract.zen import Package
    from stagegen.build.zen_write import rewrite_package
    import struct

    config = PRESETS[value['preset']]
    progress('Building the '+config['label']+' 360° background from installed ACR assets.')
    source = native_mesh(config['asset'])
    points, faces, uv, report = geometry(track.road, value['preset'], source)
    rotation, origin = np.asarray(track.fit['rotation']), np.asarray(track.fit['origin_ue_m'])
    world = (points@rotation+origin)*100
    section = write_section(world, faces, source_uv=uv)
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    material = config.get('material', source['sections'][0]['material'])
    enriched, added = add_materials(pk, game(), [material])
    enriched = with_dependencies(enriched, {index:list(added.values())})
    lo = np.minimum(box[:3]-box[3:6], world.min(axis=0))
    hi = np.maximum(box[:3]+box[3:6], world.max(axis=0))
    centre, extent = (lo+hi)/2, (hi-lo)/2
    body = (head+struct.pack('<I', len(parts)+1)+b''.join(parts)+section+border+
            struct.pack('<7d', *centre, *extent, float(np.linalg.norm(extent)))+
            struct.pack('<I', len(refs)+1)+struct.pack('<'+'i'*(len(refs)+1), *refs, added[material])+tail)
    result = rewrite_package(enriched, {index:body})
    after = Package(result)
    _, _, check, _, _, actual_refs, _ = component(after, True)
    if check[:-1] != parts or check[-1] != section or import_path(after, actual_refs[-1]) != material:
        raise ValueError('Background readback changed the measured road or terrain.')
    for i, export in enumerate(pk.exports):
        if i != index and after.export_bytes(after.exports[i]) != pk.export_bytes(export):
            raise ValueError('Background changed a protected gameplay export.')
    report.update(material=material, existing_sections_unchanged=True, protected_gameplay_unchanged=True,
                  streaming='Forward top-level gameplay cell', added_bytes=len(result)-len(raw))
    return result, report
