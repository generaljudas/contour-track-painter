"""Read-only Monte Carlo survey. Print aggregate observations, never raw assets."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import struct
import tempfile

import numpy as np
from scipy.spatial import cKDTree


WORLDS = ('MonteCarloS1Bollene', 'MonteCarloS2Sisteron')
ASPHALT = 'PM_SurfaceTarmacSmooth'
STEP = 0.5
OFFSETS = (-3., -2., -1.5, -.8, 0., .8, 1.5, 2., 3.)
DECALS = ('MI_DirtDecal_MontecarloDirtOnAsphalt', 'MI_AsphaltDirtDecalDirtDebree',
          'MI_AsphaltDirtDecalGravel', 'MI_AsphaltDecal_LightRubber')


def refine_cross_sections(rows):
    """Gates Pass trial. Split each lateral interval into thirds in survey metres.

    Return the grid for both render and contact. Keep every original station,
    anchor and local extremum. Triangulate and check winding after this step.
    """
    source = np.asarray(rows, dtype=float)
    if (source.ndim != 3 or source.shape[1:] != (7, 3) or len(source) < 2
            or not np.isfinite(source).all()):
        raise ValueError('Expected finite seven-point cross-sections')
    spacing = np.linalg.norm(np.diff(source[:, :, :2], axis=1), axis=2)
    if np.any(spacing <= .01):
        raise ValueError('Collapsed lateral interval')
    # Shape-preserving Hermite slopes. Use the adjacent secant at each
    # outer edge and flatten the derivative where the grade changes sign.
    grade = np.diff(source[:, :, 2], axis=1) / spacing
    slope = np.zeros(source.shape[:2])
    left, right = grade[:, :-1], grade[:, 1:]
    first = 2*spacing[:, 1:] + spacing[:, :-1]
    second = spacing[:, 1:] + 2*spacing[:, :-1]
    np.divide((first+second)*left*right, first*right + second*left,
              out=slope[:, 1:-1], where=left*right > 0.)
    slope[:, 0], slope[:, -1] = grade[:, 0], grade[:, -1]

    result = np.empty((len(source), 19, 3))
    result[:, ::3] = source
    for j in (1, 2):
        f = j/3.
        point = (1-f)*source[:, :-1] + f*source[:, 1:]
        correction = spacing*f*(1-f)*((1-f)*(slope[:, :-1]-grade) - f*(slope[:, 1:]-grade))
        point[:, :, 2] += np.clip(correction, -.003, .003)
        result[:, j::3] = point
    return result


def stations(curve):
    """Regular 3D chainage, with horizontal normals pointing right in Unreal XY."""
    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
    if not np.isfinite(distance).all() or distance[-1] < 25:
        raise ValueError('Invalid centre spline')
    s = np.arange(0., distance[-1], STEP)
    xyz = np.column_stack([np.interp(s, distance, column) for column in curve.T])
    dx, dy = np.gradient(xyz[:, :2], axis=0).T
    length = np.hypot(dx, dy)
    if np.any(length < 1e-6):
        raise ValueError('Undefined road normal')
    right = np.column_stack((-dy, dx)) / length[:, None]
    return xyz, right, float(distance[-1])


def intersections(points, tree, triangles):
    """Shortlist vertical rays by each triangle's XY bounds, then interpolate Z."""
    low = triangles[:, :, :2].min(axis=1)
    high = triangles[:, :, :2].max(axis=1)
    candidates = tree.query_ball_point((low+high)/2, (high-low).max(axis=1)/2 + 1e-7, p=np.inf)
    sizes = np.fromiter(map(len, candidates), dtype=int)
    if not sizes.sum():
        return np.empty(0, dtype=int), np.empty(0)
    face = np.repeat(np.arange(len(triangles)), sizes)
    ray = np.concatenate(candidates[sizes > 0])
    a, b, c = triangles[face].transpose(1, 0, 2)
    ab, ac = b-a, c-a
    delta = points[ray, :2]-a[:, :2]

    def cross(x, y):
        return x[:, 0]*y[:, 1] - x[:, 1]*y[:, 0]

    area = cross(ab, ac)
    valid = abs(area) > 1e-10
    area[~valid] = 1.
    u, v = cross(delta, ac)/area, cross(ab, delta)/area
    z = a[:, 2] + u*ab[:, 2] + v*ac[:, 2]
    valid &= (u >= -1e-8) & (v >= -1e-8) & (u+v <= 1+1e-8)
    valid &= abs(z-points[ray, 2]) <= 1.
    return ray[valid], z[valid]


