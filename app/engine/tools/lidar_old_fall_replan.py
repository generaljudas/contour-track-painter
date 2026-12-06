"""Register the checked Long Ascent world in the installed four-card menu."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from deployment import digest, validate_root
from goldhill_bend import EXTENSIONS, menu_archive
from goldhill_cleanup import MENU_STEM as OLD_MENU, SOURCE as BACKUP
from goldhill_montane import TARGET as MONTANE_TARGET
from goldhill_woodland import LEVEL_NAME as WOODLAND
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_old_fall_long import (LEVEL_NAME, OUTPUT as BUILD_OUTPUT, SOURCE as BUILD_SOURCE,
                                 TARGET as BUILD_TARGET, WORLD_STEM)
from menu_swap import copy_checked, require_file
from scene import fingerprint
from stage import save
from track_register import active_cards, read_rows


TARGET = 'lidar-old-fall-long-current'
OUTPUT = ROOT/'out/OldFallRiverLongCurrent'
SOURCE = OUTPUT/'deploy'
MENU_STEM = 'pakchunk99-CreatorOldFallRiverLongMenu_16_P'
OLD = tuple(OLD_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD_STEM,MENU_STEM) for ext in EXTENSIONS)
TITLE = 'Old Fall River - Long Ascent'


def read_plan(name):
    plan = json.loads((LOCAL/(name+'-swap-plan.json')).read_text())
    token = plan.pop('plan_id')
    if fingerprint(plan)[:16]!=token:
        raise ValueError('Saved plan hash mismatch: '+name)
    return token,plan


def baseline():
    token,plan = read_plan(MONTANE_TARGET)
    owned = plan['retain'] | plan['actions']['install']
    if len(owned)!=18 or not set(OLD)<=owned.keys():
        raise ValueError('Expected the four-card Gold Hill menu and five world archives')
    return token,plan,owned


def write_plan(swap,token):
    lines = ['# Old Fall River - Long Ascent', '',
             f"Plan `{token}` for Steam build `{swap['build']}`.", '',
             f"Destination `{swap['destination']}`.", '',
             'Free Practice → Wales → **Old Fall River - Long Ascent (Forward)**. '
             'The surveyed gravel course has 10.510 timed kilometres and 729 m of climb across the survey.',
             '', 'Adds one row each to DT_Levels, DT_Tracks and DT_TracksVariants and appends one handle '
             'to DT_TracksLocations/Wales. Every existing row outside the Wales track list compares byte for byte. '
             'All 15 installed Gold Hill world files are retained, including the new Woodland art pass.', '']
    for key, title in [('remove','Remove the current menu archive'),('install','Install the long course and revised menu')]:
        lines.extend(['## '+title, '', '| Filename | Bytes | SHA-256 |', '| --- | ---: | --- |'])
        lines.extend(f"| `{n}` | {r['bytes']:,} | `{r['sha256']}` |" for n,r in swap['actions'][key].items())
        lines.append('')
    lines.extend(['## First drive', '',
                  'Run in offline Free Practice. Confirm you reach the cockpit and the car has gravel contact. '
                  'Drive through both splits and the flying finish. Test a manual reset before and after halfway, '
                  'plus a restart to the opening approach.', '',
                  'With ACR closed, restore the four-card menu and remove the Long Ascent files with', '',
                  '```powershell',f'.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}','```',''])
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')


def build():
    load_reader()
    prepare_decoder()
    from menu_swap import run
    from stagegen.extract.iostore import Container

    base,old,owned = baseline()
    source_token,source_plan = read_plan(BUILD_TARGET)
    audited = json.loads((BUILD_OUTPUT/'build-audit.json').read_text())
    game = StageFiles()
    mods = validate_root(game.paks/'~mods')
    if (str(mods)!=old['destination'] or game.build!=old['build'] or game.build!=source_plan['build']
            or audited['plan']!=source_token or audited['build']!=game.build):
        raise ValueError('The verified Long Ascent world or current game build changed')
    for name,record in owned.items():
        require_file(mods/name,record)
    outgoing = {n:owned[n] for n in OLD}
    retained = {n:r for n,r in owned.items() if n not in OLD}
    for name,record in outgoing.items():
        require_file(BACKUP/name,record)

    SOURCE.mkdir(parents=True,exist_ok=True)
    world_records = {WORLD_STEM+ext:source_plan['actions']['install'][WORLD_STEM+ext] for ext in EXTENSIONS}
    gates = audited['placement']['timing']['proposed_timing_gates_m']
    old_menu = Container(str(mods/(OLD_MENU+'.utoc')))
    worlds = {n:Container(str(mods/n)) for n in retained if n.endswith('.utoc')}
    stock = read_rows(game.read)
    previous = active_cards(stock,read_rows(old_menu.read),worlds)
    if len(previous)!=4 or WOODLAND not in {c['level'] for c in previous}:
        raise ValueError('Expected the installed four Gold Hill cards')

    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        for name,record in world_records.items():
            copy_checked(BUILD_SOURCE/name,folder/name,record)
        world = Container(str(folder/(WORLD_STEM+'.utoc')))
        menu,rows = menu_archive(mods,folder,TITLE,old_menu=OLD_MENU,menu_stem=MENU_STEM,
                                 source_level=WOODLAND,destination_level=LEVEL_NAME,
                                 source_title='Gold Hill Divide - Woodland',
                                 source_display='Gold Hill Divide - Woodland (Forward)',timing_gates=gates)
        mounted = {**worlds,WORLD_STEM+'.utoc':world}
        proposed = active_cards(stock,read_rows(menu.read),mounted)
        if (len(proposed)!=5 or proposed[:-1]!=previous or proposed[-1]['level']!=LEVEL_NAME
                or proposed[-1]['provider_utocs']!=[WORLD_STEM+'.utoc'] or rows['timed_km']!=10.51):
            raise ValueError('The new card or a retained card failed readback')
        targets = sorted(set(world.files)|set(menu.files))
        if set(targets)&{p for c in worlds.values() for p in c.files}:
            raise ValueError('New course overlaps a retained Gold Hill package')
        incoming = {n:dict(bytes=(folder/n).stat().st_size,sha256=digest(folder/n)) for n in NEW}
        if any(incoming[n]!=record for n,record in world_records.items()):
            raise ValueError('The Long Ascent world bytes changed')
        for name in NEW:
            (folder/name).replace(SOURCE/name)

    swap = dict(build=game.build,destination=str(mods),baseline=base,actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=targets,menu=rows,world_verified_by=source_token)
    token = fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    write_plan(swap,token)
    run('menu-swap-plan',None,TARGET)
    save(OUTPUT/'menu-audit.json',dict(plan=token,build=game.build,base=base,world_verified_by=source_token,
         unchanged_world=world_records,retained_cards=previous,added_card=proposed[-1],menu=rows))
    print(f'{TITLE}: plan {token}, {len(retained)} retained files, {sum(r["bytes"] for r in incoming.values()):,} incoming bytes.')

