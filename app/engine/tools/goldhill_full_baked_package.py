"""Package the full baked forest using spatial cells and memory-mapped inputs."""
import hashlib
import json
import math
import mmap
import struct
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import digest,validate_root
from goldhill_bend import EXTENSIONS,FORWARD_PATH,MAP
from goldhill_forest_test import LEVEL
from goldhill_full_forest_probe import SOURCE as BACKUP,WORLD as OLD_WORLD
from goldhill_spatial_cell_probe import grid_coordinate
from host import FORWARD,LOCAL,REMIX,ROOT,StageFiles,load_reader,prepare_decoder
from lidar_old_fall_replan import read_plan
from menu_swap import require_file
from scene import fingerprint
from stage import save

TARGET='goldhill-full-baked'
OUTPUT=ROOT/'out/GoldHillFullBaked'
SOURCE=OUTPUT/'deploy'
WORLD='pakchunk99-CreatorGoldHillFullBaked_23_P'
OLD=tuple(OLD_WORLD+x for x in EXTENSIONS)
NEW=tuple(WORLD+x for x in EXTENSIONS)
CELLS=OUTPUT/'cells'


def baseline():
    token,plan=read_plan('goldhill-full-forest-probe')
    if token!='e7deb92f3e42bf87':raise ValueError('Expected the installed Forest Test probe')
    return plan,plan['retain']|plan['actions']['install']


def spatial_main(data,records):
    from stagegen.build.wp_dup import duplicate_cells
    from stagegen.build.wp_hash import CELLDATA_SIZES,_write_levels,read_grid
    from stagegen.build.writers import _hdr_for
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package
    path='/Game/Levels/'+LEVEL
    raw=duplicate_cells(data,path,[(FORWARD,x['copy_id']) for x in records])
    pk=Package(raw)
    grid,=[i for i,e in enumerate(pk.exports) if e.name.startswith('WorldPartitionRuntimeSpatialHash_')]
    old=pk.export_bytes(pk.exports[grid])
    levels,a,b,range_offset=read_grid(old)
    if range_offset is None:raise ValueError('Grid has no configured loading range')
    loading_range=struct.unpack_from('<f',old,range_offset)[0]
    original_mappings=dict(levels[0].mapping)
    changes={}
    export_by_name={}
    children_by_outer={}
    for idx, entry in enumerate(pk.exports):
        export_by_name.setdefault(entry.name, []).append(idx)
        if entry.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_'):
            children_by_outer.setdefault(entry.outer, []).append(idx)
    # duplicate_cells places each copy alongside Forward. Keep selected trees
    # there with the route, moving only local detail to the level-zero grid.
    by_id={r['copy_id']:export_by_name.get(r['copy_id'], []) for r in records}
    if len(by_id)!=len(records) or any(len(ids)!=1 for ids in by_id.values()):
        raise ValueError('Duplicate or missing generated cell identities')
    new_refs={by_id[r['copy_id']][0]+1 for r in records if not r.get('stream_with_route')}
    for level in levels:
        for group in level.layer_cells:
            seen=set(); kept=[]
            for ref in group:
                if ref in new_refs and ref not in seen:seen.add(ref)
                else:kept.append(ref)
            group[:]=kept
    mapping=dict(levels[0].mapping)
    for rec in records:
        if rec.get('stream_with_route'):
            continue
        cell,=export_by_name.get(rec['copy_id'], [])
        meta,=children_by_outer.get(cell, [])
        lo,hi=rec['bounds_cm']
        x,y=(lo[0]+hi[0])/2,(lo[1]+hi[1])/2
        key=grid_coordinate(x,y)
        ref=cell+1
        if key not in mapping:
            mapping[key]=len(levels[0].layer_cells)
            levels[0].layer_cells.append([])
            levels[0].mapping.append((key,mapping[key]))
        levels[0].layer_cells[mapping[key]].append(ref)
        prior=pk.export_bytes(pk.exports[meta])
        reader=Reader(prior)
        vals={f:reader.raw(CELLDATA_SIZES[f]) for f in reader.header()}
        if 4 not in vals:raise ValueError('Missing grid name')
        gx=(math.floor(x/35000)+.5)*35000
        gy=(math.floor(y/35000)+.5)*35000
        farthest=math.hypot(max(abs(lo[0]-gx),abs(hi[0]-gx)),
                            max(abs(lo[1]-gy),abs(hi[1]-gy)))
        if farthest>=loading_range:
            raise ValueError('Foliage extends beyond the grid loading radius')
        rec['max_distance_from_grid_center_m']=round(farthest/100,2)
        changes[meta]=(_hdr_for([0,1,2,4])+struct.pack('<3d',gx,gy,0.)+
            struct.pack('<f',17500.)+struct.pack('<6d',*lo,*hi)+b'\x01'+vals[4]+prior[reader.p:])
        rec['grid_coordinate']=key
    changes[grid]=old[:a]+_write_levels(levels)+old[b:]
    result=rewrite_package(pk,changes)
    check=Package(result)
    verified,_,_,_=read_grid(check.export_bytes(check.exports[grid]))
    memberships={}
    for n,l in enumerate(verified):
        for k,j in l.mapping:
            for ref in l.layer_cells[j]:memberships.setdefault(ref, []).append((n,k))
    for rec in records:
        ref,=export_by_name.get(rec['copy_id'], [])
        places=memberships.get(ref+1, [])
        if rec.get('stream_with_route'):
            forward,=export_by_name[FORWARD]
            if len(places)!=1 or places[0][0]!=len(verified)-1 or places!=memberships.get(forward+1):
                raise ValueError('Route tree streaming membership failed readback')
        elif places!=[(0,rec['grid_coordinate'])]:raise ValueError('Cell grid readback failed')
    if any(dict(verified[0].mapping).get(k)!=v for k,v in original_mappings.items()):
        raise ValueError('Stock level-zero mappings changed')
    return result


