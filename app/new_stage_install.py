"""Reviewed multi-container installation for independent LiDAR alpha stages.

Plans are local and read-only with respect to the game.  A plan can retain an
identical cached terrain container and replace only painting/menu containers.
The managed swap keeps unrelated stages and a checked rollback copy.
"""
import hashlib
import math
import os
import stage_management as management
import re
import shutil
from pathlib import Path

from project import game, read
from painter import DATA, packed, write_atomic
from scene import fingerprint
from deployment import RECEIPT, closed, digest, validate_root
from menu_swap import require_file, switch

EXTENSIONS = ('.pak', '.utoc', '.ucas')


def _identity(stage):
    if not isinstance(stage, str) or not re.fullmatch(r'lidar-[0-9a-f]{12}', stage):
        raise ValueError('Unexpected imported stage identifier.')
    return stage[6:]


def _stem_role(stage, stem, role):
    identity = _identity(stage)
    patterns = {
        'world': r'pakchunk99-ContourLidarWorld(?:ContourLidar)?'+identity+r'[0-9a-f]{8}_9_P',
        'paint': r'pakchunk99-ContourPaintLidar'+identity+r'_(\d+)_P',
        'menu': r'pakchunk99-ContourMenuLidar'+identity+r'_(\d+)_P',
    }
    match = re.fullmatch(patterns.get(role, r'(?!)'), stem)
    if match and role == 'menu' and getattr(game(), 'contour_launcher', False) is True:
        if 1 <= int(match[1]) <= 8:
            return
        raise ValueError('The stage menu must load before ACR Launcher.')
    if not match or role != 'world' and not 80 <= int(match[1]) <= 2147483647:
        raise ValueError('Unexpected imported stage container: '+stem)


def _complete(names):
    names = set(names)
    for name in names:
        if Path(name).name != name or Path(name).suffix not in EXTENSIONS:
            raise ValueError('Unexpected container file name.')
        if {Path(name).stem+ext for ext in EXTENSIONS} - names:
            raise ValueError('An imported stage container trio is incomplete.')


def _container(path):
    from stagegen.extract.iostore import Container
    return Container(str(path))


def _menu_paths():
    from new_stage_menu import TABLE_PATHS
    return set(TABLE_PATHS)


