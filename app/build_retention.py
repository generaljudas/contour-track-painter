"""Retire only proven ancestors of a successfully registered editor build."""
from pathlib import Path
import re
import stat

import stage_management as management
from scene import fingerprint


def _plain(path, *, directory=False):
    info = path.lstat()
    if (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)
            or path.resolve(strict=True) != path or (not directory and info.st_nlink != 1)):
        raise ValueError('Unexpected link or file type in build history.')
    return info


def _plan(folder, stage):
    _plain(folder, directory=True)
    file = folder/'install-plan.json'
    _plain(file)
    plan = management.read(file)
    if (plan['kind'] != 'contour-lidar-stage/1' or plan['stage'] != stage
            or plan['source'] != str(folder) or plan['backup'] != str(folder/'backup')
            or plan['plan_id'] != fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16]):
        raise ValueError('The earlier installation plan changed.')
    return plan


def _ancestors(plan, source):
    """Follow exact previous registrations, never infer age from directory times."""
    stage = plan['stage']
    seen = {source}
    while True:
        row = plan.get('previous_metadata', {}).get('registration')
        if not row or row['state'] != 'installed' or row['workspace'] != str(source.parent.parent):
            return
        folder = Path(row['source'])
        if folder in seen:
            raise ValueError('Circular build history.')
        if (folder.parent != source.parent
                or not re.fullmatch(stage + r'-[0-9a-f]{32}', folder.name)):
            return
        if not folder.exists():
            return  # A previous cleanup already ended the history here.
        seen.add(folder)
        previous = _plan(folder, stage)
        if (management.installation_record(previous, folder, row['updated_at']) != row
                or previous['destination'] != plan['destination']
                or previous['build'] != plan['build']):
            raise ValueError('The previous registration does not match its build.')
        yield folder, previous
        plan = previous


def _installed(folder, plan):
    for name in ('installation.json', 'audit.json', 'project.trackpaint.json'):
        _plain(folder/name)
    receipt = management.read(folder/'installation.json')
    if (receipt.get('stage_management_error') or receipt['state'] != 'installed'
            or any(receipt[k] != plan[k] for k in ('stage', 'source', 'plan_id', 'destination'))
            or receipt['files'] != plan['actions']['install']
            or management.digest(folder/'audit.json') != plan['audit_sha256']
            or management.digest(folder/'project.trackpaint.json') != plan['snapshot_sha256']):
        raise ValueError('The earlier build has changed.')


def _inventory(folder, plan):
    """No recursive removal. Require an exact set of unmodified generated files."""
    from new_stage_install import _descriptor
    from stage_version import verify_recovery

    entries = {f.name:f for f in folder.iterdir()}
    for name, file in entries.items():
        _plain(file, directory=name == 'backup')
    _installed(folder, plan)
    audit = management.read(folder/'audit.json')
    stage = plan['stage']
    expected = {'install-plan.json', 'installation.json', 'audit.json', 'project.trackpaint.json'}
    if 'quick-drive-catalog.json' in entries:
        if management.read(entries['quick-drive-catalog.json']) != _descriptor(plan):
            raise ValueError('The saved catalog has changed.')
        expected.add('quick-drive-catalog.json')
    bank = audit.get('camber') or {}
    if bank.get('original'):
        expected.update(('original-world.bin', 'original-collision.bin', 'original-paint.bin'))
        if bank.get('scenery'):
            expected.add('original-scenery.zip')
    hashes = audit['file_hashes']
    backups = plan['actions']['remove']
    if backups:
        expected.add('backup')
    if (audit['stage'] != stage or set(entries) != expected | set(hashes) or set(audit['files']) != set(hashes)
            or any(Path(n).name != n or not (management.private_file(stage, n)
                   or management.MENU_FILE.fullmatch(n)) for n in set(hashes) | set(backups))):
        raise ValueError('Unrecognized build contents.')
    files = [p for name,p in entries.items() if name != 'backup']
    if backups:
        copies = list((folder/'backup').iterdir())
        if {p.name for p in copies} != set(backups):
            raise ValueError('The rollback folder changed.')
        files.extend(copies)
    stamps = {p:_plain(p) for p in files}
    verify_recovery(folder, audit)
    for name, value in hashes.items():
        if management.digest(folder/name) != value:
            raise ValueError('The earlier package changed.')
    for name, record in backups.items():
        if management.digest(folder/'backup'/name) != record['sha256']:
            raise ValueError('The earlier rollback package changed.')
    return stamps


def retire(plan, source):
    """Called under the install lock, after the registry and catalog have committed."""
    from stage_protection import policies

    stage = plan['stage']
    result = dict(builds=0, bytes=0)
    if not management.KEY.fullmatch(stage) or not re.fullmatch(stage + r'-[0-9a-f]{32}', source.name):
        return result
    _plain(source.parent, directory=True)
    rows = management.registry()['stages']
    current = rows[stage]
    if (current['state'] != 'installed' or current['source'] != str(source)
            or _plan(source, stage) != plan):
        raise ValueError('The active installation changed.')
    history = list(_ancestors(plan, source))
    if len(history) < 2:
        return result
    _installed(*history[0])
    keep = {Path(row['source']).resolve() for row in rows.values()}
    for directory in management.operation_directories():
        if (directory/'journal.json').exists() and management.read(directory/'journal.json')['state'] == 'applying':
            raise ValueError('Stage recovery is in progress.')
        keep.add(Path(management.read(directory/'plan.json')['source']).resolve())
    # Protection verifies each plan all the way back to the workspace baseline.
    pin = policies().get(stage)
    if pin and pin['plan_id'] not in {p['plan_id'] for _,p in history}:
        raise ValueError('Incomplete protected history.')
    for folder, prior in reversed(history[1:]):
        if folder in keep or 'snapshot_sha256' not in prior:
            continue
        if pin and {p.name for p in folder.iterdir()} == {'install-plan.json'}:
            continue
        try:
            files = _inventory(folder, prior)
        except (OSError, ValueError, KeyError, TypeError):
            # A custom recipe or altered file should not block later generations.
            result['skipped'] = result.get('skipped', 0) + 1
            continue
        if pin:
            files.pop(folder/'install-plan.json')
        _plain(folder, directory=True)
        if prior['actions']['remove']:
            _plain(folder/'backup', directory=True)
        for file, before in files.items():
            now = _plain(file)
            if (now.st_ino != before.st_ino or now.st_size != before.st_size
                    or now.st_mtime_ns != before.st_mtime_ns):
                raise ValueError('An earlier build changed during cleanup.')
        for file, info in files.items():
            file.unlink()
            result['bytes'] += info.st_size
        if prior['actions']['remove']:
            (folder/'backup').rmdir()
        if not pin:
            folder.rmdir()
        result['builds'] += 1
    return result
