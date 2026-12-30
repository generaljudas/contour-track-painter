"""Convert a measured corridor into road, shoulders and terrain in local metres."""
import hashlib

import numpy as np

from scene import FRAME, mesh, scatter


def strip(points):
    """Triangulate rows of cross-sections ordered from left to right."""
    rows, columns = points.shape[:2]
    i = (np.arange(rows - 1)[:, None] * columns + np.arange(columns - 1)).ravel()
    triangles = np.vstack((np.c_[i, i + columns, i + 1],
                           np.c_[i + 1, i + columns, i + columns + 1]))
    vertices = points.reshape(-1, 3)
    tri = vertices[triangles]
    twice_area = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 2]
    if np.any(twice_area <= 1e-7):
        raise ValueError('Folded corridor faces. Inspect the centreline or cross-section widths.')
    return mesh(vertices, triangles)


def available_verge(line, normals, side, outer):
    # Stop each verge inside the bisectors between adjacent bends. At a hairpin
    # a naive fixed-width offset can extend across the opposite carriageway.
    # A bisector is at least half the point separation away. Beyond this
    # radius even the 0.92 margin cannot narrow the verge.
    from scipy.spatial import cKDTree
    nearby = cKDTree(line)
    limits = []
    for xy, normal in zip(line, normals):
        delta = line[nearby.query_ball_point(xy, 2*outer/.92)] - xy
        forward = delta @ (side * normal)
        ahead = forward > 1e-5
        limits.append(min(outer, np.min(np.sum(delta[ahead] ** 2, axis=1) /
                                        (2 * forward[ahead]), initial=np.inf) * 0.92))
    return np.asarray(limits)


def ease_verge(stations, limit, half, outer):
    """Approach the inside clearance gradually. Never widen past a bisector."""
    # Work in ground metres. Sampling density varies at sketch handles. The
    # forward/backward passes spread a pinch in both directions, then round
    # the changes in slope. Keep at least the original shoulder where possible.
    # Reserve up to the kernel's mean displacement at a pinch. Taper
    # this allowance away on the approach to open ground.
    reserve = .55*80/56
    bound = limit - np.minimum(reserve, outer-limit)
    for order in (1, -1):
        edge = bound[::order]
        for i, step in enumerate(abs(np.diff(stations[::order]))):
            edge[i+1] = min(edge[i+1], edge[i] + .55*step)
    rounded = sum(w*np.interp(stations+d, stations, bound)
                  for d, w in zip(range(-4, 5), (1, 4, 7, 10, 12, 10, 7, 4, 1))) / 56
    return np.minimum(limit, np.maximum(half+1., rounded))


def projected_basis(direction):
    """Local forward and driver-right axes in projected east/north coordinates."""
    east, north = direction
    return np.array([direction, [north, -east]])


