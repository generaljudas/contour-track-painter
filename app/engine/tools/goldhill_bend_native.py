"""Write and verify the Gold Hill comparison's native visual assets and placements."""
import hashlib
import math
import struct
from collections import defaultdict

import numpy as np

from native import add_materials, import_path
from procmesh import MATERIALS, read_component, write_section
from stagegen.build import writers as W
from stagegen.build.foliage import find_instances
from stagegen.build.rename import rename_package
from stagegen.build.zen_write import SUMMARY, rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package

from goldhill_bend_scene import LEVEL_NAME


MAT_SOURCE = '/Game/Props/Rocks/MI_WalesGravelScatter'
TEX_DIR = '/Game/Environments/WalesShared/GravelTextures/'
MATERIAL_SETS = {
    'MI_PineBendGrassyGravel': [TEX_DIR+'Grassy_Gravel_rmnkhgp0_4K_'+s for s in ('BaseColor','Normal','L')],
    'MI_PineBendForestFloor': ['/Game/Environments/AlsaceShared/TerrainTextures/T_ForestMulchVlzneern_'+s
                              for s in ('B','N','L')]
}


def asset_file(name):
    return 'acr/Content/'+name.removeprefix('/Game/')+'.uasset'


def art_path(name):
    return '/Game/Stagegen/'+LEVEL_NAME+'/Art/'+name


def material_instances(game):
    original = Package(game.read(asset_file(MAT_SOURCE)))
    base_textures = ['/Game/Props/Rocks/Stones_and_Pebbles_Pack_'+s for s in ('BaseColor','Normal','L')]
    output = {}
    for name,textures in MATERIAL_SETS.items():
        paths = dict(zip([MAT_SOURCE,*base_textures],[art_path(name),*textures],strict=True))
        names = {**paths,**{a.rsplit('/',1)[1]:b.rsplit('/',1)[1] for a,b in paths.items()}}
        mat = Package(rename_package(original.d,lambda s:names.get(s,s)))
        raw = bytearray(mat.d)
        for i,old in enumerate(original.imports):
            if old>>62!=2: continue
            source = import_path(original,-i-1)
            if source not in base_textures: continue
            texture = Package(game.read(asset_file(paths[source])))
            target, = [e for e in texture.exports if e.name==texture.name.split('/')[-1] and e.public_hash]
            struct.pack_into('<Q',raw,mat.imported_hashes_off+8*(old&0xffffffff),target.public_hash)
        mat = Package(bytes(raw))
        if set(mat.imported_package_names()) != set(textures)|{'/Game/Materials/General/Masters/M_Simple'}:
            raise ValueError('Unresolved texture set for '+name)
        output[asset_file(mat.name)] = mat.d
    return output


