"""Build an offline surveyed world with a first baked Greek shrub section.

This is an integration experiment, not an install plan: the remainder of the
route-wide shrub scene still needs spatial scenery cells before deployment.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

from host import ROOT, LEVEL, CELL, BAKED, StageFiles, load_reader, prepare_decoder
from lidar_old_fall_long import placement
from scene import fingerprint
from stage import save

OUTPUT=ROOT/'out/SwitzerlandTrailShrubland'
LEVEL_NAME='CreatorSwitzerlandShrubland'
WORLD='pakchunk99-CreatorSwitzerlandShrubland_26_P'
PALETTE={
    'road':'/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1',
    'gravel':'/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1RoadsideParent',
    'soil':'/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaTerrainParent',
    'backdrop':'/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaTerrainParent',
}

def main():
    load_reader();prepare_decoder()
    from stagegen.extract.zen import Package
    from stagegen.extract.pacenote_table import read_pacenote_table
    from stagegen.build.writers import pacenote_payload,read_baked_full
    from stagegen.build.zen_write import rewrite_package
    from lidar_bounds import apply_bounds,verify_bounds
    from lidar_goldhill_full import persistent_update,placed_scene
    from lidar_goldhill_gameplay import build_gameplay,verify_gameplay
    from lidar_goldhill_physics import build_physics,verify_physics
    from lidar_host import main_world,class_fields,property_map
    from lidar_native import NOTES,pack_world,verify_world
    from lidar_notes import long_notes
    from lidar_startup import SEQUENCES,anchors,cell_file,move_sequence,restore_streaming
    from procmesh import make_sections
    from goldhill_full_baked_cell import expanded_host_bounds
    from goldhill_native_forest import dress
    from native_foliage_mesh import read_foliage
    started=time.perf_counter();game=StageFiles()
    sample=json.loads((OUTPUT/'survey.json').read_text())
    scene=json.loads((OUTPUT/'scene.json').read_text())
    road=json.loads((OUTPUT/'road.json').read_text())
    if fingerprint(road)!=scene['road_sha256']:
        raise ValueError('Scenery recipe references different protected road data')
    fit=placement(game,road,140,3750)
    save(OUTPUT/'placement.json',fit)
    base=Package(game.read(LEVEL))
    art,_=main_world(game,road,stock_layer_eligibility=True)
    art,_=persistent_update(Package(art),base)
    payload={}; pk=Package(art)
    bound_road={**road,'native_bounds_m':fit['stock_physics_bounds_ue_m']}
    apply_bounds(pk,bound_road,payload)
    widened=Package(rewrite_package(pk,payload))
    world=restore_streaming(widened)
    verify_bounds(base,Package(world),bound_road)
    placed,_=placed_scene(road,[],fit['placement'])
    placed['adaptive_reset_walls']=True
    sections=make_sections({**placed,'mesh':placed['driving_mesh']},[])
    cell,index,gates,roles=build_gameplay(game,placed,sections,PALETTE,fit)
    (OUTPUT/'bare-forward.umap').write_bytes(cell)
    save(OUTPUT/'bare-forward.json',dict(build=game.build,ground_sections=len(sections),road_sha256=fingerprint(road)))
    if '--bare-only' in sys.argv:
        print('Saved bare gameplay cell for scenery-cell construction.',flush=True)
        return
    print('Road and gameplay built; baking first 200 m shrub test.',flush=True)
    groups={}
    plants=[p for p in scene['instances'] if 140<=p['station_m']<340]
    for name in sorted({p['mesh'] for p in plants}):
        groups[name]=(read_foliage(game,scene['assets'][name]['path']),[p for p in plants if p['mesh']==name])
    cell,foliage=dress(expanded_host_bounds(cell),game,scene,fit['placement'],forest_groups=groups,
                       ground_sections=len(sections))
    baked,_=build_physics(game,road,fit)
    stock_notes=Package(game.read(NOTES))
    notes,notes_report=long_notes(placed['centre'],road['station'],gates[-1],read_pacenote_table(stock_notes))
    notes=[n for n in notes if n.distance>=gates[0]]
    body,names=pacenote_payload(stock_notes,notes)
    updates={LEVEL:world,CELL:cell,BAKED:baked,NOTES:rewrite_package(stock_notes,{0:body},names)}
    start,end=anchors(Package(game.read(CELL))),anchors(Package(cell))
    fields=class_fields(property_map(game.build),'CrowdSkeletalMeshComponent')
    sequence={}
    for key in SEQUENCES:
        path=cell_file(key)
        updates[path],sequence[key]=move_sequence(Package(game.read(path)),key,start,end,fields)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    paths,packed=pack_world(game,LEVEL_NAME,updates,OUTPUT/WORLD)
    stock_count=len(read_baked_full(Package(game.read(BAKED))).meshes)
    checked=verify_world(packed,paths,game,{**placed,'native_bounds_m':fit['stock_physics_bounds_ue_m']},
                         index,sections,PALETTE,stock_count,sequence,stock_layer_eligibility=True,gameplay_plan=fit,
                         extra_visual_sections=sum(len(v['materials']) for v in foliage.values()))
    gameplay=verify_gameplay(Package(game.read(CELL)),Package(packed.read(paths[CELL])),placed,fit,
                             Package(packed.read(paths[BAKED])))
    physics=verify_physics(game,packed.read(paths[BAKED]),road,fit)
    saved=read_pacenote_table(Package(packed.read(paths[NOTES])))
    if len(saved)!=len(notes) or any(a.tokens!=b.tokens or abs(a.distance-b.distance)>.002 for a,b in zip(saved,notes)):
        raise ValueError('Pacenotes changed on readback')
    save(OUTPUT/'world-audit.json',dict(build=game.build,road_sha256=fingerprint(road),
        scene_sha256=fingerprint(scene['instances']),timing_gates_m=gates,placement=fit,gameplay=gameplay,
        physics=physics,world=checked,notes=notes_report,foliage=foliage,first_section_placements=len(plants),
        seconds=round(time.perf_counter()-started,2),
        scope='Offline world only. Baked shrubs cover 140–340m; route-wide streaming, menu, appearance and driving unverified.'))
    print('Offline world built; only 140–340 m has baked shrubs. No game installation or menu created.',flush=True)

if __name__=='__main__':main()
