"""Native first-run setup backend; no game-directory writes or developer tools."""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path
from application import APP, PROFILE, SETTINGS, settings

SUPPORTED_BUILD = '26756580'


def game_info(folder):
    folder = Path(folder).resolve(strict=True)
    manifest = folder.parent.parent / 'appmanifest_3917090.acf'
    if not manifest.is_file() or not (folder/'acr/Content/Paks').is_dir():
        raise ValueError('Choose the Assetto Corsa Rally installation inside a Steam library.')
    fields = dict(re.findall(r'"(\w+)"\s+"([^"]*)"', manifest.read_text(encoding='utf-8-sig')))
    if fields.get('appid') != '3917090' or fields.get('installdir', '').casefold() != folder.name.casefold():
        raise ValueError('The Steam manifest does not match this game folder.')
    if fields.get('buildid') != SUPPORTED_BUILD:
        raise ValueError('This Contour preview supports ACR build '+SUPPORTED_BUILD+'. Found '+str(fields.get('buildid'))+'.')
    return dict(game=str(folder), build=fields['buildid'])


def steam_roots():
    """Bounded hints only. Never search a drive recursively for game or mod files."""
    try:
        import winreg
        for hive, key, name in [(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                                (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamExe'),
                                (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath'),
                                (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')]:
            try:
                with winreg.OpenKey(hive, key) as handle:
                    value = winreg.QueryValueEx(handle, name)[0]
                    if isinstance(value, str):
                        path = Path(os.path.expandvars(value.strip('" ')))
                        yield path.parent if name == 'SteamExe' else path
            except (OSError, ValueError):
                pass
    except ImportError:
        pass
    for key in ('ProgramFiles(x86)', 'ProgramFiles', 'ProgramW6432'):
        if os.environ.get(key):
            yield Path(os.environ[key])/'Steam'
    if os.name == 'nt' and hasattr(os, 'listdrives'):
        import ctypes
        try:
            drives = os.listdrives()
        except OSError:
            return
        for drive in drives:
            if ctypes.windll.kernel32.GetDriveTypeW(drive) == 3:  # Local fixed disks only.
                for name in ('SteamLibrary', 'Steam', 'Games/Steam'):
                    yield Path(drive)/name


def _local(path):
    return path.is_absolute() and not path.drive.startswith('\\\\') and '\0' not in str(path)


def discover():
    roots = dict.fromkeys(root for root in steam_roots() if _local(root))
    for root in list(roots):
        for file in (root/'steamapps/libraryfolders.vdf', root/'config/libraryfolders.vdf'):
            try:
                text = file.read_text(encoding='utf-8-sig')
            except (OSError, UnicodeError, ValueError):
                continue
            # Modern VDF stores "path" values, older clients use numbered strings.
            for value in re.findall(r'"(?:path|[0-9]+)"[ \t]+"([^"\r\n]+)"', text, re.I):
                library = Path(value.replace('\\\\', '\\'))
                if _local(library) and '..' not in library.parts:
                    roots[library] = None
    candidates = []
    for root in roots:
        manifest = root/'steamapps/appmanifest_3917090.acf'
        try:
            fields = dict(re.findall(r'"(\w+)"\s+"([^"]*)"', manifest.read_text(encoding='utf-8-sig')))
        except (OSError, UnicodeError, ValueError):
            continue
        name = fields.get('installdir', '')
        if name and name not in ('.', '..') and not re.search(r'[\\/:*\x00-\x1f\x7f?<>|]', name):
            candidates.append(str(root/'steamapps/common'/name))
    return candidates


def mod_destination(mods):
    """Inspect the Steam path without creating the mod folder or following a broken link."""
    parent = mods.parent.resolve(strict=True)
    try:
        mods.lstat()
    except FileNotFoundError:
        physical = parent / mods.name
    else:
        try:
            physical = mods.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError('ACR’s mods folder points to an unavailable location. Reconnect its drive or repair the folder link, then reopen Contour.') from exc
        if not stat.S_ISDIR(physical.stat().st_mode):
            raise ValueError('ACR’s mods location is occupied by a file. Move the file out of the way and reopen Contour.')
    if physical == physical.parent or physical == parent or physical in parent.parents:
        raise ValueError('ACR’s mods folder points to a parent of the game files. Use a separate mods folder.')
    return parent / mods.name, physical


def approved_mod_directory(mapping, mods, physical, build):
    return (isinstance(mapping, dict) and mapping.get('state') == 'active'
            and mapping.get('build') == build
            and isinstance(mapping.get('logical_path'), str) and Path(mapping['logical_path']) == mods.absolute()
            and isinstance(mapping.get('physical_path'), str) and Path(mapping['physical_path']) == physical)


def legacy_mod_directory(file):
    try:
        return json.loads(file.read_bytes())
    except (OSError, ValueError):
        return None


def setup_mod_directory(info, work, saved, approved_target=None):
    mods = Path(info['game']) / 'acr/Content/Paks/~mods'
    _, physical = mod_destination(mods)
    if approved_target is not None and Path(approved_target) != physical:
        raise ValueError('The ACR mods destination changed. Check setup again to review the current folder.')
    if physical == mods:
        return {}
    if any(physical == folder or physical in folder.parents or folder in physical.parents
           for folder in (work, APP, PROFILE.resolve())):
        raise ValueError('ACR’s redirected mods folder must be separate from the Contour app and workspace.')
    previous_work = Path(saved.get('workspace') or work)
    known = [saved.get('mod_directory')]
    for folder in dict.fromkeys((work, previous_work)):
        known.append(legacy_mod_directory(folder/'engine-state/ssd-mods.json'))
    if approved_target is None and not any(approved_mod_directory(mapping, mods, physical, info['build']) for mapping in known):
        return {'link_confirmation': str(physical), 'mod_path': str(mods)}
    return {'mod_directory': dict(logical_path=str(mods), physical_path=str(physical),
                                  build=info['build'], state='active')}


def configure(game, workspace, persist=True, approved_target=None):
    info = game_info(game)
    requested = Path(workspace).absolute()
    for parent in (requested, *requested.parents):
        if parent.is_symlink() or getattr(parent, 'is_junction', lambda: False)():
            raise ValueError('Select a direct workspace folder rather than a directory link.')
    work = requested.resolve()
    game_path = Path(info['game'])
    if work == game_path or work in game_path.parents or game_path in work.parents:
        raise ValueError('Keep Contour projects and builds in a separate folder outside ACR.')
    if work == APP or APP in work.parents or work in APP.parents:
        raise ValueError('Keep your workspace separate from the replaceable Contour app folder.')
    link = setup_mod_directory(info, work, settings(), approved_target)
    if 'link_confirmation' in link:
        return link
    work.mkdir(parents=True, exist_ok=True)
    probe = work/('.contour-write-check-'+str(os.getpid()))
    created=False
    try:
        with probe.open('x') as out:
            created=True
            out.write('Contour workspace write check')
    finally:
        if created and probe.exists():
            probe.unlink()
    usage = shutil.disk_usage(work)
    if usage.free < max(2*1024**3, usage.total//10):
        raise ValueError('Choose a workspace with at least 2 GiB and 10% of its drive free. Track builds may require more.')
    result = dict(info, workspace=str(work), format='contour-setup/1', **link)
    if persist:
        PROFILE.mkdir(parents=True, exist_ok=True)
        temp = SETTINGS.with_suffix('.tmp')
        temp.write_text(json.dumps(result, indent=2), encoding='utf-8')
        os.replace(temp, SETTINGS)
    return result


def status():
    saved = settings()
    result = dict(saved, candidates=discover(), workspace=saved.get('workspace', str(PROFILE/'Workspace')), ready=False)
    if saved.get('game'):
        try:
            info = game_info(saved['game'])
            if not saved.get('workspace') or not Path(saved['workspace']).is_dir():
                raise ValueError('Contour could not find your saved workspace. Reconnect its drive or choose the folder that holds your projects.')
            link = setup_mod_directory(info, Path(result['workspace']), saved)
            result['ready'] = 'link_confirmation' not in link
            if not result['ready']:
                result['error'] = 'ACR uses a redirected mods folder. Check setup to review where Contour will install stages.'
        except (ValueError, OSError) as exc:
            result['error'] = str(exc)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['status', 'configure'])
    parser.add_argument('--game')
    parser.add_argument('--workspace')
    parser.add_argument('--approve-mod-target')
    args = parser.parse_args()
    try:
        print(json.dumps(status() if args.action == 'status' else configure(
            args.game, args.workspace, approved_target=args.approve_mod_target)))
    except Exception as exc:
        print(json.dumps({'error': str(exc)}))
        raise SystemExit(1)
