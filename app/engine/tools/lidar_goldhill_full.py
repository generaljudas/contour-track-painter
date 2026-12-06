"""Export the surveyed Gold Hill route as a sparse update to its private stage."""
import hashlib
import json
import shutil
import struct
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from deployment import GOLD_HILL_LEVEL, GOLD_HILL_START_NAMES, digest, validate_root
from host import BAKED, CELL, FORWARD, LEVEL, LOCAL, REMIX, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder
from lidar_placement_audit import OUTPUT as PLACEMENT
from menu_swap import require_file
from scene import fingerprint
from stage import save


OUTPUT = ROOT/'out/LidarGoldHillDivide'
STEM = 'pakchunk99-CreatorGoldHillDivide_10_P'
LEVEL_PATH = 'acr/Content/Levels/'+GOLD_HILL_LEVEL


def placed_scene(road, instances, placement):
    from lidar_walls import course_perimeters
    from procmesh import ORIGIN

    rotation = np.asarray(placement['rotation'])
    origin = np.asarray(placement['origin_ue_m'])-ORIGIN
    np.testing.assert_allclose(rotation.T @ rotation,np.eye(3),rtol=0,atol=1e-12)
    if not np.isclose(np.linalg.det(rotation),1,rtol=0,atol=1e-12):
        raise ValueError('Expected a proper survey rotation')

    def transform(mesh):
        return {**mesh,'vertices':np.asarray(mesh['vertices']) @ rotation + origin}

    placed = {**road,'centre':np.asarray(road['centre']) @ rotation + origin,
              'mesh':transform(road['mesh']),'driving_mesh':transform(road['driving_mesh']),
              'terrain':{name:transform(mesh) for name,mesh in road['terrain'].items()},
              'road_right':np.asarray(road['road_right']) @ rotation[:2,:2]}
    if 'visual_terrain' in road:
        placed['visual_terrain'] = {name:transform(mesh) for name,mesh in road['visual_terrain'].items()}
    placed['reset_loops_cm'] = course_perimeters(placed)
    yaw = np.deg2rad(placement['yaw_deg'])
    scenery = [{**item,'position':np.asarray(item['position']) @ rotation + origin,
                'yaw':item['yaw']+yaw} for item in instances]
    return placed,scenery


def persistent_update(cooked, stock):
    from lidar_bounds import physics_brush
    from lidar_startup import SEQUENCES, cell_data_prefix
    from native import unique
    from stagegen.build.level import decode_components
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    source, _, stock_centre, stock_half = physics_brush(stock)
    target, _, _, _ = physics_brush(cooked)
    payload = {dst:stock.export_bytes(stock.exports[src]) for src,dst in zip(source,target,strict=True)}
    # Match the Forward and marshal content boxes to the original streaming
    # bounds, keeping the private level and external-cell references.
    _, prefix, _ = cell_data_prefix(stock,FORWARD)
    for key in (FORWARD,*SEQUENCES):
        i, _, tail = cell_data_prefix(cooked,key)
        payload[i] = prefix+tail

    def manager(package):
        return unique((comp for comp in decode_components(package)
                       if comp.root and package.exports[comp.owner].name.startswith('BC_PlayerStartsManager_C_')),
                      'player start manager root').export

    source_root, target_root = manager(stock), manager(cooked)
    payload[target_root] = stock.export_bytes(stock.exports[source_root])
    result = rewrite_package(cooked,payload)
    reopened = Package(result)
    _, _, centre, half = physics_brush(reopened)
    np.testing.assert_array_equal(centre,stock_centre)
    np.testing.assert_array_equal(half,stock_half)
    if any(reopened.export_bytes(exp)!=cooked.export_bytes(cooked.exports[i])
           for i,exp in enumerate(reopened.exports) if i not in payload):
        raise ValueError('Unexpected persistent level edit')
    return result,dict(restored_physics_bounds=True, restored_forward_cell_bounds=True,
                       restored_start_manager_root=True, edited_exports=len(payload))


