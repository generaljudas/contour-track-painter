"""Build a sparse, local visual overlay against the installed authored stage."""
import hashlib
import os
import re
import struct
from collections import defaultdict
from contextlib import ExitStack

import numpy as np
from scipy.spatial import cKDTree
from project import REMIX, read, game, scene_export, validate, catalog
from assets import native_mesh
from host import FORWARD
from goldhill_ground_native import slice_section, subset
from goldhill_scenery_cell_probe import strip_section
from goldhill_bend_native import with_dependencies
from elatia_witness_package import adjust_bounds
from native import add_materials, import_path
from procmesh import write_section
from stagegen.build import container_header as headers
from stagegen.build.cityhash import name_hash
from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.iostore import Container
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package
from stream_chunks import FileChunk

def digest(data):
    return hashlib.sha256(data).hexdigest()

def providers(t):
    archives=[]
    for f in (game().paks/"~mods").glob("*.utoc"):
        if "ContourPaint" in f.name: continue # always rebase edits onto the underlying stage
        match=re.search(r"_(\d+)_P$",f.stem)
        archives.append((int(match[1]) if match else 0,f,Container(str(f))))
    def resolve(path):
        matches=sorted([(n,str(f),c) for n,f,c in archives if path in c.files],reverse=True)
        if not matches:raise ValueError("Required authored stage is not installed: "+path)
        if len(matches)>1 and matches[0][0]==matches[1][0]:raise ValueError("Ambiguous overlay priority for "+path)
        return matches[0][2]
    return resolve

def component(pk,forward):
    ids=[i for i,e in enumerate(pk.exports) if e.outer>=0 and
         ((forward and e.name=="MeshComponent" and pk.exports[e.outer].name.startswith("BC_StartSequenceTrigger_C"))
          or (not forward and e.name.startswith("StaticMeshComponent") and pk.exports[e.outer].name.startswith("StaticMeshActor_")))]
    if len(ids)!=1:raise ValueError("Unknown stage component layout.")
    index=ids[0];body=pk.export_bytes(pk.exports[index]);r=Reader(body)
    r.header_full();r.i32();head=r.p;parts=[]
    for _ in range(r.u32()):
        a,b,box=strip_section(r);parts.append(body[a:b])
    box_header=r.p
    if r.header()!=[0,1,2]:raise ValueError("Unknown component bounds.")
    border=body[box_header:r.p];box=np.array(struct.unpack("<7d",r.raw(56)))
    refs=[r.i32() for _ in range(r.u32())]
    if len(refs)!=len(parts):raise ValueError("Invalid section materials.")
    return index,body[:head],parts,border,box,refs,body[r.p:]

def arrays(section):
    r=Reader(section);r.header_full();n=r.u32();start=r.p
    fields=r.header();posoff=r.p-start;r.raw(48);r.header_full();r.raw(28+16*(len(fields)-4));stride=r.p-start
    verts=np.ndarray((n,3),dtype="<f8",buffer=section,offset=start+posoff,strides=(stride,8))
    r.p=start+n*stride;size=r.u32();faces=np.frombuffer(section,dtype="<u4",count=size,offset=r.p).reshape(-1,3)
    return verts,faces,(start,stride,len(section))

