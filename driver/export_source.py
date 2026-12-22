"""Write stage recipes with one approved loading image each from frozen authoring inputs, without ACR."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1]/'app'))
from recipe import PHOTOS, STAGES, digest, require

# (survey, saved painting including any original photo, number of placements)
INPUTS = {
    'gold-hill': (
        '23a9d3e5e4a0e7d4ca4ffef862cb29d2642e6a6e3468c1f657b18b07c20c74cc',
        '586a0bc58d18bdfb17ba5f0cabc0deee82e2bdf9fc4df015dc03e0fc73949842', 12),
    'el-habal': (
        'b4492dd4fa8569a0ee4b0babec323ffc7c21e0faa0c27476954c3b3e2ec4d339',
        '4d3f4c225f6cb03755acc12541028e54cedd413e3dca9b3057dd4abffe76e5d2', 729483),
    'panuco-forward': (
        '2b20f3d103fdd48997408fc18cd2ed9e44fd90a307be4d0973da2fe430715edc',
        'db9008a462ae0c3e6660840109fbc113ec72e4e1acafffe30b95a798333192ef', 1338083),
    'castle-creek': (
        '0150b45f644db44d4e4d7f843ac8d6f46b5e847e9f504be8af03c1188611d45c',
        '714edff306c1fc3cb2b6a6f64642498f779ce86e3ce832a2ed1f6082e6f0e9e6', 493847),
    'free-draw-hairpin': (
        '93143695249a3cec99a00f3d66b8da905d0985200ad93e7df6263aa914506682',
        '5712eb60bb8903637c0773f7dce7bbcd68e840c964784b1e3a9e9317d8593058', 92406),
}


def painting(doc, key, count):
    fields = {'format', 'stage', 'revision', 'added', 'removed', 'far_away',
              'stage_dressing', 'road_texture_width_m'}
    if key == STAGES['gold-hill'][0]:
        # The installed tables-only copy predates the public background schema.
        fields.remove('stage_dressing')
        require(doc['far_away'] == dict(preset='elatia_360', variation=0, lighting='soft'))
        require(all(p['asset'] == '/Game/Props/Dressing/OutdoorTableA/SM_OutdoorTableA' for p in doc['added']))
        doc = dict(doc, far_away=dict(preset='elatia_360', variation=0))
    require(fields <= doc.keys() <= fields | {'pace_note_edits', 'loading_photo'})
    require(doc['stage'] == key and doc['format'] == 'elatia-painter/1' and
            doc['removed'] == [] and len(doc['added']) == count)
    for obj in doc['added']:
        require(obj.keys() == {'id', 'asset', 'x', 'y', 'scale', 'angle', 'radius'}
                and obj['asset'].startswith('/Game/'))
    if 'pace_note_edits' in doc:
        fields.add('pace_note_edits')
    return {k:v for k, v in doc.items() if k in fields}


def loading_frame(slug, draft, photo):
    from loading_photo import import_photo, validate
    if slug in ('castle-creek', 'free-draw-hairpin', 'gold-hill'):
        require(photo is not None, 'Provide the approved loading PNG with --photo.')
        frame = import_photo(photo)
    else:
        require(photo is None, 'Use the embedded photo from the approved showcase draft.')
        frame = draft.get('loading_photo')
    require(frame is not None, 'Missing loading photo.')
    validate(frame)
    raw = base64.b64decode(frame['png'], validate=True)
    require(digest(raw) == PHOTOS[slug][1], 'The loading photo does not match this stage.')
    return raw


def export(slug, road, draft, output, photo=None):
    road_hash, draft_hash, count = INPUTS[slug]
    survey = road.read_bytes()
    saved = draft.read_bytes()
    require(digest(survey) == road_hash and digest(saved) == draft_hash,
            'This is not the reviewed survey and painting pair.')
    original = json.loads(saved)
    png = loading_frame(slug, original, photo)
    doc = painting(original, STAGES[slug][0], count)
    data = json.dumps(doc, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
    with ZipFile(output, 'x') as archive:
        for name, raw in [('road.json', survey), ('painting.json', data), ('loading.png', png)]:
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
    parser.add_argument('--photo', type=Path, help='Approved loading PNG for stages without an embedded image.')
    args = parser.parse_args()
    export(args.stage, args.road, args.painting, args.output, args.photo)
