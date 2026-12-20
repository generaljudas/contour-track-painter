"""Build the versioned standalone Contour stage service from a verified preview.

Quick Drive consumes this artifact through a process/JSON contract; it never
imports a sibling source checkout or requires the Contour editor to be open.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

from RegisterStageManager import register_service

ROOT = Path(__file__).resolve().parents[1]
VERSION = '1.0.0-preview.8'


def digest(path):
    with Path(path).open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--register-local', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to((ROOT/'dist').resolve()):
        raise ValueError('Choose a new output under the Contour dist folder.')
    base = args.base.resolve(strict=True)
    original = json.loads((base/'PACKAGE-MANIFEST.json').read_bytes())
    for relative, expected in original['files'].items():
        file = (base/relative).resolve(strict=True)
        if not file.is_relative_to(base) or digest(file) != expected:
            raise ValueError('The base preview changed: '+relative)
    output.mkdir(parents=True)
    for relative in original['files']:
        # The service carries the tested engine, runtimes and dependency notices.
        # It has no editor window, WebView profile or generated user/game data.
        path = Path(relative)
        if path.parts[0] in ('runtime','engine','sample-data','docs') or (len(path.parts)==1 and path.suffix=='.py'):
            target=output/path;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(base/path,target)
    for name in ('stage_management.py', 'stage_management_menu.py', 'new_stage_menu.py',
                 'loading_screens.py', 'loading_photo.py'):
        shutil.copyfile(ROOT/'app'/name,output/name)
    shutil.copyfile(ROOT/'LICENSE', output/'LICENSE')
    shutil.copyfile(ROOT/'build/RegisterStageManager.py', output/'RegisterStageManager.py')
    (output/'Register with Quick Drive.cmd').write_text(
        '@echo off\n"%~dp0runtime\\python\\python.exe" -I -B "%~dp0RegisterStageManager.py"\npause\n',
        encoding='ascii')
    provider=dict(format='acr-stage-manager-provider/1',id='contour-lidar',version=VERSION,permanent_uninstall=True,
                  protocol='contour-stage-management/1',python='runtime/python/python.exe',script='stage_management.py')
    (output/'provider.json').write_text(json.dumps(provider,indent=2)+'\n',encoding='utf-8')
    (output/'README.txt').write_text(f'Contour stage-management service {VERSION}\n\nThis is the standalone, versioned backend used by Quick Drive to manage supported Contour LiDAR stage installations. It preserves authoring projects and drafts. Verify the ZIP checksum, extract the whole package to a permanent folder, then run Register with Quick Drive.cmd. The owner must provide their own ACR game installation. No game assets or user projects are included. See the bundled engine provenance, runtime licenses and docs/licensing.md.\n',encoding='utf-8')
    manifest=dict(format='acr-stage-manager-package/1',provider=provider,
                  files={p.relative_to(output).as_posix():digest(p) for p in output.rglob('*') if p.is_file()})
    (output/'SERVICE-MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    if args.register_local:
        register_service(output)
    print(json.dumps(dict(output=str(output),files=len(manifest['files']),
                         manifest_sha256=digest(output/'SERVICE-MANIFEST.json'))))


if __name__=='__main__':main()
