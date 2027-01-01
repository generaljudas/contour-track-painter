"""Generate a visual-only foliage band from saved Greece Style Fill along the survey rim."""
from copy import copy
from hashlib import blake2b, sha256
import json
import re
from itertools import zip_longest

import numpy as np
from scipy.spatial import cKDTree

from greece_soft_fill import PREFIX, CLIFF_GRADE, MIN_CLEARANCE_M
from ground_sampling import sample_heights

VERSION = 1
WIDTH = 54.
SOURCE_DEPTH = 9.

# Editable Welsh Forest canopy is sampled out to 22 m. A LiDAR survey may
# continue much farther before the 360° mesh takes over.
PAINTED_CANOPY_M = 22.
WOODLAND_REACH = 640.


def sources(rows):
    return (p for p in rows if p['id'].startswith(PREFIX))


def source_signature(rows):
    """Match the original authored Greece placements independently of hand painting."""
    digest = sha256()
    count = 0
    for row in sources(rows):
        digest.update(json.dumps(row, sort_keys=True, separators=(',', ':')).encode())
        count += 1
    return [count, digest.hexdigest()]


def workspace_band(root, track, placed):
    """Keep an existing fitted layout across upgrades of the portable editor."""
    if not re.fullmatch(r'lidar-[0-9a-f]{12}', track.key):
        return None
    folder = root / 'foliage-layouts' / track.key
    profile = folder / 'profile.json'
    if not profile.is_file():
        return None
    spec = json.loads(profile.read_bytes())
    if spec['survey'] != track.hash or spec['source'] != source_signature(placed):
        return None
    # Only use a complete, verified local copy. The normal terrain, clearance
    # and placement checks below still apply to every row.
    layout = folder / 'edge.json'
    raw = layout.read_bytes() if layout.is_file() else b''
    if not raw or sha256(raw).hexdigest() != spec['sha256']:
        raise ValueError('The saved foliage layout changed. Restore its edge.json from your workspace backup.')
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) != spec['count']:
        raise ValueError('The saved foliage layout has an unexpected number of plants.')
    return rows


def reusable(previous, current, report):
    """An incremental paint edit can retain the fade only if its source is unchanged."""
    if (current.get('far_away') or {}).get('preset') != 'imperial_360':
        return True
    if (previous.get('far_away') or {}).get('preset') != 'imperial_360':
        return False
    if any(a != b for a, b in zip_longest(sources(previous['added']), sources(current['added']))):
        return False
    return not any(sources(current['added'])) or (report or {}).get('fade_version') == VERSION


def candidates(rows, rim, edges):
    """Continue the local mix without mirroring strips or crossing a second bank."""
    from imperial_dunes import subdivide, project_rim
    data, edges = subdivide(rim, np.zeros_like(rim), edges)
    data = data[:, :2]
    tree = cKDTree(data)
    from landmark_assets import generated
    rows = [p for p in sources(rows) if not generated(p)]
    if not rows:
        return []
    xy = np.array([(p['x'], p['y']) for p in rows])
    # After subdivision the nearest vertex is within 1.05 m of any point on an edge.
    ids = np.flatnonzero(tree.query(xy, distance_upper_bound=SOURCE_DEPTH+1.1)[0] < np.inf)
    if not len(ids):
        return []
    foot = project_rim(data, edges, xy[ids])
    delta = foot - xy[ids]
    depth = np.linalg.norm(delta, axis=1)
    ok = (depth <= SOURCE_DEPTH) & (depth > 1.e-6)
    ids, foot = ids[ok], foot[ok]
    if not len(ids):
        return []
    # Inverse CDF for density (1 - d/54)^5. Its integral is 9 m, matching
    # density at the seam. Stable per-ID draws keep later edits local.
    seeds = [blake2b(rows[i]['id'].encode(), digest_size=8).digest() for i in ids]
    u = np.frombuffer(b''.join(seeds), '<u8').astype(float) / 2.**64
    distance = WIDTH * (1. - (1. - u)**(SOURCE_DEPTH / WIDTH))
    points = foot + delta[ok]*(distance/depth[ok])[:, None]
    nearest = project_rim(data, edges, points)
    # Stop at the halfway line on switchbacks. Never extend a plant into a
    # different bank's territory just because its centreline happens to be near.
    keep = (distance > .01) & (distance < WIDTH) & (
        np.linalg.norm(points-nearest, axis=1) >= distance-1.e-5)
    return [dict(rows[ids[i]], id='dune-edge-'+seeds[i].hex(),
                 x=float(points[i, 0]), y=float(points[i, 1])) for i in np.flatnonzero(keep)]


