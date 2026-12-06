"""Build the independently selectable scenery comparison from the driven Gold Hill world."""
import hashlib
import json
import shutil
import struct
import time
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from deployment import GOLD_HILL_LEVEL, digest, validate_root
from goldhill_bend_scene import LEVEL_NAME, OUTPUT, RECIPE, asset_catalog, compose, source_scene
from host import LOCAL, REMIX, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_goldhill_full_plan import (BAKED, BASE_WORLD_INDEX, DISPLAY, EXTENSIONS, FORWARD_PATH,
                                     MAP, MENU_STEM as OLD_MENU, NOTES, SOURCE as BACKUP,
                                     WORLD_STEM as BASE_PATCH)
from menu_swap import require_file
from scene import fingerprint
from stage import save


TARGET = 'lidar-goldhill-bend'
BASE_PLAN = '49880b0545d4600e'
SOURCE = OUTPUT/'deploy'
WORLD_STEM = 'pakchunk99-CreatorGoldHillPineBend_11_P'
MENU_STEM = 'pakchunk99-CreatorGoldHillPineBendMenu_11_P'
OLD = tuple(OLD_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD_STEM,MENU_STEM) for ext in EXTENSIONS)


def baseline():
    plan = json.loads((LOCAL/'lidar-goldhill-full-swap-plan.json').read_text())
    token = plan.pop('plan_id')
    if token!=BASE_PLAN or fingerprint(plan)[:16]!=token:
        raise ValueError('Expected the driven Survey Run deployment')
    return plan, plan['retain'] | plan['actions']['install']


