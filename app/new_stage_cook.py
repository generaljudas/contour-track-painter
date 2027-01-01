"""Local, standalone LiDAR worlds with compact native painting overlays.

The expensive road/physics world is cached once for each measured road and game
build. Every subsequent painting build references the original mesh assets;
vegetation is never expanded into repeated procedural geometry. Nothing in this
module installs files or modifies the game, a saved draft, or an existing stage.
"""
import hashlib
import json
import math
import os
import re
import shutil
import struct
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from project import REMIX, game, track as load_track
from scene import fingerprint


WRITER_VERSION = 5


def extended_visibility(track):
    return (getattr(track, 'metadata', {}).get('forest_visibility') == 'extended'
            and track.road.get('surface') == 'fine_gravel')


def writers(*, driver_trial=False, forest=False, pavement=False, wide_survey=False, extended=False,
            power_lines=False, joined_gravel=False, sketch_hills=False, wear=False):
    # Stored in the build and the pending job. Only the road writer
    # participates in the immutable ground key.
    from replay_cameras import VERSION as replay, TRIAL_VERSION
    if driver_trial:
        replay = TRIAL_VERSION
    from stage_dressing import VERSION as dressing
    from continuous_ground import STYLE
    versions = dict(world=WRITER_VERSION, replay=replay, dressing=dressing, photo=1, ground=STYLE,
                    surround=4 if forest or driver_trial else 15)
    if not driver_trial:
        from gravel_uv import VERSION
        from instance_bounds import VERSION as instance_version
        versions['instance_bounds'] = instance_version
        from gravel_surface import profile
        versions['gravel_uv'] = VERSION
        versions['gravel_surface'] = profile(forest, wear)[0]
        if (forest and not pavement) or (wear and not forest):
            from desert_folds import VERSION as folds
            versions['terrain_folds'] = folds
        if wear and not forest:
            versions['surround'] = 27
            versions['cut_surface'] = 5
            versions['desert_audience'] = 1
            versions['verge_contact'] = 1
            versions['gravel_banks'] = 4 if joined_gravel else 3
            versions['desert_stands'] = 1
            versions['desert_cuts'] = 3
        if forest:
            from native_cook import FOREST_PACKING
            versions['forest'] = 11 if pavement else 12
            if FOREST_PACKING:
                versions['forest_packing'] = FOREST_PACKING
            if not pavement:
                from forest_relief import VERSION as skyline
                versions['forest_skyline'] = skyline
                versions['forest_banks'] = 1
            versions['forest_shadow'] = 1
            versions['forest_shade'] = 1
            if extended and not pavement:
                versions['forest_visibility'] = 1
            if wide_survey and not pavement:
                versions['forest_survey'] = 1
    if pavement:
        if not forest or driver_trial:
            raise ValueError('Pavement requires a full Welsh Forest editor build.')
        del versions['gravel_uv'], versions['gravel_surface']
        from forest_pavement import STYLE as pavement_style
        versions.update(forest_pavement=19, ground=pavement_style)
    if sketch_hills:
        from horizon import SKETCH_HILLS_VERSION
        versions['sketch_hills'] = SKETCH_HILLS_VERSION
    if joined_gravel:
        versions['joined_gravel'] = 1
    if power_lines:
        from native_lines import VERSION as line_version
        versions['power_lines'] = line_version
    return versions



HIGH_GRASS = '/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01'
LOW_BOXTHORN = '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'
SUPPORTED_MESHES = frozenset((LOW_BOXTHORN, HIGH_GRASS))
PALETTE = {
    'road': '/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1',
    'gravel': '/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1RoadsideParent',
    'soil': '/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaTerrainParent',
    'backdrop': '/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaTerrainParent',
}
EXTENSIONS = ('.pak', '.utoc', '.ucas')


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _filehash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as reader:
        for block in iter(lambda: reader.read(4 * 1024**2), b''):
            h.update(block)
    return h.hexdigest()


def _json(path, data):
    Path(path).write_text(json.dumps(data, separators=(',', ':'), allow_nan=False), encoding='utf-8')


def _window(doc, length, default=None):
    """Validate a paint-only window; native gameplay keeps its measured runout."""
    value = doc.get('test_window', default)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError('The painting test window must contain from_m and to_m.')
    start, end = value.get('from_m'), value.get('to_m')
    if (type(start) not in (int, float) or type(end) not in (int, float)
            or not math.isfinite(start) or not math.isfinite(end)
            or not 0 <= start < end <= length):
        raise ValueError('The painting test window must lie within the measured route.')
    return {'from_m': float(start), 'to_m': float(end), 'length_m': float(end-start)}


def _inputs(doc, track):
    """Refuse unsupported alpha paths before an expensive ground build."""
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9]{2,56}', track.level):
        raise ValueError('The imported track has an invalid private world identifier.')
    if track.road.get('surface') != 'fine_gravel':
        raise ValueError('The LiDAR alpha currently supports the tested gravel surface only.')
    length = float(track.road['station'][-1])
    if not math.isfinite(length) or length < 80:
        raise ValueError('The LiDAR route needs at least 80 measured metres for safe approach and finish gameplay. The painting window can be 20 yards.')
    if doc.get('removed') or getattr(track, 'instances', {}):
        raise ValueError('Imported LiDAR worlds must start without original scenery objects.')
    from far_away import validate_config
    from horizon import FOREST_PRESET, PRESETS as SURROUNDS
    validate_config(doc.get('far_away'))
    from ecosystem import validate_autofill
    validate_autofill(doc)
    if doc.get('far_away') and doc['far_away']['preset'] not in SURROUNDS:
        raise ValueError('Far away scenery requires a 360° background preset for LiDAR worlds.')
    from road_appearance import validate_width
    validate_width(doc.get('road_texture_width_m'))
    if doc.get('ground_style') not in (None, 'wales-fresh-exp1'):
        raise ValueError('Unknown experimental ground style.')
    saved_window = getattr(track, 'metadata', {}).get('test_window')
    window = _window(doc, length, saved_window)
    if (window or saved_window) and (doc.get('far_away') or {}).get('preset') == FOREST_PRESET:
        raise ValueError('Welsh Forest requires a full route. Choose another background for a short painting test.')
    if 'pace_note_edits' in doc:
        from pace_note_edits import for_project
        for_project(doc, track)
    if doc.get('stage_dressing') is not None:
        from stage_dressing import validate
        validate(doc['stage_dressing'])
        from showcases import identify
        if window or ('event_timing_start_m' in track.road and not identify(track)):
            raise ValueError('Stage dressing requires a full LiDAR route with standard timing.')
    return window


