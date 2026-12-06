"""Build one full-route foliage cell in the workspace, with bounded memory."""
import hashlib
import json
import math
import struct
import sys
import time
from collections import Counter
from tempfile import TemporaryDirectory

from host import ROOT, StageFiles, load_reader, prepare_decoder
from scene import fingerprint
from stage import save

OUTPUT = ROOT/'out/GoldHillFullBaked/cells'


def expanded_host_bounds(data,margin_cm=10000.):
    """Allow trees outside the old host box; final foliage gets tight bounds later."""
    from goldhill_scenery_cell_probe import strip_section
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package
    pk=Package(data)
    i,=[i for i,e in enumerate(pk.exports) if e.name=='MeshComponent' and
        pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body=bytearray(pk.export_bytes(pk.exports[i]));r=Reader(body)
    r.header_full();r.i32()
    for _ in range(r.u32()):strip_section(r)
    if r.header()!=[0,1,2]:raise ValueError('Unexpected host component bounds')
    at=r.p
    centre=struct.unpack_from('<3d',body,at)
    extent=struct.unpack_from('<3d',body,at+24)
    extent=tuple(x+margin_cm for x in extent)
    struct.pack_into('<7d',body,at,*centre,*extent,math.sqrt(sum(x*x for x in extent)))
    return rewrite_package(pk,{i:bytes(body)})


def unique_actor_guid(data,cell_id):
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package
    pk=Package(data)
    actor,=[i for i,e in enumerate(pk.exports) if e.name.startswith('StaticMeshActor_')]
    body=pk.export_bytes(pk.exports[actor])
    original=bytes.fromhex('fc9eb3d24fb5c24ebd8d41fde3e7eaf0')
    if body.count(original)!=1:
        raise ValueError('Expected the known plain actor GUID in the scenery template')
    replacement=hashlib.md5(('goldhill-baked/'+cell_id).encode()).digest()
    return rewrite_package(pk,{actor:body.replace(original,replacement)})


def build(index):
    load_reader()
    prepare_decoder()
    from goldhill_forest_test import LEVEL
    from goldhill_native_forest import SOURCE,WORLD,dress
    from host import FORWARD
    from native_foliage_mesh import read_foliage
    from stagegen.extract.iostore import Container
    from stagegen.build.wp_dup import copy_cell_package,new_cell_id
    import goldhill_scenery_cell_probe as actor_builder
    import goldhill_small_cell_transplant as transplant

    start=time.perf_counter()
    game=StageFiles()
    scene=json.loads((ROOT/'out/GoldHillFullForest/scene.json').read_text())
    audit=json.loads((ROOT/'out/GoldHillFullForest/scene-audit.json').read_text())
    if game.build!=audit['build'] or fingerprint(scene['instances'])!=audit['scene_sha256']:
        raise ValueError('Stage scene or game build changed')
    lo,hi=index*200,(index+1)*200
    plants=[p for p in scene['instances'] if lo<=p['station_m']<hi and not 140<=p['station_m']<340]
    if not plants:
        raise ValueError('Empty cell')
    counts=Counter(p['mesh'] for p in plants)
    assets={name:(read_foliage(game,scene['assets'][name]['path']),
                  [p for p in plants if p['mesh']==name]) for name in sorted(counts)}
    placement=json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    archive=Container(str(SOURCE/(WORLD+'.utoc')))
    path='acr/Content/Levels/'+LEVEL+'/_Generated_/'+FORWARD+'.umap'
    OUTPUT.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT,prefix=f'cell-{index:03}-') as folder:
        from pathlib import Path
        folder=Path(folder)
        template=expanded_host_bounds(archive.read(path))
        baked,details=dress(template,game,scene,placement,forest_groups=assets)
        bake_path=folder/'baked.umap'
        bake_path.write_bytes(baked)
        del baked
        actor_builder.SOURCE=bake_path
        actor_builder.OUTPUT=folder/'actor'
        actor_builder.main()
        transplant.SCENERY=actor_builder.OUTPUT/'scenery-cell-offline.umap'
        transplant.OUTPUT=folder/'transplant'
        transplant.main()
        result=OUTPUT/f'section-{index:03}.umap'
        transplant_audit=json.loads((transplant.OUTPUT/'audit.json').read_text())
        new_id=new_cell_id(FORWARD,1000+index)
        unique=copy_cell_package((transplant.OUTPUT/'small-cell-offline.umap').read_bytes(),
                    '/Game/Levels/'+LEVEL,transplant_audit['copy_id'],new_id)
        unique=unique_actor_guid(unique,new_id)
        result.write_bytes(unique)
        bounds=json.loads((actor_builder.OUTPUT/'audit.json').read_text())['local_bounds_cm']
        with result.open('rb') as handle:
            cell_sha=hashlib.file_digest(handle,'sha256').hexdigest()
        save(OUTPUT/f'section-{index:03}.json',dict(build=game.build,index=index,station_m=[lo,hi],
             excluded_station_m=[140,340],placements=len(plants),placements_sha256=fingerprint(plants),
             counts=dict(counts),bounds_cm=bounds,
             road_sha256=scene['road_sha256'],scene_sha256=audit['scene_sha256'],sha256=cell_sha,
             copy_id=new_id,actor_guid_seed=new_id,bytes=result.stat().st_size,
             material_sections=details,seconds=round(time.perf_counter()-start,2),
             limitation='Local cell data; in-game streaming and performance are unverified.'))
    print(f'Built section {index} with {len(plants):,} placements.',flush=True)


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Usage: python tools/goldhill_full_baked_cell.py SECTION_NUMBER')
    build(int(sys.argv[1]))