def wide_survey(track):
    """Does the measured apron extend beyond the editable woodland?"""
    verge = track.road.get('terrain', {}).get('survey-verge')
    if not verge or not len(verge['vertices']):
        return False
    points = np.asarray(verge['vertices'])[:, :2]
    return bool(np.any(track.index.query(points)[0] > PAINTED_CANOPY_M + .001))


def _clear_paint(track, placed, rows, *, measured_only=False):
    """Keep manual exclusions local, after generating every stand and ID."""
    from forest_fill import MARK
    manual = [(p['x'], p['y']) for p in placed if not p['id'].startswith(MARK)]
    if not manual or not rows:
        return rows
    xy = np.asarray([(p['x'], p['y']) for p in rows])
    keep = cKDTree(manual).query(xy, distance_upper_bound=5.)[0] >= 5.
    if measured_only:
        # Preserve every existing gravel placement beyond the survey rim.
        keep[~keep] = ~np.isfinite(sample_heights(track.ground, xy[~keep]))
    return [rows[i] for i in np.flatnonzero(keep)]


def paved_woodland(track, placed, rim):
    """Continue the canopy across the measured banks and onto the skyline."""
    from forest_fill import lattice, outer_rows, rows
    from munster_forest import ASSETS, DISTANT, RIDGE, mixture
    from habitat import noise, smooth

    rng = np.random.default_rng(92231)
    result = []
    # Keep mixed-age stands near the editor's last trees. Across the valley,
    # use broader mature crowns and fewer species to limit streaming groups.
    bands = ((PAINTED_CANOPY_M, 65., 4.42), (65., 180., 6.45),
             (180., 340., 9.35), (340., WOODLAND_REACH, 12.7))
    for band, (low, high, spacing) in enumerate(bands):
        xy = lattice(track, spacing, high, rng)
        distance = track.index.query(xy)[0]
        keep = distance >= low
        xy, d = xy[keep], distance[keep]
        if not len(xy):
            continue
        stand, species, scale = mixture(xy, rng)
        ridge = noise(xy, 85., 231)
        far = smooth((d-48.)/260.)
        density = stand + (.36+.37*far)*(1.-stand)
        fade = smooth((WOODLAND_REACH-d+60.*ridge)/145.)
        if band >= 2:
            species[:] = DISTANT
        elif band == 1:
            species[:] = np.where(ridge > .14, RIDGE, DISTANT)
        scale *= 1. + .24*far + .06*smooth((d-22.)/65.)
        keep = rng.random(len(d)) < density*fade
        local = rng
        xy, species, scale = xy[keep], species[keep], scale[keep]
        if band == 0:
            from munster_canopy import apron_groves
            # Advance past the previous yaw samples so every tree from
            # 65 m to the horizon retains its original placement and angle.
            rng.random(len(xy))
            local = np.random.default_rng(74631)
            xy, species, scale = apron_groves(track, xy, low, high, local)
        result.extend(rows(xy, species, scale, local, 'forest-edge-paved-'+str(band)+'-', ASSETS))
    # A narrower measured strip can end before the canopy limit. Retain
    # the original mixed fringe there, clipped to the exterior by fit_band.
    if np.any(track.index.query(rim[:, :2])[0] < PAINTED_CANOPY_M):
        fringe = outer_rows(track, pavement=True)
        if fringe:
            xy = np.asarray([(p['x'], p['y']) for p in fringe])
            distance = track.index.query(xy)[0]
            result.extend(fringe[i] for i in np.flatnonzero(distance < PAINTED_CANOPY_M))
    return _clear_paint(track, placed, result)


