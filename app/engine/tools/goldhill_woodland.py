"""Build a taller, longer woodland comparison without touching the driven road."""
import hashlib
import json
import shutil
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from deployment import GOLD_HILL_LEVEL, digest, validate_root
from goldhill_bend import (EXTENSIONS, FORWARD_PATH, MAP, menu_archive, pack_level_copy, source_scene,
                           write_plan)
from goldhill_bend_scene import RECIPE as PINE_RECIPE, asset_catalog
from goldhill_forest_finish import (LEVEL_NAME as FINISH_LEVEL, MENU_STEM as FINISH_MENU,
                                   SOURCE as BACKUP, TITLE as FINISH_TITLE, WORLD_STEM as FINISH_WORLD)
from goldhill_woodland_scene import RECIPE, compose
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_goldhill_full_plan import WORLD_STEM as SURVEY_WORLD
from menu_swap import require_file
from scene import fingerprint
from stage import save


OUTPUT = ROOT/'out/GoldHillWoodland'
SOURCE = OUTPUT/'deploy'
TARGET = 'lidar-goldhill-woodland'
BASE_PLAN = 'aaa306cb299405a6'
LEVEL_NAME = 'CreatorGoldHillWoodland'
WORLD_STEM = 'pakchunk99-CreatorGoldHillWoodland_13_P'
MENU_STEM = 'pakchunk99-CreatorGoldHillWoodlandMenu_13_P'
OLD = tuple(FINISH_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD_STEM,MENU_STEM) for ext in EXTENSIONS)


def baseline():
    plan = json.loads((LOCAL/'lidar-goldhill-forest-finish-swap-plan.json').read_text())
    token = plan.pop('plan_id')
    if token!=BASE_PLAN or fingerprint(plan)[:16]!=token:
        raise ValueError('Expected the approved Forest Finish deployment')
    return plan, plan['retain'] | plan['actions']['install']


