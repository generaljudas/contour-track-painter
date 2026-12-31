"""Seat visual-only Greece scenery on the generated hills in local metres."""
from functools import lru_cache
import math

import numpy as np
from scipy.spatial import cKDTree


@lru_cache(8)
def _outline(path, step=.16):
    """Measure the open edges of an installed mesh, welding UV splits first."""
    from assets import native_mesh
    mesh = native_mesh(path)
    vertices = mesh['vertices']/100.
    unique, inverse = np.unique(vertices.round(3), axis=0, return_inverse=True)
    faces = inverse.ravel()[np.vstack([s['faces'] for s in mesh['sections']])]
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2))
    pairs, counts = np.unique(edges, axis=0, return_counts=True)
    endpoints = unique[pairs[counts == 1]]
    if not len(endpoints):
        raise ValueError('Unexpected closed Greece terrain asset.')
    left, right = endpoints.transpose(1, 0, 2)
    parts = np.maximum(1, np.ceil(np.linalg.norm(right-left, axis=1)/step).astype(int))
    samples = np.vstack([left[parts > i]+((right-left)/parts[:, None])[parts > i]*i
                         for i in range(parts.max())])
    return (vertices.max(axis=0)+vertices.min(axis=0))/2., samples


# The distant Elatia terrain uses a colour and a normal atlas. Reference
# that installed material once, without baking an image or a donor landscape.
VALLEY = '/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaExtraBGTown'


def valley_faces(points, faces, road_xy):
    """Select whole triangles past the foothills. The two sides share vertices."""
    distance = cKDTree(road_xy).query(points[:, :2])[0]
    # A distant valley is most visible between hills. Keep the boundary in
    # the overlap with the last strips of shrub silhouettes on the slopes.
    far = (distance[faces] >= 960.).all(axis=1)
    centre = (points[:, :2].min(axis=0)+points[:, :2].max(axis=0))*.5
    # The original local axes sample east along +Y and north along -X.
    # Preserve its measured scale on short stages and fit long roads into
    # one projection. Do not repeat the villages across the skyline.
    extent = np.maximum([15650., 16600.], np.ptp(points[:, :2], axis=0)[::-1]/.95)
    uv = .5+(points[:, [1, 0]]-centre[::-1])*[1., -1.]/extent
    return far, uv


def add_valley(pk, points, world, faces, normals, rotation, track, report):
    from cook import component
    from dune_surround import append_section
    from goldhill_bend_native import with_dependencies
    from native import add_materials
    from procmesh import write_section
    from project import game
    from stagegen.extract.zen import Package

    far, uv = valley_faces(points, faces, track.points[:, :2])
    if not far.any() or far.all():
        raise ValueError('Expected both a local surround and a distant valley.')
    fs = game()
    if fs.build != '26756580':
        raise ValueError('Unsupported Elatia background material.')
    extended, added = add_materials(pk, fs, [VALLEY])
    ref = added[VALLEY]
    extended = with_dependencies(extended, {component(pk, True)[0]: [ref]})
    ids, index = np.unique(faces[far], return_inverse=True)
    triangles = index.reshape(-1, 3)
    xyz = world[ids]
    section = write_section(xyz, triangles, source_uv=np.stack([uv[ids], uv[ids]], axis=1),
                            source_normals=normals[ids] @ rotation,
                            source_tangents=np.broadcast_to(rotation[1], xyz.shape),
                            source_colors=np.full(len(xyz), 0xffffffff, dtype=np.uint32))
    cooked = Package(append_section(extended, section, xyz, triangles, VALLEY, ref))
    report.update(valley_material=VALLEY, valley_triangles=int(far.sum()), valley_minimum_m=960.)
    near, index = np.unique(faces[~far], return_inverse=True)
    return cooked, world[near], index.reshape(-1, 3), normals[near]


TERRAIN = '/Game/Environments/GreeceS3Elatia/TerrainMaterial/'
DISTANT = TERRAIN+'ElatiaExtraBG/SM_ElatiaExtraBG'
FOOTHILL = TERRAIN+'SM_BGSet6_new'


def _yaw(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, s, 0.], [-s, c, 0.], [0., 0., 1.]])


