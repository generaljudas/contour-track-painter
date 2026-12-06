"""Build a short forest using local ACR geometry, original UVs and materials."""
import hashlib
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from deployment import digest,validate_root
from goldhill_bend import EXTENSIONS,FORWARD_PATH,MAP,pack_level_copy
from goldhill_forest_test import LEVEL
from goldhill_montane import OUTPUT as SCENE_OUTPUT
from goldhill_visible_geometry import (OUTPUT as BACKUP, SOURCE as BACKUP_FILES,
                                       TARGET as BASE_TARGET, WORLD as OLD_WORLD)
from host import LOCAL,ROOT,StageFiles,load_reader,prepare_decoder
from lidar_old_fall_replan import read_plan
from menu_swap import require_file
from scene import fingerprint
from stage import save

TARGET='goldhill-native-forest'
OUTPUT=ROOT/'out/GoldHillNativeForest'
SOURCE=OUTPUT/'deploy'
WORLD='pakchunk99-CreatorGoldHillNativeForest_19_P'
OLD=tuple(OLD_WORLD+ext for ext in EXTENSIONS)
NEW=tuple(WORLD+ext for ext in EXTENSIONS)


def baseline():
    token,plan=read_plan(BASE_TARGET)
    if token!='6d9f5368588855f6':
        raise ValueError('Expected the installed direct tree geometry control')
    return plan,plan['retain']|plan['actions']['install']


