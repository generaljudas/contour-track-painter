"""One-stage transaction coordinator. No downloaded scripts, editor or live overrides."""
import hashlib
import json
import os
import re
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recipe
import source_recipe
from recipe import require
from maintenance import InstalledApps


class OwnershipError(ValueError):
    """A support code identifies the failed check without exposing local paths."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def exists(path):
    """Access denied and disconnected locations cannot prove a file is absent."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def check_merged_tables(path):
    """An empty directory or loose notes cannot provide a mounted game table."""
    code = 'TABLES-UNKNOWN'
    try:
        if not path.lstat().st_file_attributes & 0x400 and path.is_dir():
            files = list(path.iterdir())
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
    raise OwnershipError(code, 'Setup found existing files in “AcrLauncher Merged Tables” that it cannot '
                         'safely combine with this stage. Leave them in place. Choose Copy support code '
                         'and send it to the stage creator.')


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def check_space(items):
    by_drive = {}
    for path, size in items:
        volume = path.resolve().anchor
        by_drive[volume] = by_drive.get(volume, 0)+size
    for volume, size in by_drive.items():
        usage = shutil.disk_usage(volume)
        deficit = size + usage.total//10 + 256*1024**2 - usage.free
        if deficit > 0:
            raise ValueError(f'Free at least {deficit/1e9+.05:.1f} GB on {volume} and retry. '
                             'This keeps 10% free for the game and recovery.')


def game_root():
    from bootstrap import discover, game_info
    choices = set(Path(p).resolve() for p in discover() if Path(p).is_dir())
    require(choices, 'ACR was not found. Install it in Steam or reconnect the game drive.')
    require(len(choices) == 1, 'Multiple ACR copies found. Leave one Steam library connected and retry.')
    return Path(game_info(choices.pop())['game'])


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
    require(not (private & stock) and not (imports-private-stock),
            'Missing or conflicting game packages. Verify the game in Steam.')
    return roles, chunks


