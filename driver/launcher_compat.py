"""Read-only ACR Launcher inventory. Only the fixed Contour group is writable by Setup."""
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import subprocess

import recipe
from stage_doctor import Issue, check

CATEGORIES = ('Cars', 'Stages', 'Co-drivers', 'Misc')
TABLES = 'AcrLauncher Merged Tables'
EXTRAS = ('AcrLauncher Mod Fixes', 'AcrLauncher Pacenotes')
MERGED = 'acrlaunchertables_9_p'
PARTS = {'.utoc', '.ucas', '.pak'}
LEVELS = tuple('contourlidar'+key[6:] for key, _, _ in recipe.STAGES.values())
MENU = {'dt_tracks', 'dt_trackslocations', 'dt_tracksvariants', 'dt_levels', 'dt_loadingscreen'}


def process_closed():
    # A running launcher can reorganize files or rebuild its merge during the swap.
    command = Path(os.environ['SystemRoot'])/'System32/tasklist.exe'
    try:
        result = subprocess.run([str(command), '/FI', 'IMAGENAME eq AcrLauncher.exe', '/FO', 'CSV', '/NH'],
                                capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as error:
        raise Issue('LAUNCHER-CHECK') from error
    check(result.returncode == 0, 'LAUNCHER-CHECK')
    check(b'"acrlauncher.exe"' not in result.stdout.lower(), 'LAUNCHER-RUNNING')


def active(root, destination, receipt, sm):
    """Keep existing destinations pinned even if the launcher rebuilds or removes its merge."""
    if os.path.lexists(receipt):
        prior = sm.read(sm.regular(receipt))
        # Even an empty existing receipt is tied to its original destination.
        return Path(prior['destination']) == destination
    return (os.path.lexists(root/TABLES/'AcrLauncherTables_9_P.utoc') or os.path.lexists(destination)
            or all(os.path.lexists(root/name) for name in CATEGORIES)
            or any(os.path.lexists(root/name) for name in EXTRAS))


def _index(file):
    """Read only a bounded, unencrypted UE5 IoStore directory. No external asset decoding."""
    with file.open('rb') as stream:
        head = stream.read(100)
        check(len(head) == 100 and head[:16] == b'-==--==--==--==-' and 5 <= head[16] <= 8,
              'LAUNCHER-INDEX')
        check(head[80] & 8 and not head[80] & 2, 'LAUNCHER-INDEX')
        header, entries, blocks, block_size, methods, method_size, _, size = struct.unpack_from('<8I', head, 20)
        seeds = struct.unpack_from('<I', head, 84)[0]
        extra = struct.unpack_from('<I', head, 96)[0]
        offset = header + 22*entries + blocks*block_size + methods*method_size + 4*(seeds+extra)
        length = os.fstat(stream.fileno()).st_size
        check(100 <= header <= offset < length and 0 < size <= 16*1024**2, 'LAUNCHER-INDEX')
        if head[80] & 4:
            stream.seek(offset)
            offset += 4 + 2*struct.unpack('<I', stream.read(4))[0] + blocks*20
        check(offset + size <= length, 'LAUNCHER-INDEX')
        stream.seek(offset)
        data = stream.read(size)
    pos = 0

    def take(fmt):
        nonlocal pos
        value = struct.unpack_from(fmt, data, pos)
        pos += struct.calcsize(fmt)
        return value

    def string():
        nonlocal pos
        n, = take('<i')
        end = pos + (n if n >= 0 else -2*n)
        check(end <= len(data) and abs(n) <= 2048, 'LAUNCHER-INDEX')
        text = data[pos:end].decode('latin-1' if n >= 0 else 'utf-16le').rstrip('\0')
        pos = end
        return text.replace('\\', '/').casefold()

    def count():
        n, = take('<I')
        check(n <= 200000, 'LAUNCHER-INDEX')
        return n

    mount = string()
    dirs = [take('<4I') for _ in range(count())]
    files = [take('<3I') for _ in range(count())]
    names = [string() for _ in range(count())]
    none = 0xffffffff
    seen_dirs, seen_files = set(), set()
    stack = [(0, mount)]
    while stack:
        i, parent = stack.pop()
        check(i not in seen_dirs and len(parent) < 4096, 'LAUNCHER-INDEX')
        seen_dirs.add(i)
        name, child, sibling, f = dirs[i]
        path = parent if name == none else parent+names[name]+'/'
        while f != none:
            check(f not in seen_files, 'LAUNCHER-INDEX')
            seen_files.add(f)
            name, f, entry = files[f]
            check(entry < entries, 'LAUNCHER-INDEX')
            yield path+names[name]
        if child != none:
            stack.append((child, path))
        if sibling != none:
            stack.append((sibling, parent))
    check(files and len(seen_files) == len(files) and len(seen_dirs) == len(dirs), 'LAUNCHER-INDEX')


def inspect_set(stem, parts, merged):
    check(set(parts) != {'.pak'}, 'LAUNCHER-PAK')
    check(set(parts) == PARTS, 'LAUNCHER-INCOMPLETE')
    check(all(p.stat().st_size for p in parts.values()), 'LAUNCHER-INCOMPLETE')
    if merged:
        check(stem == MERGED, 'LAUNCHER-MERGE')
    match = re.search(r'_(\d+)_p$', stem)
    priority = int(match[1]) if match and len(match[1]) <= 9 else (10 if match else 0)
    tables = set()
    assets = 0
    for path in _index(parts['.utoc']):
        if any(level in path for level in LEVELS):
            raise Issue('LAUNCHER-DUPLICATE')
        if path.endswith(('.uasset', '.umap')):
            assets += 1
            name = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
            if merged:
                check(name.startswith(('dt_', 'fmbl_')), 'LAUNCHER-MERGE')
            if name in MENU:
                check(merged or priority < 9, 'LAUNCHER-PRIORITY')
                tables.add(name)
    check(not merged or assets, 'LAUNCHER-MERGE')
    return tables


def scan(game, destination, report=None):
    """Return an in-memory snapshot only. Never emit user filenames or follow reparse points."""
    from stage_management import stage_directory
    root = game.paks/'~mods'
    check(stage_directory(game) == destination, 'REDIRECT')
    snapshot = []
    issues = {}
    counts = dict(folders=0, sets=0, empty=0, incomplete=0, unreadable=0, legacy=0)
    tables = set()
    merged = False
    budget = 25000

    def folder(path, depth, disabled=False):
        nonlocal merged, budget
        check(depth <= 16, 'LAUNCHER-INDEX')
        groups = {}
        nested = []
        for file in path.iterdir():
            budget -= 1
            check(budget >= 0, 'LAUNCHER-INDEX')
            if file == destination:
                continue
            info = file.lstat()
            check(not getattr(info, 'st_file_attributes', 0) & 0x400 and not stat.S_ISLNK(info.st_mode),
                  'LAUNCHER-LINK')
            if stat.S_ISDIR(info.st_mode):
                if path == root/TABLES:
                    issues['TABLES-NESTED'] = None
                elif path == root and file.name.casefold() not in allowed:
                    issues['MOD-FOLDER'] = None
                else:
                    nested.append(file)
                continue
            suffix = file.suffix.casefold()
            if path == root and file.name.casefold() in allowed:
                issues['LAUNCHER-ACCESS'] = None
            if disabled:
                if suffix in PARTS and file.name.casefold().startswith('pakchunk99-contour'):
                    issues['LAUNCHER-DISABLED'] = None
                continue
            if suffix in PARTS:
                check(stat.S_ISREG(info.st_mode), 'LAUNCHER-LINK')
                stem = file.stem.casefold()
                if stem.startswith('pakchunk99-contour'):
                    issues['LAUNCHER-MOVED'] = None
                parts = groups.setdefault(stem, {})
                check(suffix not in parts, 'LAUNCHER-INCOMPLETE')
                parts[suffix] = file
                snapshot.append((str(file), info.st_size, info.st_mtime_ns, info.st_ino))
            elif path == root/TABLES and suffix not in ('.txt', '.log', '.json', '.sig'):
                issues['TABLES-UNKNOWN'] = None
        if not disabled and depth:
            counts['folders'] += 1
            if not groups and not nested:
                counts['empty'] += 1
        for stem, parts in sorted(groups.items()):
            try:
                tables.update(inspect_set(stem, parts, path == root/TABLES))
                counts['sets'] += 1
                if path == root/TABLES:
                    merged = True
            except Issue as error:
                issues[error.code] = None
                if set(parts) == {'.pak'}:
                    counts['legacy'] += 1
                elif error.code == 'LAUNCHER-INCOMPLETE':
                    counts['incomplete'] += 1
                else:
                    counts['unreadable'] += 1
            except (OSError, IndexError, struct.error, UnicodeError, OverflowError):
                issues['LAUNCHER-INDEX'] = None
                counts['unreadable'] += 1
        for child in sorted(nested):
            folder(child, depth+1, disabled)

    allowed = {s.casefold() for s in (*CATEGORIES, *EXTRAS, TABLES)}
    disabled = game.paks.parents[2]/'ACR-Disabled-Mods'
    for path in (root, disabled):
        try:
            if os.path.lexists(path):
                check(path.resolve() == path and not getattr(path.lstat(), 'st_file_attributes', 0) & 0x400,
                      'LAUNCHER-LINK')
                folder(path, 0, path == disabled)
        except Issue as error:
            issues[error.code] = None
        except OSError:
            issues['LAUNCHER-ACCESS'] = None
    if report is not None:
        report.facts += [
            'ACR Launcher layout — separate Contour stage group',
            'Launcher folders — {folders} checked, {empty} without packages'.format(**counts),
            'External packages — {sets} indexed, {incomplete} incomplete, {legacy} PAK only, {unreadable} need review'.format(**counts),
            'Merged tables — '+('launcher package detected' if merged else 'no verified merge'),
            'Shared stage tables — '+str(len(tables))+' of 5. Use ACR Launcher to refresh after changes.']
        for code in issues:
            report.issue(code)
    elif issues:
        raise Issue(next(iter(issues)))
    return hashlib.sha256(repr(sorted(snapshot)).encode()).digest()
