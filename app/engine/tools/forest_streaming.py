"""Audit and repair object paths of inactive World Partition streaming records."""
import json
import shutil
import struct
from pathlib import Path

from deployment import LOAD_FIX_NAMES, digest
from host import FORWARD, LEVEL, LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from menu_swap import require_file


STREAMING_PREFIX = 'WorldPartitionLevelStreaming_'


def asset_refs(package, export):
    data = package.export_bytes(export)
    suffix = '/_Generated_/'+export.name.removeprefix(STREAMING_PREFIX)
    # The imported Forward template serializes WorldAsset (two FNames
    # and an empty subpath) immediately before PackageNameToLoad. A blind
    # byte search can mistake an adjacent zero and a shifted level-name
    # index for another cell when the name table grows past 48k entries.
    forward = (len(data) == 111 and data[33:79] == b'PersistentLevel.WorldSettings.WorldPartition_0'
               and data[95:99] == bytes(4))
    offsets = []
    for offset in ((79, 99) if forward else range(len(data)-7)):
        index, number = struct.unpack_from('<II', data, offset)
        if not number and index < len(package.names) and package.names[index].endswith(suffix):
            offsets.append(offset)
    if len(offsets) != 2 or offsets[0]+16 > offsets[1]:
        raise ValueError(f'Unrecognized streaming asset references in {export.name}')
    path = package.mapped(*struct.unpack_from('<II', data, offsets[0]))
    load_path = package.mapped(*struct.unpack_from('<II', data, offsets[1]))
    if path != load_path:
        raise ValueError(f'WorldAsset and PackageNameToLoad differ in {export.name}')
    object_at = offsets[0]+8
    return path, package.mapped(*struct.unpack_from('<II',data,object_at)), object_at


def build_streaming_check():
    load_reader()
    prepare_decoder()
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.build.wp_hash import read_grid
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    game = StageFiles()
    failure = json.loads((LOCAL/'forest-load-swap-plan.json').read_text())
    if game.build != failure['build']:
        raise ValueError('Expected the same ACR build that stalled')
    source = ROOT/'out/ForestLoadFix'
    for name in LOAD_FIX_NAMES:
        require_file(source/name,failure['actions']['install'][name])
    original = Container(str(source/next(n for n in LOAD_FIX_NAMES if n.endswith('.utoc'))))
    size = sum(original.offlen[i][1] for i in original.files.values())
    if shutil.disk_usage(ROOT).free < size + 4*1024**2:
        raise ValueError(f'Insufficient space for roughly {size:,} bytes')
    main_path, = [p for p in original.files if p.endswith('.umap') and '/_Generated_/' not in p]
    stock = Package(game.read(LEVEL))
    level = Package(original.read(main_path))
    generated = {p.removeprefix('acr/Content/').removesuffix('.umap')
                 for p in original.files if '/_Generated_/' in p}
    stock_cells = {e.name:asset_refs(stock,e) for e in stock.exports
                   if e.name.startswith(STREAMING_PREFIX)}
    names = list(level.names)
    payloads = {}
    repaired = {}
    objects = [e for e in level.exports if e.name.startswith(STREAMING_PREFIX)]
    if {e.name for e in objects} != set(stock_cells):
        raise ValueError('The host and generated world have different streaming records')
    grid, = [e for e in level.exports if e.name.startswith('WorldPartitionRuntimeSpatialHash_')]
    grid_before = level.export_bytes(grid)
    levels, *_ = read_grid(grid_before)
    active = {level.exports[ref-1].name for lv in levels for group in lv.layer_cells for ref in group}
    if active != {FORWARD}:
        raise ValueError(f'Expected only the generated forward cell, got {active}')
    for index, export in enumerate(level.exports):
        if export.name not in stock_cells:
            continue
        path, name, offset = asset_refs(level, export)
        cell = export.name.removeprefix(STREAMING_PREFIX)
        if cell in active:
            if (path.removeprefix('/Game/') not in generated
                    or name != level.name.rsplit('/',1)[-1]):
                raise ValueError('Active cell does not resolve to the generated world')
            continue
        expected_path, expected_name, _ = stock_cells[export.name]
        if path != expected_path or 'acr/Content/'+path.removeprefix('/Game/')+'.umap' not in game.index:
            raise ValueError(f'Inactive cell package does not resolve: {path}')
        if name == expected_name:
            continue
        if expected_name not in names:
            names.append(expected_name)
        data = bytearray(level.export_bytes(export))
        struct.pack_into('<II',data,offset,names.index(expected_name),0)
        payloads[index] = data
        repaired[export.name] = dict(package=path,before=name,after=expected_name)
    if not repaired:
        raise ValueError('No inconsistent inactive streaming records found')
    revised = rewrite_package(level,payloads,names)

    stem = 'pakchunk99-CreatorForestStreamingCheck_9_P'
    cid = name_hash(stem)
    old_id = container_header_chunk_id(original.container_id)
    store = headers.parse(original.read_entry(original.chunk_index[old_id]))
    store.container_id = cid
    chunks = [ChunkIn(original.chunk_ids[i], revised if p==main_path else original.read(p), p)
              for p,i in original.files.items()]
    chunks.append(ChunkIn(container_header_chunk_id(cid),headers.build(store)))
    out = ROOT/'out/ForestStreamingCheck'
    out.mkdir(parents=True,exist_ok=True)
    template = (source/next(n for n in LOAD_FIX_NAMES if n.endswith('.pak'))).read_bytes()
    write_container(str(out/stem),cid,chunks,template)
    check = Container(str(out/(stem+'.utoc')))
    if set(check.files) != set(original.files) or any(check.read(c.path)!=c.data for c in chunks if c.path):
        raise ValueError('Streaming check archive readback failed')
    world = Package(check.read(main_path))
    for index, export in enumerate(world.exports):
        if export.name not in repaired:
            if world.export_bytes(export) != level.export_bytes(level.exports[index]):
                raise ValueError(f'Unexpected exported data change in {export.name}')
        else:
            path, name, _ = asset_refs(world,export)
            if (path,name) != (repaired[export.name]['package'],repaired[export.name]['after']):
                raise ValueError(f'Unresolved WorldAsset in {export.name}')
    report = dict(build=game.build, source_plan=failure['plan_id'], changed_package=main_path,
                  active=sorted(active), repairs=repaired,
                  files={p.name:digest(p) for p in out.glob(stem+'.*')})
    (out/'manifest.json').write_text(json.dumps(report,indent=2))
    print(f'Corrected {len(repaired)} inactive WorldAsset references; the active forward cell is unchanged.')
    print(f'Workspace diagnostic: {out}')
