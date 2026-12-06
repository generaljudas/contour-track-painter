"""Build full-course environment art for the existing Woodland world and menu entry."""
import hashlib
import json
import shutil
import time
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import GOLD_HILL_LEVEL, digest, validate_root
from goldhill_bend import EXTENSIONS, FORWARD_PATH, MAP, pack_level_copy, source_scene
from goldhill_bend_scene import asset_catalog
from goldhill_forest_finish import LEVEL_NAME as FINISH_LEVEL, WORLD_STEM as FINISH_WORLD
from goldhill_woodland import (LEVEL_NAME, SOURCE as BACKUP, WORLD_STEM as OLD_WORLD,
                               OUTPUT as PREVIOUS_OUTPUT, remove_prototype_plants, summarize)
from goldhill_woodland_scene import SECTION, compose, regenerate_section
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_goldhill_full_plan import WORLD_STEM as SURVEY_WORLD
from menu_swap import require_file
from scene import fingerprint
from stage import save

TARGET = 'lidar-goldhill-montane'
OUTPUT = ROOT/'out/GoldHillMontane'
SOURCE = OUTPUT/'deploy'
RECIPE = ROOT/'recipes/gold-hill-woodland-montane.json'
BASE_PLAN = '80d69ce2efd0bd2f'
WORLD = 'pakchunk99-CreatorGoldHillMontane_15_P'
OLD = tuple(OLD_WORLD+ext for ext in EXTENSIONS)
NEW = tuple(WORLD+ext for ext in EXTENSIONS)


def baseline():
    plan = json.loads((LOCAL/'goldhill-cleanup-swap-plan.json').read_text())
    token = plan.pop('plan_id')
    if token!=BASE_PLAN or fingerprint(plan)[:16]!=token:
        raise ValueError('Expected the verified four-card Gold Hill cleanup')
    return plan, plan['retain'] | plan['actions']['install']


def art(name):
    return '/Game/Stagegen/'+LEVEL_NAME+'/Montane/'+name


def write_plan(plan,token):
    lines = ['# Replace the Woodland world with the Gold Hill montane art pass', '',
             f"Plan `{token}` for build `{plan['build']}`.",
             f"Destination `{plan['destination']}`.", '',
             'The swap replaces the existing Woodland world. All four menu tables are byte-identical. '
             'The 3.720 km entry remains Gold Hill Divide - Woodland (Forward) in Wales.',
             'Survey Run, Pine Bend and Forest Finish are retained. The previous Woodland trio has a verified rollback source.', '']
    for key, title in [('remove','Remove'),('install','Install')]:
        lines.extend(['## '+title, '', '| File | Bytes | SHA-256 |', '| --- | ---: | --- |'])
        lines.extend(f"| `{n}` | {r['bytes']:,} | `{r['sha256']}` |" for n,r in plan['actions'][key].items())
        lines.append('')
    lines.extend(['## Free Practice check', '',
                  'Use the same car, camera, time and weather as a Forest Finish comparison. Look at the '
                  'gravel margin and the taller grass and shrubs around the first two corners. '
                  'Check the mix of conifers, openings and grass well past the first kilometre. '
                  'The native actor comparison is most concentrated 20 m and 170 m after timing.', '',
                  'With ACR closed, restore the previous Woodland world with', '',
                  '```powershell',f'.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}','```',''])
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')


