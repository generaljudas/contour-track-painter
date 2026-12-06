"""Package the long surveyed ascent and its woodland as a reversible Wales entry."""
import json
import shutil
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from deployment import digest, validate_root
from goldhill_bend import EXTENSIONS, WORLD_STEM as PINE_WORLD
from goldhill_bend import menu_archive, write_plan
from goldhill_woodland import (LEVEL_NAME as WOOD_LEVEL, MENU_STEM as WOOD_MENU,
                               SOURCE as BACKUP)
from goldhill_woodland_scene import RECIPE as WOOD_RECIPE, compose
from goldhill_bend_scene import asset_catalog
from host import CELL, LEVEL, LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_old_fall_long_source import OUTPUT, SOURCE as SURVEY
from menu_swap import require_file
from scene import fingerprint
from stage import save


TARGET = 'lidar-old-fall-long'
SOURCE = OUTPUT/'deploy'
BASE_PLAN = '3d2637d7c5bd90f5'
LEVEL_NAME = 'CreatorOldFallRiverLong'
WORLD_STEM = 'pakchunk99-CreatorOldFallRiverLong_14_P'
MENU_STEM = 'pakchunk99-CreatorOldFallRiverLongMenu_14_P'
OLD = tuple(WOOD_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD_STEM,MENU_STEM) for ext in EXTENSIONS)


def baseline():
    plan = json.loads((LOCAL/'lidar-goldhill-woodland-swap-plan.json').read_text())
    token = plan.pop('plan_id')
    if token!=BASE_PLAN or fingerprint(plan)[:16]!=token:
        raise ValueError('The long comparison requires the verified Woodland install')
    return plan,plan['retain'] | plan['actions']['install']


def placement(game,road,begin,finish):
    from lidar_bounds import physics_brush
    from lidar_placement_audit import search_placement, station_plan
    from stagegen.extract.zen import Package

    template = Package(game.read(LEVEL))
    _,_,centre,half = physics_brush(template)
    original = np.vstack((centre-half,centre+half))/100
    physical = np.vstack([np.asarray(m['vertices']) for m in (road['driving_mesh'],*road['terrain'].values())])
    # Fit the complete road on the side of the native top-level grid away from
    # the service and refuel props. The rigid fit keeps survey scale and grades.
    result = search_placement(physical,np.array([[-5200,-5200,385],[5200,430,1700]]))
    if not result['fits']:
        raise ValueError('Survey contact and service area cannot share the native grid')
    transform = np.asarray(result['rotation'])
    offset = np.asarray(result['origin_ue_m'])
    # Retain realistic headroom above the low end of the mountain and leave the
    # original service area inside the combined bounds.
    offset[2] = 460-physical[:,2].min()
    points = physical@transform+offset
    bounds = np.vstack((points.min(0),points.max(0)))
    result['origin_ue_m'] = offset.tolist()
    result['ground_bounds_ue_m'] = bounds.tolist()
    result['clearance_per_axis_m'][2] = None
    expanded = np.vstack((np.minimum(original[0],bounds[0]-[40,40,60]),
                          np.maximum(original[1],bounds[1]+[40,40,60])))
    return dict(build=game.build,road_sha256=fingerprint(road),placement=result,
                original_physics_bounds_ue_m=original.tolist(),
                stock_physics_bounds_ue_m=expanded.tolist(),
                timing=station_plan(Package(game.read(CELL)),road['station'][-1],begin,finish))


def persistent(game,road,fit,assets,objects,recipe):
    from goldhill_bend_native import compose_world
    from lidar_bounds import apply_bounds,verify_bounds
    from lidar_goldhill_full import persistent_update
    from lidar_host import main_world
    from lidar_startup import restore_streaming
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    base = Package(game.read(LEVEL))
    art,_ = main_world(game,road,stock_layer_eligibility=True)
    art,_ = persistent_update(Package(art),base)
    payload = {}
    pk = Package(art)
    bound_road = {**road,'native_bounds_m':fit['stock_physics_bounds_ue_m']}
    apply_bounds(pk,bound_road,payload)
    widened = Package(rewrite_package(pk,payload))
    data = restore_streaming(widened)
    output,actors = compose_world(data,game,assets,objects,recipe,fit['placement'])
    saved = verify_bounds(base,Package(output),bound_road)
    np.testing.assert_allclose(saved,fit['stock_physics_bounds_ue_m'],atol=1e-7,rtol=0)
    return output,actors


