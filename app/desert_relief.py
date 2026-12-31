"""Seat visual-only Greece scenery on the generated hills in local metres."""
from functools import lru_cache
import math

import numpy as np
from scipy.spatial import cKDTree


@lru_cache(12)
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
MOUNT = '/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountA'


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
        relief = 1.25*(1.32, 1.06, 1.25, 1.16)[k]
        pivot = np.r_[xy, level-rng.uniform(365., 505.)*scale*relief-71.]
        for tile in ('03', '04', '12', '11'):
            yield dict(mesh=DISTANT+tile, position=pivot.tolist(),
                       axes=axes.tolist(), scale=scale, height_scale=1.2*relief)
        join = np.array([-7029.37830, -7121.90003, 854.00583*relief])
        yield dict(mesh=FOOTHILL, position=(pivot+join@axes*scale).tolist(),
                   axes=axes.tolist(), scale=scale, height_scale=relief)


def screen_ends(track, sites, xy, z, distance):
    """Screen the open edge of the outer range, wherever the road can see it."""
    from habitat import smooth

    # The last high point on the open boundary of Elatia Extra BG03, in
    # metres in its own reference frame. Use the actual transform per site.
    active = np.flatnonzero(distance > 2750.)
    if not len(active):
        return
    plane = xy[active]
    ground = z[active]
    samples = np.linspace(0., track.station[-1], 1+math.ceil(track.station[-1]/190.))
    road = np.column_stack([np.interp(samples, track.station, v) for v in track.points.T])
    road[:, 2] += 8.
    floor = np.full(len(ground), -np.inf)
    for site in sites:
        if site['mesh'] != DISTANT+'03':
            continue
        target = np.array([37., -23309., 378.*site['height_scale']])
        target = np.asarray(site['position'])+(target@site['axes'])*site['scale']
        for eye in road:
            run = target[:2]-eye[:2]
            delta = plane-eye[:2]
            fraction = (delta@run)/max(run@run, 1.)
            gap = np.abs(delta[:, 0]*run[1]-delta[:, 1]*run[0])/max(np.linalg.norm(run), 1.)
            high = eye[2]+(target[2]-eye[2])*fraction+18.-(gap/74.)**2
            floor = np.maximum(floor, np.where((fraction > 0.) & (fraction < 1.), high, -np.inf))
    # The transition ends before the skirt, well beyond vegetation. Keep
    # distant valleys visible in directions where there is no open seam.
    lift = np.maximum(0., floor-ground)
    z[active] = ground+lift*smooth(lift/12.)*smooth((distance[active]-2750.)/1350.)


def structures(sites, track, fit, start):
    """Reference the game's installed meshes. They add no collision or baked light."""
    from native_foliage import encode_structure
    prefix = 'acr/Content/Levels/'+track.level+'/_Generated_/'
    for i, site in enumerate(sites):
        far = site['mesh'].startswith((DISTANT, FOOTHILL, MOUNT))
        data, record = encode_structure(site, fit, track.level, start+i, site['mesh'],
                                        rock_material=site.get('material'), background=far)
        record.update(mesh=site['mesh'], stream_with_route=far, placement_ids=['desert-range-'+str(i)])
        yield record, (prefix+record['copy_id']+'.umap', data)


FACE = '/Game/Environments/GreeceS3Elatia/GeneratedSplits/SM_GreElaRockfaceATrack0907_Split_0'
STONE = '/Game/Props/GreeceProps/GreElaRockfaces/MI_GreElaRockfaceATrack0907'


