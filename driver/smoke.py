"""Run with the extracted trial's isolated Python and a disposable Steam fixture."""
import importlib.util
import os
from pathlib import Path
import sys
import time
import uuid


def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    home = root/'profile/ContourDrivers'
    game = root/'steam/steamapps/common/ACR Fixture'
    mods = game/'acr/Content/Paks/~mods'
    if not sys.flags.isolated or not __debug__ or (game/'acr.exe').exists():
        raise ValueError('Use the isolated Python and a fresh Steam fixture.')
    for path in (game, mods, home, root/'profile'):
        if path != path.resolve() or root not in path.parents:
            raise ValueError('Redirected fixture.')
    os.environ.update(LOCALAPPDATA=str(root/'profile'), CONTOUR_DATA=str(home),
                      CONTOUR_GAME_ROOT=str(game))
    os.environ.pop('ACR_STAGE_LAB', None)
    import worker
    import stage_management as sm
    from maintenance import InstalledApps
    from recipe import STAGES
    from bootstrap import game_info
    assert Path(game_info(game)['game']) == game
    assert root in sm.registry_path().resolve().parents
    # Exercise winreg in a throwaway per-run key, never in Installed apps.
    import winreg
    key = r'Software\ContourDriverFixture-'+uuid.uuid4().hex
    apps = InstalledApps(home, root=key)
    start = time.monotonic()

    def report(msg):
        print(round(time.monotonic()-start, 2), msg, flush=True)

    def driver(slug):
        kit = root/'kits'/slug
        assert kit.resolve() == kit and root in kit.parents
        # The production process starts from a different kit for each stage.
        # Load the matching trial checksum table and child interpreter here too.
        spec = importlib.util.spec_from_file_location('source_recipe', kit/'source_recipe.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        worker.source_recipe = module
        return worker.Driver(kit, home, game, apps, report)

    def run(slug, action):
        instance = driver(slug)
        report((slug, instance.status(), action))
        with patch.object(sys, 'executable', str(instance.kit/'runtime/python/python.exe')):
            review = instance.prepare(action)
        report((review['id'], len(review['files'])))
        try:
            instance.apply('wrong-approval')
        except ValueError:
            pass
        else:
            raise AssertionError('The wrong plan ID was accepted.')
        instance.apply(review['id'])
        entry = apps.existing(instance.stage)
        if action == 'uninstall':
            assert not entry
        else:
            assert entry == apps.command(instance.record)
        report('committed '+action)
        return instance

    def check(slugs):
        import new_stage_menu as menus
        import loading_screens
        from stagegen.build.tables import Table
        from stagegen.extract.zen import Package
        g, dest = sm.game_context()
        assert dest == mods
        _, raw, _ = menus._menu_sources(g, None, None)
        data = [raw[k] for k in menus.TABLE_PATHS]+[loading_screens.table_source(g, mods)[1]]
        levels, tracks, variants, locations, photos = [Table(Package(r)) for r in data]
        if not slugs:
            assert not list(mods.iterdir()), 'A managed overlay was left after the last removal.'
        ids = {STAGES[k][0] for k in slugs}
        worlds = {'ContourLidar'+k[6:] for k in ids}
        assert len(variants.rows) == 60+len(ids)
        for table in (levels, tracks):
            assert {n for n,_ in table.rows if n.startswith('Contour')} == worlds
        assert {n for n,_ in photos.rows if n.startswith('Contour')} == worlds
        for level in worlds:
            path = loading_screens.stage_texture(level)
            assert photos.row(level)[18:26] == photos.fname(path)
        assert {n for n,_ in variants.rows if n.startswith('Contour')} == {k+'FullForward' for k in worlds}
        assert {n for n in locations.handles(locations.row('Wales'),'Tracks') if n.startswith('Contour')} == worlds
        assert {k for k,r in sm.registry()['stages'].items() if r['state']=='installed'} == ids
        for k in ids:
            desc = sm.read(root/'profile/CreatorRallyQuickDrive/catalogs'/('contour-'+k+'.json'))
            assert desc['sha256'] == sm.digest(mods/desc['provider'])
            for name, info in sm.registry()['stages'][k]['files'].items():
                sm.require(mods/name, info)
        report((sorted(slugs), len(variants.rows), 'verified'))

    # Model a closed *fixture* while an unrelated live Steam session can be active.
    # Never load these test doubles from an installer or patch a real destination.
    from unittest.mock import patch
    import new_stage_install
    assert sm.game_context()[1] == mods
    assert new_stage_install.RECEIPT.resolve().is_relative_to(home)
    assert not list(game.rglob('*.exe')) and not mods.exists()
    names = list(STAGES)
    with patch.object(sm, 'game_closed', side_effect=RuntimeError("Game open")):
        try:
            driver(names[0]).prepare('install')
        except RuntimeError as error:
            assert str(error) == "Game open" and not mods.exists()
        else:
            raise AssertionError("Did not refuse a running fixture")
    with patch.object(sm, 'game_closed'), patch.object(new_stage_install, 'closed'):
        if sys.argv[2:] == ['--update']:
            update_trial(names[0], driver, run, check, sm, apps)
        else:
            exercise(names, run, check, sm, mods, STAGES)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
    report('all trial operations passed')


def update_trial(name, driver, run, check, sm, apps):
    initial = run(name, 'install')
    check([name])
    later = run('next', 'update')
    check([name])
    assert initial.record['version'] < later.current()['version']
    assert driver(name).status() == ['uninstall']
    # Simulate power loss after the files committed and before closing the journal.
    # Recreate the original cache removed by this successful test update.
    apps.cache(initial.record, initial.kit)
    log = dict(action='update', id=later.review['id'], old=initial.record,
               new=later.record, source=later.folder.name)
    sm.atomic(later.journal, sm.packed(log))
    recovery = driver('next')
    assert recovery.status() == ['recover']
    recovery.apply(recovery.prepare('recover')['id'])
    assert recovery.current() == initial.record
    assert apps.existing(initial.stage) == apps.command(initial.record)
    check([name])
    run(name, 'uninstall')
    check([])


def exercise(names, run, check, sm, mods, STAGES):
    for i, name in enumerate(names):
        run(name, 'install')
        check(names[:i+1])
    print('All three installed', flush=True)
    # Remove one disposable private file and repair it using the local recipe.
    row = sm.registry()['stages'][STAGES[names[0]][0]]
    file = next(n for n in row['files'] if n.endswith('.pak'))
    assert sm.private_file(row['stage'], file) and (mods/file).resolve().parent == mods
    (mods/file).unlink()
    run(names[0], 'repair')
    check(names)
    for i, name in enumerate(names):
        run(name, 'uninstall')
        check(names[i+1:])


if __name__ == '__main__':
    main()