def _safe_directory(directory, fs):
    directory = Path(directory).resolve()
    paks = fs.paks.resolve()
    if directory == paks or paks in directory.parents:
        raise ValueError('Cook the track outside the game folders, then review its install plan.')
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def paved_track(track):
    """A draft's surface must never mutate the shared imported survey."""
    from copy import copy
    clone = copy(track)
    clone.road = dict(track.road, surface='asphalt')
    if 'driving_mesh' in clone.road:
        from pavement_relief import apply
        clone.road = apply(clone.road)
        # On flat surveys a wheel hollow can set the world's new low point.
        # Avoid regenerating long-route perimeters when the height bounds
        # did not move. Never replace a stale preview fit with a fresh one.
        fit = getattr(track, 'fit', None) or {}
        if ('origin_ue_m' in fit and 'rotation' in fit
                and {'centre', 'mesh', 'terrain'} <= clone.road.keys()):
            def elevations(road):
                z = np.asarray(road['driving_mesh']['vertices'])[:, 2]
                return z.min(), z.max()

            if elevations(clone.road) != elevations(track.road):
                from lidar_native import fit_world
                original = fit_world(track.road, [])[2]
                if not np.allclose(fit['origin_ue_m'], original, atol=1.e-9, rtol=0):
                    raise ValueError('The painting preview and original survey use different coordinates.')
                clone.fit = dict(fit, origin_ue_m=fit_world(clone.road, [])[2].tolist())
    return clone


def world_road(track):
    """Use the same timing and approach for a preview and the immutable world."""
    from showcases import identify
    row = identify(track)
    overrides = {}
    if row and 'timing' in row.get('previous', {}):
        from showcases import previous_copy
        if previous_copy(row, track):
            row = dict(row, timing=row['previous']['timing'])
        overrides['showcase_runout_m'] = track.road['station'][-1] - row['timing'][-1]
    ridge = ('reverse' if row['reverse'] else 'forward') if row and 'hillside' in row else None
    return {**track.road, **overrides, 'contour_long_start': not (row and row.get('practice')), 'contour_ridge': ridge}, row


def _base_world(track, fs, progress, *, pace_note_edits=None, rails=None):
    """Build/verify once, then reuse immutable local ground and gameplay files."""
    from lidar_native import build_world
    road, row = world_road(track)
    inputs = dict(writer=WRITER_VERSION, road=track.road, ridge=road['contour_ridge'], game_build=fs.build,
                  level=track.level, palette=PALETTE, restored_sequences=True, stock_scenery_eligible=False)
    if rails is not None:
        inputs['rail_digest'] = rails['digest']
        road['guardrail_boxes'] = rails['boxes']
    if 'showcase_runout_m' in road:
        inputs['showcase_runout_m'] = road['showcase_runout_m']
    if not road['contour_long_start']:
        inputs['contour_long_start'] = False
    note_options = {'pace_note_edits': pace_note_edits} if pace_note_edits else {}
    key = fingerprint({**inputs, **note_options})
    cache_root = Path(track.folder) / 'native-cache'
    paks = fs.paks.resolve()
    if cache_root.resolve() == paks or paks in cache_root.resolve().parents:
        raise ValueError('Store the LiDAR ground cache outside the game folders.')
    cache = cache_root / key
    manifest = cache / 'contour-ground.json'
    if manifest.is_file():
        saved = json.loads(manifest.read_text(encoding='utf-8'))
        if saved.get('cache_key') != key:
            raise ValueError('The cached ground belongs to a different survey or writer.')
        if not saved.get('file_hashes'):
            raise ValueError('The cached ground is incomplete. Rebuild its local cache.')
        for name, sha in saved['file_hashes'].items():
            if Path(name).name != name or _filehash(cache/name) != sha:
                raise ValueError('A cached ground file changed: '+name)
        progress('Reusing the verified LiDAR road and physics; rebuilding painting only.')
        return cache, saved, True
    cache_root.mkdir(parents=True, exist_ok=True)
    progress('Building the LiDAR road, collision and start/finish gameplay for the first time.')
    # build_world copies its palette from this module variable. Worker builds
    # run in a separate process; still restore globals even when a build fails.
    import lidar_native
    before_palette = lidar_native.MATERIALS
    try:
        lidar_native.MATERIALS = {**before_palette, **PALETTE}
        with tempfile.TemporaryDirectory(prefix='ground-', dir=cache_root) as tmp:
            folder = Path(tmp)
            archive = 'ContourLidarWorld'+track.level.removeprefix('ContourLidar')+key[:8]
            report = build_world(fs, track.level, road, [], folder,
                                 archive_name=archive, restore_sequence_cells=True,
                                 stock_layer_eligibility=False, **note_options)
            if row and not np.allclose(report['sector_stations_m'], row['timing'], rtol=0, atol=1e-6):
                raise ValueError('Showcase timing failed verification.')
            from stagegen.extract.iostore import Container
            files = sorted(report['files'])
            stem, = {Path(name).stem for name in files}
            if set(files) != {stem+ext for ext in EXTENSIONS}:
                raise ValueError('The LiDAR world did not produce one complete container trio.')
            container = Container(str(folder/(stem+'.utoc')))
            progress('Recording the verified ground cache and private world dependencies.')
            chunks = {path: _digest(container.read(path)) for path in container.files}
            saved = dict(cache_key=key, writer_version=WRITER_VERSION, stem=stem,
                         file_hashes={name: _filehash(folder/name) for name in files},
                         chunks=chunks, native_world=report, palette=PALETTE)
            _json(folder/'contour-ground.json', saved)
            # The complete cache becomes visible only after all checks pass.
            os.replace(folder, cache)
            # TemporaryDirectory owns its original path; it no longer exists.
        return cache, saved, False
    finally:
        lidar_native.MATERIALS = before_palette


def _copy_base(cache, saved, destination):
    """Copy the immutable cache into this reviewable build without hardlinks."""
    for name in saved['file_hashes']:
        target = destination/name
        if target.exists():
            raise ValueError('A cooked output file already exists: '+name)
        shutil.copyfile(cache/name, target)
        if _filehash(target) != saved['file_hashes'][name]:
            raise ValueError('Ground copy verification failed: '+name)


def _shader_maps(fs, source):
    from stagegen.build import container_header as headers
    from stagegen.build.iostore_write import container_header_chunk_id
    parent, index = fs.index[source]
    pid = struct.unpack_from('<Q', parent.chunk_ids[index])[0]
    header = headers.parse(fs.read_entry(parent, parent.chunk_index[container_header_chunk_id(parent.container_id)]))
    return parent.chunk_ids[index][8:], header.entries[pid].shader_maps


