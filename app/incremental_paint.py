"""Reuse a verified installed LiDAR painting for small native scenery edits."""
from copy import deepcopy
import hashlib
import json
import shutil
import struct
import time
from pathlib import Path

import numpy as np


def edit_plan(previous, current, records):
    """Locate slots to retire and rows to encode, or reject a full-build edit."""
    if {k:v for k,v in previous.items() if k != 'added'} != {k:v for k,v in current.items() if k != 'added'}:
        raise ValueError('Track settings changed.')
    old = {p['id']:p for p in previous['added']}
    new = {p['id']:p for p in current['added']}
    if len(old) != len(previous['added']) or len(new) != len(current['added']):
        raise ValueError('Painting has duplicate placement IDs.')
    retired = {pid for pid, p in old.items() if new.get(pid) != p}
    edits = [p for pid, p in new.items() if old.get(pid) != p]
    edit_ids = {p['id'] for p in edits}
    if not edits or len(retired | edit_ids) > 1024:
        raise ValueError('The edit requires a full scenery build.')
    from project import catalog
    if any(catalog()[p['asset']]['group'] == 'Terrain' for p in edits):
        raise ValueError('Terrain painting requires a full build.')
    # Use the same exact slot coverage and ordering check as deletion-only
    # builds. Coverage also disqualifies parents with uncooked or terrain IDs.
    retained = [p for pid, p in new.items() if pid not in edit_ids]
    deletions = deletion_plan(previous, {**current, 'added':retained}, records, allow_empty=True)
    return deletions, edits


def deletion_plan(previous, current, records, *, allow_empty=False):
    """Return deleted IDs by cell only for an exact deletion-only painting.

    An existing cell's IDs correspond to its currently nonzero native slots,
    in order. Reject additions, reordering, edits and missing baseline coverage;
    the caller can fall back to a full rebuild for those changes.
    """
    if not isinstance(previous, dict) or not isinstance(current, dict):
        raise ValueError('Painting snapshots must be objects.')
    if {k:v for k,v in previous.items() if k != 'added'} != {k:v for k,v in current.items() if k != 'added'}:
        raise ValueError('Settings changed; use a full painting build.')
    old, new = previous.get('added'), current.get('added')
    if not isinstance(old, list) or not isinstance(new, list):
        raise ValueError('Painting placements are malformed.')
    def index(rows):
        result = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'] or row['id'] in result:
                raise ValueError('Painting has missing or duplicate placement IDs.')
            result[row['id']] = row
        return result
    old_by_id, new_by_id = index(old), index(new)
    if not new_by_id.keys() <= old_by_id.keys():
        raise ValueError('New placements require a full painting build.')
    if any(old_by_id[key] != value for key, value in new_by_id.items()):
        raise ValueError('A retained placement changed; use a full painting build.')
    removed = old_by_id.keys() - new_by_id.keys()
    if not removed and not allow_empty:
        raise ValueError('No painted placements were removed.')
    if [row['id'] for row in new] != [row['id'] for row in old if row['id'] not in removed]:
        raise ValueError('Retained placement order changed; use a full painting build.')
    planned, covered, cells = {}, set(), set()
    for record in records:
        cell, mesh, ids = record.get('copy_id'), record.get('mesh'), record.get('placement_ids')
        if not isinstance(cell, str) or not cell or cell in cells or not isinstance(mesh, str) or not isinstance(ids, list):
            raise ValueError('Native cell inventory is malformed.')
        cells.add(cell)
        for pid in ids:
            if pid not in old_by_id or pid in covered or old_by_id[pid].get('asset') != mesh:
                raise ValueError('Native cell IDs do not match the frozen painting.')
            covered.add(pid)
        selected = [pid for pid in ids if pid in removed]
        if selected:
            if record.get('component') == 'StaticMeshComponent':
                raise ValueError('Moving or removing a structure requires a full painting build.')
            planned[cell] = selected
    if covered != old_by_id.keys():
        raise ValueError('Native cell inventory does not cover the frozen painting.')
    return planned


def _hide_slots(matrices, ids, removed, expected_hidden):
    """Return copied matrices and remaining IDs; validate active-slot order."""
    if matrices.ndim != 3 or matrices.shape[1:] != (4, 4) or not np.isfinite(matrices).all():
        raise ValueError('Invalid native instance matrices.')
    active = np.flatnonzero(np.linalg.norm(matrices[:, :3, :3], axis=(1, 2)) > 1e-8)
    if len(active) != len(ids) or len(matrices) - len(active) != expected_hidden:
        raise ValueError('Native active slots disagree with the frozen audit.')
    selected = set(removed)
    if len(selected) != len(removed) or not selected or not selected <= set(ids):
        raise ValueError('Selected IDs are absent or duplicated in the cell.')
    result = matrices.copy()
    for position, pid in enumerate(ids):
        if pid in selected:
            result[active[position], :3, :3] = 0
    return result, [pid for pid in ids if pid not in selected]


