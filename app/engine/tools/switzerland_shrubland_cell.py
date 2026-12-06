"""Build one bounded spatial shrubland cell from the surveyed stage scene."""
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from host import ROOT, FORWARD, StageFiles, load_reader, prepare_decoder
from scene import fingerprint
from stage import save
from switzerland_shrubland_world import OUTPUT, LEVEL_NAME, WORLD
from goldhill_full_baked_cell import expanded_host_bounds,unique_actor_guid

CELLS=OUTPUT/'cells'
SECTION_M=200

def writer_fingerprint():
    files=('switzerland_shrubland_cell.py','goldhill_native_forest.py','goldhill_full_baked_cell.py',
           'goldhill_scenery_cell_probe.py','goldhill_small_cell_transplant.py','native_foliage_mesh.py',
           'native_mesh_cache.py','procmesh.py','zen_dependency_edit.py')
    h=hashlib.sha256()
    for name in files:
        h.update(name.encode());h.update((ROOT/'tools'/name).read_bytes())
    return h.hexdigest()

def main(index,scene_path=None,cell_dir=None):
    load_reader();prepare_decoder()
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    from stagegen.build.wp_dup import copy_cell_package,new_cell_id
    from stagegen.build.rename import level_renamer,rename_package
    from procmesh import read_component
    from goldhill_native_forest import dress
    from native_mesh_cache import read_cached
    import goldhill_scenery_cell_probe as actor_builder
    import goldhill_small_cell_transplant as transplant
    start=time.perf_counter();game=StageFiles()
    scene=json.loads((scene_path or OUTPUT/'scene.json').read_text())
    destination=cell_dir or CELLS
    fit=json.loads((OUTPUT/'placement.json').read_text())['placement']
    lo,hi=index*SECTION_M,(index+1)*SECTION_M
    plants=[p for p in scene['instances'] if lo<=p['station_m']<hi and not 140<=p['station_m']<340]
    if not plants: raise ValueError('No scenery in section')
    groups={name:(read_cached(game,scene['assets'][name]['path']),
                  [p for p in plants if p['mesh']==name]) for name in sorted({p['mesh'] for p in plants})}
    raw=(OUTPUT/'bare-forward.umap').read_bytes();pk=Package(raw)
    exp,=[e for e in pk.exports if e.name=='MeshComponent' and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    _,refs=read_component(pk.export_bytes(exp))
    ground_sections=json.loads((OUTPUT/'bare-forward.json').read_text())['ground_sections']
    if len(refs)!=ground_sections:raise ValueError('Unexpected bare road sections')
    destination.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination,prefix=f'cell-{index:03}-') as tmp:
        tmp=Path(tmp)
        baked,details=dress(expanded_host_bounds(raw),game,scene,fit,forest_groups=groups,
                            ground_sections=ground_sections)
        (tmp/'baked.umap').write_bytes(baked);del baked
        actor_builder.SOURCE=tmp/'baked.umap';actor_builder.OUTPUT=tmp/'actor';actor_builder.GROUND_SECTIONS=ground_sections
        actor_builder.main()
        transplant.SCENERY=tmp/'actor/scenery-cell-offline.umap';transplant.OUTPUT=tmp/'transplant'
        transplant.ARCHIVE=ROOT/'out/GoldHillFullForestProbe/deploy'/transplant.WORLD
        transplant.main()
        transplant_audit=json.loads((tmp/'transplant/audit.json').read_text())
        new_id=new_cell_id(FORWARD,2000+index)
        data=copy_cell_package((tmp/'transplant/small-cell-offline.umap').read_bytes(),
                '/Game/Levels/CreatorGoldHillForestTest',transplant_audit['copy_id'],new_id)
        data=rename_package(data,level_renamer('CreatorGoldHillForestTest',LEVEL_NAME))
        data=unique_actor_guid(data,new_id)
        dest=destination/f'section-{index:03}.umap';dest.write_bytes(data)
        bounds=json.loads((tmp/'actor/audit.json').read_text())['local_bounds_cm']
        rec=dict(build=game.build,index=index,station_m=[lo,hi],excluded_station_m=[140,340],
                 placements=len(plants),placements_sha256=fingerprint(plants),counts=dict(Counter(p['mesh'] for p in plants)),
                 bounds_cm=bounds,road_sha256=scene['road_sha256'],scene_sha256=fingerprint(scene['instances']),
                 assets_sha256=fingerprint(scene['assets']),placement_sha256=fingerprint(fit),writer_sha256=writer_fingerprint(),
                 sha256=hashlib.sha256(data).hexdigest(),copy_id=new_id,bytes=len(data),material_sections=details,
                 seconds=round(time.perf_counter()-start,2),
                 limitation='Offline scenery cell; runtime streaming and visual behavior unverified.')
        save(destination/f'section-{index:03}.json',rec)
    print(f'Built shrub cell {index}: {len(plants)} placements.',flush=True)

if __name__=='__main__':main(int(sys.argv[1]))
