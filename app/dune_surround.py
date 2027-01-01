"""Build a visual-only wind-shaped dune surround from the surveyed rim."""
from collections import Counter
from hashlib import sha256
import math
import struct

import numpy as np
from scipy.spatial import cKDTree

import forest_relief
from horizon import _adjacency, _inside, _internal_seam, _normals, _rim, _triangulate

RIM_BLEND_M = 1080.
NORMAL_BLEND_START_M = 650.
# Leave a further 20 m beyond the 345 m outer stand before rounding crests.
FOREST_KEEP_M = 365.
FOREST_BLEND_M = 450.
FOREST_FILTER_M = 88.
SKIRT_POINTS = 256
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


def _phase(variation):
    if type(variation) is not int or not 0 <= variation <= 7:
        raise ValueError('Choose one of the eight dune views.')
    return np.array([variation*723., variation*1279.])


def _forest_ridges(points, top, distance, filter_m=FOREST_FILTER_M):
    """Resample the wooded skyline and its lighting from one smooth height field."""
    from scipy.interpolate import RectBivariateSpline
    from scipy.ndimage import gaussian_filter

    # Integrate the irregular surface in metres, not mesh hops. Weight each
    # vertex by the projected area it represents so the denser inner bands
    # do not pull the skyline toward the road. Exclude the vertical skirt.
    tri = points[top, :2]
    a, b = tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]
    area = np.abs(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0])
    weights = np.bincount(top.ravel(), weights=np.repeat(area, 3), minlength=len(points))
    xy = points[:, :2]
    step = max(32., np.ptp(xy, axis=0).max()/768)
    grid = (xy-xy.min(axis=0))/step + 2
    shape = tuple(np.ceil(grid.max(axis=0)).astype(int)+3)
    height, mass = np.zeros(shape), np.zeros(shape)
    i, j = grid.astype(int).T
    u, v = grid.T - [i, j]
    for x, dx in enumerate((1-u, u)):
        for y, dy in enumerate((1-v, v)):
            weight = weights*dx*dy
            np.add.at(height, (i+x, j+y), weight*points[:, 2])
            np.add.at(mass, (i+x, j+y), weight)
    # Normalized convolution avoids dragging the circular boundary down to zero.
    sigma = filter_m/step
    field = gaussian_filter(height, sigma)/np.maximum(gaussian_filter(mass, sigma), 1.e-9)
    surface = RectBivariateSpline(np.arange(shape[0]), np.arange(shape[1]), field)
    # Keep the surveyed heights and a buffer beyond the planted band.
    far = (distance > FOREST_KEEP_M) & (weights > 0)
    x, y = grid[far].T
    blend = _smoothstep((distance[far]-FOREST_KEEP_M)/(FOREST_BLEND_M-FOREST_KEEP_M))
    points[far, 2] += blend * (surface.ev(x, y) - points[far, 2])
    analytic = np.column_stack((-surface.ev(x, y, dx=1), -surface.ev(x, y, dy=1), np.full(len(x), step)))
    analytic /= np.linalg.norm(analytic, axis=1)[:, None]
    return far, analytic


def _bank_elevations(rim, xy, distance, local):
    """Blend multiple arms of a switchback before their closest edges swap."""
    _, groups = np.unique(np.floor(rim[:, :2]/12.), axis=0, return_inverse=True)
    bins = np.bincount(groups)
    samples = np.column_stack([np.bincount(groups, c)/bins for c in rim[:, :3].T])
    tree = cKDTree(samples[:, :2])
    k = list(range(1, min(128, len(samples))+1))
    out = local.copy()
    active = np.flatnonzero((distance > 4.) & (distance < RIM_BLEND_M))
    for begin in range(0, len(active), 4096):
        ids = active[begin:begin+4096]
        d, hit = tree.query(xy[ids], k=k)
        width = np.maximum(12., distance[ids, None]*.92)
        penalty = .5*(d/width)**2
        weights = np.exp(penalty[:, :1]-penalty)
        if len(samples) > len(k):
            weights -= weights[:, -1:].copy()
        height = (samples[hit, 2]*weights).sum(axis=1)/np.maximum(weights.sum(axis=1), 1.e-9)
        out[ids] += _smoothstep((distance[ids]-4.)/30.)*(height-local[ids])
    return out


