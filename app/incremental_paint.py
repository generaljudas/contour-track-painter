"""Primitives for safe deletion-only edits to existing native HISM cells.

This module does not build, install, or select an archive provider. Callers must
verify the current ownership, source archive and selected revision first. An
installed sparse overlay additionally requires managed retention of its base.
"""
from copy import deepcopy
import hashlib
import json
import shutil
import struct
import time
from pathlib import Path

import numpy as np


def deletion_plan(previous, current, records):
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
    if not removed:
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
    export = pk.exports[1]
    body = pk.export_bytes(export)
    hit = find_instances(body)
    if not hit:
        raise ValueError('Native instance array was not found.')
    off, count = hit
    dependencies = groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, 1)
    imported = {import_path(pk, ref) for group in dependencies for ref in group if ref < 0}
    if record.get('mesh') not in imported:
        raise ValueError('Native mesh dependency does not match the frozen audit.')
    matrices = np.frombuffer(body, '<f8', count * 16, off).reshape(count, 4, 4)
    ids = record.get('placement_ids')
    if not isinstance(ids, list) or len(ids) != len(set(ids)):
        raise ValueError('Native cell IDs are malformed.')
    updated, retained = _hide_slots(matrices, ids, removed, record.get('hidden_slots', 0))
    changed_body = bytearray(body)
    changed_body[off:off + 128 * count] = updated.tobytes()
    result = bytearray(raw)
    result[export.data_offset:export.data_offset + len(body)] = changed_body
    result = bytes(result)
    check = Package(result)
    if check.name != pk.name or check.imported_package_names() != pk.imported_package_names():
        raise ValueError('Native package identity or dependencies changed.')
    if any(pk.export_bytes(item) != check.export_bytes(check.exports[i]) for i, item in enumerate(pk.exports) if i != 1):
        raise ValueError('A non-scenery export changed.')
    if check.export_bytes(check.exports[1]) != bytes(changed_body):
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
    plan = deletion_plan(previous, current, audit.get('records', []))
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
    return result


def try_build(current, directory, progress=lambda _: None):
    """Use the currently registered installation only; None means full build.

    The managed installer repeats parent identity checks at prepare/apply, so a
    concurrent installation cannot silently make this build overwrite new work.
    """
    from build_modes import next_stem
    from deployment import validate_root
    from project import game, track
    from stage_management import read, registry, require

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
    try:
        deletion_plan(previous, current, audit.get('records', []))
    except ValueError as exc:
        supported_research = ((audit.get('ground_style') or {}).get('style') == 'experimental-greece-gravel'
                              and (audit.get('horizon') or {}).get('experimental_mapping') == '96 m repeating planar Greek gravel'
                              and (current.get('far_away') or {}).get('preset') == 'elatia_360')
        if audit.get('experimental_notice') and not supported_research:
            raise ValueError('This experimental stage requires its original build helper for changes beyond deletion-only edits. Your draft is safe.') from exc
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
        require(mods / name, entry)
    receipt = read(prior / 'installation.json')
    plan = read(prior / 'install-plan.json')
    if receipt.get('state') != 'installed' or receipt.get('stage') != current['stage'] or receipt.get('plan_id') != plan.get('plan_id'):
        raise ValueError('The frozen source is not the current verified installation.')
    return build_deletion_revision(prior, current, directory, next_stem(current['stage']), progress)