def build(recipe_path=RECIPE):
    load_reader()
    prepare_decoder()
    from goldhill_bend_native import art_path as pine_art, compose_world
    from goldhill_montane_ground import dress_ground
    from stagegen.build.rename import level_renamer, rename_package
    from stagegen.extract.iostore import Container

    started = time.perf_counter()
    base,owned = baseline()
    game = StageFiles()
    game.read = lru_cache(maxsize=24)(game.read)
    mods = validate_root(game.paks/'~mods')
    if str(mods)!=base['destination'] or game.build!=base['build']:
        raise ValueError('The active Steam installation differs from the four-card baseline')
    for n,record in owned.items():
        require_file(mods/n,record)
    outgoing = {n:owned[n] for n in OLD}
    for n,record in outgoing.items():
        require_file(BACKUP/n,record)
    SOURCE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(OUTPUT).free<2*1024**3:
        raise ValueError('Allow 2 GiB of temporary workspace for the Woodland art pass')

    recipe = json.loads(recipe_path.read_text())
    road,original = source_scene()
    road_sha = fingerprint(road)
    validate_recipe(recipe,road)
    catalog = asset_catalog(game,recipe)
    instances = compose(road,recipe,catalog)
    cold_scene_s = round(time.perf_counter()-started,2)
    repeated = compose(road,recipe,catalog)
    fingerprint_primary = fingerprint(instances)
    if (fingerprint_primary!=fingerprint(repeated) or fingerprint(road)!=road_sha
            or len({p['id'] for p in instances})!=len(instances)):
        raise ValueError('Identical seed did not reproduce the scenery with an unchanged road')
    del repeated
    seed_b = recipe['seed']+1
    alternate = compose(road,{**recipe,'seed':seed_b},catalog)
    if fingerprint(alternate)==fingerprint_primary or fingerprint(road)!=road_sha:
        raise ValueError('The seed comparison must produce different scenery with the same road')
    coverage = check_coverage(instances,road)
    alternate_coverage = check_coverage(alternate,road)
    pilot_section = int((recipe['station_m'][0]+recipe['station_m'][1])/2)//SECTION
    repaint = regenerate_section(road,recipe,catalog,instances,pilot_section,'grass',seed_b)
    def protected(rows):
        return [p for p in rows if p['section']!=pilot_section or p['layer']!='grass' or 'witness_station_m' in p]
    if (fingerprint(protected(repaint))!=fingerprint(protected(instances))
            or fingerprint(repaint)==fingerprint(instances) or fingerprint(road)!=road_sha):
        raise ValueError('A scoped grass edit must change only its selected placement layer')
    print(f"Composed {len(instances):,} placements and verified two seeds in {time.perf_counter()-started:.1f} s",flush=True)
    from goldhill_montane_review import contact_sheet
    previous_scene = json.loads((PREVIOUS_OUTPUT/'scene.json').read_text())
    views = contact_sheet(road,[('Installed Woodland',previous_scene['instances'],previous_scene['assets']),
                               ('Montane',instances,catalog),('Alternate seed',alternate,catalog)],
                          [160,310,1320,2620,3550],OUTPUT/'scenery-coverage.png')
    save(OUTPUT/'camera-coverage.json', views)

    finish = Container(str(mods/(FINISH_WORLD+'.utoc')))
    survey = Container(str(mods/(SURVEY_WORLD+'.utoc')))
    previous = Container(str(mods/(OLD_WORLD+'.utoc')))
    previous_map = 'acr/Content/Levels/'+LEVEL_NAME
    finish_map = 'acr/Content/Levels/'+FINISH_LEVEL
    forward = FORWARD_PATH.replace(MAP+'/',previous_map+'/')
    finish_forward = FORWARD_PATH.replace(MAP+'/',finish_map+'/')
    previous_main = previous_map+'.umap'
    sources = {p:previous for p in sorted(previous.files)}
    placement = json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    original_map = rename_package(survey.read(MAP+'.umap'),level_renamer(GOLD_HILL_LEVEL,LEVEL_NAME))
    persistent,actors = compose_world(original_map,game,catalog,instances,recipe,placement)
    unplanted,visual = remove_prototype_plants(finish.read(finish_forward),road,original,recipe['station_m'])
    expected = json.loads((ROOT/'out/GoldHillWoodland/build-audit.json').read_text())
    if visual['road_section_sha256']!=expected['visual']['road_section_sha256']:
        raise ValueError('Woodland art changed the surveyed road')
    retextured,assets,terrain = dress_ground(unplanted,game,pine_art,art)
    fwd = rename_package(retextured,level_renamer(FINISH_LEVEL,LEVEL_NAME))
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        changed = {previous_main:persistent,forward:fwd}
        archive,cells = pack_level_copy(game,folder,WORLD,LEVEL_NAME,LEVEL_NAME,sources,changed,assets)
        gameplay = check_gameplay(archive,previous,previous_main,forward)
        packages = sorted(archive.files)
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    print(f"Reopened {len(packages)} native paths and preserved {cells} streamed cells.",flush=True)
    retained = {n:r for n,r in owned.items() if n not in outgoing}
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    swap = dict(build=game.build,destination=str(mods),baseline=BASE_PLAN,
                actions=dict(remove=outgoing,install=incoming),retain=retained,packages=packages,
                menu=dict(tables_changed=0,variant=LEVEL_NAME+'FullForward',timed_km=3.72))
    token = fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    write_plan(swap,token)
    from menu_swap import run
    run('menu-swap-plan',None,TARGET)

    save(OUTPUT/'scene.json',dict(recipe=recipe,assets=catalog,road_sha256=road_sha,instances=instances))
    save(OUTPUT/'seed-comparison.json', dict(road_sha256=road_sha,
         seeds=[dict(seed=seed,count=len(objects),sha256=fingerprint(objects),coverage=cover)
                for seed,objects,cover in [(recipe['seed'],instances,coverage),(seed_b,alternate,alternate_coverage)]]))
    from experiments import peak_mib
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,visual=visual,terrain=terrain,
         streamed_cells=cells,actors=actors,gameplay=gameplay,stations_m=recipe['station_m'],
         coverage=coverage,stats=summarize(instances,catalog),road_sha256=road_sha,
         scoped_edit=dict(section=pilot_section,layer='grass',seed=seed_b,protected_instances=len(protected(instances))),
         scene_sha256=fingerprint_primary,scene_first_pass_seconds=cold_scene_s,
         peak_working_set_mib=peak_mib(),
         seconds=round(time.perf_counter()-started,2),runtime='Pending approved swap and Free Practice review.'))
    print(f"Plan {token}. {len(instances):,} placements. {sum(r['bytes'] for r in incoming.values()):,} incoming bytes.")


