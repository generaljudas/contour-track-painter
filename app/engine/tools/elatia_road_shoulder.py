"""Extend the existing road shader onto the first shoulder, without moving geometry."""
import hashlib
import json
import struct
import time

import numpy as np
from deployment import RECEIPT,digest,validate_root
from host import FORWARD,LOCAL,REMIX,StageFiles,load_reader,prepare_decoder
from scene import fingerprint
from stage import save
from switzerland_shrubland_world import LEVEL_NAME
from switzerland_shrubland_package import FINAL as BASE
from elatia_witness_package import STEM as WITNESS
from elatia_soil_package import STEM as SOIL
from elatia_blonde_grass_package import STEM as BLONDE
from elatia_golden_package import STEM as GOLD

TARGET='elatia-road-shoulder'
STEM='pakchunk99-CreatorElatiaRoadShoulder_34_P'
NEW=tuple(STEM+x for x in ('.pak','.utoc','.ucas'))
SOURCE=LOCAL/'iteration'/TARGET/'deploy'
BACKUP=LOCAL/'iteration'/TARGET
ROAD='/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1'
EXTRA_PROVIDERS=()

def extended_uv(road_xyz,road_uv,shoulders):
    """Extend all four UV channels from each road edge onto adjacent shoulder rows."""
    n=len(road_xyz)
    if road_xyz.shape!=(n,7,3) or road_uv.shape!=(n,7,8) or shoulders.shape!=(2,n,2,3):
        raise ValueError('Unexpected road and shoulder row layout')
    result=np.empty((2,n,2,8),dtype='<f8')
    for side,edge,neighbor,inner,outer in ((0,0,1,1,0),(1,6,5,0,1)):
        edge_xyz=road_xyz[:,edge];inner_xyz=shoulders[side,:,inner]
        if np.max(np.linalg.norm(edge_xyz-inner_xyz,axis=1))>1e-5:raise ValueError('Shoulder no longer shares the road edge')
        delta=edge_xyz-road_xyz[:,neighbor];denom=(delta*delta).sum(axis=1)
        if np.any(denom<1e-8):raise ValueError('Degenerate road edge')
        ratio=((shoulders[side,:,outer]-inner_xyz)*delta).sum(axis=1)/denom
        result[side,:,inner]=road_uv[:,edge]
        result[side,:,outer]=road_uv[:,edge]+ratio[:,None]*(road_uv[:,edge]-road_uv[:,neighbor])
    return result

def attrs(section):
    from stagegen.extract.unversioned import Reader
    from stagegen.build.writers import _hdr_for
    r=Reader(section)
    if r.header_full()!=([0,1,2,4],[3]):raise ValueError('Unexpected section header')
    n=r.u32();at=r.p;fields=r.header();vh=_hdr_for(fields);th=_hdr_for([0],[1])
    if fields not in (list(range(6)),list(range(8))):raise ValueError('Unexpected vertex format')
    uv_count=2*(len(fields)-4)
    dtype=np.dtype([('vh',f'V{len(vh)}'),('position','<f8',(3,)),('normal','<f8',(3,)),
                    ('th',f'V{len(th)}'),('tangent','<f8',(3,)),('color','<u4'),('uv','<f8',(uv_count,))])
    records=np.frombuffer(section,dtype=dtype,count=n,offset=at)
    if np.any(records['vh']!=np.void(vh)) or np.any(records['th']!=np.void(th)):
        raise ValueError('Unexpected vertex headers')
    return records

