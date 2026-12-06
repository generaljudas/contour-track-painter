"""Build four local survey stages and a reversible menu update for the existing installation."""
import json
import os
import shutil
import struct
import subprocess
import time
from functools import lru_cache
from pathlib import Path

from deployment import (FULL_SURVEY_LEVELS, FULL_SURVEY_MENU, FULL_SURVEY_NAMES,
                        HAFREN_TWENTY_NAMES, LIDAR_LEVELS, LIDAR_MENU_STEM, LIDAR_NAMES,
                        LONG_NAMES, NINE_NAMES, RECEIPT, digest, validate_root)
from forest_menu import set_sector_lengths
from host import LOCAL, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder
from lidar_scene import build_scene
from menu_swap import require_file
from scene import fingerprint
from stage import save

OUTPUT = ROOT/'out/LidarStages'
SOURCES = ROOT/'out/LidarSources'
PREVIOUS = ROOT/'out/RemixerHafrenTwenty/deploy'
FULL_OUTPUT = ROOT/'out/LidarFullStages'
FULL_SOURCES = ROOT/'out/LidarFullSources'
MINIMUM_TIMED_METRES = 3000


def driver_views(full=False):
    from lidar_scene import environment_for
    from review import review
    for level,sample in load_courses(full).items():
        road,placements = build_scene(sample)
        folder = (FULL_OUTPUT if full else OUTPUT)/level
        settings = environment_for(sample)
        road_hash = fingerprint(road)
        record = folder/'survey-build.json'
        if record.exists():
            baked=json.loads(record.read_text())
            if (baked['road_sha256']!=road_hash or
                ('placements_sha256' in baked and baked['placements_sha256']!=fingerprint(placements))):
                raise ValueError(f'Rebuild {level} to review its current geometry and scenery')
        save(folder/'road.json',road)
        save(folder/'scene.json',dict(version=1,road_sha256=road_hash,environment=settings,instances=placements))
        length = road['station'][-1]
        stations = [round(f*length) for f in (.10,.35,.62,.84)]
        review({**road,'mesh':road['driving_mesh']},settings,placements,folder/'views',stations)


