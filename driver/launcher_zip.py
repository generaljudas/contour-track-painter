"""Build a private, one-stage ZIP. Only ACR Launcher installs this edition."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import menu_audit
import recipe
import source_recipe
import stage_doctor
from stage_doctor import Issue, check
from worker import game_root, inventory, send

GROUP = 'Contour Panuco Forward'
NAME = 'Contour-Panuco-Forward-Edition-7.zip'


def expected_files(row):
    # Pin the standalone, stock-based menu as well as the six Edition 7 files.
    stem = 'pakchunk99-ContourMenuLidar50fc9107d53d_1_P'
    return {n: (f['bytes'], f['sha256']) for n, f in row['files'].items()} | {
        stem+'.pak': (347, '75e7144577253917f6da7312ef5e585b12fb728226a22b0938323751a6b555cd'),
        stem+'.utoc': (1080, '700d9a22a11d94181b12cbc7d3109cfcc1fd52f5be1e8abeed26960bcec4ac23'),
        stem+'.ucas': (70256, 'b29a4c1511f03ccec741cb99dd48cf9be13c33b6c947e7af7d7173bb0772f7c1'),
    }


def verify_zip(path, expected):
    expected = {GROUP+'/'+n: info for n, info in expected.items()}
    check(path.resolve() == path and path.is_file() and
          path.stat().st_size <= sum(size for size, _ in expected.values()) + 1024**2, 'ZIP-VERIFY')
    try:
        with ZipFile(path) as archive:
            check(sorted(archive.namelist()) == sorted(expected), 'ZIP-VERIFY')
            for name, (size, digest) in expected.items():
                check(archive.getinfo(name).file_size == size, 'ZIP-VERIFY')
                with archive.open(name) as stream:
                    check(hashlib.file_digest(stream, 'sha256').hexdigest() == digest, 'ZIP-VERIFY')
    except BadZipFile as error:
        raise Issue('ZIP-VERIFY') from error


def write_zip(folder, destination, expected):
    # The parent is a fresh directory on the destination volume. Windows rename
    # fails if another process created the target after the opening check.
    check(len(expected) == 9 and all(Path(n).name == n and Path(n).suffix in
          ('.pak', '.utoc', '.ucas') for n in expected), 'ZIP-VERIFY')
    partial = folder/'archive.partial'
    with ZipFile(partial, 'x', ZIP_DEFLATED, compresslevel=1) as archive:
        for name in sorted(expected):
            archive.write(folder/name, GROUP+'/'+name)
    verify_zip(partial, expected)
    check(not os.path.lexists(destination), 'ZIP-EXISTS')
    partial.rename(destination)


def stage_files(game, folder, row):
    import loading_screens
    import new_stage_menu
    from stage_management import digest
    inventory(game, folder, row)
    # Keep the stock GameFS index and read handles. Resolve all optional menu
    # overlays against an empty temporary tree, even on a heavily modded PC.
    from copy import copy
    isolated = copy(game)
    isolated.paks = folder/'empty'/'Paks'
    stem = 'pakchunk99-ContourMenuLidar'+row['stage'][6:]+'_1_P'
    photo = loading_screens.menu_patch(isolated, row['level'], photo=row['photo'], clear=True)
    menu = new_stage_menu.build_menu(isolated, None, folder, stem, row['level'], row['title'],
                                     row['timing_gates_m'], loading=photo, reverse=False, community=True)
    check(menu['location'] == menu_audit.COMMUNITY_LOCATION and menu['created'], 'MENU-LINK')
    expected = {n: (f['bytes'], f['sha256']) for n, f in row['files'].items()}
    check(set(menu['files']) == {stem+ext for ext in ('.pak', '.utoc', '.ucas')}, 'ZIP-VERIFY')
    expected.update({n: ((folder/n).stat().st_size, digest(folder/n)) for n in menu['files']})
    audit = menu_audit.Audit(isolated, [], False)
    audit.inspect([])
    audit.validate([folder/n for n in expected], row['level'], False)
    return expected


def export(report, kit):
    os.environ['CONTOUR_SETUP_STOCK_ONLY'] = '1'
    os.environ.pop('ACR_STAGE_LAB', None)
    import application
    report.step = 'Steam discovery'
    root = game_root(report)
    path = kit/'stage.recipe'
    row = source_recipe.inspect(path)
    check(row['slug'] == 'panuco-forward' and row['version'] == 7, 'LOCAL-VERIFY')
    report.step = 'ZIP destination'
    target = Path(os.environ['LOCALAPPDATA'])/'ContourDrivers'/'Exports'
    check(target.is_absolute() and target.resolve() == target and not target.drive.startswith('\\\\')
          and root != target and root not in target.parents, 'REDIRECT')
    destination = target/NAME
    if os.path.lexists(destination):
        report.step = 'existing ZIP readback'
        send('progress', message='Checking all nine files in your existing ZIP…')
        try:
            verify_zip(destination, expected_files(row))
        except Issue as error:
            raise Issue('ZIP-EXISTS') from error
        report.facts.append('All nine ZIP files match Edition 7. Existing ZIP reused.')
        return destination
    # The temporary cook is removed before compression starts.
    size = sum(f['bytes'] for f in row['files'].values())
    for _, needed, free in stage_doctor.capacity([('export', target, 2*size)]):
        report.facts.append('Space for local ZIP and build — '+('enough including reserve' if free >= needed
                             else 'free another '+stage_doctor.gb(needed-free)))
        check(free >= needed, 'SPACE')
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='build-', dir=target) as temp:
        folder = Path(temp)
        os.environ.update(CONTOUR_DATA=str(folder/'workspace'), CONTOUR_GAME_ROOT=str(root))
        application.configure()
        import project
        game = project.game()
        check(game.paks == root/'acr/Content/Paks' and game.build == recipe.BUILD, 'STEAM-BUILD')
        report.step = 'stage reconstruction'
        source_recipe.reconstruct(path, folder, game, row, lambda text: send('progress', message=text))
        report.step = 'stage and photo checks'
        send('progress', message='Checking the road, scenery, loading photo and the new stage menu…')
        expected = stage_files(game, folder, row)
        check(expected == expected_files(row), 'ZIP-VERIFY')
        report.facts.append('Six stage files match Edition 7. Forward and loading photo links verified.')
        report.step = 'ZIP creation and readback'
        send('progress', message='Packing nine files for ACR Launcher and verifying the ZIP…')
        write_zip(folder, destination, expected)
    report.facts.append('Verified one local ZIP. ACR Launcher handles installation and menu merging.')
    return destination


def main():
    report = stage_doctor.Report()
    report.phase, report.action = 'EXPORT', 'launcher ZIP'
    report.facts.append('Local export only. Existing mod tables were not checked or changed.')
    try:
        path = export(report, Path(__file__).resolve().parent)
        send('exported', location=str(path), doctor=report.result(step='ZIP ready'))
        return 0
    except Exception as error:
        send('error', doctor=report.result(error))
        return 1


if __name__ == '__main__':
    sys.exit(main())
