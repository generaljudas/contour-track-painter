"""Locally build a closed, visual-only landscape from the owner's ACR terrain.

The survey, road, collision and gameplay remain byte-for-byte unchanged. A
constrained triangulation joins the measured outer rim to a coarse surround.
Only preset IDs are saved/shared; source meshes and textures stay in ACR.
"""
import math
from collections import Counter

import numpy as np
from scipy.spatial import Delaunay, cKDTree
from scipy.sparse import coo_matrix

GREECE_PRESET = 'elatia_360'
_GREECE = dict(label='Greece · dry mountains',
    asset='/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountA',
    height_m=420, wavelength_m=3200)
# Older IDs remain readable as aliases, not separate landscape choices.
PRESETS = {GREECE_PRESET: _GREECE, 'wales_360': _GREECE, 'loutraki_360': _GREECE}


def _internal_seam(road, points, edge):
    """Accept a redundant short rim edge only if both sides have survey ground."""
    vertices, faces, offset = [], [], 0
    for mesh in [road['driving_mesh'], *road['terrain'].values()]:
        v, f = np.asarray(mesh['vertices'], float), np.asarray(mesh['triangles'], int)
        vertices.append(v); faces.append(f + offset); offset += len(v)
    v, f = np.vstack(vertices), np.vstack(faces)
    tri = v[f, :2]; a = tri[:, 0]; b = tri[:, 1] - a; c = tri[:, 2] - a
    det = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]; nonzero = np.abs(det) > 1e-10
    p = points[list(edge)]; tangent = p[1, :2] - p[0, :2]; length = np.linalg.norm(tangent)
    if not 1e-6 < length < 10: return False
    normal = np.array([-tangent[1], tangent[0]]) / length
    for q in np.linspace(.1, .9, 9):
        centre = (1-q)*p[0] + q*p[1]
        for side in (-1, 1):
            d = centre[:2] + side*.02*normal - a
            u = np.divide(d[:, 0]*c[:, 1]-d[:, 1]*c[:, 0], det, out=np.full(len(det), np.inf), where=nonzero)
            w = np.divide(b[:, 0]*d[:, 1]-b[:, 1]*d[:, 0], det, out=np.full(len(det), np.inf), where=nonzero)
            ids = np.flatnonzero((u >= -1e-8) & (w >= -1e-8) & (u+w <= 1+1e-8))
            if not len(ids): return False
            z = v[f[ids, 0], 2]*(1-u[ids]-w[ids])+v[f[ids, 1], 2]*u[ids]+v[f[ids, 2], 2]*w[ids]
            if np.min(np.abs(z-centre[2])) > .05: return False
    return True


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
    if preset not in PRESETS: raise ValueError('Unknown 360° background.')
    config = PRESETS[GREECE_PRESET]
    rim, edges = _rim(road)
    centre = (rim[:, :2].min(axis=0)+rim[:, :2].max(axis=0))/2
    radius = float(np.linalg.norm(rim[:, :2]-centre, axis=1).max()+6000)
    step = max(60., radius/135)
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
    actual = {edge for edge, count in edge_counts.items() if count == 1}
    missing = expected-actual
    constraint_set = set(map(tuple, np.sort(constraints, axis=1)))
    if (actual-expected or any(n > 2 for n in edge_counts.values()) or
            not missing.issubset(constraint_set) or
            any(edge_counts[edge] != 0 or not _internal_seam(road, points, edge) for edge in missing)):
        raise ValueError('The 360° background contains a gap or overlapping boundary.')
    if not np.isfinite(points).all():
        raise ValueError('The 360° background contains invalid coordinates.')
    return points, faces, uv, dict(preset=preset, label=config['label'], source_asset=config['asset'],
        vertices=len(points), triangles=len(faces), coverage_degrees=360, radius_m=round(radius, 2),
        joined_survey_edges=len(constraints)-len(missing), interior_seam_edges_ignored=len(missing), open_survey_edges=0, collision=False,
        game_test='pending')


