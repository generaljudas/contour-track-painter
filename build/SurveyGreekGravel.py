"""Measure stock Greek road, shoulder and terrain usage. Outputs statistics only."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import struct
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
sys.path.insert(1, str(Path(__file__).resolve().parent))
import project
import assets
import AuditGround as ground
from native import import_path
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package

LEVELS = ('GreeceS3Elatia', 'GreeceS4Loutraki')
SPLIT = re.compile(r'/Game/Environments/(GreeceS3Elatia|GreeceS4Loutraki)/GeneratedSplits/'
                   r'SM_\1Track(\d+)_(Road|Terrain)_(\d+)$')


def name(path):
    return path.rsplit('/', 1)[-1]


def cell(path):
    """Inspect all cell import tables, then read bodies only for relevant placements."""
    game = project.game()
    args = game.index[path]
    raw = game.read_entry(*args, prefix=65536)
    size, = struct.unpack_from('<I', raw, 4)
    if size > len(raw):
        raw = game.read_entry(*args, prefix=size)
    header = Package(raw)
    imported = header.imported_package_names()
    refs = {i for i, p in enumerate(imported) if SPLIT.fullmatch(p)}
    result = dict(cell=name(path), decals=sorted(name(s) for s in imported if 'Tiremarks' in s),
                  placements=[], unresolved=[])
    if not refs:
        return result
    pk = Package(game.read(path))
    candidates = {-(i+1): import_path(pk, -(i+1)) for i, v in enumerate(pk.imports)
                  if v >> 62 == 2 and ((v >> 32) & 0x3fffffff) in refs}
    for e in pk.exports:
        if not e.name.startswith(('Road_', 'Terrain_', 'StaticMeshComponent')):
            continue
        data = pk.export_bytes(e)
        if not data:
            continue
        r = Reader(data)
        fields, _ = r.header_full()
        if not fields or fields[0] != 4:
            continue
        ref = r.i32()
        if ref not in candidates:
            continue
        record = dict(mesh=name(candidates[ref]), fields=fields)
        if 42 in fields:
            # On this build, two flags and a float precede the material array.
            if fields[:5] == [4, 20, 22, 36, 42]:
                r.raw(6)
                n = r.u32()
                if not 0 <= n <= 16:
                    raise ValueError('Unexpected material count on ' + record['mesh'])
                record['overrides'] = [import_path(pk, v) if v < 0 else v for v in
                                       (r.i32() for _ in range(n))]
            else:
                record['unknown_layout'] = True
        result['placements'].append(record)
    found = {p['mesh'] for p in result['placements']}
    result['unresolved'] = sorted(name(imported[i]) for i in refs if name(imported[i]) not in found)
    return result


def survey_cells():
    paths = sorted(f for f in project.game().index if f.endswith('.umap')
                   and any(f.startswith('acr/Content/Levels/'+level+'/') or
                           f == 'acr/Content/Levels/'+level+'.umap' for level in LEVELS))
    def report(path):
        try:
            return dict(level=path.split('/')[3].split('.')[0], **cell(path))
        except Exception as error:
            return dict(cell=name(path), error=str(error))
    with ThreadPoolExecutor(max_workers=4) as workers:
        return list(workers.map(report, paths))


def quantile(x):
    return np.quantile(x, [0, .05, .5, .95, 1], axis=0).round(6).tolist()


def section_role(path):
    if 'GravelRoadside' in path:
        return 'shoulder'
    if name(path) in ('MI_ElatiaGravel1', 'MI_LoutrakiGravel1'):
        return 'lane'
    if 'TerrainMatBlend' in path:
        return 'ground'
    return 'other'


def fit_counts(uv):
    """Count matches to the candidate Greek UV1 packing, including whole repeats."""
    delta = uv[:, 2:4] - uv[:, :2]*.5 - [.25, .5]
    equal = abs(delta - np.rint(delta)) <= .002
    return dict(lateral=int(equal[:, 0].sum()), along=int(equal[:, 1].sum()),
                paired=int(equal.all(axis=1).sum()))


def local_periods(points, uv, faces):
    """Physical length of one repeat along a constant-U0 line on each triangle."""
    d = uv[faces[:, 1:], :2] - uv[faces[:, :1], :2]
    dx = points[faces[:, 1:]] - points[faces[:, :1]]
    det = d[:, 0, 0]*d[:, 1, 1] - d[:, 1, 0]*d[:, 0, 1]
    valid = abs(det) > 1.e-9
    along = d[:, :1, 0]*dx[:, 1] - d[:, 1:, 0]*dx[:, 0]
    metres = np.linalg.norm(along[valid], axis=1) / abs(det[valid]) / 100.
    return quantile(metres) if metres.size else None


def measure(path, placed):
    """Read all LOD0 UV sets. The preview reader normally keeps just two."""
    mesh = assets.native_mesh(path)
    _, data, lod, *_ = assets.mesh(path)
    offset = lod.pos_off + lod.n*12
    count, = struct.unpack_from('<I', data, offset+2)
    stride, total = struct.unpack_from('<II', data, offset+26+8*lod.n)
    if stride not in (4, 8) or total != count*lod.n:
        raise ValueError('Incompatible UV buffer on '+path)
    uv = np.frombuffer(data, '<f'+str(stride//2), total*2, offset+34+8*lod.n)
    uv = uv.reshape(lod.n, count*2).astype(float)
    # Section order can differ from material slot order.
    start = data.rfind(b'\x05\x08', 0, lod.pos_off-18)
    overrides = placed['overrides']
    level, tile, kind, split = SPLIT.fullmatch(path).groups()
    item = dict(level=level, tile=tile, category=kind, split=split, mesh=name(path),
                uv_sets=count, float_bits=stride*4, sections=[], joins=[])
    sets = defaultdict(list)
    for i, part in enumerate(mesh['sections']):
        slot, = struct.unpack_from('<I', data, start+6+i*40)
        effective = overrides[slot] if slot < len(overrides) else 0
        if effective and not isinstance(effective, str):
            raise ValueError('Unknown override '+path)
        material = effective or part['material']
        role = section_role(material)
        faces = part['faces']
        ids = np.unique(faces)
        sets[role].append(ids)
        obs = dict(slot=slot, assigned=material, default=part['material'], role=role,
                   vertices=len(ids), triangles=len(faces))
        item['sections'].append(obs)
        if role not in ('shoulder', 'lane'):
            continue
        u = uv[ids]
        col = mesh['colors'][ids]
        face_v = uv[faces, 1]
        span = np.ptp(face_v, axis=1)
        flat = np.ptp(face_v.astype('<f2'), axis=1) == 0
        obs.update(uv=quantile(u), packing=fit_counts(u),
                   period_m=local_periods(mesh['vertices'], uv, faces),
                   out_of_unit=int(((u[:, 2] < -.002) | (u[:, 2] > 1.002)).sum()),
                   lateral_fit=int((abs(u[:, 2]-.5*u[:, 0]-.25) <= .002).sum()),
                   along_fit=int((abs(u[:, 3]-.5*u[:, 1]-.5) <= .002).sum()),
                   flat32=int((span == 0).sum()), lost16=int((flat & (span > 0)).sum()),
                   u0_in_unit=int(((u[:, 0] >= -.002) & (u[:, 0] <= 1.002)).sum()),
                   color_count=len(np.unique(col)),
                   bgra=quantile(np.column_stack([(col >> k) & 255 for k in (0, 8, 16, 24)])))
        if count >= 5:
            obs['v2_plus_v4'] = quantile(u[:, 5]+u[:, 9])
            obs['v2_v4_correlation'] = (round(float(np.corrcoef(u[:, 5], u[:, 9])[0, 1]), 5)
                                        if u[:, [5, 9]].std(axis=0).min() > 1.e-6 else None)
    if sets['lane'] and sets['shoulder']:
        a, b = [np.unique(np.concatenate(sets[k])) for k in ('lane', 'shoulder')]
        distance, near = cKDTree(mesh['vertices'][a]).query(mesh['vertices'][b])
        inner = distance < .01
        outer = abs(uv[b, 0]-1.) < .01
        if inner.any():
            x, y = a[near[inner]], b[inner]
            delta = abs(uv[x]-uv[y])
            # UV1 uses the centre half of a tile on the road, then the
            # outside quarters on the two shoulders. Measure exceptions.
            u = uv[b, 2]
            pattern = abs(u - np.rint(u))
            residual = pattern - .25*(1. - uv[b, 0])
            item['joins'].append(dict(pairs=len(x), matching_uv=(delta < .002).sum(axis=0).tolist(),
                                      strip=len(b), quarter_fit=int((abs(residual) < .002).sum()),
                                      near_center=int((pattern > .252).sum()),
                                      outside_edge=int(outer.sum()),
                                      outer_integer=int((pattern[outer] < .005).sum()),
                                      inner_quarter=int((abs(pattern[inner]-.25) < .005).sum()),
                                      same_normal=int((mesh['normals'][x] == mesh['normals'][y]).all(axis=1).sum()),
                                      inner_u=quantile(uv[y][:, [0, 2]]),
                                      outer_u=quantile(uv[b[outer], 2]) if outer.any() else None,
                                      width_m=quantile(distance[outer]/100) if outer.any() else None))
    return item


def survey_meshes(cells):
    placements = {}
    for row in cells:
        if row.get('error') or row.get('unresolved'):
            raise ValueError('Unresolved cell '+row['cell'])
        for p in row['placements']:
            if p['mesh'] in placements or 'overrides' not in p:
                raise ValueError('Ambiguous placement '+p['mesh'])
            placements[p['mesh']] = p
    paths = sorted('/Game/'+f[12:-7] for f in project.game().index
                   if f.endswith('.uasset') and SPLIT.fullmatch('/Game/'+f[12:-7]))
    if not paths or set(map(name, paths)) != set(placements):
        raise ValueError('Stock inventory differs from placed mesh inventory.')
    assets.catalog()
    with ThreadPoolExecutor(max_workers=4) as workers:
        return list(workers.map(lambda path: measure(path, placements[name(path)]), paths))


def material_report(path):
    """Read named references and known switches. Never infer shader code from a name."""
    pk = ground.material(path)
    config = dict(imports=sorted(pk.imported_package_names()), textures={}, switches={})
    if section_role(path) in ('shoulder', 'ground'):
        config['tile'] = ground.inputs(path)
        return config
    for key in ('IdealTrajectory_UseNewTrajectoryData', 'IdealTrajectory_UseTextureMask',
                'MacroFeatures_UsesTrajectoryUV', 'RoadHeight_UseTrajectoryUV',
                'IsTrim', 'ExternalBlending', 'ExternalBlendingUsesNoiseMask'):
        if key in pk.names:
            body, p = ground.parameter(pk, key)
            if body[p] not in (0, 1):
                raise ValueError('Unexpected switch '+key)
            config['switches'][key] = bool(body[p])
    for key in [f'Layer{i}_BaseColor' for i in range(1, 4)] + ['Material1Color']:
        if key in pk.names:
            body, p = ground.parameter(pk, key)
            config['textures'][key] = import_path(pk, struct.unpack_from('<i', body, p)[0])
    return config


def survey_materials(meshes):
    paths = {s['assigned'] for m in meshes for s in m['sections'] if s['role'] != 'other'}
    for level in LEVELS:
        paths.add(f'/Game/Environments/{level}/GravelMaterial/MI_{level[8:]}Gravel1RoadsideParent')
    with ThreadPoolExecutor(max_workers=4) as workers:
        return dict(zip(sorted(paths), workers.map(material_report, sorted(paths)), strict=True))


def totals(meshes, materials, cells, level):
    selected = [m for m in meshes if m['level'] == level]
    roads = [m for m in selected if m['category'] == 'Road']
    gravel = [s for m in roads for s in m['sections'] if s['role'] == 'lane']
    joins = [j for m in roads for j in m['joins']]
    widths = [j['width_m'][2] for j in joins if j['width_m']]
    road_slots = [s for m in roads for s in m['sections']]
    cell_rows = [r for r in cells if r['level'] == level]
    tile = {p: tuple(sorted(v['tile'].items())) for p, v in materials.items()
            if level in p and 'tile' in v}
    shoulders = [p for p in tile if section_role(p) == 'shoulder']
    grounds = [p for p in tile if section_role(p) == 'ground']
    matches = {p: [q for q in grounds if tile[q] == tile[p]] for p in shoulders}
    return dict(maps=len(cell_rows), roads=len(roads), terrain=len(selected)-len(roads),
                mesh_formats=Counter(f"{m['uv_sets']}x{m['float_bits']}" for m in roads),
                main_materials=Counter(name(o['assigned']) for o in gravel),
                lane_vertices=sum(o['vertices'] for o in gravel),
                lane_packing={k: sum(o['packing'][k] for o in gravel) for k in ('lateral', 'along', 'paired')},
                road_section_overrides=sum(o['assigned'] != o['default'] for o in road_slots),
                lane_color_counts=quantile([o['color_count'] for o in gravel]),
                join_counts={k: sum(j[k] for j in joins) for k in
                             ('pairs', 'same_normal', 'strip', 'quarter_fit', 'inner_quarter',
                              'near_center', 'outside_edge', 'outer_integer')},
                widths=quantile(widths), paired_tiles=matches,
                tyre_decal_maps=sum(bool(r['decals']) for r in cell_rows),
                decal_references=Counter(x for r in cell_rows for x in r['decals']))


def assemble(cells, meshes, materials):
    return dict(build=project.game().build,
                statistics={level: totals(meshes, materials, cells, level) for level in LEVELS},
                maps=cells, meshes=meshes, materials=materials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New JSON report outside the game directory')
    args = parser.parse_args()
    game = project.game()
    output = args.output.resolve()
    if output.exists() or output.is_relative_to(game.paks.resolve().parents[2]):
        parser.error('Choose a new report file outside the game folder.')
    cells = survey_cells()
    meshes = survey_meshes(cells)
    materials = survey_materials(meshes)
    report = assemble(cells, meshes, materials)
    data = json.dumps(report, indent=2, allow_nan=False)
    with output.open('x', encoding='utf-8') as f:
        f.write(data+'\n')
    print(f"Read {len(cells)} maps, {len(meshes)} meshes and {len(materials)} materials.")


if __name__ == '__main__':
    main()
