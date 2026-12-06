"""Pair revision A's generated content with the field-tested Wales menu entry."""
import json
import shutil
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import ENTRY_NAMES, FOREST_MENU_NAMES, NAMES, RECEIPT, digest, validate_root
from host import LOCAL, ROOT, discover, load_reader
from menu_swap import require_file
from scene import fingerprint


LEVEL_SLOT = 'ForestA/native'
MENU_SLOT = 'MenuEntry'
OUTPUT_SLOT = 'ForestMenu'

def set_sector_lengths(row, template, stations):
    """Update the three length floats in the Hafren forward sector array."""
    # Count, then three structs with [Length, SurfaceType, DegradationLevel].
    # The two references are 18-byte DB row handles as used by the table writer.
    prefix = struct.pack('<i', 3)
    header = b'\x00\x07'
    fields = 2+4+18+18
    size = len(prefix)+3*fields
    arrays = []
    for start in range(len(template)-size+1):
        if template[start:start+6] != prefix+header:
            continue
        offsets = [start+len(prefix)+i*fields for i in range(3)]
        if all(template[p:p+2] == header and template[p+6:p+8] == b'\x00\x05'
               and template[p+24:p+26] == b'\x00\x05' for p in offsets):
            arrays.append(bytes(template[start:start+size]))
    if len(arrays) != 1 or row.count(arrays[0]) != 1 or len(stations) != 4:
        raise ValueError('Expected the Hafren forward sector array and four ordered gates')
    raw = arrays[0]
    offset = row.index(raw)+len(prefix)+len(header)
    before, after = [], []
    for i, (start, end) in enumerate(zip(stations, stations[1:])):
        if end <= start:
            raise ValueError('Sector gates must be in driving order')
        p = offset+i*fields
        before.append(struct.unpack_from('<f',row,p)[0])
        struct.pack_into('<f',row,p,(end-start)/1000)
        after.append(struct.unpack_from('<f',row,p)[0])
    return before, after


