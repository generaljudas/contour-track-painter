"""Build a visual-only wind-shaped dune surround from the surveyed rim."""
from collections import Counter
from hashlib import sha256
import math
import struct
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from horizon import _adjacency, _inside, _internal_seam, _normals, _rim, _triangulate

MATERIAL = 'MI_HafrenDuneSand'
RIM_BLEND_M = 1080.
NORMAL_BLEND_START_M = 650.
SAND_COLOR_BLEND_M = 350.
SKIRT_POINTS = 256
UV_INSET = .02
LATTICE_SEED = 20261212


def _smoothstep(t):
    t = np.clip(t, 0, 1)
    return t*t*(3-2*t)


def _dune_relief(xy):
    """Asymmetric wind-aligned ridges with bent, opening and closing crests."""
    east, north = xy.T
    x = .866025403784*east + .5*north
    y = -.5*east + .866025403784*north
    warped = (x + 177*np.sin(y/890 + .68*np.sin(x/2510))
              + 49*np.sin(y/347 - x/1510) + 93*np.sin((x+y)/1250))
    phase = 2*np.pi*warped/920 + .46*np.sin(x/1110 + y/630)
    crest = (.5 + .5*np.cos(phase + .40*np.sin(phase+.68))) ** 1.75
    strength = (.45 + .31*np.sin(y/743 + .51*np.cos(x/960))
                + .19*np.cos((x-.42*y)/1700) + .05*np.sin((x+y)/351))
    amplitude = 55 + 98*np.clip(strength, 0, 1)
    underlying = (44 + 24*np.sin((x+y)/1920)
                  + 17*np.cos(y/1420 - x/3060) + 12*np.sin(x/852 + y/1310))
    return underlying + amplitude*crest


def _coordinates(xy, centre, radius):
    return .5 + (xy-centre)*((.5-UV_INSET)/radius)


