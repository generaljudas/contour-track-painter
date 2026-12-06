"""Export an in-place seam diagnostic on the already-driven Remixer stage."""
import json
import shutil
import struct
from dataclasses import replace
from pathlib import Path

import numpy as np

from cooked_seam import partition_indices, split_render
from deployment import MICRO_NAMES, REMIXER_NAMES, REMIXER_TABLE_NAMES, SEAM_NAMES, digest, validate_root
from host import FORWARD, LOCAL, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder
from menu_swap import require_file
from remixer_baseline import BASELINE
from scene import fingerprint
from small_tiles import sample_heights


OUTPUT = ROOT/'out/RemixerSeam87'
MICRO_OUTPUT = ROOT/'out/RemixerMicro'
LEVEL = 'SG1L4500HafrenSouth'
TILE = 'Track0600'
CELL = '3QNL7M8YURUHOOLI89WK0Y6SR.umap'
STOCK_SEAM_Y_CM = 131250.
MICRO_RECIPE = ROOT/'recipes/hafren-micro-in-place.json'


def tile_pivot(package, path):
    from stagegen.build.level import decode_components

    root, = [c for c in decode_components(package) if c.root and c.loc is not None
             and f'{TILE}_GEN' in package.exports[c.owner].name]
    if root.rot is not None or root.scale is not None:
        raise ValueError(f'Pilot expects a translation-only tile at {path}')
    return root.loc


def cut_collision(mesh, planes):
    triangles = mesh.indices.reshape(-1,3)
    vertices,regions,_ = partition_indices(mesh.vertices,[triangles],2,planes)
    populated = [band for band in regions[0] if len(band)]
    if len(populated)<2:
        return [mesh]
    out = []
    for band in populated:
        used,indices = np.unique(band,return_inverse=True)
        out.append(replace(mesh,vertices=vertices[used],indices=indices.flatten().astype(np.uint32)))
    return out


def split_baked(package, planes):
    from stagegen.build.writers import baked_payload_full, check_baked, read_baked_full
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    original = read_baked_full(package)
    if baked_payload_full(original,original.meshes)!=package.export_bytes(package.exports[0]):
        raise ValueError('Evidenced BakedData no longer round-trips exactly')
    meshes = []
    split_counts = {}
    for mesh in original.meshes:
        pieces = cut_collision(mesh,planes) if TILE.encode() in mesh.soft_sub else [mesh]
        if len(pieces)>1:
            split_counts[mesh.material_ref] = split_counts.get(mesh.material_ref,0)+1
        meshes.extend(pieces)
    if len(split_counts)!=2:
        raise ValueError('Expected a split on each of the two physical surfaces')
    raw = rewrite_package(package,{0:baked_payload_full(original,meshes)})
    decoded_package = Package(raw)
    check_baked(decoded_package)
    decoded = read_baked_full(decoded_package)
    for expected,actual in zip(meshes,decoded.meshes,strict=True):
        np.testing.assert_array_equal(expected.vertices.astype(np.float32),actual.vertices)
        np.testing.assert_array_equal(expected.indices,actual.indices)
        if (actual.material_ref,actual.group,actual.soft_sub,actual.soft_asset,actual.soft_pkg)!=(
                expected.material_ref,expected.group,expected.soft_sub,expected.soft_asset,expected.soft_pkg):
            raise ValueError('Collision grouping, material or actor reference changed')
        if TILE.encode() in actual.soft_sub:
            y = actual.vertices[actual.indices,2]
            if any(float(y.min())<plane<float(y.max()) for plane in planes):
                raise ValueError('An output physics mesh crosses a pilot boundary')
    return raw,original.meshes,decoded.meshes,split_counts


