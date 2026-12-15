"""Freeze one verified full build into a PRIVATE reconstruction trial."""
import argparse
import json
import mmap
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recipe import BLOCK, OP, FORMAT, STAGES, Templates, check_header, inspect, require


def matching_slices(raw, template, original):
    from stagegen.extract.zen import Package
    if template == raw:
        yield 0, 0, len(raw)
    elif raw[:4] == template[:4] or original is not None:
        changed = Package(raw)
        base = original or Package(template)
        for old, new in zip(base.exports, changed.exports):
            if old.serial_size and old.serial_size == new.serial_size and (
                    base.export_bytes(old) == changed.export_bytes(new)):
                yield new.data_offset, old.data_offset, old.serial_size


def ranges(container, raw, templates, cells):
    from stagegen.extract.zen import Package
    require(all(b.method == 0 and b.csize == b.usize for b in container.blocks))
    base = Package(templates.get(1))
    positions = []
    for path, index in container.files.items():
        number = 1 if path in cells else templates.ids.get(path)
        if not number:
            continue
        offset, length = container.offlen[index]
        index, inner = divmod(offset, container.block_size)
        start = container.blocks[index].offset+inner
        positions.append((start, length, number))
    for start, length, number in sorted(positions):
        data = raw[start:start+length]
        template = templates.get(number)
        pieces = matching_slices(data, template, base if number == 1 else None)
        for pos, offset, size in sorted(pieces):
            require(raw[start+pos:start+pos+size] == template[offset:offset+size])
            yield start+pos, number, offset, size


def encode(file, output, container, templates, cells):
    with file.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        pos = 0
        copied = 0

        def literal(end):
            nonlocal pos
            require(pos <= end <= len(raw))
            while pos < end:
                size = min(end-pos, BLOCK)
                output.write(OP.pack(0, 0, size))
                output.write(raw[pos:pos+size])
                pos += size

        if file.suffix == '.ucas':
            for start, number, offset, size in ranges(container, raw, templates, cells):
                literal(start)
                output.write(OP.pack(number, offset, size))
                pos += size
                copied += size
        literal(len(raw))
        return copied


def export(slug, source, target, version):
    import project
    from stagegen.extract.iostore import Container
    from stage_management import digest, regular
    audit = project.read(source/'audit.json')
    require(not audit.get('incremental_parent_source'), 'Choose a full, verified build.')
    row = {key: audit[key] for key in ('stage', 'level', 'title', 'game_build', 'reverse',
                                        'timing_gates_m', 'revision', 'project_sha256')}
    row.update(format=FORMAT, slug=slug, version=version, files={}, photo=bool(audit.get('loading_photo')))
    check_header(row)
    cells = {'acr/Content/Levels/'+row['level']+'/_Generated_/'+entry['copy_id']+'.umap'
             for entry in audit['records']}
    require(len(cells) == audit['native_cells'])
    templates = Templates(project.game(), row['level'])
    with ZipFile(target, 'x', ZIP_DEFLATED, compresslevel=2) as archive:
        for stem, role in audit['container_roles'].items():
            if role == 'menu':
                continue
            require(role in ('world', 'paint') and Path(stem).name == stem)
            archive_file = Container(str(source/(stem+'.utoc')))
            if role == 'paint':
                require(cells <= archive_file.files.keys())
            for suffix in ('.utoc', '.pak', '.ucas'):
                name = stem+suffix
                file = regular(source/name)
                require(digest(file) == audit['file_hashes'][name], 'Changed build file '+name)
                # Give each driver release its own increasing private overlay priority,
                # even when the publisher starts with a fresh showcase workspace.
                if role == 'paint':
                    name = stem.rsplit('_', 2)[0]+'_'+str(81+version)+'_P'+suffix
                with archive.open(name, 'w', force_zip64=True) as out:
                    copied = encode(file, out, archive_file, templates, cells)
                row['files'][name] = dict(bytes=file.stat().st_size, role=role,
                                          sha256=audit['file_hashes'][stem+suffix], local_bytes=copied)
                print(slug, role, suffix, file.stat().st_size, copied, flush=True)
        row['templates'] = templates.hashes
        archive.writestr('stage.json', json.dumps(row, sort_keys=True))
    with ZipFile(target) as archive:
        require(inspect(archive) == row)
    print('PRIVATE ONLY', target.stat().st_size, digest(target), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=STAGES)
    parser.add_argument('build', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--version', type=int, default=1)
    args = parser.parse_args()
    export(args.stage, args.build.resolve(strict=True), args.output, args.version)
