"""Build a sparse dense-shrub and simpler road-edge material comparison."""
import hashlib
import json
import math
import struct
import time

import numpy as np
from deployment import RECEIPT,digest,validate_root
from host import FORWARD,LOCAL,REMIX,StageFiles,load_reader,prepare_decoder
from scene import fingerprint
from stage import save
from switzerland_shrubland_cell import main as build_cell
from switzerland_shrubland_package import FINAL as BASE
from switzerland_shrubland_world import LEVEL_NAME,OUTPUT

TARGET='elatia-reference-bend'
STEM='pakchunk99-CreatorElatiaWitness_29_P'
NEW=tuple(STEM+x for x in ('.pak','.utoc','.ucas'))
SOURCE=LOCAL/'iteration'/TARGET/'deploy'
BACKUP=LOCAL/'iteration'/TARGET
MATERIAL='/Game/Props/Rocks/MI_GreElaGravelScatter'

def edge_material(data,game):
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.splines import read_spline_points
    from goldhill_scenery_cell_probe import strip_section
    from goldhill_bend_native import with_dependencies
    from native import add_materials,import_path
    original=Package(data)
    idx,=[i for i,e in enumerate(original.exports) if e.name=='MeshComponent' and
          original.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    before=original.export_bytes(original.exports[idx]);r=Reader(before);r.header_full();r.i32()
    count=r.u32();parts=[strip_section(r) for _ in range(count)]
    if count<4 or r.header()!=[0,1,2]:raise ValueError('Unexpected road component')
    r.raw(56);n=r.u32();table=r.p;refs=[r.i32() for _ in range(n)]
    if n!=count:raise ValueError('Unexpected material count')
    names=[import_path(original,x) for x in refs]
    expected=['/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1RoadsideParent',
              '/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaTerrainParent']
    if names[1:3]!=expected:raise ValueError('Unexpected shoulder or near-terrain materials')
    pk,added=add_materials(original,game,[MATERIAL]);pk=with_dependencies(pk,{idx:[added[MATERIAL]]})
    changed=bytearray(before)
    for j in (1,2):struct.pack_into('<i',changed,table+4*j,added[MATERIAL])
    result=rewrite_package(pk,{idx:bytes(changed)});reopened=Package(result)
    after=reopened.export_bytes(reopened.exports[idx]);rr=Reader(after);rr.header_full();rr.i32();n2=rr.u32()
    newer=[strip_section(rr) for _ in range(n2)]
    if n2!=count or any(before[a:b]!=after[c:d] for (a,b,_),(c,d,_) in zip(parts,newer,strict=True)):
        raise ValueError('Visual geometry changed')
    if any(reopened.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(reopened.exports) if i!=idx):
        raise ValueError('Unrelated gameplay export changed')
    splines={}
    for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
        a=read_spline_points(original,name)[1].tobytes();b=read_spline_points(reopened,name)[1].tobytes()
        if a!=b:raise ValueError('Gameplay spline changed: '+name)
        splines[name]=hashlib.sha256(a).hexdigest()
    return result,dict(original_materials=names[:4],changed_sections=[1,2],replacement=MATERIAL,
                       visual_section_hashes=[hashlib.sha256(before[a:b]).hexdigest() for a,b,_ in parts],
                       other_exports_unchanged=True,splines=splines,
                       caveat='Material behavior and visual improvement require an in-game test.')

def adjust_bounds(data,ident,bounds):
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.build.wp_hash import CELLDATA_SIZES,read_grid
    from stagegen.build.writers import _hdr_for
    from stagegen.build.zen_write import rewrite_package
    pk=Package(data);cell,=[i for i,e in enumerate(pk.exports) if e.name==ident]
    meta,=[i for i,e in enumerate(pk.exports) if e.outer==cell and e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')]
    body=pk.export_bytes(pk.exports[meta]);r=Reader(body);fields=r.header();values={f:r.raw(CELLDATA_SIZES[f]) for f in fields}
    centre=np.asarray(struct.unpack('<3d',values[0]));old=np.asarray(struct.unpack('<6d',values[2][:48])).reshape(2,3)
    new=np.asarray(bounds);lo=np.minimum(old[0],new[0]);hi=np.maximum(old[1],new[1])
    grid,=[e for e in pk.exports if e.name.startswith('WorldPartitionRuntimeSpatialHash_')]
    _,_,_,off=read_grid(pk.export_bytes(grid));load=struct.unpack_from('<f',pk.export_bytes(grid),off)[0]
    distance=np.linalg.norm(np.maximum(abs(lo[:2]-centre[:2]),abs(hi[:2]-centre[:2])))
    if distance>=load:raise ValueError('New foliage exceeds streaming radius')
    values[2]=struct.pack('<6d',*lo,*hi)+b'\x01'
    updated=_hdr_for(fields)+b''.join(values[f] for f in fields)+body[r.p:]
    out=rewrite_package(pk,{meta:updated});check=Package(out)
    if any(check.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(check.exports) if i!=meta):
        raise ValueError('Unrelated world export changed')
    return out,dict(previous_bounds_cm=old.tolist(),new_bounds_cm=[lo.tolist(),hi.tolist()],distance_m=distance/100)

def build():
    started=time.perf_counter();load_reader();prepare_decoder()
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    directory=LOCAL/'iteration'/TARGET
    change=json.loads((directory/'change.json').read_text());scene=json.loads((directory/'scene.json').read_text())
    road=json.loads((OUTPUT/'road.json').read_text())
    if fingerprint(road)!=change['road_sha256'] or fingerprint(scene['instances'])!=change['candidate_scene_sha256']:
        raise ValueError('Candidate or protected road changed')
    game=StageFiles();mods=validate_root(game.paks/'~mods');owner=json.loads(RECEIPT.read_text())
    if str(mods)!=owner['destination'] or any((mods/n).exists() for n in NEW):raise ValueError('Installation changed or overlay exists')
    source_name=BASE+'.utoc'
    if source_name not in owner['files']:raise ValueError('Base world is not managed')
    source=Container(str(mods/source_name));cell_dir=directory/'cells'
    build_cell(change['section'],directory/'scene.json',cell_dir)
    rec=json.loads((cell_dir/f"section-{change['section']:03}.json").read_text())
    old=json.loads((OUTPUT/'cells'/f"section-{change['section']:03}.json").read_text())
    if rec['copy_id']!=old['copy_id'] or rec['road_sha256']!=old['road_sha256']:raise ValueError('Scenery cell identity changed')
    main=f'acr/Content/Levels/{LEVEL_NAME}.umap';forward=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/{FORWARD}.umap'
    cell=f"acr/Content/Levels/{LEVEL_NAME}/_Generated_/{rec['copy_id']}.umap"
    prev={p:source.read(p) for p in (main,forward,cell)}
    if hashlib.sha256(prev[cell]).hexdigest()!=old['sha256']:raise ValueError('Installed cell differs from saved base')
    new_main,bounds=adjust_bounds(prev[main],rec['copy_id'],rec['bounds_cm'])
    new_forward,material=edge_material(prev[forward],game)
    new_cell=(cell_dir/f"section-{change['section']:03}.umap").read_bytes()
    updates={main:new_main,forward:new_forward,cell:new_cell}
    old_headers=ch.parse(source.read_entry(source.chunk_index[container_header_chunk_id(source.container_id)])).entries
    cid=name_hash(STEM);entries={};chunks=[];providers={}
    for path,data in updates.items():
        index=source.files[path];chunk=source.chunk_ids[index];pid=struct.unpack_from('<Q',chunk)[0];pk=Package(data)
        if ch.package_id(pk.name)!=pid:raise ValueError('Package identity changed')
        entries[pid]=ch.StoreEntry([ch.package_id(n) for n in pk.imported_package_names()],old_headers[pid].shader_maps)
        chunks.append(ChunkIn(chunk,data,path))
        providers[path]=dict(chunk_id=chunk.hex(),sha256=hashlib.sha256(prev[path]).hexdigest())
    chunks.append(ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries))))
    SOURCE.mkdir(parents=True,exist_ok=True)
    write_container(str(SOURCE/STEM),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    archive=Container(str(SOURCE/(STEM+'.utoc')))
    if set(archive.files)!=set(updates) or any(hashlib.sha256(archive.read(p)).digest()!=hashlib.sha256(d).digest() for p,d in updates.items()):
        raise ValueError('Sparse overlay readback failed')
    retained={n:dict(bytes=(mods/n).stat().st_size,sha256=h) for n,h in owner['files'].items()}
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),actions=dict(remove={},install=incoming),retain=retained,
              packages=sorted(updates),allowed_overlay=dict(providers={source_name:providers}),
              menu=dict(tables_changed=0,variant=LEVEL_NAME+'FullForward'))
    token=fingerprint(plan)[:16];save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    save(directory/'package-audit.json',dict(plan=token,counts=change['counts'],road_sha256=change['road_sha256'],
         material=material,bounds=bounds,cell_sha256=rec['sha256'],seconds=round(time.perf_counter()-started,2),
         caveat='Offline only: visual gaps, realistic appearance, load, collision and performance require game test.'))
    print(f'Prepared Elatia witness plan {token}; no game files changed.',flush=True)

if __name__=='__main__':build()