def contacts(points, surfaces):
    """Reject incompatible hits, including material seams and stacked roads."""
    flat = points.reshape(-1, 3)
    tree = cKDTree(flat[:, :2])
    labels = np.full(len(flat), 'missing', dtype=object)
    low = np.full(len(flat), np.inf)
    high = np.full(len(flat), -np.inf)
    for material, triangles in surfaces:
        ray, z = intersections(flat, tree, triangles)
        np.minimum.at(low, ray, z)
        np.maximum.at(high, ray, z)
        previous = labels[ray]
        labels[ray] = np.where((previous == 'missing') | (previous == material), material, 'ambiguous')
    labels[high-low > .002] = 'ambiguous'
    low[(labels == 'missing') | (labels == 'ambiguous')] = np.nan
    return labels.reshape(points.shape[:-1]), low.reshape(points.shape[:-1])


def percentiles(values):
    values = np.asarray(values)
    if not values.size:
        return {'n': 0}
    return dict(n=int(values.size), **{f'p{p}': round(float(np.percentile(values, p)), 3)
                                      for p in (50, 90, 95, 99)})


def runs(mask):
    """Half-open intervals of consecutive hits, measured from the low endpoint."""
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return (edges.reshape(-1, 2)*STEP).tolist()


def metrics(xyz, labels, height):
    left, mid, right = [OFFSETS.index(x) for x in (-.8, 0., .8)]
    paved = labels == ASPHALT
    pair = paved[:, left] & paved[:, right]
    bank = np.degrees(np.arctan2(height[:, right]-height[:, left], 1.6))
    crown = height[:, mid] - (height[:, left]+height[:, right])/2
    # Positive heading change turns right. Positive bank raises the inside of a right bend.
    span = int(10/STEP)
    x, y = (xyz[span:, :2]-xyz[:-span, :2]).T
    heading = np.unwrap(np.arctan2(y, x))
    turn = np.degrees(heading[span:]-heading[:-span])
    interior = slice(span, -span)
    bend = pair[interior] & (abs(turn) >= 20)
    adverse = np.sign(turn[bend])*bank[interior][bend]
    edge = labels[interior][:, [OFFSETS.index(-2.), OFFSETS.index(2.)]][bend]
    inside = np.where(turn[bend] > 0, 1, 0)
    rows = np.arange(len(inside))
    # Departure from a 2 m chord on each wheel line. Keep only all-paved windows.
    wheels = height[:, [left, right]]
    ok = np.lib.stride_tricks.sliding_window_view(paved[:, [left, right]], 5, axis=0).all(axis=-1)
    sag = (wheels[:-4]+wheels[4:])/2 - wheels[2:-2]
    centre = paved[:, mid]
    gravel = labels == 'PM_SurfaceGravelFine'
    dips = []
    for i, side in np.argwhere((sag > .020) & ok):
        opposite = sag[i, 1-side] if ok[i, 1-side] else None
        dips.append(dict(station_m=float((i+2)*STEP), side=('left', 'right')[side],
                         sag_mm=round(float(sag[i, side])*1000, 3),
                         opposite_mm=None if opposite is None else round(float(opposite)*1000, 3)))
    return dict(stations=len(xyz),
                both_wheels_gravel_m=runs(gravel[:, left] & gravel[:, right]),
                one_wheel_gravel_one_paved_m=runs((gravel[:, left] & paved[:, right]) |
                                                 (gravel[:, right] & paved[:, left])),
                dips_over_20_mm=dips,
                by_offset_m={str(d): dict(Counter(labels[:, i])) for i, d in enumerate(OFFSETS)},
                centre_abs_spline_gap_mm=percentiles(1000*abs(height[centre, mid]-xyz[centre, 2])),
                abs_crossfall_deg=percentiles(abs(bank[pair])),
                crown_mm=percentiles(1000*crown[pair & centre]),
                bend_stations=len(adverse), adverse_over_1_deg=int((adverse > 1).sum()),
                favourable_over_1_deg=int((adverse < -1).sum()),
                bend_inside_2m=dict(Counter(edge[rows, inside])),
                bend_outside_2m=dict(Counter(edge[rows, 1-inside])),
                abs_chord_error_mm=percentiles(1000*abs(sag[ok])))