def _verify_provider(g, mods, provider, owner):
    mode = provider.get('source_mode', 'managed_menu')
    if mode == 'loading_table':
        from loading_screens import table_source
        if table_source(g, mods)[2] != provider:
            raise ValueError('The loading-screen table changed. Build again before installing.')
        return
    if mode == 'stock':
        raw = g.read(provider['path'])
    elif mode == 'managed_menu':
        name = provider['source']
        if Path(name).name != name or name not in owner['files']:
            raise ValueError('Menu source is outside managed ownership.')
        raw = _container(mods/name).read(provider['path'])
    elif mode == 'external_contour_menu':
        name = provider['source']
        if not re.fullmatch(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P\.utoc',name) or name in owner['files']:
            raise ValueError('External menu source changed ownership.')
        archive = _container(mods/name)
        from new_stage_menu import menu_inventory
        if not menu_inventory(archive.files, _menu_paths()):
            raise ValueError('External Contour menu no longer contains only registration tables.')
        raw = archive.read(provider['path'])
    else:
        raise ValueError('A staged menu input cannot be installed; build from the current active menu.')
    if hashlib.sha256(raw).hexdigest() != provider['prior_sha256']:
        raise ValueError('The active menu changed. Build again before installing.')


def _external_menu_files(mods, providers, owner):
    from new_stage_menu import menu_inventory
    from loading_screens import LEGACY_OVERLAY, TABLE, legacy_inventory
    records = {}
    candidates = list(mods.glob('pakchunk99-ContourMenuLidar*_P.utoc'))
    if any(provider['path'] == TABLE for provider in providers):
        candidates.extend(mods.glob('pakchunk99-ContourLoadingScreens*_P.utoc'))
    for candidate in candidates:
        if candidate.name in owner['files']:
            continue
        if re.fullmatch(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P\.utoc', candidate.name):
            valid = menu_inventory(_container(candidate).files, _menu_paths())
        elif re.fullmatch(LEGACY_OVERLAY, candidate.name):
            valid = legacy_inventory(_container(candidate).files)
        else:
            continue
        if not valid:
            raise ValueError('External Contour menu contains unexpected packages: '+candidate.name)
        stem = candidate.stem
        for ext in EXTENSIONS:
            name = stem+ext
            file = mods/name
            if file.is_symlink() or not file.is_file():
                raise ValueError('External Contour menu trio changed: '+name)
            records[name] = {'bytes':file.stat().st_size,'sha256':digest(file)}
    _complete(records)
    return records


def daily_client():
    # Never run a command supplied by a mod, app.json or a saved plan.
    # Only the standard, non-elevated per-user install can opt in.
    if os.name != 'nt' or not all(os.environ.get(k) for k in ('LOCALAPPDATA', 'APPDATA')):
        return None
    import ctypes
    if ctypes.windll.shell32.IsUserAnAdmin():
        return None
    try:
        exe = Path(os.environ['LOCALAPPDATA'])/'Programs/ACR Daily/ACR-Daily.exe'
        info = read(Path(os.environ['APPDATA'])/'ACR Daily/app.json')
        if (not isinstance(info, dict) or info.get('rebuildLists') != '--rebuild-lists'
                or not exe.is_absolute() or Path(info['exe']) != exe or exe.resolve(strict=True) != exe):
            return None
        return dict(exe=str(exe), sha256=digest(management.regular(exe)))
    except (KeyError, OSError, TypeError, ValueError, RuntimeError):
        return None


def _merged_files(mods):
    from new_stage_menu import MERGED_LISTS, merged_list
    records = {}
    for name in MERGED_LISTS:
        toc = mods/name
        if not any(os.path.lexists(toc.with_suffix(ext)) for ext in EXTENSIONS):
            continue
        files = [management.regular(toc.with_suffix(ext)) for ext in EXTENSIONS]
        merged_list(toc, _container(toc))
        for file in files:
            records[file.name] = dict(bytes=file.stat().st_size, sha256=digest(file))
    return records


def _audit(source, audit):
    _identity(audit['stage'])
    if not audit.get('new_stage'):
        raise ValueError('Expected an independent imported stage build.')
    roles = audit['container_roles']
    if list(roles.values()).count('world') != 1 or list(roles.values()).count('paint') != 1 or list(roles.values()).count('menu') > 1:
        raise ValueError('Expected terrain, painting and optional menu containers.')
    for stem, role in roles.items():
        _stem_role(audit['stage'], stem, role)
    expected = {stem+ext for stem in roles for ext in EXTENSIONS}
    if set(audit['files']) != expected:
        raise ValueError('Built container inventory changed.')
    _complete(expected)
    records, chunks = {}, {}
    for name in sorted(expected):
        file = source/name
        if file.is_symlink() or not file.is_file():
            raise ValueError('Missing built stage file: '+name)
        sha = digest(file)
        if sha != audit['file_hashes'][name]:
            raise ValueError('Built file changed: '+name)
        records[name] = {'bytes':file.stat().st_size, 'sha256':sha}
    for stem, role in roles.items():
        archive = _container(source/(stem+'.utoc'))
        expected_chunks = audit['container_chunks'][stem]
        if set(archive.files) != set(expected_chunks):
            raise ValueError('Built package inventory changed: '+stem)
        for path in archive.files:
            if hashlib.sha256(archive.read(path)).hexdigest() != expected_chunks[path]:
                raise ValueError('Built package changed: '+path)
        chunks[stem] = expected_chunks
        if role == 'menu':
            from new_stage_menu import menu_inventory
            if not menu_inventory(expected_chunks, _menu_paths()):
                raise ValueError('The menu container must contain only registration and loading tables.')
    return records, chunks


def _owned_stage_file(stage, name):
    identity = _identity(stage)
    stem = Path(name).stem
    return bool(re.fullmatch(r'pakchunk99-ContourPaintLidar'+identity+r'_\d+_P', stem)
                or re.fullmatch(r'pakchunk99-ContourLidarWorld(?:ContourLidar)?'+identity+r'[0-9a-f]{8}_9_P', stem)
                or re.fullmatch(r'pakchunk99-ContourMenuLidar'+identity+r'_\d+_P', stem))


def _incremental_parent(audit, owner, mods, metadata, workspace=None, *, snapshot=None):
    """Require a cloned paint revision to still be based on the installed parent.

    The normal complete-build path has no parent fields.  A partial set of
    fields is invalid: it must not accidentally turn a stale clone into a
    regular painting replacement.
    """
    keys = ('incremental_parent_source', 'incremental_parent_plan_id',
            'incremental_parent_revision')
    if not any(k in audit for k in keys):
        return
    if any(not isinstance(audit.get(k), str) or not audit[k] for k in keys):
        raise ValueError('The incremental parent is incomplete. Build again.')
    parent = Path(audit[keys[0]]).resolve(strict=True)
    if parent.parent != ((workspace or DATA)/'builds').resolve():
        raise ValueError('The incremental parent is outside this workspace.')
    row = metadata.get('registration')
    if (not isinstance(row, dict) or row.get('state') != 'installed'
            or row.get('stage') != audit['stage'] or row.get('source') != str(parent)):
        raise ValueError('The installed stage changed since the incremental build.')
    plan = read(parent/'install-plan.json')
    receipt = read(parent/'installation.json')
    identity = audit[keys[1]]
    if (plan.get('plan_id') != identity or receipt.get('plan_id') != identity
            or receipt.get('state') != 'installed'
            or fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16] != identity
            or plan.get('stage') != audit['stage']
            or plan.get('painting_revision') != audit[keys[2]]
            or Path(plan.get('source', '')).resolve() != parent
            or Path(plan.get('destination', '')).resolve() != mods.resolve()):
        raise ValueError('The incremental parent installation changed. Build again.')
    parent_audit_file = parent/'audit.json'
    if digest(parent_audit_file) != plan.get('audit_sha256'):
        raise ValueError('The incremental parent audit changed. Build again.')
    before = read(parent_audit_file)
    changes = None
    if audit.get('incremental_edit'):
        from incremental_paint import edit_plan
        previous = read(parent/'project.trackpaint.json')
        if (snapshot is None or fingerprint(snapshot) != audit['project_sha256']
                or fingerprint(previous) != audit['incremental_parent_revision']):
            raise ValueError('An incremental painting snapshot changed.')
        changes = edit_plan(previous, snapshot, before['records'])
    _incremental_ground_unchanged(before, audit, changes=changes, snapshot=snapshot)
    prior = plan.get('actions', {}).get('install', {}) | plan.get('retain', {})
    expected = {name:record for name,record in prior.items()
                if management.private_file(audit['stage'], name)}
    actual = {name:sha for name,sha in owner.get('files', {}).items()
              if management.private_file(audit['stage'], name)}
    if (not expected or row.get('files') != expected
            or actual != {name:record['sha256'] for name,record in expected.items()}):
        raise ValueError('The incremental parent stage files changed. Build again.')
    for name, record in expected.items():
        require_file(mods/name, record)


def _incremental_ground_unchanged(before, after, *, changes=None, snapshot=None):
    """Compare reusable world and scenery against the frozen parent."""
    fields = ('stage', 'level', 'revision', 'ground_style', 'horizon',
              'road_appearance', 'terrain_faces', 'test_window', 'stage_dressing',
              'timing_gates_m', 'sector_stations_m', 'native_world', 'course_markings', 'course_cells')
    if any(before.get(k) != after.get(k) for k in fields):
        raise ValueError('An incremental build changed road or ground settings.')
    def role(audit, name):
        found = [k for k, value in audit.get('container_roles', {}).items() if value == name]
        if len(found) != 1:
            raise ValueError('An incremental build has unexpected container roles.')
        return found[0]
    old_world, new_world = role(before, 'world'), role(after, 'world')
    old_paint, new_paint = role(before, 'paint'), role(after, 'paint')
    if (old_world != new_world or before['container_chunks'][old_world] != after['container_chunks'][new_world]
            or any(before['file_hashes'].get(old_world + x) != after['file_hashes'].get(new_world + x) for x in EXTENSIONS)):
        raise ValueError('An incremental build changed the road or world archive.')
    old_records = {r['copy_id']:r for r in before.get('records', [])}
    new_records = {r['copy_id']:r for r in after.get('records', [])}
    if (len(old_records) != len(before.get('records', []))
            or len(new_records) != len(after.get('records', []))
            or not old_records.keys() <= new_records.keys()
            or (changes is None and old_records.keys() != new_records.keys())):
        raise ValueError('An incremental build changed the native cell inventory.')
    main = 'acr/Content/Levels/'+before['level']+'.umap'
    cell_root = main[:-5]+'/_Generated_/'
    changed = set()
    retired, edits = changes if changes is not None else ({}, [])
    for cell, prior in old_records.items():
        current = new_records[cell]
        old_ids, new_ids = prior.get('placement_ids'), current.get('placement_ids')
        if not isinstance(old_ids, list) or not isinstance(new_ids, list):
            raise ValueError('An incremental build has malformed native IDs.')
        remaining = set(new_ids)
        if (len(remaining) != len(new_ids) or not remaining <= set(old_ids)
                or new_ids != [i for i in old_ids if i in remaining]
                or any(prior.get(k) != current.get(k) for k in set(prior)|set(current)
                       if k not in ('placement_ids', 'instances', 'hidden_slots'))
                or current.get('instances') != len(new_ids)
                or current.get('hidden_slots') != prior.get('hidden_slots', 0)+len(old_ids)-len(new_ids)):
            raise ValueError('An incremental build changed a retained native cell.')
        if old_ids != new_ids:
            changed.add(cell_root+cell+'.umap')
        if changes is not None and new_ids != [i for i in old_ids if i not in retired.get(cell, ())]:
            raise ValueError('An incremental build changed unexpected native slots.')
    added = new_records.keys() - old_records.keys()
    actual = {}
    for cell in added:
        record = new_records[cell]
        ids = record['placement_ids']
        if not ids or len(ids) != record['instances']:
            raise ValueError('An incremental native cell has invalid placement counts.')
        for pid in ids:
            if pid in actual:
                raise ValueError('An incremental native cell duplicated a placement.')
            actual[pid] = record['mesh']
    if actual != {p['id']:p['asset'] for p in edits}:
        raise ValueError('The new native slots differ from the painting edits.')
    if added:
        changed.add(main)
    old_chunks, new_chunks = before['container_chunks'][old_paint], after['container_chunks'][new_paint]
    if not changed:
        # An explicit repeat of a dressed draft can change the archive name
        # without touching any packages. Bind that exception to both revisions.
        revision = after.get('incremental_parent_revision')
        if (changes is not None or not before.get('stage_dressing') or snapshot is None
                or revision != before.get('project_sha256') or revision != after.get('project_sha256')
                or revision != fingerprint(snapshot) or before.get('records') != after.get('records')
                or (after.get('incremental_deletion') or {}).get('removed_ids') != 0):
            raise ValueError('An incremental build has no verified painting changes.')
    if (new_chunks.keys() != old_chunks.keys() | {cell_root+cell+'.umap' for cell in added}
            or {p for p in old_chunks if old_chunks[p] != new_chunks[p]} != changed):
        raise ValueError('An incremental build changed unexpected painting packages.')


def prepare(folder):
    source = Path(folder).resolve(strict=True)
    if source.parent != (DATA/'builds').resolve():
        raise ValueError('Choose a completed Contour build folder.')
    audit = read(source/'audit.json')
    snapshot = read(source/'project.trackpaint.json')
    records, chunks = _audit(source, audit)
    g = game()
    mods = management.stage_directory(g, validate_root(g.paks/'~mods'))
    if audit['game_build'] != g.build or snapshot['stage'] != audit['stage']:
        raise ValueError('The game or imported stage changed.')
    owner_exists = RECEIPT.exists()
    owner = read(RECEIPT) if owner_exists else {'destination':str(mods), 'files':{}, 'created_directory':not mods.exists()}
    if Path(owner['destination']) != mods:
        raise ValueError('Installed ownership directory differs.')
    # Reject a stale clone before copying a potentially large rollback archive.
    if any(k in audit for k in ('incremental_parent_source', 'incremental_parent_plan_id', 'incremental_parent_revision')):
        with management.management_lock():
            _incremental_parent(audit, owner, mods, _metadata({'stage':audit['stage']}), snapshot=snapshot)
    for provider in audit.get('providers', []):
        _verify_provider(g, mods, provider, owner)
    external_menu = _external_menu_files(mods, audit.get('providers', []), owner)
    merged = _merged_files(mods)
    if merged.keys() & owner['files'].keys():
        raise ValueError('A combined stage list cannot belong to Contour.')

    owned = {}
    for name, sha in owner['files'].items():
        if Path(name).name != name or not (mods/name).is_file() or (mods/name).is_symlink():
            raise ValueError('Managed ownership contains a missing or unexpected file.')
        owned[name] = {'bytes':(mods/name).stat().st_size, 'sha256':sha}

    # A repeated paint build may include a byte-identical registration.  Leave
    # its existing provider installed instead of copying another menu trio.
    skip_menu = set()
    providers = {p['path']:p for p in audit.get('providers', [])}
    menu_stems = [stem for stem, role in audit['container_roles'].items() if role == 'menu']
    if menu_stems:
        menu = chunks[menu_stems[0]]
        if set(providers) == set(menu) and all(menu[path] == providers[path]['prior_sha256'] for path in menu):
            skip_menu = {menu_stems[0]+ext for ext in EXTENSIONS}
    records = {name:rec for name,rec in records.items() if name not in skip_menu}
    incoming, unchanged = {}, {}
    for name, rec in records.items():
        if (mods/name).exists():
            if owned.get(name) != rec:
                raise ValueError('An installed container name is already in use; build a new revision.')
            require_file(mods/name, rec)
            unchanged[name] = rec
        else:
            incoming[name] = rec
    if not incoming:
        raise ValueError('This imported stage build is already installed.')

    # Quick Drive descriptors can still reference older table-only menu trios.
    # Keep those providers installed while the newest menu takes precedence in ACR.
    outgoing = {name:rec for name,rec in owned.items()
                if _owned_stage_file(audit['stage'], name) and name not in unchanged
                and not name.startswith('pakchunk99-ContourMenuLidar')}
    retired = {}
    if audit.get('compact_menu'):
        # A table merger can accumulate a stale Wales membership from an
        # earlier input. Retire the verified, superseded menus in this workspace.
        if len(menu_stems) != 1 or skip_menu:
            raise ValueError('Changing a stage category requires a replacement menu.')
        menu_snapshot = management._menu_snapshot(mods)
        for name, record in management._superseded_menus(mods, menu_snapshot).items():
            if name in owned:
                if owned[name] != record:
                    raise ValueError('A prior Contour menu changed since installation.')
                retired[name] = record
        _complete(retired)
        outgoing.update(retired)
    _complete(outgoing)
    from build_modes import version
    new_paint = next(stem for stem,role in audit['container_roles'].items() if role == 'paint')
    for name in outgoing:
        if name.endswith('.utoc') and name.startswith('pakchunk99-ContourPaintLidar'+_identity(audit['stage'])+'_'):
            if version(audit['stage'], new_paint) <= version(audit['stage'], Path(name).stem):
                raise ValueError('Build a newer painting revision before replacing this stage.')
    retain = {name:rec for name,rec in owned.items() if name not in outgoing}
    targets = set().union(*(paths for stem,paths in chunks.items() if stem+'.utoc' not in skip_menu))
    if merged and menu_stems and not skip_menu:
        from new_stage_menu import menu_priority
        if not menu_priority(mods) <= int(menu_stems[0].rsplit('_', 2)[1]) < 998:
            raise ValueError('Build the stage again to keep its menu below the combined stage list.')
    for candidate in mods.glob('*.utoc'):
        if candidate.name in merged:
            if any(set(chunks[stem]).intersection(_container(candidate).files)
                   for stem, role in audit['container_roles'].items() if role != 'menu'):
                raise ValueError('A stage package conflicts with a combined list.')
            continue
        if candidate.name not in owned and candidate.name not in external_menu and targets.intersection(_container(candidate).files):
            raise ValueError('An unmanaged overlay conflicts with this stage: '+candidate.name)

    # Recovery is prepared locally before any game write or approval request.
    backup = source/'backup'
    if outgoing:
        backup.mkdir(exist_ok=True)
        for name,rec in outgoing.items():
            require_file(mods/name, rec)
            if not (backup/name).exists():
                shutil.copy2(mods/name, backup/name)
            require_file(backup/name, rec)
    plan = {
        'kind':'contour-lidar-stage/1', 'build':g.build, 'stage':audit['stage'],
        'level':audit['level'], 'title':audit.get('title'), 'reverse':audit.get('reverse', False), 'destination':str(mods), 'physical_destination':str(mods.resolve()),
        'source':str(source), 'backup':str(backup), 'actions':{'remove':outgoing,'install':incoming},
        'retain':retain, 'project_revision':audit['revision'],
        'painting_revision':audit.get('project_sha256',fingerprint(snapshot)),
        'painted_placements':len(snapshot['added']),
        'menu_tables_changed':0 if skip_menu else audit.get('menu_tables_changed',0),
        'menu_row_audit':audit.get('menu_row_audit',[]),
        'representation':audit.get('representation','native-hism'),
        'packages':sorted(targets), 'providers':audit.get('providers',[]),
        'audit_sha256':digest(source/'audit.json'), 'owner_existed':owner_exists,
        'container_roles':audit['container_roles'], 'external_menu_files':external_menu,
        'retained_verification':'Managed ownership receipt and sizes; incoming, outgoing, reused terrain and rollback use SHA-256.'
    }
    if merged:
        plan['merged_menu_files'] = merged
        from new_stage_menu import DAILY_LIST
        if DAILY_LIST in merged and menu_stems and not skip_menu:
            plan['daily_refresh'] = daily_client() or {}
    gates = audit.get('timing_gates_m')
    if audit.get('omitted_placement_ids'):
        plan['omitted_placements'] = len(audit['omitted_placement_ids'])
    if audit.get('loading_photo'):
        plan['loading_photo'] = audit['loading_photo']
    if (isinstance(gates, list) and len(gates) == 4
            and all(type(gate) in (int, float) and math.isfinite(gate) for gate in gates)
            and all(start < end for start, end in zip(gates, gates[1:]))):
        plan['length_km'] = (gates[-1] - gates[0]) / 1000
    with management.management_lock():
        plan['previous_metadata'] = _metadata(plan)
        from stage_version import check_replacement, describe, verify_recovery
        verify_recovery(source, audit)
        replacing_banks = check_replacement(audit, plan['previous_metadata']['registration'])
        if replacing_banks:
            plan['replaced_camber_count'] = replacing_banks
        plan['stage_version'] = describe(audit)
        from stage_protection import review
        protected = review(audit)
        if protected:
            plan['protected_parent'] = protected
        plan['snapshot_sha256'] = digest(source/'project.trackpaint.json')
        if 'draft_revision' in audit.get('camber', {}):
            if (fingerprint(snapshot) != audit['camber']['draft_revision']
                    or snapshot.get('draft_camber') != audit['camber']['edits']):
                raise ValueError('The banked build differs from the saved draft.')
            plan['camber_edits'] = audit['camber']['edits']
        elif 'camber' in audit:
            from camber import Installed
            parent = Installed(audit['stage'])
            if (audit['camber']['parent'] != parent.token or outgoing != parent.files or len(incoming) != 6
                    or set(audit['container_roles'].values()) != {'world', 'paint'}):
                raise ValueError('The installed road changed or the camber update would affect other files.')
            plan['camber_edits'] = audit['camber']['edits']
        if retired:
            plan['catalog_rebindings'] = _catalog_rebindings(
                plan, source, retired, menu_stems[0]+'.utoc')
        _incremental_parent(audit, owner, mods, plan['previous_metadata'], snapshot=snapshot)
    plan = {'plan_id':fingerprint(plan)[:16], **plan}
    write_atomic(source/'install-plan.json', packed(plan))
    return plan


def _approved(file, approval):
    file = Path(file).resolve(strict=True)
    plan = read(file)
    if plan.get('kind') != 'contour-lidar-stage/1' or approval != plan.get('plan_id') or fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16] != approval:
        raise ValueError('Approve the exact imported stage installation plan.')
    source = Path(plan['source']).resolve(strict=True)
    if file.parent != source or source.parent != (DATA/'builds').resolve() or Path(plan['backup']) != source/'backup':
        raise ValueError('Unexpected imported stage install scope.')
    if digest(source/'audit.json') != plan['audit_sha256']:
        raise ValueError('Build audit changed since approval.')
    audit = read(source/'audit.json')
    if audit['stage'] != plan['stage'] or audit['level'] != plan['level']:
        raise ValueError('Imported stage plan does not match the build.')
    _rebinding_scope(plan)
    _identity(plan['stage'])
    _complete(plan['actions']['install'])
    _complete(plan['actions']['remove'])
    for name in plan['actions']['install']:
        stem = Path(name).stem
        _stem_role(plan['stage'], stem, plan['container_roles'].get(stem))
    g = game()
    mods = management.stage_directory(g, validate_root(g.paks/'~mods'))
    if g.build != plan['build'] or mods != Path(plan['destination']) or str(mods.resolve()) != plan['physical_destination']:
        raise ValueError('Game installation changed since approval.')
    return plan,source,g,mods