def _adjacency(faces, count, *, exclude_skirt=False):
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    if exclude_skirt:
        edges = edges[(edges[:, 0] < count-256) & (edges[:, 1] < count-256)]
    rows, cols = np.r_[edges[:, 0], edges[:, 1]], np.r_[edges[:, 1], edges[:, 0]]
    adjacency = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(count, count)).tocsr()
    adjacency.data[:] = 1
    return adjacency, np.maximum(np.asarray(adjacency.sum(axis=1)).ravel(), 1)


def _normals(xyz, faces, adjacency, counts):
    tri = xyz[faces]; areas = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    normals = np.zeros_like(xyz)
    for column in faces.T: np.add.at(normals, column, areas)
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    for _ in range(3):
        normals = .5*normals + .5*(adjacency@normals)/counts[:, None]
        normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-12)[:, None]
    return normals


def _research_surface(points, faces, track):
    """Recreate the installed 60 m mesh, relief smoothing, normals and tangents."""
    rotation, origin = np.asarray(track.fit['rotation']), np.asarray(track.fit['origin_ue_m'])
    xyz = (points@rotation+origin)*100
    adjacency, counts = _adjacency(faces, len(xyz))
    initial = _normals(xyz, faces, adjacency, counts)
    tangents = np.tile([1., 0., 0.], (len(xyz), 1))
    tangents -= initial * np.sum(initial*tangents, axis=1)[:, None]
    short = np.linalg.norm(tangents, axis=1) < 1e-6
    tangents[short] = np.array([0., 1., 0.])-initial[short]*initial[short, 1, None]
    tangents /= np.maximum(np.linalg.norm(tangents, axis=1), 1e-12)[:, None]
    local = (xyz/100-origin) @ np.linalg.inv(rotation)
    distance = cKDTree(np.asarray(track.points[:, :2])).query(local[:, :2])[0]
    weight = np.clip((distance-120)/230, 0, 1); weight = weight*weight*(3-2*weight); weight[-256:] = 0
    adjacency, counts = _adjacency(faces, len(xyz), exclude_skirt=True)
    before = xyz[:, 2].copy(); z = before.copy()
    for _ in range(12): z += .3*weight*((adjacency@z)/counts-z)
    xyz[:, 2] = z
    normals = _normals(xyz, faces, adjacency, counts)
    return xyz, normals, tangents, float(np.percentile(np.abs(z-before)/100, 95))


def apply(raw, track, value, progress, *, ground_material=None, ground_art=None):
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

    config = PRESETS[GREECE_PRESET]
    progress('Building the '+config['label']+' 360° background from installed ACR assets.')
    source = native_mesh(config['asset'])
    points, faces, uv, report = geometry(track.road, value['preset'], source)
    xy = points[:, :2]/96.; uv = np.stack((xy, xy), axis=1)
    world, normals, tangents, relief_p95 = _research_surface(points, faces, track)
    colors = np.full(len(points), 0xffffffff, dtype=np.uint32)
    section = write_section(world, faces, source_uv=uv, source_normals=normals,
                            source_tangents=tangents, source_colors=colors)
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    material = ground_material or config.get('material', source['sections'][0]['material'])
    fs = game()
    if ground_art:
        from types import SimpleNamespace
        fs = SimpleNamespace(read=lambda path: ground_art[path][1] if path in ground_art else game().read(path))
    enriched, added = add_materials(pk, fs, [material])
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
    report.update(material=material, experimental_mapping='96 m repeating planar Greek gravel',
                  smoothing='60 m target grid; 12 relief and 3 normal smoothing passes', relief_change_p95_m=relief_p95,
                  existing_sections_unchanged=True, protected_gameplay_unchanged=True,
                  streaming='Forward top-level gameplay cell', added_bytes=len(result)-len(raw))
    return result, report