def dress(data,game,scene,placement,*,forest_groups=None,ground_sections=6):
    from goldhill_bend_native import with_dependencies
    from goldhill_ground_native import rebuild_sections,slice_section
    from native import add_materials
    from native_foliage_mesh import read_foliage
    from procmesh import read_component,write_section
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    pk=Package(data)
    index,=[i for i,e in enumerate(pk.exports) if e.name=='MeshComponent'
            and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body=pk.export_bytes(pk.exports[index])
    meshes,refs=read_component(body)
    if ground_sections<1 or len(meshes)<ground_sections:
        raise ValueError('Missing expected original ground sections')
    reader=Reader(body)
    reader.header_full()
    reader.i32()
    if reader.u32()!=len(meshes):
        raise ValueError('Unexpected procedural section count')
    start=end=reader.p
    raw=[]
    for mesh in meshes:
        layout=slice_section(body[end:],mesh)
        raw.append(body[end:end+layout[2]])
        end+=layout[2]
    bounds_reader=Reader(body,end)
    if bounds_reader.header()!=[0,1,2]:
        raise ValueError('Unexpected procedural bounds')
    bounds=np.asarray(struct.unpack('<7d',bounds_reader.raw(56)))
    lower,upper=bounds[:3]-bounds[3:6],bounds[:3]+bounds[3:6]
    rotation=np.asarray(placement['rotation'])
    origin=np.asarray(placement['origin_ue_m'])
    groups={}
    woodland_assets=json.loads((ROOT/'out/GoldHillWoodland/scene.json').read_text())['assets']
    for name,count in ([] if forest_groups is not None else [('SM_Blackpine01',20),('SM_SpruceSweden07',30),
                       ('SM_WildGrass05',200),('SM_Drygrass08',100),('SM_Willow_04a',150)]):
        asset=scene['assets'].get(name,woodland_assets.get(name))
        mesh=read_foliage(game,asset['path'])
        placement_mesh='SM_SilverbirchWales08' if name=='SM_Willow_04a' else name
        plants=[p for p in scene['instances'] if p['mesh']==placement_mesh and 140<=p['station_m']<340
                and 4<=abs(p['offset_m'])<=22]
        if name=='SM_Willow_04a':
            def radius(spec):
                extent=np.max(np.abs([spec['minimum_m'][:2],spec['maximum_m'][:2]]),axis=0)
                return float(np.linalg.norm(extent))
            prior_radius=radius(scene['assets'][placement_mesh])
            new_radius=radius(asset)*1.5
            plants=[p for p in plants if p['road_clearance_m']+p['scale']*(prior_radius-new_radius)>=.3]
        plants.sort(key=lambda p:(p['station_m'],p['id']))
        if len(plants)<count:
            raise ValueError('Insufficient vegetation placements: '+name)
        chosen=[plants[i] for i in np.linspace(0,len(plants)-1,count,dtype=int)]
        if name=='SM_Willow_04a':
            chosen=[{**p,'scale':p['scale']*1.5} for p in chosen]
        groups[name]=(mesh,chosen)
    if forest_groups is not None:
        groups=forest_groups
    materials=list(dict.fromkeys(section['material'] for mesh,_ in groups.values() for section in mesh['sections']))
    pk,imports=add_materials(pk,game,materials)
    pk=with_dependencies(pk,{index:list(imports.values())})
    sections=raw[:ground_sections]
    new_refs=refs[:ground_sections]
    summary={}
    uv_checks=[]
    color_checks=[]
    face_checks=[]
    for name,(mesh,plants) in groups.items():
        summary[name]=dict(instances=len(plants),materials=[])
        for part in mesh['sections']:
            used,remap=np.unique(part['faces'],return_inverse=True)
            local=mesh['vertices'][used]
            local_normals=mesh['normals'][used]
            local_tangents=mesh['tangents'][used]
            uv=mesh['uv'][used]
            positions=[]
            normals=[]
            tangents=[]
            for plant in plants:
                axes=np.asarray(plant['axes'])@rotation
                position=(np.asarray(plant['position'])@rotation+origin)*100
                positions.append(local@axes*plant['scale']+position)
                normals.append(local_normals@axes)
                if forest_groups is not None:
                    tangents.append(local_tangents@axes)
            vertices=np.vstack(positions)
            if np.any(vertices.min(axis=0)<lower) or np.any(vertices.max(axis=0)>upper):
                raise ValueError('Forest geometry exceeds original component bounds')
            face=remap.reshape(-1,3)
            triangles=np.vstack([face+i*len(local) for i in range(len(plants))])
            source_uv=np.tile(uv,(len(plants),1,1))
            source_normals=np.vstack(normals)
            options={}
            if forest_groups is not None:
                options=dict(source_tangents=np.vstack(tangents),
                             source_colors=np.tile(mesh['colors'][used],len(plants)))
                color_checks.append(options['source_colors'])
                # write_section reverses authored-road winding. Native ACR
                # mesh indices already have the required Unreal winding.
                face_checks.append(triangles.copy())
                triangles=triangles[:,[0,2,1]]
            sections.append(write_section(vertices,triangles,source_uv=source_uv,source_normals=source_normals,**options))
            uv_checks.append(source_uv)
            new_refs.append(imports[part['material']])
            summary[name]['materials'].append(dict(path=part['material'],triangles=len(triangles),vertices=len(vertices)))
    changed=rebuild_sections(body,start,end,sections,refs,new_refs)
    if forest_groups is not None:
        from lidar_host import class_fields,property_map
        from stagegen.build.writers import _hdr_for
        fields=class_fields(property_map(game.build),'ProceduralMeshComponent')
        flags={47:'CastShadow',52:'bCastDynamicShadow',61:'bCastShadowAsTwoSided'}
        if any(fields[i][0]!=name for i,name in flags.items()):
            raise ValueError('Unexpected shadow schema for this game build')
        header=Reader(changed)
        present,zeros=header.header_full()
        if any(i in present or i in zeros for i in flags):
            raise ValueError('Unexpected existing shadow override')
        changed=(_hdr_for(sorted(present+list(flags)),zeros)+changed[header.p:-16]+
                 b'\x01\x01\x01'+changed[-16:])
    output=rewrite_package(pk,{index:changed})
    saved=Package(output)
    saved_body=saved.export_bytes(saved.exports[index])
    actual,actual_refs=read_component(saved_body)
    if actual_refs!=new_refs or len(actual)!=len(sections):
        raise ValueError('Forest sections did not round trip')
    saved_reader=Reader(saved_body)
    saved_reader.header_full()
    saved_reader.i32()
    if saved_reader.u32()!=len(actual):
        raise ValueError('Unexpected saved foliage section count')
    cursor=saved_reader.p
    for i,mesh in enumerate(actual):
        section_layout=slice_section(saved_body[cursor:],mesh)
        if i>=ground_sections:
            vertex_start,stride,_=section_layout
            raw_vertices=np.frombuffer(saved_body,np.uint8,len(mesh[0])*stride,cursor+vertex_start).reshape(-1,stride)
            uv=raw_vertices[:,-32:].copy().view('<f8').reshape(-1,2,2)
            np.testing.assert_array_equal(uv,uv_checks[i-ground_sections])
            if forest_groups is not None:
                colors=raw_vertices[:,-36:-32].copy().view('<u4').ravel()
                np.testing.assert_array_equal(colors,color_checks[i-ground_sections])
                np.testing.assert_array_equal(mesh[1],face_checks[i-ground_sections])
        cursor+=section_layout[2]
    for before,after in zip(meshes[:ground_sections],actual[:ground_sections],strict=True):
        np.testing.assert_array_equal(before[0],after[0])
        np.testing.assert_array_equal(before[1],after[1])
    if any(saved.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(saved.exports) if i!=index):
        raise ValueError('Forest edit touched a gameplay export')
    return output,summary


def build():
    load_reader()
    prepare_decoder()
    from menu_swap import run
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    base,owned=baseline()
    game=StageFiles()
    mods=validate_root(game.paks/'~mods')
    if game.build!=base['build'] or mods!=Path(base['destination']):
        raise ValueError('The installed game differs from the control')
    for name,record in owned.items():
        require_file(mods/name,record)
    for name in OLD:
        require_file(BACKUP_FILES/name,owned[name])
    scene=json.loads((SCENE_OUTPUT/'scene.json').read_text())
    placement=json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    previous=Container(str(mods/(OLD_WORLD+'.utoc')))
    world_path='acr/Content/Levels/'+LEVEL
    forward=FORWARD_PATH.replace(MAP+'/',world_path+'/')
    sources={p:previous for p in sorted(previous.files)}
    changed,summary=dress(previous.read(forward),game,scene,placement)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    SOURCE.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder=Path(temp)
        archive,cells=pack_level_copy(game,folder,WORLD,LEVEL,LEVEL,sources,{forward:changed},{})
        before,after=Package(previous.read(forward)),Package(archive.read(forward))
        hashes={}
        for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
            old=read_spline_points(before,name)[1].tobytes()
            new=read_spline_points(after,name)[1].tobytes()
            if old!=new:
                raise ValueError('A gameplay spline changed: '+name)
            hashes[name]=hashlib.sha256(old).hexdigest()
        if any(previous.read(p)!=archive.read(p) for p in sources if p!=forward):
            raise ValueError('A nonvisual world package changed')
        packages=sorted(archive.files)
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),baseline='6d9f5368588855f6',
              actions=dict(remove={n:owned[n] for n in OLD},install=incoming),
              retain={n:r for n,r in owned.items() if n not in OLD},packages=packages,
              menu=dict(tables_changed=0,variant=LEVEL+'FullForward'))
    token=fingerprint(plan)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    lines=['# Gold Hill native forest comparison','',f"Plan `{token}` for build `{game.build}`.",
           f"Destination `{mods}`.",'',
           'Replaces the Forest Test world under its existing menu entry. All six menu cards remain.',
           'The first 200 m after timing contain native ACR pine, young spruce, willow shrubs and two kinds of grass '
           'with their original bark and foliage materials and the first two native UV channels.',
           'Foliage materials, transparency and performance have not been visually checked in ACR.','']
    for key,label in [('remove','Remove'),('install','Install')]:
        lines+=['## '+label,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f"| `{name}` | {rec['bytes']:,} | `{rec['sha256']}` |"
                  for name,rec in plan['actions'][key].items()]
        lines.append('')
    lines+=['## Restore','',f'With ACR closed, run `.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`.','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,scenery=summary,
         streamed_cells=cells,road_spline_sha256=hashes,other_packages_byte_identical=True,
         runtime='Awaiting installation and cockpit inspection'))
    run('menu-swap-plan',None,TARGET)
    print(f'Native forest plan {token}: {sum(v["instances"] for v in summary.values())} placements.')