def distant_sites(rim, variation):
    """Reference a low-poly mountain range beyond the rolling foothills.

    Keep tile 11 on the end of 12. Its descending ridge closes the vertical
    cut that can be visible from a valley between two ranges. Use the same
    transform for all four outer tiles, then align the inner foothill.
    """
    rng = np.random.default_rng(79827+variation)
    centre = (rim[:, :2].min(axis=0)+rim[:, :2].max(axis=0))*.5
    radius = np.linalg.norm(rim[:, :2]-centre, axis=1).max()
    level = np.median(rim[:, 2])
    # Hold the closest corner outside a circle containing the whole survey.
    # The low side of each range sits below the intervening valley, so the
    # silhouette can appear in gaps without exposing a tile boundary.
    phase = rng.uniform(-math.pi, math.pi)
    for k in range(4):
        angle = phase+(k+rng.uniform(-.05, .05))*math.tau/4
        forward = np.array([math.cos(angle), math.sin(angle)])
        axes = _yaw(angle+math.pi*.75+rng.uniform(-.16, .16))
        scale = min(.91, rng.uniform(.50, .69)+radius/44000.)
        xy = centre+forward*(radius+rng.uniform(1100., 2700.))
        # Vary the relief and setback together so neighbouring silhouettes
        # occur at different elevations in the same wide view.
        relief = (1.32, 1.06, 1.25, 1.16)[k]
        pivot = np.r_[xy, level-rng.uniform(365., 505.)*scale*relief]
        for tile in ('03', '04', '12', '11'):
            yield dict(mesh=DISTANT+tile, position=pivot.tolist(),
                       axes=axes.tolist(), scale=scale, height_scale=1.2*relief)
        join = np.array([-7029.37830, -7121.90003, 854.00583*relief])
        yield dict(mesh=FOOTHILL, position=(pivot+join@axes*scale).tolist(),
                   axes=axes.tolist(), scale=scale, height_scale=relief)


def structures(sites, track, fit, start):
    """Reference the game's installed meshes. They add no collision or baked light."""
    from native_foliage import encode_structure
    prefix = 'acr/Content/Levels/'+track.level+'/_Generated_/'
    for i, site in enumerate(sites):
        far = site['mesh'].startswith((DISTANT, FOOTHILL))
        data, record = encode_structure(site, fit, track.level, start+i, site['mesh'],
                                        rock_material=site.get('material'), background=far)
        record.update(mesh=site['mesh'], stream_with_route=far, placement_ids=['desert-range-'+str(i)])
        yield record, (prefix+record['copy_id']+'.umap', data)

FACE = '/Game/Environments/GreeceS3Elatia/GeneratedSplits/SM_GreElaRockfaceATrack0907_Split_0'
STONE = '/Game/Props/GreeceProps/GreElaRockfaces/MI_GreElaRockfaceATrack0907'


# Mesh, matching installed material, scale range, separation in metres.
_LOU = '/Game/Environments/GreeceS4Loutraki/GeneratedSplits/SM_GreLou'
_LOU_MAT = '/Game/Props/GreeceProps/GreLouRockfaces/MI_GreLou'
WALLS = {
    FACE: (STONE, .49, .94, 34.),
    _LOU+'RockfaceATerrain0302_Split_0': (_LOU_MAT+'RockfaceATerrain0302', .20, .34, 90.),
    _LOU+'CliffATrack1215_Split_0': (_LOU_MAT+'CliffATrack1215', .11, .185, 97.),
    _LOU+'RockfaceBTrack1109_Split_0': (_LOU_MAT+'RockfaceBTrack1109', .88, 1.83, 19.),
}


def _support_slope(edge):
    """Find the lowest plane over the entire rim, evaluated at the centre.

    A mean plane leaves one corner sticking out. Burying that corner then
    hides most of the rock. Instead, start on the upper hull facet spanning
    the centre. The final check uses the actual terrain at every rim sample.
    """
    from scipy.spatial import ConvexHull

    planes = ConvexHull(edge).equations
    upper = planes[planes[:, 2] > 1.e-4]
    facet = upper[np.argmin(-upper[:, 3]/upper[:, 2])]
    return -facet[:2]/facet[2]


def _clear_dressing(xy, layout):
    # Cover the projected footprint with circumscribed circles, including
    # gaps between vertices. Test the same tape spans as a scenery edit.
    from dressing_layout import clears_dressing
    centres = np.unique(np.rint(xy), axis=0)
    props = np.column_stack((centres, np.full(len(centres), .82)))
    return clears_dressing(layout, props)


def wall_cells(records):
    return {row['copy_id']: row['mesh'] for row in records if row.get('mesh') in WALLS}


def settle_wall(path, ground, position, axes):
    """Lower a face only as far as needed on the final banked triangles.

    The imported origin can be metres away from the cut. A single height
    change at that origin can uncover an edge even on a gentle bend.
    """
    _, edge = _outline(path, .035)
    probes = edge@axes+position
    gaps = np.empty(len(probes))
    ground.offsets(probes, gaps=gaps)
    if not np.isfinite(gaps).all():
        raise ValueError('A fitted rock face extends beyond the painted terrain.')
    return min(0., -.075-gaps.max())


def _bank_frame(slope):
    normal = np.r_[-slope, 1.]
    normal /= np.linalg.norm(normal)
    uphill = np.r_[slope, slope@slope]
    uphill /= np.linalg.norm(uphill)
    return np.stack([np.cross(uphill, normal), uphill, normal])


def _fitted_axes(edge, basis, slope, scale, pivot, outward, ground):
    """Fit a bank plane over the footprint. A single triangle can face up a spur."""
    from ground_sampling import sample_heights

    trial = edge[::5]@(basis.T@_bank_frame(slope))*scale+pivot
    surface = sample_heights(ground, trial[:, :2])
    if not np.isfinite(surface).all():
        return None
    design = np.c_[trial[:, :2]-pivot[:2], np.ones(len(trial))]
    fit, _, rank, _ = np.linalg.lstsq(design, surface-pivot[2], rcond=None)
    grade = np.linalg.norm(fit[:2])
    if rank < 3 or not (.43 < grade < 1.72 and fit[:2]@outward > .89*grade):
        return None
    return basis.T@_bank_frame(fit[:2])


