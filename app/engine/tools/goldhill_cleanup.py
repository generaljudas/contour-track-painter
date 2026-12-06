"""Keep the four Gold Hill cards and prepare a reversible removal of the other project stages."""
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from deployment import GOLD_HILL_LEVEL, RECEIPT, digest, validate_root
from goldhill_bend import LEVEL_NAME as PINE_LEVEL, WORLD_STEM as PINE_WORLD
from goldhill_forest_finish import LEVEL_NAME as FINISH_LEVEL, WORLD_STEM as FINISH_WORLD
from goldhill_woodland import LEVEL_NAME as WOOD_LEVEL, MENU_STEM as WOOD_MENU, WORLD_STEM as WOOD_WORLD
from host import LOCAL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_goldhill_full_plan import BASE_WORLD_INDEX, WORLD_STEM as SURVEY_WORLD
from menu_swap import copy_checked, require_file
from scene import fingerprint
from stage import save
from track_register import active_cards, read_rows


TARGET = 'goldhill-cleanup'
BASE_PLAN = '3d2637d7c5bd90f5'
MENU_STEM = 'pakchunk99-CreatorGoldHillOnlyMenu_14_P'
OUTPUT = ROOT/'out/GoldHillCleanup'
BACKUP = OUTPUT/'rollback'
SOURCE = OUTPUT/'deploy'
EXT = ('.pak','.utoc','.ucas')
KEEP = {GOLD_HILL_LEVEL,PINE_LEVEL,FINISH_LEVEL,WOOD_LEVEL}
RETAIN = tuple(stem+suffix for stem in (Path(BASE_WORLD_INDEX).stem,SURVEY_WORLD,PINE_WORLD,FINISH_WORLD,WOOD_WORLD)
               for suffix in EXT)
NEW = tuple(MENU_STEM+suffix for suffix in EXT)


def baseline():
    previous = json.loads((LOCAL/'lidar-goldhill-woodland-swap-plan.json').read_text())
    token = previous.pop('plan_id')
    if token!=BASE_PLAN or fingerprint(previous)[:16]!=token:
        raise ValueError('Expected the verified Woodland deployment')
    owned = previous['retain'] | previous['actions']['install']
    if not set(RETAIN)<=owned.keys() or len(owned)!=42:
        raise ValueError('Unexpected Gold Hill package inventory')
    return previous,owned


def check_dependencies(retained,removed):
    from native import path_name
    from stagegen.build.container_header import parse
    from stagegen.build.iostore_write import container_header_chunk_id
    from stagegen.extract.zen import Package

    surviving_paths = {p for c in retained.values() for p in c.files}
    removed_names = {path_name(p) for c in removed.values() for p in c.files if p not in surviving_paths}

    def entries(container):
        header = container_header_chunk_id(container.container_id)
        return parse(container.read_entry(container.chunk_index[header])).entries

    retained_ids = {i for c in retained.values() for i in entries(c)}
    lost_ids = {i for c in removed.values() for i in entries(c)}-retained_ids
    inspected = 0
    for name,c in retained.items():
        for entry in entries(c).values():
            if lost_ids.intersection(entry.imports):
                raise ValueError('Retained archive imports a removed package: '+name)
        for path in c.files:
            if not path.endswith(('.umap','.uasset')):
                continue
            names = Package(c.read(path)).names
            if any(value.split('.',1)[0] in removed_names for value in names if value.startswith('/Game/')):
                raise ValueError('Retained world names a removed package: '+path)
            inspected += 1
    return dict(retained_zen_packages_inspected=inspected,removed_package_ids_checked=len(lost_ids))


def pack_menu(folder,control,stock,worlds,kept_worlds):
    from remixer_nine import write_menu_archive
    from stagegen.build import tables

    paths = (tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS)
    old = read_rows(control.read)
    tables_to_write = read_rows(control.read)
    cards = active_cards(stock,old,worlds)
    kept = [c for c in cards if c['id'] in KEEP]
    removed = [c for c in cards if c['id'] not in KEEP]
    kept_providers = {p for c in kept for p in c['provider_utocs']}
    removed_providers = {p for c in removed for p in c['provider_utocs']}
    if ({c['id'] for c in kept}!=KEEP or len(removed)!=9 or kept_providers!=set(kept_worlds)
            or removed_providers!=set(worlds)-set(kept_worlds)):
        raise ValueError('The menu cards and package ownership do not match the approved selection')
    removed_keys = [{c['level'] for c in removed}, {c['id'] for c in removed},
                    {v['id'] for c in removed for v in c['variants']}]
    for tab,keys in zip(tables_to_write,removed_keys):
        tab.rows = [(name,row) for name,row in tab.rows if name not in keys]
    retained_locations = {}
    locations = tables_to_write[-1]
    for name,row in locations.rows:
        handles = locations.handles(row,'Tracks')
        remaining = [key for key in handles if key not in removed_keys[1]]
        retained_locations[name] = remaining
        if remaining!=handles:
            locations.keep_handles(row,'Tracks',set(remaining))

    wrapper = SimpleNamespace(index={p:(control,control.files[p]) for p in paths})
    archive = write_menu_archive(wrapper,{p:t.build() for p,t in zip(paths,tables_to_write,strict=True)},folder,MENU_STEM)
    after = read_rows(archive.read)
    for original,new,keys in zip(old[:3],after[:3],removed_keys,strict=True):
        expected = [row for row in original.rows if row[0] not in keys]
        if new.rows!=expected:
            raise ValueError('A retained level, track or variant row changed')
    for key,row in after[-1].rows:
        if after[-1].handles(row,'Tracks')!=retained_locations[key]:
            raise ValueError('Wrong track order in '+key)
    # Compare the non-track fields as well as the exact location arrays.
    if after[-1].rows!=locations.rows or active_cards(stock,after,kept_worlds)!=kept:
        raise ValueError('The filtered menu did not round trip')
    return archive,dict(kept=kept,removed=removed,levels_removed=len(removed_keys[0]),
                        variants_removed=len(removed_keys[2]),locations_edited=['Wales','Sweden'])