def group_sections(path,items,rot,origin):
    m=native_mesh(path)
    for part in m["sections"]:
        ids,inv=np.unique(part["faces"],return_inverse=True)
        local=m["vertices"][ids]; faces=inv.reshape(-1,3);n=len(ids)
        # A dense stroke is serialized in bounded sections.
        block=max(1,65000//n)
        for off in range(0,len(items),block):
            chunk=items[off:off+block];axes=[np.asarray(p["axes"])@rot for p in chunk]
            ps=np.vstack([local@a*p["scale"]+(np.asarray(p["position"])@rot+origin)*100 for p,a in zip(chunk,axes)])
            fs=np.vstack([faces[:,[0,2,1]]+i*n for i in range(len(chunk))])
            raw=write_section(ps,fs,source_uv=np.tile(m["uv"][ids],(len(chunk),1,1)),
                 source_normals=np.vstack([m["normals"][ids]@a for a in axes]),
                 source_tangents=np.vstack([m["tangents"][ids]@a for a in axes]),
                 source_colors=np.tile(m["colors"][ids],len(chunk)))
            yield raw,part["material"],ps.min(axis=0),ps.max(axis=0)

def removal_specs(t,items,rot,origin):
    by_mat=defaultdict(list)
    for p in items:
        model=native_mesh(t.paths[p["mesh"]])
        for part in model["sections"]:
            ids=np.unique(part["faces"])
            a=np.asarray(p["axes"])@rot;pos=(np.asarray(p["position"])@rot+origin)*100
            points=model["vertices"][ids]@a*p["scale"]+pos
            by_mat[part["material"]].append((p["id"],points))
    return by_mat

def terrain_labels(vertices, faces, rot, origin, paint):
    """Resolve brush strokes on face centres, with the last matching stroke winning."""
    local = (vertices[faces].mean(axis=1)/100-origin) @ rot.T
    tree = cKDTree(local[:, :2])
    labels = np.full(len(faces), -1, dtype=int)
    for n, p in enumerate(paint):
        labels[tree.query_ball_point([p["x"], p["y"]], p["radius"])] = n
    return labels


def rewrite_cell(raw,t,adds,removes,paint,forward,ground_sections=None):
    pk=Package(raw);idx,head,parts,border,box,refs,tail=component(pk,forward)
    rot=np.asarray(t.fit["rotation"]);origin=np.asarray(t.fit["origin_ue_m"])
    old_names=[import_path(pk,i) for i in refs];known=dict(zip(old_names,refs))
    lo=box[:3]-box[3:6];hi=box[:3]+box[3:6];oldlo=lo.copy();oldhi=hi.copy()
    deletions=removal_specs(t,removes,rot,origin)
    need=sum(map(len,deletions.values()));found=0;hit_faces=0
    new=[];matnames=[];ng=(ground_sections if ground_sections is not None else read(t.folder/"bare-forward.json")["ground_sections"]) if forward else 0
    for i,(sec,mat) in enumerate(zip(parts,old_names)):
        if paint and 0<i<ng:
            v,f,layout=arrays(sec)
            labels = terrain_labels(v, f, rot, origin, paint)
            if (labels>=0).any():
                hit_faces+=int((labels>=0).sum());material_list=[mat]+list(dict.fromkeys(p["asset"] for p in paint))
                slots={name:j for j,name in enumerate(material_list)}
                painted=np.zeros(len(f),dtype=int);mask=labels>=0
                painted[mask]=np.array([slots[p["asset"]] for p in paint])[labels[mask]]
                for j,name in enumerate(material_list):
                    selected=f[painted==j]
                    if len(selected):new.append(subset(sec,v,selected,layout));matnames.append(name)
                continue
        if i>=ng and mat in deletions and deletions[mat]:
            v,f,layout=arrays(sec);tree=cKDTree(v);deleted=np.zeros(len(v),dtype=bool)
            remaining=[]
            for pid,points in deletions[mat]:
                matched=False
                for j in tree.query_ball_point(points[0],.025):
                    stop=j+len(points)
                    if stop<=len(v) and np.allclose(v[j:stop],points,rtol=0,atol=.025):
                        deleted[j:stop]=True;matched=True;found+=1;break
                if not matched:remaining.append((pid,points))
            deletions[mat]=remaining
            if deleted.any():
                mask=deleted[f]
                if np.any(mask.any(axis=1)!=mask.all(axis=1)):raise ValueError("Unexpected cross-object triangles.")
                rest=f[~mask.any(axis=1)]
                if len(rest):new.append(subset(sec,v,rest,layout));matnames.append(mat)
                continue
        new.append(sec);matnames.append(mat)
    if found!=need:raise ValueError("A baseline placement could not be matched to the installed geometry. The output was not committed. Check that the project and installed stage use the same revision.")
    for path,objects in adds.items():
        for sec,mat,l,h in group_sections(path,objects,rot,origin):
            new.append(sec);matnames.append(mat);lo=np.minimum(lo,l);hi=np.maximum(hi,h)
    if paint and hit_faces==0:raise ValueError("The material brush missed every terrain face centre. Widen the stroke and rebuild.")
    missing=[p for p in dict.fromkeys(matnames) if p not in known]
    enriched=pk
    if missing:
        enriched,extra=add_materials(pk,game(),missing);known.update(extra)
        enriched=with_dependencies(enriched,{idx:list(extra.values())})
    refs2=[known[m] for m in matnames];centre=(lo+hi)/2;ext=(hi-lo)/2
    saved_box=struct.pack("<7d",*centre,*ext,float(np.linalg.norm(ext))) if adds else box.astype("<f8").tobytes()
    body=head+struct.pack("<I",len(new))+b"".join(new)+border+saved_box+struct.pack("<I",len(refs2))+struct.pack("<"+"i"*len(refs2),*refs2)+tail
    result=rewrite_package(enriched,{idx:body});after=Package(result)
    if after.export_bytes(after.exports[idx])!=body or any(pk.export_bytes(e)!=after.export_bytes(after.exports[j]) for j,e in enumerate(pk.exports) if j!=idx): raise ValueError("Protected export changed.")
    _,_,again,_,_,refs3,_=component(after,forward)
    if again!=new or [import_path(after,r) for r in refs3]!=matnames:raise ValueError("Material or mesh readback failed.")
    if forward and again[0]!=parts[0]: raise ValueError("Protected driving surface changed.")
    bounds=[lo.tolist(),hi.tolist()] if np.any(lo<oldlo) or np.any(hi>oldhi) else None
    return result,bounds,hit_faces

def build(doc,directory,progress,verify_baseline_removal=False):
    t=validate(doc)
    if not doc["added"] and not doc["removed"] and not doc.get('far_away') and doc.get('road_texture_width_m') is None:raise ValueError("Paint an edit or change road appearance first.")
    progress("Resolving the installed scenery and sampling the LiDAR terrain…")
    scene=scene_export(doc);new_ids={p["id"] for p in doc["added"]};resolve=providers(t)
    cells=defaultdict(lambda: {"add":defaultdict(list),"remove":[],"paint":[]})
    def cell(p):return -1 if 140<=p["station_m"]<340 else int(p["station_m"]//200)
    for p in scene["instances"]:
        if p["id"] in new_ids:cells[cell(p)]["add"][scene["assets"][p["mesh"]]["path"]].append(p)
    for id_ in doc["removed"]:
        p=t.instances[id_];cells[cell(p)]["remove"].append(p)
    for mark in scene["terrain_paint"]:cells[-1]["paint"].append(mark)
    if doc.get('far_away'):
        from far_away import placement
        path,item=placement(t,doc['far_away']);cells[-1]['add'][path].append(item)
    if doc.get('road_texture_width_m') is not None:
        cells[-1]
    road_appearance_checks = []
    baseline_materials = set()
    baseline_checks = []
    if verify_baseline_removal:
        if set(doc['removed']) != set(t.instances):
            raise ValueError('Full baseline conversion must account for every original placement.')
        for path in set(t.paths[p['mesh']] for p in t.instances.values()):
            baseline_materials.update(s['material'] for s in native_mesh(path)['sections'])
        # Inspect empty recipe sections too, so unlisted old geometry is caught.
        for file in (t.folder / 'cells').glob('section-*.json'):
            cells[int(file.stem.split('-')[1])]
        cells[-1]
    base="acr/Content/Levels/"+t.level;mainpath=base+".umap";world=None
    outputs=[];receipts=[];painted_faces=0
    def store(path,data,provider):
        dst=directory/("chunk-"+str(len(outputs))+".tmp");dst.write_bytes(data)
        outputs.append((path,dst,provider,digest(data)))
    for num,(idx,changes) in enumerate(sorted(cells.items()),1):
        progress(f"Building changed section {num} of {len(cells)}…")
        ident=FORWARD if idx==-1 else read(t.folder/"cells"/f"section-{idx:03}.json")["copy_id"]
        path=base+"/_Generated_/"+ident+".umap";provider=resolve(path);raw=provider.read(path)
        edited,bounds,count=rewrite_cell(raw,t,changes["add"],changes["remove"],changes["paint"],idx==-1)
        if idx == -1 and doc.get('road_texture_width_m') is not None:
            from road_appearance import apply
            original = Package(raw)
            _, _, original_parts, _, _, original_refs, _ = component(original,True)
            ground_count = read(t.folder/'bare-forward.json')['ground_sections']
            ground_refs = original_refs[1:ground_count]
            soil = next((ref for ref in reversed(ground_refs) if ref != original_refs[0]), None)
            if soil is None:
                raise ValueError('Road width requires a distinct surrounding ground material.')
            current = Package(edited)
            ground_paths = {import_path(original,ref) for ref in ground_refs}
            terrain_refs = {import_path(current,ref):ref for ref in component(current,True)[5]}
            ground_paths.update(p['asset'] for p in changes['paint'])
            targets = {path:terrain_refs[path] for path in ground_paths if path in terrain_refs}
            targets[import_path(original,original_refs[0])] = soil
            if import_path(current,soil) != import_path(original,soil):
                raise ValueError('Surrounding ground reference changed.')
            protected = {digest(part) for part in original_parts[ground_count:]}
            edited, appearance = apply(edited,t,doc['road_texture_width_m'],targets,protected)
            road_appearance_checks.append(appearance)
        if verify_baseline_removal:
            result = Package(edited)
            _, _, sections, _, _, references, _ = component(result, idx == -1)
            leftovers = [import_path(result, ref) for ref, section in zip(references, sections)
                         if import_path(result, ref) in baseline_materials and len(arrays(section)[1])]
            if leftovers:
                raise ValueError('Baseline geometry remains in section '+str(idx)+': '+str(leftovers))
            baseline_checks.append(dict(section=idx,path=path,removed_placements=len(changes['remove']),
                                        remaining_baseline_material_sections=0,source_bytes=len(raw),bytes=len(edited)))
        painted_faces+=count;receipts.append({"path":path,"source":os.path.basename(provider.utoc),"prior_sha256":digest(raw)})
        store(path,edited,provider);del raw,edited
        if bounds and (idx>=0 or (idx==-1 and doc.get('far_away'))):
            if world is None:world=resolve(mainpath).read(mainpath)
            world,_=adjust_bounds(world,ident,bounds)
    if world is not None:
        provider=resolve(mainpath);store(mainpath,world,provider)
        receipts.append({"path":mainpath,"source":os.path.basename(provider.utoc),"prior_sha256":digest(provider.read(mainpath))})
    progress("Packaging the overlay and reading every changed chunk back…")
    from build_modes import next_stem
    stem=next_stem(t.key)
    cid=name_hash(stem);entries={};chunks=[]
    with ExitStack() as stack:
        for path,file,src,_ in outputs:
            idx=src.files[path];chunk=src.chunk_ids[idx];pid=struct.unpack_from("<Q",chunk)[0]
            pk=Package(file.read_bytes());hdr=headers.parse(src.read_entry(src.chunk_index[container_header_chunk_id(src.container_id)])).entries
            if pid!=headers.package_id(pk.name):raise ValueError("Package identity mismatch.")
            entries[pid]=headers.StoreEntry([headers.package_id(p) for p in pk.imported_package_names()],hdr[pid].shader_maps);del pk
            chunks.append(ChunkIn(chunk,FileChunk(stack.enter_context(file.open("rb")),file.stat().st_size),path))
        chunks.append(ChunkIn(container_header_chunk_id(cid),headers.build(headers.ContainerHeader(cid,entries))))
        write_container(str(directory/stem),cid,chunks,(REMIX/"stagegen/build/empty_mod.pak").read_bytes())
    archive=Container(str(directory/(stem+".utoc")))
    if set(archive.files)!={p for p,*_ in outputs} or any(digest(archive.read(path))!=h for path,_,_,h in outputs):raise ValueError("Container readback failed.")
    for _,p,_,_ in outputs:p.unlink()
    return dict(stage=t.key,revision=t.revision,game_build=game().build,changes=len(doc["added"])+len(doc["removed"]),
        terrain_faces=painted_faces,far_away=doc.get('far_away'),providers=receipts,chunks={p:h for p,_,_,h in outputs},
        files=[stem+ext for ext in (".pak",".utoc",".ucas")],baseline_checks=baseline_checks,road_appearance=road_appearance_checks,
        verification="Local binary readback; driving and appearance require ACR.")