def write_plan(plan,token,*,output=OUTPUT,target=TARGET,title='Gold Hill Divide - Pine Bend',
               reference='Gold Hill Divide - Survey Run',station=(165,335),timing_start=140,
               summary='The new ground and shoulder materials cover the stage. Detailed planting frames the left bend.',
               drive_check='Compare the outside grove, visibility around the inside and the gravel edge on both passes.'):
    lines = ['# '+title, '',
             f"Plan `{token}` for build `{plan['build']}`. Destination `{plan['destination']}`.", '',
             f'Select **Free Practice → Wales → {title} (Forward)**. {reference} remains selectable. '
             f"The comparison has {plan['menu']['timed_km']:.3f} km of timed gravel. {summary}", '',
             'The menu adds one level, one track and one Forward variant. The Wales row gains one track handle. '
             f"The swap retains {len(plan['retain'])} managed files.", '']
    for heading,items in [('Remove the previous menu with a verified workspace copy',plan['actions']['remove']),
                          ('Install',plan['actions']['install'])]:
        lines.extend(['## '+heading,'','| Filename | Bytes | SHA-256 |','|---|---:|---|'])
        lines.extend(f"| `{n}` | {r['bytes']:,} | `{r['sha256']}` |" for n,r in items.items())
        lines.append('')
    start = (f'{timing_start-station[0]} m before the timing gate' if station[0]<timing_start
             else f'{station[0]-timing_start} m after the timing gate')
    lines.extend(['## Free Practice check','',
                  'Use the same car, cockpit camera, weather and time of day. '
                  f'The art pass starts {start} and ends {station[1]-timing_start} m after the gate. '
                  +drive_check, '',
                  'With ACR closed, the restore command for this installation is', '',
                  '```powershell',f'.\\stage.ps1 menu-restore --menu-target {target} --approve-plan {token}','```',''])
    (output/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')


def menu_archive(mods, folder, title, *, old_menu=OLD_MENU, menu_stem=MENU_STEM,
                 source_level=GOLD_HILL_LEVEL, destination_level=LEVEL_NAME,
                 source_title='Gold Hill Divide', source_display=DISPLAY, timing_gates=None):
    from forest_menu import set_sector_lengths
    from lidar_paired_menu import clone_forward
    from remixer_nine import write_menu_archive
    from stagegen.build import tables
    from stagegen.build.tables import _fstring
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    old = Container(str(mods/(old_menu+'.utoc')))
    paths = (tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS)
    def read(archive):
        return [tables.Table(Package(archive.read(p))) for p in paths]
    original = read(old)
    tabs = read(old)
    variant = destination_level+'FullForward'
    old_variant = source_level+'FullForward'
    if any(key in (destination_level,variant) for table in tabs for key,_ in table.rows):
        raise ValueError('Comparison entry already exists in the reference menu')
    clone_forward(tabs,source_level,destination_level,source_title,title,True,
                  old_variant_title=source_display.removesuffix(' (Forward)'))
    source_variant = tabs[2].row(old_variant)
    stock = tabs[2].row('WelesS4HafrenSouthFullForward')
    offset = stock.index(struct.pack('<f',4.8))-len(stock)
    wanted = bytearray(source_variant)
    if timing_gates is not None:
        wanted_km = (timing_gates[-1]-timing_gates[0])/1000
        revised = tabs[2].row(variant)
        for row in (wanted,revised):
            set_sector_lengths(row,source_variant,timing_gates)
            struct.pack_into('<f',row,offset,wanted_km)
    wrapper = SimpleNamespace(index={p:(old,old.files[p]) for p in paths})
    archive = write_menu_archive(wrapper,{p:t.build() for p,t in zip(paths,tabs)},folder,menu_stem)
    levels,tracks,variants,locations = checked = read(archive)
    expected_locations = tables.Table(Package(old.read(paths[-1])))
    expected_locations.append_handle(expected_locations.row('Wales'),'Tracks',destination_level,source_level)
    for before,after,added in zip(original,checked,([destination_level],[destination_level],[variant],[]),strict=True):
        if [k for k,_ in after.rows]!=[k for k,_ in before.rows]+added:
            raise ValueError('Unexpected table rows after adding the comparison')
        for k,row in before.rows:
            expected = expected_locations.row(k) if after is locations and k=='Wales' else row
            if after.row(k)!=expected:
                raise ValueError('Retained row changed: '+k)
    old_tracks = original[-1].handles(original[-1].row('Wales'),'Tracks')
    road = variants.row(variant)
    reference = variants.row(old_variant)
    # Check native stage identity, layer handles and the full timing/surface payload.
    if (locations.handles(locations.row('Wales'),'Tracks')!=old_tracks+[destination_level]
        or levels.row(destination_level)[10:26]!=levels.fname('/Game/Levels/'+destination_level)+levels.fname(destination_level)
        or tracks.handles(tracks.row(destination_level),'Levels')!=[destination_level]
        or tracks.handles(tracks.row(destination_level),'TracksVariants')!=[variant]
        or variants.handles(road,'Tracks')!=[destination_level]
        or road.count(_fstring(title+' (Forward)'))!=2
        or _fstring(title) not in tracks.row(destination_level)):
        raise ValueError('Broken Wales → track → variant → world link')
    for handle in ('DataLayers','TireCompoundsSets','SurfaceTypes','WeatherTrackConfigs','AITrackVariantsCarsData'):
        if variants.handles(road,handle)!=variants.handles(reference,handle):
            raise ValueError('Changed menu setting '+handle)
    if road[offset:]!=wanted[offset:]:
        raise ValueError('Distance or sector data changed')
    return archive,dict(wales_added=title+' (Forward)',reference=source_display,timed_km=round(struct.unpack_from('<f',road,offset)[0],3),
                        added_rows=dict(DT_Levels=destination_level,DT_Tracks=destination_level,DT_TracksVariants=variant),
                        amended_row='DT_TracksLocations/Wales',other_rows_byte_identical=True)


def pack_level_copy(game,folder,world_stem,source_level,destination_level,level_sources,changed,materials,*,extra_generated=()):
    from forest_streaming import STREAMING_PREFIX, asset_refs
    from native import path_name
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.build.rename import level_renamer, rename_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    original_map = 'acr/Content/Levels/'+source_level
    original_forward = FORWARD_PATH.replace(MAP+'/',original_map+'/')
    rename = level_renamer(source_level,destination_level)
    entries, chunks, headers, paths = {}, [], {}, {}
    def append(source,original_path,dest,data):
        idx = source.files[original_path]
        suffix = source.chunk_ids[idx][8:]
        pid = ch.package_id(path_name(dest))
        old_id = ch.package_id(path_name(original_path))
        if struct.unpack_from('<Q',source.chunk_ids[idx])[0]!=old_id:
            raise ValueError('Unexpected donor chunk identity')
        if not dest.endswith('.ubulk'):
            pk = Package(data)
            if pk.name!=path_name(dest) or pid in entries:
                raise ValueError('Wrong or duplicate private package '+dest)
            if source.utoc not in headers:
                i = source.chunk_index[container_header_chunk_id(source.container_id)]
                headers[source.utoc] = ch.parse(game.read_entry(source,i)).entries
            entries[pid] = ch.StoreEntry([ch.package_id(n) for n in pk.imported_package_names()],
                                          headers[source.utoc][old_id].shader_maps)
        chunks.append(ChunkIn(struct.pack('<Q',pid)+suffix,data,dest))

    for path,src in level_sources.items():
        data = changed[path] if path in changed else src.read(path)
        dest = 'acr/Content/'+rename(path_name(path))[6:]+Path(path).suffix
        if source_level!=destination_level and not path.endswith('.ubulk'):
            data = rename_package(data,rename)
        paths[path] = dest
        append(src,path,dest,data)
    for dest,(template,data) in materials.items():
        source,_ = game.index[template]
        append(source,template,dest,data)
    cid = name_hash(world_stem)
    chunks.append(ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries))))
    write_container(str(folder/world_stem),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    archive = Container(str(folder/(world_stem+'.utoc')))
    if set(archive.files)!=set(paths.values())|set(materials):
        raise ValueError('Private world directory mismatch')
    for chunk in chunks:
        if archive.read_entry(archive.chunk_index[chunk.chunk_id])!=chunk.data:
            raise ValueError('World archive failed binary readback')

    main = Package(archive.read(paths[original_map+'.umap']))
    cell = Package(archive.read(paths[original_forward]))
    linked = set()
    for e in main.exports:
        if e.name.startswith(STREAMING_PREFIX):
            address,world,_ = asset_refs(main,e)
            p = 'acr/Content/'+address[6:]+'.umap'
            linked.add(p)
            child = Package(archive.read(p))
            if world!=destination_level or child.name!=address or not any(x.name==world for x in child.exports):
                raise ValueError('Unresolved streamed world '+address)
    if linked!={dest for src,dest in paths.items() if '/_Generated_/' in src}|set(extra_generated):
        raise ValueError('Missing streaming reference')
    if path_name(BAKED) not in main.names or path_name(NOTES) not in cell.imported_package_names():
        raise ValueError('Shared driving data does not resolve to Survey Run')
    return archive, len(linked)


def world_archive(game,mods,folder,road,original,scenery,assets,recipe):
    from goldhill_bend_native import MAT_SOURCE, asset_file, compose_world, material_instances, render_cell
    from stagegen.extract.iostore import Container

    base = Container(str(mods/BASE_WORLD_INDEX))
    patch = Container(str(mods/(BASE_PATCH+'.utoc')))
    placement = json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())['placement']
    materials = material_instances(game)
    resolver = SimpleNamespace(read=lambda p:materials[p] if p in materials else game.read(p))
    persistent,actors = compose_world(patch.read(MAP+'.umap'),game,assets,scenery,recipe,placement)
    forward,visual = render_cell(patch.read(FORWARD_PATH),resolver,road,original,recipe)
    changed = {MAP+'.umap':persistent,FORWARD_PATH:forward}
    level_sources = {p:patch if p in patch.files else base for p in sorted(base.files)
                     if p.startswith(MAP+'/') or p in (MAP+'.umap',MAP+'.ubulk')}
    templates = {p:(asset_file(MAT_SOURCE),data) for p,data in materials.items()}
    archive,linked = pack_level_copy(game,folder,WORLD_STEM,GOLD_HILL_LEVEL,LEVEL_NAME,level_sources,changed,templates)
    protected = {p:hashlib.sha256(patch.read(p)).hexdigest() for p in (BAKED,NOTES)}
    return archive,dict(streamed_cells=linked,shared_driving_packages=protected,actors=actors,visual=visual)