def patch_cell(raw, record, removed):
    """Hide selected IDs in one checked native cell, returning bytes and audit.

    Uses zero-scale slots as the ordinary native writer does for padding; the
    conservative pre-existing culling bounds remain unchanged. Rendering and
    overlay priority require separate runtime validation.
    """
    from native import import_path
    from stagegen.build.foliage import find_instances
    from stagegen.extract.zen import Package
    from zen_dependency_edit import groups

    pk = Package(raw)
    if len(pk.exports) <= 1:
        raise ValueError('Native cell has no foliage component.')
    from desert_cells import active_components
    indices = active_components(pk) if 'components' in record else [1]
    if len(indices) != record.get('components', 1):
        raise ValueError('Native component count does not match the frozen audit.')
    arrays = []
    bodies = {}
    for i in indices:
        body = pk.export_bytes(pk.exports[i])
        hit = find_instances(body)
        if not hit:
            raise ValueError('Native instance array was not found.')
        off, capacity = hit
        dependencies = groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, i)
        imported = {import_path(pk, ref) for group in dependencies for ref in group if ref < 0}
        if record.get('mesh') not in imported:
            raise ValueError('Native mesh dependency does not match the frozen audit.')
        arrays.append(np.frombuffer(body, '<f8', capacity * 16, off).reshape(capacity, 4, 4))
        bodies[i] = (bytearray(body), off)
    matrices = np.concatenate(arrays)
    ids = record.get('placement_ids')
    if not isinstance(ids, list) or len(ids) != len(set(ids)):
        raise ValueError('Native cell IDs are malformed.')
    updated, retained = _hide_slots(matrices, ids, removed, record.get('hidden_slots', 0))
    result = bytearray(raw)
    count = 0
    for i, slots in zip(indices, arrays):
        changed_body, off = bodies[i]
        changed_body[off:off + 128 * len(slots)] = updated[count:count+len(slots)].tobytes()
        count += len(slots)
        start = pk.exports[i].data_offset
        result[start:start + len(changed_body)] = changed_body
    result = bytes(result)
    check = Package(result)
    if check.name != pk.name or check.imported_package_names() != pk.imported_package_names():
        raise ValueError('Native package identity or dependencies changed.')
    for i, item in enumerate(pk.exports):
        expected = bytes(bodies[i][0]) if i in bodies else pk.export_bytes(item)
        if check.export_bytes(check.exports[i]) != expected:
            raise ValueError('Native foliage readback failed.')
    changed_record = deepcopy(record)
    changed_record['placement_ids'] = retained
    changed_record['instances'] = len(retained)
    changed_record['hidden_slots'] = count - len(retained)
    return result, changed_record


def _write_uncompressed_chunk(archive, handle, index, relative, payload):
    if relative < 0 or relative + len(payload) > archive.offlen[index][1]:
        raise ValueError('Requested write exceeds the native chunk bounds.')
    absolute = archive.offlen[index][0] + relative
    left = memoryview(payload)
    while left:
        block_index, within = divmod(absolute, archive.block_size)
        block = archive.blocks[block_index]
        if block.method != 0 or block.csize != block.usize or within >= block.usize:
            raise ValueError('Unexpected compressed or short source block.')
        take = min(len(left), block.usize - within)
        handle.seek(block.offset + within)
        handle.write(left[:take])
        absolute += take
        left = left[take:]