def apply(file, approval, *, replace_content=None):
    with management.management_lock():
        closed()
        plan,source,g,mods = _approved(file, approval)
        if 'previous_metadata' in plan and _metadata(plan) != plan['previous_metadata']:
            raise ValueError('The stage listing changed. Prepare a new installation plan.')
        management._check_metadata(_rebinding_scope(plan))
        return _apply_locked(plan, source, g, mods, approval, replace_content)


def _apply_locked(plan, source, g, mods, approval, replace_content=None):
    owner = read(RECEIPT) if RECEIPT.exists() else {'destination':str(mods),'files':{},'created_directory':not mods.exists()}
    audit = read(source/'audit.json')
    from stage_version import check_replacement, describe, verify_recovery
    verify_recovery(source, audit)
    if (plan.get('stage_version') != describe(audit)
            or plan.get('snapshot_sha256') != digest(source/'project.trackpaint.json')):
        raise ValueError('Missing or changed stage version. Prepare a fresh installation plan.')
    check_replacement(audit, _metadata(plan)['registration'])
    from stage_protection import check_apply
    check_apply(plan, audit, replace_content)
    if any(k in audit for k in ('incremental_parent_source', 'incremental_parent_plan_id', 'incremental_parent_revision')):
        _incremental_parent(audit, owner, mods, _metadata(plan), snapshot=read(source/'project.trackpaint.json'))
    outgoing, incoming = plan['actions']['remove'], plan['actions']['install']
    expected_owner = {n:r['sha256'] for n,r in (outgoing|plan['retain']).items()}
    if owner.get('files') != expected_owner or Path(owner['destination']) != mods:
        raise ValueError('Managed installation changed. Prepare a new plan.')
    for provider in plan['providers']:
        _verify_provider(g, mods, provider, owner)
    if _external_menu_files(mods, plan['providers'], owner) != plan.get('external_menu_files',{}):
        raise ValueError('An external menu changed since approval. Prepare a new plan.')
    merged = _merged_files(mods)
    if merged != plan.get('merged_menu_files', {}):
        raise ValueError('The combined stage list changed after review. Build again before installing.')
    for name,rec in incoming.items():
        require_file(source/name,rec)
    for candidate in mods.glob('*.utoc'):
        if candidate.name in merged:
            continue
        if candidate.name not in expected_owner and candidate.name not in plan.get('external_menu_files',{}) and set(_container(candidate).files).intersection(plan['packages']):
            raise ValueError('An unmanaged overlay now conflicts with the approved stage.')
    created_owner = not RECEIPT.exists()
    if created_owner:
        RECEIPT.parent.mkdir(parents=True,exist_ok=True)
        with RECEIPT.open('xb') as handle:
            handle.write(packed(owner))
    try:
        if getattr(g, 'contour_launcher', False) is True:
            mods.parent.mkdir(exist_ok=True)
            if management.stage_directory(g) != mods:
                raise ValueError('Stage folder changed after review.')
        mods.mkdir(exist_ok=True)
        switch(mods,outgoing,incoming,Path(plan['backup']),source,RECEIPT,False,plan['retain'],fast_retained=True)
    except BaseException:
        if created_owner and RECEIPT.exists() and read(RECEIPT).get('files') == {}:
            RECEIPT.unlink()
        raise
    for name,rec in incoming.items():
        require_file(mods/name,rec)
    receipt = {'plan_id':approval,'destination':str(mods),'files':incoming,
               'stage_version':plan['stage_version'],
               'stage_files':{n:r for n,r in (incoming|plan['retain']).items() if _owned_stage_file(plan['stage'],n)},
               'source':str(source),'stage':plan['stage'],'level':plan['level'],'state':'installed'}
    write_atomic(source/'installation.json',packed(receipt))
    management._write_metadata(_rebinding_scope(plan), 'new')
    if plan.get('title'):
        _quick_drive_descriptor(plan, mods, source)
    if plan.get('build') == '26756580':
        try:
            management.register_installation_locked(plan, source)
        except (OSError, ValueError, KeyError) as error:
            # The native install already succeeded; retain an explicit, retryable
            # metadata error rather than reporting the track itself as failed.
            receipt['stage_management_error'] = str(error)
            write_atomic(source/'installation.json', packed(receipt))
        else:
            # The install has committed. Cleanup must never invite a second install.
            try:
                from build_retention import retire
                receipt['cleanup'] = retire(plan, source)
            except Exception as error:
                receipt['cleanup_error'] = str(error) or type(error).__name__
    return receipt