def _open_valley(track, rim, xy, d, uv, edge, z):
    """Find the falling bank across the survey and open a view beyond it."""
    from habitat import noise, smooth

    # A climbing road can run across the hillside. Measure the average fall
    # away from the road, independent of the direction the car will travel.
    distance, nearest = cKDTree(track.points[:, :2]).query(rim[:, :2])
    diff = rim-track.points[nearest]
    span = np.maximum(distance, 5.)
    slope = np.clip(diff[:, 2]/span, -.4, .4)
    low = -np.mean(diff[:, :2]/span[:, None]*slope[:, None], axis=0)
    strength = np.linalg.norm(low)
    relief = np.ptp(track.points[:, 2])
    # Keep the rolling hills on flat surveys and avoid forcing one valley
    # floor across two vastly different elevations on a mountain pass.
    amount = smooth((strength-.012)/.048)*smooth((470.-relief)/250.)
    if not amount:
        return z
    cross = (xy-np.median(rim[:, :2], axis=0))@(low/strength)
    seam = 203.*noise(uv, 1050., 301)+43.*noise(uv, 375., 307)
    valley = smooth((cross+seam+420.)/565.)

    # The planted slope levels off before the distant material takes over.
    # Keep the more distant rise beyond the scrub, even on long roads
    # whose centre lies well uphill. The cross term breaks up parallel bands.
    rise = smooth((.23*cross+.77*d-1680.)/2330.)
    mid = np.median(track.points[:, 2])
    plain = mid-157.+108.*rise
    plain += (10.+34.*rise)*noise(uv, 970., 262)+(3.+19.*rise)*noise(uv, 380., 171)
    floor = 1.-np.maximum(0., 1.-np.maximum(0., d-44.)/895.)**1.55
    field = edge+(plain-edge)*floor
    weight = amount*valley*smooth((d-22.)/143.)
    spur = smooth((noise(uv, 440., 249)+.28)/.65)
    weight *= 1.-(.20+.54*spur)*(1.-smooth((d-260.)/530.))
    z = z+(field-z)*weight
    # Undulate the far bank below the main range. Only the open ends
    # of the mountain sections need taller foothills.
    gap = mid-37.+48.*noise(uv, 956., 108)+31.*noise(uv, 368., 991)-z
    mask = smooth((d-2300.)/1940.)*smooth(amount/.12)
    return z+.5*(gap+np.hypot(gap, 15.))*mask