def rock_faces(track, mesh, placed, *, layout=None):
    """Only seat a continuous limestone face when the full perimeter can be buried."""
    from assets import native_mesh
    from greece_soft_fill import _RoadProfiles, PREFIX
    from ground_sampling import sample_heights
    from project import Ground

    road = _RoadProfiles(track, measure=False)
    extra = dict(vertices=mesh[0], triangles=mesh[1])
    ground = Ground(dict(track.road, terrain=dict(track.road['terrain'], background=extra)))
    manual = [[p['x'], p['y']] for p in placed if not p['id'].startswith(PREFIX)]
    protected = cKDTree(manual) if manual else None
    rng = np.random.default_rng(479822)
    station = np.repeat(np.arange(road.start+42., road.end-42., 5.), 6)
    if not len(station):
        return []
    rows, u = road._rows(station)
    side = np.tile([1., -1.], len(rows)//2)
    direction = road.right[rows]*side[:, None]
    width = np.interp(station, road.station, track.width)
    distance = (width/2+np.repeat(np.tile([5., 8., 12.], len(rows)//6), 2)
                + rng.uniform(-1., 1., len(rows)))
    xy = road.centres[rows]+u[:, None]*road.segment[rows]+distance[:, None]*direction
    slopes = np.empty_like(xy)
    z = sample_heights(ground, xy, gradients=slopes)
    grade = np.linalg.norm(slopes, axis=1)
    road_z = np.interp(station, road.station, track.points[:, 2])
    good = ((z > road_z+.84) & (grade > .49) & (grade < 1.82)
            & ((slopes*direction).sum(axis=1) > grade*.88))
    if not good.any():
        return []
    sites, centres = [], []
    # Long shelves need nearly planar cuts. Fit those first. The short profile
    # can follow a steeper grade change without a visible edge.
    for mesh_path, (material, low, high, spacing) in WALLS.items():
        midpoint, edge = _outline(mesh_path)
        local = native_mesh(mesh_path)['vertices']/100.-midpoint
        edge = edge-midpoint
        basis = _bank_frame(_support_slope(edge))
        small = spacing < 30.
        # Prefer sheltered sloping banks, including places above a rock toe.
        low_bank = z-road_z < (6.8 if small else 9.)
        rows = np.flatnonzero(good & low_bank & (grade > (.49 if small else .55)))
        weights = (np.minimum(grade[rows], 1.1)+rng.uniform(-.16, .16, len(rows))
                   -.075*(distance[rows]-7.)-.035*(z[rows]-road_z[rows]))
        for i in rows[np.argsort(-weights)]:
            if len(sites) >= math.ceil((road.end-road.start)/45.):
                break
            if any(np.linalg.norm(other-xy[i]) < (spacing if kind == mesh_path else 13.)
                   for other, kind in centres):
                continue
            if protected and protected.query(xy[i])[0] < (4. if small else 6.):
                continue
            scale = rng.uniform(low, high)
            pivot = np.r_[xy[i], z[i]]
            turn = _yaw(rng.uniform(-.21, .21))@basis
            axes = _fitted_axes(edge, turn, slopes[i], scale, pivot, direction[i], ground)
            if axes is None:
                continue
            border = edge@axes*scale+pivot
            gap = sample_heights(ground, border[:, :2])-border[:, 2]
            if not np.isfinite(gap).all() or gap.min() < -4.5:
                continue
            pivot[2] += gap.min()-(.082 if small else .12)
            shape = local@axes*scale+pivot
            exposed = shape[:, 2]-sample_heights(ground, shape[:, :2])
            if (not np.isfinite(exposed).all() or exposed.max() > 2.4
                    or np.mean(exposed > .04) < .14 or exposed.max() < .19):
                continue
            # Protect every arm, including the other side of a hairpin.
            all_xy = shape[:, :2]
            if protected and protected.query(all_xy)[0].min() < 1.6:
                continue
            if road._project(all_xy, sorted_candidates=True)[3].min() < 2.5:
                continue
            # Reserve the buried apron too. A later bank edit can change
            # which vertices are above the final surface, but never their XY.
            if layout and not _clear_dressing(all_xy, layout):
                continue
            # Bury the smooth skirt below the stone tips on a broad scree
            # patch. Retain at least the minimum usable fraction of the face.
            if mesh_path == FACE:
                pivot[2] -= np.clip(np.percentile(exposed, 86.)-.04, 0., .075)
            sites.append(dict(mesh=mesh_path, material=material,
                              position=(pivot-midpoint@axes*scale).tolist(),
                              axes=axes.tolist(), scale=scale, station_m=round(station[i], 2)))
            centres.append((xy[i], mesh_path))
    return sites