def _catalog_path(stage):
    local = os.environ.get('LOCALAPPDATA')
    if local:
        return Path(local)/'CreatorRallyQuickDrive'/'catalogs'/('contour-'+stage+'.json')


def _catalog_rebindings(plan, source, retired, provider):
    from stagegen.build.tables import T_TRACKS, T_VARIANTS, Table
    from stagegen.extract.zen import Package
    archive = _container(source/provider)
    tracks = Table(Package(archive.read(T_TRACKS)))
    variants = Table(Package(archive.read(T_VARIANTS)))
    worlds = {key: tracks.handles(row, 'Levels') for key,row in tracks.rows}
    variant_worlds = {key: [world for track in variants.handles(row, 'Tracks') for world in worlds.get(track, ())]
                      for key,row in variants.rows}
    changes = management._catalog_changes(plan['build'], plan['level'], retired,
        provider, plan['actions']['install'][provider]['sha256'], variant_worlds, remove=False)
    # The normal install path updates this stage's own descriptor separately.
    return [change for change in changes if Path(change['path']) != _catalog_path(plan['stage'])]


def _rebinding_scope(plan):
    changes = plan.get('catalog_rebindings', [])
    if changes:
        current = _catalog_path(plan['stage'])
        if current is None:
            raise ValueError('The Quick Drive catalog location changed.')
        root = current.parent.resolve()
        paths = [Path(change['path']) for change in changes]
        if (len(paths) != len(set(paths)) or any(
                path != path.resolve() or path.parent != root or path.suffix != '.json' or path == current
                for path in paths)):
            raise ValueError('Unexpected Quick Drive catalog update scope.')
    return changes


