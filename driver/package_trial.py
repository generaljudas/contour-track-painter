"""Build private self-contained Windows trials from a verified beta. Never publish these."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import recipe

MANIFEST = '9195b318bc08b3c81956daf3996ca4fa09d1e08598911ddc2f936a5a4b1d5fa4'


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def runtime(base, destination):
    manifest = base/'PACKAGE-MANIFEST.json'
    recipe.require(sha(manifest) == MANIFEST, 'Use the verified Windows beta.6 package.')
    files = json.loads(manifest.read_bytes())['files']
    with ZipFile(destination, 'x', ZIP_DEFLATED, compresslevel=3) as kit:
        for name, expected in files.items():
            rel = Path(name)
            if not (rel.parts[0] in ('engine', 'runtime') or
                    (len(rel.parts) == 1 and rel.suffix == '.py') or
                    name in ('docs/licensing.md', 'sample-data/showcases/README.md')):
                continue
            file = (base/rel).resolve(strict=True)
            recipe.require(file.is_relative_to(base) and sha(file) == expected,
                           'A runtime component changed: '+name)
            # Keep the tested beta runtime, with this revision's opt-in final menu removal.
            if name == 'stage_management.py':
                file = HERE.parent/'app'/name
            kit.write(file, rel.as_posix())
        for name in ('worker.py', 'recipe.py', 'maintenance.py'):
            kit.write(HERE/name, name)
        kit.write(HERE.parent/'LICENSE', 'LICENSE')
        kit.write(HERE/'NOTICE.md', 'STAGE-NOTICE.md')
    print('runtime', destination.stat().st_size, sha(destination), flush=True)


def compile_trial(kit, payload, destination):
    with ZipFile(payload) as archive:
        row = recipe.inspect(archive)
    destination.mkdir(parents=True)
    compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    command = [str(compiler), '/nologo', '/target:winexe', '/platform:x64', '/optimize+',
               '/codepage:65001', '/r:System.IO.Compression.dll', '/r:System.IO.Compression.FileSystem.dll',
               '/r:System.Web.Extensions.dll', '/win32icon:'+str(HERE.parent/'app/Contour.ico'),
               str(HERE/'Setup.cs')]
    host = destination/'Maintain.exe'
    source = destination/'Pins.cs'
    pins = dict(Kit=sha(kit), Recipe=sha(payload), Title=row['title'], Version=str(row['version']))
    def build(target, resources):
        source.write_text('internal static class Pins {\n'+''.join(
            'public const string '+key+' = '+json.dumps(value)+';\n'
            for key,value in pins.items())+'}\n', encoding='utf-8')
        subprocess.run(command[:-1]+['/out:'+str(target)]+resources+[command[-1], str(source)], check=True)
    build(host, ['/define:MAINTENANCE'])
    pins['Host'] = sha(host)
    output = destination/(row['title'].replace(' – ', ' - ')+' for ACR - PRIVATE.exe')
    build(output, ['/resource:'+str(path)+','+name for path, name in
                   [(kit, 'kit.zip'), (payload, 'stage.recipe'), (host, 'Maintain.exe')]])
    print(output.name, output.stat().st_size, sha(output), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('recipes', type=Path, nargs='*')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True)
    kit = out/'kit.zip'
    runtime(args.base.resolve(strict=True), kit)
    for file in args.recipes:
        compile_trial(kit, file.resolve(strict=True), out/file.stem)