def _terrain(track):
    rim, edges = _rim(track.road)
    centre = (rim[:, :2].min(axis=0)+rim[:, :2].max(axis=0))/2
    radius = float(np.linalg.norm(rim[:, :2]-centre, axis=1).max()+6000)
    step = max(54., radius/151)
    axis = np.arange(-radius, radius+step/2, step)
    x, y = np.meshgrid(axis, axis)
    xy = np.column_stack((x.ravel(), y.ravel()))
    # A deterministic stagger breaks coherent diagonal lines in the triangulation.
    rng = np.random.default_rng(LATTICE_SEED)
    xy += rng.uniform(-step*.13, step*.13, xy.shape)
    xy = xy[np.linalg.norm(xy, axis=1) < radius-step/2]+centre
    xy = xy[~_inside(xy, rim[edges, :2])]
    tree = cKDTree(rim[:, :2])
    xy = xy[tree.query(xy)[0] > .01]
    angle = np.arange(SKIRT_POINTS) * (2*math.pi/SKIRT_POINTS)
    circle = centre + radius*np.column_stack((np.cos(angle), np.sin(angle)))
    exterior = np.vstack((xy, circle))
    neighbours, indices = tree.query(exterior, k=list(range(1, min(len(rim), 12)+1)))
    distance = neighbours[:, 0]
    weights = 1/np.maximum(neighbours, 1.)**3
    edge_height = (weights*rim[indices, 2]).sum(axis=1)/weights.sum(axis=1)
    # Keep the measured edge heights. Ease the surrounding fill down from the
    # survey, then fade into the actual dune field beyond the foreground.
    base = float(np.median(track.points[:, 2]))-62.
    blend = _smoothstep(distance/RIM_BLEND_M)
    heights = edge_height*(1-blend)+(base+_dune_relief(exterior-centre))*blend
    points, faces, constraints = _triangulate(rim, edges, np.column_stack((exterior, heights)))
    np.testing.assert_allclose(points[:len(rim)], rim, rtol=0, atol=1e-5)
    points[:len(rim)] = rim
    first_edge = points[faces[:, 1], :2]-points[faces[:, 0], :2]
    second_edge = points[faces[:, 2], :2]-points[faces[:, 0], :2]
    negative = first_edge[:, 0]*second_edge[:, 1]-first_edge[:, 1]*second_edge[:, 0] < 0
    faces[negative] = faces[negative, ::-1]

    upper = len(rim)+len(xy)+np.arange(SKIRT_POINTS)
    lower = len(points)+np.arange(SKIRT_POINTS)
    lower_z = min(heights.min(), rim[:, 2].min())-2000
    skirt = np.vstack((np.column_stack((upper, lower, np.roll(upper, -1))),
                       np.column_stack((np.roll(upper, -1), lower, np.roll(lower, -1)))))
    points = np.vstack((points, np.column_stack((circle, np.full(SKIRT_POINTS, lower_z)))))
    top = faces
    faces = np.vstack((top, skirt))
    counts = Counter(map(tuple, np.sort(np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1)))
    boundary = set(map(tuple, np.sort(constraints, axis=1)))
    skirt_boundary = set(map(tuple, np.sort(np.column_stack((lower, np.roll(lower, -1))), axis=1)))
    actual = {edge for edge, count in counts.items() if count == 1}
    internal = boundary-actual
    if (actual - (boundary | skirt_boundary) or not skirt_boundary.issubset(actual)
            or any(count > 2 for count in counts.values())
            or any(counts[edge] != 0 or not _internal_seam(track.road, points, edge)
                   for edge in internal)):
        raise ValueError('The dune landscape could not match the measured boundary.')

    # Mesh normals only cover the survey join. Different diagonal orientations
    # on the distant triangles share the analytic surface normals.
    adjacency, n = _adjacency(top, len(points))
    normals = _normals(points, top, adjacency, n)
    # Rim vertices used solely by a redundant internal edge can be unreferenced.
    normals[np.linalg.norm(normals, axis=1) < 1.e-8] = (0., 0., 1.)
    local_xy = points[:, :2]-centre
    step_m = .5
    dx = np.array([step_m, 0.])
    dy = np.array([0., step_m])
    gx = (_dune_relief(local_xy+dx)-_dune_relief(local_xy-dx))/(2*step_m)
    gy = (_dune_relief(local_xy+dy)-_dune_relief(local_xy-dy))/(2*step_m)
    analytic = np.column_stack((-gx, -gy, np.ones(len(points))))
    analytic /= np.linalg.norm(analytic, axis=1)[:, None]
    position_distance = tree.query(points[:, :2])[0]
    alpha = _smoothstep((position_distance-NORMAL_BLEND_START_M)/(RIM_BLEND_M-NORMAL_BLEND_START_M))
    normals = normals*(1-alpha[:, None])+analytic*alpha[:, None]
    normals[lower] = np.column_stack((np.cos(angle), np.sin(angle), np.zeros(SKIRT_POINTS)))
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    if not (np.isfinite(points).all() and np.isfinite(normals).all() and (normals[:lower[0], 2] > 0).all()):
        raise ValueError('Invalid dune surface normals.')
    uv = _coordinates(points[:, :2], centre, radius)
    if np.any((uv < UV_INSET-1.e-12) | (uv > 1-UV_INSET+1.e-12)):
        raise ValueError('The dune texture must be projected once inside its bounds.')
    report = {
        'vertices': len(points), 'triangles': len(faces), 'coverage_degrees': 360,
        'radius_m': round(radius, 2), 'grid_target_m': round(step, 2),
        'joined_survey_edges': len(boundary)-len(internal),
        'interior_seam_edges_ignored': len(internal), 'open_survey_edges': 0,
        'collision': False, 'analytical_normals_from_survey_edge_m': RIM_BLEND_M,
        'dune_relief_p95_minus_p05_m': round(float(np.ptp(np.percentile(_dune_relief(local_xy[position_distance > RIM_BLEND_M]), [5, 95]))), 2),
        'maximum_analytic_dune_slope_degrees': round(float(np.degrees(np.arctan(np.hypot(gx, gy))).max()), 2),
    }
    return points, faces, np.stack((uv, uv), axis=1), normals, radius, report


def _sand_images(radius, track):
    from goldhill_ground_native import SIZE
    from textured_preview import texture
    from wales_ground import GREECE_TEXTURE

    # A single map of broad intrinsic sand color, with no photo detail,
    # raster noise, baked directional lighting, or normal-based microstructure.
    side = 384
    metres = ((np.arange(side)+.5)/side-.5)*(radius/(.5-UV_INSET))
    x, y = np.meshgrid(metres, metres)
    variation = (.51*np.sin(x/1610 + y/2050)
                 + .31*np.cos(y/1010 - x/2110)
                 + .18*np.sin((x-y)/770 + .33*np.sin(y/1710)))
    base = np.array([204., 169., 121.])
    spreads = np.array([8., 8., 6.])
    color = base+variation[..., None]*spreads
    rim, _ = _rim(track.road)
    centre = (rim[:, :2].min(axis=0)+rim[:, :2].max(axis=0))/2
    query = np.column_stack((x.ravel(), y.ravel()))+centre
    distance = cKDTree(rim[:, :2]).query(query)[0].reshape(x.shape)
    blend = _smoothstep(distance/SAND_COLOR_BLEND_M)[..., None]
    # Use only the diffuse mean of the current verge texture at the boundary.
    # None of its spatial detail is copied into the sand.
    foreground = np.mean(texture(GREECE_TEXTURE)[..., :3], axis=(0, 1))
    color = np.uint8(np.rint(foreground*(1-blend)+color*blend))
    return {
        'BaseColor': Image.fromarray(color).resize((SIZE, SIZE), Image.Resampling.BILINEAR),
        'Normal': Image.new('RGB', (SIZE, SIZE), (128, 128, 255)),
        'Packed': Image.new('RGB', (SIZE, SIZE), (255, 242, 0)),
    }, foreground.tolist()


