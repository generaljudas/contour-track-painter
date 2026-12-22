"""Stage Doctor. Only fixed labels, bounded counts and shipped code locations leave this module."""
import hashlib
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import recipe

# One source of driver instructions for both the first error and the full report.
HELP = {
    'ZIP-VERIFY': 'The local ZIP failed verification. No stage was installed. Copy this report for help.',
    'ZIP-EXISTS': 'A different ZIP already exists. Move it out of %LOCALAPPDATA%\\ContourDrivers\\Exports and try again.',
    'MENU-READ': 'Setup could not read the actual stage list. Leave your files in place and send this report.',
    'MENU-INPUT-READ': 'Setup couldn’t verify a mod’s menu. New stage with ACR Launcher? Use ACRLauncher Edition. Already installed? Keep your mods and send this report.',
    'MENU-TIE': 'Two packages have equal priority for the same stage table. Leave both in place and send this report.',
    'MENU-OWNER': 'Setup cannot identify who manages the combined stage list. Do not force a refresh. Send this report.',
    'MENU-EXTERNAL': 'Another mod supplies the stage list without a supported merge. Setup will keep it intact. Send this report.',
    'MENU-LOSS': 'This change could hide existing stages. Leave your mods in place and send this report.',
    'MENU-CONTENT': 'A stage is missing its world, loading photo or local menu entry. Choose Verify and repair if offered, or send this report.',
    'MENU-LINK': 'Setup could not verify the stage links in the new menu. Keep your files and send this report.',
    'LAUNCHER-RUNNING': 'Close ACR Launcher and reopen this download. Start ACR Launcher again after Setup finishes.',
    'LAUNCHER-CHECK': 'Setup could not check whether ACR Launcher is closed. Close it and try again.',
    'LAUNCHER-INDEX': 'Setup could not read a mod’s package index. Leave your files in place and send this report.',
    'LAUNCHER-PAK': 'Setup found a standalone PAK without a readable game index. Keep it in place and send this report.',
    'LAUNCHER-PAK-TABLE': 'A standalone PAK contains a stage menu ACR Launcher cannot combine. Keep it in place and send this report.',
    'LAUNCHER-MERGE-MIXED': 'An unfamiliar package in the launcher’s combined menu contains non-table assets. Leave it in place and send this report.',
    'LAUNCHER-MERGE-MULTIPLE': 'Setup found multiple packages in the combined menu folder. Leave them in place and send this report.',
    'LAUNCHER-INCOMPLETE': 'Setup found an incomplete or unsupported mod package. Leave it in place and send this report.',
    'LAUNCHER-MERGE': 'Setup found a map in the launcher’s combined menu. Leave it in place and send this report.',
    'LAUNCHER-MERGE-EMPTY': 'The launcher package has no recognized tables. Leave it in place and send this report.',
    'LAUNCHER-DUPLICATE': 'Another package contains files for a Contour stage. Leave it in place and send this report.',
    'LAUNCHER-PRIORITY': 'Another stage menu could override ACR Launcher’s combined menu. Leave your files in place and send this report.',
    'LAUNCHER-LINK': 'Setup cannot safely check a linked mod folder or file. Leave it in place and send this report.',
    'LAUNCHER-ACCESS': 'Windows could not read a mod folder. Close ACR Launcher and retry. Keep your files in place.',
    'LAUNCHER-DISABLED': 'ACR Launcher has a disabled Contour package. Setup stopped to avoid a duplicate. Send this report.',
    'LAUNCHER-MOVED': 'A Contour package was found outside its managed group. Keep your files in place and send this report.',
    'LAUNCHER-CHANGED': 'The mod list changed during review. Close ACR Launcher and reopen Setup to review the changes again.',
    'STEAM-NONE': 'Setup could not find ACR. Reconnect the game drive or choose the game folder from your Steam library.',
    'STEAM-FILES': 'Stock ACR archives are missing, empty or inaccessible. Verify installed files in Steam or choose another ACR folder.',
    'STOCK-SCENERY': 'The stock ACR archives lack a scenery asset used by this stage. Verify installed files in Steam and retry. Leave mods in place.',
    'STEAM-MULTIPLE': 'More than one compatible ACR installation was found. Choose the game folder you use in Steam.',
    'STEAM-MANIFEST': 'Setup could not confirm this Steam installation. Choose the ACR folder under steamapps\\common or verify the game in Steam.',
    'STEAM-BUILD': 'This download needs ACR build '+recipe.BUILD+'. Check the download page for a compatible edition.',
    'RUNNING': 'Close ACR and wait for Steam to show Play before trying again.',
    'GAME-CHECK': 'Setup could not check whether ACR is closed. Close ACR and restart Setup.',
    'REDIRECT': 'Setup cannot verify a redirected folder. Reconnect the original drive and retry.',
    'RECORD': 'The saved stage record is incomplete. Keep your files and send this report.',
    'GAME': 'This stage was installed in another game folder. Reconnect the original Steam library.',
    'SOURCE': 'The saved build location is missing or unexpected. Check the original Windows account and drive.',
    'LIST-EMPTY': 'An earlier Contour entry lists no files for this stage. Please leave your files in place and send this report.',
    'LIST-INVALID': 'Setup cannot read the list of files for an earlier copy of this stage. Leave your files in place and send this report.',
    'WORLD': 'The saved listing refers to a different stage. Leave it in place and send this report.',
    'OLD-BUILD': 'The saved listing is for a different ACR build. Check for a compatible stage download.',
    'OWNER-PATH': 'The saved receipt location does not match the original workspace. Keep the files and send this report.',
    'FILE-SET': 'The old listing includes unrelated or incomplete game packages. Keep the files and send this report.',
    'LOCATION': 'Setup cannot verify the original Contour folder. Reconnect the original drive.',
    'OFFLINE': 'The recorded Contour workspace or its receipt is unavailable. Reconnect the original drive and retry.',
    'SETUP': 'Another setup has an installation record. Look for this stage in Windows Installed apps.',
    'FILES': 'Another Contour workspace still has stage files in ACR. Leave them in place and send this report.',
    'CATALOG': 'Setup cannot verify an existing menu entry. Leave the menu in place and send this report.',
    'RECEIPT': 'An installation receipt still claims the stage or points to another game. Keep your files and send this report.',
    'PENDING': 'A menu change was interrupted. Finish recovery in the original tool first.',
    'BUILD': 'Another workspace has a saved build for this stage. Keep your projects and send this report.',
    'EDITOR-OWNER': 'The editor receipt or Windows entry does not match this installation. Keep the files and send this report.',
    'EDITOR-BUILD': 'The saved editor build does not match the installation. Keep it in place and send this report.',
    'EDITOR-FILES': 'The installed editor files no longer match their receipt. Keep your files and send this report.',
    'TABLES-PACKAGES': 'Setup found game files that may change the same menu. Leave them in place and send this report.',
    'TABLES-NESTED': 'Setup found a folder inside the menu folder and could not verify its contents. Leave it in place and send this report.',
    'TABLES-ACCESS': 'Setup could not read the menu folder. Close other tools and try again.',
    'TABLES-UNKNOWN': 'Setup could not verify the menu folder or its contents. Leave it in place and send this report.',
    'OVERLAY': 'Setup found another game package or folder outside the mods folder. Leave it in place and send this report.',
    'MOD-FOLDER': 'Setup found an unrecognized folder alongside the stages. Leave it in place and send this report.',
    'MOD-PACKAGE': 'Another game package could change the same stage or menu. Leave it in place and send this report.',
    'MANAGED-NAME': 'A receipt lists files outside the supported stages. Leave them in place and send this report.',
    'MISSING': 'See Missing managed files in Stage Doctor. Open the listed stage’s original installer and choose Verify and repair if offered.',
    'MISSING-MENU': 'A shared stage menu file is missing. Leave your files in place and send this report. Verify and repair cannot restore the shared menu.',
    'CHANGED': 'A managed file failed its integrity check. Keep the file and send this report.',
    'RECOVER-OTHER': 'A different stage needs recovery. Open that stage’s installer and choose Recover first.',
    'REMOVAL': 'An interrupted removal needs recovery. Finish it in the tool that started it.',
    'WINDOWS-ENTRY': 'A Windows maintenance entry already exists. Open the stage in Installed apps or send this report.',
    'WINDOWS-COMMAND': 'The Windows maintenance command changed. Leave the entry in place and send this report.',
    'VERSION': 'An installed stage uses a different recipe for the same edition. Use its original download.',
    'DEPENDENCIES': 'The stage needs game content that could not be verified. Check ACR files in Steam and retry.',
    'REBUILD': 'The local stage build stopped. Check ACR files in Steam and retry. If it repeats, send the report.',
    'TEMP-CLEANUP': 'Windows could not clear temporary build files. Close Setup, wait a moment and try again. If it repeats, leave files in place and send the report.',
    'STAGE-ENTRY': 'Setup could not confirm the new stage listing. Keep ACR closed and check recovery.',
    'REPAIR-SET': 'The installed files differ from the expected edition. Use the download that installed this stage.',
    'SPACE': 'Free the additional space shown in Stage Doctor and reopen Setup. Temporary files and the safety reserve count too.',
    'BUSY': 'Another setup may still be working. Close other setup windows and try again.',
    'ACCESS': 'Windows denied access. Close other tools using the files. Keep Windows security enabled and retry.',
    'FULL': 'Windows ran out of space. Free space for the game and temporary files, then retry.',
    'STALE': 'The installation changed during review. Reopen Setup and review the new changes.',
    'LOCAL-VERIFY': 'The rebuilt stage did not match this download. Verify ACR in Steam and retry with a fresh download.',
    'REGISTER': 'Windows could not finish registering the stage. Keep ACR closed and check recovery.',
    'RECOVERY': 'Recovery could not finish. Keep ACR closed, leave the files in place and send this report.',
    'UNKNOWN': 'Setup hit an unexpected problem. Leave your files in place and send the report so we can trace the failed step.',
}


