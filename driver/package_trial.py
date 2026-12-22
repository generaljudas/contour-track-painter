"""Build the self-contained Windows community stage installers from a verified beta."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import recipe
import source_recipe
import launcher_zip

MANIFEST = '3a734ba9dc40696163cdb8be3323437dcaa1fcd6f3313b4e831122f588723616'


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


LAYOUTS = {
    'el-habal': {'hafren.extended.layout.json.gz'},
    'panuco-forward': {'north-wales.approved.layout.json.gz', 'north-wales.hillside.json.gz'},
    'castle-creek': set(),
    'free-draw-hairpin': set(),
}
# All three editions use the same reviewed world and crowd writers.
WRITERS = {
    'application.py', 'bootstrap.py', 'engine/tools/host.py',
    'engine/remixer/stagegen/extract/iostore.py',
    'stage_management.py', 'stage_management_menu.py', 'new_stage_menu.py',
    'new_stage_install.py', 'loading_screens.py',
    'dressing_cells.py', 'dressing_layout.py', 'dressing_native.py', 'hafren_dressing.py',
    'new_stage_cook.py', 'sequence_scenery.py', 'showcases.py', 'spectator_contact.py',
    'stage_dressing.py', 'engine/tools/lidar_native.py', 'engine/tools/lidar_startup.py',
}


IMPERIAL_MANIFEST = '872cd906ff485793041f7b045d691a3a1fa089b1bad6b0043667a758cab9c2c3'


def imperial_runtime(base, destination, slug, launcher):
    """Use the Windows 0.3.23 runtime with the reviewed public cook and driver."""
    manifest = base/'PACKAGE-MANIFEST.json'
    recipe.require(sha(manifest) == IMPERIAL_MANIFEST, 'Use the verified Windows 0.3.23 package.')
    files = json.loads(manifest.read_bytes())['files']
    app = HERE.parent/'app'
    with ZipFile(destination, 'x', ZIP_DEFLATED, compresslevel=3) as kit:
        for name, expected in files.items():
            rel = Path(name)
            if rel.parts[0] not in ('runtime', 'engine') or name == 'runtime/python/codex-rejected-cas.pem':
                continue
            file = (base/rel).resolve(strict=True)
            recipe.require(file.is_relative_to(base) and sha(file) == expected, 'Changed dependency: '+name)
            if rel.suffix.lower() in {'.pak', '.utoc', '.ucas', '.uexp', '.umap', '.uasset', '.ubulk',
                                      '.png', '.jpg', '.jpeg', '.dds'}:
                recipe.require(name == 'engine/remixer/stagegen/build/empty_mod.pak' and
                               expected == '75e7144577253917f6da7312ef5e585b12fb728226a22b0938323751a6b555cd')
            kit.write(file, name)
        for name in sorted(files):
            if '/' not in name and name.endswith('.py') and not name.startswith('test_'):
                kit.write(app/name, name)
        for name in ('imperial_dunes.py', 'sand_transition.py', 'dune_fade.py', 'camber_verge.py'):
            if name not in files:
                kit.write(app/name, name)
        for name in sorted(LAYOUTS[slug] | {'catalog.json', 'README.md'}):
            rel = 'sample-data/showcases/'+name
            kit.write(app/rel, rel)
        for name in ('worker.py', 'stage_doctor.py', 'launcher_compat.py', 'menu_audit.py', 'recipe.py',
                     'source_recipe.py', 'crowd_banks.py', 'imperial_banks.py', 'maintenance.py',
                     'checksums/'+slug+'.json'):
            kit.write(HERE/name, name)
        if launcher:
            kit.write(HERE/'launcher_zip.py', 'launcher_zip.py')
        for name in ('LICENSE', 'docs/licensing.md'):
            kit.write(HERE.parent/name, name)
        kit.write(HERE/'NOTICE.md', 'STAGE-NOTICE.md')
    print('runtime', destination.stat().st_size, sha(destination), flush=True)


def runtime(base, destination, slug, *, launcher=False):
    if slug in source_recipe.IMPERIAL:
        return imperial_runtime(base, destination, slug, launcher)
    if slug == 'gold-hill':
        from gold_hill_kit import assemble
        return assemble(base, destination, launcher)
    manifest = base/'PACKAGE-MANIFEST.json'
    recipe.require(sha(manifest) == MANIFEST, 'Use the verified Windows 0.3.0 package.')
    files = json.loads(manifest.read_bytes())['files']
    extra = {'sample-data/showcases/'+name for name in LAYOUTS[slug] | {'catalog.json', 'README.md'}}
    overrides = WRITERS | {'sample-data/showcases/catalog.json', 'sample-data/showcases/README.md'}
    if slug == 'el-habal':
        overrides.add('sample-data/showcases/hafren.extended.layout.json.gz')
    recipe.require(extra <= files.keys() | overrides)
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
        for name in ('worker.py', 'stage_doctor.py', 'launcher_compat.py', 'menu_audit.py', 'recipe.py', 'source_recipe.py', 'crowd_banks.py',
                     'maintenance.py', 'checksums/'+slug+'.json'):
            kit.write(HERE/name, name)
        if launcher:
            kit.write(HERE/'launcher_zip.py', 'launcher_zip.py')
        kit.write(HERE.parent/'LICENSE', 'LICENSE')
        kit.write(HERE/'NOTICE.md', 'STAGE-NOTICE.md')
    print('runtime', destination.stat().st_size, sha(destination), flush=True)


def installer_name(slug):
    # The game guard treats any ACR-* process as a running game.
    recipe.require(slug in recipe.STAGES)
    return 'Contour-'+slug.title()+'-Setup.exe'


def route_points(slug):
    """Use the download page's existing polyline. Never accept markup from a recipe."""
    recipe.require(slug in recipe.STAGES)
    svg = ElementTree.parse(HERE.parent/'docs/images'/(slug+'.svg')).getroot()
    path = svg.find('{http://www.w3.org/2000/svg}path').get('d')
    recipe.require(svg.get('viewBox') == '0 0 136 74' and path.startswith('M'))
    points = [tuple(map(float, pair.split(','))) for pair in path[1:].split()]
    recipe.require(len(points) >= 2 and all(0 <= x <= 136 and 0 <= y <= 74 for x, y in points))
    return points