def fit_band(track, vertices, faces, rim, edges, rows, *, width=WIDTH, fill_apron=False):
    """Test actual faces, never the deliberately softened lighting normals."""
    from project import Ground
    from imperial_dunes import subdivide
    if not rows:
        return track, [], 0
    data, _ = subdivide(rim, np.zeros_like(rim), edges)
    # Include the apron and a margin for root and alignment samples.
    near = cKDTree(data[:, :2]).query(vertices[:, :2], distance_upper_bound=width+12.)[0] < np.inf
    apron = dict(vertices=vertices, triangles=faces[near[faces].any(axis=1)])
    extended = copy(track)
    extended.road = dict(track.road, terrain=dict(track.road['terrain'], dune_fade=apron))
    extended.ground = Ground(extended.road)
    xy = np.asarray([(p['x'], p['y']) for p in rows])
    grades = np.empty(len(rows))
    if fill_apron:
        # Some surveys include coarse terrain beyond the high-resolution
        # verge. Seat the new stand on that terrain until the actual rim.
        heights = sample_heights(extended.ground, xy, grades=grades)
        outside = track.index.query(xy)[0] >= PAINTED_CANOPY_M
        inside = ~outside
        outside[inside] = ~np.isfinite(sample_heights(track.ground, xy[inside]))
    else:
        sand = Ground(dict(track.road, terrain={'dune_fade': apron}))
        heights = sample_heights(sand, xy, grades=grades)
        outside = ~np.isfinite(sample_heights(track.ground, xy))
    keep = outside & np.isfinite(heights) & (grades < CLIFF_GRADE)
    # The new recipe shares its slope ramp with the editable side of the rim.
    if rows[0]['id'].startswith(MOUNTAIN_MARK):
        from habitat import slope_weight
        keep &= np.random.default_rng(7403).random(len(rows)) < slope_weight(grades)
    elif rows[0]['id'].startswith('dune-edge-v2-'):
        from habitat import slope_weight
        roll = np.array([int(p['id'][-8:], 16) / 2**32 for p in rows])
        keep &= roll < slope_weight(grades)
    return extended, [rows[i] for i in np.flatnonzero(keep)], int(np.sum(outside & (grades >= CLIFF_GRADE)))


def fit_scene(track, mesh, rows, progress, *, width=WIDTH, fill_apron=False):
    import project
    from assets import mesh as asset_mesh
    from ground_contact import apply_ground_contact
    vertices, faces, rim, edges = mesh
    extended, rows, cliffs = fit_band(track, vertices, faces, rim, edges, rows, width=width, fill_apron=fill_apron)
    radii = {}
    accepted, locations = [], []
    for row, location in zip(rows, project._locate_placements(extended, rows), strict=True):
        if isinstance(location, project.PlacementError):
            continue
        asset = row['asset']
        if '/Trees/' in asset and asset not in radii:
            radii[asset] = float(np.linalg.norm(asset_mesh(asset)[3][:, :2], axis=1).max()/100.)
        if location[2] >= max(MIN_CLEARANCE_M, radii.get(asset, 0.)*row['scale']):
            accepted.append(row)
            locations.append(location)
    if not accepted:
        return [], None, cliffs
    doc = project.blank(track.key)
    doc.update(added=accepted, far_away=dict(preset='imperial_360'))
    scene = project.scene_export(doc, locate=lambda *_: locations)
    apply_ground_contact(scene, extended, progress)
    return accepted, scene, cliffs


def habitat_rows(track, progress):
    from greece_soft_fill import generate
    return generate(track, progress, imperial=True, exterior=True)['placements']


MOUNTAIN_REACH = 450.
MOUNTAIN_MARK = 'elatia-hills-'