def build():
    load_reader();prepare_decoder()
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.build.wp_dup import copy_cell_package,new_cell_id
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from experiments import peak_mib

    started=time.perf_counter();base,owned=baseline();game=StageFiles();mods=validate_root(game.paks/'~mods')
    if game.build!=base['build'] or str(mods)!=base['destination']:raise ValueError('Unexpected installation')
    for n,r in owned.items():require_file(mods/n,r)
    for n in OLD:require_file(BACKUP/n,owned[n])
    scene=json.loads((ROOT/'out/GoldHillFullForest/scene.json').read_text())
    scene_audit=json.loads((ROOT/'out/GoldHillFullForest/scene-audit.json').read_text())
    if fingerprint(scene['instances'])!=scene_audit['scene_sha256']:
        raise ValueError('Full forest scene fingerprint changed')
    records=[]
    for i in range(math.ceil(4104.78/200)):
        path=CELLS/f'section-{i:03}.umap'; rec=json.loads((CELLS/f'section-{i:03}.json').read_text())
        if rec['build']!=game.build or path.stat().st_size!=rec['bytes']:raise ValueError('Stale cell '+str(i))
        expected=[p for p in scene['instances'] if i*200<=p['station_m']<(i+1)*200 and not 140<=p['station_m']<340]
        if rec['road_sha256']!=scene['road_sha256'] or rec['placements']!=len(expected):
            raise ValueError('Cell no longer matches the protected road or scene: '+str(i))
        if 'placements_sha256' in rec and rec['placements_sha256']!=fingerprint(expected):
            raise ValueError('Cell placement fingerprint differs: '+str(i))
        if 'sha256' in rec and digest(path)!=rec['sha256']:raise ValueError('Cell digest mismatch '+str(i))
        if 'copy_id' not in rec:
            old=json.loads((ROOT/'out/GoldHillSmallCellTransplant/audit.json').read_text())['copy_id']
            fixed=copy_cell_package(path.read_bytes(),'/Game/Levels/'+LEVEL,old,new_cell_id(FORWARD,1000+i))
            path.write_bytes(fixed); rec['copy_id']=new_cell_id(FORWARD,1000+i); rec['bytes']=len(fixed)
        if rec.get('actor_guid_seed')!=rec['copy_id']:
            from goldhill_full_baked_cell import unique_actor_guid
            fixed=unique_actor_guid(path.read_bytes(),rec['copy_id'])
            path.write_bytes(fixed);rec['actor_guid_seed']=rec['copy_id'];rec['bytes']=len(fixed)
        rec['sha256']=digest(path)
        save(CELLS/f'section-{i:03}.json',rec)
        records.append(rec)
    current=Container(str(mods/(OLD_WORLD+'.utoc')))
    main_path='acr/Content/Levels/'+LEVEL+'.umap'
    main=spatial_main(current.read(main_path),records)
    from forest_streaming import asset_refs
    main_pk=Package(main)
    for rec in records:
        e,=[e for e in main_pk.exports if e.name=='WorldPartitionLevelStreaming_'+rec['copy_id']]
        address,world,_=asset_refs(main_pk,e)
        if address!='/Game/Levels/'+LEVEL+'/_Generated_/'+rec['copy_id'] or world!=LEVEL:
            raise ValueError('Streaming reference does not resolve to its cell')
    old_header=current.read_entry(current.chunk_index[container_header_chunk_id(current.container_id)])
    old_store=ch.parse(old_header).entries
    template='acr/Content/Levels/'+LEVEL+'/_Generated_/ATOSV3YI4UW334006ZRI2A6K4.umap'
    template_id=struct.unpack_from('<Q',current.chunk_ids[current.files[template]])[0]
    shaders=old_store[template_id].shader_maps
    OUTPUT.mkdir(parents=True,exist_ok=True);SOURCE.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp, ExitStack() as stack:
        folder=Path(temp);cid=name_hash(WORLD);entries={};chunks=[]
        for path in sorted(current.files):
            idx=current.files[path]; data=main if path==main_path else current.read(path)
            chunk_id=current.chunk_ids[idx]; pid=struct.unpack_from('<Q',chunk_id)[0]
            if not path.endswith('.ubulk'):
                pk=Package(data)
                entries[pid]=ch.StoreEntry([ch.package_id(n) for n in pk.imported_package_names()],old_store[pid].shader_maps)
            chunks.append(ChunkIn(chunk_id,data,path))
        for rec in records:
            filename=CELLS/f"section-{rec['index']:03}.umap"
            file=stack.enter_context(filename.open('rb')); mm=stack.enter_context(mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ))
            pk=Package(mm); path='acr/Content/Levels/'+LEVEL+'/_Generated_/'+rec['copy_id']+'.umap'
            pid=ch.package_id(pk.name)
            if pk.name!='/Game/Levels/'+LEVEL+'/_Generated_/'+rec['copy_id'] or pid in entries:
                raise ValueError('Unexpected cell identity')
            if any(e.name.startswith(('BC_StartSequenceTrigger_C','BC_EndSequenceTrigger_C','RaceSector','RespawnPlanes')) for e in pk.exports):
                raise ValueError('Gameplay actor present in scenery cell')
            entries[pid]=ch.StoreEntry([ch.package_id(n) for n in pk.imported_package_names()],shaders)
            suffix=current.chunk_ids[current.files[template]][8:]
            chunks.append(ChunkIn(struct.pack('<Q',pid)+suffix,mm,path))
        chunks.append(ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries))))
        print(f'Writing {len(records)} spatial foliage cells and existing world packages.',flush=True)
        write_container(str(folder/WORLD),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
        archive=Container(str(folder/(WORLD+'.utoc')))
        if set(archive.files)!={c.path for c in chunks if c.path}:raise ValueError('Archive file list differs')
        for rec in records:
            path='acr/Content/Levels/'+LEVEL+'/_Generated_/'+rec['copy_id']+'.umap'
            actual=archive.read(path)
            with (CELLS/f"section-{rec['index']:03}.umap").open('rb') as f:
                expected=hashlib.file_digest(f,'sha256').digest()
            if hashlib.sha256(actual).digest()!=expected:raise ValueError('Cell readback failed: '+path)
        fwd=FORWARD_PATH.replace(MAP+'/', 'acr/Content/Levels/'+LEVEL+'/')
        if archive.read(fwd)!=current.read(fwd):raise ValueError('Forward gameplay cell changed')
        pk=Package(archive.read(fwd)); hashes={name:hashlib.sha256(read_spline_points(pk,name)[1].tobytes()).hexdigest()
            for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline')}
        for path in current.files:
            if path not in (main_path,fwd) and archive.read(path)!=current.read(path):raise ValueError('Existing world package changed: '+path)
        packages=sorted(archive.files)
        for n in NEW:(folder/n).replace(SOURCE/n)
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),baseline='e7deb92f3e42bf87',
              actions=dict(remove={n:owned[n] for n in OLD},install=incoming),
              retain={n:r for n,r in owned.items() if n not in OLD},packages=packages,
              menu=dict(tables_changed=0,variant=LEVEL+'FullForward'))
    token=fingerprint(plan)[:16];save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    lines=['# Gold Hill full baked forest','',f"Plan `{token}` for build `{game.build}`.",f"Destination `{mods}`.",'',
           'Replaces the Forest Test world. All six menu cards and other tracks remain; no menu tables change.',
           'Uses baked ACR foliage in 21 spatial cells and preserves the existing first 200 m. '
           'Cell runtime, draw distance, performance, tree collision and audio are unverified.','']
    for key,title in [('remove','Remove'),('install','Install')]:
        lines+=['## '+title,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f"| `{n}` | {r['bytes']:,} | `{r['sha256']}` |" for n,r in plan['actions'][key].items()];lines.append('')
    lines+=['## Restore','',f'`.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,cells=len(records),
         placements=sum(r['placements'] for r in records),sections=records,unchanged_forward_bytes=True,
         spline_sha256=hashes,other_existing_packages_unchanged=True,seconds=round(time.perf_counter()-started,2),
         peak_working_set_mib=peak_mib(),runtime='Not installed or tested in ACR'))
    print(f'Prepared full baked forest plan {token}.')


if __name__=='__main__':build()
