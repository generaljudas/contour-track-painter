"""Welsh Forest understory. Estimate shade from fitted trees at actual grass pivots.

The forest cook changes a small set of stage-local grass material references.
It never writes game files or alters a sky, sun, texture, route or collision section.
"""

import re
import struct

import numpy as np
from scipy.spatial import cKDTree


def _smooth(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3.-2.*t)


def _points(values, width):
    a = np.asarray(values, dtype=float)
    if a.ndim != 2 or a.shape[1] != width or not np.isfinite(a).all():
        raise ValueError("Expected finite canopy coordinates in metres.")
    return a


def shade(trees, targets):
    """Return a bounded canopy estimate at each target, using local world metres.

    Each tree is (x, y, root elevation, height). Use point elevations from
    fitted grass or terrain so a stand below a cliff cannot shade its summit.
    """
    trees = _points(trees, 4)
    targets = _points(targets, 3)
    if np.any(trees[:, 3] <= 0):
        raise ValueError("Tree heights must be positive.")
    trees = trees[trees[:, 3] > 8.]
    result = np.zeros(len(targets))
    if not len(trees):
        return result
    forest = cKDTree(trees[:, :2])
    size = _smooth((trees[:, 3]-8.)/8.)
    # Bound the sparse intermediate by neighbour count as well as row
    # count. Hand-painted trees can all coincide in a small area.
    sizes = forest.query_ball_point(targets[:, :2], 18., return_length=True)
    totals = np.cumsum(sizes, dtype=np.int64)
    start = 0
    while start < len(targets):
        base = totals[start-1] if start else 0
        end = np.searchsorted(totals, base+250_000, side='right')
        stop = max(start+1, min(end, start+4096))
        points = targets[start:stop]
        nearby = cKDTree(points[:, :2]).sparse_distance_matrix(
            forest, 18., output_type="coo_matrix")
        i, j = nearby.row, nearby.col
        dz = points[i, 2]-trees[j, 2]
        vertical = _smooth((trees[j, 3]-dz-2.)/10.)*_smooth((dz+12.)/10.)
        weight = size[j]*vertical*np.exp(-.5*(nearby.data/6.)**2)*_smooth((18.-nearby.data)/6.)
        load = np.bincount(i, weight, minlength=len(points))
        result[start:stop] = -np.expm1(-.23*load)
        start = stop
    return result


# These are conservative linear material multipliers, unrelated to the raw
# scales of the native lighting coefficients. The unchanged tier needs no asset.
GAINS = (1., .96, .92, .88)


def levels(points, counts, estimates):
    """One material per existing grass group. Never shade an open pivot.

    Protect verges between batches and across species by limiting the step
    between any two groups that have pivots within one metre of one another.
    """
    points = _points(points, 3)
    estimates = np.asarray(estimates, dtype=float)
    counts = np.asarray(counts)
    if (counts.ndim != 1 or not np.issubdtype(counts.dtype, np.integer)
            or np.any(counts < 1) or counts.sum() != len(points)
            or estimates.shape != (len(points),) or not np.isfinite(estimates).all()
            or np.any((estimates < 0.) | (estimates > 1.))):
        raise ValueError("Invalid grass groups or shade estimates.")
    if not len(counts):
        return np.empty(0, dtype=np.int8)
    first = np.cumsum(counts)-counts
    low = np.minimum.reduceat(estimates, first)
    middle = np.array([np.median(a) for a in np.split(estimates, first[1:])])
    grade = np.zeros(len(counts), dtype=np.int8)
    for i, (floor, typical) in enumerate(((.16, .45), (.34, .62), (.54, .74)), 1):
        grade[(low >= floor) & (middle >= typical)] = i
    owner = np.repeat(np.arange(len(counts)), counts)
    # Propagate the lower tiers first. Nearest distances suffice, even
    # for coincident pivots. A list of all adjacent pairs can be quadratic.
    for tier in range(len(GAINS)-2):
        current = grade[owner]
        base = current == tier
        higher = current > tier+1
        if base.any() and higher.any():
            tree = cKDTree(points[base])
            d, _ = tree.query(points[higher], distance_upper_bound=np.nextafter(1., np.inf))
            grade[owner[higher][d <= 1.]] = tier+1
    return grade


def _pivots(raw, record, level):
    from native_foliage import ROOT, find_instances
    from stagegen.extract.zen import Package

    pk = Package(raw)
    name = '/Game/Levels/'+level+'/_Generated_/'+record['copy_id']
    if pk.name != name or record['mesh'] not in pk.imported_package_names():
        raise ValueError("Unexpected canopy cell or mesh.")
    body = pk.export_bytes(pk.exports[1])
    offset, n = find_instances(body)
    matrices = np.frombuffer(body, '<f8', n*16, offset).reshape(n, 4, 4)
    live = matrices[np.any(matrices[:, :3, :3] != 0., axis=(1, 2))]
    if len(live) != record['instances'] or not len(live) or not np.isfinite(live).all():
        raise ValueError("Invalid canopy cell transforms.")
    return (live[:, 3, :3]+ROOT)/100., np.linalg.norm(live[:, 2, :3], axis=1)


