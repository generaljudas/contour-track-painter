"""Count every literal and template byte in a private v1 trial. No unpacked outputs."""
import argparse
from collections import Counter
import json
import re
import struct
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recipe import check_header, require

# Zero denotes a literal. Otherwise this is a 1-based stock template, offset, length.
OP = struct.Struct('<III')
MAX_BYTES = 4 * 1024**3


def inspect(archive):
    from new_stage_install import _complete, _stem_role
    entries = archive.infolist()
    require(len(entries) == 7 and all(e.filename == e.orig_filename and
            not e.flag_bits & 1 and e.compress_type == ZIP_DEFLATED and
            0 < e.file_size <= MAX_BYTES for e in entries))
    require(archive.getinfo('stage.json').file_size <= 65536)
    row = json.loads(archive.read('stage.json'))
    check_header(row, 'contour-private-recipe/1')
    files = row['files']
    require(len(files) == 6 and set(archive.namelist()) == set(files) | {'stage.json'})
    _complete(files)
    roles = {}
    for name, info in files.items():
        require(re.fullmatch(r'[a-zA-Z0-9_-]+\.(?:utoc|pak|ucas)', name))
        stem = Path(name).stem
        _stem_role(row['stage'], stem, info['role'])
        roles[stem] = info['role']
        require(type(info['bytes']) is int and info['bytes'] > 0 and
                re.fullmatch('[a-f0-9]{64}', info['sha256']))
    require(sorted(roles.values()) == ['paint', 'world'] and
            sum(f['bytes'] for f in files.values()) <= MAX_BYTES)
    return row


def regions(source, name, audit, cells, length):
    from host import FORWARD
    from stagegen.extract.iostore import Container
    role = audit['container_roles'][Path(name).stem]
    if not name.endswith('.ucas'):
        yield length, 'container (stub/index)'
        return
    toc = Container(str(source/Path(name).with_suffix('.utoc')))
    require(all(b.method == 0 and b.csize == b.usize for b in toc.blocks))
    items = []
    for path, i in toc.files.items():
        off, size = toc.offlen[i]
        block, inner = divmod(off, toc.block_size)
        start = toc.blocks[block].offset+inner
        stem = Path(path).stem
        if role == 'world':
            category = 'world (map, physics, notes, cells)'
        elif stem in cells:
            category = 'paint (scenery groups)'
        elif stem == FORWARD or stem == audit['level']:
            category = 'paint (map, road, replay)'
        elif '/_Generated_/' in path:
            category = 'paint (dressing and course)'
        elif stem == 'T_LoadingPhoto':
            category = 'paint (loading photo)'
        elif '/ContinuousGround/' in path:
            category = 'paint (ground artwork)'
        else:
            raise ValueError('Unclassified package '+path)
        items.append((start, size, category))
    end = 0
    for start, size, category in sorted(items):
        require(start >= end)
        if start > end:
            yield start, 'container (headers/padding)'
        end = start + size
        yield end, category
    if end < length:
        yield length, 'container (headers/padding)'


def report(recipe, source):
    counts = {key:Counter() for key in ('local', 'literal')}
    audit = json.loads((source/'audit.json').read_bytes())
    cells = {r['copy_id'] for r in audit['records']}
    with ZipFile(recipe) as archive:
        row = inspect(archive)
        require(row['stage'] == audit['stage'])
        for name, metadata in row['files'].items():
            require(metadata['sha256'] == audit['file_hashes'][name])
            spans = iter(regions(source, name, audit, cells, metadata['bytes']))
            end, category = next(spans)
            position = copied = 0
            with archive.open(name) as stream:
                while header := stream.read(OP.size):
                    template, offset, size = OP.unpack(header)
                    require(size and position + size <= metadata['bytes'])
                    if not template:
                        require(len(stream.read(size)) == size)
                    else:
                        copied += size
                    while size:
                        if position == end:
                            end, category = next(spans)
                        count = min(size, end-position)
                        counts['local' if template else 'literal'][category] += count
                        position += count
                        size -= count
            require(copied == metadata['local_bytes'] and position == metadata['bytes'])
    return dict(stage=row['slug'], compressed=recipe.stat().st_size,
                literal_bytes=counts['literal'].total(), local_bytes=counts['local'].total(), **counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recipe', type=Path)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.recipe, args.source), sort_keys=True))
