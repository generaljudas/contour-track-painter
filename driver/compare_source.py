"""Compare a private source rebuild against its approved original without exporting assets."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recipe import BUILD, STAGES, require
from source_recipe import cook, identity


def compare(path, original, rebuilt):
    with path.open('rb') as stream:
        slug, showcase = identity(stream)
    stage, _, _ = STAGES[slug]
    before, after = [json.loads((folder/'audit.json').read_bytes()) for folder in (original, rebuilt)]
    require(before['stage'] == after['stage'] == stage and before['game_build'] == after['game_build'] == BUILD)
    for key in ('level', 'revision', 'writers', 'native_cells', 'native_instances', 'timing_gates_m'):
        require(before[key] == after[key], 'Changed '+key)
    require(after['ground_cache_reused'] is False and not after['omitted_placement_ids'])
    photo = 'acr/Content/Stagegen/'+after['level']+'/T_LoadingPhoto.uasset'
    texture_hash = after['chunks'][photo]
    if showcase:
        require(before['project_sha256'] == after['project_sha256'] and
                before['photo_sha256'] == after['photo_sha256'])
    matched, files = 0, {}
    for role in ('world', 'paint'):
        stem, = [s for s,r in before['container_roles'].items() if role == r]
        require(Path(stem).name == stem and after['container_roles'][stem] == role)
        expected = before['container_chunks'][stem].copy()
        actual = after['container_chunks'][stem].copy()
        if role == 'paint':
            require(actual[photo] == texture_hash)
            if not showcase:
                # The original Castle Creek snapshot predates the supplied loading photo.
                require(photo not in expected)
                actual.pop(photo)
        require(expected == actual, 'A native package changed in '+role)
        matched += len(expected)
        for ext in ('.pak', '.utoc', '.ucas'):
            name = stem+ext
            with (rebuilt/name).open('rb') as f:
                result = hashlib.file_digest(f, 'sha256').hexdigest()
            require(after['file_hashes'][name] == result)
            if showcase or role == 'world' or ext == '.pak':
                require(before['file_hashes'][name] == result, 'Unexpected change in '+name)
            files[name] = dict(bytes=(rebuilt/name).stat().st_size, sha256=result, role=role)
    require(set(after['files']) == files.keys())
    print(slug, matched, 'matching packages,', int(not showcase), 'added photo(s)', flush=True)
    return dict(revision=after['revision'], project_sha256=after['project_sha256'],
                photo_sha256=after['photo_sha256'], texture_sha256=texture_hash,
                timing_gates_m=after['timing_gates_m'], files=files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('recipe', 'original', 'rebuilt', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--cook', action='store_true', help="Use this stage's extracted runtime on fresh inputs.")
    args = parser.parse_args()
    if args.cook:
        require(os.environ.get('CONTOUR_GAME_ROOT') and not args.rebuilt.exists(),
                'Set a read-only ACR source and choose a new private output folder.')
        with tempfile.TemporaryDirectory(prefix='contour-proof-') as work:
            os.environ['CONTOUR_DATA'] = work
            os.environ.pop('ACR_STAGE_LAB', None)
            audit = cook(args.recipe, args.rebuilt, lambda s: print(s, flush=True))
            with (args.rebuilt/'audit.json').open('x', encoding='utf-8') as file:
                json.dump(audit, file, separators=(',', ':'))
    result = compare(args.recipe, args.original, args.rebuilt)
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, indent=2)
        out.write('\n')