def make_plan(game, mods, folder, row):
    import new_stage_install as install
    import stage_management as sm
    import new_stage_menu
    import loading_screens
    roles, chunks = inventory(game, folder, row)
    num = max([80]+[int(p.stem.split('_')[-2]) for p in mods.glob('*_P.utoc')])+1
    stem = f"pakchunk99-ContourMenuLidar{row['stage'][6:]}_{num}_P"
    loading = loading_screens.menu_patch(game, row['level'], photo=row['photo'], clear=True)
    menu = new_stage_menu.build_menu(game, None, folder, stem, row['level'], row['title'],
                                     row['timing_gates_m'], loading=loading, reverse=False)
    chunks[stem], roles[stem] = menu['chunks'], 'menu'
    hashes = {n:f['sha256'] for n, f in row['files'].items()}
    hashes.update({n:sm.digest(folder/n) for n in menu['files']})
    audit = dict(row, new_stage=True, container_roles=roles, container_chunks=chunks,
                 files=list(hashes), file_hashes=hashes, providers=menu['providers'],
                 menu_tables_changed=menu['menu_tables_changed'], menu_row_audit=menu['row_audit'])
    sm.atomic(folder/'audit.json', sm.packed(audit))
    sm.atomic(folder/'project.trackpaint.json', sm.packed(dict(stage=row['stage'], added=[])))
    return install.prepare(folder)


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
        require(path == base or (path in allowed and path.is_dir() and path.resolve() == path),
                'Reconnect the original Contour workspace to recover this installation.')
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
        require(home == home.resolve() and kit == kit.resolve(), 'A driver folder is redirected.')
        self.path = kit/'stage.recipe'
        self.row = source_recipe.inspect(self.path)
        self.stage = self.row['stage']
        import project
        import stage_management as sm
        import new_stage_install as install
        self.sm, self.install = sm, install
        self.game, self.mods = sm.game_context()
        require(self.game.paks == root/'acr/Content/Paks' and self.mods.resolve() == self.mods
                and self.game.build == recipe.BUILD and install.RECEIPT.parent.parent == home,
                'The game or stage folder is redirected. No changes made.')
        self.base = base or home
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
        check = 'WORKSPACE'
        try:
            if (row.get('stage') != self.stage or row.get('level') != self.row['level']
                    or row.get('build') != self.game.build
                    or Path(row['physical_destination']) != self.mods or Path(row['owner']) != owner
                    or not isinstance(row['files'], dict) or not row['files']
                    or not all(sm.private_file(self.stage, name) for name in row['files'])):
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

    def editor_copy(self, row, source):
        """Allow a reviewed upgrade only when the editor and game agree on the entire private set."""
        try:
            receipt = self.install.RECEIPT
            if (Path(row['owner']) != receipt or receipt.parent.resolve() != receipt.parent
                    or exists(receipt.parent/'menu-swap-pending.json') or self.apps.existing(self.stage) is not None
                    or row['build'] != self.game.build or row['level'] != self.row['level']
                    or Path(row['physical_destination']) != self.mods or source.resolve() != source):
                return False
            owner = self.sm.read(self.sm.regular(receipt))
            record = self.sm.read(self.sm.regular(source/'installation.json'))
            if (record['state'] != 'installed' or record['stage'] != self.stage or record['level'] != row['level']
                    or Path(record['source']) != source or Path(record['destination']) != self.mods
                    or Path(owner['destination']) != self.mods or not isinstance(row['files'], dict)):
                return False
            self.sm.complete(row['files'])
            private = {n:h for n,h in owner['files'].items() if self.sm.private_file(self.stage, n)}
            if set(private) != set(row['files']):
                return False
            for name, info in row['files'].items():
                file = self.sm.regular(self.mods/name)
                if info['sha256'] != private[name] or file.stat().st_size != info['bytes']:
                    return False
            return True
        except (KeyError, TypeError, ValueError, OSError, RuntimeError, AttributeError):
            return False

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
            reason = {
                'FILES': 'ACR already has files for this stage. Use the original tool to manage that copy.',
                'OFFLINE': 'Reconnect the drive you used for Contour, then reopen this download.',
                'LOCATION': 'Setup could not verify the original Contour folder.',
                'SETUP': 'Another setup has a record for this stage. Check Windows Installed apps.',
                'RECEIPT': 'An existing Contour installation still has a claim on this stage.',
                'CATALOG': 'Setup could not verify an existing menu entry for this stage.',
                'BUILD': 'Contour still has a saved installation for this stage.',
                'PENDING': 'Finish the interrupted change in the original tool first.',
            }.get(code, 'Setup could not verify the old stage listing.')
            raise OwnershipError(code, reason+' If you need help, choose Copy support code and send it '
                                 'to the stage creator. Leave your files in place.')
        if self.home != self.base and not exists(source/'driver.json'):
            if not self.editor_copy(row, source):
                raise OwnershipError('EDITOR', 'Setup could not verify the old Contour copy. '
                                     'Leave it in place and send the support code to the stage creator.')
            self.editor = row
            return None
        if source.resolve() != source or not (source/'driver.json').is_file():
            raise OwnershipError('SOURCE', 'The original setup record is missing or redirected. '
                                 'Check that you are using the same Windows account. Keep your files and report this code.')
        saved = self.sm.read(self.sm.regular(source/'driver.json'))
        require(saved['stage'] == self.stage, 'Stage ownership changed.')
        return saved

    def check_mods(self, allow_missing=False, check_files=False):
        receipt = self.install.RECEIPT
        owned = self.sm.read(self.sm.regular(receipt))['files'] if receipt.exists() else {}
        for path in self.game.paks.iterdir():
            if path == self.mods:
                continue
            if path.is_dir() or (path.suffix.lower() in self.sm.EXTENSIONS and not re.fullmatch(
                    r'(?:global|pakchunk\d+(?:optional)?-Windows)\.(?:pak|ucas|utoc)', path.name)):
                raise ValueError('Unrecognized game overlay. Nothing was changed. '+path.name)
        if self.mods.exists():
            for path in self.mods.iterdir():
                if path.name.casefold() == 'acrlauncher merged tables':
                    check_merged_tables(path)
                    continue
                if path.is_dir() or (path.suffix.lower() in self.sm.EXTENSIONS and path.name not in owned):
                    raise ValueError('Another mod could conflict with this stage. Nothing was changed. '+path.name)
        for name, sha in owned.items():
            require(Path(name).name == name and (self.sm.MENU_FILE.fullmatch(name) or
                    any(self.sm.private_file(key, name) for key, _, _ in recipe.STAGES.values())))
            file = self.mods/name
            if allow_missing and self.sm.private_file(self.stage, name) and not os.path.lexists(file):
                continue
            require(file.exists(), 'A stage file is missing. Open that stage’s download to repair it.')
            if check_files:
                require(self.sm.digest(self.sm.regular(file)) == sha,
                        'A managed file changed outside this installer. It was left untouched. '+name)
        return owned

    def status(self):
        if self.journal.exists():
            pending = self.sm.read(self.journal)
            require(pending['new']['stage'] == self.stage, 'Complete recovery for '+pending['new']['title']+' first.')
            return ['recover']
        require(not self.sm.pending(), 'Complete the interrupted stage removal before continuing.')
        old = self.current()
        self.check_mods(allow_missing=True)
        entry = self.apps.existing(self.stage)
        if not old:
            require(entry is None, 'A previous Windows entry needs recovery.')
            if self.editor:
                return ['replace']
            require(self.stale_catalog is not None or not self.install._catalog_path(self.stage).exists(),
                    'Another tool owns this stage listing.')
            return ['install']
        require(entry is None or entry == self.apps.command(old), 'The Windows uninstall command changed.')
        if old['version'] < self.record['version']:
            return ['update', 'uninstall']
        if old['version'] == self.record['version']:
            require(old['components']['stage.recipe'] == self.components['stage.recipe'],
                    'A different release uses this version. Use the original installer.')
            return ['repair', 'uninstall']
        return ['uninstall']

    def prepare(self, action):
        require(action in self.status(), 'The stage changed. Open the installer again.')
        self.sm.game_closed()
        if action == 'recover':
            log = self.sm.read(self.journal)
            self.review = dict(action=action, id=fingerprint(log), files=[log['action']+' · '+log['id']])
            return self.review
        self.progress('Verifying the installed stages…')
        owned = self.check_mods(action == 'repair', True)
        old = self.current()
        require((action == 'replace') == (self.editor is not None), 'The stage changed. Reopen setup.')
        if self.editor:
            self.sm._verify_private_packages(self.editor, self.mods)
        if action == 'uninstall':
            plan = self.sm.prepare(self.stage, return_to_stock=True)
            self.review = dict(action=action, id=plan['id'], files=changes(plan), old=old)
            return self.review
        files = self.row['files']
        missing = None
        if action == 'repair':
            require({n:v['sha256'] for n, v in files.items()} ==
                    {n:h for n,h in owned.items() if self.sm.private_file(self.stage,n)})
            missing = [n for n in files if not (self.mods/n).exists()]
        size = sum(files[n]['bytes'] for n in missing) if missing is not None else self.record['bytes']
        backup = old['bytes'] if action == 'update' else 0
        cache = sum((self.kit/name).stat().st_size for name in self.components)
        # The local cook stages a full world cache alongside the six output files,
        # even when only one damaged file will eventually be restored.
        staging = 2*self.record['bytes'] if missing != [] else 0
        if self.editor:
            backup = sum(info['bytes'] for info in self.editor['files'].values())
        check_space([(self.home, staging+backup), (self.base, cache), (self.mods, size)])
        self.progress('Assembling the stage from your game files…')
        self.folder = self.home/'builds'/uuid.uuid4().hex
        require(self.folder.resolve() == self.folder)
        self.folder.mkdir(parents=True)
        source_recipe.reconstruct(self.path, self.folder, self.game, self.row, self.progress, missing)
        self.progress('Checking the stage and Free Practice menu…')
        if action == 'repair':
            self.review = dict(action=action, id=fingerprint([old, missing]), old=old,
                               files=['Restore '+n for n in missing], missing=missing)
        else:
            plan = make_plan(self.game, self.mods, self.folder, self.row)
            require(Path(plan['physical_destination']) == self.mods)
            require(plan['previous_metadata']['registration'] == self.registration,
                    'The stage listing changed. Reopen setup.')
            if action == 'install':
                require(plan['previous_metadata']['catalog'] == self.stale_catalog,
                        'The stage menu changed. Reopen setup.')
            if self.editor:
                require(set(plan['actions']['remove']) <= set(self.editor['files']),
                        'This update would remove unrelated files.')
            self.sm.atomic(self.folder/'driver.json', self.sm.packed(self.record))
            self.review = dict(action=action, id=plan['plan_id'], old=old,
                               files=changes(plan['actions']), stale=self.stale, catalog=self.stale_catalog,
                               editor=self.editor)
        return self.review

    def cleanup(self):
        if self.folder is None or self.journal.exists():
            return
        # Only remove known generated stage files, never project files or user content.
        if self.folder.parent != self.home/'builds' or self.folder.resolve() != self.folder:
            return
        for path in self.folder.iterdir():
            if path.name in self.row['files'] or self.sm.MENU_FILE.fullmatch(path.name):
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
            self.check_mods(True, True)
            for name in review['missing']:
                require(not os.path.lexists(self.mods/name))
                self.sm.copy_atomic(self.folder/name, self.mods/name, self.row['files'][name])
            # Recreate a missing maintenance cache from the same immutable download.
            if self.record == review['old']:
                self.apps.cache(self.record, self.kit)
            self.apps.register(review['old'])

    def apply(self, approval):
        review = self.review
        require(review and approval == review['id'], 'The installation review changed.')
        action = review['action']
        self.sm.game_closed()
        if action == 'recover':
            return self.recover(approval)
        require(self.current() == review['old'] and not self.journal.exists())
        require(self.stale == review.get('stale'), 'The stage listing changed. Reopen setup.')
        require(self.stale_catalog == review.get('catalog'), 'The stage menu changed. Reopen setup.')
        require(self.editor == review.get('editor'), 'The editor installation changed. Reopen setup.')
        if action == 'repair':
            self.repair(review)
            self.cleanup()
            return
        self.check_mods(check_files=True)
        self.progress('Applying the reviewed changes. Keep ACR closed…')
        log = dict(action=action, id=approval, old=review['old'], new=self.record,
                   workspace=str(self.home),
                   source=self.folder.name if self.folder else None)
        if action != 'uninstall':
            self.apps.cache(self.record, self.kit)
        self.sm.atomic(self.journal, self.sm.packed(log))
        try:
            if action == 'uninstall':
                self.sm.apply(approval, approval)
                self.apps.remove(review['old'])
            else:
                result = self.install.apply(self.folder/'install-plan.json', approval)
                require('stage_management_error' not in result, 'Could not register the installed stage.')
                require(self.current() == self.record)
                self.apps.register(self.record)
        except Exception:
            self.recover(fingerprint(log))
            raise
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