def build_scene(sample,*,decorate=True):
    centre = np.asarray(sample['center'], dtype=float)
    heights = np.asarray(sample['heights'], dtype=float)
    offsets = np.asarray(sample['offsets'], dtype=float)
    if (centre.ndim != 2 or centre.shape[1] != 3 or len(centre) < 5
            or heights.shape != (len(centre), len(offsets))
            or not all(np.isfinite(v).all() for v in (centre, heights, offsets))
            or not np.all(np.diff(offsets) > 0) or not offsets[0] < 0 < offsets[-1]):
        raise ValueError('Expected finite, ordered survey cross-sections in metres')
    widths = np.asarray(sample.get('widths', sample.get('width_m')), dtype=float)
    widths = np.broadcast_to(widths, (len(centre),))
    if not np.all((widths >= 2) & (widths <= 18)):
        raise ValueError('Unexpected road width in metres')
    half = widths / 2
    if np.max(half) + 0.25 >= min(-offsets[0], offsets[-1]):
        raise ValueError('Survey must extend beyond both road edges')
    # Align the first approach with the host's local X axis.
    origin = centre[0].copy()
    delta = centre - origin
    first = delta[1, :2]
    if np.linalg.norm(first) < 0.05:
        raise ValueError('Duplicate start sample')
    direction = first / np.linalg.norm(first)
    if sample.get('source', {}).get('sample_axes') == 'east-north':
        basis = projected_basis(direction)
        # Raster samplers measure positive offsets to the left. Local +Y is right.
        offsets, heights = -offsets[::-1], heights[:, ::-1]
    else:
        # Keep the original frame of prepared roads and unmarked legacy samples.
        basis = np.array([direction, [-direction[1], direction[0]]])
    xy = delta[:, :2] @ basis.T
    stations_xy = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    if np.any(np.diff(stations_xy) < 0.05):
        raise ValueError('Duplicate centreline samples')
    tangent = np.gradient(xy, axis=0)
    right = tangent[:, [1, 0]] * [-1, 1]
    right /= np.maximum(np.linalg.norm(right, axis=1, keepdims=True), 1e-8)

    def rows(distances):
        distances = np.asarray(distances)
        z = np.array([np.interp(d, offsets, h) for d, h in zip(distances, heights)]) - origin[2]
        return np.dstack((xy[:, None] + distances[..., None] * right[:, None], z))

    wheel = np.full_like(half,.85)
    lane_offsets = np.column_stack((-half,-(half+wheel)/2,-wheel,np.zeros_like(half),
                                    wheel,(half+wheel)/2,half))
    drive = rows(lane_offsets)
    line = drive[:, 3]
    if np.max(abs(line[:, 2] - delta[:, 2])) > 0.25:
        raise ValueError('Survey centre and measured road mesh differ by more than 0.25 m')
    road_mesh = strip(drive)
    terrain = {}
    sections = {}
    for side, label, outer in ((-1, 'left', -offsets[0]), (1, 'right', offsets[-1])):
        limit = available_verge(xy, right, side, outer)
        if np.any(limit <= half + .02):
            raise ValueError(f'The road folds across the {label} verge at station '
                             f'{stations_xy[np.argmin(limit - half)]:.1f} m')
        if sample.get('source', {}).get('kind') == 'contour-sketch/1':
            limit = ease_verge(stations_xy, limit, half, outer)
        shoulder = half + np.minimum(.9, (limit - half) * .45)
        for band, d in [('shoulder', np.stack((half, shoulder), axis=1)),
                        ('verge', np.linspace(shoulder, limit, 6).T)]:
            key = label + '-' + band
            sections[key] = rows(side * (d[:, ::-1] if side < 0 else d))
            terrain[key] = strip(sections[key])
    if sample.get('source',{}).get('terrain_grid'):
        from lidar_terrain import exterior
        profile = np.concatenate((sections['left-verge'][:,:-1], sections['left-shoulder'][:,:-1],
                                  drive, sections['right-shoulder'][:,1:],
                                  sections['right-verge'][:,1:]), axis=1)
        surrounding = exterior(sample['source']['terrain_grid'],profile,origin,basis)
        if surrounding:
            terrain['survey-verge'] = surrounding
    station = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    road = dict(version=1, frame=FRAME, centre=line.tolist(), station=station.tolist(),
                surface={'asphalt':'asphalt', 'gravel':'fine_gravel'}[sample['surface']],
                width=float(np.median(widths)), widths=widths.tolist(), road_right=right.tolist(),
                mesh=strip(drive[:, [0, -1]]), driving_mesh=road_mesh, driving_columns=drive.shape[1],
                terrain=terrain, survey_origin=origin.tolist(), survey_forward=direction.tolist())
    if station[-1]>=3041 and 'survey-verge' in terrain:
        from lidar_backdrop import backdrop
        background=backdrop(sample['source']['terrain_grid'],road,origin,basis)
        if background:
            road['visual_terrain']={'backdrop':background}
    return road, scatter(road, environment_for(sample)) if decorate else []


def environment_for(sample):
    seed = int.from_bytes(hashlib.sha256(sample['id'].encode()).digest()[:4], 'little')
    # Sparse near-road dressing on measured land only. Preserve open alpine
    # roads via a per-course setting, independent of the road/collision mesh.
    return dict(seed=seed, locked_sections=[], exclusions=[], overrides={},
                density=sample.get('density', {'canopy':.30, 'understory':.35, 'stone':.35}))