def _metadata(plan):
    path = _catalog_path(plan['stage'])
    return dict(registration=management.registry()['stages'].get(plan['stage']),
                catalog=read(path) if path and path.is_file() else None)


def _descriptor(plan):
    if not plan.get('title'):
        return None
    records = plan['actions']['install'] | plan['retain']
    menu = [name for name in records if name.endswith('.utoc')
            and plan['container_roles'].get(Path(name).stem) == 'menu']
    if len(menu) != 1:
        return None
    provider = menu[0]
    stage = dict(id=plan['level']+'FullForward', world=plan['level'],
                 name=plan['title']+(' (Reverse)' if plan.get('reverse') else ' (Forward)'), region='Local stages')
    if 'length_km' in plan:
        stage['length_km'] = plan['length_km']
    return dict(schema=1, build=plan['build'], provider=provider,
                sha256=records[provider]['sha256'], stages=[stage])


def _quick_drive_descriptor(plan, mods, source):
    descriptor = _descriptor(plan)
    destination = _catalog_path(plan['stage'])
    if descriptor and destination:
        name = descriptor['provider']
        require_file(mods/name, (plan['actions']['install'] | plan['retain'])[name])
        write_atomic(destination, packed(descriptor))
        write_atomic(source/'quick-drive-catalog.json', packed(descriptor))