class Issue(ValueError):
    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or HELP[code])


def check(condition, code, message=None):
    if not condition:
        raise Issue(code, message)


def error_code(error):
    if isinstance(error, Issue) and error.code in HELP:
        return error.code
    if getattr(error, 'winerror', None) in (32, 33):
        return 'BUSY'
    if getattr(error, 'winerror', None) in (39, 112) or getattr(error, 'errno', None) == 28:
        return 'FULL'
    if isinstance(error, PermissionError):
        return 'ACCESS'
    if isinstance(error, RuntimeError) and str(error) == 'Close ACR before changing installed mod files':
        return 'RUNNING'
    return 'UNKNOWN'


SITES = ('launcher_zip.py', 'worker.py', 'stage_doctor.py', 'launcher_compat.py', 'menu_audit.py', 'recipe.py', 'maintenance.py', 'source_recipe.py',
         'bootstrap.py', 'stage_management.py', 'new_stage_install.py', 'new_stage_menu.py',
         'application.py', 'deployment.py', 'loading_screens.py', 'new_stage_cook.py',
         'crowd_banks.py', 'dressing_cells.py', 'dressing_layout.py', 'stage_dressing.py')


def source_location(error):
    frame = error.__traceback__
    site = None
    while frame:
        filename = Path(frame.tb_frame.f_code.co_filename).name
        if filename in SITES and filename != 'stage_doctor.py':
            site = (filename, frame.tb_lineno)
        frame = frame.tb_next
    return site