def rails(pk, raw, xyz):
    """Read simple collision separately from the road triangle lists."""
    from native import import_path
    from stagegen.build.writers import SHAPE_SCHEMAS
    from stagegen.extract.unversioned import Reader

    reader = Reader(raw)
    centres = {}
    for _ in range(reader.u32()):
        material = None
        boxes = []
        for field in reader.header():
            if field == 3:
                material = import_path(pk, reader.i32()).split('/')[-1]
            elif field == 4:
                reader.p += 16
                reader.fstring()
            else:
                for _ in range(reader.u32()):
                    for key in reader.header():
                        if field == 0 and key == 0:
                            boxes.append(struct.unpack_from('<3d', raw, reader.p))
                        reader.p += SHAPE_SCHEMAS[field][key]
        if material and 'Guardrail' in material:
            centres.setdefault(material, []).extend(boxes)
    if reader.u32() != 0 or reader.p != len(raw):
        raise ValueError('Unexpected simple collision layout')
    tree = cKDTree(xyz[:, :2])
    report = {}
    for name, values in centres.items():
        pos = np.asarray(values).reshape(-1, 3)/100.
        d, i = tree.query(pos[:, :2])
        nearby = (d <= 10) & (abs(pos[:, 2]-xyz[i, 2]) <= 3)
        report[name] = dict(boxes=len(pos), nearby_centre_distance_m=percentiles(d[nearby]))
    return report


def decal_probes(game, paths):
    """Use the root projector origin as a probe, without inferring its footprint."""
    from native import import_path
    from stagegen.build.level import decode_components
    from stagegen.extract.zen import Package

    probes = []
    skipped = 0
    for path in paths:
        pk = Package(game.read(path))
        decoded = {c.export: c for c in decode_components(pk)}
        for i, e in enumerate(pk.exports):
            if e.name != 'NewDecalComponent':
                continue
            c = decoded.get(i)
            if c is None or not c.root or c.loc is None or c.present[:1] != [0]:
                skipped += 1
                continue
            ref, = struct.unpack_from('<i', pk.d, c.hdr_end)
            name = import_path(pk, ref).split('/')[-1]
            if name in DECALS:
                probes.append((name, c.loc/100))
    return probes, skipped


def inventory(game, world):
    from stagegen.extract.zen import Package

    def header(path):
        data = game.read_prefix(path, 256*1024)
        size = struct.unpack_from('<I', data, 4)[0]
        if size > len(data):
            data = game.read_prefix(path, size)
        pk = Package(data)
        return path, any(e.name == 'CenterSpline' for e in pk.exports), pk.imported_package_names()

    cells = sorted(p for p in game.index if p.startswith(f'acr/Content/Levels/{world}/_Generated_/')
                   and p.endswith('.umap'))
    paths = []
    decal_cells = []
    imports = Counter()
    with ThreadPoolExecutor(4) as pool:
        for path, has_curve, refs in pool.map(header, cells):
            if has_curve:
                paths.append(path)
            if any(ref.split('/')[-1] in DECALS for ref in refs):
                decal_cells.append(path)
            imports.update(set(refs))
    if len(paths) != 2:
        raise ValueError('Expected two directions of one road')
    main = 'MI_BolleneAsphalt1' if world == WORLDS[0] else 'MI_SisteronAsphalt1'
    materials = {}
    for name in (main, *DECALS):
        matches = [p for p in imports if p.endswith('/'+name)]
        if not matches:
            materials[name] = dict(cells=0)
            continue
        path, = matches
        pk = Package(game.read('acr/Content/'+path.removeprefix('/Game/')+'.uasset'))
        materials[name] = dict(cells=imports[path], patch_parameter='Patches_Enabled' in pk.names,
                               direct_inputs=sorted(p.split('/')[-1] for p in pk.imported_package_names()
                                                    if any(k in p.lower() for k in ('crack', 'tyremark', '/pm_'))))
    probes, skipped = decal_probes(game, decal_cells)
    return paths, probes, dict(cells=len(cells), material_imports=materials, skipped_decal_components=skipped)