def _exterior(track, rim, edges, ridge, forest=False, elatia=False):
    # The North Wales showcase retains the original, untrimmed landscape frame.
    centre = (np.array([1343.4420799999998, 342.77707999999996]) if ridge else
              (rim[:, :2].min(axis=0)+rim[:, :2].max(axis=0))/2)
    radius = float(np.linalg.norm(rim[:, :2]-centre, axis=1).max()+(4700 if elatia else 6000))
    step = max(88., radius/116) if elatia else max(54., radius/151)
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
    samples = track.road.get('survey_hills')
    if samples:
        # These points are measured outside the 16 m corridor before scaling.
        # Check membership again for shared data and keep them clear of the rim.
        samples = np.asarray(samples, dtype=float)
        if samples.ndim != 2 or samples.shape[1] != 3 or not np.isfinite(samples).all() or len(samples) > 150000:
            raise ValueError('Invalid hillside samples. Reopen the original survey.')
        d = tree.query(samples[:, :2])[0]
        samples = samples[(d > 1.) & (d < 320.)]
        samples = samples[~_inside(samples[:, :2], rim[edges, :2])]
    if ridge or forest or elatia:
        # The close and middle bands use denser, disjoint samples. A regular
        # distant lattice alone drops measured ridges near the forest.
        bands = [(13., 0., 130.), (27., 130., 420.)]
        if forest or elatia:
            # The first exposed crests can fill the view. Keep their silhouette
            # finer than the distant lattice without changing the planted bands.
            bands.append((27., 420., 900.))
        if elatia:
            bands.append((52., 900., 1850.))
        chunks = [xy[tree.query(xy)[0] > bands[-1][2]]]
        low, high = rim[:, :2].min(axis=0), rim[:, :2].max(axis=0)
        rng = np.random.default_rng(13466)
        for spacing, inner, outer in bands:
            axes = [np.arange(a-outer, b+outer, spacing) for a, b in zip(low, high)]
            grid = np.stack(np.meshgrid(*axes), axis=-1).reshape(-1, 2)
            grid += rng.uniform(-.12*spacing, .12*spacing, grid.shape)
            dist = tree.query(grid)[0]
            grid = grid[(dist > max(1., inner)) & (dist <= outer)]
            chunks.append(grid[~_inside(grid, rim[edges, :2])])
        xy = np.vstack(chunks)
    # The height blend below pairs samples with the first rows by index.
    # Insert them after replacing the near grid, retaining the pinned North
    # Wales lattice for its separate correction table.
    if not ridge and samples is not None and len(samples):
        xy = np.vstack((samples[:, :2], xy[cKDTree(samples[:, :2]).query(xy)[0] > 10]))
    angle = np.arange(SKIRT_POINTS) * (2*math.pi/SKIRT_POINTS)
    circle = centre + radius*np.column_stack((np.cos(angle), np.sin(angle)))
    exterior = np.vstack((xy, circle))
    neighbours, indices = tree.query(exterior, k=list(range(1, min(len(rim), 12)+1)))
    distance = neighbours[:, 0]
    weights = 1/np.maximum(neighbours, 1.)**3
    edge_height = (weights*rim[indices, 2]).sum(axis=1)/weights.sum(axis=1)
    if elatia:
        edge_height = _bank_elevations(rim, exterior, distance, edge_height)
    # Keep the measured edge heights. Ease the surrounding fill down from the
    # survey, then fade into the actual dune field beyond the foreground.
    base = 165.7905515424638 if ridge else float(np.median(track.points[:, 2]))-62.
    blend = _smoothstep(distance/RIM_BLEND_M)
    correction = None
    if ridge:
        import showcases
        correction = showcases._read(showcases.identify(track)['hillside'])
        if sha256(np.round(exterior, 6).astype('<f8').tobytes()).hexdigest() != correction['xy_sha256']:
            raise ValueError('North Wales terrain sampling changed. Check the showcase survey.')

    def elevations(variation):
        if forest and track.road.get('surface') != 'asphalt':
            return forest_relief.elevations(track, rim, exterior, distance, edge_height, samples)
        if forest:
            from habitat import noise, smooth
            # Pull nearby ridges out of a soft continuation of the survey.
            # Far hills have longer wavelengths and asymmetric, broken crests.
            hills = 118*noise(exterior, 690., 640) + 58*noise(exterior, 290., 80)
            hills += 54*(1-abs(noise(exterior, 185., 93))) + 14*noise(exterior, 72., 5)
            relief = smooth(distance/620.)
            heights = edge_height + (base+110+hills-edge_height)*relief
            heights += 17*noise(exterior, 110., 77)*smooth(distance/95.)*(1-relief)
            if samples is not None and len(samples):
                z = heights[:len(samples)]
                z += (samples[:, 2]-z)*smooth((310-distance[:len(samples)])/170)
            return heights
        heights = edge_height*(1-blend)+(base+_dune_relief(exterior-centre+_phase(variation)))*blend
        if elatia:
            from habitat import noise, smooth
            # Exposed foothills, then broad overlapping ranges beyond the scrub.
            # Leave the measured strip intact including the separate hillside samples.
            uv = exterior-centre+_phase(variation)
            near = 39*noise(uv, 250., 161)+13*noise(uv, 100., 35)
            heights += near*smooth(distance/225.)*(1-smooth(distance/1200.))
            ridges = (106 + 72*noise(uv, 950., 353) + 34*noise(uv, 390., 77)
                      + 25*(1-abs(noise(uv, 210., 46))))
            # Raise a broken shoulder inside the scrub belt. Saddle gaps still
            # give the driver views down into the valley and out to the peaks.
            spur = smooth((noise(uv, 340., 178)+.45)/.86)
            heights += (4.+21.*spur)*smooth((distance-145.)/310.)*(1.-smooth((distance-490.)/450.))
            # Leave gaps between the foothills and the far range.
            heights -= 56*smooth((distance-450.)/900.)
            # Let the planted side of each valley descend beyond the verge.
            # A uniform high ring here screens the distant blue ranges. Use
            # broad catchments and retain the separate measured samples below.
            valley = .75+.38*noise(uv, 1210., 1206)+.17*noise(uv, 360., 120)
            heights -= valley*(67*smooth((distance-65.)/470.)+62*smooth((distance-490.)/740.))
            # Break the regular wind crests with irregular spurs and saddles.
            spurs = 1.-abs(noise(uv, 415., 86)+.25*noise(uv, 153., 39))
            heights += (ridges+52*(spurs-.65))*smooth((distance-1400.)/2400.)
            heights += (77.-_dune_relief(uv))*.82*smooth((distance-550.)/1250.)
            heights += 13*noise(uv, 86., 307)*smooth((distance-920.)/930.)
            heights += (26*noise(uv, 220., 84)+16*noise(uv, 120., 9))*smooth((distance-550.)/920.)
            heights = _open_valley(track, rim, exterior, distance, uv, edge_height, heights)
        if samples is not None and len(samples):
            # Fade measured relief into the procedural surface at the far margin.
            z = heights[:len(samples)]
            z += (samples[:, 2]-z)*_smoothstep((310-distance[:len(samples)])/170)
        if correction:
            heights[correction['indices']] = correction['z']
        return heights
    return centre, radius, step, tree, circle, angle, exterior, elevations


