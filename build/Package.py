"""Assemble a portable Windows release from pinned, prepared inputs.

Build-time Python/Git/SDK inputs are never required on a player's machine.
No downloads, installers, game writes, user profiles or cooked tracks are used.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.3.30'
REMIX_PIN = '36bb09ed3487b1b52a5954679dfe27072a34e3c9'
WASM_HASH = 'be3ceea0fc7b4a9ea24715781ea55de9645964a8f2347a1b06c0c859a2eb4bcd'


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def tree(source, target):
    shutil.copytree(source, target, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'tests', 'test', '.git', '.local'))


GUIDES = (
    'getting-started.md', 'beta.md', 'integration.md', 'driver-view.md',
    'loading-screens.md', 'collaboration.md', 'preview-0.2.md', 'research-greece-fill.md', 'landmarks.md',
    'licensing.md', 'survey-review.md', 'starter-road-workflow.md', 'forest-autofill-drive-review.md',
    'forest-pavement.md', 'forest-pavement-render.md', 'continuous-ground.md', 'desert-autofill.md',
    'roadmap.md', 'wizard-roadmap.md',
)
REPO = 'https://github.com/generaljudas/contour-track-painter/blob/main/'
ONLINE_GUIDES = ('architecture.md', 'development.md', 'engineering.md', 'status.md',
                 'stage-performance/', 'surveyed-sand-study.md', 'welsh-forest.md', 'editor-workflows.md')


def write_guides(output):
    """Use local links for shipped guides and GitHub for source-only references."""
    guides = output/'docs'
    guides.mkdir()
    for name in GUIDES:
        text = (ROOT/'docs'/name).read_text(encoding='utf-8')
        text = text.replace('(../app/test_', '('+REPO+'app/test_')
        text = text.replace('(../app/', '(../')
        for prefix in ('../CONTRIBUTING.md', '../driver/', '../build/'):
            text = text.replace('('+prefix, '('+REPO+prefix[3:])
        for prefix in ONLINE_GUIDES:
            text = text.replace('('+prefix, '('+REPO+'docs/'+prefix)
        (guides/name).write_text(text, encoding='utf-8')
    for name in ('README.md', 'AUTOMATION.md', 'LIDAR-ALPHA.md'):
        path = output/name
        text = path.read_text(encoding='utf-8')
        for guide in ONLINE_GUIDES:
            text = text.replace('(../docs/'+guide, '('+REPO+'docs/'+guide)
        text = text.replace('(../AGENTS.md', '('+REPO+'AGENTS.md')
        path.write_text(text.replace('../docs/', 'docs/'), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('python-base', 'site-packages', 'node', 'webview-sdk', 'upstream', 'decoder-archive'):
        parser.add_argument('--'+name, required=True, type=Path)
    parser.add_argument('--node-license', type=Path)
    parser.add_argument('--wizard', action=argparse.BooleanOptionalAction, default=True,
                        help='Include the Contour Wizard preview engine (default on)')
    parser.add_argument('--output', type=Path, default=ROOT/'dist'/('Contour-'+VERSION+'-windows'))
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise ValueError('Choose a new output folder; existing previews are never replaced.')
    if not output.is_relative_to((ROOT/'dist').resolve()):
        raise ValueError("Keep package output inside this repository's ignored dist directory.")
    revision = subprocess.check_output(['git', '-C', str(args.upstream), 'rev-parse', 'HEAD'], text=True).strip()
    dirty = subprocess.check_output(['git', '-C', str(args.upstream), 'status', '--porcelain', '--', 'stagegen'], text=True).strip()
    if revision != REMIX_PIN or dirty:
        raise ValueError('Use the pinned, unmodified ACR Remixer source.')
    # Build the desktop host without starting it.
    subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File',
                    str(ROOT/'build/BuildHost.ps1'), '-WebView2Sdk', str(args.webview_sdk),
                    '-OutputDirectory', str(output), *(['-Wizard'] if args.wizard else [])], check=True)
    if args.wizard:
        copy(ROOT/'helper/runtime/node_modules/@jitl/quickjs-singlefile-cjs-release-sync/LICENSE',
             output/'Contour-Wizard-LICENSE.txt')
        if digest(output/'ui/feature_engine.js') != digest(ROOT/'.local/feature_engine.js'):
            raise ValueError('Wizard runtime copy failed.')
    copy(ROOT/'LICENSE', output/'LICENSE')
    tree(ROOT/'app/sample-data', output/'sample-data')
    for row in json.loads((output/'sample-data/showcases/catalog.json').read_bytes()):
        base = output/'sample-data/showcases'
        if 'photo' in row and digest(base/(row['photo']+'.png')) != row['photo_sha256']:
            raise ValueError('The showcase loading photograph changed.')
        specs = [row[field] for field in ('survey', 'layout', 'placements', 'hillside') if field in row]
        if 'previous' in row:
            specs.append(row['previous']['layout'])
        for spec in specs:
            names = ([spec['file']+'.'+str(i) for i in range(spec['parts'])]
                     if 'parts' in spec else [spec['file']])
            check = hashlib.sha256()
            for name in names:
                check.update((base/name).read_bytes())
            if check.hexdigest() != spec['sha256']:
                raise ValueError('Damaged showcase input: '+spec['file'])
    write_guides(output)
    engine = output/'engine'
    tree(ROOT/'app/engine', engine)
    copy(args.upstream/'stagegen/build/empty_mod.pak', engine/'remixer/stagegen/build/empty_mod.pak')
    # The upstream empty Pak stub is a code dependency, not a cooked game stage.
    import base64
    import re
    import tarfile
    archive_hash = hashlib.sha512(args.decoder_archive.read_bytes()).hexdigest()
    if archive_hash != '13093e5606b69bd9e2146579a93fb810a7c19c51104907e74dd3964a59d07290c1d8e01d93b4e94477caab12d22e10ca4632a3c3d47eb0694eade596f00051d0':
        raise ValueError('The decoder archive does not match its pinned SHA-512.')
    with tarfile.open(args.decoder_archive) as archive:
        loader = archive.extractfile('package/build/ooz.js').read()
        wasm = base64.b64decode(re.search(rb'AGFzbQ[A-Za-z0-9+/=]+', loader)[0])
    if hashlib.sha256(wasm).hexdigest() != WASM_HASH:
        raise ValueError('Unexpected decoder bytes.')
    wasm_file = engine/'.local/research/ooz.wasm'
    wasm_file.parent.mkdir(parents=True);wasm_file.write_bytes(wasm)
    runtime = output/'runtime/python'
    runtime.mkdir(parents=True)
    for file in args.python_base.iterdir():
        if file.name in {'python.exe', 'pythonw.exe', 'python3.dll', 'python312.dll', 'LICENSE.txt'} or file.name.startswith('vcruntime') and file.suffix == '.dll':
            copy(file, runtime/file.name)
    tree(args.python_base/'DLLs', runtime/'DLLs')
    # Some Windows runtimes load a distrust list beside ssl.py using a real
    # filesystem path. Preserve that layout and the vendor's verification policy.
    distrust = args.python_base/'Lib/codex-rejected-cas.pem'
    if distrust.is_file():
        copy(distrust, runtime/distrust.name)
        copy(distrust.with_name('ssl.py'), runtime/'ssl.py')
    # Standard library only, excluding the build machine's unrelated packages.
    with zipfile.ZipFile(runtime/'python312.zip', 'w', zipfile.ZIP_STORED) as library:
        for file in (args.python_base/'Lib').rglob('*'):
            relative = file.relative_to(args.python_base/'Lib')
            if relative.as_posix() == 'ssl.py' and distrust.is_file():
                continue
            if file.is_file() and file.suffix == '.py' and not set(relative.parts) & {'site-packages', '__pycache__', 'test', 'tests', 'idlelib', 'tkinter', 'ensurepip', 'turtledemo'}:
                library.write(file, relative.as_posix())
    site = runtime/'Lib/site-packages';site.mkdir(parents=True)
    for parent in (args.site_packages,args.python_base/'Lib/site-packages'):
        for prefix in ('numpy', 'scipy', 'pillow', 'PIL', 'laspy', 'lazrs', 'pyproj', 'certifi'):
            for path in parent.glob(prefix+'*'):
                if path.is_dir() and not (site/path.name).exists():
                    tree(path, site/path.name)
    # _pth isolates Python from installed environments and PYTHONPATH.
    (runtime/'python312._pth').write_text('python312.zip\n.\nDLLs\nLib/site-packages\n../../.\nimport site\n')
    node = output/'runtime/node';node.mkdir()
    copy(args.node, node/'node.exe')
    for candidate in (args.node_license,args.node.parent/'LICENSE', args.node.parent.parent/'LICENSE', args.node.parent/'LICENSE.txt'):
        if candidate is None:continue
        if candidate.is_file():
            copy(candidate, node/'LICENSE.txt');break
    else:
        raise ValueError('Supply the Node runtime with its original license notice.')
    env = dict(os.environ)
    for name in ('ACR_STAGE_LAB', 'CONTOUR_PYTHON', 'CONTOUR_DATA', 'PYTHONPATH', 'PYTHONHOME'):
        env.pop(name, None)
    version_output = subprocess.check_output([str(runtime/'python.exe'), '-I', '-c',
        'import sys,numpy,scipy,PIL,laspy,lazrs,pyproj,certifi; from importlib.metadata import version; assert [version(k) for k in ("laspy","lazrs","pyproj","certifi")]==["2.7.0","0.9.0","3.8.0","2026.11.20"];print(sys.version_info[:2]);print(numpy.__version__,scipy.__version__,PIL.__version__)'], env=env, text=True)
    if '(3, 12)' not in version_output or '2.3.5 1.16.3 13.0.0' not in version_output:
        raise ValueError('The bundled Python dependencies do not match the tested lock.')
    import tempfile
    with tempfile.TemporaryDirectory(prefix='contour-package-check-') as profile:
        isolated=dict(env,LOCALAPPDATA=profile)
        subprocess.run([str(runtime/'python.exe'), '-I', '-B', '-c',
            'import ssl; ctx=ssl.create_default_context(); assert ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED'],
            cwd=output,env=isolated,check=True)
        subprocess.run([str(runtime/'python.exe'),'-I','-B','-c',
            'from automation import dispatch; import project; from lidar_native import fit_world; import new_stage_cook,new_stage_menu,new_stage_install,wales_ground; assert not dispatch("stage.list"); assert "collaboration.apply" in dispatch("api.describe")["methods"]; assert project.LAB.name=="engine"'],
            cwd=output,env=isolated,check=True)
    node_version = subprocess.check_output([str(node/'node.exe'), '--version'], text=True).strip()
    (output/'Open setup.cmd').write_bytes(b'@echo off\r\nstart "" "%~dp0Contour.exe" --setup\r\n')
    (output/'README.txt').write_text(
        f'Contour {VERSION} - Windows x64\n\n'
        'Extract the complete folder and open Contour.exe. First-run setup finds your Steam ACR installation '
        'and asks where to keep projects and builds. Microsoft Edge WebView2 Runtime is required. '
        'Contour offers the official Microsoft download if it is missing.\n\n'
        'Contour makes gravel rally stages you can drive offline in Assetto Corsa Rally. To try a finished stage, '
        'open New Track > Showcase stages, select El Habal - La Noria, Pánuco - Copala or FENCING/CONES TEST, then choose Build & Install. '
        'Review the install plan and close ACR before installing.\n\n'
        'To draw an original stage, choose New Track > Free Draw > Open Free Draw. '
        'Describe the drive to Contour Wizard or draw it yourself. Save the sketch to keep its Wizard brief. '
        'Continue to painting creates a stage. Export JSON saves a separate file. '
        'For a real location, choose New Track > LiDAR survey > Import LiDAR. LiDAR supplies the terrain. '
        'Search the map for possible roads, pick a start and finish, draw a line or open a GPX guide. '
        'Review the suggested line before using it. Choose Ask about files for survey help. Add scenery, '
        'choose Autofill > Forest Gravel or Desert Gravel v2, save your draft and choose Build & Install. '
        'See docs/getting-started.md for setup or '
        'docs/survey-review.md for the full import walkthrough.\n\n'
        'To update, save your draft, reopen Contour and click Update available next to the logo. '
        'For a manual update, extract the whole ZIP into a new folder and open Contour.exe with your existing workspace.\n\n'
        'Use Open setup.cmd to change setup. Use Share & Combine '
        'to exchange portable drafts with collaborators. See docs/collaboration.md for the team workflow.\n',
        encoding='utf-8')
    # Remove developer-only tests copied by the host build; source remains in Git.
    for file in output.glob('test_*.py'):
        file.unlink()
    # The bundled startup check creates bytecode caches. They are generated
    # locally and do not belong in the portable payload.
    for file in output.rglob('*.pyc'):
        file.unlink()
    manifest = dict(version=VERSION, desktop_update=1, forest_pavement_available=False,
                    upstream=REMIX_PIN, python='3.12', numpy='2.3.5', scipy='1.16.3', pillow='13.0.0',
                    laspy='2.7.0', lazrs='0.9.0', pyproj='3.8.0', certifi='2026.11.20',
                    node=node_version, wasm_sha256=WASM_HASH,
                    files={p.relative_to(output).as_posix():digest(p) for p in output.rglob('*') if p.is_file()})
    (output/'PACKAGE-MANIFEST.json').write_text(json.dumps(manifest, indent=2)+'\n')
    zip_path = Path(str(output)+'.zip')
    with zipfile.ZipFile(zip_path, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file in sorted(output.rglob('*')):
            if file.is_file():
                archive.write(file, output.name+'/'+file.relative_to(output).as_posix())
    sha = digest(zip_path)
    zip_path.with_suffix('.zip.sha256').write_text(sha+'  '+zip_path.name+'\n')
    print(json.dumps(dict(artifact=str(zip_path), bytes=zip_path.stat().st_size, sha256=sha, files=len(manifest['files'])), indent=2))


if __name__ == '__main__':
    main()