def _legacy_metadata(plan, source):
    """Match pre-preview-24 receipts to the exact packages being restored."""
    stage = plan['stage']
    prior = plan['actions']['remove'] | plan['retain']
    private = {n:r for n,r in prior.items() if management.private_file(stage, n)}
    registration = catalog = None
    if private:
        receipts = sorted(source.parent.glob('*/installation.json'),
                          key=lambda file: file.stat().st_mtime_ns, reverse=True)
        for file in receipts:
            receipt = read(file)
            if (file.parent == source or receipt.get('stage') != stage
                    or receipt.get('state') != 'installed' or receipt.get('destination') != plan['destination']):
                continue
            previous_file = file.parent/'install-plan.json'
            if not previous_file.is_file():
                continue
            previous = read(previous_file)
            if (previous['stage'] != stage or previous['destination'] != plan['destination']
                    or Path(previous['source']) != file.parent
                    or previous['plan_id'] != receipt.get('plan_id')
                    or fingerprint({k:v for k,v in previous.items() if k != 'plan_id'})[:16] != previous['plan_id']):
                continue
            row = management.installation_record(previous, file.parent, file.stat().st_mtime)
            if registration is None and row['files'] == private:
                registration = row
            descriptor = _descriptor(previous)
            if descriptor and catalog is None:
                provider = prior.get(descriptor['provider'])
                if provider and provider['sha256'] == descriptor['sha256']:
                    catalog = descriptor
        if not registration and plan['build'] == '26756580':
            raise ValueError('The earlier installation receipt is missing. Rebuild the earlier saved draft.')
    return dict(registration=registration, catalog=catalog)