def _terrain(track, *, rim_normals=None, variation=0):
    return prepare_terrain(track, rim_normals=rim_normals)(variation)


def prepare_terrain(track, *, rim_normals=None, forest=False, elatia=False, ranges=False):
    """Triangulate the footprint once. Skylines share XY, connectivity and rim splits."""
    import showcases
    row = showcases.identify(track)
    ridge = not forest and bool(row and row.get('hillside'))
    woodland = forest and track.road.get('surface') != 'asphalt'
    filter_m = forest_relief.FILTER_M if woodland else FOREST_FILTER_M
    elatia = elatia and not ridge and not forest
    rim, edges = _rim(track.road)
    centre, radius, step, tree, circle, angle, exterior, elevations = _exterior(track, rim, edges, ridge, forest, elatia)
    # All extra vertices inserted by the triangulator split survey edges.
    outer = np.column_stack((exterior, np.zeros(len(exterior))))
    if rim_normals is None:
        points, faces, constraints = _triangulate(rim, edges, outer)
    else:
        # Recovering a constrained edge can insert midpoints. Interpolate the
        # boundary normals with those same splits, including concave sections.
        extended = np.column_stack((rim, rim_normals(rim)))
        data, faces, constraints = _triangulate(extended, edges, np.pad(outer, ((0, 0), (0, 3))))
        points, seam_normals = data[:, :3], data[:, 3:]
    np.testing.assert_allclose(points[:len(rim)], rim, rtol=0, atol=1e-5)
    points[:len(rim)] = rim
    first_edge = points[faces[:, 1], :2]-points[faces[:, 0], :2]
    second_edge = points[faces[:, 2], :2]-points[faces[:, 0], :2]
    negative = first_edge[:, 0]*second_edge[:, 1]-first_edge[:, 1]*second_edge[:, 0] < 0
    faces[negative] = faces[negative, ::-1]

    upper = len(rim)+len(exterior)-SKIRT_POINTS+np.arange(SKIRT_POINTS)
    lower = len(points)+np.arange(SKIRT_POINTS)
    skirt = np.vstack((np.column_stack((upper, lower, np.roll(upper, -1))),
                       np.column_stack((np.roll(upper, -1), lower, np.roll(lower, -1)))))
    points = np.vstack((points, np.column_stack((circle, np.zeros(SKIRT_POINTS)))))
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

    # Blend from the survey join and underlying triangles to the smooth
    # derivative of each distant landscape, independent of diagonal splits.
    adjacency, n = _adjacency(top, len(points))
    position_distance = tree.query(points[:, :2])[0]
    template = points

    def render(variation):
        points = template.copy()
        heights = elevations(variation)
        points[len(rim):len(rim)+len(exterior), 2] = heights
        if forest or elatia:
            far, ridge_normals = _forest_ridges(points, top, position_distance, 44. if elatia else filter_m)
            heights = points[len(rim):len(rim)+len(exterior), 2]
        sites = []
        if elatia and ranges:
            from desert_foothill import place, valley_lift
            from desert_relief import distant_sites, screen_ends
            sites = list(distant_sites(rim, variation))
            stop = lower[0]
            screen_ends(track, sites, points[:stop, :2], points[:stop, 2], position_distance[:stop])
            sites.extend(place(track, points[:stop], top, position_distance[:stop], centre, radius, variation))
            # Measure the valley after fitting the mountain. Smooth only
            # the added height so all existing joins stay in place.
            lift = points.copy()
            lift[:, 2] = 0.
            lift[:stop, 2] = valley_lift(track, points[:stop], position_distance[:stop], variation)
            active, slope = _forest_ridges(lift, top, position_distance, 51.)
            if not np.array_equal(active, far):
                raise ValueError('Inconsistent planted ridge area.')
            lift[:, 2] = np.maximum(0., lift[:, 2])*_smoothstep((1090.-position_distance)/125.)
            points[:, 2] += lift[:, 2]
            # Derivatives add, unit normals do not. At the far end of
            # this band the final triangle normals already take over.
            ridge_normals[:, :2] += slope[:, :2]/slope[:, 2:]*ridge_normals[:, 2:]
            ridge_normals /= np.linalg.norm(ridge_normals, axis=1)[:, None]
        if track.road.get('sketch_hills'):
            from horizon import fit_grades
            free = np.zeros(len(points), bool)
            region = slice(len(rim), len(rim)+len(exterior))
            free[region] = position_distance[region] < (365. if elatia else 140.)
            fit_grades(points, top, free, exterior=True)
        points[lower, 2] = min(heights.min(), rim[:, 2].min())-2000
        normals = _normals(points, top, adjacency, n)
        # Rim vertices used solely by a redundant internal edge can be unreferenced.
        normals[np.linalg.norm(normals, axis=1) < 1.e-8] = (0., 0., 1.)
        if forest or elatia:
            alpha = _smoothstep((position_distance[far]-FOREST_BLEND_M)/130.)[:, None]
            if sites:
                # Keep the final surface normals where the distant valley begins.
                alpha *= 1.-_smoothstep((position_distance[far]-750.)/150.)[:, None]
            normals[far] = normals[far]*(1-alpha) + ridge_normals*alpha
        else:
            local_xy = points[:, :2]-centre+_phase(variation)
            step_m = .5
            dx = np.array([step_m, 0.])
            dy = np.array([0., step_m])
            gx = (_dune_relief(local_xy+dx)-_dune_relief(local_xy-dx))/(2*step_m)
            gy = (_dune_relief(local_xy+dy)-_dune_relief(local_xy-dy))/(2*step_m)
            analytic = np.column_stack((-gx, -gy, np.ones(len(points))))
            analytic /= np.linalg.norm(analytic, axis=1)[:, None]
            alpha = _smoothstep((position_distance-NORMAL_BLEND_START_M)/(RIM_BLEND_M-NORMAL_BLEND_START_M))
            normals = normals*(1-alpha[:, None])+analytic*alpha[:, None]
        normals[lower] = np.column_stack((np.cos(angle), np.sin(angle), np.zeros(SKIRT_POINTS)))
        if rim_normals is not None:
            seam = np.unique(constraints)
            normals[seam] = seam_normals[seam]
        normals /= np.linalg.norm(normals, axis=1)[:, None]
        if not (np.isfinite(points).all() and np.isfinite(normals).all() and (normals[:lower[0], 2] > 0).all()):
            raise ValueError('Invalid dune surface normals.')
        report = {
            'variation': variation, 'vertices': len(points), 'triangles': len(faces), 'coverage_degrees': 360,
            'radius_m': round(radius, 2), 'grid_target_m': round(step, 2),
            'joined_survey_edges': len(boundary)-len(internal),
            'interior_seam_edges_ignored': len(internal), 'open_survey_edges': 0,
            'collision': False,
        }
        if rim_normals is not None:
            report['shared_normal_vertices'] = len(seam)
        if forest:
            report.update(relief_m=round(float(np.ptp(heights)), 2), forest_version=forest_relief.VERSION if woodland else 6,
                          ridge_filter_m=filter_m, ridge_blend_m=[FOREST_KEEP_M, FOREST_BLEND_M])
        elif elatia:
            report.update(elatia_ridges=True, ridge_filter_m=44., mountain_sites=sites,
                          minimum_extent_m=4700.,
                          relief_m=round(float(np.ptp(heights)), 2))
        else:
            report.update(analytical_normals_from_survey_edge_m=RIM_BLEND_M,
                          dune_relief_p95_minus_p05_m=round(float(np.ptp(np.percentile(_dune_relief(local_xy[position_distance > RIM_BLEND_M]), [5, 95]))), 2),
                          maximum_analytic_dune_slope_degrees=round(float(np.degrees(np.arctan(np.hypot(gx, gy))).max()), 2))
        return points, faces, normals, report
    return render


