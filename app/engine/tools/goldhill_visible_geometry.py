"""Prepare a direct procedural-mesh control for missing native foliage."""
import hashlib
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from deployment import digest, validate_root
from goldhill_bend import EXTENSIONS, FORWARD_PATH, MAP, pack_level_copy
from goldhill_forest_test import (LEVEL, OUTPUT as PREVIOUS_OUTPUT,
                                  SOURCE as BACKUP, TARGET as PREVIOUS_TARGET,
                                  WORLD as PREVIOUS_WORLD)
from goldhill_montane import OUTPUT as SCENE_OUTPUT
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_old_fall_replan import read_plan
from menu_swap import require_file
from scene import fingerprint
from stage import save

TARGET = 'goldhill-visible-geometry'
OUTPUT = ROOT/'out/GoldHillVisibleGeometry'
SOURCE = OUTPUT/'deploy'
WORLD = 'pakchunk99-CreatorGoldHillVisibleGeometry_18_P'
OLD = tuple(PREVIOUS_WORLD+ext for ext in EXTENSIONS)
NEW = tuple(WORLD+ext for ext in EXTENSIONS)


def baseline():
    token, plan = read_plan(PREVIOUS_TARGET)
    if token != '46c3de37f2fd1664':
        raise ValueError('Expected the installed Forest Test')
    return plan, plan['retain'] | plan['actions']['install']


