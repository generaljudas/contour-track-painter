"""Find catalog assets referenced by the installed Wales stage and cells."""
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import os
import uuid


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
