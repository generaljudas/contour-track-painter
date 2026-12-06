"""Prepare a private Gold Hill forest visibility comparison."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import GOLD_HILL_LEVEL, digest, validate_root
from goldhill_bend import EXTENSIONS, FORWARD_PATH, MAP, menu_archive, pack_level_copy
from goldhill_montane import OUTPUT as MONTANE_OUTPUT, WORLD as MONTANE_WORLD
from goldhill_woodland import LEVEL_NAME as WOOD_LEVEL
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_goldhill_full_plan import WORLD_STEM as SURVEY_WORLD
from lidar_old_fall_replan import (MENU_STEM as OLD_MENU, SOURCE as BACKUP,
                                   TARGET as BASE_TARGET, read_plan)
from menu_swap import require_file
from scene import fingerprint
from stage import save
from track_register import active_cards, read_rows

TARGET = 'goldhill-forest-test'
OUTPUT = ROOT/'out/GoldHillForestTest'
SOURCE = OUTPUT/'deploy'
LEVEL = 'CreatorGoldHillForestTest'
TITLE = 'Gold Hill Divide - Forest Test'
WORLD = 'pakchunk99-CreatorGoldHillForestTest_17_P'
MENU = 'pakchunk99-CreatorGoldHillForestTestMenu_17_P'
OLD = tuple(OLD_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD,MENU) for ext in EXTENSIONS)
START, END = 140, 340


def baseline():
    token, plan = read_plan(BASE_TARGET)
    if token != '53951951204899de':
        raise ValueError('Expected the installed five-card library')
    return plan, plan['retain'] | plan['actions']['install']


def select_witnesses(scene):
    recipe = scene['recipe']
    repeated = {p['mesh'] for p in recipe['palette'] if p.get('instanced')}
    # Free native static actor slots by dropping the old, sparse single-actor
    # accent layer. Keep every repeated plant over the rest of the route.
    items = [{k:v for k,v in p.items() if k not in ('force_static','witness_station_m')}
             for p in scene['instances'] if p['mesh'] in repeated]
    candidates = defaultdict(list)
    for p in items:
        s = p['station_m']
        if START <= s < END and -22 < p['offset_m'] < 0:
            candidates[(int((s-START)//20), p['mesh'])].append(p)
    selected = []
    for group in sorted(candidates):
        plants = candidates[group]
        # Keep multiple witnesses per species every 20 m on the left bank.
        plants.sort(key=lambda p:(abs(abs(p['offset_m'])-8),p['id']))
        selected.extend(plants[:3])
    # The host has a finite number of dormant static-mesh actors.
    selected = selected[:190]
    for p in selected:
        p['force_static'] = True
    keep = {p['id'] for p in selected}
    items = [p for p in items if not (START<=p['station_m']<END and p['offset_m']<0)
             or p['id'] in keep]
    return items, selected


def build():
    load_reader()
    prepare_decoder()
    from goldhill_bend_native import compose_world
    from stagegen.build.rename import level_renamer, rename_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from menu_swap import run
    import numpy as np

    base, owned = baseline()
    game = StageFiles()
    mods = validate_root(game.paks/'~mods')
    if game.build != base['build'] or str(mods) != base['destination']:
        raise ValueError('Installed game differs from approved five-card library')
    for name, record in owned.items():
        require_file(mods/name,record)
    for name in OLD:
        require_file(BACKUP/name,owned[name])
    scene = json.loads((MONTANE_OUTPUT/'scene.json').read_text())
    audit = json.loads((MONTANE_OUTPUT/'build-audit.json').read_text())
    if fingerprint(scene['instances'])!=audit['scene_sha256']:
        raise ValueError('Woodland scene fingerprint differs from the installed build')
    objects, witnesses = select_witnesses(scene)
    if len(witnesses)<80 or len({p['mesh'] for p in witnesses})!=5:
        raise ValueError('Insufficient actor comparisons')
    recipe = scene['recipe']
    wood = Container(str(mods/(MONTANE_WORLD+'.utoc')))
    survey = Container(str(mods/(SURVEY_WORLD+'.utoc')))
    old_menu = Container(str(mods/(OLD_MENU+'.utoc')))
    wood_map = 'acr/Content/Levels/'+WOOD_LEVEL
    forward = FORWARD_PATH.replace(MAP+'/',wood_map+'/')
    sources = {p:wood for p in sorted(wood.files)
               if p.startswith(wood_map+'/') or p in (wood_map+'.umap',wood_map+'.ubulk')}
    original = rename_package(survey.read(MAP+'.umap'),level_renamer(GOLD_HILL_LEVEL,WOOD_LEVEL))
    placement = json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    persistent,actors = compose_world(original,game,scene['assets'],objects,recipe,placement)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    SOURCE.mkdir(parents=True,exist_ok=True)
    retained = {n:r for n,r in owned.items() if n not in OLD}
    stock = read_rows(game.read)
    worlds = {n:Container(str(mods/n)) for n in retained if n.endswith('.utoc')}
    previous = active_cards(stock,read_rows(old_menu.read),worlds)
    if len(previous)!=5:
        raise ValueError('Expected the five current cards')
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        archive,cells = pack_level_copy(game,folder,WORLD,WOOD_LEVEL,LEVEL,sources,
                                        {wood_map+'.umap':persistent},{})
        menu,rows = menu_archive(mods,folder,TITLE,old_menu=OLD_MENU,menu_stem=MENU,
                                 source_level=WOOD_LEVEL,destination_level=LEVEL,
                                 source_title='Gold Hill Divide - Woodland',
                                 source_display='Gold Hill Divide - Woodland (Forward)')
        resulting = active_cards(stock,read_rows(menu.read),{**worlds,WORLD+'.utoc':archive})
        if len(resulting)!=6 or resulting[:-1]!=previous or resulting[-1]['level']!=LEVEL:
            raise ValueError('Unexpected menu changes')
        after = Package(archive.read(forward.replace('/'+WOOD_LEVEL+'/', '/'+LEVEL+'/')))
        before = Package(wood.read(forward))
        hashes = {}
        for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
            a = read_spline_points(after,name)[1]
            b = read_spline_points(before,name)[1]
            np.testing.assert_array_equal(a,b)
            hashes[name] = hashlib.sha256(a.tobytes()).hexdigest()
        # The Forward cell is renamed but every export payload must stay identical.
        if len(after.exports)!=len(before.exports) or any(
                after.export_bytes(a)!=before.export_bytes(b)
                for a,b in zip(after.exports,before.exports,strict=True)):
            raise ValueError('Scenery test changed a Forward cell export')
        packages = sorted(set(archive.files)|set(menu.files))
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan = dict(build=game.build,destination=str(mods),baseline='53951951204899de',
                actions=dict(remove={n:owned[n] for n in OLD},install=incoming),
                retain=retained,packages=packages,menu=rows)
    token = fingerprint(plan)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    lines = ['# Gold Hill forest visibility test','',
             f"Plan `{token}` for build `{game.build}`.",
             f"Destination `{mods}`.",'',
             'Adds Gold Hill Divide - Forest Test (Forward) under Wales and keeps all five current cards.',
             'The road and ground match Woodland. The 200 m comparison starts at the timing gate. '
             'The left bank uses ordinary mesh actors and the right bank uses instanced trees, saplings, shrubs and grass. '
             'The left bank has a limited number of objects so that the render paths can be distinguished.',
             'One level, track and variant row are added and the Wales track list gains one handle.','']
    for key,label in [('remove','Remove current menu'),('install','Install world and menu')]:
        lines += ['## '+label,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f"| `{n}` | {v['bytes']:,} | `{v['sha256']}` |"
                  for n,v in plan['actions'][key].items()]
        lines.append('')
    lines += ['## Restore','',f'With ACR closed, run `.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`.','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,streamed_cells=cells,
         road_spline_sha256=hashes,forward_exports_identical=True,actors=actors,
         witness_counts=dict(Counter(p['mesh'] for p in witnesses)),witnesses=witnesses,
         station_m=[START,END],road_sha256=scene['road_sha256'],
         runtime='Pending game installation and visible comparison'))
    run('menu-swap-plan',None,TARGET)
    print(f'Forest test plan {token}: {len(witnesses)} ordinary plants in the first 200 m.')