def write_pins(source, slug, pins):
    pins = dict(pins, Slug=slug, ZipName=launcher_zip.identity(dict(slug=slug, version=int(pins['Version'])))[1])
    route = ','.join(f'new System.Drawing.PointF({x}f,{y}f)' for x, y in route_points(slug))
    source.write_text('internal static class Pins {\n'+''.join(
        'public const string '+key+' = '+json.dumps(value)+';\n'
        for key,value in pins.items())+
        'public static readonly System.Drawing.PointF[] Route = {'+route+'};\n}\n', encoding='utf-8')


def compile_stage(base, payload, root, *, launcher=False):
    row = source_recipe.inspect(payload)
    destination = root/row['slug']
    destination.mkdir(parents=True)
    kit = destination/'kit.zip'
    if launcher:
        launcher_zip.identity(row)
    runtime(base, kit, row['slug'], launcher=launcher)
    compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    command = [str(compiler), '/nologo', '/target:winexe', '/platform:x64', '/optimize+',
               '/codepage:65001', '/r:System.IO.Compression.dll', '/r:System.IO.Compression.FileSystem.dll',
               '/r:System.Web.Extensions.dll', '/win32icon:'+str(HERE.parent/'app/Contour.ico'),
               str(HERE/'Setup.cs')]
    host = destination/'Maintain.exe'
    source = destination/'Pins.cs'
    km = recipe.STAGES[row['slug']][2]
    pins = dict(Kit=sha(kit), Recipe=sha(payload), Title=row['title'], Version=str(row['version']),
                Distance=f'{km*1000:.0f} m' if km < 1 else f'{km:.2f} km')
    if row['slug'] == 'gold-hill':
        command.insert(-1, '/define:COMPACT_RUNTIME')
    def build(target, resources):
        write_pins(source, row['slug'], pins)
        subprocess.run(command[:-1]+['/out:'+str(target)]+resources+[command[-1], str(source)], check=True)
    if launcher:
        output = destination/('Contour-'+row['slug'].title()+'-ACRLauncher-Edition.exe')
        build(output, ['/define:LAUNCHER_ZIP', '/resource:'+str(kit)+',kit.zip',
                       '/resource:'+str(payload)+',stage.recipe'])
        print(output.name, output.stat().st_size, sha(output), flush=True)
        return
    build(host, ['/define:MAINTENANCE'])
    pins['Host'] = sha(host)
    output = destination/installer_name(row['slug'])
    build(output, ['/resource:'+str(path)+','+name for path, name in
                   [(kit, 'kit.zip'), (payload, 'stage.recipe'), (host, 'Maintain.exe')]])
    print(output.name, output.stat().st_size, sha(output), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('recipes', type=Path, nargs='+')
    parser.add_argument('--launcher-zip', action='store_true')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for file in args.recipes:
        compile_stage(args.base.resolve(strict=True), file.resolve(strict=True), out, launcher=args.launcher_zip)