def append_geometry(data,game,scene,placement):
    from goldhill_ground_native import rebuild_sections, slice_section
    from procmesh import read_component,write_section
    from stagegen.build.mesh_clip import find_lods
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    pk=Package(data)
    index, = [i for i,e in enumerate(pk.exports) if e.name=='MeshComponent'
              and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body=pk.export_bytes(pk.exports[index])
    meshes,refs=read_component(body)
    reader=Reader(body)
    reader.header_full()
    reader.i32()
    if reader.u32()!=len(meshes):
        raise ValueError('Unexpected procedural mesh section count')
    start=reader.p
    end=start
    sections=[]
    for mesh in meshes:
        layout=slice_section(body[end:],mesh)
        sections.append(body[end:end+layout[2]])
        end+=layout[2]
    bounds_reader=Reader(body,end)
    if bounds_reader.header()!=[0,1,2]:
        raise ValueError('Unexpected visible component bounds')
    bounds=np.asarray(struct.unpack('<7d',bounds_reader.raw(56)))
    lower,upper=bounds[:3]-bounds[3:6],bounds[:3]+bounds[3:6]
    rot=np.asarray(placement['rotation'])
    origin=np.asarray(placement['origin_ue_m'])
    report={}
    for name,limit in [('SM_Blackpine01',20),('SM_SpruceSweden07',30)]:
        candidates=[p for p in scene['instances'] if p['mesh']==name
                    and 140<=p['station_m']<340 and 5<=abs(p['offset_m'])<=22]
        candidates.sort(key=lambda p:p['station_m'])
        if len(candidates)<limit:
            raise ValueError('Insufficient candidates for '+name)
        chosen=[candidates[i] for i in np.linspace(0,len(candidates)-1,limit,dtype=int)]
        asset=scene['assets'][name]
        mesh=Package(game.read('acr/Content/'+asset['path'][6:]+'.uasset'))
        exp, = [e for e in mesh.exports if e.name==name and e.public_hash]
        payload=mesh.export_bytes(exp)
        lod=find_lods(payload)[0]
        if not lod.index_bufs:
            raise ValueError('No native visible indices for '+name)
        vertices=np.frombuffer(payload,'<f4',lod.n*3,lod.pos_off).reshape(-1,3).astype(float)
        offset,size,width=lod.index_bufs[0]
        faces=np.frombuffer(payload,'<u4' if width==4 else '<u2',size//width,offset).reshape(-1,3).astype(np.int64)
        if faces.max()>=len(vertices):
            raise ValueError('Invalid native tree indices')
        transformed=[]
        for item in chosen:
            axes=np.asarray(item['axes']) @ rot
            pos=(np.asarray(item['position']) @ rot+origin)*100
            transformed.append(vertices @ axes*item['scale']+pos)
        joined=np.vstack(transformed)
        if np.any(joined.min(axis=0)<lower) or np.any(joined.max(axis=0)>upper):
            raise ValueError('Test geometry exceeds the existing visible component bounds')
        triangles=np.vstack([faces+i*len(vertices) for i in range(len(chosen))])
        # Use the already rendered moss material. The authoring UVs are not
        # decoded, so this tests mesh visibility rather than final foliage art.
        sections.append(write_section(joined,triangles))
        refs.append(refs[3])
        report[name]=dict(count=len(chosen),vertices=len(joined),triangles=len(triangles),
                          station_m=[round(x['station_m'],2) for x in chosen])
    oldrefs=read_component(body)[1]
    modified=rebuild_sections(body,start,end,sections,oldrefs,refs)
    output=rewrite_package(pk,{index:modified})
    result=Package(output)
    after,actual_refs=read_component(result.export_bytes(result.exports[index]))
    if actual_refs!=refs or len(after)!=len(meshes)+len(report):
        raise ValueError('Procedural tree sections failed readback')
    for before,now in zip(meshes,after,strict=False):
        np.testing.assert_array_equal(before[0],now[0])
        np.testing.assert_array_equal(before[1],now[1])
    if any(result.export_bytes(e)!=pk.export_bytes(pk.exports[i])
           for i,e in enumerate(result.exports) if i!=index):
        raise ValueError('A gameplay export changed')
    return output,report


def build():
    load_reader()
    prepare_decoder()
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from menu_swap import run

    base,owned=baseline()
    game=StageFiles()
    mods=validate_root(game.paks/'~mods')
    if game.build!=base['build'] or mods!=Path(base['destination']):
        raise ValueError('Installed game differs from the Forest Test')
    for name,record in owned.items():
        require_file(mods/name,record)
    for name in OLD:
        require_file(BACKUP/name,owned[name])
    scene=json.loads((SCENE_OUTPUT/'scene.json').read_text())
    placement=json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    previous=Container(str(mods/(PREVIOUS_WORLD+'.utoc')))
    world_path='acr/Content/Levels/'+LEVEL
    forward=FORWARD_PATH.replace(MAP+'/',world_path+'/')
    sources={p:previous for p in sorted(previous.files)}
    changed,trees=append_geometry(previous.read(forward),game,scene,placement)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    SOURCE.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder=Path(temp)
        archive,cells=pack_level_copy(game,folder,WORLD,LEVEL,LEVEL,sources,{forward:changed},{})
        old,new=Package(previous.read(forward)),Package(archive.read(forward))
        hashes={}
        for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
            a=read_spline_points(old,name)[1].tobytes()
            b=read_spline_points(new,name)[1].tobytes()
            if a!=b:
                raise ValueError('Changed driving spline '+name)
            hashes[name]=hashlib.sha256(a).hexdigest()
        if any(archive.read(p)!=previous.read(p) for p in sources if p!=forward):
            raise ValueError('A nonvisual package changed')
        for name in NEW:
            (folder/name).replace(SOURCE/name)
        packages=sorted(archive.files)
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    swap=dict(build=game.build,destination=str(mods),baseline='46c3de37f2fd1664',
              actions=dict(remove={n:owned[n] for n in OLD},install=incoming),
              retain={n:r for n,r in owned.items() if n not in OLD},packages=packages,
              menu=dict(tables_changed=0,variant=LEVEL+'FullForward'))
    token=fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    lines=['# Gold Hill direct geometry test','',f"Plan `{token}` for build `{game.build}`.",
           f'Destination `{mods}`.','',
           'Replaces the Forest Test world only. The existing six menu entries stay the same. '
           'Adds 50 tree meshes to the visible road component through the first 200 m after timing. '
           'The trees use a known moss material and generated planar UVs. This is a visibility test.','']
    for key,label in [('remove','Remove'),('install','Install')]:
        lines += ['## '+label,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f"| `{n}` | {v['bytes']:,} | `{v['sha256']}` |" for n,v in swap['actions'][key].items()]
        lines.append('')
    lines += ['## Restore','',f'With ACR closed, run `.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`.','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,trees=trees,streamed_cells=cells,
         road_spline_sha256=hashes,other_packages_byte_identical=True,
         runtime='Pending installation and visual inspection'))
    run('menu-swap-plan',None,TARGET)
    print(f'Direct geometry test plan {token}.')