def append_section(pk, section, world, faces, material, reference):
    """Append a visual surround and verify the existing exports and geometry."""
    from cook import component
    from native import import_path
    from procmesh import read_component
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    index, head, parts, border, box, refs, tail = component(pk, True)
    lo = np.minimum(box[:3]-box[3:6], world.min(axis=0))
    hi = np.maximum(box[:3]+box[3:6], world.max(axis=0))
    centre, extent = (lo+hi)/2, (hi-lo)/2
    new_refs = [*refs, reference]
    body = (head+struct.pack('<I', len(parts)+1)+b''.join(parts)+section+border
            +struct.pack('<7d', *centre, *extent, float(np.linalg.norm(extent)))
            +struct.pack(f'<I{len(new_refs)}i', len(new_refs), *new_refs)+tail)
    result = rewrite_package(pk, {index: body})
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

    return result


def split_background(pk, world, faces, normals, rotation, far, uv, material, art=None):
    """Separate the distant material on shared vertices, preserving all face indices."""
    from cook import component
    from goldhill_bend_native import with_dependencies
    from native import add_materials
    from procmesh import write_section
    from project import game
    from stagegen.extract.zen import Package

    if not far.any() or far.all():
        raise ValueError('Expected both a local surround and a distant valley.')
    fs = game()
    if fs.build != '26756580':
        raise ValueError('Unsupported distant terrain material.')
    if art is not None:
        from types import SimpleNamespace
        source = SimpleNamespace(read=lambda path: art[path][1] if path in art else fs.read(path))
    else:
        source = fs
    extended, added = add_materials(pk, source, [material])
    ref = added[material]
    extended = with_dependencies(extended, {component(pk, True)[0]: [ref]})
    ids, index = np.unique(faces[far], return_inverse=True)
    triangles = index.reshape(-1, 3)
    xyz = world[ids]
    section = write_section(xyz, triangles, source_uv=np.stack([uv[ids], uv[ids]], axis=1),
                            source_normals=normals[ids] @ rotation,
                            source_tangents=np.broadcast_to(rotation[1], xyz.shape),
                            source_colors=np.full(len(xyz), 0xffffffff, dtype=np.uint32))
    cooked = Package(append_section(extended, section, xyz, triangles, material, ref))
    near, index = np.unique(faces[~far], return_inverse=True)
    return cooked, world[near], index.reshape(-1, 3), normals[near]


