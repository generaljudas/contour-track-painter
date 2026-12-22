"""Read-only ACR Launcher inventory. Only the fixed Contour group is writable by Setup."""
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import subprocess

import recipe
import menu_audit
from stage_doctor import Issue, check

CATEGORIES = ('Cars', 'Stages', 'Co-drivers', 'Misc')
TABLES = 'AcrLauncher Merged Tables'
EXTRAS = ('AcrLauncher Mod Fixes', 'AcrLauncher Pacenotes')
MERGED = 'acrlaunchertables_9_p'
# The distributed 0.1.0 binary implements TableMods.StemAfter. Its source tag
# only documents the old fixed name. Match the two observed prefixes exactly.
OUTPUT = re.compile(r'(?:zz_)?acrlaunchertables_([1-9][0-9]{0,8})_p', re.I)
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
    directory = root/TABLES
    if os.path.lexists(directory):
        check(directory.resolve() == directory and not getattr(directory.lstat(), 'st_file_attributes', 0) & 0x400,
              'LAUNCHER-LINK')
        if directory.is_dir() and any(OUTPUT.fullmatch(f.stem) for f in directory.glob('*.utoc')):
            return True
    return (os.path.lexists(destination)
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
        check(entries <= 500000 and blocks <= 1000000 and block_size == 12 and methods <= 16
              and method_size <= 256 and length <= 128*1024**2, 'LAUNCHER-INDEX')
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


def _pak_names(file):
    """Bounded, read-only PAK index inspection. No extraction or mod code."""
    def index(offset, size, digest):
        check(0 < size <= 16*1024**2 and offset + size <= end, 'LAUNCHER-PAK')
        stream.seek(offset)
        data = stream.read(size)
        check(len(data) == size and hashlib.sha1(data, usedforsecurity=False).digest() == digest,
              'LAUNCHER-PAK')
        return data

    with file.open('rb') as stream:
        length = os.fstat(stream.fileno()).st_size
        stream.seek(max(0, length - 222))
        tail = stream.read()
        # FPakInfo has 0, 4 or 5 compression method names and v9 adds a frozen flag.
        for span, versions in ((204, (8, 10, 11)), (172, (8,)), (205, (9,)), (44, range(1, 8))):
            if len(tail) < span or tail[-span:][:4] != b'\xe1\x12\x6f\x5a':
                continue
            version, offset, size, digest = struct.unpack_from('<IQQ20s', tail, len(tail)-span+4)
            if version in versions:
                break
        else:
            raise Issue('LAUNCHER-PAK')
        end = length - span - (17 if version >= 7 else 1 if version >= 4 else 0)
        check(end >= 0 and (version < 4 or tail[-span-1] == 0), 'LAUNCHER-PAK')
        primary = index(offset, size, digest)
        # Older indexes include the filenames. Modern PAKs store them separately.
        names = primary
        if version >= 10:
            n, = struct.unpack_from('<i', primary)
            pos = 4 + (n if n >= 0 else -2*n)
            count, _, hashed = struct.unpack_from('<IQI', primary, pos)
            pos += 16 + (36 if hashed else 0)
            full, = struct.unpack_from('<I', primary, pos)
            check(full == 1, 'LAUNCHER-PAK')
            directory = index(*struct.unpack_from('<QQ20s', primary, pos+4))
            # Require a complete directory, including for PAKs with a path hash index.
            def string_end(start):
                n, = struct.unpack_from('<i', directory, start)
                stop = start+4+(n if n >= 0 else -2*n)
                check(stop <= len(directory) and abs(n) <= 4096, 'LAUNCHER-PAK')
                return stop
            folders, = struct.unpack_from('<I', directory)
            check(folders <= 200000 and count <= 200000, 'LAUNCHER-PAK')
            pos = 4
            for _ in range(folders):
                pos = string_end(pos)
                number, = struct.unpack_from('<I', directory, pos)
                pos += 4
                count -= number
                check(count >= 0, 'LAUNCHER-PAK')
                for _ in range(number):
                    pos = string_end(pos)+4
            check(count == 0 and pos == len(directory), 'LAUNCHER-PAK')
            names += directory
        # Also match ASCII identifiers in UTF-16 names. Never log the index.
        return names.replace(b'\0', b'').lower()


def inspect_set(stem, parts, merged, counts, sources=None):
    if set(parts) == {'.pak'} and not merged:
        try:
            names = _pak_names(parts['.pak'])
        except (struct.error, IndexError) as error:
            raise Issue('LAUNCHER-PAK') from error
        check(not any(level.encode() in names for level in LEVELS), 'LAUNCHER-DUPLICATE')
        # The launcher only combines IoStore tables. Legacy overrides are different.
        check(not any(t.encode()+b'.uasset' in names for t in MENU), 'LAUNCHER-PAK-TABLE')
        counts['pak'] += 1
        return set()
    check(set(parts) == PARTS, 'LAUNCHER-INCOMPLETE')
    check(all(p.stat().st_size for p in parts.values()), 'LAUNCHER-INCOMPLETE')
    priority = max(0, menu_audit.priority(parts['.utoc']))
    paths = []
    tables = set()
    assets = 0
    for path in _index(parts['.utoc']):
        if any(level in path for level in LEVELS):
            raise Issue('LAUNCHER-DUPLICATE')
        if path.endswith(('.uasset', '.umap')):
            name = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
            if merged:
                check(not path.endswith('.umap'), 'LAUNCHER-MERGE')
            if name.startswith(('dt_', 'fmbl_')):
                assets += 1
            elif merged and stem not in (MERGED, 'zz_'+MERGED):
                raise Issue('LAUNCHER-MERGE-MIXED')
            if menu_audit.canonical(path) in menu_audit.CANONICAL:
                paths.append(path)
                tables.add(name)
    check(not merged or assets, 'LAUNCHER-MERGE-EMPTY')
    if merged:
        # The launcher can regenerate its output. A different filename is not
        # proof of ownership. Accept a table-only index for read-only coexistence.
        counts['merge_priority'] = priority
        counts['merge_tables'] = len(tables)
        match = OUTPUT.fullmatch(stem)
        counts['alternate'] = not match or priority < 9
    if sources is not None and (paths or merged and counts['alternate']):
        kind = ('unknown' if counts['alternate'] else 'launcher') if merged else 'mod'
        sources.append(menu_audit.provider(parts['.utoc'], kind, paths))
    # ACR Launcher itself reports ties and higher priorities but still merges.
    # Never stop mid-index: a later entry may be a private stage collision.
    if tables and not merged:
        counts['priorities'].append(priority)
    return tables


def scan(game, destination, report=None, *, owned=(), sources=None, root_merge=False):
    """Return an in-memory snapshot only. Never emit user filenames or follow reparse points."""
    from stage_management import stage_directory
    root = game.paks/'~mods'
    check(stage_directory(game) == destination, 'REDIRECT')
    launcher = destination != root or root_merge
    snapshot = []
    issues = {}
    details = {}
    counts = dict(folders=0, sets=0, empty=0, incomplete=0, unreadable=0, legacy=0, pak=0,
                  priorities=[], overlays=0, alternate=False, merge_priority=9, merge_tables=0)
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
            if file == destination or file == root or (path == destination and file.name in owned):
                continue
            if not launcher and path == root and file == root/TABLES:
                # The standalone worker separately rejects any populated merge folder.
                continue
            info = file.lstat()
            check(not getattr(info, 'st_file_attributes', 0) & 0x400 and not stat.S_ISLNK(info.st_mode),
                  'LAUNCHER-LINK')
            if path == game.paks:
                if stat.S_ISREG(info.st_mode) and re.fullmatch(
                        r'(?:global|pakchunk\d+(?:optional)?-Windows)\.(?:pak|ucas|utoc)', file.name, re.I):
                    continue
                if stat.S_ISDIR(info.st_mode) or file.suffix.casefold() in PARTS:
                    counts['overlays'] += 1
            if stat.S_ISDIR(info.st_mode):
                if path == root/TABLES:
                    issues['TABLES-NESTED'] = None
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
                check(path != root/TABLES or not merged, 'LAUNCHER-MERGE-MULTIPLE')
                tables.update(inspect_set(stem, parts, path == root/TABLES, counts, sources))
                counts['sets'] += 1
                if path == root/TABLES:
                    merged = True
            except Issue as error:
                issues[error.code] = None
                area = ('launcher merge' if path == root/TABLES else 'mod library' if root in path.parents or path == root
                        else 'game packages')
                details.setdefault(error.code, area+' / '+str(len(parts))+' parts')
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
    for path in (root, game.paks, disabled):
        try:
            if os.path.lexists(path):
                check(path.resolve() == path and not getattr(path.lstat(), 'st_file_attributes', 0) & 0x400,
                      'LAUNCHER-LINK')
                folder(path, 0, path == disabled)
        except Issue as error:
            issues[error.code] = None
        except OSError:
            issues['LAUNCHER-ACCESS'] = None
    # Compare with the installed package and keep the launcher's standard
    # priority in the report. A future refresh can change the output name.
    priorities = counts['priorities']
    counts['tie'] = priorities.count(9)
    counts['higher'] = sum(p > 9 for p in priorities)
    counts['competing'] = sum(p >= counts['merge_priority'] for p in priorities)
    if root_merge and (not merged or counts['alternate'] or counts['merge_tables'] != len(MENU)):
        issues['TABLES-PACKAGES'] = None
    if root_merge and counts['competing']:
        issues['LAUNCHER-PRIORITY'] = None
    if launcher and (counts['tie'] or counts['higher'] or counts['alternate']):
        if not merged and not any(code.startswith('LAUNCHER-MERGE') for code in issues):
            issues['LAUNCHER-PRIORITY'] = None
        elif merged and report is not None:
            report.menu_risk = bool(counts['alternate'] or counts['competing'])
    if report is not None and not launcher:
        report.facts.append('External packages — {sets} indexed, {incomplete} incomplete, {pak} standalone PAKs verified'.format(**counts))
        for code in issues:
            report.issue(code, details.get(code, ''))
    elif report is not None:
        report.facts += [
            'ACR Launcher layout — '+('existing editor folder' if root_merge else 'separate Contour stage group'),
            'Launcher folders — {folders} checked, {empty} without packages'.format(**counts),
            'External packages — {sets} indexed, {incomplete} incomplete, {legacy} PAK only, {unreadable} need review'.format(**counts),
            'Outside mods — {overlays} extra entries checked. Standalone PAKs verified — {pak}'.format(**counts),
            'Stage menu priority — {tie} tied with launcher default (9), {higher} higher'.format(**counts),
            'Merged tables — '+('launcher package detected' if merged else 'no verified merge'),
            'Shared stage tables — '+str(len(tables))+' of 5. Index check only.']
        if merged:
            report.facts.append('Combined index — '+('alternate' if counts['alternate'] else
                                 'dynamic' if counts['merge_priority'] > 9 else 'standard')+
                                ' name, patch {merge_priority}, {merge_tables} of 5 stage tables, '
                                '{competing} other menus at or above this priority'.format(**counts))
        if report.menu_risk:
            report.facts.append('Menu warning — Combined menu ownership or priority needs review. Leave your files in place.')
        for code in issues:
            report.issue(code, details.get(code, ''))
    elif issues:
        raise Issue(next(iter(issues)))
    return hashlib.sha256(repr(sorted(snapshot)).encode()).digest()