def validate_recipe(recipe,road):
    from goldhill_woodland_scene import BANDS

    if (recipe['version']!=1 or type(recipe['seed']) is not int
            or not 0<=recipe['station_m'][0]<recipe['station_m'][1]<=road['station'][-1]):
        raise ValueError('Expected a version 1 seeded scenery recipe within the survey')
    names = [p['mesh'] for p in recipe['palette']]
    if len(names)!=len(set(names)) or sum(bool(p.get('instanced')) for p in recipe['palette'])!=5:
        raise ValueError('Require unique palette assets and five native instance slots')
    if any(not 0<a<=b<=4 for a,b in (p['scale'] for p in recipe['palette'])):
        raise ValueError('Invalid palette scale')
    for layer, (along, across, first, last) in recipe['bands'].items():
        if layer not in BANDS or not .5<=along<=60 or not .5<=across<=20 or not .4<=first<last<=60:
            raise ValueError('Invalid planting band '+layer)
    for patch in recipe['habitats']['patches']:
        if (not 0<=patch['from_m']<patch['to_m']<=road['station'][-1] or patch['side'] not in (-1,0,1)
                or any(k not in BANDS or not 0<=v<=2 for k,v in patch['density'].items())):
            raise ValueError('Invalid local habitat patch')


def check_coverage(objects,road):
    from collections import Counter

    if not objects or any(p['road_clearance_m']<.30 for p in objects):
        raise ValueError('Vegetation must clear the gravel')
    groups = {i:Counter() for i in range(int(road['station'][-1]//100)+1)}
    for p in objects:
        if p['section']!=int(p['station_m']//SECTION):
            raise ValueError('Instance crossed the boundary of its authored section')
        groups[int(p['station_m']//100)][p['layer']]+=1
    full = [v for i,v in groups.items() if (i+1)*100<=road['station'][-1]]
    if any(not all(group[layer] for layer in ('grass','shrub','canopy')) for group in full):
        raise ValueError('The art pass left an incomplete 100 m route interval')
    return dict(full_100_m_intervals=len(full),minimum_placements_per_100_m=min(sum(v.values()) for v in full),
                sections=[dict(from_m=i*100,counts=dict(group)) for i,group in groups.items()])


def check_gameplay(after,before,main,forward):
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    other = sorted(set(before.files)-{main,forward})
    if any(after.read(path)!=before.read(path) for path in other):
        raise ValueError('A non-scenery native path changed')
    cell, prev = Package(after.read(forward)),Package(before.read(forward))
    hashes = {}
    for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
        points = read_spline_points(cell,name)[1].tobytes()
        if points!=read_spline_points(prev,name)[1].tobytes():
            raise ValueError('Changed driving spline '+name)
        hashes[name] = hashlib.sha256(points).hexdigest()
    if len(cell.exports)!=len(prev.exports):
        raise ValueError('Forward exports changed')
    changed = [e.name for e, prior in zip(cell.exports,prev.exports,strict=True)
               if cell.export_bytes(e)!=prev.export_bytes(prior)]
    if changed!=['MeshComponent']:
        raise ValueError('Forward nonvisual data changed: '+repr(changed))
    return dict(protected_splines=hashes,byte_identical_other_paths=len(other),
                other_forward_exports_identical=True,shared_kunos_baked_data_and_notes=True)

