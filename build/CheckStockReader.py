"""Compare the bundled editor's two stock read paths without opening a project."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from time import perf_counter


def sample(items, count):
    # Use a stable spread across the sorted catalog, including the ends.
    if len(items) <= count:
        return items
    return [items[i * (len(items) - 1) // (count - 1)] for i in range(count)]


def requests(catalog, stock):
    meshes = sorted((a for a in catalog.values() if a.get('available', True)), key=lambda a: a['path'])
    selected = [a for a in meshes if a['featured']] + sample([a for a in meshes if not a['featured']], 100)
    paths = ['acr/Content/' + a['path'][6:] + '.uasset' for a in selected]
    bulk = sample(sorted(p for p, (container, idx) in stock.index.items()
                         if p.endswith('.ubulk') and 1024**2 < container.offlen[idx][1] < 22 * 1024**2), 8)
    return [(p, None) for p in paths + bulk] + [(p, 91) for p in paths[:5] + bulk]


def measure(stock, items, callers):
    def read(item):
        path, prefix = item
        data = stock.read(path) if prefix is None else stock.read_prefix(path, prefix)
        return len(data), hashlib.sha256(data).digest()

    start = perf_counter()
    with ThreadPoolExecutor(callers) as pool:
        values = list(pool.map(read, items))
    return values, round(perf_counter() - start, 4)


def run(app, catalog_pass):
    sys.path.insert(0, str(app))
    import project
    import stock_reader

    if not stock_reader.available() or not stock_reader.NODE.samefile(shutil.which('node') or sys.executable):
        raise RuntimeError('Use a complete bundled build with its Node runtime and pinned WASM decoder.')
    stock = project.game()
    if getattr(stock, 'block_decoder', None) is not stock_reader.decode_blocks:
        raise RuntimeError('Expected the bundled editor reader.')
    from copy import copy
    single = copy(stock)
    single.block_decoder = None
    catalog = project.catalog()
    items = requests(catalog, stock)
    if not items:
        raise RuntimeError('No readable stock sample.')
    baseline, seconds = measure(single, items, 1)
    summary = dict(reads=len(items), bytes=sum(size for size, _ in baseline), single_s=seconds)
    for callers in (1, 4):
        values, elapsed = measure(stock, items, callers)
        if values != baseline:
            raise AssertionError('Stock bytes differ from the one-shot reader.')
        summary[f'shared_{callers}_s'] = elapsed
    print(json.dumps(summary), flush=True)
    if catalog_pass:
        import assets
        counts = Counter()
        start = perf_counter()
        for asset in catalog.values():
            if asset.get('available', True):
                data = assets.render_thumbnail(asset['path'], 0.)
                counts[assets.preview_mode(data)] += 1
        print(json.dumps(dict(previews=counts, seconds=round(perf_counter() - start, 2))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=Path(__file__).resolve().parents[1] / 'app')
    parser.add_argument('--catalog', action='store_true', help='Render all available previews in memory and count modes.')
    args = parser.parse_args()
    if not os.environ.get('CONTOUR_GAME_ROOT') or os.environ.get('CONTOUR_SETUP_STOCK_ONLY') == '1':
        parser.error('Set CONTOUR_GAME_ROOT for local read-only use outside Setup.')
    app = args.app.resolve()
    with tempfile.TemporaryDirectory(prefix='contour-check-reader-') as temp:
        os.environ.update(LOCALAPPDATA=temp, CONTOUR_DATA=temp, ACR_STAGE_LAB=str(app / 'engine'),
                          CONTOUR_BUNDLED_ENGINE='1')
        for name in ('NODE_OPTIONS', 'NODE_PATH', 'ACR_OODLE_DLL'):
            os.environ.pop(name, None)
        run(app, args.catalog)


if __name__ == '__main__':
    main()
