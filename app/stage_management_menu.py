"""Remove one private Contour registration, preserving every other table row."""
import hashlib
import re
import struct
from pathlib import Path


def remove_stage(game, level, destination, stem):
    from new_stage_menu import TABLE_PATHS, _menu_sources
    from project import REMIX
    from stagegen.build import container_header as headers, tables
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    if not re.fullmatch(r'ContourLidar[0-9a-f]{12}', level):
        raise ValueError('Only private Contour LiDAR registrations are supported.')
    if not re.fullmatch(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P', stem):
        raise ValueError('Invalid replacement menu name.')
    stock = tables.Table(Package(game.read(tables.T_LEVELS)))
    if level in {key for key, _ in stock.rows}:
        raise ValueError('Stock stages cannot be uninstalled.')
    sources, original, providers = _menu_sources(game, None, level)
    old = [tables.Table(Package(original[path])) for path in TABLE_PATHS]
    edited = [tables.Table(Package(original[path])) for path in TABLE_PATHS]
    levels, tracks, variants, locations = edited
    variant = level + 'FullForward'
    for table, key in ((levels, level), (tracks, level), (variants, variant)):
        table.row(key)  # Missing or partial registrations must not be guessed.
    if (tracks.handles(tracks.row(level), 'TracksVariants') != [variant]
            or tracks.handles(tracks.row(level), 'Levels') != [level]
            or variants.handles(variants.row(variant), 'Tracks') != [level]):
        raise ValueError('This stage does not have a supported Forward-only registration.')
    removed = [{level}, {level}, {variant}, set()]
    for table, keys in zip(edited, removed):
        table.rows = [[key, row] for key, row in table.rows if key not in keys]
    changed_locations = []
    for key, row in locations.rows:
        before = locations.handles(row, 'Tracks')
        if level in before:
            locations.keep_handles(row, 'Tracks', set(before) - {level})
            if locations.handles(row, 'Tracks') != [name for name in before if name != level]:
                raise ValueError('Another stage location link changed.')
            changed_locations.append(key)
    if not changed_locations:
        raise ValueError('The installed stage has no location entry.')
    payloads = {path: table.build() for path, table in zip(TABLE_PATHS, edited)}
    actual = [tables.Table(Package(payloads[path])) for path in TABLE_PATHS]
    audit = []
    for number, (before, after, deleted) in enumerate(zip(old, actual, removed)):
        expected = [key for key, _ in before.rows if key not in deleted]
        if [key for key, _ in after.rows] != expected or before.names != after.names:
            raise ValueError('An unrelated menu row or name changed.')
        retained = hashlib.sha256()
        for key, row in before.rows:
            if key in deleted:
                continue
            expected_row = bytearray(row)
            if number == 3 and key in changed_locations:
                before.keep_handles(expected_row, 'Tracks', set(before.handles(row, 'Tracks')) - {level})
            if expected_row != after.row(key):
                raise ValueError('An unrelated menu field changed: ' + key)
            if number != 3 or key not in changed_locations:
                retained.update(key.encode('utf-8') + b'\0' + row)
        audit.append(dict(path=TABLE_PATHS[number], removed_rows=sorted(deleted),
                          changed_locations=changed_locations if number == 3 else [],
                          retained_rows_sha256=retained.hexdigest(), retained_rows=len(expected)))
    if any(level in actual[3].handles(row, 'Tracks') for _, row in actual[3].rows):
        raise ValueError('A removed stage location link remains.')
    destination = Path(destination).resolve()
    paks = game.paks.resolve()
    if destination == paks or paks in destination.parents:
        raise ValueError('Prepare the replacement menu outside the game.')
    destination.mkdir(parents=True, exist_ok=True)
    chunks, entries, source_headers = [], {}, {}
    for path, data in payloads.items():
        archive, index = sources[path]
        chunk = archive.chunk_ids[index]
        package_id, = struct.unpack_from('<Q', chunk)
        if archive.container_id not in source_headers:
            source_headers[archive.container_id] = headers.parse(archive.read_entry(
                archive.chunk_index[container_header_chunk_id(archive.container_id)]))
        entries[package_id] = source_headers[archive.container_id].entries[package_id]
        chunks.append(ChunkIn(chunk, data, path))
    container_id = name_hash(stem)
    chunks.append(ChunkIn(container_header_chunk_id(container_id),
                          headers.build(headers.ContainerHeader(container_id, entries))))
    write_container(str(destination / stem), container_id, chunks,
                    (REMIX / 'stagegen/build/empty_mod.pak').read_bytes())
    archive = Container(str(destination / (stem + '.utoc')))
    if set(archive.files) != set(TABLE_PATHS) or any(archive.read(p) != payloads[p] for p in TABLE_PATHS):
        raise ValueError('Replacement menu readback failed.')
    return dict(row_audit=audit, providers=providers,
                chunks={p: hashlib.sha256(data).hexdigest() for p, data in payloads.items()},
                files=[stem + extension for extension in ('.pak', '.utoc', '.ucas')])
