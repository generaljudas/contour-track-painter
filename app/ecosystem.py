"""Find available assets for a route style or the legacy Wales collection."""
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import os
import uuid


def validate_autofill(doc):
    """Keep old drafts editable. Require a matching landscape before cooking."""
    from horizon import DUNE_PRESETS, FOREST_PRESET, IMPERIAL_PRESET

    preset = (doc.get('far_away') or {}).get('preset')
    paved = bool(doc.get('pavement'))
    for row in doc.get('added', ()):
        key = row.get('id', '')
        if key.startswith('welsh-forest-'):
            woodland = '-munster-' in key or key.startswith('welsh-forest-v2-outcrop-')
            matched = preset == FOREST_PRESET and woodland == paved
        elif key.startswith('greece-soft-fill-'):
            matched = preset in DUNE_PRESETS or preset == IMPERIAL_PRESET
            if key.startswith('greece-soft-fill-v2-i-'):
                matched = preset == IMPERIAL_PRESET
            elif key.startswith('greece-soft-fill-v2-s-'):
                matched = preset in DUNE_PRESETS
        else:
            continue
        if not matched:
            raise ValueError('The generated scenery and 360° landscape do not match. '
                             'Reapply one Autofill preset and save the draft before building.')


@lru_cache(maxsize=1)
def wales_assets():
    from host import LEVEL, SOURCE
    from project import catalog, game
    from stagegen.extract.zen import Package
    g = game()
    known = set(catalog())
    paths = [LEVEL] + sorted(p for p in g.index
        if p.startswith('acr/Content/Levels/'+SOURCE+'/_Generated_/') and p.endswith('.umap'))
    if len(paths) < 2:
        raise ValueError('The Wales stage cells could not be found in your game installation.')
    sources = sorted({str(g.index[p][0].utoc) for p in paths})
    signature = hashlib.sha256(json.dumps([g.build, [(p, Path(p).stat().st_size,
        Path(p).stat().st_mtime_ns) for p in sources]], separators=(',', ':')).encode()).hexdigest()
    cache = Path(os.environ['CONTOUR_DATA'])/'engine-state'/'wales-asset-filter.json'
    if cache.is_file():
        try:
            saved=json.loads(cache.read_bytes())
            if saved.get('signature')==signature and isinstance(saved.get('assets'),list):
                return tuple(sorted(known.intersection(saved['assets'])))
        except (OSError, ValueError, TypeError):
            pass
    found = set()
    for path in paths:
        package = Package(g.read(path))
        for name in [*package.imported_package_names(), *package.names]:
            asset = name.split('.', 1)[0]
            if asset in known:
                found.add(asset)
    # The currently tested imported-stage palette is part of this working style.
    from new_stage_cook import LOW_BOXTHORN, HIGH_GRASS
    found.update(known.intersection((LOW_BOXTHORN, HIGH_GRASS)))
    cache.parent.mkdir(parents=True,exist_ok=True)
    temp=cache.with_name(cache.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_text(json.dumps({'signature':signature,'assets':sorted(found)}),encoding='utf8')
        os.replace(temp,cache)
    finally:
        temp.unlink(missing_ok=True)
    return tuple(sorted(found))


# Named styles use the active generator's assets and the installed regional
# props. Opening a new survey need not decode every reference stage cell.
REGIONS = {
    'forest_pavement': ('AlsaceProps', 'AlsaceBuildings', 'AlsaceSignage', 'FranceTrafficSigns'),
    'forest_gravel': ('WalesProps', 'WalesBuildings', 'WalesSignage'),
    'desert_gravel': ('GreeceProps', 'GreeceBuildings', 'GreeceSignage'),
}
BASIS = {
    'forest_pavement': 'Forest Pavement · Munster woodland, roadside fixtures and French props',
    'forest_gravel': 'Forest Gravel · Welsh forest planting and props',
    'desert_gravel': 'Desert Gravel · Greece planting and props',
}


def collection(style, catalog):
    """Resolve only available local assets. Preserve the original no-parameter API."""
    if style is None:
        return dict(assets=[path for path in wales_assets() if catalog[path].get('available', True)],
                    basis='Wales stage references and the tested imported palette')
    if not isinstance(style, str) or style not in REGIONS:
        raise ValueError('Choose forest_pavement, forest_gravel or desert_gravel.')
    if style == 'forest_pavement':
        from application import require_forest_pavement
        require_forest_pavement()
        from munster_forest import ASSETS, FLOWERS
        from munster_canopy import BIRCHES
        from munster_banks import ROCKS
        from forest_posts import POST, BOARD
        from forest_rails import ASSET
        palette = {*ASSETS, *BIRCHES, FLOWERS, *ROCKS, POST, BOARD, *(ASSET+k for k in ('Begin', 'Center', 'End'))}
    elif style == 'forest_gravel':
        from forest_banks import STONE
        from forest_fill import TREES, COVER
        names = {'SM_'+n for n in TREES+COVER}
        palette = {p for p in catalog if p.startswith(('/Game/Foliage/', '/Game/Props/'))
                   and '/DestructibleTrees/' not in p and p.rsplit('/', 1)[-1] in names}
        palette.add(STONE)
    else:
        from greece_soft_fill import CLUMP, STRAW, WIDE_GRASS, load_profile
        palette = (set(load_profile()['assets']) | {CLUMP, STRAW}) - {WIDE_GRASS}
    from landmark_assets import available
    palette.update(available(style!='desert_gravel'))
    prefixes = tuple('/Game/Props/'+name+'/' for name in REGIONS[style])
    assets = sorted(p for p, a in catalog.items()
                    if a.get('available', True) and (p in palette or p.startswith(prefixes)))
    return dict(assets=assets, basis=BASIS[style])
