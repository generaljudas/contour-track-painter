"""Build an unchanged Hafren world under a new private level name for Free Practice diagnosis."""
from functools import lru_cache
from pathlib import Path
import hashlib
import shutil
import struct
import tempfile

import numpy as np

from deployment import digest
from host import BAKED, CELL, LEVEL, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder
from stage import lock_slot, save

LEVEL_NAME = 'CreatorGoldHillHostControl'
STEM = 'pakchunk99-'+LEVEL_NAME+'_9_P'
OUTPUT = ROOT/'out/LidarGoldHillHostControl'


def build():
    load_reader()
    prepare_decoder()
    from forest_streaming import STREAMING_PREFIX,asset_refs
    from lidar_native import BULK, NOTES, pack_world
    from native import path_name
    from stagegen.build import container_header as ch
    from stagegen.build.iostore_write import container_header_chunk_id
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    game=StageFiles()
    game.read=lru_cache(maxsize=200)(game.read)
    OUTPUT.mkdir(exist_ok=True,parents=True)
    if shutil.disk_usage(OUTPUT).free<450*1024**2:
        raise ValueError('Allow 450 MiB in the workspace for the control')
    with tempfile.TemporaryDirectory(prefix='host-',dir=OUTPUT) as tmp:
        base=Path(tmp)/STEM
        paths,archive=pack_world(game,LEVEL_NAME,{},base)
        entries=ch.parse(archive.read_entry(archive.chunk_index[container_header_chunk_id(archive.container_id)])).entries
        ids={ch.package_id(path_name(src)):ch.package_id(path_name(dst))
             for src,dst in paths.items() if src!=BULK}
        package_names={path_name(src):path_name(dst) for src,dst in paths.items() if src!=BULK}
        if set(entries)!=set(ids.values()) or len(ids)!=166 or len(archive.chunk_ids)!=168:
            raise ValueError('Private host package inventory differs from the 163-cell baseline')
        stock_headers={}
        public={}
        internal_imports=[]
        body_count=0
        package_refs=0
        for src,dst in paths.items():
            container,slot=game.index[src]
            if Path(container.utoc).parent.resolve()!=game.paks.resolve() or not Path(container.utoc).name.endswith('-Windows.utoc'):
                raise ValueError('Expected original game input for '+src)
            old=game.read(src)
            new=archive.read(dst)
            key=archive.chunk_ids[archive.files[dst]]
            new_id=ch.package_id(path_name(dst))
            if key!=struct.pack('<Q',new_id)+container.chunk_ids[slot][8:]:
                raise ValueError('Unexpected container chunk ID for '+dst)
            if src==BULK:
                if old!=new: raise ValueError('Host map companion changed')
                continue
            if container.utoc not in stock_headers:
                i=container.chunk_index[container_header_chunk_id(container.container_id)]
                stock_headers[container.utoc]=ch.parse(game.read_entry(container,i)).entries
            a,b=Package(old),Package(new)
            if a.name!=path_name(src) or b.name!=path_name(dst): raise ValueError('Wrong package name')
            # Check the entire serialized export data region including gaps/trailers,
            # as well as every export range, independently of the rename writer.
            if len(a.exports)!=len(b.exports) or old[a.header_size:]!=new[b.header_size:]:
                raise ValueError('Changed export payloads in '+dst)
            for x,y in zip(a.exports,b.exports):
                if (x.serial_offset,x.serial_size,x.outer,x.class_index,x.super_index,x.template_index,x.flags)!=(
                    y.serial_offset,y.serial_size,y.outer,y.class_index,y.super_index,y.template_index,y.flags):
                    raise ValueError('Changed export structure in '+dst)
            before=stock_headers[container.utoc][ch.package_id(a.name)]
            after=entries[new_id]
            if ([ids.get(x,x) for x in before.imports]!=after.imports or before.shader_maps!=after.shader_maps
                    or a.imports!=b.imports or [package_names.get(x,x) for x in a.imported_package_names()]!=b.imported_package_names()):
                raise ValueError('Changed import or shader mapping in '+dst)
            names=b.imported_package_names()
            for obj in b.imports:
                if obj>>62!=2: continue
                target=names[(obj>>32)&0x3fffffff]
                if target in package_names.values():
                    value,=struct.unpack_from('<Q',b.d,b.imported_hashes_off+8*(obj&0xffffffff))
                    internal_imports.append((target,value))
            public[b.name]={e.public_hash for e in b.exports if e.public_hash}
            body_count+=len(b.exports)
            package_refs+=len(after.imports)
        if any(value not in public[target] for target,value in internal_imports):
            raise ValueError('Unresolved private export import')
        main=Package(archive.read(paths[LEVEL]))
        stream=[asset_refs(main,e)[:2] for e in main.exports if e.name.startswith(STREAMING_PREFIX)]
        if len(stream)!=163 or len(set(stream))!=163: raise ValueError('Unexpected streaming grid')
        for path,obj in stream:
            pk=Package(archive.read('acr/Content/'+path[6:]+'.umap'))
            if pk.name!=path or obj!=LEVEL_NAME or obj not in {e.name for e in pk.exports}:
                raise ValueError('Broken private streamed world path')
        forward=Package(archive.read(paths[CELL]))
        centre=read_spline_points(forward,'CenterSpline')[1]/100
        length=float(np.linalg.norm(np.diff(centre,axis=0),axis=1).sum())
        files={p.name:{'sha256':digest(p),'bytes':p.stat().st_size} for p in sorted(Path(tmp).glob(STEM+'.*'))}
        report=dict(build=game.build,level=LEVEL_NAME,level_path=main.name,source=SOURCE,
                    source_read='original Steam stock IoStore archives only',export_payloads_byte_identical=body_count,
                    unchanged_gameplay_cell_export_payloads=len(forward.exports),private_package_store_entries=len(entries),
                    package_store_import_ids_checked=package_refs,private_hard_import_hashes_checked=len(internal_imports),
                    bulk_sha256=hashlib.sha256(archive.read(paths[BULK])).hexdigest(),streamed_worlds_resolved=len(stream),
                    centreline_m=length,source_forward_variant='Afon Bidno - Severn',geometry='stock Hafren South',
                    private_physics=path_name(paths[BAKED]),private_forward_notes=path_name(paths[NOTES]),
                    files=files,game_test='pending')
        for name in files: (Path(tmp)/name).replace(OUTPUT/name)
        save(OUTPUT/'host-audit.json',report)
    print(f'{LEVEL_NAME}: {body_count} unchanged export bodies, {len(stream)} resolved worlds, {length:.2f} m stock centreline')
    return report


if __name__=='__main__':
    lock_slot(OUTPUT)
    build()
