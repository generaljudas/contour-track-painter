"""Versioned installed-stage service used by Quick Drive, separate from painting.

Only verified private Contour LiDAR and superseded Contour menu containers
can be removed. Source projects and drafts are never deletion targets.
"""
import argparse
import base64
import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

FORMAT = 'contour-stage-management/1'
EXTENSIONS = ('.pak', '.utoc', '.ucas')
KEY = re.compile(r'lidar-[0-9a-f]{12}')
MENU_FILE = re.compile(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P\.(?:pak|utoc|ucas)')


def profile():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'ContourTrackPainter'


def registry_path():
    return profile() / 'stage-installations.json'


def digest(path):
    with Path(path).open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def packed(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False) + '\n').encode('utf-8')


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    with temporary.open('xb') as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextlib.contextmanager
def management_lock():
    import msvcrt
    file = profile() / 'stage-management.lock'
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open('a+b') as handle:
        handle.seek(0); handle.write(b'\0'); handle.flush(); handle.seek(0)
        deadline = time.monotonic() + 15
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise ValueError('Another stage-management change is running. Try again shortly.')
                time.sleep(.05)
        try:
            yield
        finally:
            handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def registry():
    value = read(registry_path()) if registry_path().is_file() else dict(format=FORMAT, stages={}, workspaces=[])
    if value.get('format') != FORMAT or not isinstance(value.get('stages'), dict):
        raise ValueError('The installed-stage registry is not supported.')
    return value


