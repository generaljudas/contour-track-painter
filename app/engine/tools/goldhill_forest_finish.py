"""Prepare a side-by-side, photo-textured Gold Hill bend for Free Practice."""
import json
import shutil
import time
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import digest, validate_root
from goldhill_bend import (EXTENSIONS, FORWARD_PATH, LEVEL_NAME as PINE_LEVEL, MAP,
                           MENU_STEM as PINE_MENU, OUTPUT as PINE_OUTPUT, SOURCE as BACKUP,
                           WORLD_STEM as PINE_WORLD, menu_archive, pack_level_copy, source_scene,
                           write_plan)
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from menu_swap import require_file
from scene import fingerprint
from stage import save


OUTPUT = ROOT/'out/GoldHillForestFinish'
SOURCE = OUTPUT/'deploy'
TARGET = 'lidar-goldhill-forest-finish'
BASE_PLAN = '9a74613cbbc7d7b6'
LEVEL_NAME = 'CreatorGoldHillForestFinish'
WORLD_STEM = 'pakchunk99-CreatorGoldHillForestFinish_12_P'
MENU_STEM = 'pakchunk99-CreatorGoldHillForestFinishMenu_12_P'
TITLE = 'Gold Hill Divide - Forest Finish'
PINE_TITLE = 'Gold Hill Divide - Pine Bend'
OLD = tuple(PINE_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD_STEM,MENU_STEM) for ext in EXTENSIONS)


def baseline():
    plan = json.loads((LOCAL/'lidar-goldhill-bend-swap-plan.json').read_text())
    token = plan.pop('plan_id')
    if token!=BASE_PLAN or fingerprint(plan)[:16]!=token:
        raise ValueError('Expected the driven Pine Bend deployment')
    return plan, plan['retain'] | plan['actions']['install']


def build():
    load_reader()
    prepare_decoder()
    from goldhill_bend_native import art_path as pine_art
    from goldhill_ground import RoadFrame, STATION
    from goldhill_ground_native import update_ground
    from goldhill_forest_review import preview
    from stagegen.extract.iostore import Container

    started = time.perf_counter()
    plan,owned = baseline()
    game = StageFiles()
    game.read = lru_cache(maxsize=16)(game.read)
    mods = validate_root(game.paks/'~mods')
    if str(mods)!=plan['destination'] or game.build!=plan['build']:
        raise ValueError('The active Steam location or build differs from Pine Bend')
    for name,rec in owned.items():
        require_file(mods/name,rec)
    for name in OLD:
        require_file(BACKUP/name,owned[name])
    SOURCE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(OUTPUT).free<1024**3:
        raise ValueError('Allow 1 GiB of scratch space for Forest Finish')

    frame_data = json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    pine_scene = json.loads((PINE_OUTPUT/'scene.json').read_text())
    reference = json.loads((PINE_OUTPUT/'build-audit.json').read_text())
    road,_ = source_scene()
    if (fingerprint(pine_scene['instances'])!=reference['scene_sha256']
            or fingerprint(road)!=reference['road_sha256']):
        raise ValueError('Road or foliage source differs from the driven build')
    frame = RoadFrame(road,frame_data)
    pine = Container(str(mods/(PINE_WORLD+'.utoc')))
    pine_map = 'acr/Content/Levels/'+PINE_LEVEL
    forward = FORWARD_PATH.replace(MAP+'/',pine_map+'/')
    sources = {p:pine for p in sorted(pine.files) if p.startswith(pine_map+'/')
               or p in (pine_map+'.umap',pine_map+'.ubulk')}

    def art_path(name):
        return '/Game/Stagegen/'+LEVEL_NAME+'/Art/'+name

    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        changed,assets,visual = update_ground(pine.read(forward),game,frame,pine_scene['instances'],folder,
                                              art_path,pine_art)
        if visual['road_section_sha256']!=reference['world']['visual']['road_section_sha256']:
            raise ValueError('The road mesh must match both driven builds')
        archive,cells = pack_level_copy(game,folder,WORLD_STEM,PINE_LEVEL,LEVEL_NAME,sources,{forward:changed},assets)
        menu,rows = menu_archive(mods,folder,TITLE,old_menu=PINE_MENU,menu_stem=MENU_STEM,
                                 source_level=PINE_LEVEL,destination_level=LEVEL_NAME,
                                 source_title=PINE_TITLE,source_display=PINE_TITLE+' (Forward)')
        preview(folder,road,frame,visual,changed)
        packages = sorted(set(archive.files)|set(menu.files))
        for name in NEW:
            (folder/name).replace(SOURCE/name)
        for name in ('BaseColor.png','Normal.png','Packed.png','driver-views.jpg'):
            (folder/name).replace(OUTPUT/name)

    outgoing = {n:owned[n] for n in OLD}
    retained = {n:r for n,r in owned.items() if n not in OLD}
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    swap = dict(build=game.build,destination=str(mods),baseline=BASE_PLAN,actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=packages,menu=rows)
    token = fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    write_plan(swap,token,output=OUTPUT,target=TARGET,title=TITLE,reference=PINE_TITLE,station=STATION,
               summary='The atlas covers the shoulders and forest floor through the bend. The planted grove provides the same direct comparison.')
    from menu_swap import run
    run('menu-swap-plan',None,TARGET)
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,visual=visual,streamed_cells=cells,
         scenery_source_sha256=reference['scene_sha256'],menu=rows,seconds=round(time.perf_counter()-started,2),
         runtime='Pending Free Practice comparison.'))
    print(f'{TITLE}: {cells} streamed cells, swap plan {token}.')
