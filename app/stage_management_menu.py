"""Remove one private Contour registration, preserving every other table row."""
import hashlib
import re
from pathlib import Path


def remove_stage(game, level, destination, stem):
    from loading_screens import TABLE as LOADING_TABLE, loading_table, table_source
    from new_stage_menu import (BACKGROUND_TABLE, COMMUNITY_LOCATION, TABLE_PATHS, _menu_sources,
                                community_background_patch, replace_single_handle, write_menu)
    from stagegen.build import tables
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
    expected_locations = tables.Table(Package(original[TABLE_PATHS[3]]))

    def remove_location(table, key, row):
        before = table.handles(row, 'Tracks')
        remaining = [name for name in before if name != level]
        if key == COMMUNITY_LOCATION and not remaining:
            table.rows = [[name, value] for name,value in table.rows if name != key]
            return True
        table.keep_handles(row, 'Tracks', set(remaining))
        if key == COMMUNITY_LOCATION and table.handles(row, 'TracksVariants') == [variant]:
            first = tracks.handles(tracks.row(remaining[0]), 'TracksVariants')
            if not first:
                raise ValueError('The remaining Contour stage has no default variant.')
            replace_single_handle(table, row, 'TracksVariants', first[0])
        if table.handles(row, 'Tracks') != remaining:
            raise ValueError('Another stage location link changed.')
        return False

    for key, row in list(locations.rows):
        before = locations.handles(row, 'Tracks')
        if level in before:
            if remove_location(locations, key, row):
                removed[3].add(key)
            remove_location(expected_locations, key, expected_locations.row(key))
            changed_locations.append(key)
    if not changed_locations:
        raise ValueError('The installed stage has no location entry.')
    payloads = {path: table.build() for path, table in zip(TABLE_PATHS, edited)}
    actual = [tables.Table(Package(payloads[path])) for path in TABLE_PATHS]
    if actual[3].names != expected_locations.names or actual[3].rows != expected_locations.rows:
        raise ValueError('The updated location table differs from the reviewed changes.')
    audit = []
    for number, (before, after, deleted) in enumerate(zip(old, actual, removed)):
        expected = [key for key, _ in before.rows if key not in deleted]
        if [key for key, _ in after.rows] != expected or (number != 3 and before.names != after.names):
            raise ValueError('An unrelated menu row or name changed.')
        retained = hashlib.sha256()
        for key, row in before.rows:
            if key in deleted:
                continue
            expected_row = bytearray(row)
            if number == 3 and key in changed_locations:
                expected_row = expected_locations.row(key)
            if expected_row != after.row(key):
                raise ValueError('An unrelated menu field changed: ' + key)
            if number != 3 or key not in changed_locations:
                retained.update(key.encode('utf-8') + b'\0' + row)
        audit.append(dict(path=TABLE_PATHS[number], removed_rows=sorted(deleted),
                          changed_locations=changed_locations if number == 3 else [],
                          retained_rows_sha256=retained.hexdigest(), retained_rows=len(expected)))
    if any(level in actual[3].handles(row, 'Tracks') for _, row in actual[3].rows):
        raise ValueError('A removed stage location link remains.')
    # The current loading table may live in one of the menus being retired,
    # even if the selected track has never had its own photo.
    from stage_management import stage_directory
    source, raw, provider = table_source(game, stage_directory(game))
    payloads[LOADING_TABLE], rows = loading_table(raw, {level: None})
    sources[LOADING_TABLE] = source
    providers.append(provider)
    audit.append(dict(path=LOADING_TABLE, **rows))
    if any(key == COMMUNITY_LOCATION for key, _ in old[3].rows):
        has_community = any(key == COMMUNITY_LOCATION for key, _ in actual[3].rows)
        source, raw, provider, rows = community_background_patch(game, has_community)
        sources[BACKGROUND_TABLE] = source
        payloads[BACKGROUND_TABLE] = raw
        providers.append(provider)
        audit.append(rows)
    track_worlds = {key: actual[1].handles(row, 'Levels') for key, row in actual[1].rows}
    variant_worlds = {
        key: [world for track in actual[2].handles(row, 'Tracks') for world in track_worlds.get(track, ())]
        for key, row in actual[2].rows
    }
    destination = Path(destination).resolve()
    paks = game.paks.resolve()
    if destination == paks or paks in destination.parents:
        raise ValueError('Prepare the replacement menu outside the game.')
    hashes = write_menu(destination, stem, payloads, sources)
    return dict(row_audit=audit, providers=providers,
                chunks=hashes, variant_worlds=variant_worlds,
                files=[stem + extension for extension in ('.pak', '.utoc', '.ucas')])
