"""Native first-run setup backend; no game-directory writes or developer tools."""
import argparse
import hashlib
import json
import os
import re
import shutil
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


def discover():
    roots = []
    try:
        import winreg
        for hive, key, name in [(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                                (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')]:
            try:
                with winreg.OpenKey(hive, key) as handle:
                    roots.append(Path(winreg.QueryValueEx(handle, name)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    for root in list(roots):
        file = root/'steamapps/libraryfolders.vdf'
        if file.is_file():
            roots.extend(Path(p.replace('\\\\', '\\')) for p in re.findall(r'"path"\s+"([^"]+)"', file.read_text(encoding='utf-8-sig')))
    candidates = []
    for root in dict.fromkeys(roots):
        manifest = root/'steamapps/appmanifest_3917090.acf'
        if manifest.is_file():
            fields = dict(re.findall(r'"(\w+)"\s+"([^"]*)"', manifest.read_text(encoding='utf-8-sig')))
            candidates.append(str(root/'steamapps/common'/fields.get('installdir', 'Assetto Corsa Rally')))
    return candidates


def configure(game, workspace, persist=True):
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
    result = dict(info, workspace=str(work), format='contour-setup/1')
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
            game_info(saved['game'])
            result['ready'] = True
        except (ValueError, OSError) as exc:
            result['error'] = str(exc)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['status', 'configure'])
    parser.add_argument('--game')
    parser.add_argument('--workspace')
    args = parser.parse_args()
    try:
        print(json.dumps(status() if args.action == 'status' else configure(args.game, args.workspace)))
    except Exception as exc:
        print(json.dumps({'error': str(exc)}))
        raise SystemExit(1)