def build_deletion_revision(prior_directory, current, directory, new_stem, progress=lambda _: None):
    """Clone a frozen paint archive and patch deleted slots; does not install."""
    started = time.perf_counter()
    from build_modes import version
    from new_stage_install import _audit
    from scene import fingerprint
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import container_header_chunk_id
    from stagegen.extract.iostore import Container

    prior = Path(prior_directory).resolve(strict=True)
    target = Path(directory).resolve()
    if target == prior or prior in target.parents or target.exists() and any(target.iterdir()):
        raise ValueError('Choose an empty, separate output folder.')
    audit = json.loads((prior / 'audit.json').read_text(encoding='utf-8'))
    previous = json.loads((prior / 'project.trackpaint.json').read_text(encoding='utf-8'))
    prior_plan = json.loads((prior / 'install-plan.json').read_text(encoding='utf-8'))
    if audit.get('project_sha256') != fingerprint(previous) or previous.get('stage') != audit.get('stage'):
        raise ValueError('The frozen source project does not match its audit.')
    if prior_plan.get('stage') != audit['stage'] or prior_plan.get('painting_revision') != audit['project_sha256']:
        raise ValueError('The frozen source plan does not match its audit.')
    if prior_plan.get('plan_id') != fingerprint({k:v for k,v in prior_plan.items() if k != 'plan_id'})[:16]:
        raise ValueError('The frozen source installation plan changed.')
    # An identical dressed draft may already contain a retained layout. Replanning
    # just because Build was clicked twice could move those same spectators.
    plan = deletion_plan(previous, current, audit.get('records', []),
                         allow_empty=bool(audit.get('stage_dressing')))
    roles = audit.get('container_roles', {})
    paints = [stem for stem, role in roles.items() if role == 'paint']
    worlds = [stem for stem, role in roles.items() if role == 'world']
    if len(paints) != 1 or len(worlds) != 1 or any(role not in ('world', 'paint', 'menu') for role in roles.values()):
        raise ValueError('Expected one original painting archive and no overlay chain.')
    old_stem = paints[0]
    if version(audit['stage'], new_stem) <= version(audit['stage'], old_stem):
        raise ValueError('The replacement painting needs a newer container version.')
    progress('Checking frozen source archives and placement inventory.')
    _audit(prior, audit)
    old = Container(str(prior / (old_stem + '.utoc')))
    if old.flags != 8 or old.partition_count != 1 or any(b.method != 0 or b.csize != b.usize for b in old.blocks):
        raise ValueError('The source is not an unsigned uncompressed Contour archive.')
    old_header = container_header_chunk_id(old.container_id)
    if old_header not in old.chunk_index:
        raise ValueError('Source archive has no expected container header.')
    new_id = name_hash(new_stem)
    header_idx = old.chunk_index[old_header]
    old_header_bytes = old.read_entry(header_idx)
    if old_header_bytes[:4] != b'nCoI' or struct.unpack_from('<Q', old_header_bytes, 8)[0] != old.container_id:
        raise ValueError('Source container header identity is unexpected.')
    target.mkdir(parents=True, exist_ok=True)
    progress('Copying existing scenery without re-encoding unchanged cells.')
    for ext in ('.pak', '.utoc', '.ucas'):
        shutil.copyfile(prior / (old_stem + ext), target / (new_stem + ext))
    for stem in worlds:
        for ext in ('.pak', '.utoc', '.ucas'):
            src, dest = prior / (stem + ext), target / (stem + ext)
            # Keep independent files: later editing an output must never mutate
            # the frozen input through a same-volume hard link.
            shutil.copyfile(src, dest)
    toc_file = target / (new_stem + '.utoc')
    toc = bytearray(toc_file.read_bytes())
    at = struct.unpack_from('<I', toc, 20)[0] + 12 * header_idx
    if struct.unpack_from('<Q', toc, 56)[0] != old.container_id or toc[at:at + 12] != old_header:
        raise ValueError('Source table of contents changed while copying.')
    struct.pack_into('<Q', toc, 56, new_id)
    toc[at:at + 12] = container_header_chunk_id(new_id)
    toc_file.write_bytes(toc)
    records = deepcopy(audit['records'])
    changed_hashes = {}
    with (target / (new_stem + '.ucas')).open('r+b') as output:
        _write_uncompressed_chunk(old, output, header_idx, 8, struct.pack('<Q', new_id))
        for index, record in enumerate(records):
            selected = plan.get(record['copy_id'])
            if not selected:
                continue
            path = 'acr/Content/Levels/' + audit['level'] + '/_Generated_/' + record['copy_id'] + '.umap'
            if path not in old.files:
                raise ValueError('A changed native cell is absent from the frozen archive.')
            raw = old.read(path)
            if hashlib.sha256(raw).hexdigest() != audit['container_chunks'][old_stem][path]:
                raise ValueError('A source cell changed during the build.')
            patched, records[index] = patch_cell(raw, record, selected)
            if len(patched) != len(raw):
                raise ValueError('A native cell changed size.')
            _write_uncompressed_chunk(old, output, old.files[path], 0, patched)
            changed_hashes[path] = hashlib.sha256(patched).hexdigest()
    progress('Checking changed and unchanged native chunks.')
    after = Container(str(target / (new_stem + '.utoc')))
    chunks = dict(audit['container_chunks'][old_stem])
    chunks.update(changed_hashes)
    if after.container_id != new_id or set(after.files) != set(chunks):
        raise ValueError('Replacement archive identity or package inventory changed.')
    new_header_bytes = after.read_entry(after.chunk_index[container_header_chunk_id(new_id)])
    if new_header_bytes != old_header_bytes[:8] + struct.pack('<Q', new_id) + old_header_bytes[16:]:
        raise ValueError('Replacement container header changed unexpectedly.')
    for path, sha in chunks.items():
        if hashlib.sha256(after.read(path)).hexdigest() != sha:
            raise ValueError('Replacement archive failed chunk readback: ' + path)

    result = deepcopy(audit)
    result['project_sha256'] = fingerprint(current)
    result['changes'] = len(current['added'])
    for name in ('painted_instances', 'saved_painted_instances', 'native_instances'):
        result[name] = len(current['added'])
    result['records'] = records
    result['native_meshes'] = sorted({r['mesh'] for r in records if r['placement_ids']})
    result['container_roles'] = {worlds[0]:'world', new_stem:'paint'}
    result['container_chunks'] = {worlds[0]:audit['container_chunks'][worlds[0]], new_stem:chunks}
    result['chunks'] = {**audit['container_chunks'][worlds[0]], **chunks}
    result['files'] = [stem + ext for stem in (worlds[0], new_stem) for ext in ('.pak', '.utoc', '.ucas')]
    result['file_hashes'] = {}
    for name in result['files']:
        with (target / name).open('rb') as handle:
            result['file_hashes'][name] = hashlib.file_digest(handle, 'sha256').hexdigest()
    result['bytes'] = sum((target / name).stat().st_size for name in result['files'])
    result['painting_bytes'] = sum((target / (new_stem + ext)).stat().st_size for ext in ('.pak', '.utoc', '.ucas'))
    result['providers'] = []
    result['menu_tables_changed'] = 0
    result['menu_row_audit'] = []
    result.pop('menu', None)
    result.pop('incremental_edit', None)
    result.pop('build_timings', None)
    result['placement_workers'] = 1
    result['incremental_parent_source'] = str(prior)
    result['incremental_parent_plan_id'] = prior_plan['plan_id']
    result['incremental_parent_revision'] = prior_plan['painting_revision']
    result['incremental_deletion'] = {'changed_cells': len(plan), 'removed_ids': sum(map(len, plan.values())),
                                      'native_streaming_cells_retained': len(records),
                                      'source_world_reused_byte_identical': True,
                                      'note': 'Removed placements are zero-scale native slots; conservative bounds remain.'}
    result['ground_cache_reused'] = None
    result['seconds'] = round(time.perf_counter() - started, 2)
    result['verification'] = ('Frozen source, changed and unchanged package hashes, deleted native slots and archive readback passed. '
                              'Managed install, rendering and runtime behavior require separate checks.')
    from replay_coverage import retain_layout
    return retain_layout(result)