def verify_installation():
    from deployment import RECEIPT
    from host import discover

    load_reader()
    from native import path_name
    from stagegen.build import tables
    from stagegen.build.tables import _fstring
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    plan = json.loads((LOCAL/(TARGET+'-swap-plan.json')).read_text())
    token = plan.pop('plan_id')
    build,paks = discover()
    mods = validate_root(paks/'~mods')
    if token!=fingerprint(plan)[:16] or build!=plan['build'] or str(mods)!=plan['destination']:
        raise ValueError('Installation plan or Steam location changed')
    if not (OUTPUT/'rollback-rehearsal.json').exists():
        rehearsal = None
    else:
        rehearsal = json.loads((OUTPUT/'rollback-rehearsal.json').read_text())
    owned = plan['retain'] | plan['actions']['install']
    expected_hashes = {n:r['sha256'] for n,r in owned.items()}
    receipt = json.loads(RECEIPT.read_text())
    if receipt['destination']!=str(mods) or receipt['files']!=expected_hashes:
        raise ValueError('Unrecognized ownership receipt')
    for name,rec in owned.items():
        require_file(mods/name,rec)
    for name,rec in plan['actions']['remove'].items():
        require_file(BACKUP/name,rec)
        if (mods/name).exists():
            raise ValueError('Previous menu still present')
    variant = Container(str(mods/(WORLD_STEM+'.utoc')))
    original = Container(str(mods/(BASE_PATCH+'.utoc')))
    menu = Container(str(mods/(MENU_STEM+'.utoc')))
    levels,tracks,variants,locations = [tables.Table(Package(menu.read(p))) for p in
                                       (tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS)]
    for key,display in ((GOLD_HILL_LEVEL,DISPLAY),(LEVEL_NAME,plan['menu']['wales_added'])):
        if (key not in locations.handles(locations.row('Wales'),'Tracks')
                or tracks.handles(tracks.row(key),'Levels')!=[key]
                or levels.row(key)[10:26]!=levels.fname('/Game/Levels/'+key)+levels.fname(key)
                or variants.row(key+'FullForward').count(_fstring(display))!=2):
            raise ValueError('Installed Wales menu mismatch')
    world_path = FORWARD_PATH.replace('/'+GOLD_HILL_LEVEL+'/', '/'+LEVEL_NAME+'/')
    a,b = Package(original.read(FORWARD_PATH)),Package(variant.read(world_path))
    hashes = {}
    for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
        before = read_spline_points(a,name)[1].tobytes()
        after = read_spline_points(b,name)[1].tobytes()
        if before!=after:
            raise ValueError('Changed installed gameplay spline '+name)
        hashes[name] = hashlib.sha256(after).hexdigest()
    main = Package(variant.read(MAP.replace(GOLD_HILL_LEVEL,LEVEL_NAME)+'.umap'))
    if path_name(BAKED) not in main.names or path_name(NOTES) not in b.imported_package_names():
        raise ValueError('Installed shared gameplay reference mismatch')
    audit = json.loads((OUTPUT/'build-audit.json').read_text())
    protected = {p:hashlib.sha256(original.read(p)).hexdigest() for p in (BAKED,NOTES)}
    if audit['plan']!=token or protected!=audit['world']['shared_driving_packages']:
        raise ValueError('Unexpected installed driving data')
    save(OUTPUT/'installed-verification.json',dict(plan=token,build=build,installed_hashes=expected_hashes,
         same_splines=hashes,shared_driving_packages=protected,menu=plan['menu'],rollback_rehearsal=rehearsal,
         runtime='Awaiting first reported Pine Bend drive.'))
    print(f'{len(owned)} managed files verified. Both Wales entries resolve. All five driving splines match.')


