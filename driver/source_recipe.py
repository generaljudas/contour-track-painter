"""Pinned road, painting, photo and optional surveyed terrain. No game archives or patches."""
import base64
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile, ZIP_DEFLATED

from recipe import BUILD, FORMAT, PHOTOS, STAGES, check_header, digest, require

# Pin the entire ZIP, including comments, metadata and any bytes outside its entries.
# See AUDIT.md for the six-part Imperial inputs and export_source.py for older stages.
SOURCES = {
    'e7cc4ac8370ab055be60bcb60d0bfd04d526ba6574eeaf39cea93436dd8d040f': ('gold-hill', 'fencing-cones'),
    '5f3662148200554ae1ab925e1aba623f9d2d4658261ef8ee119030e45018a8fa': ('el-habal', 'hafren'),
    '59a63f386491fee793dab8ccceb7b536ebdef6c57b63605bd91360cccb1f8b11': ('panuco-forward', 'north-wales'),
    '8d6c5f3a3e0ecc532b3a0f0d6979c94cd3483f74524034ed6eaaef685003b698': ('castle-creek', None),
    'a054437d29b9ac67b029b2e1447411eb008a4f7829813728f34295705ecb6903': ('free-draw-hairpin', None),
}


IMPERIAL = {'el-habal': (725074, 8023, 0), 'panuco-forward': (1315956, 147249, 36),
            'free-draw-hairpin': (92406, 10488, 11)}


def identity(stream):
    stream.seek(0)
    key = hashlib.file_digest(stream, 'sha256').hexdigest()
    require(key in SOURCES, 'This is not a reviewed source recipe.')
    return SOURCES[key]


def read(stream):
    slug, showcase = identity(stream)
    key, title, _ = STAGES[slug]
    with ZipFile(stream) as archive:
        names = ['road.json', 'painting.json', 'loading.png']
        limits = [16, 300, 7]
        if slug in IMPERIAL:
            names.extend(['imperial.f32', 'edge.json', 'camber.json'])
            limits.extend([45, 34, 1])
        require(archive.namelist() == names)
        for entry, limit in zip(archive.infolist(), limits, strict=True):
            require(entry.compress_type == ZIP_DEFLATED and 0 < entry.file_size <= limit*1024**2)
        road = archive.read('road.json')
        doc = json.loads(archive.read('painting.json'))
        png = archive.read('loading.png')
    require(doc['stage'] == key and 'loading_photo' not in doc and not doc['removed'])
    name, approved = PHOTOS[slug]
    require(digest(png) == approved, 'Incorrect loading photo for this stage.')
    doc['loading_photo'] = dict(name=name, png=base64.b64encode(png).decode('ascii'))
    metadata = dict(format='contour-lidar-stage/1', key=key, name=title, mode='full',
                    level='ContourLidar'+key[6:], collaboration_revision=doc['revision'],
                    source={'showcase':showcase} if showcase else {})
    if slug == 'free-draw-hairpin':
        metadata['source'] = dict(kind='contour-sketch/1', source_type='Free Draw authored road',
                                  sha256='3b2d066f21109a724d3f873c96d97778ff89aaf1a68d39700242100cf07595df')
    return slug, metadata, road, doc


def check_scenery(doc, index):
    """Use the cook's stock index once, before building the world or painting any cells."""
    from stage_doctor import Issue
    assets = {item['asset'] for item in doc['added']}
    if any('acr/Content/'+asset.removeprefix('/Game/')+'.uasset' not in index for asset in assets):
        raise Issue('STOCK-SCENERY')


def cook(path, folder, progress):
    """Run only in a fresh, isolated child workspace, before project discovery."""
    with path.open('rb') as stream:
        slug, metadata, road, doc = read(stream)
    track = Path(os.environ['CONTOUR_DATA'])/'tracks'/doc['stage']
    track.mkdir(parents=True)
    (track/'road.json').write_bytes(road)
    (track/'stage.json').write_text(json.dumps(metadata), encoding='utf-8')
    import new_stage_cook
    game = new_stage_cook.game()
    require(game.build == BUILD)
    check_scenery(doc, game.index)
    writers = new_stage_cook.writers()
    require(writers['world'] == 5 and writers['dressing'] == 10)
    from crowd_banks import supplement
    crowd_plan = None if slug in ('free-draw-hairpin', 'gold-hill') else supplement
    band, edits = None, []
    if slug in IMPERIAL:
        with ZipFile(path) as archive:
            with (track.parents[1]/'imperial.f32').open('xb') as file:
                file.write(archive.read('imperial.f32'))
            band = json.loads(archive.read('edge.json'))
            edits = json.loads(archive.read('camber.json'))
        require(doc.get('far_away') == {'preset': 'imperial_360'} and
                (len(doc['added']), len(band), len(edits)) == IMPERIAL[slug])
    target = folder.parent/'unbanked' if edits else folder
    result = new_stage_cook.build(doc, target, progress, driver_trial=True,
                                  crowd_plan=crowd_plan, dune_band=band)
    if band is not None:
        horizon = result['horizon']
        require(horizon['open_survey_edges'] == 0 and horizon['sand_lighting'] == 2 and
                horizon['precomputed_sun_shadows'] is False and horizon['dune_band_instances'] > 0)
    if edits:
        from imperial_banks import apply
        result = apply(result, edits, target, folder, progress)
    return result