def render_faces(payload, pivot):
    from stagegen.build.mesh_clip import find_lods

    lod = find_lods(payload)[0]
    pos = np.frombuffer(payload,'<f4',lod.n*3,lod.pos_off).reshape(-1,3)
    offset,nbytes,width = lod.index_bufs[0]
    indices = np.frombuffer(payload,f'<u{width}',nbytes//width,offset).reshape(-1,3)
    return (pos[indices]+pivot)/100


def collision_faces(meshes, material):
    return np.concatenate([m.vertices[:,[0,2,1]][m.indices.reshape(-1,3)] for m in meshes
                           if TILE.encode() in m.soft_sub and m.material_ref==material])


def locate_crossing(centre, plane, anchor):
    distances = np.r_[0.,np.linalg.norm(np.diff(centre,axis=0),axis=1).cumsum()]
    y0,y1 = centre[:-1,1]-plane,centre[1:,1]-plane
    candidates = np.flatnonzero((y0*y1<=0)&(y0!=y1))
    i = min(candidates,key=lambda j:np.linalg.norm(centre[j,:2]-anchor))
    frac = (plane-centre[i,1])/(centre[i+1,1]-centre[i,1])
    location = centre[i]+frac*(centre[i+1]-centre[i])
    if np.linalg.norm(location[:2]-anchor)>15:
        raise ValueError('Pilot does not cross the intended baseline road')
    station = distances[i]+frac*(distances[i+1]-distances[i])
    return distances,station,location


def verify_contact(centre, plane, anchor, plots):
    distances,station,location = locate_crossing(centre,plane,anchor)
    span = station+np.linspace(-4.,4.,17)
    xy = np.stack([np.interp(span,distances,centre[:,j]) for j in range(2)],axis=1)
    forward = xy[-1]-xy[0]
    across = np.array([-forward[1],forward[0]])/np.linalg.norm(forward)
    probes = (xy[:,None,:]+across*np.array([-1.5,0.,1.5])[None,:,None]).reshape(-1,2)
    shoulders = (xy[:,None,:]+across*np.array([-8.,-5.,5.,8.])[None,:,None]).reshape(-1,2)
    stats = {}
    for name,(before,after) in plots.items():
        drive_surface = name in ('visible_road','hard_gravel')
        heights = [sample_heights(faces,probes if drive_surface else shoulders) for faces in (before,after)]
        mask = np.array([v is not None for v in heights[0]])
        if (drive_surface and not mask.all()) or not mask.any() or not np.array_equal(mask,[v is not None for v in heights[1]]):
            raise ValueError(f'Contact changed or was missing near the seam for {name}')
        delta = float(np.max(np.abs(np.subtract(*np.array(heights,dtype=float)[:,mask]))))
        if delta>0.001:
            raise ValueError(f'Ground height changed by {delta:g} m for {name}')
        stats[name] = dict(samples_with_contact=int(mask.sum()),max_height_change_m=delta)
    return dict(forward_station_m=station,world_xyz_m=location.tolist(),sample_count=len(probes),
                surfaces=stats)


def micro_offsets():
    recipe = json.loads(MICRO_RECIPE.read_text())
    if recipe['version']!=1 or recipe['tile']!=TILE or recipe['anchor_source_y_cm']!=STOCK_SEAM_Y_CM:
        raise ValueError('Expected the version 1 Hafren pilot recipe')
    offsets = np.asarray(recipe['cut_station_offsets_m'],dtype=float)
    if offsets.ndim!=1 or len(offsets)<2 or not np.isfinite(offsets).all() or 0. not in offsets or np.any(np.diff(offsets)<=0):
        raise ValueError('Expected positive-length pieces and a zero offset for the driven seam')
    return offsets


def export_world(baseline, source_dir, source_toc, changed, out, names):
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    stem = Path(names[0]).stem
    cid = name_hash(stem)
    old_header = container_header_chunk_id(baseline.container_id)
    new_header = container_header_chunk_id(cid)
    index_to_path = {i:p for p,i in baseline.files.items()}
    header = headers.parse(baseline.read_entry(baseline.chunk_index[old_header]))
    header.container_id = cid
    chunks = []
    for i,key in enumerate(baseline.chunk_ids):
        path = index_to_path.get(i)
        if key==old_header:
            chunks.append(ChunkIn(new_header,headers.build(header)))
            continue
        data = changed[path] if path in changed else baseline.read_entry(i)
        if path in changed:
            reference = Package(baseline.read(path))
            actual = Package(data)
            if actual.name!=reference.name or actual.imported_package_names()!=reference.imported_package_names():
                raise ValueError(f'Split changed package identity or imports for {path}')
        chunks.append(ChunkIn(key,data,path))
    companion = (source_dir/Path(source_toc).with_suffix('.pak')).read_bytes()
    write_container(str(out/stem),cid,chunks,companion)
    built = Container(str(out/(stem+'.utoc')))
    if set(built.files)!=set(baseline.files) or built.chunk_ids!=[c.chunk_id for c in chunks]:
        raise ValueError('Exported container changed the package index')
    for i,chunk in enumerate(chunks):
        if built.read_entry(i)!=chunk.data:
            raise ValueError(f'Archive readback differs at chunk {i}')
    return built


def build_seam(micro=False):
    load_reader()
    prepare_decoder()
    from native import import_path
    from stagegen.build.mesh_clip import mesh_export_index
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.pacenote_table import read_pacenote_table
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    game = StageFiles()
    out,names = (MICRO_OUTPUT,MICRO_NAMES) if micro else (OUTPUT,SEAM_NAMES)
    source_dir = BASELINE/'deploy'
    control = json.loads((LOCAL/'remixer-baseline-swap-plan.json').read_text())
    records = control['actions']['install']
    if game.build!=control['build'] or set(records)!=set(REMIXER_NAMES):
        raise ValueError('Expected the game build and files of the driven baseline')
    mods = validate_root(game.paks/'~mods')
    for name,record in records.items():
        require_file(source_dir/name,record)
    retained = {n:records[n] for n in REMIXER_TABLE_NAMES}
    installed_source = source_dir
    outgoing = {n:r for n,r in records.items() if n not in retained}
    if micro:
        previous = json.loads((LOCAL/'remixer-seam-swap-plan.json').read_text())
        if previous['build']!=game.build or previous['retain']!=retained or set(previous['actions']['install'])!=set(SEAM_NAMES):
            raise ValueError('Expected the same-build, driven single-seam comparison as rollback')
        outgoing,installed_source = previous['actions']['install'],OUTPUT
    for name,record in (outgoing | retained).items():
        require_file(mods/name,record)
    for name,record in outgoing.items():
        require_file(installed_source/name,record)
    source_toc, = [n for n in REMIXER_NAMES if LEVEL in n and n.endswith('.utoc')]
    baseline = Container(str(source_dir/source_toc))
    if shutil.disk_usage(out).free < Path(baseline.ucas).stat().st_size + 32*1024**2:
        raise ValueError('Insufficient workspace space for the comparable world archive')
    cell_path = f'acr/Content/Levels/{LEVEL}/_Generated_/{CELL}'
    source_pivot = tile_pivot(Package(game.read(cell_path.replace(LEVEL,SOURCE))),cell_path)
    world_pivot = tile_pivot(Package(baseline.read(cell_path)),cell_path)
    local_plane = STOCK_SEAM_Y_CM-source_pivot[1]
    world_plane = (local_plane+world_pivot[1])/100
    if local_plane!=8750:
        raise ValueError('Unexpected pilot seam coordinates')
    forward_path = f'acr/Content/Levels/{LEVEL}/_Generated_/{FORWARD}.umap'
    centre = read_spline_points(Package(baseline.read(forward_path)),'CenterSpline')[1]/100
    anchor = world_pivot[:2]/100 + np.array([-65.7,87.5])
    distances,station,_ = locate_crossing(centre,world_plane,anchor)
    targets = station+(micro_offsets() if micro else np.array([0.]))
    target_xy = np.stack([np.interp(targets,distances,centre[:,j]) for j in range(2)],axis=1)
    planes = tuple(float(p) for p in (target_xy[:,1]*100-world_pivot[1]).astype(np.float32))
    if any(b<=a for a,b in zip(planes,planes[1:])) or local_plane not in planes:
        raise ValueError('Expected strictly ordered planes including the driven seam')
    world_planes = [(p+world_pivot[1])/100 for p in planes]
    collision_planes = [float(np.float32(p)) for p in world_planes]
    if max(abs(a-b) for a,b in zip(world_planes,collision_planes,strict=True))>0.0001:
        raise ValueError('Render and baked collision cut coordinates differ')

    changed,render_report,faces_before,faces_after = {},{},{},{}
    tile_paths = [path for path in baseline.files if f'{TILE}_' in path and '/GeneratedSplits/' in path]
    if len(tile_paths)!=6:
        raise ValueError('Expected six private render assets for the pilot tile')
    for path in sorted(tile_paths):
        package = Package(baseline.read(path))
        index = mesh_export_index(package)
        original = package.export_bytes(package.exports[index])
        new,channels = split_render(original,planes)
        if new!=original:
            changed[path] = rewrite_package(package,{index:new})
            render_report[Path(path).name] = channels
        faces_before[path] = render_faces(original,world_pivot)
        faces_after[path] = render_faces(new,world_pivot)
    baked_path, = [p for p in baseline.files if p.endswith('BakedData.uasset')]
    baked = Package(baseline.read(baked_path))
    changed[baked_path],old_meshes,new_meshes,counts = split_baked(baked,collision_planes)
    surfaces = {import_path(baked,ref).rsplit('/',1)[-1]:n for ref,n in counts.items()}
    gravel_ref, = [r for r in counts if import_path(baked,r).endswith('/PM_SurfaceGravelHard')]
    grass_ref, = [r for r in counts if import_path(baked,r).endswith('/PM_SurfaceGrassWales')]
    plots = dict(visible_road=[np.concatenate([v for p,v in f.items() if '_Road_' in p])
                               for f in (faces_before,faces_after)],
                 hard_gravel=[collision_faces(m,gravel_ref) for m in (old_meshes,new_meshes)])
    if micro:
        plots['visible_terrain'] = [np.concatenate([v for p,v in f.items() if '_Terrain_' in p])
                                    for f in (faces_before,faces_after)]
        plots['grass_collision'] = [collision_faces(m,grass_ref) for m in (old_meshes,new_meshes)]
    witnesses = [verify_contact(centre,p,xy,plots) for p,xy in zip(world_planes,target_xy,strict=True)]
    crossing_stations = np.array([w['forward_station_m'] for w in witnesses])
    if not np.allclose(crossing_stations,targets,atol=0.002,rtol=0.):
        raise ValueError('The cut station moved or selected a different crossing')
    lengths = np.diff(crossing_stations).tolist()
    notes_path, = [p for p in baseline.files if '/Data/Pacenote/' in p and p.endswith('Forward.uasset')]
    notes = read_pacenote_table(Package(baseline.read(notes_path)))
    nearby = [dict(station_m=n.distance,tokens=n.tokens) for n in notes if abs(n.distance-station)<85]

    built = export_world(baseline,source_dir,source_toc,changed,out,names)

    incoming = {name:dict(bytes=(out/name).stat().st_size,sha256=digest(out/name)) for name in names}
    report = dict(build=game.build,source_plan=control['plan_id'],label=control['label'],tile=TILE,
                  recipe=MICRO_RECIPE.relative_to(ROOT).as_posix() if micro else None,
                  local_seams_y_cm=planes,baseline_world_seams_y_m=world_planes,section_lengths_m=lengths,
                  collision_seams_y_m=collision_planes,render=render_report,physical_meshes_split=surfaces,
                  collision_meshes=[len(old_meshes),len(new_meshes)],changed_packages=sorted(changed),
                  unchanged_packages=len(baseline.files)-len(changed),drive_witnesses=witnesses,
                  nearby_calls=nearby,files=incoming,
                  validation='offline archive and surface readback')
    (out/'manifest.json').write_text(json.dumps(report,indent=2))
    plan = dict(build=game.build,destination=str(mods),actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=sorted(built.files),restore_source=installed_source.relative_to(ROOT).as_posix(),
                install_source=out.relative_to(ROOT).as_posix(),level=LEVEL,label=control['label'])
    token = fingerprint(plan)[:16]
    filename = 'remixer-micro-swap-plan.json' if micro else 'remixer-seam-swap-plan.json'
    (LOCAL/filename).write_text(json.dumps(dict(plan_id=token,**plan),indent=2))
    print(f"Verified {len(changed)} changed packages. Forward seams at {', '.join(f'{s:.1f}' for s in crossing_stations)} m.")
    print(f"Plan {token} at {mods}. New world: {sum(r['bytes'] for r in incoming.values()):,} bytes.")