def backup_files(mods,outgoing):
    candidates = {n:[] for n in outgoing}
    for path in (ROOT/'out').rglob('pakchunk99-*'):
        if path.parent!=BACKUP and path.name in candidates and path.is_file() and not path.is_symlink():
            candidates[path.name].append(path)
    BACKUP.mkdir(parents=True,exist_ok=True)
    copied = []
    for name,rec in outgoing.items():
        dest = BACKUP/name
        if dest.exists():
            require_file(dest,rec)
            continue
        for candidate in candidates[name]:
            try:
                require_file(candidate,rec)
            except ValueError:
                continue
            os.link(candidate,dest)
            break
        else:
            require_file(mods/name,rec)
            copy_checked(mods/name,dest,rec)
            copied.append(name)
    return copied


def write_summary(plan,token):
    lines = ['# Keep only the four Gold Hill custom cards','',
             f"Plan `{token}` for ACR build `{plan['build']}`.",
             f"Destination `{plan['destination']}`.",'',
             'All stock stages stay available. The four custom Gold Hill cards keep their current Forward variants and world files.',
             'The cleanup retires nine custom cards from the Wales and Sweden lists. It removes eight unused world archives '
             'and replaces the shared project menu archive. The outgoing files have verified workspace rollback copies.','']
    for heading,key in [('Remove','remove'),('Install','install')]:
        lines.extend(['## '+heading,'','| Exact filename | Bytes | SHA-256 |','| --- | ---: | --- |'])
        for name,rec in plan['actions'][key].items():
            lines.append(f"| `{name}` | {rec['bytes']:,} | `{rec['sha256']}` |")
        lines.append('')
    lines.extend(['## Retain','']+[f'- `{name}`' for name in plan['retain']])
    lines.extend(['','## Menu rows','',
                  'Remove eight level rows, nine track rows and 12 variants. Update the Wales and Sweden track lists. '
                  'All retained level, track and variant rows compare byte for byte.','',
                  '## Restore the previous library','',
                  f'With ACR closed and rollback approved, run `.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`.',''])
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')


def build():
    load_reader()
    prepare_decoder()
    from menu_swap import run
    from stagegen.extract.iostore import Container

    base,owned = baseline()
    game = StageFiles()
    mods = validate_root(game.paks/'~mods')
    owner = json.loads(RECEIPT.read_text())
    if (str(mods)!=base['destination'] or game.build!=base['build'] or owner['destination']!=str(mods)
            or owner['files']!={n:r['sha256'] for n,r in owned.items()}):
        raise ValueError('The game installation differs from the Woodland plan')
    retained = {n:owned[n] for n in RETAIN}
    outgoing = {n:rec for n,rec in owned.items() if n not in retained}
    SOURCE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(OUTPUT).free<sum(v['bytes'] for v in outgoing.values())+1024**3:
        raise ValueError('Allow temporary workspace space for the rollback rehearsal')
    archives = {n:Container(str(mods/n)) for n in owned if n.endswith('.utoc')}
    control = archives.pop(WOOD_MENU+'.utoc')
    kept_worlds = {n:a for n,a in archives.items() if n in retained}
    retired_worlds = {n:a for n,a in archives.items() if n not in retained}
    dependency_check = check_dependencies(kept_worlds,retired_worlds)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        archive,menu = pack_menu(folder,control,read_rows(game.read),archives,kept_worlds)
        packages = sorted(archive.files)
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    copied = backup_files(mods,outgoing)
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan = dict(build=game.build,destination=str(mods),baseline=BASE_PLAN,actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=packages,menu=menu)
    token = fingerprint(plan)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    write_summary(plan,token)
    run('menu-swap-plan',None,TARGET)
    save(OUTPUT/'cleanup-audit.json',dict(plan=token,build=game.build,dependency_check=dependency_check,
         backup_copied_from_install=copied,menu=menu))
    print(f"{token}: {len(outgoing)} outgoing files, {len(incoming)} menu files, {len(retained)} protected files.")
