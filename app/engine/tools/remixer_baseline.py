"""Run the pinned Remixer CLI and its menu writer in the workspace."""
import json
import shutil
import struct
import sys
from contextlib import contextmanager
from pathlib import Path

from deployment import ENTRY_NAMES, REMIXER_NAMES, digest, validate_root
from host import LOCAL, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder
from menu_swap import require_file
from scene import fingerprint


BASELINE = ROOT/'out/RemixerBaseline'
BUILD_OUTPUT = BASELINE/f'{SOURCE}_seed1_4500m'
MENU_MOUNT = BASELINE/'menu-sandbox'


@contextmanager
def stock_decoder(game):
    from stagegen.extract import iostore

    # Keep the full upstream generator and writers. Adapt only stock Oodle reads
    # to the project's existing verified Kraken decoder on this machine.
    read_entry = iostore.Container.read_entry
    stock_paths = {Path(c.utoc).resolve() for c in game.fs.containers}

    def read(container, index):
        if Path(container.utoc).resolve() in stock_paths:
            offset, size = container.offlen[index]
            first = offset//container.block_size
            stop = (offset+size+container.block_size-1)//container.block_size
            if any(container.methods[b.method]=='Oodle' for b in container.blocks[first:stop]):
                return game.read_entry(container,index)
        return read_entry(container,index)

    iostore.Container.read_entry = read
    try:
        yield
    finally:
        iostore.Container.read_entry = read_entry


def build_baseline():
    load_reader()
    prepare_decoder()
    sys.path.insert(0, str(LOCAL/'remixer-python'))
    import scipy
    if scipy.__version__ != '1.16.3':
        raise ValueError('Expected the workspace-pinned SciPy 1.16.3 wheel')

    from stagegen import cli
    from stagegen.build import tables
    from stagegen.extract import iostore

    game = StageFiles()
    menu_mods = MENU_MOUNT/'~mods'
    if shutil.disk_usage(ROOT).free < 3*1024**3:
        raise ValueError('Reserve 3 GiB of workspace space for the baseline')
    if game.build != '26756580':
        raise ValueError(f'Expected comparison build 26756580, found {game.build}')
    with stock_decoder(game):
        result = cli.main(['build','--paks',str(game.paks),'--level',SOURCE,
                           '--length','4500','--seed','1','--out',str(BASELINE)])
        if result:
            raise RuntimeError(f'Upstream Remixer exited with {result}')
        sidecar, = BUILD_OUTPUT.glob('*'+tables.STAGE_META)
        stem = sidecar.name.removesuffix(tables.STAGE_META)
        menu_mods.mkdir(parents=True,exist_ok=True)
        # The menu writer only checks the presence of the level index.
        for file in (BUILD_OUTPUT/(stem+'.utoc'),sidecar):
            shutil.copyfile(file,menu_mods/file.name)

        # Generate the genuine shared tables container in a throwaway mount.
        # Its upstream writer receives the stock view and only writes to out/.
        original_fs = iostore.GameFS
        def menu_source(path, include_mods=False):
            if Path(path) != MENU_MOUNT or not include_mods:
                raise ValueError('Unexpected filesystem request during remixer menu build')
            return game.fs
        iostore.GameFS = menu_source
        try:
            print('\n'.join(tables.write_tables_container(str(MENU_MOUNT))))
        finally:
            iostore.GameFS = original_fs
    stage = json.loads(sidecar.read_text(encoding='utf-8'))
    print(f'Baseline built on {game.build}: {stage["display"]}')
    print(f'World: {BUILD_OUTPUT}; menu: {menu_mods}')