def _restore_files(plan, source, mods, approval):
    outgoing = plan['actions']['install']
    incoming = plan['actions']['remove']
    expected = {n:r['sha256'] for n,r in (incoming | plan['retain']).items()}
    owner = read(RECEIPT)
    if Path(owner['destination']) != mods:
        raise ValueError('The ownership receipt belongs to another installation.')
    if owner['files'] == expected:
        # A previous restore may have reached the ownership swap before its
        # registry, catalog or final receipt write. Verify before finishing.
        receipt = read(source/'installation.json')
        if receipt.get('plan_id') != approval or receipt.get('state') not in ('installed','restored'):
            raise ValueError('There is no matching installation to restore.')
        for name, record in (incoming | plan['retain']).items():
            require_file(mods/name, record)
        if any(os.path.lexists(mods/name) for name in outgoing):
            raise ValueError('The reverted packages still exist in the game folder.')
    else:
        switch(mods, outgoing, incoming, source, Path(plan['backup']), RECEIPT,
               False, plan['retain'], fast_retained=True)


def _same_registration(left, right):
    # Older plans reconstruct the registration time from their receipt.
    return (left == right or (left is not None and right is not None
            and dict(left, updated_at=None) == dict(right, updated_at=None)))


def restore(file, approval):
    plan, source, g, mods = _approved(file, approval)
    from stage_protection import block_restore
    block_restore(plan['stage'])
    with management.management_lock():
        closed()
        if any(provider.get('source_mode') == 'loading_table' for provider in plan['providers']):
            # Another workspace's newer shared table can still point to this
            # build's photo. Keep the rollback ordered across workspaces.
            from loading_screens import table_source
            table_source(g, mods)
            if _external_menu_files(mods, plan['providers'], read(RECEIPT)) != plan.get('external_menu_files', {}):
                raise ValueError('Another workspace changed the menu. Restore newer changes first.')
        before = plan.get('previous_metadata')
        if before is None:
            before = _legacy_metadata(plan, source)
        stage = plan['stage']
        current = _metadata(plan)
        row = current['registration']
        prior_row = before['registration']
        if plan['actions']['remove'] and not (source/'backup').is_dir():
            raise ValueError('No local rollback package. Use Project > Recover published stage for GitHub Releases or rebuild a saved draft.')
        if prior_row and prior_row.get('state') == 'installed':
            prior = Path(prior_row['source'])
            if not (prior/'installation.json').is_file() or not (prior/'audit.json').is_file():
                raise ValueError('The previous build is no longer available. Recover a published stage from GitHub Releases or rebuild its saved draft.')
        if (row and not _same_registration(row, prior_row)
                and (row.get('source') != str(source) or row.get('state') != 'installed')):
            raise ValueError('Another installation owns the stage listing. Review the current build.')
        descriptor = _descriptor(plan)
        if descriptor and current['catalog'] not in (descriptor, before['catalog'], None):
            raise ValueError('The Quick Drive catalog changed after installation. Review the current build.')

        rebindings = _rebinding_scope(plan)
        management._check_metadata(rebindings, allow_new=True)
        _restore_files(plan, source, mods, approval)
        management._write_metadata(rebindings, 'old')

        if current['catalog'] != before['catalog'] and descriptor and _catalog_path(stage):
            path = _catalog_path(stage)
            if before['catalog'] is None:
                path.unlink(missing_ok=True)
            else:
                write_atomic(path, packed(before['catalog']))
        if not _same_registration(row, prior_row) and plan['build'] == '26756580':
            data = management.registry()
            if prior_row is None:
                data['stages'].pop(stage, None)
            else:
                data['stages'][stage] = prior_row
            management.atomic(management.registry_path(), management.packed(data))
        result = dict(plan_id=approval, stage=stage, state='restored')
        write_atomic(source/'installation.json', packed(result))
        return result