def apply(raw, track, value, progress, *, ground_material=None, ground_art=None):
    """Append one render-only sand landscape with independent material assets."""
    if ground_art is None:
        raise ValueError('The dune cook needs the native custom-material inventory.')
    from cook import component
    from goldhill_bend_native import with_dependencies
    from goldhill_ground_native import materials
    from native import add_materials, import_path
    from procmesh import read_component, write_section
    from project import game
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    progress('Building the wind-shaped 360-degree dune landscape.')
    points, faces, uv, local_normals, radius, report = _terrain(track)
    rotation = np.asarray(track.fit['rotation'])
    origin = np.asarray(track.fit['origin_ue_m'])
    world = (points@rotation+origin)*100
    section = write_section(world, faces, source_uv=uv, source_normals=local_normals@rotation,
                            source_tangents=np.broadcast_to(rotation[0], world.shape),
                            source_colors=np.full(len(points), 0xffffffff, dtype=np.uint32))
    progress('Cooking a dedicated matte sand material with a full mip chain.')
    stock = game()

    def art_path(name):
        return f'/Game/Stagegen/{track.level}/DuneSurround/{name}'

    images, foreground_color = _sand_images(radius, track)
    art = materials(stock, images, art_path, MATERIAL)
    if set(art) & set(ground_art):
        raise ValueError('Dune assets collided with the foreground materials.')
    material = art_path(MATERIAL)
    resolver = SimpleNamespace(read=lambda path: art[path][1] if path in art else stock.read(path))
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    enriched, added = add_materials(pk, resolver, [material])
    enriched = with_dependencies(enriched, {index: list(added.values())})
    lo = np.minimum(box[:3]-box[3:6], world.min(axis=0))
    hi = np.maximum(box[:3]+box[3:6], world.max(axis=0))
    centre, extent = (lo+hi)/2, (hi-lo)/2
    new_refs = [*refs, added[material]]
    body = (head+struct.pack('<I', len(parts)+1)+b''.join(parts)+section+border
            +struct.pack('<7d', *centre, *extent, float(np.linalg.norm(extent)))
            +struct.pack(f'<I{len(new_refs)}i', len(new_refs), *new_refs)+tail)
    result = rewrite_package(enriched, {index: body})
    after = Package(result)
    _, _, check, _, _, actual_refs, _ = component(after, True)
    if (check[:-1] != parts or check[-1] != section
            or [import_path(after, ref) for ref in actual_refs[:-1]] != [import_path(pk, ref) for ref in refs]
            or import_path(after, actual_refs[-1]) != material):
        raise ValueError('The dune package changed the protected foreground.')
    for i, export in enumerate(pk.exports):
        if i != index and after.export_bytes(after.exports[i]) != pk.export_bytes(export):
            raise ValueError('The dune landscape changed a protected gameplay export.')
    meshes, _ = read_component(after.export_bytes(after.exports[index]))
    np.testing.assert_array_equal(meshes[-1][0], world)
    np.testing.assert_array_equal(meshes[-1][1], faces[:, [0, 2, 1]])

    ground_art.update(art)
    report.update(
        preset=value['preset'], label='Wind-shaped sand dunes', game_test='pending',
        material=material, previous_foreground_material=ground_material,
        mapping='one untiled world projection; neutral normal map; no gravel pattern in dune material',
        sand_color_transition_m=SAND_COLOR_BLEND_M,
        sand_rim_diffuse_mean_rgb=foreground_color,
        smoothing='irregular mesh with analytic normals beyond the survey transition',
        streaming='Forward top-level gameplay cell', added_bytes=len(result)-len(raw),
        existing_sections_unchanged=True, protected_gameplay_unchanged=True,
        foreground_sections_sha256=[sha256(part).hexdigest() for part in parts],
        material_file_sha256={path: sha256(data).hexdigest() for path, (_, data) in art.items()},
    )
    return result, report
