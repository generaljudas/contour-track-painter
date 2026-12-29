"""Compare local mesh envelopes with the serialized stock and Contour HISM caches."""
import argparse
import csv
import json
import os
import struct
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PCG_CLASS = 5488987542189966468


def read_cache(body):
    from stagegen.extract.unversioned import Reader
    r = Reader(body)
    fields, _ = r.header_full()
    if fields[:6] != [2, 3, 4, 9, 10, 15]:
        raise ValueError('Unexpected stock header')
    n = r.u32()
    r.raw(n * 4)
    if r.u32() != n:
        raise ValueError('Built count')
    r.raw(48)
    if r.u8() != 1 or r.header() != [0, 1, 2]:
        raise ValueError('Missing box and sphere')
    bounds = bytes(r.raw(56))
    if r.u32() != n:
        raise ValueError('Rendered count')
    return n, bounds


def stock():
    import assets
    import mesh_bounds
    import native_foliage
    import project
    from stagegen.extract.zen import Package

    game = project.game()
    cls = native_foliage.template()[0].exports[1].class_index
    saved = {}
    totals = Counter()
    with (HERE / 'stock_pcg.csv').open(encoding='utf-8-sig') as f:
        worlds = list(csv.DictReader(f))
    for row in worlds:
        world = row['level']
        paths = sorted(p for p in game.index if p.startswith('acr/Content/Levels/' + world + '/_Generated_/')
                       and p.endswith('.umap'))
        counts = Counter(generated_packages=len(paths))
        for path in paths:
            pk = Package(game.read(path))
            imports = pk.imported_package_names()
            for e in pk.exports:
                if e.class_index != cls or not 0 <= e.outer < len(pk.exports):
                    continue
                owner = pk.exports[e.outer]
                if owner.class_index != PCG_CLASS or not owner.name.startswith(row['owners'] + '_'):
                    continue
                if not e.name.startswith('HISM_'):
                    raise ValueError('Unknown component naming convention')
                stem = e.name[5:].rsplit('_', 1)[0]
                model, = {s for s in imports if s.rsplit('/', 1)[-1] == stem}
                n, data = read_cache(pk.export_bytes(e))
                if saved.setdefault(model, data) != data:
                    raise ValueError('A mesh has more than one stock envelope')
                counts.update(components=1, slots=n)
        for k in ('generated_packages', 'components', 'slots'):
            if counts[k] != int(row[k]):
                raise ValueError(f'Different stock inventory for {world} / {k}')
        totals.update(counts)
        print(json.dumps(dict(world=world, **counts)), flush=True)

    for model, data in saved.items():
        shape = mesh_bounds.envelope(model)
        if data != shape.payload:
            raise ValueError(f'Mesh cache mismatch ({shape.source})')
        totals['matched_models'] += 1
        _, _, _, vertices, _ = assets.mesh(model)
        low, high = vertices.min(axis=0), vertices.max(axis=0)
        origin = (low + high) / 2
        radius = np.max(np.linalg.norm(vertices - origin, axis=1))
        computed = np.r_[origin, (high - low) / 2, radius]
        if np.max(np.abs(np.frombuffer(data, '<f8') - computed)) > 1e-5:
            totals['different_from_lod'] += 1
    print(json.dumps(totals), flush=True)


def catalog():
    import assets
    import mesh_bounds
    import project

    groups = {}
    totals = Counter()
    for path, asset in sorted(project.catalog().items()):
        if asset['group'] == 'Terrain' or not asset.get('available', True):
            continue
        counts = groups.setdefault(asset['group'], Counter())
        try:
            assets.mesh(path)
        except (KeyError, ValueError, IndexError, struct.error):
            source = 'no-static-lod'
        else:
            source = mesh_bounds.envelope(path).source
        counts[source] += 1
        totals[source] += 1
    print(json.dumps({'groups': groups, 'totals': totals}), flush=True)


def build(folder):
    from stagegen.extract.iostore import Container
    audit = json.loads((folder / 'audit.json').read_bytes())
    toc, = folder.glob('pakchunk99-ContourPaintLidar*.utoc')
    return audit, Container(str(toc))


def compare(before, after):
    old, prior = build(before)
    new, current = build(after)
    fields = ('level', 'project_sha256', 'painted_instances', 'omitted_placement_ids', 'replay_cameras')
    if old['omitted_placement_ids'] or any(new[k] != old[k] for k in fields):
        raise ValueError('Compare complete archives from the same frozen painting and camera layout')
    for key in ('records', 'course_cells'):
        counts = compare_groups(old[key], new[key], new['level'], prior, current)
        print(json.dumps({'source': key, **counts}), flush=True)