def _retains_outdated_contact_meshes(audit, current, edits):
    from ground_contact import SUPPORTED_MESHES, TALL_MESHES, VERSION

    version = audit.get('ground_contact_version')
    if version == VERSION:
        return False
    # Version 1 already used the same policy for low patches and pebbles.
    meshes = TALL_MESHES if version == 1 else SUPPORTED_MESHES
    edited_ids = {p['id'] for p in edits}
    return any(p['asset'] in meshes and p['id'] not in edited_ids for p in current['added'])


def _has_continuous_dunes(audit):
    from continuous_ground import STYLE
    from horizon import uses_dunes, IMPERIAL_PRESET

    ground = audit.get('ground_style') or {}
    horizon = audit.get('horizon')
    if ground.get('style') != STYLE or not uses_dunes(horizon) or not ground.get('material'):
        return False
    if horizon['preset'] == 'forest_360':
        from gravel_surface import FOREST_PROFILE
        from forest_background import BACKGROUND, REACH
        from forest_relief import VERSION
        from forest_skyline import HILLSIDE, MATERIALS, PANEL_LIMIT, SPRUCE_LIMIT
        panels = horizon.get('welsh_treelines')
        spruce = horizon.get('welsh_spruce')

        def valid(counts, names, limit):
            return (isinstance(counts, dict) and counts.keys() == set(names)
                    and all(type(n) is int and n >= 0 for n in counts.values())
                    and sum(counts.values()) <= limit)

        return (horizon.get('material') == ground['material'] and horizon.get('forest_version') == VERSION
                and (ground.get('surface_trial') or {}).get('profile') == FOREST_PROFILE
                and horizon.get('open_survey_edges') == 0 and 'forest_instances' in horizon
                and horizon.get('woodland_material') == BACKGROUND
                and type(horizon.get('woodland_triangles')) is int and horizon['woodland_triangles'] > 0
                and horizon.get('treeline_reach_m') == REACH
                and valid(panels, MATERIALS, PANEL_LIMIT) and valid(spruce, HILLSIDE, SPRUCE_LIMIT)
                and type(horizon.get('spruce_proxies')) is int and horizon['spruce_proxies'] == sum(spruce.values()))
    if horizon['preset'] == IMPERIAL_PRESET:
        from imperial_dunes import SHA, SCALE
        from sand_transition import DETAIL_M
        return (horizon.get('near_material') == ground['material']
                and bool(horizon.get('material'))
                and horizon.get('source_sha256') == SHA and horizon.get('open_survey_edges') == 0
                and horizon.get('continuous_sand') is True
                and horizon.get('dune_scale') == SCALE
                and horizon.get('wind_ripples') is True
                and horizon.get('detail_fade_m') == DETAIL_M
                and horizon.get('sand_lighting') == 2
                and horizon.get('precomputed_sun_shadows') is False)
    return horizon.get('material') == ground['material']