def edit(data):
    from native import import_path
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.splines import read_spline_points
    from stagegen.build.writers import _hdr_for
    from stagegen.build.zen_write import rewrite_package
    from goldhill_scenery_cell_probe import strip_section
    pk=Package(data);idx,=[i for i,e in enumerate(pk.exports) if e.name=='MeshComponent' and
                          pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body=pk.export_bytes(pk.exports[idx]);r=Reader(body);r.header_full();r.i32();count_pos=r.p
    n=r.u32();parts=[strip_section(r) for _ in range(n)];end=r.p
    if r.header()!=[0,1,2]:raise ValueError('Unexpected component bounds')
    r.raw(56);table_count=r.p;count=r.u32();refs=[r.i32() for _ in range(count)];tail=r.p
    if count!=n or import_path(pk,refs[0])!=ROAD:raise ValueError('Road material changed')
    road=attrs(body[parts[0][0]:parts[0][1]]);shoulder=attrs(body[parts[1][0]:parts[1][1]])
    if len(road)%7 or len(shoulder)!=4*(len(road)//7):raise ValueError('Unexpected road/shoulder mesh layout')
    rows=len(road)//7;road_xyz=road['position'].reshape(rows,7,3)
    road_uv=road['uv'].reshape(rows,7,8);shoulder_xyz=shoulder['position'].reshape(2,rows,2,3)
    uv=extended_uv(road_xyz,road_uv,shoulder_xyz).reshape(-1,8)
    vh=_hdr_for(list(range(8)));th=_hdr_for([0],[1])
    dtype=np.dtype([('vh',f'V{len(vh)}'),('position','<f8',(3,)),('normal','<f8',(3,)),
                    ('th',f'V{len(th)}'),('tangent','<f8',(3,)),('color','<u4'),('uv','<f8',(8,))])
    verts=np.empty(len(shoulder),dtype=dtype);verts['vh']=np.void(vh);verts['th']=np.void(th)
    for field in ('position','normal','tangent'):verts[field]=shoulder[field]
    colors=road['color'].reshape(rows,7);verts['color']=np.stack([np.repeat(colors[:,0,None],2,axis=1),
                                                                 np.repeat(colors[:,6,None],2,axis=1)]).ravel()
    verts['uv']=uv
    oldpart=body[parts[1][0]:parts[1][1]];oldr=Reader(oldpart);oldr.header_full();oldr.u32()
    oldr.p+=len(shoulder)*shoulder.dtype.itemsize
    trailer=oldpart[oldr.p:]
    replacement=_hdr_for([0,1,2,4],[3])+struct.pack('<I',len(verts))+verts.tobytes()+trailer
    replacement_reader=Reader(replacement);_,section_end,_=strip_section(replacement_reader)
    if section_end!=len(replacement):raise ValueError('Shoulder section readback failed')
    refs[1]=refs[0]
    rebuilt=(body[:count_pos]+struct.pack('<I',n)+
             b''.join(replacement if i==1 else body[a:b] for i,(a,b,_) in enumerate(parts))+
             body[end:table_count]+struct.pack('<I',len(refs))+b''.join(struct.pack('<i',x) for x in refs)+body[tail:])
    result=rewrite_package(pk,{idx:rebuilt});check=Package(result)
    out=check.export_bytes(check.exports[idx]);rr=Reader(out);rr.header_full();rr.i32();nn=rr.u32()
    newparts=[strip_section(rr) for _ in range(nn)]
    if nn!=n or any(body[a:b]!=out[c:d] for i,((a,b,_),(c,d,_)) in enumerate(zip(parts,newparts,strict=True)) if i!=1):
        raise ValueError('Road or foliage section changed')
    newattrs=attrs(out[newparts[1][0]:newparts[1][1]])
    if not np.array_equal(newattrs['position'],shoulder['position']) or not np.array_equal(newattrs['uv'],uv):
        raise ValueError('Shoulder geometry or UV readback mismatch')
    if any(check.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(check.exports) if i!=idx):
        raise ValueError('Unrelated gameplay export changed')
    for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
        if read_spline_points(pk,name)[1].tobytes()!=read_spline_points(check,name)[1].tobytes():
            raise ValueError('Gameplay spline changed')
    return result,dict(road_section_unchanged=True,foliage_sections_unchanged=True,shoulder_positions_unchanged=True,
                       material=ROAD,uv_channels=4,matching_inner_edge_uv=True,rows=rows,
                       caveat='Road shader now extends across shoulder; the outer shoulder-to-terrain boundary is not blended. Runtime appearance and any road-usage ambiguity need testing.')

def build():
    started=time.perf_counter();load_reader();prepare_decoder()
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    game=StageFiles();mods=validate_root(game.paks/'~mods');owner=json.loads(RECEIPT.read_text())
    if str(mods)!=owner['destination'] or any((mods/n).exists() for n in NEW):raise ValueError('Unexpected installation')
    path=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/{FORWARD}.umap'
    sources={name:Container(str(mods/(name+'.utoc'))) for name in (BASE,WITNESS,SOIL,BLONDE,GOLD,*EXTRA_PROVIDERS)}
    if any(name+'.utoc' not in owner['files'] for name in sources):raise ValueError('Expected installed providers')
    providers={}
    for name,source in sources.items():
        idx=source.files[path];providers[name+'.utoc']={path:dict(chunk_id=source.chunk_ids[idx].hex(),
                                                 sha256=hashlib.sha256(source.read(path)).hexdigest())}
    prior=sources[GOLD];idx=prior.files[path];chunk=prior.chunk_ids[idx]
    data,audit=edit(prior.read(path));pk=Package(data);pid=struct.unpack_from('<Q',chunk)[0]
    if ch.package_id(pk.name)!=pid:raise ValueError('Package identity changed')
    old_header=ch.parse(prior.read_entry(prior.chunk_index[container_header_chunk_id(prior.container_id)])).entries
    cid=name_hash(STEM);entries={pid:ch.StoreEntry([ch.package_id(x) for x in pk.imported_package_names()],old_header[pid].shader_maps)}
    chunks=[ChunkIn(chunk,data,path),ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries)))]
    SOURCE.mkdir(parents=True,exist_ok=True)
    write_container(str(SOURCE/STEM),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    result=Container(str(SOURCE/(STEM+'.utoc')))
    if set(result.files)!={path} or result.read(path)!=data:raise ValueError('Overlay readback mismatch')
    retained={n:dict(bytes=(mods/n).stat().st_size,sha256=h) for n,h in owner['files'].items()}
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),actions=dict(remove={},install=incoming),retain=retained,
              packages=[path],allowed_overlay=dict(providers=providers),menu=dict(tables_changed=0))
    token=fingerprint(plan)[:16];save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    save(BACKUP/'build-audit.json',dict(plan=token,build=game.build,details=audit,seconds=round(time.perf_counter()-started,2)))
    print(f'Prepared road-shoulder visual comparison {token}; no game files changed.')

if __name__=='__main__':build()