def main():
    import application
    import stage_management as sm
    base = Path(os.environ['LOCALAPPDATA'])/'ContourDrivers'
    root = game_root()
    require(base.resolve() == base, 'A driver folder is redirected.')
    home = installation_home(base, root, sm, application.settings().get('workspace'))
    os.environ['CONTOUR_DATA'] = str(home)
    os.environ['CONTOUR_GAME_ROOT'] = str(root)
    os.environ.pop('ACR_STAGE_LAB', None)
    application.configure()
    kit = Path(__file__).resolve().parent
    driver = Driver(kit, home, root, InstalledApps(base), lambda text: send('progress', message=text), base)
    send('ready', actions=driver.status(), title=driver.row['title'], version=driver.row['version'],
         location=str(driver.mods), km=recipe.STAGES[driver.row['slug']][2], size=driver.record['bytes'])
    command = sys.stdin.readline().strip()
    if not command or command == 'cancel':
        return
    try:
        review = driver.prepare(command)
    except Exception:
        driver.cleanup()
        raise
    send('review', action=command, id=review['id'], files=review['files'],
         replace_listing=review.get('stale') is not None)
    approval = sys.stdin.readline().strip()
    if approval == 'cancel' or not approval:
        driver.cancel()
        return
    # Independent UI processes must not interleave Windows registration and the native swap.
    import msvcrt
    base.mkdir(parents=True, exist_ok=True)
    with (base/'driver.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            driver.apply(approval)
        finally:
            driver.cleanup()
    send('complete', action=command)


if __name__ == '__main__':
    try:
        main()
    except OwnershipError as error:
        send('error', message=str(error), ownership=error.code)
        sys.exit(1)
    except Exception as error:
        send('error', message=str(error) or type(error).__name__)
        sys.exit(1)
