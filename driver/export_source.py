"""Write private two-JSON trial recipes from frozen authoring inputs, without ACR."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recipe import STAGES, digest, require

# (survey, saved painting including any original photo, number of placements)
INPUTS = {
    'el-habal': (
        '38ab5c5348b62197db86a0f822359ced7c417d247535035a2c3f71cdfda17f0d',
        '77f9e5f8986c4a25e8c609b3ff0bc41e26063cdf424cc553844c9b1a572b3a4c', 698386),
    'panuco-forward': (
        '2b20f3d103fdd48997408fc18cd2ed9e44fd90a307be4d0973da2fe430715edc',
        'db9008a462ae0c3e6660840109fbc113ec72e4e1acafffe30b95a798333192ef', 1338083),
    'castle-creek': (
        '77cd80325cb12f18ea6b46abf43a569549a010bf921cbb958c140fb75f6bafa5',
        '718caebf8f9065485e681994f25cf71e5a12c07232d1bc52f197042bdbfbd708', 574482),
}


def painting(doc, key, count):
    fields = {'format', 'stage', 'revision', 'added', 'removed', 'far_away',
              'stage_dressing', 'road_texture_width_m'}
    require(fields <= doc.keys() <= fields | {'pace_note_edits', 'loading_photo'})
    require(doc['stage'] == key and doc['format'] == 'elatia-painter/1' and
            doc['removed'] == [] and len(doc['added']) == count)
    for obj in doc['added']:
        require(obj.keys() == {'id', 'asset', 'x', 'y', 'scale', 'angle', 'radius'}
                and obj['asset'].startswith('/Game/'))
    if 'pace_note_edits' in doc:
        fields.add('pace_note_edits')
    return {k:v for k, v in doc.items() if k in fields}


def export(slug, road, draft, output):
    road_hash, draft_hash, count = INPUTS[slug]
    survey = road.read_bytes()
    saved = draft.read_bytes()
    require(digest(survey) == road_hash and digest(saved) == draft_hash,
            'This is not the reviewed survey and painting pair.')
    doc = painting(json.loads(saved), STAGES[slug][0], count)
    data = json.dumps(doc, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
    with ZipFile(output, 'x') as archive:
        for name, raw in [('road.json', survey), ('painting.json', data)]:
            entry = ZipInfo(name)
            entry.create_system = 0
            archive.writestr(entry, raw, compress_type=ZIP_DEFLATED, compresslevel=3)
            print(slug, name, len(raw), archive.getinfo(name).compress_size, digest(raw), flush=True)
    with output.open('rb') as stream:
        print(slug, output.stat().st_size, hashlib.file_digest(stream, 'sha256').hexdigest(), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=STAGES)
    parser.add_argument('road', type=Path)
    parser.add_argument('painting', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    export(args.stage, args.road, args.painting, args.output)