def _appearance(raw, track, width):
    if width is None:
        return raw, []
    from cook import component
    from native import import_path
    from road_appearance import apply
    from stagegen.extract.zen import Package
    pk = Package(raw)
    _, _, parts, _, _, refs, _ = component(pk, True)
    if len(parts) < 2:
        raise ValueError('Road width requires surrounding measured terrain.')
    soil = next((ref for ref in reversed(refs[1:]) if ref != refs[0]), None)
    if soil is None:
        raise ValueError('Road width requires a distinct surrounding ground material.')
    targets = {import_path(pk, ref): ref for ref in refs[1:]}
    targets[import_path(pk, refs[0])] = soil
    changed, check = apply(raw, track, width, targets)
    return changed, [check]


def distant_trees(plants, assets, track, *, paved_exterior=False, desert=False):
    """Keep a continuous strip of tree shadows beside every road edge.

    Project onto the horizontal plane so that cliffs and switchbacks always
    retain nearby casters. Half a sample step bounds the distance to a segment.
    """
    trees = [p for p in plants if '/Foliage/Trees/' in assets[p['mesh']]['path']]
    if desert:
        from dune_fade import MOUNTAIN_MARK
        from greece_soft_fill import PREFIX
        trees = [p for p in trees if p['id'].startswith((PREFIX, MOUNTAIN_MARK, 'dune-edge-'))]
    if not trees:
        return set()
    half_step = np.linalg.norm(np.diff(track.points[:, :2], axis=0), axis=1).max() / 2
    xy = np.asarray([p['position'][:2] for p in trees])
    clearance = track.index.query(xy)[0] - half_step - max(track.width) / 2
    # Paved exterior trees include dense, broad crowns down the valley.
    # Keep the foreground and hand-placed trees on the original policy.
    radius = 32. if desert or paved_exterior else 65.
    return {p['id'] for p, far in zip(trees, clearance > radius) if far}


def encode_cells(plants, assets, fit, track, greece, progress, *, index_start=0, forest=False, exterior=False,
                 legacy_order=False, line_verge=0., proxies=False, hillside=False, welsh_line=None):
    from native_cook import FOREST_PACKING, compact_batches
    from native_foliage import encode, encode_structure, uses_static_mesh, FOREST_GRASS
    from forest_fill import MARK
    from forest_canopy import SLOTS, WILLOW
    origin = np.asarray(fit['origin_ue_m'])
    main_path = 'acr/Content/Levels/'+track.level+'.umap'
    tiles = defaultdict(list)
    # The outer pass contains only non-interactive vegetation. Keep
    # foreground batching tight for the verge and high-frequency detail.
    desert = greece and not (forest or legacy_order or proxies)
    packing = desert or proxies or bool(forest and FOREST_PACKING)
    pavement = forest and getattr(track, 'road', {}).get('surface') == 'asphalt'
    extended = forest and extended_visibility(track)
    options = {}
    if legacy_order:
        options['legacy_order'] = True
    else:
        options['mesh_cache'] = True
    if pavement:
        options['pavement'] = True
    if extended:
        options['extended'] = True
    if welsh_line is not None:
        options['welsh_line'] = welsh_line
    if desert or (proxies and not forest):
        options['desert_packing'] = True
    if proxies:
        options['proxy'] = True
        options.pop('mesh_cache', None)
    far = (distant_trees(plants, assets, track, paved_exterior=pavement and exterior, desert=desert)
           if forest or desert else set())
    shade = set()
    if hillside and desert:
        from desert_stands import hillside_shadows
        shade = hillside_shadows(plants, assets, track, far)
    span = (75 if packing else 100) if exterior else 50
    if proxies:
        span = 760 if forest else 350
    if desert and exterior:
        span = 105
    structures = []
    # The large tufts on an approaching bank are visible well beyond the
    # normal 76 m grass fade. Isolate them from small plants and manual rows.
    bank_layers = tuple(MARK+layer for layer in ('slope', 'bank', 'verge'))
    tagged = []
    for plant in plants:
        mesh = assets[plant['mesh']]['path']
        if '-power-' in plant['id']:
            from power_lines import split_id
            if split_id(plant['id']):
                tagged.append(dict(plant,asset=mesh))
                continue
        if not proxies and uses_static_mesh(mesh):
            structures.append(((mesh, False, False, False), [plant]))
            continue
        world = np.asarray(plant['position']) + origin
        bank = (forest and not (pavement or extended or exterior) and mesh == FOREST_GRASS
                and plant['id'].startswith(bank_layers) and plant['scale'] >= 2.4)
        key = (mesh, plant['id'] in far, plant['id'] in shade, bank)
        tiles[(key, *(math.floor(v/span) for v in world[:2]))].append(plant)
    from showcases import identify
    row = identify(track)
    dense = proxies or forest or desert or bool(row and 'hillside' in row)
    # Keep the 50 m foreground tiles. Fill spare space between nearby
    # clusters while retaining short, spatially sorted 56-plant children.
    capacity = 224 if dense else 56
    if desert or proxies:
        from instance_bounds import CAPACITIES
        capacity = CAPACITIES[-1]
    batches = list(compact_batches(tiles, fit, max_span=2 * span if packing else span,
                                   capacity=capacity, forest_packing=packing)) + structures
    records, outputs = [], []
    for i, ((mesh, distant, cast, bank), batch) in enumerate(batches):
        if i % 25 == 0:
            progress(f'Encoding native scenery groups: {i+1} of {len(batches)}.')
        try:
            if not proxies and uses_static_mesh(mesh):
                raw, record = encode_structure(batch[0], fit, track.level, index_start+i, mesh)
            else:
                raw, record = encode(batch, fit, track.level, index_start+i, mesh_path=mesh, greece=greece,
                                     dense=dense, forest=forest, distant=distant and not cast,
                                     **(dict(options, extended=True) if bank else options))
                if bank:
                    record['bank_grass'] = True
                # Far bends can be visible from well outside the local streaming
                # radius. Keep that range independent of the shadow setting.
                if proxies or (desert and distant):
                    record['stream_with_route'] = True
                if extended and mesh in SLOTS and mesh != WILLOW:
                    record['stream_with_route'] = True
                if cast:
                    record['hillside_shadow'] = True
                elif distant:
                    record['distant_tree'] = True
        except (ValueError, KeyError, NotImplementedError) as exc:
            raise ValueError('Cannot build this asset: '+mesh+'. Your saved draft is safe. '+str(exc)) from exc
        record['mesh'] = mesh
        record['placement_ids'] = [p['id'] for p in batch]
        records.append(record)
        outputs.append((main_path[:-5]+'/_Generated_/'+record['copy_id']+'.umap', raw))
    if tagged:
        from native_lines import build_runs
        progress('Checking overhead lines, support sockets and road clearance.')
        for raw, record in build_runs(tagged, fit, track, index_start+len(records), line_verge):
            records.append(record)
            outputs.append((main_path[:-5]+'/_Generated_/'+record['copy_id']+'.umap', raw))
    return records, outputs