def build():
    load_reader()
    prepare_decoder()
    from goldhill_bend_native import MATERIAL_SETS,art_path,asset_file
    from lidar_goldhill_full import placed_scene
    from lidar_goldhill_gameplay import build_gameplay,verify_gameplay
    from lidar_goldhill_physics import build_physics,verify_physics
    from lidar_host import class_fields,property_map
    from lidar_native import BAKED,NOTES,pack_world,verify_world
    from lidar_notes import long_notes
    from lidar_scene import build_scene
    from lidar_startup import SEQUENCES,anchors,cell_file,move_sequence
    from procmesh import MATERIALS,make_sections
    from stagegen.build.writers import pacenote_payload,read_baked_full
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.pacenote_table import read_pacenote_table
    from stagegen.extract.zen import Package

    started = time.perf_counter()
    current,owned = baseline()
    game = StageFiles()
    base_read = lru_cache(maxsize=12)(game.read)
    mods = validate_root(game.paks/'~mods')
    if str(mods)!=current['destination'] or game.build!=current['build']:
        raise ValueError('The Steam installation differs from the Woodland build')
    for name,rec in owned.items():
        require_file(mods/name,rec)
    for name in OLD:
        require_file(BACKUP/name,owned[name])
    SOURCE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(OUTPUT).free<1536*1024**2:
        raise ValueError('Allow 1.5 GiB of scratch space for the long build')
    paint = Container(str(mods/(PINE_WORLD+'.utoc')))
    paint_paths = {asset_file(art_path(name)) for name in MATERIAL_SETS}
    game.read = lambda path:paint.read(path) if path in paint_paths else base_read(path)

    sample = json.loads(SURVEY.read_text())
    road,_ = build_scene(sample,decorate=False)
    save(OUTPUT/'road.json',road)
    recipe = json.loads((ROOT/'recipes/old-fall-river-long.json').read_text())
    fit = placement(game,road,*recipe['timing_gates_m'])
    save(OUTPUT/'placement.json',fit)
    print('Long route fits the native grid and reserves the service area',flush=True)
    palette = json.loads(WOOD_RECIPE.read_text())['palette']
    recipe.update(station_m=[recipe['forest_start_m'],int(road['station'][-1])],
                  elevation_origin_m=sample['source']['origin_survey_z_m'],palette=palette)
    catalog = asset_catalog(game,recipe)
    objects = compose(road,recipe,catalog)
    save(OUTPUT/'scene.json',dict(recipe=recipe,assets=catalog,instances=objects,road_sha256=fingerprint(road)))
    print(f'Sampled {len(objects):,} native woodland placements',flush=True)
    world,actors = persistent(game,road,fit,catalog,objects,recipe)
    placed,_ = placed_scene(road,[],fit['placement'])
    placed['adaptive_reset_walls'] = True
    sections = make_sections({**placed,'mesh':placed['driving_mesh']}, [])
    mats = {**MATERIALS,'gravel':art_path('MI_PineBendGrassyGravel'),
            'soil':art_path('MI_PineBendForestFloor'),'backdrop':MATERIALS['soil']}
    cell,index,gates,roles = build_gameplay(game,placed,sections,mats,fit)
    print('Race gates, road splines and reset walls verified',flush=True)
    baked,_ = build_physics(game,road,fit)
    print('Kunos contact and service-area clearance verified',flush=True)
    stock_notes = Package(game.read(NOTES))
    notes,note_report = long_notes(placed['centre'],road['station'],gates[-1],read_pacenote_table(stock_notes))
    notes = [row for row in notes if row.distance>=gates[0]]
    body,names = pacenote_payload(stock_notes,notes)
    updates = {LEVEL:world,CELL:cell,BAKED:baked,NOTES:rewrite_package(stock_notes,{0:body},names)}
    start,end = anchors(Package(game.read(CELL))),anchors(Package(cell))
    fields = class_fields(property_map(game.build),'CrowdSkeletalMeshComponent')
    sequence = {}
    for key in SEQUENCES:
        path = cell_file(key)
        updates[path],sequence[key] = move_sequence(Package(game.read(path)),key,start,end,fields)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        paths,packed = pack_world(game,LEVEL_NAME,updates,folder/WORLD_STEM)
        stock_mesh_count = len(read_baked_full(Package(game.read(BAKED))).meshes)
        checked = verify_world(packed,paths,game,{**placed,'native_bounds_m':fit['stock_physics_bounds_ue_m']},
                               index,sections,mats,stock_mesh_count,sequence,stock_layer_eligibility=True,
                               gameplay_plan=fit)
        fwd = Package(packed.read(paths[CELL]))
        phys_data = packed.read(paths[BAKED])
        gameplay = verify_gameplay(Package(game.read(CELL)),fwd,placed,fit,Package(phys_data))
        physics = verify_physics(game,phys_data,road,fit)
        saved = read_pacenote_table(Package(packed.read(paths[NOTES])))
        if len(saved)!=len(notes) or any(a.tokens!=b.tokens or abs(a.distance-b.distance)>.002 for a,b in zip(saved,notes)):
            raise ValueError('Archived pace notes differ from the long course')
        menu,rows = menu_archive(mods,folder,recipe['name'],old_menu=WOOD_MENU,menu_stem=MENU_STEM,
                                 source_level=WOOD_LEVEL,destination_level=LEVEL_NAME,
                                 source_title='Gold Hill Divide - Woodland',
                                 source_display='Gold Hill Divide - Woodland (Forward)',timing_gates=gates)
        packages = sorted(set(packed.files)|set(menu.files))
        for name in NEW:
            (folder/name).replace(SOURCE/name)

    outgoing = {n:owned[n] for n in OLD}
    retained = {n:r for n,r in owned.items() if n not in OLD}
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    swap = dict(build=game.build,destination=str(mods),baseline=BASE_PLAN,actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=packages,menu=rows)
    token = fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    write_plan(swap,token,output=OUTPUT,target=TARGET,title=recipe['name'],reference='Gold Hill Divide - Woodland',
               station=recipe['station_m'],
               summary='This independent Colorado survey ascends from forested switchbacks toward the subalpine zone.',
               drive_check='Check startup, gravel contact and reset before and after halfway. Confirm both split gates and the flying finish.')
    from menu_swap import run
    run('menu-swap-plan',None,TARGET)
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,source_sha256=fingerprint(sample),
         road_sha256=fingerprint(road),placement=fit,environment=actors,scene_sha256=fingerprint(objects),
         layers=dict(Counter(p['layer'] for p in objects)),gameplay=gameplay,physics=physics,
         reset_walls=roles['reset_walls'],native_readback=checked,notes=note_report,menu=rows,
         seconds=round(time.perf_counter()-started,2),runtime='Pending offline Free Practice'))
    print(f"{recipe['name']}: {rows['timed_km']:.2f} km timed, swap plan {token}.")
