"""Build a forward-only diagnostic stage inside the workspace using local ACR scaffolding."""
import dataclasses
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
from stagegen.extract.zen import Package, read_name_batch
from stagegen.extract.unversioned import Reader
from stagegen.extract.splines import read_spline_points
from stagegen.build import container_header as CH, tables, writers as W
from stagegen.build.cityhash import name_hash
from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
from stagegen.extract.iostore import Container
from stagegen.build.level import decode_components, patched_payload
from stagegen.build.rename import level_renamer, rename_package
from stagegen.build.wp_hash import drop_cells, read_grid
from stagegen.build.zen_write import rewrite_package, SUMMARY, _name_batch, _name_batch_end

from host import StageFiles, REMIX, LEVEL, SOURCE, CELL, BAKED, FORWARD
from procmesh import ORIGIN, MATERIALS, component, make_sections, read_component
from scene import SURFACES, fingerprint

NAME='CreatorForestProbe'
LABEL='Creator Forest Probe'
STEM='pakchunk99-CreatorForestProbe_9_P'


def path_name(path):
    return '/Game/'+path.split('/Content/',1)[1].rsplit('.',1)[0]


def unique(items, label):
    values=list(items)
    if len(values)!=1:
        raise ValueError(f'Expected one {label}, found {len(values)}')
    return values[0]


def export_index(pk,name):
    return unique((i for i,e in enumerate(pk.exports) if e.name==name),name)


def import_path(pk,ref):
    obj=pk.imports[-ref-1]
    if ref>=0 or obj>>62!=2:
        raise ValueError('Expected a package import')
    return pk.imported_package_names()[(obj>>32)&0x3fffffff]


