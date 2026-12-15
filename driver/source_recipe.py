"""Closed, two-document stage inputs. No game archives, binary patches or photo data."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from recipe import BUILD, FORMAT, STAGES, check_header, require

# Pin the entire ZIP, including comments, metadata and any bytes outside its entries.
# The exporter runs without a configured game or engine. See export_source.py.
SOURCES = {
    'eb6e5284044c9d41ff1d71ab68298630fc093a496969a89dae16fb59ff772617': ('el-habal', 'hafren'),
    '61efa03c5ca7dec2d73ed56356c77d42275ce60821eea78a6c25c5cdd54fb28d': ('panuco-forward', 'north-wales'),
    'cf4d60131f687ec72bee085b687b7dcbcca1d9ead431e58bb4429ce7754f91f6': ('castle-creek', None),
}


def identity(stream):
    stream.seek(0)
    key = hashlib.file_digest(stream, 'sha256').hexdigest()
    require(key in SOURCES, 'This is not a reviewed source recipe.')
    return SOURCES[key]


def read(stream):
    slug, showcase = identity(stream)
    key, title, _ = STAGES[slug]
    with ZipFile(stream) as archive:
        require(archive.namelist() == ['road.json', 'painting.json'])
        for entry, limit in zip(archive.infolist(), (16, 300), strict=True):
            require(entry.compress_type == ZIP_DEFLATED and 0 < entry.file_size <= limit*1024**2)
        road = archive.read('road.json')
        doc = json.loads(archive.read('painting.json'))
    require(doc['stage'] == key and 'loading_photo' not in doc and not doc['removed'])
    metadata = dict(format='contour-lidar-stage/1', key=key, name=title, mode='full',
                    level='ContourLidar'+key[6:], collaboration_revision=doc['revision'],
                    source={'showcase':showcase} if showcase else {})
    return slug, metadata, road, doc


def cook(path, folder, progress):
    """Run only in a fresh, isolated child workspace, before project discovery."""
    with path.open('rb') as stream:
        slug, metadata, road, doc = read(stream)
    track = Path(os.environ['CONTOUR_DATA'])/'tracks'/doc['stage']
    track.mkdir(parents=True)
    (track/'road.json').write_bytes(road)
    (track/'stage.json').write_text(json.dumps(metadata), encoding='utf-8')
    import new_stage_cook
    require(new_stage_cook.game().build == BUILD)
    require(new_stage_cook.writers()['dressing'] == (9 if slug == 'castle-creek' else 6))
    return new_stage_cook.build(doc, folder, progress, driver_trial=True)


# Trial releases 1 and 2 used private binary differences. Give this edition
# a distinct priority even on a machine that previously tested those versions.
VERSION = 3


def release_name(name, role):
    if role == 'paint':
        return name.rsplit('_', 2)[0]+'_'+str(81+VERSION)+'_P'+Path(name).suffix
    return name


def reference(slug):
    require(slug in STAGES)
    path = Path(__file__).resolve().parent/'checksums'/(slug+'.json')
    row = json.loads(path.read_bytes())
    key, title, _ = STAGES[slug]
    files = row['files']
    require(len(files) == 6 and sum(f['bytes'] for f in files.values()) < 4*1024**3)
    for role, prefix in [('world', 'ContourLidarWorld'), ('paint', 'ContourPaintLidar')]:
        names = [n for n, info in files.items() if info['role'] == role]
        require(len(names) == 3 and len({Path(n).stem for n in names}) == 1 and
                {Path(n).suffix for n in names} == {'.utoc', '.ucas', '.pak'})
        for name in names:
            require(name.startswith('pakchunk99-'+prefix+key[6:]) and Path(name).name == name
                    and files[name]['bytes'] > 0 and len(files[name]['sha256']) == 64)
    row.update(stage=key, level='ContourLidar'+key[6:], title=title, slug=slug,
               game_build=BUILD, format=FORMAT, version=VERSION, reverse=False, photo=False)
    check_header(row)
    return row


def inspect(path):
    with path.open('rb') as stream:
        slug, _ = identity(stream)
    row = reference(slug)
    row['files'] = {release_name(name, f['role']):f for name, f in row['files'].items()}
    return row


def verify(result, expected):
    for key in ('stage', 'level', 'game_build', 'revision', 'project_sha256', 'timing_gates_m'):
        require(result[key] == expected[key], 'Unexpected local build result for '+key)
    require(not result['ground_cache_reused'] and not result['omitted_placement_ids'] and
            result['file_hashes'] == {name:f['sha256'] for name, f in expected['files'].items()},
            'The local stage differs from the reviewed build. Nothing installed.')


def reconstruct(path, folder, game, row, progress, only=None):
    require(game.build == BUILD and row == inspect(path))
    if only is not None:
        require(set(only) <= row['files'].keys())
        if not only:
            return
    # In particular, keep the editor registry, cached ground and worker children
    # outside the live workspace. No game writes happen during this step.
    with tempfile.TemporaryDirectory(prefix='assembly-', dir=folder) as tmp:
        root = Path(tmp)
        env = dict(os.environ, CONTOUR_DATA=tmp, CONTOUR_GAME_ROOT=str(game.paks.parents[2]),
                   OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
        command = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), str(path), tmp]
        with subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                              text=True, encoding='utf-8', errors='replace') as process:
            last = ''
            for line in process.stdout:
                last = line.strip()
                if last.startswith('progress '):
                    progress(last[9:])
            require(process.wait() == 0, 'Local stage build failed. '+last[:240])
        for name, info in reference(row['slug'])['files'].items():
            target = release_name(name, info['role'])
            if only is not None and target not in only:
                continue
            file = root/'output'/name
            with file.open('rb') as stream:
                require(file.stat().st_size == info['bytes'] and
                        hashlib.file_digest(stream, 'sha256').hexdigest() == info['sha256'],
                        'Local file verification failed. Nothing installed.')
            require(not os.path.lexists(folder/target))
            file.rename(folder/target)


if __name__ == '__main__':
    import application
    application.configure()
    path, temp = map(Path, sys.argv[1:])
    require(Path(os.environ['CONTOUR_DATA']) == temp)
    result = cook(path, temp/'output', lambda s: print('progress', s, flush=True))
    verify(result, reference(inspect(path)['slug']))