# Stage editions advance independently. An unrelated installer must keep
# its existing repair path and paint priority.
EDITIONS = {'el-habal': 8, 'panuco-forward': 9, 'castle-creek': 8, 'free-draw-hairpin': 2, 'gold-hill': 1}


def release_name(name, role, edition):
    if role == 'paint':
        return name.rsplit('_', 2)[0]+'_'+str(81+edition)+'_P'+Path(name).suffix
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
    row['loading_photo'] = dict(action='set', name=PHOTOS[slug][0])
    row.update(stage=key, level='ContourLidar'+key[6:], title=title, slug=slug,
               game_build=BUILD, format=FORMAT, version=EDITIONS[slug], reverse=False, photo=True)
    check_header(row)
    return row


def inspect(path):
    with path.open('rb') as stream:
        slug, _ = identity(stream)
    row = reference(slug)
    row['files'] = {release_name(name, f['role'], row['version']):f for name, f in row['files'].items()}
    return row


def verify(result, expected):
    for key in ('stage', 'level', 'game_build', 'revision', 'project_sha256', 'photo_sha256', 'timing_gates_m'):
        require(result[key] == expected[key], 'Unexpected local build result for '+key)
    photo = 'acr/Content/Stagegen/'+expected['level']+'/T_LoadingPhoto.uasset'
    require(result['chunks'].get(photo) == expected['texture_sha256'],
            'The expected loading image was not built. Nothing installed.')
    require(not result['ground_cache_reused'] and not result['omitted_placement_ids'] and
            result['file_hashes'] == {name:f['sha256'] for name, f in expected['files'].items()},
            'The local stage differs from the reviewed build. Nothing installed.')


def _cleanup(work):
    # A Windows handle can delay deletion even after the child has exited.
    # Retry only this directory, never the cook or the file moves.
    for delay in (.1, .2, .4, .8, 1.6, None):
        try:
            work.cleanup()
            return
        except OSError as error:
            if delay is None or getattr(error, 'winerror', None) not in (5, 32, 33, 145):
                raise
            time.sleep(delay)


@contextmanager
def build_directory(folder, prefix):
    work = tempfile.TemporaryDirectory(prefix=prefix, dir=folder)
    failure = None
    try:
        yield work.name
    except BaseException as error:
        failure = error
        raise
    finally:
        try:
            _cleanup(work)
        except OSError as error:
            if failure is None:
                from stage_doctor import Issue
                raise Issue('TEMP-CLEANUP') from error
            # A failed cook or verification must remain the first diagnosis.
            failure.add_note('TEMP-CLEANUP')


def _assembly_parent(folder):
    """Use extended paths only inside the private build, including its cleanup."""
    if os.name != 'nt':
        return folder
    # Extended Windows paths bypass normalization. Only prefix an existing,
    # canonical local directory, never a relative, redirected or device path.
    from stage_doctor import check
    check(folder.is_absolute() and len(folder.drive) == 2 and
          folder.resolve(strict=True) == folder and folder.is_dir(), 'REDIRECT')
    return Path('\\\\?\\' + str(folder))


def reconstruct(path, folder, game, row, progress, only=None):
    require(game.build == BUILD and row == inspect(path))
    if only is not None:
        require(set(only) <= row['files'].keys())
        if not only:
            return
    # In particular, keep the editor registry, cached ground and worker children
    # outside the live workspace. No game writes happen during this step.
    with build_directory(_assembly_parent(folder), 'assembly-') as tmp:
        root = Path(tmp)
        env = dict(os.environ, CONTOUR_SETUP_STOCK_ONLY='1', CONTOUR_DATA=tmp, CONTOUR_GAME_ROOT=str(game.paks.parents[2]),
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
            if process.wait() != 0:
                from stage_doctor import BuildFailure, Issue
                if last == 'doctor-code STOCK-SCENERY':
                    raise Issue('STOCK-SCENERY')
                raise BuildFailure(last)
        for name, info in reference(row['slug'])['files'].items():
            target = release_name(name, info['role'], row['version'])
            if only is not None and target not in only:
                continue
            file = root/'output'/name
            with file.open('rb') as stream:
                if (file.stat().st_size != info['bytes'] or
                        hashlib.file_digest(stream, 'sha256').hexdigest() != info['sha256']):
                    from stage_doctor import Issue
                    raise Issue('LOCAL-VERIFY')
            require(not os.path.lexists(folder/target))
            file.rename(folder/target)


def main():
    import application
    application.configure()
    path, temp = map(Path, sys.argv[1:])
    require(Path(os.environ['CONTOUR_DATA']) == temp)
    result = cook(path, temp/'output', lambda s: print('progress', s, flush=True))
    verify(result, reference(inspect(path)['slug']))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        from stage_doctor import Issue, source_location
        site = source_location(error)
        if isinstance(error, Issue) and error.code == 'STOCK-SCENERY':
            print('doctor-code STOCK-SCENERY', flush=True)
        elif site:
            print('doctor-site', *site, flush=True)
        sys.exit(1)