def regular(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_file_attributes & 0x400:
        raise ValueError('Expected an ordinary installed file: ' + path.name)
    return path


def require(path, record):
    path = regular(path)
    if path.stat().st_size != record['bytes'] or digest(path) != record['sha256']:
        raise ValueError('Installed file changed: ' + path.name)


def copy_atomic(source, destination, record):
    destination = Path(destination)
    temporary = destination.with_name('.' + destination.name + '.incoming-' + uuid.uuid4().hex)
    try:
        shutil.copyfile(source, temporary)
        require(temporary, record)
        os.rename(temporary, destination)  # Windows refuses an existing target.
    finally:
        temporary.unlink(missing_ok=True)


def private_file(stage, name):
    if not KEY.fullmatch(stage) or Path(name).name != name or Path(name).suffix not in EXTENSIONS:
        return False
    identity = stage[6:]
    return bool(re.fullmatch(r'pakchunk99-ContourPaintLidar' + identity + r'_\d+_P', Path(name).stem)
                or re.fullmatch(r'pakchunk99-ContourLidarWorld(?:ContourLidar)?' + identity + r'[0-9a-f]{8}_9_P', Path(name).stem))


def complete(files):
    stems = {Path(name).stem for name in files}
    if not stems or set(files) != {stem + ext for stem in stems for ext in EXTENSIONS}:
        raise ValueError('An installed track container trio is incomplete.')


def installation_record(plan, source, updated_at):
    """Describe the stage represented by the private files in an install plan."""
    workspace = source.parent.parent
    mods = Path(plan['destination'])
    stage = plan['stage']
    candidates = plan['actions']['install'] | plan.get('retain', {})
    files = {name: record for name, record in candidates.items() if private_file(stage, name)}
    complete(files)
    return dict(stage=stage, level=plan['level'], title=plan.get('title') or stage,
                build=plan['build'], destination=str(mods), physical_destination=str(mods.resolve()),
                workspace=str(workspace), owner=str(workspace / 'engine-state/installed.json'),
                source=str(source), files=files, state='installed', updated_at=updated_at)


def register_installation_locked(plan, source):
    stage = plan.get('stage', '')
    if not KEY.fullmatch(stage):
        return None
    source = Path(source).resolve(strict=True)
    if source.parent.name != 'builds':
        raise ValueError('The installation record is outside its workspace builds.')
    row = installation_record(plan, source, time.time())
    mods = Path(plan['destination'])
    owner = read(row['owner'])
    if Path(owner['destination']).resolve() != mods.resolve():
        raise ValueError('The installation receipt belongs to a different game.')
    for name, record in row['files'].items():
        require(mods / name, record)
        if owner['files'].get(name) != record['sha256']:
            raise ValueError('The stage is not owned by its installation receipt.')
    data = registry()
    data['stages'][stage] = row
    data['workspaces'] = sorted(set(data.get('workspaces', [])) | {row['workspace']})
    atomic(registry_path(), packed(data))
    return row


def register_installation(plan, source):
    """Record a successful install under the same lock used for rollback."""
    with management_lock():
        return register_installation_locked(plan, source)


def register_workspace(workspace):
    """Migrate old managed installs using their existing receipts and hashes."""
    workspace = Path(workspace).resolve(strict=True)
    reports, skipped = [], []
    owner_path = workspace / 'engine-state/installed.json'
    if not owner_path.is_file():
        return dict(registered=[], skipped=[])
    owner = read(owner_path)
    existing = registry()['stages']
    for file in sorted((workspace / 'builds').glob('*/installation.json'), key=lambda p: p.stat().st_mtime):
        try:
            receipt = read(file)
            if receipt.get('state') != 'installed':
                continue
            plan = read(file.parent / 'install-plan.json')
            if not KEY.fullmatch(plan.get('stage', '')):
                continue
            files = {n:r for n,r in (plan['actions']['install'] | plan.get('retain', {})).items()
                     if private_file(plan['stage'], n)}
            if not files or any(owner['files'].get(n) != r['sha256'] for n,r in files.items()):
                continue
            current = existing.get(plan['stage'], {})
            if (current.get('state') == 'installed' and current.get('source') == str(file.parent)
                    and current.get('files') == files):
                reports.append(plan['stage'])
                continue
            row = register_installation(plan, file.parent)
            reports.append(row['stage'])
        except (OSError, ValueError, KeyError, TypeError) as error:
            skipped.append(dict(folder=file.parent.name, reason=str(error)))
    return dict(registered=sorted(set(reports)), skipped=skipped)


def operations_root():
    from application import settings
    workspace = Path(settings().get('workspace') or profile() / 'Workspace').resolve()
    return workspace / 'stage-management'


def operation_directories():
    roots = {operations_root().resolve()}
    roots.update((Path(w) / 'stage-management').resolve() for w in registry().get('workspaces', []))
    return [p for root in roots for p in root.glob('*') if p.is_dir() and re.fullmatch(r'[0-9a-f]{24}', p.name)]


def pending():
    return [p.name for p in operation_directories() if (p/'journal.json').is_file()
            and read(p/'journal.json').get('state') == 'applying']


def listing(refresh=False):
    if refresh:
        from application import settings
        workspaces = set(registry().get('workspaces', []))
        if settings().get('workspace'):
            workspaces.add(settings()['workspace'])
        for workspace in workspaces:
            if Path(workspace).is_dir():
                register_workspace(workspace)
    data = registry()
    rows = []
    for stage, row in data['stages'].items():
        if not KEY.fullmatch(stage) or row.get('state') != 'installed':
            continue
        reason = ''
        try:
            complete(row['files'])
            for name, record in row['files'].items():
                if not private_file(stage, name):
                    raise ValueError('Unrecognized stage container.')
                file = regular(Path(row['destination']) / name)
                if file.stat().st_size != record['bytes']:
                    raise ValueError('An installed file changed; repair or rebuild this track first.')
        except (OSError, ValueError, KeyError) as error:
            reason = str(error)
        rows.append(dict(id=stage, world=row['level'], name=row['title'],
                         build=row['build'], destination=row['destination'],
                         bytes=sum(r['bytes'] for r in row['files'].values()),
                         can_uninstall=not reason, reason=reason, state='installed'))
    return dict(protocol=FORMAT, stages=sorted(rows, key=lambda r: r['name'].lower()), pending=pending(),
                has_backups=any((p/'backup').is_dir() for p in operation_directories()))


LAUNCHER_DIRECTORY = ('Stages', 'Contour Community Stages')


class StageDirectoryError(ValueError):
    pass


def stage_directory(game, root=None):
    """Only the standalone worker can opt into the fixed ACR Launcher group."""
    root = game.paks / '~mods' if root is None else root
    if getattr(game, 'contour_launcher', False) is not True:
        return root
    path = root
    for part in ('', *LAUNCHER_DIRECTORY):
        path = path / part
        if path.resolve() != path.absolute() or (os.path.lexists(path) and
                (getattr(path.lstat(), 'st_file_attributes', 0) & 0x400 or not path.is_dir())):
            raise StageDirectoryError('The ACR Launcher stage directory is redirected or unavailable.')
    return path


def game_context():
    from project import game
    from deployment import validate_root
    value = game()
    return value, stage_directory(value, validate_root(value.paks / '~mods'))


def game_closed():
    import project  # Initialize the packaged native module paths and decoder.
    from deployment import closed
    closed()


def _menu_snapshot(mods, *, ignore=()):
    from stagegen.extract.iostore import Container
    from new_stage_menu import LOADING_TABLE, TABLE_PATHS, merged_list
    result = {}
    for file in mods.glob('*.utoc'):
        if file.name in ignore:
            continue
        archive = Container(str(file))
        # A refresh by Daily changes its output without changing the
        # underlying registration. It is never part of a removal or restore.
        if merged_list(file, archive):
            continue
        if set(archive.files).intersection((*TABLE_PATHS, LOADING_TABLE)):
            for ext in EXTENSIONS:
                target = file.with_suffix(ext)
                regular(target)
                result[target.name] = dict(bytes=target.stat().st_size, sha256=digest(target))
    return result


def _superseded_menus(mods, snapshot):
    from new_stage_menu import menu_inventory
    from project import REMIX
    from stagegen.build.iostore_write import container_header_chunk_id
    from stagegen.extract.iostore import Container

    empty_pak = digest(REMIX / 'stagegen/build/empty_mod.pak')
    retired = {}
    for name in snapshot:
        if not name.endswith('.utoc') or not MENU_FILE.fullmatch(name):
            continue
        archive = Container(str(mods / name))
        header = archive.chunk_index.get(container_header_chunk_id(archive.container_id))
        companions = [str(Path(name).with_suffix(ext)) for ext in EXTENSIONS]
        if (not menu_inventory(archive.files)
                or (set(archive.files.values()) | {header}) != set(range(len(archive.chunk_ids)))
                or snapshot[str(Path(name).with_suffix('.pak'))]['sha256'] != empty_pak):
            raise ValueError('A Contour menu contains unexpected assets: ' + name)
        retired.update((file, snapshot[file]) for file in companions)
    return retired


def _owner_paths(data):
    from application import settings

    workspaces = set(data.get('workspaces', []))
    workspaces.update(row['workspace'] for row in data['stages'].values())
    workspace = settings().get('workspace')
    if workspace:
        workspaces.add(workspace)
    return {Path(folder).resolve() / 'engine-state/installed.json' for folder in workspaces}


def _ownership_changes(data, mods, owner_path, owner, private, retired, incoming):
    updated = {}
    for path in sorted(_owner_paths(data) | {owner_path}):
        if not path.exists():
            continue
        receipt = owner if path == owner_path else read(regular(path))
        if Path(receipt['destination']).resolve() != mods.resolve():
            continue
        stale = receipt['files'].keys() & retired.keys()
        if path != owner_path and not stale:
            continue
        if (path.parent / 'menu-swap-pending.json').exists():
            raise ValueError('Contour has an unfinished installation. Complete it first.')
        for name in stale:
            if receipt['files'][name] != retired[name]['sha256']:
                raise ValueError('The menu ownership changed: ' + name)
        removed = stale | (private.keys() if path == owner_path else set())
        files = {name: sha for name, sha in receipt['files'].items() if name not in removed}
        if path == owner_path:
            files.update((name, record['sha256']) for name, record in incoming.items())
        updated[path] = {**receipt, 'files': files}
    return [_metadata(path, packed(value)) for path, value in updated.items()]


def _catalog_changes(build, level, retired, provider, provider_hash, variant_worlds, *, remove=True):
    root = profile().parent / 'CreatorRallyQuickDrive'
    try:
        lengths = read(regular(root / 'stage-lengths.json'))
    except (OSError, ValueError):
        lengths = {}
    changes = []
    for path in sorted((root / 'catalogs').glob('*.json')):
        if regular(path).stat().st_size > 2 * 1024**2:
            raise ValueError('A launcher descriptor is unexpectedly large.')
        descriptor = read(path)
        if descriptor.get('schema') != 1 or not isinstance(descriptor.get('stages'), list):
            continue
        keep = [row for row in descriptor['stages'] if not remove
                or (row.get('world') != level and row.get('id') != level + 'FullForward')]
        retired_record = retired.get(descriptor.get('provider'))
        old_hash = str(descriptor.get('sha256', '')).lower()
        rebind = (retired_record and descriptor.get('build') == build and old_hash == retired_record['sha256'])
        if keep and rebind:
            audited = lengths.get(old_hash, {}) if isinstance(lengths, dict) else {}
            for row in keep:
                if row.get('world') not in variant_worlds.get(row.get('id'), ()):
                    raise ValueError('The replacement menu cannot verify a launcher entry: ' + str(row.get('id')))
                length = audited.get(row['id']) if isinstance(audited, dict) else None
                if type(length) in (int, float) and 0 < length <= 1000:
                    row.setdefault('length_km', length)
            descriptor.update(provider=provider, sha256=provider_hash)
        if rebind or len(keep) != len(descriptor['stages']):
            changes.append(_metadata(path, packed({**descriptor, 'stages': keep}) if keep else None))
    return changes


def _metadata(path, replacement):
    path = Path(path)
    old = path.read_bytes() if path.exists() else None
    if old is not None:
        regular(path)
    return dict(path=str(path), old=base64.b64encode(old).decode() if old is not None else None,
                new=base64.b64encode(replacement).decode() if replacement is not None else None)


def _verify_private_packages(row, mods):
    from stagegen.extract.iostore import Container
    level = row['level']
    prefixes = ('acr/Content/Levels/' + level + '.', 'acr/Content/Levels/' + level + '/',
                'acr/Content/Stagegen/' + level + '/')
    for name in row['files']:
        if name.endswith('.utoc'):
            archive = Container(str(mods / name))
            if not archive.files or any(not p.startswith(prefixes) for p in archive.files):
                raise ValueError('A stage container contains shared or unrelated packages: ' + name)


def _last_owned_set(mods, owner, outgoing, game=None):
    """Only the standalone driver's own, complete last install may return to stock."""
    # The standalone worker rechecks external non-menu packages at review and apply.
    unrelated = getattr(game, 'contour_unrelated', set())
    return (set(p.name for p in mods.iterdir()) == set(outgoing) | unrelated and
            owner.get('files') == {name: item['sha256'] for name, item in outgoing.items()})


def prepare(stage, *, return_to_stock=False, permanent=False):
    game_closed()
    from stage_management_menu import remove_stage
    if not KEY.fullmatch(stage):
        raise ValueError('Choose an installed Contour track.')
    with management_lock():
        if pending():
            raise ValueError('An interrupted uninstall needs recovery before another change.')
        data = registry()
        row = data['stages'].get(stage)
        if not row or row.get('state') != 'installed':
            raise ValueError('This track has no verified installation record.')
        if row.get('stage') != stage or row.get('level') != 'ContourLidar' + stage[6:]:
            raise ValueError('The installed-stage identity changed.')
        workspace = Path(row['workspace']).resolve(strict=True)
        source = Path(row['source']).resolve(strict=True)
        if source.parent != workspace / 'builds':
            raise ValueError('The stage build is outside its authoring workspace.')
        game, mods = game_context()
        if (game.build != row['build'] or str(mods.resolve()) != row['physical_destination']
                or Path(row['destination']).resolve() != mods.resolve()):
            raise ValueError('The game installation changed.')
        complete(row['files'])
        for name, record in row['files'].items():
            if not private_file(stage, name):
                raise ValueError('An unrelated file appears in this installation record.')
            require(mods / name, record)
        _verify_private_packages(row, mods)
        owner_path = Path(row['owner'])
        if owner_path != Path(row['workspace']) / 'engine-state/installed.json':
            raise ValueError('Unexpected ownership receipt path.')
        if (owner_path.parent / 'menu-swap-pending.json').exists():
            raise ValueError('Contour has an unfinished installation. Complete it first.')
        owner = read(regular(owner_path))
        if Path(owner['destination']).resolve() != mods.resolve():
            raise ValueError('The ownership receipt belongs to a different installation.')
        for name, record in row['files'].items():
            if owner['files'].get(name) != record['sha256']:
                raise ValueError('The installed track ownership changed.')
        snapshot = _menu_snapshot(mods)
        retired = _superseded_menus(mods, snapshot)
        outgoing = row['files'] | retired
        versions = (re.search(r'_(\d+)_P\.utoc$', name) for name in snapshot)
        used = {int(match[1]) for match in versions if match}
        if getattr(game, 'contour_launcher', False) is True:
            # Removal retires every previous managed menu. Reuse a free low slot
            # so the launcher's combined _9_P table always takes precedence.
            if set(retired) != set(snapshot) or not used <= set(range(1, 9)):
                raise ValueError('Unexpected ACR Launcher menu inventory.')
            available = set(range(1, 9)) - used
            if not available:
                raise ValueError('No free ACR Launcher menu slot.')
            priority = min(available)
        else:
            from new_stage_menu import menu_priority
            priority = menu_priority(mods)
        stem = 'pakchunk99-ContourMenuLidar' + stage[6:] + '_' + str(priority) + '_P'
        directory = operations_root() / ('preparing-' + uuid.uuid4().hex)
        directory.mkdir(parents=True)
        if game.paks.resolve() in directory.resolve().parents:
            raise ValueError('Keep recovery files outside the game folders.')
        space = shutil.disk_usage(directory)
        needed = 16 * 1024**2
        if not permanent:
            needed += sum(r['bytes'] for r in outgoing.values())
        reserve = 0 if permanent else space.total // 10
        if return_to_stock:
            # The standalone stage installer caps its safety margin on large drives.
            reserve = min(reserve, 5 * 1024**3)
        if space.free - needed < max(reserve, 16 * 1024**2):
            directory.rmdir()
            raise ValueError('The Contour workspace needs more free space to prepare removal.')
        try:
            last = (return_to_stock and retired and retired == snapshot and
                    _last_owned_set(mods, owner, outgoing, game))
            if last:
                # Still validate the original links and row removal. No replacement
                # overlay is needed when all installed data came from this driver.
                from tempfile import TemporaryDirectory
                with TemporaryDirectory(dir=directory) as tmp:
                    menu = remove_stage(game, row['level'], Path(tmp) / 'incoming', stem)
                menu.update(files=[], variant_worlds={})
            else:
                menu = remove_stage(game, row['level'], directory / 'incoming', stem)
            incoming = {name: dict(bytes=(directory / 'incoming' / name).stat().st_size,
                                   sha256=digest(directory / 'incoming' / name)) for name in menu['files']}
            metadata = _ownership_changes(data, mods, owner_path, owner, row['files'], retired, incoming)
            provider = stem + '.utoc'
            metadata += _catalog_changes(game.build, row['level'], retired, provider,
                                         None if last else incoming[provider]['sha256'], menu['variant_worlds'])
            installation = Path(row['source']) / 'installation.json'
            if installation.is_file():
                regular(installation)
                metadata.append(_metadata(installation, packed({**read(installation), 'state':'uninstalled'})))
            changed_data = json.loads(json.dumps(data))
            changed_data['stages'][stage].update(state='uninstalled', uninstalled_at=time.time())
            metadata.append(_metadata(registry_path(), packed(changed_data)))
            if not permanent:
                backup = directory / 'backup'
                backup.mkdir()
                for name, record in outgoing.items():
                    shutil.copyfile(mods / name, backup / name)
                    require(backup / name, record)
            plan = dict(protocol=FORMAT, action='uninstall', stage=stage, title=row['title'],
                        level=row['level'], build=game.build, destination=str(mods),
                        physical_destination=str(mods.resolve()), remove=outgoing, install=incoming,
                        retired_menus=sorted(retired), workspace=row['workspace'], source=row['source'],
                        menu_snapshot=snapshot, row_audit=menu['row_audit'], metadata=metadata,
                        preserves_projects=True, bytes_removed=sum(r['bytes'] for r in outgoing.values()),
                        created_at=time.time())
            if permanent:
                plan['permanent'] = True
            if last:
                plan['return_to_stock'] = True
            identity = hashlib.sha256(packed(plan)).hexdigest()[:24]
            plan['id'] = identity
            atomic(directory / 'plan.json', packed(plan))
            target = operations_root() / identity
            directory.rename(target)
            return dict(protocol=FORMAT, id=identity, title=row['title'], stage=stage,
                        bytes_removed=plan['bytes_removed'], remove=list(plan['remove']),
                        install=list(plan['install']), destination=str(mods.resolve()),
                        permanent=permanent, recovery=None if permanent else str(target / 'backup'),
                        preserves_projects=True)
        except BaseException:
            if permanent and directory.exists():
                shutil.rmtree(directory)
            raise


def _plan(identity):
    if not re.fullmatch(r'[0-9a-f]{24}', str(identity)):
        raise ValueError('Choose an exact stage-removal plan.')
    choices = [p for p in operation_directories() if p.name == identity]
    if len(choices) != 1:
        raise ValueError('This recovery copy is missing or ambiguous. Refresh the list.')
    directory = choices[0]
    if directory.is_symlink() or directory.stat().st_file_attributes & 0x400:
        raise ValueError('The recovery directory is a link.')
    plan = read(directory / 'plan.json')
    if plan.get('id') != identity or hashlib.sha256(packed({k:v for k,v in plan.items() if k != 'id'})).hexdigest()[:24] != identity:
        raise ValueError('The removal plan changed. Review a new plan.')
    if plan.get('protocol') != FORMAT or plan.get('action') != 'uninstall':
        raise ValueError('Unsupported stage-removal plan.')
    if not KEY.fullmatch(plan.get('stage', '')) or plan.get('level') != 'ContourLidar' + plan['stage'][6:]:
        raise ValueError('Unsupported stage identity.')
    complete(plan['remove'])
    if plan.get('return_to_stock') is True:
        if plan['install'] or not plan.get('retired_menus') or set(plan['retired_menus']) != set(plan['menu_snapshot']):
            raise ValueError('The final removal plan must retire the entire managed menu.')
    else:
        complete(plan['install'])
    retired = set(plan.get('retired_menus', []))
    if retired:
        complete(retired)
    if (retired != {name for name in plan['remove'] if not private_file(plan['stage'], name)}
            or any(not MENU_FILE.fullmatch(name) or plan['menu_snapshot'].get(name) != plan['remove'][name]
                   for name in retired)):
        raise ValueError('The removal plan contains an unrelated package.')
    if any(not re.fullmatch(r'pakchunk99-ContourMenuLidar' + plan['stage'][6:] + r'_\d+_P\.(?:pak|utoc|ucas)', n)
           for n in plan['install']):
        raise ValueError('The replacement menu is outside the selected stage scope.')
    workspace = Path(plan['workspace']).resolve(strict=True)
    source = Path(plan['source']).resolve(strict=True)
    if source.parent != workspace / 'builds':
        raise ValueError('Unexpected source build in removal plan.')
    allowed = {registry_path().resolve(), workspace / 'engine-state/installed.json', source / 'installation.json'}
    if retired:
        allowed.update(_owner_paths(registry()))
    catalogs = (profile().parent / 'CreatorRallyQuickDrive/catalogs').resolve()
    paths = [Path(c['path']).resolve() for c in plan['metadata']]
    if len(paths) != len(set(paths)) or any(p not in allowed and (p.parent != catalogs or p.suffix != '.json') for p in paths):
        raise ValueError('The removal plan targets unrelated metadata.')
    return directory, plan


def _meta_bytes(value):
    return base64.b64decode(value, validate=True) if value is not None else None


def _delete_copy(directory, plan):
    if directory.is_symlink() or directory not in operation_directories():
        raise ValueError('The recovery directory moved.')
    expected = {Path('plan.json')} | {Path('incoming')/n for n in plan['install']}
    if not plan.get('permanent'):
        expected.update(Path('backup')/n for n in plan['remove'])
    if (directory/'journal.json').is_file():
        expected.add(Path('journal.json'))
    files = set()
    for path in directory.rglob('*'):
        if path.is_symlink() or path.stat().st_file_attributes & 0x400:
            raise ValueError('The recovery directory contains a link.')
        if path.is_file():
            regular(path); files.add(path.relative_to(directory))
        elif path.relative_to(directory).as_posix() not in ('backup','incoming'):
            raise ValueError('Unexpected directory in recovery copy.')
    if files != expected:
        raise ValueError('The recovery directory contains unexpected files.')
    shutil.rmtree(directory)


def discard(identity):
    """Delete only this service's never-applied generated review/recovery files."""
    with management_lock():
        directory, plan = _plan(identity)
        if (directory / 'journal.json').exists():
            raise ValueError('An applied or interrupted operation cannot be discarded.')
        _delete_copy(directory, plan)
        return dict(protocol=FORMAT, state='discarded', id=identity)


def delete_copy(identity, approval):
    if approval != identity:
        raise ValueError('Confirm the exact recovery copy to delete.')
    with management_lock():
        directory, plan = _plan(identity)
        if (directory/'journal.json').is_file() and read(directory/'journal.json').get('state') == 'applying':
            raise ValueError('Recover the interrupted change before deleting its copy.')
        _delete_copy(directory, plan)
        return dict(protocol=FORMAT, state='deleted', id=identity)


def _retained_menus(plan):
    return {name: record for name, record in plan['menu_snapshot'].items() if name not in plan['remove']}


def _restore_check(plan, game, mods, verify_backups=False):
    if game.build != plan['build'] or str(mods.resolve()) != plan['physical_destination']:
        raise ValueError('This copy belongs to a different game installation.')
    if _menu_snapshot(mods) != _retained_menus(plan) | plan['install']:
        raise ValueError('Later stage changes prevent this restore. Restore newer removals first, or reinstall the track from Contour.')
    for change in plan['metadata']:
        path = Path(change['path'])
        actual = path.read_bytes() if path.exists() else None
        if actual is not None:
            regular(path)
        if actual != _meta_bytes(change['new']):
            raise ValueError('Installation or launcher records changed after removal. Restore newer removals first, or reinstall from Contour.')
    if any((mods/n).exists() for n in plan['remove']):
        raise ValueError('Track files are already present. Keep them or rebuild through Contour.')
    if verify_backups:
        directory, _ = _plan(plan['id'])
        for name, record in plan['remove'].items():
            require(directory/'backup'/name, record)


def recovery_listing():
    rows = []
    context = None
    for directory in operation_directories():
        try:
            _, plan = _plan(directory.name)
            journal = read(directory/'journal.json') if (directory/'journal.json').exists() else {}
            state = journal.get('state', 'prepared')
            if plan.get('permanent') and state != 'applying':
                continue
            reason = ''; can_restore = False
            if state == 'complete':
                try:
                    if pending():
                        raise ValueError('Recover the interrupted change first.')
                    if context is None:
                        context = game_context()
                    _restore_check(plan, *context)
                    can_restore = True
                except (OSError, ValueError) as error:
                    reason = str(error)
            elif state == 'applying':
                can_restore = True
                if plan.get('permanent') and journal.get('action') == 'cleanup':
                    state = 'cleanup'
                    reason = 'The stage was uninstalled. Finish deleting its temporary files.'
                else:
                    reason = 'Restore the stage and records from this interrupted change before making another change.'
            else:
                reason = 'This track is installed; this copy can be deleted.' if state in ('restored','rolled_back') else 'This preview was never applied; the track is still installed.'
            if state == 'cleanup':
                restore = []
                remove = [_staged(Path('.'), plan, name).name for name in plan['remove']]
            else:
                restore, remove = list(plan['remove']), list(plan['install'])
            rows.append(dict(id=plan['id'], name=plan['title'], state=state, created_at=plan['created_at'],
                             bytes=sum(p.stat().st_size for p in directory.rglob('*') if p.is_file()),
                             path=str(directory), can_restore=can_restore, reason=reason,
                             can_delete=state not in ('applying', 'cleanup'),
                             permanent=bool(plan.get('permanent')),
                             build=plan['build'], destination=plan['destination'], restore=restore, remove=remove))
        except (OSError, ValueError, KeyError) as error:
            rows.append(dict(id=directory.name, name='Recovery copy needs review', state='unavailable',
                             created_at=directory.stat().st_mtime, bytes=0, path=str(directory),
                             can_restore=False, can_delete=False, reason=str(error), restore=[], remove=[]))
    return dict(protocol=FORMAT, copies=sorted(rows, key=lambda r:r['created_at'], reverse=True))


def restore(identity, approval):
    if approval != identity:
        raise ValueError('Approve the exact displayed restore plan.')
    game_closed()
    with management_lock():
        directory, plan = _plan(identity)
        if read(directory/'journal.json').get('state') != 'complete':
            raise ValueError('Choose a completed removal to restore.')
        if pending():
            raise ValueError('Recover the interrupted change first.')
        game, mods = game_context()
        _restore_check(plan, game, mods, verify_backups=True)
        atomic(directory/'journal.json', packed(dict(state='applying', action='restore', id=identity)))
        _rollback(directory, plan, mods)
        atomic(directory/'journal.json', packed(dict(state='restored', id=identity)))
        return dict(protocol=FORMAT, state='restored', title=plan['title'], stage=plan['stage'])


def _check_metadata(metadata, allow_new=False):
    for change in metadata:
        path = Path(change['path'])
        actual = path.read_bytes() if path.exists() else None
        if actual is not None:
            regular(path)
        allowed = [_meta_bytes(change['old'])]
        if allow_new:
            allowed.append(_meta_bytes(change['new']))
        if actual not in allowed:
            raise ValueError('Installation records or launcher entries changed. Prepare a new plan.')


def _write_metadata(metadata, key):
    for change in metadata:
        path = Path(change['path'])
        value = _meta_bytes(change[key])
        if value is None:
            path.unlink(missing_ok=True)
        else:
            atomic(path, value)


def _staged(mods, plan, name):
    # Same-directory renames work even for a linked mods folder on another volume.
    # The temporary extension keeps these files out of the game's package scan.
    return mods / (name + '.removing-' + plan['id'])


def _file_stamp(path):
    stat = regular(path).stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _finish_removal(directory, plan, mods, verified=None):
    # After the menu and receipts commit, only deletion can be resumed.
    for name, record in plan['remove'].items():
        staged = _staged(mods, plan, name)
        if verified is None:
            if not os.path.lexists(staged):
                continue
            require(staged, record)
        elif _file_stamp(staged) != verified[name]:
            raise ValueError('A temporary file changed during removal: ' + name)
        staged.unlink()
    atomic(directory / 'journal.json', packed(dict(state='complete', id=plan['id'])))
    _delete_copy(directory, plan)


def _rollback(directory, plan, mods):
    _check_metadata(plan['metadata'], allow_new=True)
    # Verify every recovery source before touching any destination.
    for name, record in plan['remove'].items():
        if plan.get('permanent'):
            staged = _staged(mods, plan, name)
            if os.path.lexists(staged):
                require(staged, record)
                if os.path.lexists(mods / name):
                    raise ValueError('Another file occupies the original stage path: ' + name)
            else:
                require(mods / name, record)
        else:
            require(directory / 'backup' / name, record)
            if (mods / name).exists():
                require(mods / name, record)
    for name, record in plan['install'].items():
        if (mods / name).exists():
            require(mods / name, record)
    for name, record in plan['remove'].items():
        if not (mods / name).exists():
            if plan.get('permanent'):
                _staged(mods, plan, name).rename(mods / name)
            else:
                copy_atomic(directory / 'backup' / name, mods / name, record)
    for name in plan['install']:
        (mods / name).unlink(missing_ok=True)
    _write_metadata(plan['metadata'], 'old')
    atomic(directory / 'journal.json', packed(dict(state='rolled_back', id=plan['id'])))
    if plan.get('permanent'):
        _delete_copy(directory, plan)


def apply(identity, approval):
    if approval != identity:
        raise ValueError('Approve the exact displayed stage-removal plan.')
    game_closed()
    with management_lock():
        directory, plan = _plan(identity)
        if pending():
            raise ValueError('An interrupted uninstall needs recovery before another change.')
        game, mods = game_context()
        if game.build != plan['build'] or str(mods.resolve()) != plan['physical_destination']:
            raise ValueError('The game installation changed.')
        if 'retired_menus' not in plan:
            raise ValueError('This review predates menu cleanup. Review a new removal plan.')
        snapshot = _menu_snapshot(mods)
        if snapshot != plan['menu_snapshot']:
            raise ValueError('The installed stage menu changed. Review a new removal plan.')
        if set(_superseded_menus(mods, snapshot)) != set(plan['retired_menus']):
            raise ValueError('The removals do not match the verified Contour menus.')
        if plan.get('return_to_stock'):
            owner = read(regular(Path(plan['workspace']) / 'engine-state/installed.json'))
            if not _last_owned_set(mods, owner, plan['remove'], game):
                raise ValueError('The last installed set changed. Review the removal again.')
        _check_metadata(plan['metadata'])
        permanent = plan.get('permanent', False)
        verified = {}
        for name, record in plan['remove'].items():
            if permanent:
                verified[name] = _file_stamp(mods / name)
            require(mods / name, record)
            if permanent:
                if os.path.lexists(_staged(mods, plan, name)):
                    raise ValueError('Temporary removal path already exists: ' + name)
            else:
                require(directory / 'backup' / name, record)
        for name, record in plan['install'].items():
            if (mods / name).exists():
                raise ValueError('The replacement menu name is already in use.')
            require(directory / 'incoming' / name, record)
        game_closed()
        atomic(directory / 'journal.json', packed(dict(state='applying', id=identity)))
        try:
            for name, record in plan['install'].items():
                copy_atomic(directory / 'incoming' / name, mods / name, record)
            for name, record in plan['remove'].items():
                if permanent:
                    if _file_stamp(mods / name) != verified[name]:
                        raise ValueError('Installed file changed during removal: ' + name)
                    (mods / name).rename(_staged(mods, plan, name))
                else:
                    require(mods / name, record)
                    (mods / name).unlink()
            if _menu_snapshot(mods) != _retained_menus(plan) | plan['install']:
                raise ValueError('The replacement menu did not match the reviewed result.')
            _write_metadata(plan['metadata'], 'new')
            journal = (dict(state='applying', action='cleanup', id=identity) if permanent
                       else dict(state='complete', id=identity))
            atomic(directory / 'journal.json', packed(journal))
        except BaseException:
            _rollback(directory, plan, mods)
            raise
        if permanent:
            _finish_removal(directory, plan, mods, verified)
        return dict(protocol=FORMAT, state='uninstalled', stage=plan['stage'], title=plan['title'],
                    bytes_removed=plan['bytes_removed'], recovery=None if permanent else str(directory / 'backup'),
                    projects_preserved=True)


def recover(identity, approval):
    if identity != approval:
        raise ValueError('Approve the exact interrupted operation.')
    game_closed()
    with management_lock():
        directory, plan = _plan(identity)
        journal = read(directory / 'journal.json')
        if journal.get('state') != 'applying':
            raise ValueError('This operation does not need recovery.')
        game, mods = game_context()
        if game.build != plan['build'] or str(mods.resolve()) != plan['physical_destination']:
            raise ValueError('The game installation changed.')
        # The touched trios may be partly removed or restored. Validate their
        # remaining files individually in _rollback instead of opening the TOCs.
        current = _menu_snapshot(mods, ignore=plan['remove'].keys() | plan['install'].keys())
        if current != _retained_menus(plan):
            raise ValueError('Another installed menu changed; recovery needs manual review.')
        if plan.get('permanent') and journal.get('action') == 'cleanup':
            _finish_removal(directory, plan, mods)
            return dict(protocol=FORMAT, state='uninstalled', stage=plan['stage'])
        _rollback(directory, plan, mods)
        return dict(protocol=FORMAT, state='recovered', stage=plan['stage'])


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['list', 'plan', 'apply', 'recover', 'discard', 'copies', 'restore', 'delete-copy', 'register-workspace'])
    parser.add_argument('--stage'); parser.add_argument('--id'); parser.add_argument('--approval')
    parser.add_argument('--workspace', type=Path)
    parser.add_argument('--permanent', action='store_true', help='Prepare removal without a recovery copy')
    args = parser.parse_args()
    try:
        import application
        application.configure()
        if args.action == 'list':
            result = listing(refresh=True)
        elif args.action == 'plan':
            result = prepare(args.stage or '', permanent=args.permanent)
        elif args.action == 'apply':
            result = apply(args.id or '', args.approval or '')
        elif args.action == 'recover':
            result = recover(args.id or '', args.approval or '')
        elif args.action == 'discard':
            result = discard(args.id or '')
        elif args.action == 'copies':
            result = recovery_listing()
        elif args.action == 'restore':
            result = restore(args.id or '', args.approval or '')
        elif args.action == 'delete-copy':
            result = delete_copy(args.id or '', args.approval or '')
        else:
            if args.workspace is None:
                raise ValueError('Choose a Contour workspace.')
            result = register_workspace(args.workspace)
        print(json.dumps(result, ensure_ascii=False))
    except Exception as error:
        print(json.dumps(dict(protocol=FORMAT, state='error', detail=str(error))))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
