"""One-stage transaction coordinator. No downloaded scripts, editor or live overrides."""
import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recipe
import source_recipe
import stage_doctor
import launcher_compat
import menu_audit
from stage_doctor import check, Issue
from recipe import require
from maintenance import InstalledApps


class OwnershipError(Issue):
    """A failed ownership or overlay check."""


def exists(path):
    """Access denied and disconnected locations cannot prove a file is absent."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def check_merged_tables(path, report=None):
    """An empty directory or loose notes cannot provide a mounted game table."""
    code = 'TABLES-UNKNOWN'
    try:
        if not path.lstat().st_file_attributes & 0x400 and path.is_dir():
            files = list(path.iterdir())
            if report is not None:
                counts = [sum(f.suffix.lower() == ext for f in files) for ext in ('.pak','.utoc','.ucas')]
                report.facts.append('Merged table entries — %d PAK, %d UTOC, %d UCAS, %d other' %
                                    (*counts, len(files)-sum(counts)))
            if all(not f.lstat().st_file_attributes & 0x400 and f.is_file()
                   and f.suffix.lower() in ('.txt', '.log', '.json') for f in files):
                return
            extensions = {f.suffix.lower() for f in files}
            if extensions.intersection(('.pak', '.utoc', '.ucas')):
                code = 'TABLES-PACKAGES'
            elif any(f.is_dir() for f in files):
                code = 'TABLES-NESTED'
    except OSError:
        code = 'TABLES-ACCESS'
    raise OwnershipError(code)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def check_space(items):
    for label, needed, free in stage_doctor.capacity(items):
        check(free >= needed, 'SPACE')


def editor_hints(report):
    """An optional editor configuration can suggest locations, never prove ownership."""
    from application import settings
    try:
        data = settings()
        if isinstance(data, dict):
            return {key:v for key in ('game', 'workspace') if isinstance(v := data.get(key), str)
                    and '\0' not in v and Path(v).is_absolute() and not Path(v).drive.startswith('\\\\')}
    except (OSError, ValueError, RecursionError):
        pass
    report.facts.append('Editor settings — unreadable, using independent checks')
    return {}


def stock_present(root):
    """Quick shape check for the supported build. The stock reader still verifies content."""
    paks = root/'acr/Content/Paks'
    try:
        pairs = {}
        for path in paks.iterdir():
            if re.fullmatch(r'(?:global|pakchunk\d+(?:optional)?-Windows)\.(?:utoc|ucas)', path.name, re.I):
                if not path.is_file() or not path.stat().st_size:
                    return False
                pairs.setdefault(path.stem.lower(), set()).add(path.suffix.lower())
        return {'global', 'pakchunk0-windows'} <= pairs.keys() and all(len(parts) == 2 for parts in pairs.values())
    except OSError:
        return False


def game_root(report=None, hint=None):
    from bootstrap import discover, game_info
    selected = os.environ.get('CONTOUR_SETUP_FOLDER')
    candidates = [selected] if selected else list(discover())
    if hint and not selected:
        candidates.append(hint)
    choices, valid, unsupported = set(), set(), set()
    incomplete = 0
    for candidate in candidates:
        try:
            raw = Path(candidate)
            if not raw.is_absolute() or raw.drive.startswith('\\\\'):
                continue
            root = raw.resolve(strict=True)
            if root in choices or not root.is_dir():
                continue
            choices.add(root)
            if root.parent.name.lower() != 'common' or root.parent.parent.name.lower() != 'steamapps':
                continue
            info = game_info(root)
            if info['build'] == recipe.BUILD and Path(info['game']) == root:
                if stock_present(root):
                    valid.add(root)
                else:
                    incomplete += 1
        except ValueError as error:
            match = re.search(r'Found (\d{1,12})\.$', str(error))
            if match:
                unsupported.add(match[1])
        except (OSError, RuntimeError):
            continue
    if report:
        report.facts.append(f'Steam — {len(choices)} locations checked, {len(valid)} supported'+
                            (' (selected folder)' if selected else ''))
        for build in sorted(unsupported):
            report.facts.append('ACR build — '+build)
        if incomplete:
            report.facts.append(f'Stock archives incomplete or inaccessible — {incomplete} locations')
    if not valid:
        if incomplete:
            raise Issue('STEAM-FILES')
        raise Issue('STEAM-BUILD' if unsupported else 'STEAM-MANIFEST' if selected or choices else 'STEAM-NONE')
    check(len(valid) == 1, 'STEAM-MULTIPLE')
    root, = valid
    if report:
        report.facts.append('ACR build — '+recipe.BUILD+' supported')
    return root


def inventory(game, folder, row):
    from stagegen.extract.iostore import Container
    from stagegen.build import container_header
    from stagegen.build.iostore_write import container_header_chunk_id
    stock = {int.from_bytes(c.chunk_ids[i][:8], 'little')
             for path, (c, i) in game.index.items() if path.endswith(('.uasset', '.umap'))}
    roles = {Path(n).stem: v['role'] for n, v in row['files'].items()}
    chunks, private, imports = {}, set(), set()
    base = 'acr/Content/Levels/'+row['level']
    assets = 'acr/Content/Stagegen/'+row['level']+'/'
    for stem in roles:
        container = Container(str(folder/(stem+'.utoc')))
        require(all(x.startswith((base+'/', assets)) or x in (base+'.umap', base+'.ubulk')
                    for x in container.files), 'The stage contains unexpected game paths.')
        header = container_header.parse(container.read_entry(
            container.chunk_index[container_header_chunk_id(container.container_id)]))
        private.update(header.entries)
        imports.update(i for e in header.entries.values() for i in e.imports)
        chunks[stem] = {x:recipe.digest(container.read(x)) for x in container.files}
    check(not (private & stock) and not (imports-private-stock), 'DEPENDENCIES')
    return roles, chunks


def make_plan(game, mods, folder, row):
    import new_stage_install as install
    import stage_management as sm
    import new_stage_menu
    import loading_screens
    roles, chunks = inventory(game, folder, row)
    if getattr(game, 'contour_launcher', False) is True:
        num = max([0]+[int(p.stem.split('_')[-2]) for p in mods.glob('pakchunk99-ContourMenuLidar*_P.utoc')])+1
        check(num < 9, 'LAUNCHER-PRIORITY')
    else:
        num = max([80]+[int(p.stem.split('_')[-2]) for p in mods.glob('pakchunk99-ContourMenuLidar*_P.utoc')])+1
    stem = f"pakchunk99-ContourMenuLidar{row['stage'][6:]}_{num}_P"
    loading = loading_screens.menu_patch(game, row['level'], photo=row['photo'], clear=True)
    menu = new_stage_menu.build_menu(game, None, folder, stem, row['level'], row['title'],
                                     row['timing_gates_m'], loading=loading, reverse=False, community=True)
    check(menu['location'] == new_stage_menu.COMMUNITY_LOCATION, 'MENU-LINK')
    chunks[stem], roles[stem] = menu['chunks'], 'menu'
    hashes = {n:f['sha256'] for n, f in row['files'].items()}
    hashes.update({n:sm.digest(folder/n) for n in menu['files']})
    audit = dict(row, new_stage=True, container_roles=roles, container_chunks=chunks,
                 files=list(hashes), file_hashes=hashes, providers=menu['providers'],
                 menu_tables_changed=menu['menu_tables_changed'], menu_row_audit=menu['row_audit'],
                 compact_menu=menu['location_changed'] and getattr(game, 'contour_launcher', False) is True)
    sm.atomic(folder/'audit.json', sm.packed(audit))
    sm.atomic(folder/'project.trackpaint.json', sm.packed(dict(stage=row['stage'], added=[])))
    return install.prepare(folder)


def placement_names(row, owned, *, reuse):
    """Keep the signed-off bytes. The local paint priority must advance independently of the edition."""
    names = {name:name for name in row['files']}
    prefix = 'pakchunk99-ContourPaintLidar'+row['stage'][6:]+'_'
    prior = {Path(name).stem for name in owned if name.startswith(prefix)}
    if not prior:
        return names
    check(len(prior) == 1, 'REPAIR-SET')
    stem, = prior
    check(re.fullmatch(re.escape(prefix)+r'[0-9]{1,10}_P', stem), 'REPAIR-SET')
    current = int(stem.rsplit('_', 2)[1])
    priority = current if reuse else max(81+row['version'], current+1)
    check(80 <= current and priority <= 2147483647, 'REPAIR-SET')
    for name, item in row['files'].items():
        if item['role'] == 'paint':
            names[name] = prefix+str(priority)+'_P'+Path(name).suffix
    return names


def installation_home(base, root, sm, configured):
    """Reuse a verified editor receipt in place. Never follow a registry path into arbitrary storage."""
    mods = root/'acr/Content/Paks/~mods'
    default = sm.profile()/'Workspace'
    allowed = {default}
    if configured:
        allowed.add(Path(configured))
    allowed = {p for p in allowed if p.is_absolute() and not p.drive.startswith('\\\\')
               and p != base and root not in p.parents and p != root}
    journal = base/'pending.json'
    if exists(journal):
        path = Path(sm.read(sm.regular(journal)).get('workspace', str(base)))
        check(path == base or (path in allowed and path.is_dir() and path.resolve() == path), 'OFFLINE')
        return path
    if exists(base/'engine-state/installed.json'):
        return base
    stages = sm.registry()['stages']
    found = set()
    for key, _, _ in recipe.STAGES.values():
        row = stages.get(key)
        if not isinstance(row, dict) or row.get('state') != 'installed' or row.get('stage') != key:
            continue
        if not isinstance(row.get('workspace'), str) or not isinstance(row.get('destination'), str):
            continue
        path = Path(row['workspace'])
        if path not in allowed or Path(row['destination']) != mods or path.resolve() != path:
            continue
        receipt = path/'engine-state/installed.json'
        if not exists(receipt) or receipt.parent.resolve() != receipt.parent:
            continue
        data = sm.read(sm.regular(receipt))
        if (Path(data['destination']) == mods and isinstance(data.get('files'), dict)
                and any(sm.private_file(key, n) for n in data['files'])):
            found.add(path)
    return next(iter(found)) if len(found) == 1 else base


class Driver:
    def __init__(self, kit, home, root, apps, progress, base=None):
        self.kit, self.home, self.apps, self.progress = kit, home, apps, progress
        check(home == home.resolve() and kit == kit.resolve(), 'REDIRECT')
        self.path = kit/'stage.recipe'
        self.row = source_recipe.inspect(self.path)
        self.stage = self.row['stage']
        import project
        import stage_management as sm
        import new_stage_install as install
        self.sm, self.install = sm, install
        game = project.game()
        check(all(path in game.index for path in menu_audit.PATHS), 'MENU-READ')
        game.contour_launcher = False
        root_mods = game.paks/'~mods'
        check(root_mods.resolve() == root_mods, 'REDIRECT')
        group = root_mods.joinpath(*sm.LAUNCHER_DIRECTORY)
        self.launcher = launcher_compat.active(root_mods, group, install.RECEIPT, sm)
        game.contour_launcher = self.launcher
        try:
            self.game, self.mods = sm.game_context()
        except sm.StageDirectoryError as error:
            raise Issue('LAUNCHER-LINK') from error
        check(self.game.paks == root/'acr/Content/Paks' and self.mods.resolve() == self.mods
                and self.game.build == recipe.BUILD and install.RECEIPT.parent.parent == home,
                'REDIRECT')
        self.base = base or home
        self.uses_launcher = self.launcher
        self.journal = self.base/'pending.json'
        self.components = {name:sm.digest(sm.regular(kit/name))
                           for name in ('stage.recipe', 'kit.zip', 'Maintain.exe')}
        self.record = dict(stage=self.stage, title=self.row['title'], version=self.row['version'],
                           bundle=fingerprint(self.components), components=self.components,
                           bytes=sum(x['bytes'] for x in self.row['files'].values()))
        self.folder = None
        self.review = None

    def orphan_catalog(self, path, row):
        """Recognize only our single forward entry whose menu no longer exists."""
        menu = self.sm.read(self.sm.regular(path))
        name = menu['provider']
        level = row['level']
        if (not re.fullmatch(r'pakchunk99-ContourMenuLidar'+re.escape(self.stage[6:])+r'_\d+_P\.utoc', name)
                or any(exists((self.mods/name).with_suffix(ext)) for ext in self.sm.EXTENSIONS)
                or set(menu) != {'schema', 'build', 'provider', 'sha256', 'stages'}
                or menu['schema'] != 1 or menu['build'] != self.game.build
                or not re.fullmatch('[0-9a-f]{64}', menu['sha256'])
                or len(menu['stages']) != 1):
            return None
        stage = menu['stages'][0]
        if (stage['id'] != level+'FullForward' or stage['world'] != level
                or stage['name'] != row['title']+' (Forward)' or stage['region'] != 'Local stages'
                or set(stage) - {'id', 'world', 'name', 'region', 'length_km'}):
            return None
        return menu

    def workspace_conflict(self, row, workspace, source):
        """Return the first blocker, or None for a verified abandoned listing."""
        sm = self.sm
        owner = workspace/'engine-state/installed.json'
        check = 'GAME'
        try:
            if row.get('stage') != self.stage or row.get('level') != self.row['level']:
                return 'WORLD'
            if row.get('build') != self.game.build:
                return 'OLD-BUILD'
            if Path(row['physical_destination']) != self.mods:
                return 'GAME'
            check = 'OWNER-PATH'
            if not isinstance(row.get('owner'), str) or Path(row['owner']) != owner:
                return check
            if not isinstance(row.get('files'), dict):
                return 'LIST-INVALID'
            if not row['files']:
                return 'LIST-EMPTY'
            check = 'FILE-SET'
            if not all(sm.private_file(self.stage, name) for name in row['files']):
                return check
            sm.complete(row['files'])
            check = 'LOCATION'
            # The default editor workspace can itself be gone. A missing
            # custom workspace could be an unplugged drive. Never probe it.
            if (not workspace.is_absolute() or workspace.drive.startswith('\\\\')
                    or workspace.resolve() != workspace or source.resolve() != source
                    or owner.parent.resolve() != owner.parent):
                return check
            if workspace != sm.profile()/'Workspace' and (not workspace.is_dir() or not exists(owner)):
                return 'OFFLINE'
            check = 'SETUP'
            if exists(source/'driver.json') or self.apps.existing(self.stage) is not None:
                return check
            check = 'FILES'
            if exists(self.mods) and any(sm.private_file(self.stage, p.name) for p in self.mods.iterdir()):
                return check
            check = 'CATALOG'
            path = self.install._catalog_path(self.stage)
            catalog = None
            if exists(path):
                catalog = self.orphan_catalog(path, row)
                if catalog is None:
                    return check
            for receipt in (owner, self.install.RECEIPT):
                check = 'RECEIPT'
                if exists(receipt.parent/'menu-swap-pending.json'):
                    return 'PENDING'
                if not exists(receipt):
                    continue
                data = sm.read(sm.regular(receipt))
                if (Path(data['destination']) != self.mods or not isinstance(data['files'], dict)
                        or any(sm.private_file(self.stage, n) for n in data['files'])
                        or (catalog and any(Path(n).stem == Path(catalog['provider']).stem for n in data['files']))):
                    return check
            check = 'BUILD'
            if exists(source):
                record = sm.read(sm.regular(source/'installation.json'))
                if (record['state'] != 'uninstalled' or record['stage'] != self.stage
                        or Path(record['source']) != source or Path(record['destination']) != self.mods):
                    return check
            self.stale_catalog = catalog
            return None
        except (KeyError, TypeError, ValueError, OSError, RuntimeError):
            return check

    def editor_conflict(self, row, source):
        """Identify the first unverified part of a possible editor upgrade."""
        code = 'EDITOR-OWNER'
        try:
            receipt = self.install.RECEIPT
            if (Path(row['owner']) != receipt or receipt.parent.resolve() != receipt.parent
                    or exists(receipt.parent/'menu-swap-pending.json') or self.apps.existing(self.stage) is not None
                    or row['build'] != self.game.build or row['level'] != self.row['level']
                    or Path(row['physical_destination']) != self.mods or source.resolve() != source):
                return code
            owner = self.sm.read(self.sm.regular(receipt))
            code = 'EDITOR-BUILD'
            record = self.sm.read(self.sm.regular(source/'installation.json'))
            if (record['state'] != 'installed' or record['stage'] != self.stage or record['level'] != row['level']
                    or Path(record['source']) != source or Path(record['destination']) != self.mods
                    or Path(owner['destination']) != self.mods or not isinstance(row['files'], dict)):
                return code
            code = 'EDITOR-FILES'
            self.sm.complete(row['files'])
            private = {n:h for n,h in owner['files'].items() if self.sm.private_file(self.stage, n)}
            if set(private) != set(row['files']):
                return code
            for name, info in row['files'].items():
                file = self.sm.regular(self.mods/name)
                if info['sha256'] != private[name] or file.stat().st_size != info['bytes']:
                    return code
            return None
        except (KeyError, TypeError, ValueError, OSError, RuntimeError, AttributeError):
            return code

    def current(self):
        self.stale = None
        self.stale_catalog = None
        self.editor = None
        row = self.sm.registry()['stages'].get(self.stage)
        self.registration = row
        if row is None or (isinstance(row, dict) and row.get('state') == 'uninstalled'):
            return None
        if (not isinstance(row, dict) or row.get('state') != 'installed' or row.get('stage') != self.stage
                or not isinstance(row.get('physical_destination', ''), str)
                or not all(isinstance(row.get(k), str) and row[k] for k in ('workspace','destination','source'))):
            raise OwnershipError('RECORD', 'The saved stage record is incomplete. Keep your files and report this code.')
        if (Path(row['destination']) != self.mods or
                Path(row.get('physical_destination', row['destination'])) != self.mods):
            raise OwnershipError('GAME', 'This stage was registered in a different ACR folder. '
                                 'Check the Steam library or reconnect the original game drive. Do not move files by hand.')
        workspace, source = Path(row['workspace']), Path(row['source'])
        if not workspace.is_absolute() or source.parent != workspace/'builds' or source.name in ('.', '..'):
            raise OwnershipError('SOURCE', 'The saved build location does not match its workspace. '
                                 'Keep your files and report this code.')
        if workspace != self.home:
            code = self.workspace_conflict(row, workspace, source)
            if code is None:
                self.stale = row
                return None
            raise OwnershipError(code)
        if self.home != self.base and not exists(source/'driver.json'):
            conflict = self.editor_conflict(row, source)
            if conflict:
                raise OwnershipError(conflict)
            self.editor = row
            return None
        if source.resolve() != source or not (source/'driver.json').is_file():
            raise OwnershipError('SOURCE', 'The original setup record is missing or redirected. '
                                 'Check that you are using the same Windows account. Keep your files and report this code.')
        saved = self.sm.read(self.sm.regular(source/'driver.json'))
        check(saved['stage'] == self.stage, 'RECORD')
        return saved

    def editor_neighbors(self, owned, check_files):
        """Recognize other editor builds only when their entire registration matches this receipt."""
        files, levels = set(), set()
        if not owned or self.home == self.base:
            return files, levels
        for key, row in self.sm.registry()['stages'].items():
            if key == self.stage or not isinstance(row, dict) or row.get('state') != 'installed':
                continue
            if (not self.sm.KEY.fullmatch(key) or row.get('stage') != key
                    or row.get('level') != 'ContourLidar'+key[6:] or row.get('build') != self.game.build
                    or row.get('workspace') != str(self.home) or row.get('owner') != str(self.install.RECEIPT)
                    or row.get('destination') != str(self.mods) or row.get('physical_destination') != str(self.mods)):
                continue
            if not isinstance(row.get('source'), str):
                continue
            source = Path(row['source'])
            if (source.parent != self.home/'builds' or source.resolve() != source
                    or exists(source/'driver.json') or not isinstance(row.get('files'), dict)):
                continue
            private = {n:h for n,h in owned.items() if self.sm.private_file(key, n)}
            if (not private or set(private) != set(row['files'])
                    or any(row['files'][n]['sha256'] != h for n,h in private.items())):
                continue
            self.sm.complete(private)
            if check_files:
                self.sm._verify_private_packages(row, self.mods)
            files.update(private)
            levels.add(row['level'])
        return files, levels

    def check_mods(self, allow_missing=False, check_files=False, report=None):
        # Only the read-only pass collects and continues. Every transaction
        # still reruns this check without a report and stops at the first conflict.
        def conflict(code):
            if report is None:
                raise OwnershipError(code)
            report.issue(code)

        receipt = self.install.RECEIPT
        def ownership():
            if not receipt.exists():
                return {}
            saved = self.sm.read(self.sm.regular(receipt))
            check(Path(saved['destination']) == self.mods, 'GAME')
            return saved['files']
        owned = ownership() if report is None else report.probe('File receipt', ownership, 'RECEIPT')
        folders = packages = 0
        tables = 'absent'
        launcher = getattr(self, 'launcher', False)
        # Keep an existing editor receipt pinned to ~mods. A launcher merge
        # beside it is an input to inspect, never a destination or a replacement.
        merge = self.mods/launcher_compat.TABLES
        root_merge = bool(not launcher and owned and self.home != self.base
                          and exists(merge) and merge.resolve() == merge and merge.is_dir()
                          and any(launcher_compat.OUTPUT.fullmatch(p.stem) for p in merge.glob('*.utoc')))
        self.uses_launcher = launcher or root_merge
        if self.uses_launcher:
            if report is not None:
                report.probe('ACR Launcher process', launcher_compat.process_closed, 'LAUNCHER-CHECK')
            else:
                launcher_compat.process_closed()
        sources = []
        snapshot = launcher_compat.scan(self.game, self.mods, report, owned=owned or (), sources=sources,
                                        root_merge=root_merge)
        if report is None:
            check(snapshot == getattr(self, 'external_snapshot', snapshot), 'LAUNCHER-CHANGED')
            self.external_snapshot = snapshot
        if self.mods.exists():
            for path in self.mods.iterdir():
                if not launcher and path.name.casefold() == 'acrlauncher merged tables':
                    if root_merge:
                        tables = 'checked as launcher input'
                        continue
                    try:
                        check_merged_tables(path, report)
                        tables = 'empty or notes only'
                    except OwnershipError as error:
                        tables = 'review needed'
                        conflict(error.code)
                    continue
                if not launcher:
                    continue
                if path.is_dir():
                    folders += 1
                    conflict('MOD-FOLDER')
                elif owned is not None and path.suffix.lower() in self.sm.EXTENSIONS and path.name not in owned:
                    packages += 1
                    conflict('MOD-PACKAGE')
        if report is not None:
            if not launcher:
                report.facts.append('AcrLauncher Merged Tables — '+tables)
            else:
                report.facts.append(f'Inside Contour group. Other mod folders — {folders}. Unrecognized packages — '+
                                    (str(packages) if owned is not None else 'not checked'))
            if owned is None:
                return None
        neighbors, editor_levels = self.editor_neighbors(owned, check_files)
        if report is not None and editor_levels:
            report.facts.append(f'Other registered editor stages — {len(editor_levels)}')
        missing = {}
        for name, sha in owned.items():
            menu = self.sm.MENU_FILE.fullmatch(name)
            slug = next((slug for slug, (key, _, _) in recipe.STAGES.items()
                         if self.sm.private_file(key, name)), None)
            if Path(name).name != name or not (menu or slug or name in neighbors):
                conflict('MANAGED-NAME')
                continue
            file = self.mods/name
            if not exists(file):
                if not (menu or slug):
                    conflict('EDITOR-FILES')
                    continue
                label = 'shared menu' if menu else slug
                missing[label] = missing.get(label, 0) + 1
                continue
            if not file.exists():
                conflict('LAUNCHER-LINK')
                continue
            if check_files:
                check(self.sm.digest(self.sm.regular(file)) == sha, 'CHANGED')
        if report is not None:
            for label, count in sorted(missing.items()):
                report.facts.append(f'Missing managed files — {label} — {count}')
        # A shared menu cannot be repaired by restoring a stage's private files.
        # Report it first, even when the entire managed set is missing.
        if 'shared menu' in missing:
            conflict('MISSING-MENU')
        for slug, (key, _, _) in recipe.STAGES.items():
            if slug not in missing:
                continue
            if key != self.stage or not allow_missing:
                conflict('MISSING')
            elif report is not None:
                report.issue('MENU-CONTENT')
        if not launcher and report is None:
            self.game.contour_unrelated = {p.name for p in self.mods.iterdir() if p.name not in owned} if self.mods.exists() else set()
        if hasattr(self.game, 'index'):
            audit = self.menu = menu_audit.Audit(self.game, sources, self.uses_launcher)
            try:
                if report is not None and any(code.startswith(('LAUNCHER-', 'TABLES-', 'MOD-', 'MANAGED-', 'MISSING'))
                                              for code in report.findings):
                    audit.notes.append('Package inspection incomplete. No menu verification.')
                else:
                    editor = self.editor.get('level') if getattr(self, 'editor', None) else None
                    audit.inspect((self.mods/name for name in owned), editor=editor, editor_levels=editor_levels,
                                  incomplete=missing.keys(), report_all_inputs=report is not None)
            except Exception as error:
                code = error.code if isinstance(error, Issue) else 'MENU-READ'
                if report is not None:
                    report.issue(code)
                elif code != 'MENU-CONTENT' or not allow_missing:
                    raise Issue(code) from error
            if report is not None:
                self.describe_menu(report)
        return owned

    def describe_menu(self, report):
        report.menu = list(self.menu.notes)
        report.menu_state = self.menu.state
        report.menu_risk = self.menu.state in ('pending', 'unverified')

    def preview_menu(self, owned, remove, install, folder):
        self.step = 'checking proposed menu'
        paths = {name:self.mods/name for name in owned if name not in remove}
        paths.update({name:folder/name for name in install})
        try:
            self.menu.validate(paths.values(), self.row['level'], self.review['action'] == 'uninstall')
            self.original_menu = self.menu.local.links, self.menu.effective.links
            self.expected_menu = self.menu.expected
        except Issue:
            raise
        except Exception as error:
            raise Issue('MENU-READ') from error

    def recheck_menu(self, repair=False):
        self.check_mods(allow_missing=repair, check_files=True)
        check((self.menu.local.links, self.menu.effective.links) == self.original_menu, 'LAUNCHER-CHANGED')

    def verify_menu(self):
        self.step = 'installed menu readback'
        self.check_mods()
        check((self.menu.local.links, self.menu.effective.links) == self.expected_menu, 'MENU-LOSS')
        self.menu.state = 'waiting' if self.uses_launcher else 'verified'
        self.menu.notes.append('Installed menu matches the reviewed links.')

    def status(self):
        if self.journal.exists():
            pending = self.sm.read(self.journal)
            check(pending['new']['stage'] == self.stage, 'RECOVER-OTHER')
            return ['recover']
        check(not self.sm.pending(), 'REMOVAL')
        old = self.current()
        self.check_mods(allow_missing=True)
        entry = self.apps.existing(self.stage)
        if not old:
            check(entry is None, 'WINDOWS-ENTRY')
            if self.editor:
                return ['replace']
            check(self.stale_catalog is not None or not self.install._catalog_path(self.stage).exists(), 'CATALOG')
            return ['install']
        check(entry is None or entry == self.apps.command(old), 'WINDOWS-COMMAND')
        if old['version'] < self.record['version']:
            return ['update', 'uninstall']
        if old['version'] == self.record['version']:
            check(old['components']['stage.recipe'] == self.components['stage.recipe'], 'VERSION')
            if (old.get('bundle') != self.record.get('bundle')
                    and self.menu.local.tracks.get(self.row['level'], ((), (), ()))[2] == ('Wales',)):
                return ['update', 'uninstall']
            return ['repair', 'uninstall']
        return ['uninstall']

    def space_items(self, size, backup):
        # Reconstruction builds a full world cache even for one missing file.
        cache = sum((self.kit/name).stat().st_size for name in self.components)
        staging = 2*self.record['bytes'] if size else 0
        return [('workspace', self.home, staging+backup), ('maintenance', self.base, cache),
                ('game', self.mods, size)]

    def prepare(self, action):
        self.step = 'recheck'
        check(action in self.status(), 'STALE')
        self.sm.game_closed()
        if action == 'recover':
            log = self.sm.read(self.journal)
            self.review = dict(action=action, id=fingerprint(log), files=[log['action']+' · '+log['id']])
            return self.review
        self.progress('Verifying the installed stages…')
        owned = self.check_mods(action == 'repair', True)
        old = self.current()
        check((action == 'replace') == (self.editor is not None), 'STALE')
        if self.editor:
            self.sm._verify_private_packages(self.editor, self.mods)
        if action == 'uninstall':
            plan = self.sm.prepare(self.stage, return_to_stock=True)
            self.review = dict(action=action, id=plan['id'], files=changes(plan), old=old)
            directory, _ = self.sm._plan(plan['id'])
            try:
                self.preview_menu(owned, plan['remove'], plan['install'], directory/'incoming')
            except Exception:
                self.cancel()
                raise
            return self.review
        menu_update = (action == 'update' and old['version'] == self.record['version'])
        names = placement_names(self.row, owned, reuse=menu_update or action == 'repair')
        files = self.placed = {names[n]:item for n,item in self.row['files'].items()}
        missing = None
        if action == 'repair':
            check({n:v['sha256'] for n, v in files.items()} ==
                  {n:h for n,h in owned.items() if self.sm.private_file(self.stage,n)}, 'REPAIR-SET')
            missing = [n for n in files if not (self.mods/n).exists()]
        size = sum(files[n]['bytes'] for n in missing) if missing is not None else self.record['bytes']
        backup = old['bytes'] if action == 'update' else 0
        if menu_update:
            # Same recipe, a newer maintenance bundle and a legacy Wales entry.
            # Reuse the verified world and paint files without repeating the cook.
            check(all(owned.get(name) == item['sha256'] for name,item in files.items()), 'REPAIR-SET')
            size, backup = 16*1024**2, 0
        if self.editor:
            backup = sum(info['bytes'] for info in self.editor['files'].values())
        self.step = 'space'
        check_space(self.space_items(size, backup))
        self.step = 'reconstruction'
        self.progress('Assembling the stage from your game files…')
        self.folder = self.home/'builds'/uuid.uuid4().hex
        check(self.folder.resolve() == self.folder, 'REDIRECT')
        self.folder.mkdir(parents=True)
        if menu_update:
            self.progress('Moving the verified stage into Contour Stages…')
            for name, item in files.items():
                self.sm.copy_atomic(self.mods/name, self.folder/name, item)
        else:
            only = None if missing is None else [n for n,target in names.items() if target in missing]
            source_recipe.reconstruct(self.path, self.folder, self.game, self.row, self.progress, only)
            for name, target in names.items():
                if name != target and (only is None or name in only):
                    check(not exists(self.folder/target), 'CHANGED')
                    (self.folder/name).rename(self.folder/target)
        self.step = 'menu and plan'
        self.progress('Checking the stage and Free Practice menu…')
        if action == 'repair':
            self.review = dict(action=action, id=fingerprint([old, missing]), old=old,
                               files=['Restore '+n for n in missing], missing=missing)
        else:
            plan = make_plan(self.game, self.mods, self.folder, dict(self.row, files=files))
            check(Path(plan['physical_destination']) == self.mods, 'REDIRECT')
            check(plan['previous_metadata']['registration'] == self.registration, 'STALE')
            if action == 'install':
                check(plan['previous_metadata']['catalog'] == self.stale_catalog, 'STALE')
            if self.editor:
                require(set(plan['actions']['remove']) <= set(self.editor['files']),
                        'This update would remove unrelated files.')
            self.sm.atomic(self.folder/'driver.json', self.sm.packed(self.record))
            self.review = dict(action=action, id=plan['plan_id'], old=old,
                               files=changes(plan['actions']), stale=self.stale, catalog=self.stale_catalog,
                               editor=self.editor)
        try:
            if action == 'repair':
                self.preview_menu(owned, (), missing, self.folder)
            else:
                self.preview_menu(owned, plan['actions']['remove'], plan['actions']['install'], self.folder)
        except Exception:
            self.cancel()
            raise
        return self.review

    def cleanup(self):
        if self.folder is None or self.journal.exists():
            return
        # Only remove known generated stage files, never project files or user content.
        if self.folder.parent != self.home/'builds' or self.folder.resolve() != self.folder:
            return
        for path in self.folder.iterdir():
            if (path.name in self.row['files'] or path.name in getattr(self, 'placed', {})
                    or self.sm.MENU_FILE.fullmatch(path.name)):
                self.sm.regular(path).unlink()

    def cancel(self):
        if self.review and self.review['action'] == 'uninstall':
            self.sm.discard(self.review['id'])
        if self.review and self.review['action'] in ('update', 'replace'):
            # Backups from an unapproved review are disposable verified copies.
            file = self.folder/'install-plan.json'
            plan, _, _, mods = self.install._approved(file, self.review['id'])
            for name, record in plan['actions']['remove'].items():
                self.sm.require(mods/name, record)
                backup = self.folder/'backup'/name
                self.sm.require(backup, record)
                backup.unlink()
        self.review = None
        self.cleanup()

    def repair(self, review):
        with self.sm.management_lock():
            self.sm.game_closed()
            require(self.current() == review['old'])
            self.recheck_menu(repair=True)
            for name in review['missing']:
                require(not os.path.lexists(self.mods/name))
                self.sm.copy_atomic(self.folder/name, self.mods/name, self.placed[name])
            self.verify_menu()
            # Recreate a missing maintenance cache from the same immutable download.
            if self.record == review['old']:
                self.apps.cache(self.record, self.kit)
            self.apps.register(review['old'])

    def apply(self, approval):
        self.step = 'approval'
        review = self.review
        check(review and approval == review['id'], 'STALE')
        action = review['action']
        self.sm.game_closed()
        if getattr(self, 'launcher', False):
            launcher_compat.process_closed()
            check(self.sm.stage_directory(self.game) == self.mods, 'REDIRECT')
        if action == 'recover':
            self.step = 'recovery'
            return self.recover(approval)
        check(self.current() == review['old'] and not self.journal.exists(), 'STALE')
        check(self.stale == review.get('stale'), 'STALE', 'The stage listing changed. Reopen setup.')
        check(self.stale_catalog == review.get('catalog') and self.editor == review.get('editor'), 'STALE')
        if action == 'repair':
            self.step = 'repair'
            self.repair(review)
            self.cleanup()
            return
        self.recheck_menu()
        self.progress('Applying the reviewed changes. Keep ACR closed…')
        log = dict(action=action, id=approval, old=review['old'], new=self.record,
                   workspace=str(self.home),
                   source=self.folder.name if self.folder else None)
        if action != 'uninstall':
            self.step = 'maintenance cache'
            self.apps.cache(self.record, self.kit)
        self.step = 'recovery journal'
        self.sm.atomic(self.journal, self.sm.packed(log))
        try:
            if action == 'uninstall':
                self.step = 'removal'
                self.sm.apply(approval, approval)
                self.verify_menu()
                self.step = 'Windows removal'
                self.apps.remove(review['old'])
            else:
                self.step = 'game files'
                result = self.install.apply(self.folder/'install-plan.json', approval)
                self.step = 'stage registration'
                check('stage_management_error' not in result and self.current() == self.record, 'STAGE-ENTRY')
                self.verify_menu()
                self.step = 'Windows registration'
                self.apps.register(self.record)
        except Exception:
            failed = self.step
            self.step = 'rollback after '+failed
            self.recover(fingerprint(log))
            self.step = failed+' (rolled back)'
            raise
        self.step = 'final cleanup'
        self.journal.unlink()
        self.cleanup()
        if action in ('update', 'uninstall'):
            self.apps.clear_cache(review['old'])

    def recover(self, approval):
        """Return to the last reviewed state. Never infer ownership from a filename."""
        sm = self.sm
        log = sm.read(sm.regular(self.journal))
        require(fingerprint(log) == approval and log['new']['stage'] == self.stage)
        identity = log['id']
        if log['action'] == 'uninstall':
            directory, plan = sm._plan(identity)
            require(plan['stage'] == self.stage)
            file = directory/'journal.json'
            if file.exists():
                state = sm.read(file)['state']
                if state == 'applying':
                    sm.recover(identity, identity)
                elif state == 'complete':
                    sm.restore(identity, identity)
                else:
                    require(state in ('rolled_back', 'restored'))
        else:
            require(re.fullmatch('[0-9a-f]{32}', log['source']))
            folder = self.home/'builds'/log['source']
            file = folder/'install-plan.json'
            plan, _, _, mods = self.install._approved(file, identity)
            require(mods == self.mods and plan['stage'] == self.stage)
            receipt = self.install.RECEIPT
            pending = receipt.with_name('menu-swap-pending.json')
            with sm.management_lock():
                sm.game_closed()
                owner = sm.read(receipt)['files'] if receipt.exists() else {}
                incoming, outgoing = plan['actions']['install'], plan['actions']['remove']
                prior = {n:r['sha256'] for n,r in (outgoing | plan['retain']).items()}
                final = {n:r['sha256'] for n,r in (incoming | plan['retain']).items()}
                require(owner in (prior, final), 'Another installation has changed the game.')
                if pending.exists():
                    require(owner == prior and sm.read(pending)['files'] == final)
                    for name, record in outgoing.items():
                        if not os.path.lexists(mods/name):
                            sm.copy_atomic(folder/'backup'/name, mods/name, record)
                        sm.require(mods/name, record)
                    for name, record in incoming.items():
                        if os.path.lexists(mods/name):
                            sm.require(mods/name, record)
                            (mods/name).unlink()
                    pending.unlink()
            if owner == final:
                # Restore needs a verified copy of both sides of the swap. Recreate
                # a missing staged file only from the exact, still-owned game bytes.
                for name, record in incoming.items():
                    if not os.path.lexists(folder/name):
                        sm.require(mods/name, record)
                        sm.copy_atomic(mods/name, folder/name, record)
                self.install.restore(file, identity)
                self.folder = folder
        if log['old']:
            self.apps.register(log['old'])
        else:
            self.apps.remove(log['new'])
        self.journal.unlink()
        self.cleanup()


def changes(actions):
    return [op.title()+' '+name for op in ('remove', 'install') for name in sorted(actions[op])]


def send(state, **data):
    print(json.dumps(dict(state=state, **data)), flush=True)


def session(report):
    os.environ['CONTOUR_SETUP_STOCK_ONLY'] = '1'
    import application
    import stage_management as sm
    base = Path(os.environ['LOCALAPPDATA'])/'ContourDrivers'
    check(base.resolve() == base, 'REDIRECT')
    report.step = 'stage listings'
    report.profile(sm, base)
    report.step = 'Steam discovery'
    hints = editor_hints(report)
    root = game_root(report, hints.get('game'))
    report.step = 'select workspace'
    home = installation_home(base, root, sm, hints.get('workspace'))
    os.environ['CONTOUR_DATA'] = str(home)
    os.environ['CONTOUR_GAME_ROOT'] = str(root)
    os.environ.pop('ACR_STAGE_LAB', None)
    application.configure()
    kit = Path(__file__).resolve().parent
    report.step = 'verify kit and game'
    driver = Driver(kit, home, root, InstalledApps(base), lambda text: send('progress', message=text), base)
    report.step = 'opening checks'
    report.scan(driver)
    # The normal status check is authoritative, even when a diagnostic probe failed.
    actions = driver.status()
    send('ready', actions=actions, title=driver.row['title'], version=driver.row['version'],
         launcher=driver.uses_launcher,
         menu_risk=report.menu_risk, location=str(driver.mods), size=driver.record['bytes'], doctor=report.result())
    try:
        transaction(driver, report)
    except Exception:
        if hasattr(driver, 'menu'):
            driver.describe_menu(report)
        report.step = getattr(driver, 'step', report.step)
        raise


def transaction(driver, report):
    command = sys.stdin.readline().strip()
    if not command or command == 'cancel':
        return
    report.phase = 'REVIEW'
    check(command in ('install','update','replace','repair','uninstall','recover'), 'STALE')
    report.action = command
    try:
        review = driver.prepare(command)
    except Exception as error:
        try:
            driver.cleanup()
        except OSError:
            error.add_note('TEMP-CLEANUP')
        raise
    if command != 'recover':
        driver.describe_menu(report)
    send('review', action=command, id=review['id'], files=review['files'],
         replace_listing=review.get('stale') is not None, doctor=report.result(step='review ready'))
    approval = sys.stdin.readline().strip()
    if approval == 'cancel' or not approval:
        driver.cancel()
        return
    # Independent UI processes must not interleave Windows registration and the native swap.
    report.phase = 'APPLY'
    driver.step = 'installation lock'
    import msvcrt
    base = driver.base
    base.mkdir(parents=True, exist_ok=True)
    with (base/'driver.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            driver.apply(approval)
        finally:
            driver.cleanup()
    if command != 'recover':
        driver.describe_menu(report)
    send('complete', action=command, doctor=report.result(step='complete'))


def main():
    report = stage_doctor.Report()
    try:
        session(report)
        return 0
    except Exception as error:
        journal = None
        if report.phase == 'APPLY':
            try:
                journal = exists(Path(os.environ['LOCALAPPDATA'])/'ContourDrivers/pending.json')
            except OSError:
                pass
        diagnosis = report.result(error, journal=journal)
        send('error', message=diagnosis['advice'], doctor=diagnosis)
        return 1


if __name__ == '__main__':
    sys.exit(main())