def lateral_probes(xyz, right, offsets):
    points = np.repeat(xyz[:, None, :], len(offsets), axis=1)
    points[:, :, :2] += right[:, None, :]*np.array(offsets)[None, :, None]
    return points.reshape(-1, 3)


def survey(game, world, variants):
    from native import import_path
    from stagegen.build.writers import read_baked_full
    from stagegen.extract.splines import read_spline_curve, sample_spline
    from stagegen.extract.zen import Package

    paths, probes, report = inventory(game, world)
    packages = [Package(game.read(p)) for p in paths]
    curves = [sample_spline(read_spline_curve(cell, 'CenterSpline'), step_cm=50)/100 for cell in packages]
    if not np.allclose(curves[0][[0, -1]], curves[1][[-1, 0]], atol=.1, rtol=0):
        raise ValueError('Direction endpoints disagree')
    index, = [i for i, curve in enumerate(curves) if curve[-1, 2] > curve[0, 2]]
    uphill = curves[index]
    xyz, right, length = stations(uphill)
    ideal, ideal_right, _ = stations(sample_spline(read_spline_curve(packages[index], 'IdealSpline'))/100)
    line = lateral_probes(xyz, right, OFFSETS)
    racing = lateral_probes(ideal, ideal_right, (-.8, .8))
    origins = np.array([pos for _, pos in probes]).reshape(-1, 3)
    path, = [p for p in game.index if p.startswith(
        f'acr/Content/Environments/{world}/DataAssets/DA_{world}BakedData') and p.endswith('.uasset')]
    pk = Package(game.read(path))
    baked = read_baked_full(pk)

    def surfaces():
        for i, mesh in enumerate(baked.meshes):
            material = import_path(pk, mesh.material_ref).split('/')[-1]
            if material.startswith('PM_Surface') and i in baked.covered and pk.names[mesh.group] == 'None':
                yield material, mesh.vertices[:, [0, 2, 1]][mesh.indices.reshape(-1, 3)]

    labels, heights = contacts(np.vstack((line, racing, origins)), surfaces())
    end = len(line)+len(racing)
    ideal_hits = labels[len(line):end].reshape(-1, 2)
    report['ideal_wheel_hits'] = dict(Counter(ideal_hits.ravel()))
    report['ideal_any_gravel_m'] = runs((ideal_hits == 'PM_SurfaceGravelFine').any(axis=1))
    distance, _ = cKDTree(xyz[:, :2]).query(origins[:, :2])
    for name in DECALS:
        mask = np.array([key == name for key, _ in probes], dtype=bool)
        report['material_imports'][name].update(
            projector_hits=dict(Counter(labels[end:][mask])),
            projector_centre_distance_m=percentiles(distance[mask]))
    labels = labels[:len(line)].reshape(len(xyz), -1)
    heights = heights[:len(line)].reshape(labels.shape)
    row = variants.row(world+'FullForward')
    report.update(length_m=round(length, 2), menu_surfaces=variants.handles(row, 'SurfaceTypes'),
                  tyre_sets=variants.handles(row, 'TireCompoundsSets'),
                  guardrails=rails(pk, baked.mid, xyz), **metrics(xyz, labels, heights))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', type=Path, help='ACR Steam installation folder')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='contour-pavement-') as scratch:
        for name in list(os.environ):
            if name.startswith(('ACR_', 'CONTOUR_')):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=scratch, CONTOUR_DATA=scratch,
                          CONTOUR_GAME_ROOT=str(args.game.resolve(strict=True)))
        import project
        from host import prepare_decoder
        from stagegen.build import tables
        from stagegen.extract.zen import Package

        prepare_decoder()
        game = project.game()
        if game.build != '26756580' or game.paks.resolve() != (args.game/'acr/Content/Paks').resolve():
            raise ValueError('Expected the supported stock installation')
        variants = tables.Table(Package(game.read(tables.T_VARIANTS)))
        print(json.dumps(dict(build=game.build, worlds={w: survey(game, w, variants) for w in WORLDS}),
                         indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
