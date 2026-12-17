"""Verify all three photo recipes and their shared menu without installing a stage."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recipe import BUILD, PHOTOS, STAGES, digest, require
import source_recipe


def check(root, recipes):
    import project
    import loading_screens as screens
    import new_stage_menu as menus
    from PIL import Image
    from stagegen.build.tables import Table
    from stagegen.extract.zen import Package

    stock = project.game()
    require(stock.build == BUILD)
    # Read stock through the real provider. Keep overlay discovery and output
    # inside the disposable directory, independent of any live installation.
    game = SimpleNamespace(paks=root/'fixture', read=stock.read, index=stock.index)
    mods = game.paks/'~mods'
    mods.mkdir(parents=True)
    seen = set()
    for priority, path in enumerate(recipes, 81):
        row = source_recipe.inspect(path)
        slug, level = row['slug'], row['level']
        require(row['photo'] and level not in seen)
        seen.add(level)
        with ZipFile(path) as archive:
            require(digest(archive.read('loading.png')) == PHOTOS[slug][1])
            with archive.open('loading.png') as stream, Image.open(stream) as frame:
                require(frame.format == 'PNG' and frame.mode == 'RGB' and frame.size == (1920, 1080))
                raw, visible = screens.texture(stock.read(screens.TEMPLATE), frame, screens.stage_texture(level))
                require(digest(raw) == row['texture_sha256'] and visible.tobytes() == frame.tobytes())
        loading = screens.menu_patch(game, level, photo=row['photo'], clear=True)
        stem = f"pakchunk99-ContourMenuLidar{row['stage'][6:]}_{priority}_P"
        result = menus.build_menu(game, None, root/'menus', stem, level, row['title'],
                                  row['timing_gates_m'], loading=loading, reverse=False)
        for name in result['files']:
            require(Path(name).name == name)
            shutil.copyfile(root/'menus'/name, mods/name)
        table = Table(Package(screens.table_source(game, mods)[1]))
        require({n for n, _ in table.rows if n.startswith('Contour')} == seen)
        for world in seen:
            require(table.row(world)[18:26] == table.fname(screens.stage_texture(world)))
        print(slug, 'pixels and', len(seen), 'loading row(s) verified', flush=True)
    require(seen == {'ContourLidar'+key[6:] for key, _, _ in STAGES.values()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recipes', type=Path, nargs=len(STAGES))
    args = parser.parse_args()
    require(os.environ.get('CONTOUR_GAME_ROOT'), 'Set a supported read-only game source.')
    with tempfile.TemporaryDirectory(prefix='contour-photos-') as tmp:
        os.environ.update(CONTOUR_DATA=tmp, LOCALAPPDATA=tmp)
        os.environ.pop('ACR_STAGE_LAB', None)
        check(Path(tmp), args.recipes)
