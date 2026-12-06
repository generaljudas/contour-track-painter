"""Build a route-wide native-instancing probe, keeping a baked comparison bend."""
import hashlib
import json
import shutil
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import digest, validate_root
from goldhill_bend import EXTENSIONS, FORWARD_PATH, MAP, pack_level_copy
from goldhill_dense_forest import SOURCE as BACKUP, WORLD as OLD_WORLD
from goldhill_forest_test import LEVEL
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_goldhill_full_plan import WORLD_STEM as SURVEY_WORLD
from lidar_old_fall_replan import read_plan
from menu_swap import require_file
from scene import fingerprint
from stage import save

TARGET = 'goldhill-full-forest-probe'
OUTPUT = ROOT/'out/GoldHillFullForestProbe'
SOURCE = OUTPUT/'deploy'
WORLD = 'pakchunk99-CreatorGoldHillFullForestProbe_21_P'
OLD = tuple(OLD_WORLD + e for e in EXTENSIONS)
NEW = tuple(WORLD + e for e in EXTENSIONS)
INSTANCED = {'SM_SpruceWales01': [240, 350], 'SM_Willow_04a': [60, 100],
             'SM_Willow_01': [60, 100], 'SM_HighGrass_01': [30, 55],
             'SM_WildGrass01': [30, 55]}


def baseline():
    token, plan = read_plan('goldhill-dense-forest')
    if token != 'c001e055b1c7f043':
        raise ValueError('Expected the reviewed dense-forest installation')
    return plan, plan['retain'] | plan['actions']['install']


def build():
    load_reader()
    prepare_decoder()
    from experiments import peak_mib
    from goldhill_bend_native import compose_world
    from goldhill_native_forest import SOURCE as NATIVE_SOURCE, WORLD as NATIVE_WORLD, dress
    from native_foliage_mesh import read_foliage
    from stagegen.build.rename import level_renamer, rename_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    started = time.perf_counter()
    base, owned = baseline()
    game = StageFiles()
    mods = validate_root(game.paks/'~mods')
    if game.build != base['build'] or str(mods) != base['destination']:
        raise ValueError('Installed build or destination changed')
    for name, record in owned.items():
        require_file(mods/name, record)
    for name in OLD:
        require_file(BACKUP/name, owned[name])
    scene = json.loads((ROOT/'out/GoldHillFullForest/scene.json').read_text())
    audit = json.loads((ROOT/'out/GoldHillFullForest/scene-audit.json').read_text())
    plants = scene['instances']
    if audit['build'] != game.build or fingerprint(plants) != audit['scene_sha256']:
        raise ValueError('Rebuild the route-wide scene for this game build')
    if shutil.disk_usage(ROOT).free < 3*1024**3:
        raise ValueError('Need 3 GiB of free workspace space for build and rollback')
    placement = json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    near = [p for p in plants if 140 <= p['station_m'] < 340]
    groups = {name:(read_foliage(game, scene['assets'][name]['path']),
                    [p for p in near if p['mesh'] == name]) for name in audit['counts']}
    current = Container(str(mods/(OLD_WORLD+'.utoc')))
    native = Container(str(NATIVE_SOURCE/(NATIVE_WORLD+'.utoc')))
    world = 'acr/Content/Levels/'+LEVEL
    forward = FORWARD_PATH.replace(MAP+'/', world+'/')
    print('Baking the revised 200 m comparison bend.', flush=True)
    changed_forward, near_audit = dress(native.read(forward), game, scene, placement, forest_groups=groups)

    distant = [{k:v for k,v in p.items() if k != 'force_static'} for p in plants
               if p['mesh'] in INSTANCED and not 140 <= p['station_m'] < 340]
    instanced_recipe = dict(scene['recipe'])
    instanced_recipe['palette'] = [{**p, 'instanced': True, 'cull_m': INSTANCED[p['mesh']]}
                                   for p in scene['recipe']['palette'] if p['mesh'] in INSTANCED]
    survey = Container(str(mods/(SURVEY_WORLD+'.utoc')))
    persistent = rename_package(survey.read(MAP+'.umap'),
                                level_renamer('CreatorRallyGravelB', LEVEL))
    print(f'Preparing {len(distant):,} experimental native instances for the rest of the route.', flush=True)
    changed_persistent, instance_audit = compose_world(persistent, game, scene['assets'], distant,
                                                       instanced_recipe, placement)
    sources = {p:current for p in sorted(current.files)}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    SOURCE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        archive, cells = pack_level_copy(game, folder, WORLD, LEVEL, LEVEL, sources,
                         {forward:changed_forward, world+'.umap':changed_persistent}, {})
        before, after = Package(current.read(forward)), Package(archive.read(forward))
        splines = {}
        for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
            a, b = read_spline_points(before,name)[1].tobytes(), read_spline_points(after,name)[1].tobytes()
            if a != b:
                raise ValueError('Gameplay spline changed: '+name)
            splines[name] = hashlib.sha256(a).hexdigest()
        if any(current.read(p) != archive.read(p) for p in sources if p not in (forward,world+'.umap')):
            raise ValueError('A non-scenery package changed')
        packages = sorted(archive.files)
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan = dict(build=game.build,destination=str(mods),baseline='c001e055b1c7f043',
                actions=dict(remove={n:owned[n] for n in OLD},install=incoming),
                retain={n:r for n,r in owned.items() if n not in OLD},packages=packages,
                menu=dict(tables_changed=0,variant=LEVEL+'FullForward'))
    token = fingerprint(plan)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    lines = ['# Gold Hill route-wide forest rendering probe','',
             f"Plan `{token}` for build `{game.build}`. Destination `{mods}`.",'',
             'Replaces Forest Test under the existing card; the other five cards and all menu tables remain unchanged.',
             'The first 200 m have revised baked foliage. The remainder uses experimental native instances; '
             'this path was previously reported bare and visibility, performance and culling are unverified. '
             'Five meshes fit the available components; young spruce is retained only in the baked bend.',
             'Driving data, tree collision and gravel audio are unchanged.','']
    for key, title in [('remove','Remove'),('install','Install')]:
        lines += ['## '+title,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f"| `{n}` | {r['bytes']:,} | `{r['sha256']}` |" for n,r in plan['actions'][key].items()]
        lines.append('')
    lines += ['## Restore','',f'`.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,road_sha256=scene['road_sha256'],
         near_counts=dict(Counter(p['mesh'] for p in near)),near=near_audit,instances=instance_audit,
         omitted_outside_bend=dict(SM_SpruceWales03=sum(p['mesh']=='SM_SpruceWales03' and
                                  not 140 <= p['station_m'] < 340 for p in plants)),
         streamed_cells=cells,spline_sha256=splines,other_packages_byte_identical=True,
         elapsed_seconds=round(time.perf_counter()-started,2),peak_working_set_mib=peak_mib(),
         runtime='Not installed or visually verified; instance path previously reported bare'))
    print(f'Prepared experimental route-wide forest plan {token}.',flush=True)


if __name__ == '__main__':
    build()