def _variant(game, level, source, grade, ground_art, *, pavement=False):
    """Keep the export name and adjust only the grass intensity scalar."""
    import forest_grass
    from forest_material import override, _parameters
    from goldhill_bend_native import asset_file
    from stagegen.extract.zen import Package

    original = forest_grass.destination(level, source)
    target = original.replace('/ForestGrass/', '/GrassShade'+str(grade)+'/')
    template, raw = ground_art[asset_file(original)]
    values = dict(forest_grass.tuning(source, pavement))
    old, current = values['Color Intensity']
    selected = current*GAINS[grade]
    values['Color Intensity'] = (old, selected)
    art = override(game, source, target, values)
    actual_template, changed = art[asset_file(target)]
    base, saved = Package(raw), Package(changed)
    original_body = base.export_bytes(base.exports[0])
    expected = _parameters(original_body, base.names, {'Color Intensity': (current, selected)})
    if (template != actual_template or base.name != original or saved.name != target
            or saved.export_bytes(saved.exports[0]) != expected
            or saved.exports[0].public_hash != base.exports[0].public_hash
            or saved.imported_package_names() != base.imported_package_names()):
        raise ValueError("Unexpected canopy material readback.")
    return target, saved.exports[0].public_hash, art


def _bind(raw, original, target, public_hash):
    """Redirect a single existing import and require an exact round trip."""
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package

    pk = Package(raw)
    names = pk.imported_package_names()
    refs = [i for i, ref in enumerate(pk.imports)
            if ref >> 62 == 2 and import_path(pk, -i-1) == original]
    if names.count(original) != 1 or target in names or len(refs) != 1:
        raise ValueError("Unexpected grass material dependency.")
    changed = rename_package(raw, lambda n: target if n == original else n)
    saved = Package(changed)
    i = refs[0]
    slot = saved.imports[i] & 0xffffffff
    actual, = struct.unpack_from('<Q', saved.d, saved.imported_hashes_off+8*slot)
    if (saved.name != pk.name or len(changed) != len(raw) or saved.imports != pk.imports
            or saved.imported_package_names() != [target if n == original else n for n in names]
            or import_path(saved, -i-1) != target or actual != public_hash
            or saved.d[saved.header_size:] != raw[pk.header_size:]
            or rename_package(changed, lambda n: original if n == target else n) != raw):
        raise ValueError("The grass cell did not round trip.")
    return changed


def same_cover(previous, current):
    """A changed tree can affect grass in a different cell, including on deletion."""
    from forest_canopy import SLOTS
    from forest_grass import TUNING
    from native_foliage import overrides
    assets = set(SLOTS)
    assets.update(k for k, (_, target) in overrides(False, True).items() if target in TUNING)

    def cover(doc):
        return [p for p in doc.get('added', ()) if p.get('asset') in assets]

    return cover(previous) == cover(current)


def apply(game, level, records, outputs, ground_art, *, pavement=False):
    """Full forest builds only. Call after grass fitting and before packaging."""
    import forest_canopy
    import forest_grass
    from native_foliage import mesh_corners, overrides

    if game.build != '26756580' or not re.fullmatch(r'ContourLidar[0-9a-f]{12}', level):
        raise ValueError("Unsupported canopy shade host.")
    sources = {forest_grass.destination(level, path): path for path in forest_grass.TUNING}
    expected = {mesh: forest_grass.destination(level, material)
                for mesh, (_, material) in overrides(False, True).items() if material in forest_grass.TUNING}
    paths = {item[0]: i for i, item in enumerate(outputs)}
    if len(paths) != len(outputs):
        raise ValueError("Duplicate output path in canopy shade.")
    grass, trees, batches = [], [], []
    prefix = 'acr/Content/Levels/'+level+'/_Generated_/'
    for record in records:
        mesh = record.get('mesh', '')
        tree = mesh in forest_canopy.SLOTS and '/Trees/' in mesh
        old = record.get('material_override')
        if mesh in expected and expected[mesh] != old:
            raise ValueError("Expected an unmodified local grass material.")
        if not tree and mesh not in expected:
            continue
        i = paths.pop(prefix+record['copy_id']+'.umap', None)
        if i is None:
            raise ValueError("Missing or duplicate canopy cell.")
        xyz, scales = _pivots(outputs[i][1], record, level)
        if tree:
            height = mesh_corners(mesh)[:, 2].max()/100.*scales
            trees.append(np.column_stack((xyz, height)))
        else:
            grass.append(xyz)
            batches.append((i, record, old))
    counts = np.array([len(p) for p in grass], dtype=int)
    report = dict(tree_count=sum(map(len, trees)), grass_count=int(counts.sum()),
                  gains=list(GAINS), changed_cells=0, changed_instances=0, new_materials=0)
    if not trees or not grass:
        return report
    points = np.concatenate(grass)
    estimates = shade(np.concatenate(trees), points)
    grades = levels(points, counts, estimates)
    variants, additions, edits = {}, {}, []
    for (i, record, old), grade in zip(batches, grades, strict=True):
        if not grade:
            continue
        key = old, int(grade)
        if key not in variants:
            target, public_hash, art = _variant(game, level, sources[old], grade, ground_art, pavement=pavement)
            if art.keys() & (ground_art.keys() | additions.keys()):
                raise ValueError("Duplicate canopy shade material.")
            additions.update(art)
            variants[key] = target, public_hash
        target, public_hash = variants[key]
        path, raw, shaders, suffix = outputs[i]
        updated = _bind(raw, old, target, public_hash)
        edits.append((i, record, target, (path, updated, shaders, suffix)))
    report.update(changed_cells=len(edits), changed_instances=int(counts[grades != 0].sum()),
                  new_materials=len(additions),
                  instances_by_grade=np.bincount(np.repeat(grades, counts), minlength=len(GAINS)).tolist())
    # Commit only after every new material and cell has passed readback.
    for i, record, target, item in edits:
        outputs[i] = item
        record['material_override'] = target
    ground_art.update(additions)
    return report