def _requires_ground_contact_cook(audit, current, edits):
    if audit.get('experimental_notice'):
        return False
    ground = audit.get('ground_style') or {}
    horizon = audit.get('horizon')
    if _has_continuous_dunes(audit):
        return _retains_outdated_contact_meshes(audit, current, edits)
    # Keep compatible incremental edits available for custom surrounds. A
    # forced full cook could replace a custom horizon with the stock preset.
    if ground.get('style') not in ('wales-fresh-v2', 'greece-gravel-v1') or (
            horizon and (horizon.get('experimental_mapping') != '96 m repeating planar Greek gravel'
                         or horizon.get('material') != ground.get('material'))):
        return False
    return _retains_outdated_contact_meshes(audit, current, edits)


def build_edit_revision(prior, audit, prior_plan, current, directory, stem, changes, progress):
    """Stream a complete replacement archive while reusing untouched packages."""
    from project import game, scene_export, track
    from ground_contact import apply_ground_contact
    from horizon import uses_dunes
    from new_stage_cook import _shader_maps, encode_cells, stream_cells
    from new_stage_install import _audit, _incremental_ground_unchanged
    from native_foliage import SOURCE
    from scene import fingerprint
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    started = time.perf_counter()
    retired, edits = changes
    old_stem, = (name for name, role in audit['container_roles'].items() if role == 'paint')
    world, = (name for name, role in audit['container_roles'].items() if role == 'world')
    if directory.resolve() == prior or any(directory.iterdir()):
        raise ValueError('Choose an empty, separate output folder.')
    _audit(prior, audit)
    old = Container(str(prior/(old_stem+'.utoc')))
    entries = headers.parse(old.read_entry(old.chunk_index[container_header_chunk_id(old.container_id)])).entries
    old_hashes = audit['container_chunks'][old_stem]
    route = track(current['stage'])
    scene = scene_export({**current, 'added': edits})
    contact = apply_ground_contact(scene, route, progress)
    progress(f'Encoding {len(edits)} added or edited placements.')
    prior_records = audit['records']
    # Packed actors consume one original ID per component. A later edit must
    # allocate after that entire range, even after a cut or a previous edit.
    next_index = sum(r.get('components', 1) for r in prior_records + audit.get('course_cells', []))
    new_records, outputs = encode_cells(scene['instances'], scene['assets'], route.fit, route,
                                         uses_dunes(current.get('far_away')), progress,
                                         index_start=next_index,
                                         hillside='hillside_shadow_range_m' in (audit.get('horizon') or {}),
                                         forest=(current.get('far_away') or {}).get('preset') == 'forest_360')
    suffix, shaders = _shader_maps(game(), SOURCE)
    main = 'acr/Content/Levels/'+route.level+'.umap'
    cell_root = main[:-5]+'/_Generated_/'
    new_chunks = {}
    for path, data in outputs:
        package = Package(data)
        pid = headers.package_id(package.name)
        if pid in entries or path in old.files:
            raise ValueError('A new scenery group conflicts with an existing package.')
        entries[pid] = headers.StoreEntry([headers.package_id(n) for n in package.imported_package_names()], shaders)
        new_chunks[path] = ChunkIn(struct.pack('<Q', pid)+suffix, data, path)

    records = list(prior_records)
    patches = {}
    for i, record in enumerate(prior_records):
        cell = record['copy_id']
        if cell in retired:
            path = cell_root+cell+'.umap'
            patches[path], records[i] = patch_cell(old.read(path), record, retired[cell])
    patches[main] = stream_cells(old.read(main), new_records, route)
    # The streaming package lives under the same identity. Recompute its imports.
    main_package = Package(patches[main])
    main_id = headers.package_id(main_package.name)
    entries[main_id] = headers.StoreEntry([headers.package_id(n) for n in main_package.imported_package_names()],
                                          entries[main_id].shader_maps)
    records.extend(new_records)
    world_archive = Container(str(prior/(world+'.utoc')))
    available = entries.keys() | headers.parse(world_archive.read_entry(
        world_archive.chunk_index[container_header_chunk_id(world_archive.container_id)])).entries.keys()
    available.update(struct.unpack_from('<Q', c.chunk_ids[i])[0] for path, (c, i) in game().index.items()
                     if path.endswith(('.uasset', '.umap')))
    for data in [patches[main], *(chunk.data for chunk in new_chunks.values())]:
        if any(headers.package_id(name) not in available for name in Package(data).imported_package_names()
               if not name.startswith('/Script/')):
            raise ValueError('An edited scenery package has unresolved dependencies.')
    cid = name_hash(stem)
    hashes = dict(old_hashes)
    hashes.update({path: hashlib.sha256(data).hexdigest() for path, data in patches.items()})
    hashes.update({path: hashlib.sha256(chunk.data).hexdigest() for path, chunk in new_chunks.items()})

    def chunks():
        for path, index in sorted(old.files.items(), key=lambda item: item[1]):
            if path in patches:
                data = patches[path]
            else:
                data = old.read_entry(index)
                if hashlib.sha256(data).hexdigest() != old_hashes[path]:
                    raise ValueError('A source package changed during the incremental build: '+path)
            yield ChunkIn(old.chunk_ids[index], data, path)
        yield from new_chunks.values()
        yield ChunkIn(container_header_chunk_id(cid), headers.build(headers.ContainerHeader(cid, entries)))

    progress(f'Reusing {len(prior_records)-len(retired):,} unchanged scenery groups.')
    write_container(str(directory/stem), cid, chunks(), (prior/(old_stem+'.pak')).read_bytes())
    check = Container(str(directory/(stem+'.utoc')))
    if set(check.files) != set(hashes) or any(hashlib.sha256(check.read(path)).hexdigest() != sha
                                             for path, sha in hashes.items()):
        raise ValueError('Incremental painting archive readback failed.')
    if headers.parse(check.read_entry(check.chunk_index[container_header_chunk_id(cid)])).entries != entries:
        raise ValueError('Incremental painting dependencies changed during packaging.')
    for ext in ('.pak', '.utoc', '.ucas'):
        shutil.copyfile(prior/(world+ext), directory/(world+ext))
    files = [name+ext for name in (world, stem) for ext in ('.pak', '.utoc', '.ucas')]
    file_hashes = {}
    for name in files:
        with (directory/name).open('rb') as handle:
            file_hashes[name] = hashlib.file_digest(handle, 'sha256').hexdigest()
    result = dict(audit, project_sha256=fingerprint(current), changes=len(current['added']),
                  painted_instances=len(current['added']), saved_painted_instances=len(current['added']),
                  native_instances=len(current['added']), native_cells=len(records), records=records,
                  native_meshes=sorted({r['mesh'] for r in records if r['placement_ids']}),
                  container_roles={world:'world', stem:'paint'},
                  container_chunks={world:audit['container_chunks'][world], stem:hashes},
                  chunks={**audit['container_chunks'][world], **hashes}, files=files, file_hashes=file_hashes,
                  bytes=sum((directory/name).stat().st_size for name in files),
                  painting_bytes=sum((directory/name).stat().st_size for name in files if Path(name).stem == stem),
                  providers=[], menu_tables_changed=0, menu_row_audit=[], ground_cache_reused=True,
                  incremental_parent_source=str(prior), incremental_parent_plan_id=prior_plan['plan_id'],
                  incremental_parent_revision=prior_plan['painting_revision'],
                  incremental_edit={'encoded_placements':len(edits), 'new_cells':len(new_records),
                                    'patched_cells':len(retired), 'reused_cells':len(prior_records)-len(retired)},
                  ground_contact=contact, placement_workers=1, seconds=round(time.perf_counter()-started, 2),
                  verification='Existing road and ground, native cells, streaming and replacement archive verified.')
    if not _retains_outdated_contact_meshes(audit, current, edits):
        result['ground_contact_version'] = contact['version']
    for key in ('menu', 'incremental_deletion', 'build_timings'):
        result.pop(key, None)
    _incremental_ground_unchanged(audit, result, changes=changes)
    from replay_coverage import retain_layout
    return retain_layout(result)