def describe(report, parts, added_bytes):
    report.update(
        game_test='pending',
        smoothing='irregular mesh with analytic normals beyond the survey transition',
        streaming='Forward top-level gameplay cell', added_bytes=added_bytes,
        existing_sections_unchanged=True, protected_gameplay_unchanged=True,
        foreground_sections_sha256=[sha256(part).hexdigest() for part in parts],
    )
    return report


def apply_original_test(raw, game, track, progress, ground_art, ground_material):
    """Retain the original test stage's sand and survey-derived surround."""
    from types import SimpleNamespace
    from PIL import Image
    from cook import component
    from goldhill_bend_native import with_dependencies
    from goldhill_ground_native import SIZE, materials
    from native import add_materials
    from procmesh import write_section
    from stagegen.extract.zen import Package
    from textured_preview import texture
    from wales_ground import GREECE_TEXTURE

    progress('Building the original test-stage dune landscape.')
    points, faces, normals, report = _terrain(track)
    rim, _ = _rim(track.road)
    centre = (rim[:, :2].min(axis=0) + rim[:, :2].max(axis=0)) / 2
    radius = float(np.linalg.norm(rim[:, :2]-centre, axis=1).max()+6000)
    uv_scale = .48 / radius
    uv = .5 + (points[:, :2]-centre)*uv_scale
    rotation, origin = np.asarray(track.fit['rotation']), np.asarray(track.fit['origin_ue_m'])
    world = (points@rotation+origin)*100
    section = write_section(world, faces, source_uv=np.stack((uv, uv), axis=1),
                            source_normals=normals@rotation, source_tangents=np.broadcast_to(rotation[0], world.shape),
                            source_colors=np.full(len(points), 0xffffffff, dtype=np.uint32))

    side = 384
    metres = ((np.arange(side)+.5)/side-.5)/uv_scale
    x, y = np.meshgrid(metres, metres)
    variation = (.51*np.sin(x/1610 + y/2050)
                 + .31*np.cos(y/1010 - x/2110)
                 + .18*np.sin((x-y)/770 + .33*np.sin(y/1710)))
    sand = np.array([204., 169., 121.]) + variation[..., None]*[8., 8., 6.]
    query = np.column_stack((x.ravel(), y.ravel())) + centre
    distance = cKDTree(rim[:, :2]).query(query)[0].reshape(x.shape)
    blend = _smoothstep(distance/350)[..., None]
    foreground = np.mean(texture(GREECE_TEXTURE)[..., :3], axis=(0, 1))
    color = np.uint8(np.rint(foreground*(1-blend)+sand*blend))
    images = {
        'BaseColor': Image.fromarray(color).resize((SIZE, SIZE), Image.Resampling.BILINEAR),
        'Normal': Image.new('RGB', (SIZE, SIZE), (128, 128, 255)),
        'Packed': Image.new('RGB', (SIZE, SIZE), (255, 242, 0)),
    }
    def art_path(name):
        return f'/Game/Stagegen/{track.level}/DuneSurround/{name}'

    name = 'MI_HafrenDuneSand'
    art = materials(game, images, art_path, name)
    if set(art) & set(ground_art):
        raise ValueError('Dune assets collided with the foreground materials.')
    material = art_path(name)
    resolver = SimpleNamespace(read=lambda path: art[path][1] if path in art else game.read(path))
    pk = Package(raw)
    index, _, parts, *_ = component(pk, True)
    enriched, added = add_materials(pk, resolver, [material])
    enriched = with_dependencies(enriched, {index: list(added.values())})
    result = append_section(enriched, section, world, faces, material, added[material])
    ground_art.update(art)
    report.update(material=material, previous_foreground_material=ground_material,
                  mapping='one untiled world projection; neutral normal map; no gravel pattern in dune material',
                  sand_color_transition_m=350, sand_rim_diffuse_mean_rgb=foreground.tolist())
    return result, describe(report, parts, len(result)-len(raw))
