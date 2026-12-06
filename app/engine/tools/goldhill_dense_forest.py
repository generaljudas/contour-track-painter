"""Build a denser summer forest with local ACR assets and explicit shadow settings."""
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import digest,validate_root
from goldhill_bend import EXTENSIONS,FORWARD_PATH,MAP,pack_level_copy,source_scene
from goldhill_bend_scene import asset_catalog
from goldhill_forest_test import LEVEL
from goldhill_native_forest import (SOURCE as BACKUP, TARGET as PREVIOUS_TARGET,
                                    WORLD as PREVIOUS_WORLD,dress)
from goldhill_woodland_scene import compose
from host import LOCAL,ROOT,StageFiles,load_reader,prepare_decoder
from lidar_old_fall_replan import read_plan
from menu_swap import require_file
from scene import fingerprint
from stage import save

TARGET='goldhill-dense-forest'
OUTPUT=ROOT/'out/GoldHillDenseForest'
SOURCE=OUTPUT/'deploy'
RECIPE=ROOT/'recipes/gold-hill-dense-forest.json'
WORLD='pakchunk99-CreatorGoldHillDenseForest_20_P'
OLD=tuple(PREVIOUS_WORLD+ext for ext in EXTENSIONS)
NEW=tuple(WORLD+ext for ext in EXTENSIONS)
LIMITS={'SM_SpruceWales01':3,'SM_SpruceWales03':5,'SM_Willow_04a':55,
        'SM_Willow_01':45,'SM_HighGrass_01':100,'SM_WildGrass01':100}


def baseline():
    token,plan=read_plan(PREVIOUS_TARGET)
    if token!='af0e3ba87453bbdd':
        raise ValueError('Expected the installed native forest comparison')
    return plan,plan['retain']|plan['actions']['install']


def choose(objects,recipe):
    bins=defaultdict(list)
    for plant in objects:
        bins[(plant['section'],plant['mesh'],1 if plant['offset_m']>0 else -1)].append(plant)
    result=defaultdict(list)
    for (_,mesh,_),items in sorted(bins.items()):
        items.sort(key=lambda p:hashlib.sha256(f"{recipe['seed']}/{p['id']}".encode()).digest())
        result[mesh].extend(items[:LIMITS[mesh]])
    return dict(result)


def build():
    load_reader()
    prepare_decoder()
    from goldhill_bend_native import asset_file
    from menu_swap import run
    from native_foliage_mesh import read_foliage
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from experiments import peak_mib

    started=time.perf_counter()
    base,owned=baseline()
    game=StageFiles()
    mods=validate_root(game.paks/'~mods')
    if game.build!=base['build'] or mods!=Path(base['destination']):
        raise ValueError('The active ACR build or installation changed')
    for name,record in owned.items():
        require_file(mods/name,record)
    for name in OLD:
        require_file(BACKUP/name,owned[name])
    recipe=json.loads(RECIPE.read_text())
    road,_=source_scene()
    road_hash=fingerprint(road)
    catalog=asset_catalog(game,recipe)
    candidates=compose(road,recipe,catalog)
    repeat=compose(road,recipe,catalog)
    if fingerprint(candidates)!=fingerprint(repeat) or fingerprint(road)!=road_hash:
        raise ValueError('Forest composition or protected road changed on repeat')
    chosen=choose(candidates,recipe)
    if set(chosen)!=set(LIMITS) or sum(map(len,chosen.values()))<5000:
        raise ValueError('Insufficient summer foliage for the requested density')
    if any(p['road_clearance_m']<.30 for plants in chosen.values() for p in plants):
        raise ValueError('A foliage footprint enters the driving corridor')
    groups={}
    for name,plants in chosen.items():
        mesh=read_foliage(game,catalog[name]['path'])
        for section in mesh['sections']:
            material=Package(game.read(asset_file(section['material'])))
            if any('snow' in n.lower() for n in material.names):
                raise ValueError('Summer palette includes a snow-named material: '+section['material'])
        groups[name]=(mesh,plants)
    print(f"Prepared {sum(map(len,chosen.values())):,} placements in {time.perf_counter()-started:.1f} seconds.",flush=True)
    scene=dict(recipe=recipe,assets=catalog,road_sha256=road_hash,instances=candidates)
    previous=Container(str(mods/(PREVIOUS_WORLD+'.utoc')))
    world_path='acr/Content/Levels/'+LEVEL
    forward=FORWARD_PATH.replace(MAP+'/',world_path+'/')
    sources={p:previous for p in sorted(previous.files)}
    placement=json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    changed,summary=dress(previous.read(forward),game,scene,placement,forest_groups=groups)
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
    plan=dict(build=game.build,destination=str(mods),baseline='af0e3ba87453bbdd',
              actions=dict(remove={n:owned[n] for n in OLD},install=incoming),
              retain={n:r for n,r in owned.items() if n not in OLD},packages=packages,
              menu=dict(tables_changed=0,variant=LEVEL+'FullForward'))
    token=fingerprint(plan)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    lines=['# Gold Hill dense summer forest','',f"Plan `{token}` for build `{game.build}`.",
           f"Destination `{mods}`.",'',
           'Replaces Forest Test world under the same card. All six menu cards remain.',
           f"The 200 m section contains {sum(map(len,chosen.values())):,} placements using local summer foliage. "
           'Original material sections, UVs, vertex colours and tangent directions are carried through the procedural mesh. '
           'Dynamic and two-sided shadow flags are enabled. Appearance and frame times require an in-game drive.','']
    for key,label in [('remove','Remove'),('install','Install')]:
        lines+=['## '+label,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f"| `{name}` | {rec['bytes']:,} | `{rec['sha256']}` |"
                  for name,rec in plan['actions'][key].items()]
        lines.append('')
    lines+=['## Restore','',f'With ACR closed, run `.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`.','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,scenery=summary,
         selected_ids_sha256=fingerprint([p['id'] for plants in chosen.values() for p in plants]),
         scene_sha256=fingerprint(candidates),road_sha256=road_hash,streamed_cells=cells,
         road_spline_sha256=hashes,other_packages_byte_identical=True,
         cast_dynamic_shadow=True,cast_two_sided_shadow=True,
         seconds=round(time.perf_counter()-started,2),peak_working_set_mib=peak_mib(),
         runtime='Awaiting game installation and cockpit inspection'))
    run('menu-swap-plan',None,TARGET)
    print(f'Dense summer forest plan {token}.')