def remove_prototype_plants(old,road,original,interval):
    from goldhill_ground_native import rebuild_sections,slice_section,subset
    from native import import_path
    from procmesh import MATERIALS,read_component
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    pk = Package(old)
    index, = [i for i,e in enumerate(pk.exports) if e.name=='MeshComponent'
              and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body = pk.export_bytes(pk.exports[index])
    meshes,refs = read_component(body)
    materials = [import_path(pk,r) for r in refs]
    r = Reader(body)
    r.header_full()
    r.i32()
    count = r.u32()
    offset = r.p
    sections,layouts = [],[]
    for mesh in meshes:
        layout = slice_section(body[offset:],mesh)
        sections.append(body[offset:offset+layout[2]])
        layouts.append(layout)
        offset += layout[2]
    if count!=len(meshes):
        raise ValueError('Unexpected visual section count')
    road_xy = np.asarray(road['centre'])[:,:2]
    stations = np.asarray(road['station'])
    original_xy = np.asarray([p['position'][:2] for p in original])
    projected = np.concatenate([stations[((x[:,None,:]-road_xy)**2).sum(2).argmin(1)]
                                for x in np.array_split(original_xy,1+len(original_xy)//256)])
    pine_start,pine_end = json.loads(PINE_RECIPE.read_text())['station_m']
    originally_present = (projected<pine_start-8)|(projected>pine_end+8)
    start,end = interval
    unchanged = (projected<start-8)|(projected>end+8)
    layers = np.array([p['layer'] for p in original])
    removed = {}
    for role,layer,verts_per in [('bark','canopy',14),('needles','canopy',63),
                                ('heath','understory',28),('slate','stone',24)]:
        present = (layers==layer) & originally_present
        selected = unchanged[present]
        i, = [i for i,(v,_) in enumerate(meshes) if materials[i]==MATERIALS[role] and len(v)==len(selected)*verts_per]
        verts,faces = meshes[i]
        keep = np.repeat(selected,verts_per)
        sections[i] = (subset(sections[i],verts,faces[keep[faces].all(axis=1)],layouts[i])
                       if selected.any() else None)
        removed[layer] = int((~selected).sum())
    kept = [i for i,section in enumerate(sections) if section is not None]
    new_refs = [refs[i] for i in kept]
    new = rebuild_sections(body,r.p,offset,[sections[i] for i in kept],refs,new_refs)
    output = rewrite_package(pk,{index:new})
    pk_after = Package(output)
    checked,read_refs = read_component(pk_after.export_bytes(pk_after.exports[index]))
    if read_refs!=new_refs:
        raise ValueError('Material table changed during proxy removal')
    if any(pk_after.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(pk_after.exports) if i!=index):
        raise ValueError('Woodland edited a gameplay export')
    # The visual road and Forest Finish's terrain and atlas retain their full payloads.
    for i in (0,1,2,7,8,9):
        for before,after in zip(meshes[i],checked[kept.index(i)],strict=True):
            np.testing.assert_array_equal(after,before)
    return output,dict(removed_prototype_instances=removed,road_section_sha256=hashlib.sha256(sections[0]).hexdigest(),
                       protected_terrain_and_atlas=True)


def summarize(objects,catalog):
    groups = Counter(i['layer'] for i in objects)
    stats = {}
    for layer,count in sorted(groups.items()):
        plants = [i for i in objects if i['layer']==layer]
        heights = [catalog[i['mesh']]['maximum_m'][2]*i['scale'] for i in plants]
        offsets = [abs(i['offset_m']) for i in plants]
        stats[layer] = dict(count=count,median_height_m=round(float(np.median(heights)),2),
                            median_from_road_centre_m=round(float(np.median(offsets)),2))
    return stats


def build():
    load_reader()
    prepare_decoder()
    from goldhill_bend_native import compose_world
    from stagegen.build.rename import level_renamer, rename_package
    from stagegen.extract.iostore import Container

    started = time.perf_counter()
    plan,owned = baseline()
    game = StageFiles()
    game.read = lru_cache(maxsize=24)(game.read)
    mods = validate_root(game.paks/'~mods')
    if str(mods)!=plan['destination'] or game.build!=plan['build']:
        raise ValueError('The active Steam location or build differs from Forest Finish')
    for name,rec in owned.items():
        require_file(mods/name,rec)
    for name in OLD:
        require_file(BACKUP/name,owned[name])
    SOURCE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(OUTPUT).free<1024**3:
        raise ValueError('Allow 1 GiB of scratch space for Woodland')

    recipe = json.loads(RECIPE.read_text())
    road,original = source_scene()
    catalog = asset_catalog(game,recipe)
    objects = compose(road,recipe,catalog)
    repeated = compose(road,recipe,catalog)
    if fingerprint(objects)!=fingerprint(repeated) or len({x['id'] for x in objects})!=len(objects):
        raise ValueError('Woodland placements must have deterministic, unique IDs')
    finish = Container(str(mods/(FINISH_WORLD+'.utoc')))
    survey = Container(str(mods/(SURVEY_WORLD+'.utoc')))
    same_map = 'acr/Content/Levels/'+FINISH_LEVEL
    fwd = FORWARD_PATH.replace(MAP+'/',same_map+'/')
    sources = {p:finish for p in sorted(finish.files) if p.startswith(same_map+'/')
               or p in (same_map+'.umap',same_map+'.ubulk')}
    placement = json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    original_map = rename_package(survey.read(MAP+'.umap'),level_renamer(GOLD_HILL_LEVEL,FINISH_LEVEL))
    persistent,actors = compose_world(original_map,game,catalog,objects,recipe,placement)
    forward,visual = remove_prototype_plants(finish.read(fwd),road,original,recipe['station_m'])
    expected = json.loads((ROOT/'out/GoldHillForestFinish/build-audit.json').read_text())
    if visual['road_section_sha256']!=expected['visual']['road_section_sha256']:
        raise ValueError('Woodland modified the road mesh')
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        changed = {same_map+'.umap':persistent,fwd:forward}
        archive,cells = pack_level_copy(game,folder,WORLD_STEM,FINISH_LEVEL,LEVEL_NAME,sources,changed,{})
        menu,rows = menu_archive(mods,folder,recipe['name'],old_menu=FINISH_MENU,menu_stem=MENU_STEM,
                                 source_level=FINISH_LEVEL,destination_level=LEVEL_NAME,
                                 source_title=FINISH_TITLE,source_display=FINISH_TITLE+' (Forward)')
        packages = sorted(set(archive.files)|set(menu.files))
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    save(OUTPUT/'scene.json',dict(recipe=recipe,assets=catalog,instances=objects))
    outgoing = {n:owned[n] for n in OLD}
    retained = {n:r for n,r in owned.items() if n not in OLD}
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    swap = dict(build=game.build,destination=str(mods),baseline=BASE_PLAN,actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=packages,menu=rows)
    token = fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    write_plan(swap,token,output=OUTPUT,target=TARGET,title=recipe['name'],reference=FINISH_TITLE,station=recipe['station_m'],
               summary='The woodland extends from the approach through the next few corners. The Forest Finish ground bake remains at the first bend.')
    from menu_swap import run
    run('menu-swap-plan',None,TARGET)
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,visual=visual,streamed_cells=cells,actors=actors,
         stage_span_m=recipe['station_m'],stats=summarize(objects,catalog),menu=rows,
         min_clearance_m=min(o['road_clearance_m'] for o in objects),scene_sha256=fingerprint(objects),
         seconds=round(time.perf_counter()-started,2),runtime='Pending Free Practice visibility, quality and frame time.'))
    print(f"{recipe['name']}: {len(objects):,} placements. Swap plan {token}.")