def plan_baseline():
    load_reader()
    import numpy as np
    from stagegen.build import container_header as headers, tables, writers
    from stagegen.build.iostore_write import container_header_chunk_id
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    game = StageFiles()
    control = json.loads((LOCAL/'forest-control-swap-plan.json').read_text())
    outgoing = control['actions']['install']
    if game.build != control['build'] or set(outgoing) != set(ENTRY_NAMES):
        raise ValueError('The stock-backed recovery plan is for a different build')
    meta_path, = BUILD_OUTPUT.glob('*'+tables.STAGE_META)
    meta = json.loads(meta_path.read_text(encoding='utf-8'))
    name = meta['name']
    base = ROOT/'out/MenuEntry'
    mods = validate_root(game.paks/'~mods')
    for filename, record in outgoing.items():
        require_file(base/filename,record)
        require_file(mods/filename,record)
    deploy = BASELINE/'deploy'
    deploy.mkdir(exist_ok=True)
    incoming = {}
    for filename in REMIXER_NAMES:
        source = (MENU_MOUNT/'~mods' if filename.startswith(tables.TABLES_PAK+'.') else BUILD_OUTPUT)/filename
        record = dict(bytes=source.stat().st_size,sha256=digest(source))
        shutil.copyfile(source,deploy/filename)
        require_file(deploy/filename,record)
        incoming[filename] = record

    world = Container(str(deploy/(meta_path.name.removesuffix(tables.STAGE_META)+'.utoc')))
    menu = Container(str(deploy/(tables.TABLES_PAK+'.utoc')))
    level_path = f'acr/Content/Levels/{name}.umap'
    stock_cells = {p.rsplit('/',1)[-1] for p in game.index if p.startswith(f'acr/Content/Levels/{SOURCE}/_Generated_/') and p.endswith('.umap')}
    cells = {p.rsplit('/',1)[-1]:p for p in world.files if p.startswith(f'acr/Content/Levels/{name}/_Generated_/') and p.endswith('.umap')}
    if level_path not in world.files or set(cells) != stock_cells or not cells:
        raise ValueError('Remixer level or complete streaming-cell set is missing')
    packages = {p for p in world.files if p.endswith(('.uasset','.umap'))}
    if packages.intersection(game.index):
        raise ValueError('Upstream baseline unexpectedly overrides stock world packages')
    for container in (world,menu):
        header_id = container_header_chunk_id(container.container_id)
        header = headers.parse(container.read_entry(container.chunk_index[header_id]))
        indexed = {struct.unpack_from('<Q',container.chunk_ids[i])[0]
                   for p,i in container.files.items() if p.endswith(('.uasset','.umap'))}
        if set(header.entries) != indexed:
            raise ValueError('Package-store and directory index disagree')
    baked_path, = [p for p in packages if p.endswith('BakedData.uasset')]
    physics = Package(world.read(baked_path))
    meshes = writers.read_baked_full(physics).meshes
    centre = read_spline_points(Package(world.read(cells['22VG0QIP9ATUQI633K86KWPFP.umap'])),'CenterSpline')[1]
    spline_km = float(np.linalg.norm(np.diff(centre,axis=0),axis=1).sum()/100000)
    triangle_count = sum(len(m.indices)//3 for m in meshes)
    if spline_km < 1 or triangle_count == 0 or not np.isfinite(centre).all():
        raise ValueError('Expected a rebuilt centreline and nonempty physics meshes')

    levels, tracks, variants, locations = (tables.Table(Package(menu.read(path))) for path in
        (tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS))
    level_row = levels.row(name)
    if (levels.names[struct.unpack_from('<I',level_row,10)[0]] != f'/Game/Levels/{name}'
            or tracks.handles(tracks.row(name),'Levels') != [name]
            or name not in locations.handles(locations.row('Wales'),'Tracks')
            or variants.handles(variants.row(name+'FullForward'),'Tracks') != [name]):
        raise ValueError('Remixer menu does not resolve to the generated stage')
    swap = dict(build=game.build,destination=str(mods),
                actions=dict(remove=outgoing,install=incoming),
                restore_source='out/MenuEntry',install_source='out/RemixerBaseline/deploy',
                packages=sorted(set(world.files)|set(menu.files)),level=name,label=meta['display'],
                cell_count=len(cells),spline_km=spline_km,collision_triangles=triangle_count)
    token = fingerprint(swap)[:16]
    (LOCAL/'remixer-baseline-swap-plan.json').write_text(json.dumps(dict(plan_id=token,**swap),indent=2))
    print(f'{meta["display"]}: {len(cells)} cells, {spline_km:.2f} km spline, {triangle_count:,} physics triangles.')
    print(f'Baseline swap {token}: {sum(r["bytes"] for r in incoming.values()):,} bytes at {mods}')