def add_materials(pk,fs,materials):
    # Extend all three correlated Zen tables. Existing object indices remain stable.
    d=pk.d
    summ=list(struct.unpack_from(SUMMARY,d))
    packages,p=read_name_batch(d,pk.imported_pkg_names_off)
    nums=d[p:p+len(packages)*4]
    ip_end=p+len(nums)
    _,hv=_name_batch_end(d,pk.imported_pkg_names_off)
    hashes=bytearray(d[pk.imported_hashes_off:pk.import_map_off])
    objects=bytearray(d[pk.import_map_off:pk.export_map_off])
    refs={}
    for path in dict.fromkeys(materials):
        mat=Package(fs.read('acr/Content/'+path[6:]+'.uasset'))
        h=unique((e.public_hash for e in mat.exports if e.name==path.split('/')[-1] and e.public_hash),path)
        refs[path]=-len(objects)//8-1
        objects.extend(struct.pack('<Q',(2<<62)|(len(packages)<<32)|(len(hashes)//8)))
        hashes.extend(struct.pack('<Q',h))
        packages.append(path)
        nums+=bytes(4)
    fresh=_name_batch(packages,hv)+nums
    dh=len(hashes)-(pk.import_map_off-pk.imported_hashes_off)
    di=len(objects)-(pk.export_map_off-pk.import_map_off)
    dn=len(fresh)-(ip_end-pk.imported_pkg_names_off)
    summ[1]+=dh+di+dn
    summ[7]+=dh
    for k in range(8,15):
        if summ[k]>0:
            summ[k]+=dh+di+(dn if summ[k]>=ip_end else 0)
    new=Package(struct.pack(SUMMARY,*summ)+d[60:pk.imported_hashes_off]+hashes+objects+
                d[pk.export_map_off:pk.imported_pkg_names_off]+fresh+d[ip_end:])
    if any(import_path(new,v)!=k for k,v in refs.items()):
        raise ValueError('Material import round trip failed')
    return new,refs


def dependencies(pk,index,replace=None,add=()):
    first,*counts=struct.unpack_from('<i4I',pk.d,pk.dep_hdr_off+index*20)
    start=pk.dep_entries_off+first*4
    deps=list(struct.unpack_from(f'<{sum(counts)}i',pk.d,start))
    if replace:
        a,b=replace
        where=unique((j for j,d in enumerate(deps) if d==a),f'dependency {a}')
        deps[where]=b
    at=sum(counts[:3])
    deps[at:at]=add
    counts[2]+=len(add)
    # Existing lists stay intact. The header for this export points at the appended list.
    insert=pk.imported_pkg_names_off
    raw=struct.pack(f'<{len(deps)}i',*deps)
    header=bytearray(pk.d[:insert])
    struct.pack_into('<i4I',header,pk.dep_hdr_off+index*20,(insert-pk.dep_entries_off)//4,*counts)
    summary=list(struct.unpack_from(SUMMARY,header))
    summary[1]+=len(raw)
    for k in range(6,15):
        if summary[k]>=insert:
            summary[k]+=len(raw)
    struct.pack_into(SUMMARY,header,0,*summary)
    return Package(bytes(header)+raw+pk.d[insert:])


def bake(pk,road,owner):
    bf=W.read_baked_full(pk)
    # Empty simple collision, baked spline array, simple-layer maps and trailer.
    bf.mid=bytes(8)
    bf.rest=bytes(12)
    output=[]
    for name,m in [('road',road['mesh']),*road['terrain'].items()]:
        phys=SURFACES[road['surface']] if name=='road' else ('PM_SurfaceGravelHard' if name.endswith('shoulder') else 'PM_SurfaceGrassWales')
        template=next(v for v in bf.meshes if pk.names[v.group]=='None' and import_path(pk,v.material_ref).endswith('/'+phys))
        verts=(np.asarray(m['vertices'])+ORIGIN)[:,[0,2,1]].astype('<f4')
        # Swapping Y/Z reverses handedness. Stock flat gravel has upward physics normals.
        ix=np.ascontiguousarray(np.asarray(m['triangles'])[:,[0,2,1]],dtype='<u4').ravel()
        actor_path=('PersistentLevel.'+owner).encode('ascii')+bytes(1)
        output.append(dataclasses.replace(template,vertices=verts,indices=ix,
                                          soft_sub=struct.pack('<i',len(actor_path))+actor_path))
    return rewrite_package(pk,{0:W.baked_payload_full(bf,output)})


def pose(road,station,height=0):
    line=np.asarray(road['centre'])
    s=road['station']
    i=int(np.clip(np.searchsorted(s,station),1,len(s)-1))
    tangent=line[i]-line[i-1]
    point=np.array([np.interp(station,s,axis) for axis in line.T])+ORIGIN+[0,0,height]
    yaw=np.degrees(np.arctan2(tangent[1],tangent[0]))
    return point*100,np.array([0.,yaw,0.])


# Contour reserves the first 40 m of measured road for the native start
# sequence. CompleteStart is the approach spawn; QuickStart is on the trigger.
CONTOUR_START_LINE_M = 40.
CONTOUR_APPROACH_M = 35.


def contour_start_line(road):
    return float(road.get('event_timing_start_m', CONTOUR_START_LINE_M))


def sector_stations(road):
    start = contour_start_line(road) if road.get('contour_long_start') else 16
    return np.linspace(start, road['station'][-1] - road.get('finish_runout_m', 25), 4)


def contour_start_poses(road):
    start = contour_start_line(road)
    return {'BC_CompleStartTargetPoint_C': (start - CONTOUR_APPROACH_M, .65),
            'BC_StartSequenceTrigger_C': (start - 1., .1)}


def bind_visual_sections(pk,fs,sections,palette,road_columns):
    """Bind visible geometry to the existing ring without altering route or timing actors."""
    pk,materials=add_materials(pk,fs,[palette[n] for n,_,_ in sections])
    rings={pk.exports[e.outer].name.split('_UAID')[0]:i for i,e in enumerate(pk.exports) if e.name=='MeshComponent'}
    start=rings['BC_StartSequenceTrigger_C']; end=rings['BC_EndSequenceTrigger_C']
    actor=pk.exports[start].outer
    pk=dependencies(pk,actor,replace=(start+1,end+1))
    refs=[materials[palette[n]] for n,_,_ in sections]
    pk=dependencies(pk,start,add=list(dict.fromkeys(refs)))
    actor_bytes=pk.export_bytes(pk.exports[actor])
    old=struct.pack('<i',start+1)
    if actor_bytes.count(old)!=1:
        raise ValueError('Start trigger mesh reference is ambiguous')
    box=unique((i+1 for i,e in enumerate(pk.exports) if e.outer==actor and e.name=='BoxComponent'),'start trigger box')
    payload={actor:actor_bytes.replace(old,struct.pack('<i',end+1)),
             start:component(pk.export_bytes(pk.exports[start]),sections,refs,box,road_columns)}
    return pk,payload,start


def gameplay(fs,road,sections,include_render=True,material_palette=None,road_columns=2):
    pk=Package(fs.read(CELL))
    if not include_render:
        return route_cell(pk,road,{})
    palette=MATERIALS if material_palette is None else material_palette
    pk,payload,start=bind_visual_sections(pk,fs,sections,palette,road_columns)
    data,timings=route_cell(pk,road,payload)
    return data,start,timings


def spline_payloads(pk,road,payload):
    """Write the five route splines and their matching driving metadata."""
    centre=(np.asarray(road['centre'])+ORIGIN)*100
    borders=(np.asarray(road['mesh']['vertices']).reshape(-1,2,3)+ORIGIN)*100
    margin=(borders[:,1]-borders[:,0])*1.5
    contour=(road['reset_loops_cm'][0] if 'reset_loops_cm' in road else
             np.vstack([borders[:,0]-margin,(borders[:,1]+margin)[::-1],borders[:1,0]-margin[:1]]))
    for name,points in [('CenterSpline',centre),('IdealSpline',centre),('LeftBorderSpline',borders[:,0]),
                        ('RightBorderSpline',borders[:,1]),('ContourSpline',contour)]:
        payload[export_index(pk,name)]=W.spline_payload(pk,name,points)
    mi=export_index(pk,'Metadata')
    reader=Reader(pk.export_bytes(pk.exports[mi]))
    if reader.header_full()!=(list(range(6)),[]):
        raise ValueError('Unexpected ideal spline metadata')
    metadata=bytearray(W._hdr_for(list(range(6))))
    for field in range(6):
        original_curve=Reader(reader.d,reader.p)
        if original_curve.header()!=[0] or original_curve.u32()<1:
            raise ValueError('Unsupported ideal spline metadata curve')
        first={slot: original_curve.u8() if slot==4 else original_curve.f32() for slot in original_curve.header()}
        W._skip_curve(reader,1,False)
        widths=np.linalg.norm(borders[:,field,:2]-centre[:,:2],axis=1) if field in (0,1) and 'driving_columns' in road else None
        value=road['width']*50 if field in (0,1) else first.get(1,0.)
        metadata.extend(W._hdr_for([0])+struct.pack('<I',len(centre)))
        for i in range(len(centre)):
            metadata.extend(W._hdr_for([0,1,4])+struct.pack('<ffB',i,value if widths is None else widths[i],first.get(4,0)))
    payload[mi]=bytes(metadata)+reader.d[reader.p:]


def route_cell(pk,road,payload):
    if road.get('contour_ridge'):
        # Widen penalties only. Never move the driving mesh or the physics surface.
        from ridge_route import widened_gameplay
        spline_payloads(pk, widened_gameplay(road), payload)
    else:
        spline_payloads(pk, road, payload)
    comps=[c for c in decode_components(pk) if c.root and c.loc is not None]
    length=road['station'][-1]
    roles={'BC_CompleStartTargetPoint_C':(7,0.65),'BC_StartSequenceTrigger_C':(15,0.1),
           'BC_EndSequenceTrigger_C':(length-7,0.1),'BC_PostRaceCamera_C':(length-4,2.2),
           'RespawnPlanes':(0,-150)}
    host_line=read_spline_points(pk,'CenterSpline')[1]
    sectors=sorted((c for c in comps if pk.exports[c.owner].name.startswith('RaceSector_')),
                   key=lambda c: np.argmin(np.linalg.norm(host_line-c.loc,axis=1)))
    if len(sectors)!=4:
        raise ValueError('Expected four sector triggers')
    timings=sector_stations(road)
    if road.get('contour_long_start'):
        roles.update(contour_start_poses(road))
    def move(c,s,h):
        pos,rot=pose(road,s,h)
        j=np.argmin(np.linalg.norm(host_line-c.loc,axis=1))
        delta=host_line[min(j+1,len(host_line)-1)]-host_line[max(j-1,0)]
        rot[1]+=(c.rot[1] if c.rot is not None else 0.)-np.degrees(np.arctan2(delta[1],delta[0]))
        return patched_payload(pk,c,pos,rot)
    for c,s in zip(sectors,timings):
        payload[c.export]=move(c,s,0.1)
    for prefix,(s,h) in roles.items():
        c=unique((c for c in comps if pk.exports[c.owner].name.startswith(prefix)),prefix)
        payload[c.export]=move(c,s,h)
    return rewrite_package(pk,payload),timings.tolist()


def main_level(fs,road):
    pk=Package(fs.read(LEVEL))
    i=unique((i for i,e in enumerate(pk.exports) if e.name.startswith('WorldPartitionRuntimeSpatialHash_')),'spatial hash')
    target=export_index(pk,FORWARD)+1
    grid=pk.export_bytes(pk.exports[i])
    cells={ref for level in read_grid(grid)[0] for group in level.layer_cells for ref in group}
    if target not in cells:
        raise ValueError('Forward route cell missing from streaming grid')
    grid,count=drop_cells(grid,cells-{target})
    comp=unique((c for c in decode_components(pk) if c.root and pk.exports[c.owner].name.startswith('BC_PlayerStartsManager_C_')),'player starts')
    avatar=unique((e.name for e in pk.exports if e.name.startswith('BC_TrackAvatar_C_UAID_')),'track avatar')
    return rewrite_package(pk,{i:grid,comp.export:patched_payload(pk,comp,*pose(road,6,0.8))}),count,avatar


def menu(fs,length):
    contents,notes=tables.stage_entries(fs,SOURCE,NAME,LABEL)
    tracks=tables.Table(Package(contents[tables.T_TRACKS]))
    tracks.keep_handles(tracks.row(NAME),'TracksVariants',{NAME+'FullForward'})
    if tracks.handles(tracks.row(NAME),'TracksVariants')!=[NAME+'FullForward']:
        raise ValueError('Forward variant filter failed')
    contents[tables.T_TRACKS]=tracks.build()
    variants=tables.Table(Package(contents[tables.T_VARIANTS]))
    variants.rows=[entry for entry in variants.rows if entry[0]!=NAME+'FullReverse']
    # The stock value and field layout can change. Touch only a unique source
    # length within the newly created variant; leave the stock rows byte-identical.
    row=variants.row(NAME+'FullForward')
    stock=struct.pack('<f',4.8)
    if row.count(stock)==1:
        variants.set_float(row,4.8,length/1000)
    contents[tables.T_VARIANTS]=variants.build()
    return contents


def filehash(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def build(road,instances,out):
    fs=StageFiles()
    sections=make_sections(road,instances)
    main,removed,avatar=main_level(fs,road)
    cell,visual_index,timings=gameplay(fs,road,sections)
    baked=bake(Package(fs.read(BAKED)),road,avatar)
    pacenotes='acr/Content/Data/Pacenote/Tables/DT_PacenoteHafrenSouthForward.uasset'
    old_notes=Package(fs.read(pacenotes))
    body,names=W.pacenote_payload(old_notes,[])
    notes=rewrite_package(old_notes,{0:body},names)
    # Zen imported public hashes depend on export names. Retain the baked and
    # note object names in their new package paths so every importing hash survives.
    private={key:'/Game/CreatorForest/'+key.split('/')[-1] for key in (path_name(BAKED),path_name(pacenotes))}
    levelrename=level_renamer(SOURCE,NAME)
    def rename(n):
        head,dot,tail=n.partition('.')
        if head in private:
            return private[head]+dot+tail
        if n.startswith('/Game/Levels/'+SOURCE+'/_Generated_/') and FORWARD not in n:
            return n
        return levelrename(n)
    packages={}
    for path,d in [(LEVEL,main),(CELL,cell),(BAKED,baked),(pacenotes,notes)]:
        newname=rename(path_name(path))
        dest='acr/Content/'+newname[6:]+Path(path).suffix
        packages[dest]=(path,rename_package(d,rename))
    for path,data in menu(fs,timings[-1]-timings[0]).items():
        packages[path]=(path,data)
    cid=name_hash(STEM); entries={}; chunks=[]; headers={}
    for path,(old,data) in packages.items():
        container,idx=fs.index[old]
        if container.utoc not in headers:
            hi=container.chunk_index[container_header_chunk_id(container.container_id)]
            headers[container.utoc]=CH.parse(fs.read_entry(container,hi))
        oldid=CH.package_id(path_name(old))
        pid=CH.package_id(path_name(path))
        src=headers[container.utoc].entries[oldid]
        pk=Package(data)
        if pk.name!=path_name(path):
            raise ValueError('Zen package name and path differ')
        entries[pid]=CH.StoreEntry([CH.package_id(n) for n in pk.imported_package_names()],src.shader_maps)
        chunks.append(ChunkIn(struct.pack('<Q',pid)+container.chunk_ids[idx][8:],data,path))
    chunks.append(ChunkIn(container_header_chunk_id(cid),CH.build(CH.ContainerHeader(cid,entries))))
    out.mkdir(parents=True,exist_ok=True)
    base=out/STEM
    write_container(str(base),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes(),compression='zlib')
    # Read back the actual packaged bytes and parse both geometry representations.
    container=Container(str(base)+'.utoc')
    for path,(_,data) in packages.items():
        if container.read(path)!=data:
            raise ValueError('Package readback mismatch: '+path)
    baked_path=next(p for p,(src,_) in packages.items() if src==BAKED)
    bp=Package(container.read(baked_path))
    collision_check=W.check_baked(bp)
    baked_meshes=W.read_baked_full(bp).meshes
    cell_path=next(p for p,(src,_) in packages.items() if src==CELL)
    cp=Package(container.read(cell_path))
    main_path=next(p for p,(src,_) in packages.items() if src==LEVEL)
    main_pk=Package(container.read(main_path))
    avatar_export=main_pk.exports[export_index(main_pk,avatar)]
    binding=Reader(main_pk.export_bytes(avatar_export))
    if binding.header()[:2]!=[0,11]:
        raise ValueError('Unexpected TrackAvatar attributes')
    binding.i32()
    if (binding.fname(main_pk.names),binding.fname(main_pk.names))!=(bp.name,bp.exports[0].name):
        raise ValueError('TrackAvatar does not reference the authored BakedData')
    grid=unique((e for e in main_pk.exports if e.name.startswith('WorldPartitionRuntimeSpatialHash_')),'packaged grid')
    refs_in_grid=[ref for lv in read_grid(main_pk.export_bytes(grid))[0] for group in lv.layer_cells for ref in group]
    if refs_in_grid!=[export_index(main_pk,FORWARD)+1] or cp.name not in main_pk.names:
        raise ValueError('Unexpected WP streaming cell binding')
    loc=tables.Table(Package(container.read(tables.T_LOCATIONS)))
    track=tables.Table(Package(container.read(tables.T_TRACKS)))
    if NAME not in loc.handles(loc.row('Wales'),'Tracks') or track.handles(track.row(NAME),'TracksVariants')!=[NAME+'FullForward']:
        raise ValueError('Menu table row linkage changed')
    visual,refs=read_component(cp.export_bytes(cp.exports[visual_index]))
    for (name,v,t),(rv,ri),ref in zip(sections,visual,refs,strict=True):
        if not np.array_equal(v,rv) or not np.array_equal(t[:,[0,2,1]],ri) or import_path(cp,ref)!=MATERIALS[name]:
            raise ValueError('Visible section or its material binding changed: '+name)
    discrepancy=np.abs(visual[0][0]/100-baked_meshes[0].vertices[:,[0,2,1]]).max()
    if discrepancy>0.001 or not np.array_equal(visual[0][1].ravel(),baked_meshes[0].indices):
        raise ValueError('Visual and physical road disagree')
    for m,bm in zip([road['mesh'],*road['terrain'].values()],baked_meshes,strict=True):
        np.testing.assert_allclose((np.asarray(m['vertices'])+ORIGIN),bm.vertices[:,[0,2,1]],atol=0.00015,rtol=0)
        np.testing.assert_array_equal(np.asarray(m['triangles'])[:,[0,2,1]].ravel(),bm.indices)
    np.testing.assert_allclose(read_spline_points(cp,'CenterSpline')[1]/100-ORIGIN,road['centre'],atol=1e-7)
    fh={p.name:filehash(p) for p in (Path(str(base)+ext) for ext in ('.pak','.utoc','.ucas'))}
    report=dict(build=fs.build,road_sha256=fingerprint(road),placements_sha256=fingerprint(instances),baked_sha256=filehash_bytes(container.read(baked_path)),
                visual_road_sha256=filehash_bytes(visual[0][0].tobytes()),surface=import_path(bp,baked_meshes[0].material_ref),
                max_road_axis_error_m=float(discrepancy),baked_readback=collision_check,visible_sections=len(visual),
                visual_triangles=sum(len(ix) for _,ix in visual),instance_count=len(instances),sector_stations_m=timings,
                removed_grid_refs=removed,registered_variant=NAME+'FullForward',packages=list(packages),files=fh,
                game_test='pending',destination=str(fs.paks/'~mods'))
    (out/'manifest.json').write_text(json.dumps(report,indent=2))
    return report


def filehash_bytes(data):
    return hashlib.sha256(data).hexdigest()
