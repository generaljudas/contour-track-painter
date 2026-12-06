# SPDX-License-Identifier: GPL-3.0-or-later
# Extracted transaction primitives; see engine/SOURCES.json.
import json,hashlib,os,shutil
from pathlib import Path
from deployment import digest


def require_file(path, record):
    if (path.is_symlink() or not path.is_file() or path.stat().st_size != record['bytes']
            or digest(path) != record['sha256']):
        raise ValueError(f'Expected approved file at {path}')

def copy_checked(source, target, record, *, preview=False):
    source_hash = hashlib.sha256()
    with source.open('rb') as reader, target.open('xb') as writer:
        try:
            while chunk := reader.read(4*1024*1024):
                writer.write(chunk)
                source_hash.update(chunk)
            writer.flush()
            os.fsync(writer.fileno())
        except BaseException:
            writer.close()
            target.unlink()
            raise
    try:
        if source_hash.hexdigest()!=record['sha256']:
            raise ValueError(f'Source changed during copy: {source}')
        if preview:
            if target.stat().st_size != record['bytes']:
                raise ValueError(f'Unexpected installed size: {target}')
        else:
            require_file(target, record)
    except ValueError:
        target.unlink()
        raise

def switch(mods, outgoing, incoming, backup, source, receipt, dry_run, retained=None, *, fast_dry_run=False, fast_retained=False, preview=False):
    owner = json.loads(receipt.read_text())
    retained = retained or {}
    old_hashes = {name: rec['sha256'] for name, rec in (outgoing | retained).items()}
    new_hashes = {name: rec['sha256'] for name, rec in (incoming | retained).items()}
    if Path(owner['destination']) != mods or owner['files'] != old_hashes:
        raise ValueError('The ownership receipt does not match the outgoing package')
    pending = receipt.with_name('menu-swap-pending.json')
    proposed = {**owner, 'files': new_hashes}
    owned_incoming = []
    resuming = pending.exists()
    if resuming and json.loads(pending.read_text()) != proposed:
        raise ValueError('A different swap is pending')
    for name, rec in retained.items():
        candidate=mods/name
        if (dry_run and fast_dry_run) or fast_retained:
            if candidate.is_symlink() or not candidate.is_file() or candidate.stat().st_size!=rec['bytes']:
                raise ValueError(f'Expected retained file at {candidate}')
        else:
            require_file(candidate, rec)
    for name, rec in outgoing.items():
        require_file(backup/name, rec)
        if not resuming or os.path.lexists(mods/name):
            require_file(mods/name, rec)
    for name, rec in incoming.items():
        candidate=source/name
        if (dry_run and not preview) or resuming:
            require_file(candidate,rec)
        elif candidate.is_symlink() or not candidate.is_file() or candidate.stat().st_size!=rec['bytes']:
            raise ValueError(f'Expected approved file at {candidate}')
        if os.path.lexists(mods/name):
            if not resuming:
                raise FileExistsError(mods/name)
            require_file(mods/name, rec)
            owned_incoming.append(name)
    if dry_run:
        return
    if not resuming:
        with pending.open('x', encoding='utf-8') as f:
            json.dump(proposed, f)
            f.flush()
            os.fsync(f.fileno())
    try:
        for name, rec in incoming.items():
            if not (mods/name).exists():
                copy_checked(source/name, mods/name, rec, preview=preview)
                owned_incoming.append(name)
            elif name not in owned_incoming:
                raise FileExistsError(mods/name)
        for name, rec in outgoing.items():
            if (mods/name).exists():
                require_file(mods/name, rec)
                (mods/name).unlink()
        os.replace(pending, receipt)
    except BaseException:
        for name, rec in outgoing.items():
            if not os.path.lexists(mods/name):
                copy_checked(backup/name, mods/name, rec)
        for name in owned_incoming:
            if (mods/name).exists():
                require_file(mods/name, incoming[name])
                (mods/name).unlink()
        pending.unlink()
        raise