def with_dependencies(pk,bindings):
    """Attach all component-to-asset references in one Zen dependency-table update."""
    insert = pk.imported_pkg_names_off
    h = bytearray(pk.d[:insert])
    append = bytearray()
    for i,refs in bindings.items():
        dest = pk.dep_hdr_off+i*20
        first,*counts = struct.unpack_from('<i4I',h,dest)
        deps = list(struct.unpack_from(f'<{sum(counts)}i',h,pk.dep_entries_off+4*first))
        at = sum(counts[:3])
        extra = list(dict.fromkeys(ref for ref in refs if ref not in deps[sum(counts[:2]):at]))
        if not extra: continue
        counts[2] += len(extra)
        deps[at:at] = extra
        struct.pack_into('<i4I',h,dest,(insert+len(append)-pk.dep_entries_off)//4,*counts)
        append.extend(struct.pack(f'<{len(deps)}i',*deps))
    s = list(struct.unpack_from(SUMMARY,h))
    s[1] += len(append)
    for i in range(6,15):
        if s[i]>=insert: s[i]+=len(append)
    struct.pack_into(SUMMARY,h,0,*s)
    return Package(bytes(h)+append+pk.d[insert:])


def render_cell(old, resolver, road, original, recipe):
    pk = Package(old)
    index, = [i for i,e in enumerate(pk.exports) if e.name=='MeshComponent'
              and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body = pk.export_bytes(pk.exports[index])
    meshes,refs = read_component(body)
    materials = [import_path(pk,r) for r in refs]
    # Preserve the entire serialized driving surface, including normals, four UVs and colours.
    fixed = Reader(body); fixed.header_full(); fixed.i32(); count=fixed.u32()
    pos=fixed.p; sections=[]
    for j,(verts,tri) in enumerate(meshes):
        r=Reader(body,pos);r.header_full();n=r.u32(); first=r.p
        fields=r.header(); r.raw(48);r.header_full();r.raw(28+16*(len(fields)-4))
        size=r.p-first
        pos=first+size*n+4+12*len(tri)+50
        sections.append(body[fixed.p if j==0 else end:pos])
        end=pos
    if count!=len(sections) or len(body)-end<78: raise ValueError('Invalid section boundary')
    start,finish=recipe['station_m']
    road_line=np.asarray(road['centre']); station=np.asarray(road['station'])
    # Use each original object as the unit of removal so no partial tree remains.
    for name,layer,verts_per in [('bark','canopy',14),('needles','canopy',63),
                                 ('heath','understory',28),('slate','stone',24)]:
        if name=='needles':
            j=next(i for i,(v,_) in enumerate(meshes) if materials[i]==MATERIALS[name]
                   and len(v)==sum(x['layer']==layer for x in original)*verts_per)
        else: j=materials.index(MATERIALS[name])
        items=[x for x in original if x['layer']==layer]
        verts,tri=meshes[j]
        if len(verts)!=verts_per*len(items): raise ValueError('Unexpected prototype topology: '+name)
        keep=[]
        for item in items:
            near=np.argmin(np.sum((road_line[:,:2]-item['position'][:2])**2,axis=1))
            keep.append(not start-8<=station[near]<=finish+8)
        mask=np.repeat(keep,verts_per)
        mapping=np.cumsum(mask)-1
        faces=tri[mask[tri].all(axis=1)]
        sections[j]=write_section(verts[mask],mapping[faces][:,[0,2,1]])
    terrain_i=materials.index(MATERIALS['soil'])
    shoulder_i=materials.index(MATERIALS['gravel'])
    pk,fresh=add_materials(pk,resolver,[art_path(n) for n in MATERIAL_SETS])
    refs[shoulder_i],refs[terrain_i]=fresh.values()
    trailer=bytearray(body[end:])
    struct.pack_into(f'<{len(refs)}i',trailer,len(trailer)-16-4*len(refs),*refs)
    pk=with_dependencies(pk,{index:list(fresh.values())})
    data=rewrite_package(pk,{index:body[:fixed.p]+b''.join(sections)+trailer})
    after=Package(data)
    actual=after.export_bytes(after.exports[index])
    if actual[:fixed.p+len(sections[0])]!=body[:fixed.p+len(sections[0])]:
        raise ValueError('Visual road payload changed')
    checked,bindings=read_component(actual)
    for i in [0,shoulder_i,terrain_i]:
        for expected,found in zip(meshes[i],checked[i],strict=True): np.testing.assert_array_equal(expected,found)
    if [import_path(after,bindings[i]) for i in [shoulder_i,terrain_i]]!=[art_path(n) for n in MATERIAL_SETS]:
        raise ValueError('Comparison has the wrong ground materials')
    if any(after.export_bytes(e)!=pk.export_bytes(pk.exports[i])
           for i,e in enumerate(after.exports) if i!=index):
        raise ValueError('A gameplay export changed')
    return data,dict(unchanged_gameplay_exports=len(pk.exports)-1,road_section_sha256=hashlib.sha256(sections[0]).hexdigest(),
                     protected_shoulders_and_ground_geometry=True,shoulder=art_path(next(iter(MATERIAL_SETS))))


def fields(values,zeros=()):
    return W._hdr_for(sorted(values),list(zeros))+b''.join(values[k] for k in sorted(values))


def i32(x): return struct.pack('<i',x)


def vec(x): return struct.pack('<3d',*x)


def instance_suffix(data):
    r=Reader(data); props,_=r.header_full()
    for k in props:
        if k in (4,25,180):r.i32()
        elif k in (18,19,20):
            for field in r.header():
                if field==0:r.u8()
                elif field==1:r.u32()
                elif field==2:
                    if r.header()!=[0,1,2]:raise ValueError('Unknown cached bounds')
                    r.raw(56)
                else:raise ValueError('Unknown cache field')
        elif k==63:r.raw(4*r.u32())
        elif k in (212,220):r.u8()
        else:raise ValueError('Unexpected ISM property')
    native=data[r.p:]
    if len(native)<76 or struct.unpack_from('<I',native,56)[0]!=128:raise ValueError('Unexpected matrix storage')
    count=struct.unpack_from('<I',native,60)[0]
    tail=native[64+128*count:]
    if tail!=struct.pack('<III',4,0,0):raise ValueError('Unexpected per-instance custom payload')
    return native[:60],tail


def compose_world(old,game,assets,objects,recipe,placement):
    from lidar_host import bool_slot, class_fields, property_map
    pk=Package(old)
    pk,refs=add_materials(pk,game,[spec['path'] for spec in assets.values()])
    schema=property_map(game.build)
    root_fields=class_fields(schema,'SceneComponent')
    nocollision=struct.pack('<II',pk.names.index('NoCollision'),0)
    body=fields({28:nocollision},[4])
    expected_static={'StaticMesh':4,'BodyInstance':142,'RelativeLocation':163,'RelativeRotation':164,'RelativeScale3D':165}
    expected_ism={'StaticMesh':25,'bDisableCollision':13,'BodyInstance':163,'AttachParent':180,'RelativeLocation':184}
    for cls,expected in [('StaticMeshComponent',expected_static),('InstancedStaticMeshComponent',expected_ism)]:
        info=class_fields(schema,cls)
        if any(info[k][0]!=name for name,k in expected.items()):raise ValueError('Unexpected build mapping for '+cls)
    rot=np.asarray(placement['rotation']); origin=np.asarray(placement['origin_ue_m'])
    # World placements relative to one group origin keep render bounds local and tight.
    positions=np.array([x['position'] for x in objects]) @ rot + origin
    group_origin=positions.mean(axis=0)*100
    bindings={}; changes={}; templates=[]
    for i,e in enumerate(pk.exports):
        if e.name!='StaticMeshComponent0' or not 0<=e.outer<len(pk.exports):continue
        a=pk.exports[e.outer]
        if not a.name.startswith('StaticMeshActor_') or a.class_index!=0x6a6d89e2d299c707:continue
        data=pk.export_bytes(e);r=Reader(data);prop,z=r.header_full()
        if z or prop not in ([4,163,164],[4,42,163,164]):continue
        r.i32()
        if 42 in prop:r.raw(4*r.u32())
        r.raw(48);native=data[r.p:]
        if len(native)!=20:continue
        if Reader(pk.export_bytes(a)).header_full()!=([0,11,61,64],[]):continue
        templates.append((i,e.outer,native))
    ism_cull={p['mesh']:p.get('cull_m',[320,460]) for p in recipe['palette'] if p.get('instanced')}
    group=defaultdict(list); static_rows=[]
    for j,item in enumerate(objects):
        name=item['mesh']; axes=np.asarray(item['axes']) @ rot
        pos=positions[j]*100;scale=item['scale']; ref=refs[assets[name]['path']]
        if name in ism_cull and not item.get('force_static',False):
            matrix=np.eye(4);matrix[:3,:3]=axes*scale;matrix[3,:3]=pos-group_origin
            group[name].append(matrix)
            continue
        if len(static_rows)>=len(templates):raise ValueError('No free native static actor slots')
        i,a,native=templates[len(static_rows)]
        f,side,up=axes
        euler=np.degrees([math.atan2(f[2],np.linalg.norm(f[:2])),math.atan2(f[1],f[0]),math.atan2(-side[2],up[2])])
        values={4:i32(ref),142:body,163:vec(pos),164:vec(euler),165:vec([scale]*3),171:b'\x01'}
        changes[i]=fields(values,[22,61,177])+native
        r=Reader(pk.export_bytes(pk.exports[a]));r.header();sm=r.i32();hidden=r.u8();tail=r.d[r.p:]
        if sm!=i+1 or hidden!=1:raise ValueError('Expected dormant static actor')
        changes[a]=W._hdr_for([0,61,64],[11,34])+i32(sm)+tail
        bindings[i]=[ref];static_rows.append((i,a,ref,pos,euler,scale))
    root,=[i for i,e in enumerate(pk.exports) if e.name=='DefaultSceneRoot' and 0<=e.outer<len(pk.exports)
           and pk.exports[e.outer].name.startswith('BP_TreelinesContainer_')]
    changes[root]=bool_slot(pk.export_bytes(pk.exports[root]),root_fields,'bVisible',True)
    actor=pk.exports[root].outer
    slots=sorted((e.name,i) for i,e in enumerate(pk.exports) if e.outer==actor and e.name.startswith('ISM_Var'))
    if len(slots)!=len(group):raise ValueError('Mismatch between authored and available ISM groups')
    ism_rows=[]
    for j,((_,i),(name,matrices)) in enumerate(zip(slots,group.items(),strict=True)):
        ref=refs[assets[name]['path']];native,tail=instance_suffix(pk.export_bytes(pk.exports[i]))
        fade,end=ism_cull[name]
        if not 0<fade<end:
            raise ValueError('Invalid foliage cull distances: '+name)
        values={4:i32(j+495),9:i32(round(fade*100)),10:i32(round(end*100)),13:b'\x01',25:i32(ref),163:body,
                180:i32(root+1),184:vec(group_origin),189:b'\x01',190:b'\x01',191:b'\x01',
                192:b'\x01',212:b'\x01',220:b'\x01'}
        zeros=[43,82,198,211,218]
        if any('cull_m' in p for p in recipe['palette']):
            # These shoehorned components own their newly authored matrices.
            # An inherited array or a cooked bounds flag can hide the whole group.
            expected={'bInheritPerInstanceData':12,'bComputedBoundsOnceForGame':203}
            if any(class_fields(schema,'InstancedStaticMeshComponent')[i][0]!=n for n,i in expected.items()):
                raise ValueError('Unexpected native instancing flags')
            zeros.extend(expected.values())
        prefix=fields(values,zeros)
        m=np.asarray(matrices,dtype='<f8')
        changes[i]=prefix+native+i32(len(m))+m.tobytes()+tail
        bindings[i]=[ref];ism_rows.append((i,ref,m,prefix))
    pk=with_dependencies(pk,bindings)
    data=rewrite_package(pk,changes);reopened=Package(data)
    for i,e in enumerate(reopened.exports):
        if reopened.export_bytes(e)!=changes.get(i,pk.export_bytes(pk.exports[i])):raise ValueError('Unexpected actor body')
    for i,a,ref,pos,euler,scale in static_rows:
        r=Reader(reopened.export_bytes(reopened.exports[i]));props,z=r.header_full()
        if r.i32()!=ref or r.raw(len(body))!=body:raise ValueError('Wrong mesh or collision')
        np.testing.assert_array_equal(struct.unpack('<9d',r.raw(72)),[*pos,*euler,*([scale]*3)])
    for i,ref,m,prefix in ism_rows:
        d=reopened.export_bytes(reopened.exports[i]);hit=find_instances(d)
        if not d.startswith(prefix) or not hit or hit[1]!=len(m):raise ValueError('Invalid cooked ISM')
        np.testing.assert_array_equal(np.frombuffer(d,'<f8',len(m)*16,hit[0]).reshape(-1,4,4),m)
    return data,dict(static_mesh_actors=len(static_rows),instanced_groups=len(group),
                     native_instances={name:len(v) for name,v in group.items()},
                     cull_end_m=max(end for _,end in ism_cull.values()),
                     **({'cull_by_mesh_m':ism_cull} if any('cull_m' in p for p in recipe['palette']) else {}),
                     unchanged_persistent_exports=len(pk.exports)-len(changes),
                     no_collision_profile=True,instance_root_ue_cm=group_origin.tolist())