def select_parent(current, progress, *, preview=False):
    """Choose the same installed dressing for preview and build, or plan afresh."""
    from deployment import validate_root
    from project import game, track
    from stage_management import read, registry, require
    from fence_orientation import X_AXIS_FENCES
    from continuous_ground import STYLE as CONTINUOUS_STYLE
    from horizon import uses_dunes
    from native_foliage import STATIC_COMPONENT, uses_static_mesh
    from replay_cameras import VERSION as replay_version

    row = registry()['stages'].get(current.get('stage'))
    if row is None or row.get('state') != 'installed':
        return None
    prior = Path(row['source']).resolve(strict=True)
    workspace = Path(row['workspace']).resolve(strict=True)
    if prior.parent != (workspace / 'builds').resolve() or Path(row['owner']).resolve() != (workspace / 'engine-state/installed.json').resolve():
        raise ValueError('The installed stage source or ownership path is unexpected.')
    audit = read(prior / 'audit.json')
    previous = read(prior / 'project.trackpaint.json')
    if audit.get('stage') != current.get('stage') or row.get('stage') != audit.get('stage'):
        raise ValueError('The installed stage and source do not match.')
    if current.get('revision') != audit.get('revision') or track(current['stage']).revision != audit.get('revision'):
        raise ValueError('The surveyed route changed since this stage was installed.')
    if audit.get('native_crowds') or audit.get('crowd_manifest_sha256'):
        raise ValueError('This showcase has a separate crowd recipe. Use its original builder or start a new route.')
    from power_lines import split_id
    if any(split_id(p['id']) for doc in (previous,current) for p in doc.get('added',())
           if '-power-' in p['id']):
        # A conductor and several supports share one cell. Never delete one
        # as an independent foliage slot or retain an obsolete connection.
        return None
    if current.get('pavement') or previous.get('pavement'):
        # Refit generated roadside fixtures and their exclusion zones together.
        return None
    from scene import fingerprint
    from new_stage_cook import writers, extended_visibility
    if not audit.get('experimental_notice'):
        forest = (current.get('far_away') or {}).get('preset') == 'forest_360'
        from dune_fade import wide_survey
        wide = forest and wide_survey(track(current['stage']))
        if wide and previous.get('added') != current.get('added'):
            # Reapply manual exclusions to the trees on the measured apron.
            return None
        from continuous_ground import joined_width
        route = track(current['stage'])
        if (audit.get('writers') != writers(forest=forest, wide_survey=wide,
                                            wear='road_stones' in (audit.get('horizon') or {}),
                                            sketch_hills=bool(getattr(route, 'road', {}).get('sketch_hills')),
                                            joined_gravel=bool(joined_width(route, current)),
                                            extended=forest and extended_visibility(route))
                or audit.get('photo_sha256') != fingerprint(current.get('loading_photo'))):
            return None
        from landmark_assets import HARD, generated
        def buildings(doc):
            return [p for p in doc.get('added',()) if p.get('asset') in HARD and generated(p)]
        if buildings(previous)!=buildings(current):
            # A moved site changes apron exclusions and replay sightlines.
            return None
        if forest:
            from forest_shade import same_cover
            if not same_cover(previous, current):
                progress('Refitting grass shade to the edited forest.')
                return None
        approach = (audit.get('native_world') or {}).get('start_approach') or {}
        if approach.get('drive_to_line_m') != 35.:
            return None
    dressing = audit.get('stage_dressing')
    if current.get('stage_dressing') is not None or dressing:
        from stage_dressing import VERSION
        if audit.get('experimental_notice'):
            raise ValueError('Use a new full LiDAR project to dress this custom showcase.')
        if (not dressing or dressing.get('version') != VERSION
                or dressing.get('settings') != current.get('stage_dressing')):
            return None
    # Both incremental paths retain the entire Forward cell. A pre-camera
    # painting must replace that cell once, even for a one-object deletion.
    if (audit.get('replay_cameras') or {}).get('version') != replay_version and not audit.get('experimental_notice'):
        return None
    # The saved preset ID can stay identical across the ground upgrade. Inspect
    # the installed materials before either incremental path can reuse them.
    if (uses_dunes(current.get('far_away')) and not audit.get('experimental_notice')
            and not _has_continuous_dunes(audit)):
        progress('Updating the gravel, verge and dunes together for this stage.')
        return None
    from dune_fade import reusable
    if not reusable(previous, current, audit.get('horizon')):
        progress('Rebuilding the foliage fade to match Greece Style Fill.')
        return None
    if not audit.get('fence_orientation') and any(p['asset'] in X_AXIS_FENCES for p in previous['added']):
        return None
    if any(record.get('placement_ids') and uses_static_mesh(record['mesh'])
           and record.get('component') != STATIC_COMPONENT for record in audit.get('records', [])):
        return None  # Rebuild buildings previously cooked through the foliage component.
    changes = None
    try:
        deletion_plan(previous, current, audit.get('records', []), allow_empty=bool(dressing))
    except ValueError as exc:
        if dressing and 'cells' not in dressing:
            return None
        supported_research = ((audit.get('ground_style') or {}).get('style') == 'experimental-greece-gravel'
                              and (audit.get('horizon') or {}).get('experimental_mapping') == '96 m repeating planar Greek gravel'
                              and (current.get('far_away') or {}).get('preset') == 'elatia_360')
        if audit.get('experimental_notice') and not supported_research:
            raise ValueError('This experimental stage requires its original build helper for changes beyond deletion-only edits. Your draft is safe.') from exc
        if audit.get('test_window') or audit.get('terrain_faces'):
            return None
        if ((audit.get('ground_style') or {}).get('style') not in ('wales-fresh-v2', 'greece-gravel-v1', CONTINUOUS_STYLE)
                and not supported_research):
            return None
        try:
            changes = edit_plan(previous, current, audit.get('records', []))
        except (ValueError, KeyError):
            return None
    if _requires_ground_contact_cook(audit, current, changes[1] if changes is not None else ()):
        return None
    if changes and changes[1] and (audit.get('ground_style') or {}).get('terrain_folds'):
        # Added anchors need the corrected wall heights in the Forward mesh.
        return None
    if changes and not audit.get('experimental_notice'):
        from camber_scenery import ground_cover
        forest = (current.get('far_away') or {}).get('preset') == 'forest_360'
        if any(ground_cover(p['asset'], forest=forest) for p in changes[1]):
            # Final root contact requires the whole visible terrain, including the dune rim.
            return None
    if audit.get('course_markings') and previous['added'] != current['added']:
        from course_markings import plan as plan_markings
        if plan_markings(track(current['stage']), audit['timing_gates_m'], current['added']) != audit['course_markings']:
            return None
    mods = validate_root(game().paks / '~mods')
    if Path(row['destination']).resolve() != mods.resolve() or row.get('build') != game().build:
        raise ValueError('The installed stage belongs to a different game or destination.')
    owner = read(row['owner'])
    if Path(owner['destination']).resolve() != mods.resolve():
        raise ValueError('The installed ownership receipt belongs to a different game.')
    private_stems = {stem for stem, role in audit['container_roles'].items() if role in ('world', 'paint')}
    expected_private = {stem + ext for stem in private_stems for ext in ('.pak', '.utoc', '.ucas')}
    if set(row.get('files', {})) != expected_private:
        raise ValueError('The installed stage files no longer match its source audit.')
    for name, entry in row.get('files', {}).items():
        if Path(name).name != name or owner['files'].get(name) != entry.get('sha256'):
            raise ValueError('Installed source ownership changed.')
        if not preview:
            require(mods / name, entry)
    receipt = read(prior / 'installation.json')
    plan = read(prior / 'install-plan.json')
    if receipt.get('state') != 'installed' or receipt.get('stage') != current['stage'] or receipt.get('plan_id') != plan.get('plan_id'):
        raise ValueError('The frozen source is not the current verified installation.')
    if changes is not None or preview:
        with (prior/'audit.json').open('rb') as handle:
            audit_hash = hashlib.file_digest(handle, 'sha256').hexdigest()
        if (audit_hash != plan.get('audit_sha256')
                or fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16] != plan.get('plan_id')
                or fingerprint(previous) != plan.get('painting_revision')
                or audit.get('project_sha256') != plan.get('painting_revision')):
            raise ValueError('The frozen source project or audit changed.')
    layout = None
    if dressing and (changes is not None or preview):
        if 'cells' not in dressing:
            return None
        from dressing_layout import installed_layout
        progress('Checking the edits against installed spectators, tape and replay views.')
        layout = installed_layout(prior, audit, changes[1] if changes else [])
        if layout is None:
            progress('The edits need a fresh dressing and camera plan. Rebuilding scenery.')
            return None
    return dict(prior=prior, audit=audit, plan=plan, changes=changes, layout=layout)


def try_build(current, directory, progress=lambda _: None):
    """The installer repeats parent identity checks at prepare and apply."""
    from build_modes import next_stem
    parent = select_parent(current, progress)
    if parent is None:
        return None
    prior, changes = parent['prior'], parent['changes']
    if changes is not None:
        if parent['layout'] is not None:
            progress('Reusing the installed dressing, cameras and road.')
        return build_edit_revision(prior, parent['audit'], parent['plan'], current, directory,
                                   next_stem(current['stage']), changes, progress)
    return build_deletion_revision(prior, current, directory, next_stem(current['stage']), progress)