def stream_cells(prior, records, track):
    from stagegen.extract.zen import Package
    from forest_streaming import asset_refs
    if records:
        import goldhill_full_baked_package as spatial
        previous_level = spatial.LEVEL
        try:
            spatial.LEVEL = track.level
            main = spatial.spatial_main(prior, records)
        finally:
            spatial.LEVEL = previous_level
    else:
        main = prior
    before, after = Package(prior), Package(main)
    for i, export in enumerate(before.exports):
        if (not export.name.startswith('WorldPartitionRuntimeSpatialHash_')
                and before.export_bytes(export) != after.export_bytes(after.exports[i])):
            raise ValueError('Painting changed a protected existing world export: '+export.name)
    streams = {}
    for entry in after.exports:
        streams.setdefault(entry.name, []).append(entry)
    for record in records:
        stream, = streams.get('WorldPartitionLevelStreaming_'+record['copy_id'], [])
        path, world, _ = asset_refs(after, stream)
        if path != '/Game/Levels/'+track.level+'/_Generated_/'+record['copy_id'] or world != track.level:
            raise ValueError('A native foliage streaming reference does not resolve to its cell.')
    return main


def _verify_dressing(main, rows):
    from host import FORWARD
    from lidar_host import cell_layers
    from stagegen.extract.zen import Package
    package = Package(main)
    exports = {e.name:e for e in package.exports}
    if sum(e.name.startswith('BC_CrowdSystemManager_Wales_C_') for e in package.exports) != 1:
        raise ValueError('Expected the native Wales crowd manager.')
    forward = cell_layers(package, package.export_bytes(exports[FORWARD]))
    for row in rows:
        key = row['copy_id']
        if (len(forward) != 1 or key not in exports or 'WorldPartitionLevelStreaming_'+key not in exports
                or cell_layers(package, package.export_bytes(exports[key])) != forward):
            raise ValueError('A stage dressing cell is missing from the Forward layer.')