def mountain_rows(track):
    """One world-space stand across both sides, caps and overlapping bends."""
    from forest_fill import lattice, rows
    from habitat import noise, smooth
    rng = np.random.default_rng(452709)
    assets = ['/Game/Foliage/Trees/Boxthorn/SM_Boxthorn0'+n for n in '312']
    assets.append('/Game/Foliage/Trees/AleppoPine/SM_AleppoPine06')
    result = []
    for layer, (low, high, step) in enumerate(((20., 72., 4.1), (72., 150., 5.3),
                                               (150., 300., 6.5), (300., MOUNTAIN_REACH, 7.6))):
        xy = lattice(track, step, high, rng)
        d = track.index.query(xy)[0]
        # Shared patch fields keep open ground and clusters continuous across bands.
        grove = noise(xy, 55., 204)
        field = .62*grove + .38*noise(xy, 18., 51) + .23*noise(xy, 118., 43)
        edge = smooth((MOUNTAIN_REACH-d)/(150.+85.*noise(xy, 95., 73)))
        density = (.08+.84*smooth((field+.43)/.82))*edge*smooth((d-20.)/28.)
        keep = (d >= low) & (rng.random(len(d)) < density)
        xy, d, grove = xy[keep], d[keep], grove[keep]
        mature = smooth((d-45.)/160.)
        species = rng.choice(3, len(d), p=[.86, .09, .05])
        pine = rng.random(len(d)) < .065*smooth((grove-.2)/.6)*smooth((d-65.)/60.)
        species[pine] = 3
        size = rng.uniform(.8, 1.22, len(d))*(1.+.32*mature)
        size[pine] *= .75
        result.extend(rows(xy, species, size, rng, MOUNTAIN_MARK+str(layer)+'-', assets))
    return result


def encode(track, mesh, placed, fit, start, progress, *, band=None, forest=False, pavement=False, legacy_order=False,
           mountains=False, hillside=False):
    from new_stage_cook import encode_cells
    width = MOUNTAIN_REACH if mountains else WIDTH
    fill_apron = pavement
    if pavement:
        if not forest or track.road.get('surface') != 'asphalt':
            raise ValueError('The paved woodland requires a forest asphalt route.')
        progress('Extending Munster woodland onto the surveyed banks and distant ridges.')
        width = WOODLAND_REACH
        band = paved_woodland(track, placed, mesh[2])
    elif forest:
        from forest_fill import outer_rows, REACH
        progress('Extending spruce stands onto the surrounding ridges.')
        width = REACH
        band = outer_rows(track)
        fill_apron = wide_survey(track)
        if fill_apron:
            band = _clear_paint(track, placed, band, measured_only=True)
    else:
        progress('Fitting Greece Style Fill to the surrounding terrain.')
    if band is None:
        from habitat import MARK
        if any(p['id'].startswith(MARK+'i-') for p in placed):
            band = habitat_rows(track, progress)
        else:
            band = candidates(placed, mesh[2], mesh[3])
    from landmarks import clear_apron
    band = clear_apron(placed,band)
    accepted, scene, cliffs = fit_scene(track, mesh, band, progress, width=width, fill_apron=fill_apron)
    if not accepted:
        return [], [], cliffs
    plants, far = scene['instances'], []
    if forest and not pavement and not legacy_order:
        from forest_skyline import separate_outer
        plants, far = separate_outer(track, plants, scene['assets'])
    records, cells = encode_cells(plants, scene['assets'], fit, track, True,
                                  progress, index_start=start, forest=forest, exterior=forest or mountains,
                                  legacy_order=legacy_order, hillside=hillside)
    if far:
        groups, data = encode_cells(far, scene['assets'], fit, track, False, progress, index_start=start+len(records),
                                    forest=True, exterior=True, proxies=True)
        records.extend(groups)
        cells.extend(data)
    if sorted(p['id'] for p in accepted) != sorted(i for rec in records for i in rec['placement_ids']):
        raise ValueError('The Imperial foliage fade changed during native encoding.')
    return records, cells, cliffs