def load_courses(full=False):
    sources,levels = (FULL_SOURCES,FULL_SURVEY_LEVELS) if full else (SOURCES,LIDAR_LEVELS)
    courses = []
    for path in sorted(sources.glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if isinstance(data, dict) and 'center' in data and 'heights' in data:
            courses.append(data)
    ordered = []
    for surface in ('gravel', 'asphalt'):
        subset = sorted((s for s in courses if s['surface'] == surface), key=lambda s: s['id'])
        if len(subset) != 2:
            raise ValueError(f'Expected two {surface} survey profiles in {sources}, found {len(subset)}')
        ordered.extend(subset)
    if len({s['name'] for s in ordered}) != 4 or len({s['id'] for s in ordered}) != 4:
        raise ValueError('Expected four distinct courses')
    return dict(zip(levels, ordered))


def build_tables(control, courses):
    from stagegen.build import tables
    from stagegen.extract.zen import Package

    paths = (tables.T_LEVELS, tables.T_TRACKS, tables.T_VARIANTS, tables.T_LOCATIONS)
    tabs = [tables.Table(Package(control.read(path))) for path in paths]
    originals = [{name:bytes(row) for name, row in tab.rows} for tab in tabs]
    levels, tracks, variants, locations = tabs
    prior_wales = locations.handles(locations.row('Wales'), 'Tracks')
    fwd_template, = [v for v in tracks.handles(tracks.row(SOURCE), 'TracksVariants') if v.endswith('FullForward')]
    for course in courses:
        level, title, gates = course['level'], course['name'], course['sector_stations_m']
        if any(level == name for name, _ in levels.rows):
            raise ValueError(f'Level exists: {level}')
        tables._add_stage(*tabs, SOURCE, level, title)
        tracks.keep_handles(tracks.row(level), 'TracksVariants', {level+'FullForward'})
        variants.rows = [(key, row) for key, row in variants.rows if key != level+'FullReverse']
        row = variants.row(level+'FullForward')
        if row.count(struct.pack('<f', 4.8)) != 1:
            raise ValueError('Unexpected stock forward distance field')
        distance_km = (gates[-1] - gates[0]) / 1000
        variants.set_float(row, 4.8, distance_km)
        set_sector_lengths(row, variants.row(fwd_template), gates)
        surface = 'Tarmac' if course['surface'] == 'asphalt' else 'Gravel'
        handle = b'\x00\x05' + variants.fname('SurfaceTypes')
        old = handle + variants.fname('Gravel')
        if row.count(old) != 5:
            raise ValueError('Unexpected Hafren variant surface handles')
        row[:] = row.replace(old, handle + variants.fname(surface))
        # Every stock tarmac variant on this build uses TarmacSnow. Cloning the
        # Welsh gravel row also clones its separate tyre-selection handle.
        if surface == 'Tarmac':
            tyre_handle = b'\x00\x05' + variants.fname('TireCompoundsSets')
            donor_tyres = tyre_handle + variants.fname('GravelOnly')
            if row.count(donor_tyres) != 1 or 'TarmacSnow' not in variants.pk.names:
                raise ValueError('Unexpected stock tyre-compound set for a tarmac variant')
            row[:] = row.replace(donor_tyres, tyre_handle + variants.fname('TarmacSnow'))
    contents = {p:t.build() for p,t in zip(paths,tabs)}
    loaded = [tables.Table(Package(contents[p])) for p in paths]
    lv, tr, va, loc = loaded
    expected_counts = (4,4,4,0)
    for tab, before, extra in zip(loaded, originals, expected_counts):
        if len(tab.rows) != len(before) + extra:
            raise ValueError('Unexpected new menu row count')
        for name, data in before.items():
            if not (tab is loc and name == 'Wales') and tab.row(name) != data:
                raise ValueError(f'Existing menu row changed: {name}')
    if loc.handles(loc.row('Wales'),'Tracks') != prior_wales + [s['level'] for s in courses]:
        raise ValueError('Wales menu order changed')
    for course in courses:
        level = course['level']
        variant = va.row(level+'FullForward')
        surface = 'Tarmac' if course['surface'] == 'asphalt' else 'Gravel'
        if (lv.row(level)[10:18] != lv.fname('/Game/Levels/'+level)
                or tr.handles(tr.row(level),'TracksVariants') != [level+'FullForward']
                or tr.handles(tr.row(level),'Levels') != [level]
                or va.handles(variant,'Tracks') != [level]
                or va.handles(variant,'SurfaceTypes') != [surface]*5
                or va.handles(variant,'TireCompoundsSets') != ['TarmacSnow' if surface == 'Tarmac' else 'GravelOnly']
                or not any(course['name'].encode(enc) in tr.row(level) for enc in ('utf-8','utf-16-le'))):
            raise ValueError(f'Invalid menu linkage for {level}')
    return contents


def stage_file(path, staged):
    # Replacement keeps previously approved/staged bytes intact if a rebuild fails.
    temp = staged.with_suffix(staged.suffix+'.pending')
    if temp.exists():
        temp.unlink()
    try:
        try:
            os.link(path, temp)
        except OSError:
            shutil.copyfile(path,temp)
        os.replace(temp, staged)
    finally:
        temp.unlink(missing_ok=True)


def write_install_summary(plan,token,target='lidar',output=OUTPUT):
    rows=['# Four LiDAR courses in offline Free Practice','',
          f"Swap plan `{token}` on Steam build `{plan['build']}`. All files listed below are directly under `{plan['destination']}`. The previous menu has a verified workspace backup.",'']
    for label,records in [('Remove',plan['actions']['remove']),('Install',plan['actions']['install']),('Retain',plan['retain'])]:
        rows.extend(['## '+label,'','| Exact filename | Bytes | SHA-256 |','| --- | ---: | --- |'])
        rows.extend(f"| `{n}` | {r['bytes']:,} | `{r['sha256']}` |" for n,r in records.items())
        rows.append('')
    rows.extend(['## Menu effect','',
                 'Add four levels, four tracks and four Forward variants in DT_Levels, DT_Tracks and DT_TracksVariants. Append four stage handles to Wales in DT_TracksLocations. All preceding entries were checked against the earlier three-stage menu.',''])
    rows.extend(f"- **{c['name']}** · Forward · {c['timed_m']:.2f} m between timing gates" for c in plan['menu']['courses'])
    rows.extend(['','## Rollback','',
                 f"With ACR closed and rollback approved, run `.\\stage.ps1 menu-restore --menu-target {target} --approve-plan {token}`. Restore the three previous menu files and remove the fifteen approved additions.",''])
    (output/'install-plan.md').write_text('\n'.join(rows),encoding='utf8')


def bake_course(game,level,sample,folder):
    from lidar_native import build_world
    started = time.perf_counter()
    print(f"Building {sample['name']} on Steam build {game.build}", flush=True)
    road, placements = build_scene(sample)
    native = build_world(game, level, road, placements, folder)
    protected=fingerprint({k:v for k,v in road.items() if k!='visual_terrain'})
    course = dict(level=level,name=sample['name'],surface=sample['surface'],build=game.build,
                  input_sha256=fingerprint(sample),road_sha256=fingerprint(road),driving_geometry_sha256=protected,
                  placements=len(placements),placements_sha256=fingerprint(placements),
                  source={k:v for k,v in sample['source'].items() if k!='terrain_grid'},
                  sector_stations_m=native['sector_stations_m'],length_m=road['station'][-1],
                  files=native['files'],build_seconds=round(time.perf_counter()-started,2))
    save(folder/'survey-build.json',course)
    print(f"Verified {level} in {course['build_seconds']} s",flush=True)
    return course


def build_all(menu_only=False,full=False):
    load_reader()
    prepare_decoder()
    from stagegen.extract.iostore import Container
    from remixer_nine import write_menu_archive

    game = StageFiles()
    game.read = lru_cache(maxsize=240)(game.read)
    output, target, menu_stem, names = ((FULL_OUTPUT,'lidar-full',FULL_SURVEY_MENU,FULL_SURVEY_NAMES)
                                       if full else (OUTPUT,'lidar',LIDAR_MENU_STEM,LIDAR_NAMES))
    deploy = output/'deploy'
    deploy.mkdir(parents=True, exist_ok=True)
    courses = []
    for level, sample in load_courses(full).items():
        if full:
            from lidar_review import inspect
            inspect(sample)
        folder = output/level
        folder.mkdir(exist_ok=True)
        record_path = folder/'survey-build.json'
        if menu_only:
            course = json.loads(record_path.read_text())
            if course['input_sha256'] != fingerprint(sample) or course['build'] != game.build:
                raise ValueError('Changed survey input or game build. Rebuild the world first.')
        else:
            course=bake_course(game,level,sample,folder)
        gates = course['sector_stations_m']
        if full and gates[-1]-gates[0]<MINIMUM_TIMED_METRES:
            raise ValueError(f"{course['name']} has less than {MINIMUM_TIMED_METRES} timed metres")
        expected = {f'pakchunk99-{level}_9_P.{ext}' for ext in ('pak','ucas','utoc')}
        if set(course['files']) != expected:
            raise ValueError(f'Expected a complete private world trio for {level}')
        for name, sha in course['files'].items():
            if name not in names or Path(name).stem != f'pakchunk99-{level}_9_P':
                raise ValueError(f'Unexpected generated file {name}')
            if digest(folder/name) != sha:
                raise ValueError(f'World package changed: {name}')
            stage_file(folder/name,deploy/name)
        courses.append(course)
    mods = validate_root(game.paks/'~mods')
    control = Container(str(PREVIOUS/HAFREN_TWENTY_NAMES[-1]))
    contents = build_tables(control,courses)
    write_menu_archive(game, contents, deploy, menu_stem)
    def records(folder,names):
        return {n:dict(bytes=(folder/n).stat().st_size, sha256=digest(folder/n)) for n in names}
    outgoing = records(PREVIOUS,HAFREN_TWENTY_NAMES[3:])
    retained = records(mods,NINE_NAMES[:3]+LONG_NAMES[:3]+HAFREN_TWENTY_NAMES[:3])
    owner = json.loads(RECEIPT.read_text())
    current = {n:v['sha256'] for n,v in (outgoing | retained).items()}
    if owner['files'] != current or Path(owner['destination']) != mods:
        raise ValueError('Installed ownership differs from the last verified three-stage menu')
    for name,rec in outgoing.items():
        require_file(mods/name,rec)
    incoming = records(deploy,names)
    pkg = set()
    for name in names:
        if name.endswith('.utoc'):
            paths = set(Container(str(deploy/name)).files)
            if pkg & paths:
                raise ValueError('Duplicate cooked package across stage containers')
            pkg.update(paths)
    plan = dict(build=game.build,destination=str(mods),actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=sorted(pkg),menu=dict(location='Wales',courses=[
                    dict(level=c['level'],name=c['name'],timed_m=c['sector_stations_m'][-1]-c['sector_stations_m'][0])
                    for c in courses]))
    token = fingerprint(plan)[:16]
    save(LOCAL/f'{target}-swap-plan.json',dict(plan_id=token,**plan))
    manifest = dict(plan_id=token,build=game.build,courses=courses)
    if not menu_only:
        memory = subprocess.run(['powershell.exe','-NoProfile','-Command',
                                 f'(Get-Process -Id {os.getpid()}).PeakWorkingSet64'],
                                capture_output=True,text=True)
        if memory.returncode == 0 and memory.stdout.strip().isdigit():
            manifest['pack_python_peak_working_set_bytes'] = int(memory.stdout.strip())
    elif (output/'manifest.json').exists():
        previous = json.loads((output/'manifest.json').read_text())
        if previous.get('plan_id') == token and 'pack_python_peak_working_set_bytes' in previous:
            manifest['pack_python_peak_working_set_bytes'] = previous['pack_python_peak_working_set_bytes']
    save(output/'manifest.json',manifest)
    from menu_swap import run
    run('menu-swap-plan',None,target)
    write_install_summary(plan,token,target,output)
    print(json.dumps(plan['menu'], indent=2))