def build():
    load_reader()
    prepare_decoder()
    started = time.perf_counter()
    plan,owned = baseline()
    game = StageFiles()
    game.read = lru_cache(maxsize=24)(game.read)
    mods = validate_root(game.paks/'~mods')
    if game.build!=plan['build'] or str(mods)!=plan['destination']:
        raise ValueError('Reference build or Steam library has changed')
    recipe = json.loads(RECIPE.read_text())
    if recipe['reference_plan']!=BASE_PLAN or recipe['version']!=1:
        raise ValueError('Unexpected Pine Bend recipe')
    SOURCE.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(OUTPUT).free<1024**3:
        raise ValueError('Allow 1 GiB of scratch space for the comparison build')
    outgoing = {n:owned[n] for n in OLD}
    retained = {n:r for n,r in owned.items() if n not in OLD}
    for name,rec in outgoing.items():
        require_file(BACKUP/name,rec)
    # Only a world matching the driven receipt can supply the comparison.
    for name,rec in owned.items():
        require_file(mods/name,rec)
    road,original = source_scene()
    assets = asset_catalog(game,recipe)
    objects = compose(road,recipe,assets)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        world,audit = world_archive(game,mods,folder,road,original,objects,assets,recipe)
        menu,rows = menu_archive(mods,folder,recipe['name'])
        packages = sorted(set(world.files)|set(menu.files))
        for name in NEW:
            (folder/name).replace(SOURCE/name)
    save(OUTPUT/'scene.json',dict(recipe=recipe,assets=assets,instances=objects))
    incoming = {n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    swap = dict(build=game.build,destination=str(mods),baseline=BASE_PLAN,actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=packages,menu=rows)
    token = fingerprint(swap)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**swap))
    write_plan(swap,token)
    from menu_swap import run
    run('menu-swap-plan',None,TARGET)
    save(OUTPUT/'build-audit.json',dict(plan=token,build=game.build,seconds=round(time.perf_counter()-started,2),
           placements=len(objects),scene_sha256=fingerprint(objects),road_sha256=fingerprint(road),
           minimum_visual_clearance_m=min(o['road_clearance_m'] for o in objects),world=audit,menu=rows,
           in_game_review='pending'))
    print(f"{recipe['name']} — {len(objects):,} instances, {len(world.files)} private entries, plan {token}.")
