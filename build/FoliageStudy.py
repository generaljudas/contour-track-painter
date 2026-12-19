"""Measure the stock catalog on Windows or replay a starter fill without ACR."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import time


@contextmanager
def isolated(game_root=None):
    """Keep the editor's saved paintings, caches and ownership database out of the study."""
    with tempfile.TemporaryDirectory(prefix='contour-study-') as scratch:
        root = Path(scratch)
        for name in list(os.environ):
            if name.startswith(('ACR_', 'CONTOUR_')):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=str(root / 'profile'), CONTOUR_DATA=str(root / 'data'),
                          CONTOUR_GAME_ROOT=str(game_root or root / 'no-game'))
        yield


def measure(game_root, destination):
    # Run using the complete Windows package's isolated Python and its pinned decoder.
    import numpy as np
    import project
    import assets
    import greece_soft_fill as fill
    from bootstrap import game_info

    build = game_info(game_root)['build']
    if project.game().build != build or project.game().paks.resolve() != (game_root/'acr/Content/Paks').resolve():
        raise ValueError('Unexpected stock game location.')
    names = sorted(set(fill.load_profile()['assets']) | {fill.CLUMP, fill.STRAW})
    installed = project.catalog()
    radii = {str(i): float(np.max(np.linalg.norm(assets.mesh(a)[3][:, :2], axis=1))/100.)
             for i, a in enumerate(names) if a in installed and '/Trees/' in a}
    data = dict(build=build, profile=fill.PROFILE_SHA256,
                missing_indices=[i for i, a in enumerate(names) if a not in installed], tree_radii_m=radii)
    with destination.open('x', encoding='utf-8') as file:
        json.dump(data, file, indent=2)
    print(f'{len(names)} catalog checks, {len(radii)} tree radii. No game payloads exported.')


def measured_inputs(data, names, build, profile):
    if data.get('build') != build or data.get('profile') != profile:
        raise ValueError('Measurements must match the required Steam build and statistical profile.')
    missing = data['missing_indices']
    if (not isinstance(missing, list) or any(type(i) is not int or not 0 <= i < len(names) for i in missing)
            or len(missing) != len(set(missing))):
        raise ValueError('Invalid availability data.')
    installed = {a for i, a in enumerate(names) if i not in missing}
    expected = {str(i): a for i, a in enumerate(names) if '/Trees/' in a and a in installed}
    radii = data['tree_radii_m']
    if (not isinstance(radii, dict) or radii.keys() != expected.keys()
            or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in radii.values())):
        raise ValueError('A tree measurement is missing or invalid.')
    return installed, {a: radii[i] for i, a in expected.items()}


def signatures(rows):
    precise = hashlib.sha256()
    millimetres = hashlib.sha256()
    for row in rows:
        key = (row["id"] + "\t" + row["asset"] + "\n").encode()
        x, y, angle, scale, radius = (row[k] for k in ("x", "y", "angle", "scale", "radius"))
        precise.update(key + struct.pack("<5d", x, y, angle, scale, radius))
        millimetres.update(key + struct.pack("<5q", round(x * 1000), round(y * 1000),
                                            round(angle * 1e6), round(scale * 1e6), round(radius * 1000)))
    return {"exact_sha256": precise.hexdigest(), "rounded_sha256": millimetres.hexdigest()}


def study(starter, measurements):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
    import project
    import imported_track
    import greece_soft_fill as fill
    from bootstrap import SUPPORTED_BUILD

    start = time.perf_counter()
    raw = measurements.read_bytes()
    names = sorted(set(fill.load_profile()['assets']) | {fill.CLUMP, fill.STRAW})
    installed, radii = measured_inputs(json.loads(raw), names, SUPPORTED_BUILD, fill.PROFILE_SHA256)
    route = project.track(imported_track.create_starter(starter)['stage'])
    ready = time.perf_counter()
    result = fill.generate_for_catalog(route, lambda: installed, radii.__getitem__, sections=False)
    generated = time.perf_counter()
    signatures_by_precision = signatures(result['placements'])
    return dict(starter=starter, road=route.hash, build=SUPPORTED_BUILD,
                measurements_sha256=hashlib.sha256(raw).hexdigest(),
                load_seconds=round(ready-start, 3), generation_seconds=round(generated-ready, 3),
                stats=result['stats'], **signatures_by_precision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    source = commands.add_parser('measure', help='Read stock catalog in a complete Windows package')
    source.add_argument('game', type=Path)
    source.add_argument('destination', type=Path)
    replay = commands.add_parser('study', help='Generate statistics for a bundled starter. No game needed.')
    replay.add_argument('measurements', type=Path)
    replay.add_argument('--starter', default='hafren-ridge')
    args = parser.parse_args()
    if args.command == 'measure':
        game = args.game.resolve(strict=True)
        dest = args.destination.resolve()
        mods = (game / 'acr/Content/Paks/~mods').resolve()
        if dest.is_relative_to(game) or dest.is_relative_to(mods) or dest.suffix.lower() != '.json':
            parser.error('Use a new JSON file outside the game.')
        with isolated(game):
            measure(game, dest)
    else:
        with isolated():
            print(json.dumps(study(args.starter, args.measurements), allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