def private_names(data):
    from lidar_native import NOTES
    from native import path_name
    from stagegen.build.rename import level_renamer, rename_package

    level_rename = level_renamer(SOURCE,GOLD_HILL_LEVEL)
    assets = {path_name(p):'/Game/Stagegen/'+GOLD_HILL_LEVEL+'/'+path_name(p)[6:] for p in (BAKED,NOTES)}

    def rename(value):
        path, dot, obj = value.partition('.')
        return assets[path]+dot+obj if path in assets else level_rename(value)

    return rename_package(data,rename)


def pack_overlay(previous, updates, base):
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    old_header_index = previous.chunk_index[container_header_chunk_id(previous.container_id)]
    old_store = headers.parse(previous.read_entry(old_header_index)).entries
    entries, chunks = {}, []
    for path,data in sorted(updates.items()):
        old_id = previous.chunk_ids[previous.files[path]]
        package = Package(data)
        package_id = headers.package_id(package.name)
        if package_id != struct.unpack_from('<Q',old_id)[0]:
            raise ValueError('Changed private package ID for '+path)
        entries[package_id] = headers.StoreEntry(
            [headers.package_id(name) for name in package.imported_package_names()],
            old_store[package_id].shader_maps)
        chunks.append(ChunkIn(old_id,data,path))
    container_id = name_hash(base.name)
    store = headers.ContainerHeader(container_id,entries)
    chunks.append(ChunkIn(container_header_chunk_id(container_id),headers.build(store)))
    write_container(str(base),container_id,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    archive = Container(str(base)+'.utoc')
    if set(archive.files)!=set(updates) or any(archive.read(path)!=data for path,data in updates.items()):
        raise ValueError('Sparse overlay readback differs from the authored changes')
    return archive


def build():
    from lidar_stages import FULL_OUTPUT

    load_reader()
    prepare_decoder()
    from lidar_goldhill_gameplay import build_gameplay, verify_gameplay
    from lidar_goldhill_physics import build_physics, verify_physics
    from lidar_host import class_fields, property_map
    from lidar_native import NOTES
    from lidar_notes import long_notes
    from lidar_startup import SEQUENCES, anchors, move_sequence
    from native import import_path, path_name
    from procmesh import MATERIALS, make_sections, read_component
    from stagegen.build import writers
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.pacenote_table import read_pacenote_table
    from stagegen.extract.zen import Package

    started = time.perf_counter()
    fit = json.loads(PLACEMENT.read_text())
    course = FULL_OUTPUT/GOLD_HILL_LEVEL
    record = json.loads((course/'survey-build.json').read_text())
    road = json.loads((course/'road.json').read_text())
    instances = json.loads((course/'scene.json').read_text())['instances']
    if fingerprint(road)!=record['road_sha256'] or fingerprint(instances)!=record['placements_sha256']:
        raise ValueError('Expected the reviewed Gold Hill survey and scenery')
    if not fit['placement']['fits'] or fit['road_sha256']!=record['road_sha256']:
        raise ValueError('Run lidar-check-goldhill-placement for this exact survey')

    game = StageFiles()
    game.read = lru_cache(maxsize=16)(game.read)
    if str(game.build)!=str(fit['build']):
        raise ValueError('Repeat the Gold Hill placement check on the installed build')
    mods = validate_root(game.paks/'~mods')
    prior_path = ROOT/'out/LidarGoldHillStart/comparison.json'
    comparison = json.loads(prior_path.read_text())
    baseline = json.loads((LOCAL/'lidar-goldhill-start-swap-plan.json').read_text())
    if comparison['plan']!=baseline['plan_id'] or fingerprint({k:v for k,v in baseline.items() if k!='plan_id'})[:16]!=baseline['plan_id']:
        raise ValueError('Expected the recorded Gold Hill private base')
    for name in GOLD_HILL_START_NAMES:
        require_file(mods/name,baseline['actions']['install'][name])
    base = Container(str(mods/next(n for n in GOLD_HILL_START_NAMES if n.endswith('.utoc'))))

    deploy = OUTPUT/'deploy'
    deploy.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(deploy).free < 450*1024**2:
        raise ValueError('Allow at least 450 MiB of workspace space for the Gold Hill update')
    placed,scenery = placed_scene(road,instances,fit['placement'])
    sections = make_sections({**placed,'mesh':placed['driving_mesh']},scenery)
    palette = {**MATERIALS,'backdrop':MATERIALS['soil']}
    cell_bytes,render_index,gates,layout = build_gameplay(game,placed,sections,palette,fit)
    gates = [float(value) for value in gates]
    baked, _ = build_physics(game,road,fit)
    notes_host = Package(game.read(NOTES))
    notes, note_report = long_notes(placed['centre'],road['station'],gates[-1],read_pacenote_table(notes_host))
    notes = [row for row in notes if row.distance >= gates[0]]
    body,names = writers.pacenote_payload(notes_host,notes)

    map_path = LEVEL_PATH+'.umap'
    forward_path = LEVEL_PATH+'/_Generated_/'+FORWARD+'.umap'
    def private_asset(path):
        return 'acr/Content/Stagegen/'+GOLD_HILL_LEVEL+'/'+path_name(path)[6:]+'.uasset'

    previous_map = Package(base.read(map_path))
    persistent, main_audit = persistent_update(previous_map,Package(game.read(LEVEL)))
    updates = {map_path:persistent, forward_path:private_names(cell_bytes),
               private_asset(BAKED):private_names(baked),
               private_asset(NOTES):private_names(rewrite_package(notes_host,{0:body},names))}
    old_anchors = anchors(Package(base.read(forward_path)))
    new_anchors = anchors(Package(updates[forward_path]))
    fields = class_fields(property_map(game.build),'CrowdSkeletalMeshComponent')
    sequence = {}
    for key in SEQUENCES:
        path = LEVEL_PATH+'/_Generated_/'+key+'.umap'
        updates[path],sequence[key] = move_sequence(Package(base.read(path)),key,old_anchors,new_anchors,fields)

    with tempfile.TemporaryDirectory(prefix='gold-hill-',dir=deploy) as tmp:
        temp = Path(tmp)
        reopened = pack_overlay(base,updates,temp/STEM)
        forward = Package(reopened.read(forward_path))
        archived_baked = reopened.read(private_asset(BAKED))
        gameplay = verify_gameplay(Package(game.read(CELL)),forward,placed,fit,Package(archived_baked))
        physics = verify_physics(game,archived_baked,road,fit)
        visual, materials = read_component(forward.export_bytes(forward.exports[render_index]))
        for (name,verts,faces),(actual,indices),material in zip(sections,visual,materials,strict=True):
            if not np.array_equal(actual,verts) or not np.array_equal(indices,faces[:,[0,2,1]]):
                raise ValueError('Cooked survey render changed '+name)
            if import_path(forward,material)!=palette[name]:
                raise ValueError('Unexpected Gold Hill material '+name)
        saved_notes = read_pacenote_table(Package(reopened.read(private_asset(NOTES))))
        if len(saved_notes)!=len(notes) or any(s.tokens!=n.tokens or abs(s.distance-n.distance)>.001
                                               for s,n in zip(saved_notes,notes)):
            raise ValueError('Archived pace notes differ from the Gold Hill route')
        files = {p.name:dict(bytes=p.stat().st_size,sha256=digest(p))
                 for p in sorted(temp.glob(STEM+'.*'))}
        audit = dict(build=game.build,level=GOLD_HILL_LEVEL,packages=sorted(reopened.files),files=files,
                     sector_stations_m=gates,road_sha256=record['road_sha256'],
                     placement=fit['placement'],timing=fit['timing'],persistent=main_audit,
                     gameplay=gameplay,reset_perimeter=layout['reset_walls'],physics=physics,start_finish_sequence=sequence,
                     visible_triangles=sum(len(f) for _,f in visual),scene_placements=len(scenery),
                     pacenote_count=len(notes),pace_note_review=note_report,
                     package_sha256={path:hashlib.sha256(data).hexdigest() for path,data in updates.items()},
                     seconds=round(time.perf_counter()-started,2),game_test='pending')
        for name in files:
            (temp/name).replace(deploy/name)
        save(OUTPUT/'world-audit.json',audit)
    print(f"Gold Hill Divide: {gates[-1]-gates[0]:.0f} m timed, {len(files)} world files, {len(updates)} package overrides.")
