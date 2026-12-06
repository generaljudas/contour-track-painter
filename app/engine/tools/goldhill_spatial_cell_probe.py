"""Offline spatial-grid experiment for the scenery-only cell candidate."""
import json
import math
import struct

from host import ROOT, load_reader
from stage import save

BASE = ROOT/'out/GoldHillStreamedBakeProbe'
SCENERY = ROOT/'out/GoldHillSceneryCellProbe'
OUTPUT = ROOT/'out/GoldHillSpatialCellProbe'


def grid_coordinate(x, y, cell_size=35000., side=32):
    ix, iy = math.floor(x/cell_size)+side//2, math.floor(y/cell_size)+side//2
    if not (0 <= ix < side and 0 <= iy < side):
        raise ValueError('Position outside the observed level-zero grid')
    return ix+side*iy


def main():
    load_reader()
    from stagegen.build.writers import _hdr_for
    from stagegen.build.wp_hash import CELLDATA_SIZES, _write_levels, read_grid
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    pk = Package((BASE/'main-probe.umap').read_bytes())
    old = json.loads((BASE/'audit.json').read_text())
    scene = json.loads((SCENERY/'audit.json').read_text())
    cell = next(i for i,e in enumerate(pk.exports) if e.name == old['copy_id'])
    metadata, = [i for i,e in enumerate(pk.exports) if e.outer == cell and
                 e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')]
    grid, = [i for i,e in enumerate(pk.exports) if e.name.startswith('WorldPartitionRuntimeSpatialHash_')]
    grid_body = pk.export_bytes(pk.exports[grid])
    levels,begin,end,_ = read_grid(grid_body)
    checked = 0
    for key, group in levels[0].mapping:
        for ref in levels[0].layer_cells[group]:
            children = [e for e in pk.exports if e.outer == ref-1 and
                        e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')]
            if len(children) != 1:
                raise ValueError('Unexpected stock cell metadata')
            r = Reader(pk.export_bytes(children[0]))
            fields = r.header()
            if 0 not in fields:
                raise ValueError('Stock level-zero cell lacks position')
            x,y,_ = struct.unpack('<3d',r.raw(24))
            if grid_coordinate(x,y) != key:
                raise ValueError('Observed grid-coordinate formula does not match stock')
            checked += 1
    low,high = scene['local_bounds_cm']
    cx,cy = (low[0]+high[0])/2,(low[1]+high[1])/2
    key = grid_coordinate(cx,cy)
    ref = cell+1
    found = sum(ref in group for lv in levels for group in lv.layer_cells)
    if found != 1:
        raise ValueError('Unexpected cloned cell grid membership')
    for lv in levels:
        for group in lv.layer_cells:
            if ref in group:
                group.remove(ref)
    lookup = dict(levels[0].mapping)
    if key not in lookup:
        lookup[key] = len(levels[0].layer_cells)
        levels[0].layer_cells.append([])
        levels[0].mapping.append((key,lookup[key]))
    levels[0].layer_cells[lookup[key]].append(ref)
    original_meta = pk.export_bytes(pk.exports[metadata])
    r = Reader(original_meta)
    fields = r.header()
    vals = {f:r.raw(CELLDATA_SIZES[f]) for f in fields}
    if 4 not in vals:
        raise ValueError('No grid name in copied cell')
    gx = (math.floor(cx/35000)+.5)*35000
    gy = (math.floor(cy/35000)+.5)*35000
    content = struct.pack('<6d',*low,*high)+b'\x01'
    new_meta = (_hdr_for([0,1,2,4])+struct.pack('<3d',gx,gy,0.)+
                struct.pack('<f',17500.)+content+vals[4]+original_meta[r.p:])
    rewritten = rewrite_package(pk,{grid:grid_body[:begin]+_write_levels(levels)+grid_body[end:],
                                    metadata:new_meta})
    verify = Package(rewritten)
    again,_,_,_ = read_grid(verify.export_bytes(verify.exports[grid]))
    locations = [(i,key2) for i,lv in enumerate(again) for key2,idx in lv.mapping
                 if ref in lv.layer_cells[idx]]
    if locations != [(0,key)]:
        raise ValueError('Incorrect readback membership')
    OUTPUT.mkdir(parents=True,exist_ok=True)
    (OUTPUT/'spatial-main-offline.umap').write_bytes(rewritten)
    save(OUTPUT/'audit.json',dict(build=old['build'],stock_level_zero_records_checked=checked,
         cell_id=old['copy_id'],grid_cell_size_cm=35000,grid_coordinate=key,
         grid_center_cm=[gx,gy,0],actual_foliage_bounds_cm=[low,high],
         membership=locations,grid_metadata_reopened=True,
         limitation='Offline grid test only. Actor lifecycle, scenery visibility, culling and streaming are not tested in ACR.'))
    print(f'Checked {checked} stock grid records; moved the candidate to level-zero coordinate {key}.')
    print('Offline only: game streaming and actor lifecycle remain unverified.')


if __name__ == '__main__':
    main()
