"""Exercise each individual removal and restore in a ShowcaseSmoke fixture."""
from pathlib import Path
import os
import sys
from unittest.mock import patch


def main(work):
    if not __debug__ or not sys.flags.isolated:
        raise ValueError('Use the extracted runtime in isolated mode with assertions.')
    profile, data = work/'profile', work/'workspace'
    if Path(os.environ['LOCALAPPDATA']).resolve() != profile or Path(os.environ['CONTOUR_DATA']).resolve() != data:
        raise ValueError('Use the same disposable profile and workspace as ShowcaseSmoke.')
    import project
    import stage_management as manager
    import new_stage_install as install
    import showcases

    game = project.game()
    paks = work/'Steam/steamapps/common/ACR Fixture/acr/Content/Paks'
    mods = paks/'~mods'
    if mods.resolve() != mods or game.paks.resolve() == paks:
        raise ValueError('Expected a local fixture without redirects.')
    assert work in install.RECEIPT.resolve().parents
    assert work in manager.operations_root().resolve().parents
    expected = {r['key'] for r in showcases.catalog()}
    rows = manager.registry()['stages']
    assert set(rows) == expected
    for key, row in rows.items():
        assert row['state'] == 'installed' and Path(row['workspace']).resolve() == data
        assert Path(row['physical_destination']) == mods
        assert Path(row['source']).resolve().parent == data/'builds'
        assert work in install._catalog_path(key).resolve().parents

    class Fixture:
        def __getattr__(self, name):
            return getattr(game, name)

    fixture = Fixture()
    fixture.paks = paks
    before = {f.name:manager.digest(f) for f in mods.iterdir() if f.is_file()}
    catalogs = {key:install._catalog_path(key).read_bytes() for key in rows}
    with patch.object(project,'game',return_value=fixture), patch.object(manager,'game_closed'):
        for key, row in rows.items():
            plan = manager.prepare(key)
            assert Path(plan['destination']) == mods
            identity = plan['id']
            detail = manager.read(Path(plan['recovery']).parent/'plan.json')
            retired = set(detail['retired_menus'])
            assert set(detail['remove']) == set(row['files']) | retired
            assert manager.apply(identity, identity)['state'] == 'uninstalled'
            assert manager.registry()['stages'][key]['state'] == 'uninstalled'
            assert not install._catalog_path(key).exists()
            for name, digest in before.items():
                if name in detail['remove']:
                    assert not (mods/name).exists()
                else:
                    assert manager.digest(mods/name) == digest
            for other in rows.keys() - {key}:
                provider = manager.read(install._catalog_path(other))['provider']
                assert manager.digest(mods/provider) == detail['install'][provider]['sha256']
            assert manager.restore(identity, identity)['state'] == 'restored'
            assert manager.registry()['stages'] == rows
            assert install._catalog_path(key).read_bytes() == catalogs[key]
            assert {f.name:manager.digest(f) for f in mods.iterdir() if f.is_file()} == before
            print('Verified removal, peer preservation and recovery', key, flush=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