def build_forest_menu():
    load_reader()
    from stagegen.build import container_header as headers, tables
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    build, paks = discover()
    mods = validate_root(paks/'~mods')
    forest_dir = ROOT/'out'/LEVEL_SLOT
    menu_dir = ROOT/'out'/MENU_SLOT
    out = ROOT/'out'/OUTPUT_SLOT
    forest_spec = json.loads((forest_dir/'manifest.json').read_text())
    menu_spec = json.loads((menu_dir/'manifest.json').read_text())
    receipt = json.loads(RECEIPT.read_text())
    if (build != forest_spec['build'] or build != menu_spec['build']
            or Path(receipt['destination']) != mods or receipt['files'] != menu_spec['files']):
        raise ValueError('Expected the verified Wales menu control and matching revision A build')
    if set(forest_spec['files']) != set(NAMES) or set(menu_spec['files']) != set(ENTRY_NAMES):
        raise ValueError('Unexpected input archives')

    outgoing = {}
    for folder, spec in [(forest_dir, forest_spec), (menu_dir, menu_spec)]:
        for name, sha in spec['files'].items():
            rec = dict(bytes=(folder/name).stat().st_size, sha256=sha)
            require_file(folder/name, rec)
            if folder == menu_dir:
                require_file(mods/name, rec)
                outgoing[name] = rec
    forest = Container(str(forest_dir/next(n for n in NAMES if n.endswith('.utoc'))))
    menu = Container(str(menu_dir/next(n for n in ENTRY_NAMES if n.endswith('.utoc'))))
    map_path = 'acr/Content/Levels/CreatorForestProbe.umap'
    level_key = 'CreatorForestProbe'
    tracks = tables.Table(Package(menu.read(tables.T_TRACKS)))
    track = tracks.row(menu_spec['alias'])
    stock_level, = menu_spec['level_handles']
    old_ref = b'\x00\x05'+tracks.fname('Levels')+tracks.fname(stock_level)
    new_ref = b'\x00\x05'+tracks.fname('Levels')+tracks.fname(level_key)
    if track.count(old_ref) != 1 or map_path not in forest.files:
        raise ValueError('Expected one stock level handle and the generated world')
    track[:] = track.replace(old_ref, new_ref)

    variant_table = tables.Table(Package(menu.read(tables.T_VARIANTS)))
    alias_variant = menu_spec['alias']+'FullForward'
    variant = variant_table.row(alias_variant)
    timed_km = (forest_spec['sector_stations_m'][-1]-forest_spec['sector_stations_m'][0])/1000
    if variant.count(struct.pack('<f', menu_spec['stock_km'])) != 1:
        raise ValueError('Expected one distance field in the copied forward variant')
    variant_table.set_float(variant, menu_spec['stock_km'], timed_km)

    level_table = tables.Table(Package(forest.read(tables.T_LEVELS)))
    level_path = '/Game/Levels/'+level_key
    if (level_path not in level_table.names
            or level_table.row(level_key)[10:18] != level_table.fname(level_path)):
        raise ValueError('Generated level row does not resolve to the generated world')
    menu_chunks = {path:(menu, menu.read(path)) for path in menu.files}
    menu_chunks.update({tables.T_TRACKS:(menu, tracks.build()),
                        tables.T_VARIANTS:(menu, variant_table.build()),
                        tables.T_LEVELS:(forest, forest.read(tables.T_LEVELS))})
    level_paths = set(forest.files)-set(menu_chunks)
    payload_bytes = sum(forest.offlen[forest.files[p]][1] for p in level_paths)
    if shutil.disk_usage(ROOT).free < payload_bytes + 4*1024**2:
        raise ValueError(f'Insufficient space for {payload_bytes:,} bytes of stage data')
    level_chunks = {path:(forest, forest.read(path)) for path in sorted(level_paths)}
    if len(level_chunks) != 4 or not any(p.endswith('BakedData.uasset') for p in level_chunks):
        raise ValueError('Expected the generated map, streaming cell, physics and pacenotes')

    # Carry across the import metadata and verify the uncompressed bytes on readback.
    parent_headers = {}
    for parent in (menu, forest):
        header = parent.read_entry(parent.chunk_index[container_header_chunk_id(parent.container_id)])
        parent_headers[parent] = headers.parse(header)
    template = (forest_dir/next(n for n in NAMES if n.endswith('.pak'))).read_bytes()
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        candidate = Path(temp)
        for names, packages in [(FOREST_MENU_NAMES, menu_chunks), (NAMES, level_chunks)]:
            stem = Path(names[0]).stem
            cid = name_hash(stem)
            store, chunks = {}, []
            for path, (parent, data) in packages.items():
                chunk = parent.chunk_ids[parent.files[path]]
                package_id = struct.unpack_from('<Q', chunk)[0]
                store[package_id] = parent_headers[parent].entries[package_id]
                chunks.append(ChunkIn(chunk, data, path))
            chunks.append(ChunkIn(container_header_chunk_id(cid),
                                  headers.build(headers.ContainerHeader(cid, store))))
            write_container(str(candidate/stem), cid, chunks, template)
            result = Container(str(candidate/(stem+'.utoc')))
            if (set(result.files) != set(packages)
                    or any(result.read(path) != data for path, (_,data) in packages.items())):
                raise ValueError('Split package readback failed')
            if packages is menu_chunks:
                actual_tracks = tables.Table(Package(result.read(tables.T_TRACKS)))
                actual_variants = tables.Table(Package(result.read(tables.T_VARIANTS)))
                alias = menu_spec['alias']
                old_variants = tables.Table(Package(menu.read(tables.T_VARIANTS)))
                old_tracks = tables.Table(Package(menu.read(tables.T_TRACKS)))
                if (actual_tracks.handles(actual_tracks.row(alias), 'Levels') != [level_key]
                        or actual_tracks.handles(actual_tracks.row(alias), 'TracksVariants') != [alias_variant]
                        or actual_tracks.row(alias) != old_tracks.row(alias).replace(old_ref, new_ref)
                        or actual_variants.row(alias_variant) != old_variants.row(alias_variant).replace(
                            struct.pack('<f', menu_spec['stock_km']), struct.pack('<f', timed_km))
                        or any(actual_tracks.row(key) != row for key,row in old_tracks.rows if key != alias)
                        or any(actual_variants.row(key) != row for key,row in old_variants.rows if key != alias_variant)):
                    raise ValueError('Expected generated level link and original distance marker')
        incoming = {}
        for name in sorted((*FOREST_MENU_NAMES, *NAMES)):
            path = candidate/name
            incoming[name] = dict(bytes=path.stat().st_size, sha256=digest(path))
            path.replace(out/name)

    plan = dict(build=build, destination=str(mods),
                actions={'remove':outgoing, 'install':incoming},
                restore_source='out/MenuEntry', install_source='out/ForestMenu',
                packages=sorted((*menu_chunks, *level_chunks)),
                label=menu_spec['label'], level=level_path,
                timed_km=timed_km, control_km=menu_spec['control_km'])
    token = fingerprint(plan)[:16]
    (LOCAL/'forest-menu-swap-plan.json').write_text(json.dumps(dict(plan_id=token,**plan),indent=2))
    print(f'Forest menu swap plan {token} on build {build} at {mods}')
    for action, records in plan['actions'].items():
        for name, rec in records.items():
            print(f'{action.upper():7} {name}  {rec["bytes"]:,} bytes')