_LOU = '/Game/Environments/GreeceS4Loutraki/GeneratedSplits/SM_GreLou'
_LOU_MAT = '/Game/Props/GreeceProps/GreLouRockfaces/MI_GreLou'
LEDGE = _LOU+'RockfaceATrack1014_Split_0'
SPUR = _LOU+'RockfaceBTrack1109_Split_0'
OUTCROP = _LOU+'RockfaceATrack0913_Split_0'
# Keep superseded references readable during a bank or replay
# edit. The roadside fit below uses only cuts from beside a driving lane.
WALLS = {
    FACE: STONE,
    OUTCROP: _LOU_MAT+'RockfaceATrack0913',
    _LOU+'RockfaceBTrack0705_Split_0': _LOU_MAT+'RockfaceBTrack0705',
    LEDGE: _LOU_MAT+'RockfaceATrack1014',
    SPUR: _LOU_MAT+'RockfaceBTrack1109',
    _LOU+'RockfaceATerrain0302_Split_0': _LOU_MAT+'RockfaceATerrain0302',
    _LOU+'CliffATrack1215_Split_0': _LOU_MAT+'CliffATrack1215',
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


def _fitted_axes(edge, basis, slope, scale, pivot, outward, ground, *, tilt=1.):
    """Read the grade under the whole perimeter, then lean its back into the hill."""
    from ground_sampling import sample_heights

    xy = edge[::5]@(basis.T@_bank_frame(slope))[:, :2]*scale
    surface = sample_heights(ground, xy+pivot[:2])
    if not np.isfinite(surface).all():
        return None
    design = np.c_[xy, np.ones(len(xy))]
    fit, _, rank, _ = np.linalg.lstsq(design, surface, rcond=None)
    grade = np.linalg.norm(fit[:2])
    if rank < 3 or not (.19 < grade < 1.32 and fit[:2]@outward > .89*grade):
        return None
    return basis.T@_bank_frame(fit[:2]*tilt)


def _cuts(road, ground, gates, rng):
    """Find the foot of a climb. Skip high shelves and valleys across another turn."""
    from ground_sampling import sample_heights

    stations = np.repeat(np.arange(gates[0]+28., gates[-1]-28., 5.), 2)
    if not len(stations):
        return
    i, t = road._rows(stations)
    side = np.tile([1., -1.], len(i)//2)
    outward = road.right[i]*(1.-t[:, None])+road.right[i+1]*t[:, None]
    outward *= side[:, None]/np.maximum(np.linalg.norm(outward, axis=1, keepdims=True), 1.e-9)
    width = np.interp(stations, road.station, road.width)
    edge = road.centres[i]+t[:, None]*road.segment[i]+outward*width[:, None]*.5
    reference = np.interp(stations, road.station, road.track.points[:, 2])
    offsets = np.array([1.6, 3.5, 5.5, 8.5])
    probes = edge[:, None, :]+outward[:, None, :]*offsets[None, :, None]
    slopes = np.empty_like(probes)
    z = sample_heights(ground, probes.reshape(-1, 2), gradients=slopes.reshape(-1, 2))
    z = z.reshape(len(i), -1)-reference[:, None]
    grade = (z[:, -1]-z[:, 0])/(offsets[-1]-offsets[0])
    across = np.einsum('ijk,ik->ij', slopes, outward)
    good = ((grade > .205) & (grade < 1.33) & (z[:, 0] < .9) & (z[:, 0] > -.72)
            & (z[:, 2] > .58) & (z[:, 2] < 4.2) & (np.median(across[:, 1:], axis=1) > .16))
    score = np.minimum(.86, grade)*.45-.36*abs(grade-.53)+rng.uniform(-.16, .16, len(i))
    for j in np.argsort(-score):
        if good[j]:
            slope = np.median(slopes[j, 1:], axis=0)
            if slope@outward[j] > .15:
                yield stations[j], side[j], edge[j], outward[j], slope, grade[j]


def _fit_cut(ground, road, cut, rim, basis, scale, rng):
    """Anchor the low end, accounting for bends, before burying the rim."""
    from ground_sampling import sample_heights

    _, _, foot, direction, slope, _ = cut
    target = rng.uniform(.83, 1.25)
    turn = _yaw(rng.uniform(-.09, .09))@basis
    trial = rim@(turn.T@_bank_frame(slope))[:, :2]*scale
    pivot = foot+direction*(target-(trial@direction).min())
    axes = _fitted_axes(rim, turn, slope, scale, pivot, direction, ground,
                        tilt=rng.uniform(.77, .935))
    if axes is None:
        return None
    border = rim@axes*scale
    pivot = foot+direction*(target-(border[:, :2]@direction).min())
    # A straight tangent underestimates the necessary setback on a curve.
    distance = road._project(border[::8, :2]+pivot, sorted_candidates=True)[3]
    pivot += direction*np.clip(target-distance.min(), -.24, 2.2)
    gap = sample_heights(ground, border[:, :2]+pivot)-border[:, 2]
    if not np.isfinite(gap).all():
        return None
    return axes, np.r_[pivot, gap.min()-.11]


def _seat_cut(ground, road, cut, path, shape, protected, layout):
    """Hide the pale skirt. Test the nearest visible rocks against the lane."""
    from ground_sampling import sample_heights

    xy = shape[:, :2]
    above = shape[:, 2]-sample_heights(ground, xy)
    if not np.isfinite(above).all() or not .22 < above.max() < 1.9:
        return None
    if path == FACE:
        drop = np.clip(np.percentile(above, 81)-.02, .20*above.max(), .67*above.max())
    elif path == LEDGE:
        drop = np.clip(np.percentile(above, 72)-.046, .024*above.max(), .42*above.max())
    else:
        drop = np.clip(np.percentile(above, 66)-.04, 0., .4*above.max())
    exposed = above > drop+.035
    # The flanks of this broad cut can run far into the hill.
    minimum = .042 if path == OUTCROP else .125
    if np.mean(exposed) < minimum or above.max()-drop < .165:
        return None
    # Reserve even the buried skirt to protect manual scenery, tape and
    # neighbouring road arms when a future banking edit lowers the terrain.
    if protected and protected.query(xy)[0].min() < 1.6:
        return None
    if layout and not _clear_dressing(xy, layout):
        return None
    station, side = cut[:2]
    s, which, _, clearance = road._project(xy, sorted_candidates=True)
    if clearance.min() < .75 or np.any(abs(s-station) > 26.) or np.any(which != side):
        return None
    nearest = clearance[exposed].min()
    foot = exposed & (clearance < nearest+.88)
    level = np.interp(s[foot], road.station, road.track.points[:, 2])
    toe = np.median(shape[foot, 2]-drop-level)
    if nearest <= 3.1 and -.50 <= toe <= .94:
        return drop
    return None


def _spaced(centres, foot, station, path):
    """Avoid a row of repeats and preserve a gap across nearby arms."""
    for centre, margin, previous, s in centres:
        same = path == previous
        if abs(station-s) < (145. if same else 34.):
            return False
        gap = max(margin, 60. if same else 0.)
        if math.hypot(foot[0]-centre[0], foot[1]-centre[1]) < gap:
            return False
    return True


def _cut_basis(path, rim):
    # This asymmetric face has its raised rock near an end.
    # Use the supporting facet there instead of the one beneath the centre.
    if path == OUTCROP:
        slope = np.array([-.227, .520])
    else:
        slope = _support_slope(rim)
    return _bank_frame(slope)


def rock_faces(track, mesh, placed, *, gates, layout=None):
    """Use complete, non-colliding cuts or leave the natural bank uncovered."""
    from assets import native_mesh
    from greece_soft_fill import _RoadProfiles, PREFIX
    from project import Ground

    road = _RoadProfiles(track, measure=False)
    extra = dict(vertices=mesh[0], triangles=mesh[1])
    ground = Ground(dict(track.road, terrain=dict(track.road['terrain'], background=extra)))
    manual = [[p['x'], p['y']] for p in placed if not p['id'].startswith(PREFIX)]
    protected = cKDTree(manual) if manual else None
    rng = np.random.default_rng(127903)
    cuts = list(_cuts(road, ground, gates, rng))
    if not cuts:
        return []
    sites, centres = [], []
    limit = math.ceil((gates[-1]-gates[0])/40.)
    # Use the larger ledges first. Keep the short spur for narrow gaps.
    for path, low, high, spacing in (
            (LEDGE, .42, .76, 44.), (FACE, .50, .87, 40.),
            (OUTCROP, .52, .69, 48.), (SPUR, .77, 1.36, 16.)):
        midpoint, border = _outline(path)
        rim = border-midpoint
        basis = _cut_basis(path, rim)
        local = native_mesh(path)['vertices']/100.-midpoint
        for cut in cuts:
            if len(sites) >= limit:
                return sites
            station, _, foot, _, _, grade = cut
            if path == LEDGE and grade < .345:
                continue
            if not _spaced(centres, foot, station, path):
                continue
            if protected and protected.query(foot)[0] < 3.:
                continue
            scale = rng.uniform(low, high)
            placement = _fit_cut(ground, road, cut, rim, basis, scale, rng)
            if placement is None:
                continue
            axes, pivot = placement
            shape = local@axes*scale+pivot
            drop = _seat_cut(ground, road, cut, path, shape, protected, layout)
            if drop is None:
                continue
            pivot[2] -= drop
            sites.append(dict(mesh=path, material=WALLS[path],
                              position=(pivot-midpoint@axes*scale).tolist(),
                              axes=axes.tolist(), scale=scale, station_m=round(station, 2)))
            centres.append((foot, scale*spacing, path, station))
    return sites