class BuildFailure(Issue):
    """Only accept a source module and line from the child. Its logs can contain personal paths."""
    def __init__(self, last):
        super().__init__('REBUILD')
        self.site = None
        parts = last.split()
        if (len(parts) == 3 and parts[0] == 'doctor-site' and parts[1] in SITES
                and parts[2].isascii() and parts[2].isdigit() and len(parts[2]) <= 6):
            self.site = (parts[1], int(parts[2]))


def origin(error):
    # Never format an exception, extract locals, or emit absolute traceback filenames.
    kind = next((cls.__name__ for cls in (Issue, json.JSONDecodeError, PermissionError,
                 FileNotFoundError, OSError, KeyError, ValueError, RuntimeError,
                 TypeError, AttributeError, subprocess.SubprocessError) if isinstance(error, cls)), 'Exception')
    number = getattr(error, 'winerror', None)
    if type(number) is int and 0 <= number <= 0xffffffff:
        kind += ' win32='+str(number)
    location = (error.site if isinstance(error, BuildFailure) else None) or source_location(error)
    return kind+(' %s line %d' % location if location else '')


def capacity(items):
    """Use the very same volume grouping and reserve for preview and enforcement."""
    volumes = {}
    for label, path, count in items:
        drive = path.resolve().anchor
        names, total = volumes.get(drive, ([], 0))
        volumes[drive] = (names+[label], total+count)
    for drive, (names, total) in volumes.items():
        space = shutil.disk_usage(drive)
        required = total + min(space.total//10, 5*1024**3) + 256*1024**2
        yield ' + '.join(names), required, space.free


def gb(size):
    return f'{math.ceil(size/1e8)/10:.1f} GB'


class Report:
    """Snapshot taken before any transaction. Diagnostic failures never authorize changes."""
    def __init__(self):
        self.step = 'startup'
        self.facts = []
        self.findings = {}
        self.menu_risk = False
        self.menu = []
        self.menu_state = 'unverified'
        self.phase = 'OPEN'
        self.action = 'open'
        self.installation = ''
        self.edition = None

    def issue(self, code, evidence=''):
        if code not in HELP:
            code = 'UNKNOWN'
        self.findings.setdefault(code, evidence)

    def probe(self, label, function, fallback='UNKNOWN'):
        try:
            return function()
        except Exception as error:
            code = error_code(error)
            self.issue(code if code != 'UNKNOWN' else fallback, label+' / '+origin(error))
            self.facts.append(label+' — could not finish')
            return None

    def profile(self, sm, base):
        def stages():
            rows = sm.registry()['stages']
            for slug, (key, _, _) in recipe.STAGES.items():
                row = rows.get(key)
                state = 'no listing'
                if row is not None:
                    state = 'invalid record'
                    if isinstance(row, dict) and row.get('state') == 'uninstalled':
                        state = 'removed'
                    elif isinstance(row, dict) and row.get('state') == 'installed':
                        where = Path(row['workspace']) if isinstance(row.get('workspace'), str) else None
                        state = ('setup' if where == base else 'default editor' if where == sm.profile()/'Workspace'
                                 else 'other workspace' if where else 'missing workspace')
                self.facts.append(slug+' — '+state)
        self.probe('Stage listings', stages, 'RECORD')

        def journal():
            pending = base/'pending.json'
            if not os.path.lexists(pending):
                self.facts.append('Setup recovery — no pending change')
                return
            row = sm.read(sm.regular(pending))['new']
            slug = next((s for s, (key, _, _) in recipe.STAGES.items() if row['stage'] == key), 'unknown stage')
            self.facts.append('Setup recovery — pending for '+slug)
        self.probe('Setup recovery', journal, 'RECOVERY')

    def scan(self, driver):
        """Independent probes. A bad listing must not hide a second mod conflict."""
        self.facts.append('Working folder — '+('driver' if driver.home == driver.base else 'editor'))
        def closed():
            driver.sm.game_closed()
            self.facts.append('ACR — closed at check')
        self.probe('ACR process', closed, 'GAME-CHECK')
        pending = self.probe('Removal recovery', driver.sm.pending, 'RECOVERY')
        if pending:
            self.issue('REMOVAL')
        current = self.probe('Stage ownership', driver.current)
        if isinstance(current, dict) and current:
            version = current.get('version')
            self.installation = 'setup'
            self.edition = version if type(version) is int and 0 < version < 10000 else None
            self.facts.append('Installed edition — '+(str(version) if type(version) is int and 0 < version < 10000 else 'unknown'))
        elif driver.editor:
            self.installation = 'editor'
            self.facts.append('Editor record — matches this stage')
        elif driver.stale:
            self.facts.append('Inactive listing — replacement requires review')
        def windows():
            entry = driver.apps.existing(driver.stage)
            self.facts.append('Windows maintenance entry — '+('present' if entry is not None else 'absent'))
            if entry is not None and current and entry != driver.apps.command(current):
                self.issue('WINDOWS-COMMAND')
            elif entry is not None and not current:
                self.issue('WINDOWS-ENTRY')
        self.probe('Windows entry', windows, 'WINDOWS-ENTRY')
        owned = self.probe('Game files', lambda: driver.check_mods(True, report=self))
        if owned is not None:
            self.facts.append('Managed files — '+str(len(owned))+' listed. Opening checks do not verify hashes.')
        def space():
            if driver.journal.exists():
                self.facts.append('Space — deferred until recovery')
                return
            action = 'install'
            size, backup = driver.record['bytes'], 0
            if current:
                if current['version'] > driver.record['version']:
                    self.facts.append('Space — newer edition installed. Removal uses a separate check.')
                    return
                if current['version'] == driver.record['version']:
                    action = 'repair'
                    size = sum(v['bytes'] for name,v in driver.row['files'].items()
                               if not os.path.lexists(driver.mods/name))
                else:
                    action, backup = 'update', current['bytes']
            if driver.editor:
                action = 'editor update'
                backup = sum(f['bytes'] for f in driver.editor['files'].values())
            for label, needed, free in capacity(driver.space_items(size, backup)):
                short = max(0, needed-free)
                self.facts.append('Space for '+action+' ('+label+') — '+
                                  ('free another '+gb(short)+' (need '+gb(needed)+' including reserve, have '+gb(free)+')'
                                   if short else 'enough including reserve'))
                if short:
                    self.issue('SPACE')
        self.probe('Space estimate', space)

    def result(self, error=None, step=None, journal=None):
        issues = dict(self.findings)
        failure = ''
        if error is not None:
            code = error_code(error)
            if code == 'UNKNOWN':
                if self.step.startswith('rollback') or self.step == 'recovery':
                    code = 'RECOVERY'
                elif self.step.startswith('Windows registration'):
                    code = 'REGISTER'
                elif self.step == 'installation lock':
                    code = 'BUSY'
            failure = origin(error.__cause__ if code == 'TEMP-CLEANUP' and error.__cause__ else error)
            evidence = issues.pop(code, '')
            issues = {code: evidence, **issues}
            if 'TEMP-CLEANUP' in getattr(error, '__notes__', ()):
                issues.setdefault('TEMP-CLEANUP', '')
        lines = ['Stage Doctor / 1', 'Step — '+(step or self.step)+' / '+self.phase+
                 (' / '+self.action if self.action != 'open' else '')]
        if failure and failure != 'Issue':
            lines.append('Source — '+failure)
        if self.phase == 'APPLY':
            lines.append('Recovery marker after attempt — '+('pending' if journal else 'absent' if journal is False else 'unknown'))
        first, labels = '', []
        for index, (finding, evidence) in enumerate(issues.items()):
            phase = self.phase if error is not None and (index == 0 or finding == 'TEMP-CLEANUP') else 'OPEN'
            label = finding
            if finding == 'UNKNOWN':
                # Group repeat faults by code site and operation, never by exception text or local state.
                signature = (self.step+' / '+(evidence or failure)).encode()
                label += '-'+hashlib.sha256(signature).hexdigest()[:8].upper()
            first = first or label
            labels.append(label+'-'+phase)
            lines.append(labels[-1]+(' ('+evidence+')' if evidence else ''))
            lines.append(HELP[finding])
        if self.menu_risk:
            lines.append('MENU-WARNING — The stage list may be incomplete. Leave your mods in place and send this report.')
        elif not issues:
            lines.append('No issues detected in the checks performed.')
        lines += ['', 'Opening checks']+self.facts
        if not self.facts:
            lines.append('Checks unavailable. Setup stopped before inspection.')
        if self.menu:
            lines += ['', 'Menu check — '+self.menu_state]+self.menu
        return dict(menu_state=self.menu_state, installation=self.installation, installed_edition=self.edition,
                    report='\n'.join(lines), issues=len(issues), phase=self.phase, labels=labels,
                    code=first, advice=HELP[next(iter(issues))] if issues else '')