def build(doc, directory, progress, *, omit_unplaceable=False, driver_trial=False, crowd_plan=None, dune_band=None,
          installed_base=None):
    """Cook one frozen imported-stage draft locally; return an install audit."""
    from placement_workers import export_for_cook
    from ground_contact import apply_ground_contact

    started = time.perf_counter()
    track = load_track(doc["stage"])
    if installed_base is not None:
        if driver_trial or omit_unplaceable:
            raise ValueError('A banked painting requires a complete editor build.')
        track = installed_base.track_for_painting(track)
    window = _inputs(doc, track)
    pavement = doc.get('pavement', False)
    rails = None
    if pavement:
        from application import require_forest_pavement
        require_forest_pavement()
        if (pavement is not True or window or driver_trial or installed_base is not None
                or (doc.get('far_away') or {}).get('preset') != 'forest_360'
                or doc.get('road_texture_width_m') != 0):
            raise ValueError('Choose Forest Pavement on a full, unbanked survey.')
        import forest_rails
        progress('Checking exposed banks and guardrail clearances.')
        track = paved_track(track)
        rails = forest_rails.plan(track)
        from forest_fill import MARK
        forest_rails.check_manual([p for p in doc['added'] if not p['id'].startswith(MARK)], rails)
    from horizon import apply as apply_horizon, uses_dunes, IMPERIAL_PRESET
    imperial = (doc.get('far_away') or {}).get('preset') == IMPERIAL_PRESET
    if imperial:
        from imperial_dunes import ensure_survey
        progress('Preparing the Imperial Dunes survey.')
        ensure_survey()
    fs = game()
    directory = _safe_directory(directory, fs)
    scene, workers = export_for_cook(doc, progress, omit_unplaceable=omit_unplaceable)
    timings = {'placements': round(time.perf_counter()-started, 2)}
    terrain_marks = scene.get('terrain_paint', [])
    omitted = scene.get('omitted_placement_ids', [])
    all_ids = {p['id'] for p in doc.get('added', [])} - {p['id'] for p in terrain_marks} - set(omitted)
    plants = list(scene['instances'])
    if pavement:
        from munster_forest import seat
        from munster_canopy import vary_canopy
        from munster_groundcover import vary_cover
        vary_cover(plants, scene['assets'], track.ground)
        seat(plants, scene['assets'], track)
        vary_canopy(plants, scene['assets'])
    if len(all_ids) != len(plants) or {p['id'] for p in plants} != all_ids:
        raise ValueError('The frozen painting contains missing or duplicate instance IDs.')
    if window:
        plants = [p for p in plants if window['from_m'] <= p['station_m'] <= window['to_m']]
    selected_ids = {p['id'] for p in plants}
    phase = time.perf_counter()
    contact = apply_ground_contact({**scene, 'instances': plants}, track, progress)
    timings['ground_contact'] = round(time.perf_counter()-phase, 2)

    if installed_base is None:
        cache, saved, reused = _base_world(track, fs, progress, pace_note_edits=doc.get('pace_note_edits'), rails=rails)
    else:
        cache, saved, reused = installed_base.cache, installed_base.saved, True
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    from host import FORWARD
    from native_foliage import SOURCE
    from showcases import identify
    from horizon import FOREST_PRESET
    forest = (doc.get('far_away') or {}).get('preset') == FOREST_PRESET
    greece = uses_dunes(doc.get('far_away'))
    showcase = identify(track)
    original_test = greece and not imperial and not forest and showcase and showcase.get('practice') and track.key == showcase['key']
    base = Container(str(cache/(saved['stem']+'.utoc')))
    base_header = headers.parse(base.read_entry(base.chunk_index[container_header_chunk_id(base.container_id)]))
    main_path = 'acr/Content/Levels/'+track.level+'.umap'
    prior = base.read(main_path)
    origin = np.asarray(saved['native_world']['origin_ue_m'])
    fit = dict(rotation=np.eye(3).tolist(), origin_ue_m=origin.tolist())
    if (not np.allclose(np.asarray(track.fit['rotation']), np.eye(3), atol=1.e-12, rtol=0)
            or not np.allclose(np.asarray(track.fit['origin_ue_m']), origin, atol=1.e-9, rtol=0)):
        raise ValueError('The painting preview and cooked LiDAR world use different coordinates.')
    chunk_suffix, shaders = _shader_maps(fs, SOURCE)
    phase = time.perf_counter()
    placed = [p for p in doc['added'] if p['id'] in selected_ids]
    # The pinned beta.6 writer already supplied the official event fixtures.
    legacy = driver_trial and writers(driver_trial=True)['dressing'] == 6
    course = []
    if not (legacy or window or original_test):
        import course_markings
        course = course_markings.plan(track, saved['native_world']['sector_stations_m'], placed)
    if pavement:
        import forest_posts
        posts = forest_posts.plan(track, saved['native_world']['sector_stations_m'],
                                  placed + [f['placement'] for f in course], rails)
        course.extend(posts['fixtures'])
    from desert_audience import applies
    desert = not (window or original_test or driver_trial) and applies(doc, placed)
    # Use the same canopy rules on both sides of the measured ground boundary.
    # Only the pinned trial reproduces the donor's original, mismatched instance map.
    order_options = {'legacy_order': True} if driver_trial else {}
    records, cells = encode_cells(plants, scene['assets'], fit, track, greece, progress, forest=forest,
                                  line_verge=doc.get('road_texture_width_m') or 0., hillside=desert, **order_options)
    # Generated fixtures have their own inventory. Painted IDs still cover
    # exactly the saved draft and incremental edits can retain these cells.
    course_records = []
    if course:
        progress('Checking the start and flying finish against the timing lines.')
        course_records, course_cells = course_markings.encode(course, fit, track, greece, progress, len(records), **order_options)
        cells.extend(course_cells)
        placed.extend(item['placement'] for item in course)
    if pavement:
        rail_records, rail_cells, markers = forest_rails.encode(
            rails, fit, track, progress, len(records) + len(course_records))
        course_records.extend(rail_records)
        cells.extend(rail_cells)
        placed.extend(markers)
    timings['encode_cells'] = round(time.perf_counter()-phase, 2)
    outputs = [(path, raw, shaders, chunk_suffix) for path, raw in cells]
    shots = dressing = visibility = None
    camera_obstacles = ((), ())
    streams = list(course_records)
    prefix = main_path[:-5]+'/_Generated_/'
    fitted = set()
    if doc.get('stage_dressing') is not None:
        from dressing_layout import plan_dressing
        phase = time.perf_counter()
        extras, dressing, shots, visibility, camera_obstacles = plan_dressing(
            track, doc, placed, base, saved['native_world'], progress, crowd_plan=crowd_plan, desert=desert,
            **({'reservations': rails['reservations'] + posts['reservations'], 'rail_boxes': rails['boxes']} if pavement else {}))
        for row in dressing['cells']:
            source = prefix+row['source']+'.umap'
            pid = headers.package_id(Package(base.read(source)).name)
            key = row['copy_id']
            outputs.append((prefix+key+'.umap', extras[key], base_header.entries[pid].shader_maps,
                            base.chunk_ids[base.files[source]][8:]))
            if not row['override']:
                streams.append(row)
            else:
                fitted.add(key)
        timings['stage_dressing_and_camera_plan'] = round(time.perf_counter()-phase, 2)
    # The sequence cells stream even with spectators off or no room for a
    # timing crowd. The locked practice showcase keeps its approved sequence.
    cleanup = []
    if not (legacy or original_test):
        from sequence_scenery import SEQUENCES, strip_donor_scenery
        cleanup = sorted(SEQUENCES.keys() - fitted)
    for key in cleanup:
        path = prefix + key + '.umap'
        template = Package(base.read(path))
        raw = strip_donor_scenery(template, key, fitted=False)
        pid = headers.package_id(template.name)
        outputs.append((path, raw, base_header.entries[pid].shader_maps, base.chunk_ids[base.files[path]][8:]))
    encoded_ids = [pid for record in records for pid in record['placement_ids']]
    if set(encoded_ids) != selected_ids or len(encoded_ids) != len(selected_ids):
        raise ValueError('A painted native instance was lost or duplicated during grouping.')
    phase = time.perf_counter()
    progress('Updating painting visibility and the selected road texture width.')
    width_checks = []
    terrain_faces = 0
    forward_path = main_path[:-5]+'/_Generated_/'+FORWARD+'.umap'
    # Free Draw and imported surveys share this writer, with or without a
    # distant landscape. Restore the installed recipe before terrain strokes
    # for new cuts, or in Unbanked.original for earlier banked roads.
    fresh = not driver_trial and not original_test and installed_base is None
    from continuous_ground import joined_width
    joined = joined_width(track, doc) if fresh else 0.
    if installed_base is not None:
        # Preserve the installed Free Draw join and its two-section gravel
        # layout. Older roads without a join must keep their original layout.
        joined = installed_base.parent.audit['ground_style'].get('joined_gravel_m', 0.)
        if joined and joined != joined_width(track, doc):
            raise ValueError('A scenery refresh cannot change the installed gravel join.')
    import dune_fade
    fade = imperial and not window and (not driver_trial or dune_band is not None) and any(dune_fade.sources(placed))
    inherited = installed_base is not None and installed_base.parent.audit['ground_style']['style'] == 'continuous-dirt-v1'
    # A scenery refresh inherits the installed shoulder and bank treatment.
    # Older roads keep their original material layout through every repaint.
    inherit_cut = inherited and installed_base.parent.audit['ground_style'].get('forest_cuttings') is True
    cuttings = inherit_cut or bool(fresh and forest and not pavement and not joined
                                   and doc.get('road_texture_width_m'))
    repairs = []
    if pavement:
        from forest_pavement import apply as pave
        forward, ground_art, ground_report = pave(base.read(forward_path), fs, track, progress)
        width_checks.append(ground_report['transition'])
    elif fresh or inherited or (greece and not original_test):
        from continuous_ground import apply as apply_continuous, BAND_M
        forward, ground_art, ground_report = apply_continuous(
            base.read(forward_path), fs, track, progress, doc.get('road_texture_width_m'),
            band_m=6. if imperial else (1.8 if forest else BAND_M), forest=forest,
            joined=bool(joined), elatia=desert, on_repair=repairs.append, cuttings=cuttings,
            terrain_marks=terrain_marks)
        width_checks.append(ground_report['transition'])
    else:
        from wales_ground import apply as apply_ground
        forward, ground_art, ground_report = apply_ground(base.read(forward_path), fs, track, progress,
                                                        greece=bool(original_test))
        if doc.get('road_texture_width_m') is not None:
            forward, width_checks = _appearance(forward, track, doc['road_texture_width_m'])
    # The standalone driver reconstructs checksum-pinned archives. Only
    # editor builds can change the visible road without a new driver recipe.
    if not driver_trial and not pavement:
        from gravel_uv import apply as local_gravel
        forward = local_gravel(forward, ground_report)
        if fresh or inherit_cut:
            from gravel_surface import generate
            if forest:
                from ground_masks import FOREST_ROAD, FOREST_TRIM, FOREST_TRIM_PARENT, FOREST_SOIL
                ground_report.update(forest_sources=[FOREST_ROAD, FOREST_TRIM, FOREST_TRIM_PARENT, FOREST_SOIL])
                progress('Laying Hafren gravel and blending forest shoulders.')
            elif desert:
                progress('Laying Elatia gravel, worn lines and loose shoulders.')
            else:
                progress('Laying Elatia Blend 1.0 gravel and blending the shoulders.')
            banks = None
            if cuttings:
                from forest_banks import roadside
                banks = roadside(track)
            forward = generate(forward, ground_report, forest=forest, wear=desert, banks=banks)
        if fresh or 'gravel_uv' in ground_report:
            for check in width_checks:
                check.update(driving_section_unchanged=False, driving_geometry_unchanged=True)
    if terrain_marks:
        from cook import component, rewrite_cell
        ground_sections = len(component(Package(forward), True)[2])
        forward, _, terrain_faces = rewrite_cell(forward, track, {}, [], terrain_marks, True,
                                                  ground_sections=ground_sections)
        width_checks.append({'painted_terrain_faces':terrain_faces})
    if repairs:
        # Select sites on the original survey so a local fold cannot reroll
        # scenery down the route. Seat only cells over the repaired soil.
        from cook import component
        repair, = repairs
        repair.report['sections'] = len(component(Package(forward), True)[2])
        if not forest:
            repair.seat(records + course_records, outputs, dressing, extras if dressing else None)
    # This Forward override wins over the cached world, including on an
    # existing route. Leave the immutable road and collision cache alone.
    replay = None
    sand = []
    if original_test:
        from dune_surround import apply_original_test
        forward, horizon_report = apply_original_test(forward, fs, track, progress, ground_art,
                                                      ground_report['material'])
    else:
        forward, horizon_report = apply_horizon(forward, track, doc.get('far_away'), progress,
                                                 ground_material=ground_report['material'], ground_art=ground_art,
                                                 gravel=(joined, ground_report['roadside_material']) if joined else None,
                                                 on_sand=sand.append if fade or forest or desert else None)
    if forest:
        from forest_grass import materials as grass_materials
        from forest_canopy import materials as canopy_materials
        ground_art.update(grass_materials(fs, track.level, pavement=pavement))
        ground_art.update(canopy_materials(fs, track.level))
        terrain = sand.pop()
        edge, extra, cliffs = dune_fade.encode(
            track, terrain, placed, fit, len(records)+len(course_records), progress, forest=True,
            pavement=pavement, **order_options)
        streams.extend(edge)
        course_records.extend(edge)
        outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
        horizon_report.update(forest_cells=len(edge), forest_cliff_exclusions=cliffs,
                              forest_instances=sum(len(r['placement_ids']) for r in edge))
        if not pavement and not driver_trial:
            import forest_skyline
            ground_art.update(canopy_materials(fs, track.level, skyline=True))
            progress('Fitting distant Welsh treelines to the hills.')
            edge, extra, skyline = forest_skyline.encode(
                track, terrain, fit, len(records)+len(course_records), progress)
            streams.extend(edge)
            course_records.extend(edge)
            outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
            horizon_report.update(skyline)
        del terrain
        if repairs:
            # On wide surveys, outer trees can root on measured soil from
            # 22 m out, within reach of a wall repair. Fit every cell once.
            repair.seat(records + course_records, outputs, dressing, extras if dressing else None)
    if (desert or fade) and not driver_trial:
        progress('Growing Elatia boxthorn and pine stands on the surrounding hills.')
        if desert:
            from desert_stands import hillside
            from greece_soft_fill import generate
            band = generate(track, progress, exterior=True)['placements']
            hills, band = hillside(track, band, placed)
        else:
            hills = dune_fade.mountain_rows(track)
        edge, extra, cliffs = dune_fade.encode(
            track, sand[0], placed, fit, len(records)+len(course_records), progress,
            band=hills, mountains=True, hillside=desert, **order_options)
        streams.extend(edge)
        course_records.extend(edge)
        outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
        horizon_report.update(mountain_reach_m=dune_fade.MOUNTAIN_REACH,
                              mountain_cliff_exclusions=cliffs,
                              mountain_instances=sum(len(r['placement_ids']) for r in edge))
        del hills
        if desert:
            from gravel_marks import scatter
            progress('Following the gravel surface with small loose pebbles.')
            edge, extra = scatter(forward, track, saved['native_world']['sector_stations_m'], fit,
                                  len(records)+len(course_records), progress, fresh=fresh)
            horizon_report['road_stones'] = sum(r['instances'] for r in edge)
            horizon_report['verge_contact'] = 1
            streams.extend(edge)
            course_records.extend(edge)
            outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
            from dressing_layout import read_layout
            from gravel_banks import append as build_gravel_banks
            from gravel_marks import MARK, OUTCROP, encode as gravel_marks
            progress('Blending short gravel banks into the shoulders.')
            layout = read_layout(dressing, origin, extras.__getitem__) if dressing else None
            gates = saved['native_world']['sector_stations_m']
            from desert_cuttings import append as expose_banks
            forward = expose_banks(forward, track, gates, fit, placed, layout, horizon_report,
                                   repair=repairs[0] if repairs else None)
            forward, projections = build_gravel_banks(forward, track, gates, fit, placed, layout,
                                                       joined, horizon_report)
            progress('Fitting short groups of tyre impressions to braking zones.')
            marks = {MARK: [], OUTCROP: []}
            for record, (path, raw) in gravel_marks(track, gates, fit, len(records)+len(course_records),
                                                     extra=projections):
                course_records.append(record)
                streams.append(record)
                outputs.append((path, raw, shaders, chunk_suffix))
                marks[record['mesh']].append(record['station_m'])
            horizon_report['tyre_marks_m'] = marks[MARK]
            horizon_report['exposed_rocks_m'] = marks[OUTCROP]
        import desert_skyline
        progress('Fitting lightweight Elatia trees and treelines to distant ridges.')
        edge, extra, skyline = desert_skyline.encode(track, sand[0], fit, len(records)+len(course_records),
                                                    progress, elatia=desert,
                                                    mountain_sites=horizon_report.get('mountain_sites', ()))
        streams.extend(edge)
        course_records.extend(edge)
        outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
        horizon_report.update(skyline)
        if desert:
            from desert_relief import rock_faces, structures
            progress('Checking the road and all exposed edges of the limestone faces.')
            faces = rock_faces(track, sand[0], placed, gates=gates, layout=layout)
            horizon_report['rock_faces_m'] = [site['station_m'] for site in faces]
            sites = horizon_report.get('mountain_sites', [])+faces
            for record, (path, raw) in structures(sites, track, fit, len(records)+len(course_records)):
                course_records.append(record)
                streams.append(record)
                outputs.append((path, raw, shaders, chunk_suffix))
    if desert:
        horizon_report['desert_stands'] = 1
        edge, extra, cliffs = dune_fade.encode(
            track, sand.pop(), placed, fit, len(records)+len(course_records), progress, band=band, hillside=True, **order_options)
        streams.extend(edge)
        course_records.extend(edge)
        outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
        horizon_report.update(desert_band_m=dune_fade.WIDTH, desert_cliff_exclusions=cliffs,
                              desert_band_instances=sum(len(r['placement_ids']) for r in edge))
    if fade:
        mesh, = sand
        if not driver_trial and dune_band is None:
            from painter import DATA
            dune_band = dune_fade.workspace_band(DATA, track, placed)
        edge, extra, cliffs = dune_fade.encode(
            track, mesh, placed, fit, len(records)+len(course_records), progress, band=dune_band, **order_options)
        streams.extend(edge)
        course_records.extend(edge)
        outputs.extend((path, raw, shaders, chunk_suffix) for path, raw in extra)
        horizon_report.update(fade_version=dune_fade.VERSION, dune_fade_m=dune_fade.WIDTH,
                              dune_band_cells=len(edge), dune_cliff_exclusions=cliffs,
                              dune_band_instances=sum(len(r['placement_ids']) for r in edge))
        del mesh, sand
    if not driver_trial and installed_base is None:
        # Defer loose stones on a camber draft. The last pass fits them to the
        # actual banks. Fitting to the provisional slope can shrink them twice.
        from camber_scenery import seat_cells
        contact['final'] = seat_cells(forward, records + course_records, outputs, progress,
                                      forest=forest, desert=desert and 'draft_camber' not in doc)
    if not original_test:
        from replay_native import apply as apply_replay
        import replay_coverage
        sectors = saved['native_world']['sector_stations_m']
        barriers = {'rail_boxes': rails['boxes']} if pavement else {}
        coverage = None
        if replay_coverage.eligible(driver_trial=driver_trial, banked=installed_base is not None,
                                    window=window, showcase=showcase, key=track.key, obstacles=camera_obstacles):
            started_review = time.perf_counter()
            shots, coverage, undressed = replay_coverage.review(
                forward, track, placed, shots, camera_obstacles, sectors, records + course_records,
                outputs, progress, greece=greece, forest=forest, **barriers)
            timings['camera_coverage'] = round(time.perf_counter()-started_review, 2)
            visibility = visibility or undressed
        forward, replay = apply_replay(forward, track, placed, fs.build, progress,
                                       timing=sectors, shots=shots, **barriers)
        if driver_trial:
            replay['version'] = writers(driver_trial=True)['replay']
        if coverage:
            replay['coverage'] = coverage
    if forest:
        if not driver_trial:
            from forest_shade import apply as shade_grass
            progress('Balancing ground cover under the local canopy.')
            horizon_report['canopy_shade'] = shade_grass(
                fs, track.level, records + course_records, outputs, ground_art, pavement=pavement)
        horizon_report['distant_tree_groups'] = sum(bool(r.get('distant_tree')) for r in records + course_records)
        if extended_visibility(track):
            horizon_report['route_tree_groups'] = sum(bool(r.get('stream_with_route')) for r in records + course_records)
    if (desert or fade) and not driver_trial:
        horizon_report['tree_shadow_clearance_m'] = 32.
        horizon_report['distant_tree_groups'] = sum(bool(r.get('distant_tree')) for r in records + course_records)
        if desert:
            horizon_report['hillside_shadow_groups'] = sum(
                bool(r.get('hillside_shadow')) for r in records+course_records)
            horizon_report['hillside_shadow_range_m'] = 174.
        from desert_cells import combine
        progress('Grouping nearby Elatia scenery into the same streaming cells.')
        horizon_report['streaming'] = combine(records, course_records, streams, outputs)
    main = stream_cells(prior, records + streams, track)
    lighting = None
    if imperial or not driver_trial:
        from sand_transition import isolate_sky, sunlight, _sun
        main = isolate_sky(sunlight(main, fs.build, False), fs.build)
        if forest:
            from forest_light import apply as balance_forest
            main = balance_forest(main, fs.build, pavement=pavement)
        if (desert or fade) and not driver_trial:
            main = desert_skyline.atmosphere(main, fs.build, summer=desert)
            if desert:
                main = desert_skyline.post_process(desert_skyline.controller(main, fs), fs)
        if _sun(Package(main))[-1] or isolate_sky(main, fs.build) != main:
            raise ValueError('Could not isolate the sun and sky settings.')
        lighting = dict(precomputed_sun=False, sky_isolated=True)
        if desert:
            lighting['controller'] = desert_skyline.GREECE_SKY
            lighting['sun_track'] = list(desert_skyline.SUN_TRACK)
            lighting['mesh_blend'] = desert_skyline.MESH_BLEND
    if dressing:
        _verify_dressing(main, dressing['cells'])
    after = Package(main)
    main_pid = headers.package_id(after.name)
    main_index = base.files[main_path]
    outputs.append((main_path, main, base_header.entries[main_pid].shader_maps, base.chunk_ids[main_index][8:]))
    if visibility:
        replay['sightlines'] = visibility
    pid = headers.package_id(Package(forward).name)
    index = base.files[forward_path]
    outputs.append((forward_path, forward, base_header.entries[pid].shader_maps, base.chunk_ids[index][8:]))

    if doc.get('loading_photo') is not None:
        from loading_photo import validate as photo_frame
        from loading_screens import TEMPLATE, stage_texture, texture, texture_file
        progress('Cooking the draft loading photo.')
        name = stage_texture(track.level)
        raw, _ = texture(fs.read(TEMPLATE), photo_frame(doc['loading_photo']), name)
        template, index = fs.index[TEMPLATE]
        outputs.append((texture_file(name), raw, [], template.chunk_ids[index][8:]))

    from build_modes import next_stem, prefix as paint_prefix
    # Fixed internal container identity for byte verification in a fresh driver
    # workspace. The driver assigns the external release priority separately.
    stem = paint_prefix(track.key)+'_82_P' if driver_trial else next_stem(track.key)
    cid, entries, chunks, hashes = name_hash(stem), {}, [], {}
    for path, raw, maps, suffix in outputs:
        package = Package(raw)
        pid = headers.package_id(package.name)
        if pid in entries:
            raise ValueError('The painted overlay contains a duplicate package identity.')
        entries[pid] = headers.StoreEntry([headers.package_id(n) for n in package.imported_package_names()], maps)
        chunks.append(ChunkIn(struct.pack('<Q', pid)+suffix, raw, path))
        hashes[path] = _digest(raw)
    for path, (template, raw) in ground_art.items():
        source, index = fs.index[template]
        name = '/Game/'+path.removeprefix('acr/Content/').rsplit('.', 1)[0]
        pid = headers.package_id(name)
        if path.endswith('.uasset'):
            package = Package(raw)
            if package.name != name or pid in entries:
                raise ValueError('Experimental ground asset path changed.')
            source_header = headers.parse(fs.read_entry(
                source, source.chunk_index[container_header_chunk_id(source.container_id)]))
            old_name = '/Game/'+template.removeprefix('acr/Content/').rsplit('.', 1)[0]
            old_id = headers.package_id(old_name)
            entries[pid] = headers.StoreEntry(
                [headers.package_id(n) for n in package.imported_package_names()],
                source_header.entries[old_id].shader_maps)
        chunks.append(ChunkIn(struct.pack('<Q', pid)+source.chunk_ids[index][8:], raw, path))
        hashes[path] = _digest(raw)
    available = {struct.unpack_from('<Q', c.chunk_ids[i])[0] for p, (c, i) in fs.index.items()
                 if p.endswith(('.uasset', '.umap'))}
    available.update(base_header.entries)
    available.update(entries)
    package_bytes = [item[1] for item in outputs]
    package_bytes.extend(raw for path, (_, raw) in ground_art.items() if path.endswith('.uasset'))
    missing = {n for raw in package_bytes for n in Package(raw).imported_package_names()
               if not n.startswith('/Script/') and headers.package_id(n) not in available}
    if missing:
        raise ValueError('The imported world has unresolved native painting dependencies: '+', '.join(sorted(missing)))
    chunks.append(ChunkIn(container_header_chunk_id(cid), headers.build(headers.ContainerHeader(cid, entries))))
    timings['terrain_streaming_and_dependencies'] = round(
        time.perf_counter()-phase-timings.get('camera_coverage', 0.), 2)
    phase = time.perf_counter()
    progress('Packaging the painting and checking binary readback and dependencies.')
    if any((directory/(stem+ext)).exists() for ext in EXTENSIONS):
        raise ValueError('The painting output trio already exists.')
    write_container(str(directory/stem), cid, chunks, (REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    archive = Container(str(directory/(stem+'.utoc')))
    if set(archive.files) != set(hashes) or any(_digest(archive.read(path)) != sha for path, sha in hashes.items()):
        raise ValueError('Native painting archive binary readback failed.')
    if dressing and dressing['version'] >= 10:
        from spectator_contact import verify_contacts
        verify_contacts(dressing, lambda key: archive.read(prefix + key + '.umap'))
    _copy_base(cache, saved, directory)
    if not legacy:
        from sequence_scenery import verify_sequence
        for key in (*fitted, *cleanup):
            verify_sequence(Package(archive.read(prefix + key + '.umap')), key, key in fitted)
    files = sorted(saved['file_hashes']) + [stem+ext for ext in EXTENSIONS]
    file_hashes = {**saved['file_hashes'], **{stem+ext: _filehash(directory/(stem+ext)) for ext in EXTENSIONS}}
    timings['package_and_verify'] = round(time.perf_counter()-phase, 2)
    surface = ground_report.get('surface_trial')
    recipe = dict(build_inputs=dict(surface_trial=surface['version'], surface_profile=surface['profile'])) if surface else {}
    if pavement:
        recipe.update(guardrails=rails['audit'], delineators=posts['audit'], road_surface='asphalt')
    return dict(stage=track.key, new_stage=True, level=track.level, revision=track.revision, **recipe,
                project_sha256=fingerprint(doc), game_build=fs.build, writers=writers(
                    driver_trial=driver_trial, forest=forest, pavement=pavement, joined_gravel=bool(joined), wear=desert,
                    sketch_hills=bool(track.road.get('sketch_hills')),
                    extended=forest and extended_visibility(track),
                    power_lines=any(r.get('wire_version') or r.get('isolated_support') for r in records),
                    wide_survey=forest and not pavement and dune_fade.wide_survey(track)),
                photo_sha256=fingerprint(doc.get("loading_photo")), lighting=lighting,
                representation='lidar-world-native-hism', changes=len(doc.get('added', [])),
                terrain_faces=terrain_faces, painted_instances=len(plants), saved_painted_instances=len(all_ids) + len(omitted),
                omitted_placement_ids=omitted,
                native_instances=len(plants), native_cells=len(records), records=records,
                compact_cells=True, baked_additions=0, baseline_total_instances=0,
                baseline_native_instances=0, baseline_baked_instances_remaining=0,
                baseline_removals=0, native_meshes=sorted({mesh for record in records for mesh in record.get('meshes', [record['mesh']])}),
                shared_mesh_reference=True, protected_existing_world_exports_unchanged=True,
                providers=[], chunks={**saved['chunks'], **hashes},
                container_chunks={saved['stem']:saved['chunks'], stem:hashes},
                container_roles={saved['stem']:'world', stem:'paint'}, files=files, file_hashes=file_hashes,
                bytes=sum((directory/name).stat().st_size for name in files),
                ground_cache_reused=reused, ground_cache_key=saved['cache_key'],
                ground_bytes=sum((directory/name).stat().st_size for name in saved['file_hashes']),
                painting_bytes=sum((directory/(stem+ext)).stat().st_size for ext in EXTENSIONS),
                native_world=saved['native_world'], palette=PALETTE, ground_style=ground_report,
                timing_gates_m=saved['native_world']['sector_stations_m'],
                sector_stations_m=saved['native_world']['sector_stations_m'],
                road_appearance=width_checks, test_window=window, horizon=horizon_report, replay_cameras=replay,
                stage_dressing=dressing, course_markings=course, course_cells=course_records,
                painting_excluded_from_test=len(all_ids)-len(plants), menu_tables_changed=0,
                ground_contact_version=contact['version'], ground_contact=contact,
                build_timings=timings, placement_workers=workers, fence_orientation=1,
                seconds=round(time.perf_counter()-started, 2),
                verification='Binary road/physics/gameplay validation, exact native placements, cluster bounds, streaming links, dependency checks and archive readback passed. Original donor scenery is disabled. Appearance, loading, driving and FPS on this imported LiDAR road require an offline ACR test.')