def compare_groups(before, after, level, prior, current):
    from mesh_bounds import envelope
    from stagegen.build.foliage import find_instances
    from stagegen.extract.zen import Package
    from VerifyInstanceBounds import inspect

    stats = Counter()
    allowed = {'bounds_cm', 'mesh_bounds_cache', 'max_distance_from_grid_center_m'}
    for a, b in zip(before, after, strict=True):
        keys = a.keys() | b.keys()
        if any(a.get(k) != b.get(k) for k in keys - allowed):
            raise ValueError('Changed placement identity, group, model or count')
        path = f"acr/Content/Levels/{level}/_Generated_/{b['copy_id']}.umap"
        raw = prior.read(path)
        saved = current.read(path)
        if b['component'] != 'HierarchicalInstancedStaticMeshComponent':
            if raw != saved:
                raise ValueError('Unexpected static change')
            stats['other'] += 1
            continue
        shape = envelope(b['mesh'])
        if shape.payload is None or b['mesh_bounds_cache'] != 'mesh':
            raise ValueError('Sample contains a model without a verified mesh cache')
        pk = Package(raw)
        body = pk.export_bytes(pk.exports[1])
        off, n = find_instances(body)
        count, cache = read_cache(body)
        mats, updated = inspect(saved, shape.corners, b['instances'], stats)
        if n != count or body[off:off+128*n] != mats.tobytes() or updated != shape.payload:
            raise ValueError('Transforms changed or wrong cache')
        prev = struct.unpack('<7d', cache)[-1]
        radius = struct.unpack('<7d', updated)[-1]
        stats['matched'] += int(cache == updated)
        stats['larger'] += int(prev > radius)
        stats['smaller'] += int(prev < radius)
        stats['over_five'] += int(prev > 5 * radius)
        stats['under_half'] += int(prev * 2 < radius)
        stats['different_boxes'] += int(a['bounds_cm'] != b['bounds_cm'])
        old_box, new_box = np.array(a['bounds_cm']), np.array(b['bounds_cm'])
        growth = np.r_[old_box[0] - new_box[0], new_box[1] - old_box[1]]
        if np.min(growth) < -1e-7:
            raise ValueError('Group coverage shrank')
        stats['max_growth_cm'] = max(stats['max_growth_cm'], float(np.max(growth)))
        delta = b['max_distance_from_grid_center_m'] - a['max_distance_from_grid_center_m']
        if not -.011 <= delta <= np.linalg.norm(np.maximum(growth[:3], growth[3:])) / 100 + .011:
            raise ValueError('Grid coverage changed beyond the updated bounds')
        stats['distance_changes'] += int(delta != 0)
        stats['max_distance_change_m'] = max(stats['max_distance_change_m'], round(delta, 2))
        stats['transforms'] += n
        stats['active'] += b['instances']
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=ROOT / 'app')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--catalog', action='store_true', help='Count readable mesh layouts by asset group')
    mode.add_argument('--compare', type=Path, nargs=2, metavar=('OLD_FOLDER', 'NEW_FOLDER'),
                        help='Check two completed local build folders instead of scanning the stock worlds')
    args = parser.parse_args()
    if not os.environ.get('CONTOUR_GAME_ROOT') or os.environ.get('CONTOUR_SETUP_STOCK_ONLY') == '1':
        parser.error('Set CONTOUR_GAME_ROOT for local read-only use outside Setup.')
    app = args.app.resolve()
    sys.path[:0] = [str(app), str(ROOT / 'build')]
    with tempfile.TemporaryDirectory(prefix='contour-mesh-check-') as temp:
        os.environ.update(LOCALAPPDATA=temp, CONTOUR_DATA=temp, ACR_STAGE_LAB=str(app / 'engine'),
                          CONTOUR_BUNDLED_ENGINE='1')
        for name in ('NODE_OPTIONS', 'NODE_PATH', 'ACR_OODLE_DLL'):
            os.environ.pop(name, None)
        import project  # noqa: F401  Set up the bundled Stage Lab imports.
        if args.compare:
            compare(*args.compare)
        elif args.catalog:
            catalog()
        else:
            stock()


if __name__ == '__main__':
    main()
