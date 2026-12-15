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
import source_recipe

MANIFEST = '9195b318bc08b3c81956daf3996ca4fa09d1e08598911ddc2f936a5a4b1d5fa4'


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


LAYOUTS = {
    'el-habal': {'hafren.layout.json.gz'},
    'panuco-forward': {'north-wales.approved.layout.json.gz', 'north-wales.hillside.json.gz'},
    'castle-creek': set(),
}
# Castle Creek was authored with the newer dressing, course markings and
# terrain writers. The other two keep their approved beta.6 layouts.
CASTLE = {
    'continuous_ground', 'dressing_cells', 'dressing_layout', 'dune_surround', 'far_away',
    'hafren_dressing', 'horizon', 'imported_track', 'pace_note_edits', 'replay_clearance',
    'showcases', 'stage_dressing', 'wales_ground', 'course_markings', 'sequence_scenery',
    'tape_planner',
}


def runtime(base, destination, slug):
    manifest = base/'PACKAGE-MANIFEST.json'
    recipe.require(sha(manifest) == MANIFEST, 'Use the verified Windows beta.6 package.')
    files = json.loads(manifest.read_bytes())['files']
    extra = {'sample-data/showcases/'+name for name in LAYOUTS[slug] | {'catalog.json', 'README.md'}}
    overrides = {'new_stage_cook.py', 'stage_management.py'}
    if slug == 'castle-creek':
        overrides.update(name+'.py' for name in CASTLE)
    recipe.require(extra <= files.keys())
    with ZipFile(destination, 'x', ZIP_DEFLATED, compresslevel=3) as kit:
        for name, expected in files.items():
            rel = Path(name)
            if not (rel.parts[0] in ('engine', 'runtime') or
                    (len(rel.parts) == 1 and rel.suffix == '.py') or
                    name in extra or name == 'docs/licensing.md'):
                continue
            file = (base/rel).resolve(strict=True)
            recipe.require(file.is_relative_to(base) and sha(file) == expected,
                           'A runtime component changed: '+name)
            if name in overrides:
                continue
            if rel.suffix.lower() in {'.pak', '.utoc', '.ucas', '.uexp', '.umap', '.uasset', '.ubulk',
                                     '.png', '.jpg', '.jpeg', '.dds'}:
                # Upstream's empty mount stub, with a zero-entry index. No game files.
                recipe.require(name == 'engine/remixer/stagegen/build/empty_mod.pak' and
                               expected == '75e7144577253917f6da7312ef5e585b12fb728226a22b0938323751a6b555cd')
            kit.write(file, rel.as_posix())
        for name in sorted(overrides):
            kit.write(HERE.parent/'app'/name, name)
        for name in ('worker.py', 'recipe.py', 'source_recipe.py', 'maintenance.py', 'checksums/'+slug+'.json'):
            kit.write(HERE/name, name)
        kit.write(HERE.parent/'LICENSE', 'LICENSE')
        kit.write(HERE/'NOTICE.md', 'STAGE-NOTICE.md')
    print('runtime', destination.stat().st_size, sha(destination), flush=True)


def compile_trial(base, payload, root):
    row = source_recipe.inspect(payload)
    destination = root/row['slug']
    destination.mkdir(parents=True)
    kit = destination/'kit.zip'
    runtime(base, kit, row['slug'])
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
    parser.add_argument('recipes', type=Path, nargs='+')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for file in args.recipes:
        compile_trial(args.base.resolve(strict=True), file.resolve(strict=True), out)
