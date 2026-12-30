"""Build a Forward-only registration while preserving the active managed menu."""
import hashlib
import math
import re
import struct
from pathlib import Path

from project import read, REMIX
from deployment import RECEIPT
from loading_screens import TABLE as LOADING_TABLE
from stagegen.build import container_header as headers, tables
from stagegen.build.cityhash import name_hash
from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
from stagegen.extract.iostore import Container
from stagegen.extract.zen import Package


TABLE_PATHS = (tables.T_LEVELS, tables.T_TRACKS, tables.T_VARIANTS, tables.T_LOCATIONS)
HOST = 'WalesS4HafrenSouth'
HOST_FORWARD = 'WelesS4HafrenSouthFullForward'
COMMUNITY_LOCATION = 'ContourCommunityStages'
COMMUNITY_TITLE = 'Contour Stages'
BACKGROUND_TABLE = tables.DB+'TrackSelection/DT_TracksLocationsBackgrounds.uasset'
BACKGROUND_ASSET = '/Game/Data/UITextures/Backgrounds/T_DefaultBackground'


# Merged lists are downstream products. Feeding one back to the builder
# would make unrelated tracks permanent and resurrect removed stages.
DAILY_LIST = 'zz_acrdaily_stagelist_999_P.utoc'
LAUNCHER_LIST = 'AcrLauncherTables_998_P.utoc'
MERGED_LISTS = (DAILY_LIST, LAUNCHER_LIST)


def merged_list(file, archive):
    if file.name not in MERGED_LISTS:
        return False
    from stage_management import regular, digest
    for suffix in ('.pak', '.utoc', '.ucas'):
        regular(file.with_suffix(suffix))
    permitted = {*TABLE_PATHS, LOADING_TABLE, BACKGROUND_TABLE,
                 tables.DB+'Common/DT_RallyWeekendCalendarPreset.uasset',
                 tables.DB+'TrackSelection/DT_TracksLocationsLogos.uasset',
                 tables.DB+'TrackSelection/DT_TracksTextures.uasset'}
    if file.name == LAUNCHER_LIST:
        permitted.update((tables.DB+'Common/DT_Countries.uasset', tables.DB+'Common/DT_CountryFlags.uasset',
                          tables.DB+'AI/DT_AITrackVariantsCarsData.uasset'))
    header = archive.chunk_index.get(container_header_chunk_id(archive.container_id))
    if (header is None or len(archive.chunk_ids) != len(archive.files)+1 or
            not set(TABLE_PATHS) <= set(archive.files) <= permitted or
            set(archive.files.values()) | {header} != set(range(len(archive.chunk_ids))) or
            digest(file.with_suffix('.pak')) != digest(REMIX/'stagegen/build/empty_mod.pak')):
        raise ValueError('Unexpected content in merged stage list. Rebuild it in its original app: '+file.name)
    return True


def menu_priority(mods):
    # Only compete with prior Contour registrations. A car pack or an
    # aggregator's high suffix must never promote us over the combined list.
    previous = [80]
    for file in mods.glob('pakchunk99-Contour*_P.utoc'):
        match = re.fullmatch(r'pakchunk99-Contour(?:MenuLidar[0-9a-f]{12}|LoadingScreens)_(\d+)_P\.utoc', file.name)
        if match:
            previous.append(int(match[1]))
    priority = max(previous)+1
    if priority >= 998 and any((mods/name).exists() for name in MERGED_LISTS):
        raise ValueError('Contour menu priorities have reached the combined stage list. Keep the current installation and compact the Contour menus first.')
    return priority


def menu_inventory(paths, registration=TABLE_PATHS):
    paths, registration = set(paths), set(registration)
    return registration <= paths <= registration | {LOADING_TABLE, BACKGROUND_TABLE}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _sector_offsets(row):
    """Identify the supported three-sector layout without depending on its lengths."""
    stride = 42
    matches = []
    for position in range(len(row) - 3 * stride - 3):
        if row[position:position+4] != struct.pack('<i', 3):
            continue
        records = [position+4+i*stride for i in range(3)]
        if all(row[r:r+2] == b'\x00\x07' and row[r+6:r+8] == b'\x00\x05'
               and row[r+24:r+26] == b'\x00\x05' for r in records):
            matches.append([r+2 for r in records])
    if len(matches) != 1:
        raise ValueError('The supported Wales sector layout changed.')
    return matches[0]


def _distance_offset(donor):
    marker = struct.pack('<f', 4.8)
    if donor.count(marker) != 1:
        raise ValueError('The supported Wales menu distance field changed.')
    return donor.index(marker) - len(donor)


def _set_lengths(variant, donor, gates):
    for offset, begin, end in zip(_sector_offsets(variant), gates, gates[1:]):
        struct.pack_into('<f', variant, offset, (end-begin)/1000)
    struct.pack_into('<f', variant, _distance_offset(donor), (gates[-1]-gates[0])/1000)


def _check_lengths(variant, donor, gates):
    lengths = [struct.unpack_from('<f', variant, offset)[0] for offset in _sector_offsets(variant)]
    expected = [(end-begin)/1000 for begin, end in zip(gates, gates[1:])]
    total = struct.unpack_from('<f', variant, _distance_offset(donor))[0]
    return (all(math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-7) for a,b in zip(lengths,expected))
            and math.isclose(total,(gates[-1]-gates[0])/1000,rel_tol=1e-6,abs_tol=1e-7))


def _replace_title(row, replacements):
    """Update Stagegen plain FTexts; Table.replace_texts only handles stock texts."""
    for key, title in replacements:
        marker = b'\x00'+tables._fstring('Stagegen')+tables._fstring(key)
        if row.count(marker) != 1:
            raise ValueError('The existing custom track title layout is not supported.')
        start = row.index(marker)+len(marker)
        count, = struct.unpack_from('<i',row,start)
        length = count if count>=0 else -2*count
        end = start+4+length
        if not length or end>len(row):
            raise ValueError('The existing custom track title is malformed.')
        row[start:end] = tables._fstring(title)


def replace_single_handle(table, row, field, target):
    """Change one specific row reference without rewriting other FNames."""
    references = table.handles(row, field)
    if len(references) != 1:
        raise ValueError('Expected one reference to '+field)
    marker = b'\x00\x05'+table.fname(field)
    original = marker+table.fname(references[0])
    if row.count(original) != 1:
        raise ValueError('Ambiguous reference to '+field)
    row[:] = row.replace(original, marker+table.fname(target))


def _place_community_location(locations, level):
    """Move a Wales registration into our own rally card, using stock generic artwork."""
    wales = locations.row('Wales')
    members = locations.handles(wales, 'Tracks')
    if members.count(level) != 1:
        raise ValueError('The Wales location must contain the stage exactly once.')
    if any(key == COMMUNITY_LOCATION for key, _ in locations.rows):
        row = locations.row(COMMUNITY_LOCATION)
        existing = locations.handles(row, 'Tracks')
        if not existing or level in existing:
            raise ValueError('The existing Contour stages location is inconsistent.')
        locations.append_handle(row, 'Tracks', level, existing[0])
    else:
        # The stock Wales row supplies the supported layout and terrain/difficulty
        # fields. Reference the game's generic rally plate and our background row.
        row = locations.copy_row('Wales', COMMUNITY_LOCATION, {})
        locations.keep_handles(row, 'Tracks', {level})
        for field, target in (
            ('TracksLocationsLogos', 'TEST_ACR'),
            ('TracksLocationsBackgrounds', COMMUNITY_LOCATION),
            ('Countries', 'Other'),
            ('TracksVariants', level+'FullForward'),
        ):
            replace_single_handle(locations, row, field, target)
        locations.replace_texts(row, [
            ('STAGEGEN_CONTOUR_STAGES', COMMUNITY_TITLE),
            ('STAGEGEN_CONTOUR_STAGES_DESC', 'Community-made stages for offline Free Practice.'),
        ])
    locations.keep_handles(wales, 'Tracks', set(members)-{level})


def community_background_patch(game, present):
    """Add/remove one generic background reference without changing other artwork."""
    from stage_management import stage_directory
    mods = stage_directory(game)
    owner = read(RECEIPT) if RECEIPT.exists() else {'files': {}}
    sources = []
    for file in mods.glob('*.utoc'):
        archive = Container(str(file))
        if BACKGROUND_TABLE not in archive.files or merged_list(file, archive):
            continue
        if not re.fullmatch(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P\.utoc', file.name) or not menu_inventory(archive.files):
            raise ValueError('Another overlay supplies the rally background table.')
        sources.append(archive)
    sources.sort(key=_priority, reverse=True)
    if len(sources) > 1 and _priority(sources[0]) == _priority(sources[1]):
        raise ValueError('Ambiguous rally background providers.')
    if sources:
        container = sources[0]
        index = container.files[BACKGROUND_TABLE]
        raw = container.read(BACKGROUND_TABLE)
        mode = 'managed_menu' if Path(container.utoc).name in owner['files'] else 'external_contour_menu'
    else:
        container, index = game.index[BACKGROUND_TABLE]
        raw = game.read(BACKGROUND_TABLE)
        mode = 'stock'
    old = tables.Table(Package(raw))
    table = tables.Table(Package(raw))
    exists = any(key == COMMUNITY_LOCATION for key, _ in table.rows)
    if present and not exists:
        table.copy_row('TEST_LOCATION', COMMUNITY_LOCATION, {
            '/Game/Data/UITextures/Tracks/T_TestTrackBackground': BACKGROUND_ASSET,
            'T_TestTrackBackground': 'T_DefaultBackground',
        })
    elif not present and exists:
        table.rows = [[key,row] for key,row in table.rows if key != COMMUNITY_LOCATION]
    updated = raw if table.rows == old.rows and table.names == old.names else table.build()
    actual = tables.Table(Package(updated))
    if actual.names != table.names or actual.rows != table.rows or any(
            actual.row(key) != row for key,row in old.rows if key != COMMUNITY_LOCATION):
        raise ValueError('Rally background table readback changed another row.')
    if present:
        row = actual.row(COMMUNITY_LOCATION)
        if row[8:10] != b'\x00\x03' or actual.names[struct.unpack_from('<I', row, 10)[0]] != BACKGROUND_ASSET:
            raise ValueError('The Contour rally background is incorrect.')
    provider = dict(path=BACKGROUND_TABLE, source=Path(container.utoc).name, source_mode=mode, prior_sha256=_sha(raw))
    details = dict(path=BACKGROUND_TABLE, added_rows=[COMMUNITY_LOCATION] if present and not exists else [],
                   removed_rows=[COMMUNITY_LOCATION] if exists and not present else [])
    return (container,index), updated, provider, details


def _priority(container):
    match = re.search(r'_(\d+)_P$', Path(container.utoc).stem)
    return int(match[1]) if match else 0


def _menu_sources(game, explicit, level):
    """Resolve active table providers, preserving older Contour menu inputs."""
    if explicit is not None:
        active_sources, active_payloads, providers = _menu_sources(game,None,level)
        explicit = Container(str(explicit)) if isinstance(explicit,(str,Path)) else explicit
        if not all(path in explicit.files for path in TABLE_PATHS):
            raise ValueError('The selected menu container does not contain all four menu tables.')
        payloads = {path:explicit.read(path) for path in TABLE_PATHS}
        # A staged iteration must retain anything registered after its build.
        # Refuse stale inputs rather than silently erasing another custom stage.
        for number,path in enumerate(TABLE_PATHS):
            active = tables.Table(Package(active_payloads[path]))
            supplied = tables.Table(Package(payloads[path]))
            if supplied.names[:len(active.names)] != active.names:
                raise ValueError('The selected menu input predates the active menu. Build from the active menu instead.')
            supplied_keys = {key for key,_ in supplied.rows}
            for key,row in active.rows:
                if key not in supplied_keys:
                    raise ValueError('The selected menu input omits an active track: '+key)
                if row == supplied.row(key):
                    continue
                if (number==1 and key==level) or (number==2 and key==level+'FullForward'):
                    continue
                if number==3 and key=='Wales':
                    old_handles = active.handles(row,'Tracks')
                    if supplied.handles(supplied.row(key),'Tracks') == old_handles+[level]:
                        expected = bytearray(row)
                        active.append_handle(expected,'Tracks',level,HOST)
                        if expected == supplied.row(key):
                            continue
                raise ValueError('The selected menu input changes another active menu row: '+key)
        for item in providers:
            item['input_source'] = Path(explicit.utoc).name
            item['input_sha256'] = _sha(payloads[item['path']])
        return {path:(explicit,explicit.files[path]) for path in TABLE_PATHS},payloads,providers
    from stage_management import stage_directory
    mods = stage_directory(game)
    owner = read(RECEIPT) if RECEIPT.exists() else None
    owned = set()
    if owner:
        if Path(owner['destination']).resolve() != mods.resolve():
            raise ValueError('Managed menu receipt belongs to another game installation.')
        owned = set(owner['files'])
    archives = []
    if mods.exists():
        for file in mods.glob('*.utoc'):
            archive = Container(str(file))
            if not set(TABLE_PATHS).intersection(archive.files) or merged_list(file, archive):
                continue
            if file.name not in owned:
                # Earlier Contour builds may have been installed by another
                # workspace. Read their table-only menu as an external input;
                # the install plan must keep its trio untouched and hash it.
                if not re.fullmatch(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P\.utoc',file.name) or not menu_inventory(archive.files):
                    raise ValueError('An unmanaged menu override must be resolved before adding a track: '+file.name)
                if any(not (mods/(file.stem+ext)).is_file() for ext in ('.pak','.utoc','.ucas')):
                    raise ValueError('An external Contour menu trio is incomplete: '+file.name)
            archives.append(archive)
    supplied = {}
    for path in TABLE_PATHS:
        candidates = sorted((c for c in archives if path in c.files),key=_priority,reverse=True)
        if len(candidates)>1 and _priority(candidates[0]) == _priority(candidates[1]):
            raise ValueError('Ambiguous managed menu providers for '+path)
        if candidates:
            supplied[path] = candidates[0]
    sources, payloads, providers = {}, {}, []
    for path in TABLE_PATHS:
        if path in supplied:
            container = supplied[path]
            raw = container.read(path)
            index = container.files[path]
            source = Path(container.utoc).name
            mode = 'managed_menu' if source in owned else 'external_contour_menu'
        else:
            container, index = game.index[path]
            raw = game.read(path)
            source = Path(container.utoc).name
            mode = 'stock'
        sources[path] = (container,index)
        payloads[path] = raw
        providers.append(dict(path=path,source=source,source_mode=mode,prior_sha256=_sha(raw)))
    return sources,payloads,providers


def _road_surface(table, row, pavement):
    """Change all five sections and the tyre set together, in either direction."""
    for kind, ordinary, paved, count in (('SurfaceTypes', 'Gravel', 'Tarmac', 5),
                                           ('TireCompoundsSets', 'GravelOnly', 'TarmacSnow', 1)):
        current = table.handles(row, kind)
        if current not in ([ordinary] * count, [paved] * count):
            raise ValueError('The existing road has unsupported surface or tyre settings.')
        expected = paved if pavement else ordinary
        if expected == current[0]:
            continue
        prefix = b'\x00\x05' + table.fname(kind)
        old = prefix + table.fname(current[0])
        if expected not in table.names or row.count(old) != count:
            raise ValueError('Unsupported menu surface or tyre layout.')
        row[:] = row.replace(old, prefix + table.fname(expected))


def build_menu(game, existing_menu_container, destination, stem, level, title, timing_gates, *, loading=None, reverse=False,
               community=False, pavement=False):
    """Write a local menu trio and return its files, sources and verification audit.

    existing_menu_container may be None (discover managed providers), a local
    .utoc path or a Container. Rebuilding an existing level updates only that
    level's title/distance fields; identical registrations retain exact bytes.
    No installation or ownership receipt is written.
    """
    if not isinstance(level,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{1,95}',level):
        raise ValueError('Choose a simple unique level identifier.')
    if not isinstance(title,str) or not title.strip() or len(title)>120 or any(ord(c)<32 for c in title):
        raise ValueError('Track title must contain 1-120 characters.')
    if not isinstance(stem,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',stem):
        raise ValueError('Invalid menu container stem.')
    gates = list(timing_gates)
    if (len(gates)!=4 or any(type(x) not in (float,int) or not math.isfinite(x) for x in gates)
            or gates[0]<0 or any(b<=a for a,b in zip(gates,gates[1:]))):
        raise ValueError('Four finite, ordered timing gates in metres are required.')
    output = Path(destination).resolve()
    for forbidden in (game.paks.resolve(),(game.paks/'~mods').resolve()):
        if output == forbidden or forbidden in output.parents:
            raise ValueError('Build the menu outside the game folders.')
    if any((output/(stem+ext)).exists() for ext in ('.pak','.utoc','.ucas')):
        raise ValueError('The menu output trio already exists.')
    stock_levels = tables.Table(Package(game.read(tables.T_LEVELS)))
    if level in {name for name,_ in stock_levels.rows}:
        raise ValueError('A custom track cannot replace a stock level.')
    sources, original, providers = _menu_sources(game,existing_menu_container,level)
    before = [tables.Table(Package(original[path])) for path in TABLE_PATHS]
    levels,tracks,variants,locations = tabs = [tables.Table(Package(original[path])) for path in TABLE_PATHS]
    variant = level+'FullForward'
    inventories = [{name for name,_ in table.rows} for table in tabs]
    exists = [level in inventories[0],level in inventories[1],variant in inventories[2]]
    if any(exists) and not all(exists):
        raise ValueError('An incomplete existing registration uses this level identifier.')
    created = not all(exists)
    notes = []
    suffix = ' (Reverse)' if reverse else ' (Forward)'
    donor = variants.row(HOST_FORWARD)
    location = 'Wales'
    if created:
        notes = tables._add_stage(*tabs,HOST,level,title)
        tracks.keep_handles(tracks.row(level),'TracksVariants',{variant})
        variants.rows = [(name,row) for name,row in variants.rows if name != level+'FullReverse']
        notes = [note for note in notes if not note.startswith('variant '+level+'FullReverse ')]
    else:
        location_links = tracks.handles(tracks.row(level), 'TracksLocations')
        if (tracks.handles(tracks.row(level),'TracksVariants') != [variant]
                or tracks.handles(tracks.row(level),'Levels') != [level]
                or variants.handles(variants.row(variant),'Tracks') != [level]
                or location_links not in (['Wales'], [COMMUNITY_LOCATION])
                or [key for key,row in locations.rows if level in locations.handles(row,'Tracks')] != location_links
                or locations.handles(locations.row(location_links[0]),'Tracks').count(level) != 1):
            raise ValueError('The existing track is not a compatible Forward-only registration.')
        location = location_links[0]
        # Use the table's existing Stagegen namespace keys, preserving all rows
        # belonging to other custom stages.
        _replace_title(tracks.row(level),[(f'STAGEGEN_{level}',title)])
    if not created or reverse:
        _replace_title(variants.row(variant),[
            (f'STAGEGEN_{level}_FullForward_SHORT',title+suffix),
            (f'STAGEGEN_{level}_FullForward',title+suffix)])
    _set_lengths(variants.row(variant),donor,gates)
    _road_surface(variants, variants.row(variant), pavement)

    # Verify the location changes separately from the edited tracks and variants.
    expected_locations = tables.Table(Package(original[TABLE_PATHS[3]]))
    if created:
        expected_locations.append_handle(expected_locations.row('Wales'), 'Tracks', level, HOST)
    moved_to_community = community and location == 'Wales'
    if moved_to_community:
        replace_single_handle(tracks, tracks.row(level), 'TracksLocations', COMMUNITY_LOCATION)
        _place_community_location(locations, level)
        _place_community_location(expected_locations, level)
        location = COMMUNITY_LOCATION
        notes.append(f'track {level} listed under {COMMUNITY_TITLE}')

    payloads = {path:table.build() for path,table in zip(TABLE_PATHS,tabs)}
    actual = [tables.Table(Package(payloads[path])) for path in TABLE_PATHS]
    location_additions = [key for key,_ in expected_locations.rows if key not in inventories[3]]
    additions = ([level],[level],[variant],location_additions) if created else ([],[],[],location_additions)
    if actual[3].names != expected_locations.names or actual[3].rows != expected_locations.rows:
        raise ValueError('An unrelated location row or field changed.')
    audit = []
    for number,(old,new,extra) in enumerate(zip(before,actual,additions)):
        if [key for key,_ in new.rows] != [key for key,_ in old.rows]+extra:
            raise ValueError('Unexpected menu row inventory.')
        if new.names[:len(old.names)] != old.names:
            raise ValueError('Existing menu name references changed.')
        retained = hashlib.sha256()
        retained_count, changed_rows = 0, []
        for key,row in old.rows:
            if number==3 and row != new.row(key):
                changed_rows.append(key)
            elif not created and row != new.row(key) and ((number==1 and key==level) or (number==2 and key==variant)):
                changed_rows.append(key)
            elif row != new.row(key):
                raise ValueError('An existing menu row changed: '+key)
            else:
                encoded = key.encode('utf-8')
                retained.update(struct.pack('<I',len(encoded))+encoded+struct.pack('<I',len(row))+row)
                retained_count += 1
        audit.append(dict(path=TABLE_PATHS[number],source_rows=len(old.rows),output_rows=len(new.rows),
                          retained_rows=retained_count,retained_rows_sha256=retained.hexdigest(),
                          changed_rows=changed_rows,added_rows=extra))
    if (actual[1].handles(actual[1].row(level),'TracksVariants') != [variant]
            or actual[1].handles(actual[1].row(level),'Levels') != [level]
            or actual[1].handles(actual[1].row(level),'TracksLocations') != [location]
            or actual[2].handles(actual[2].row(variant),'Tracks') != [level]
            or [key for key,row in actual[3].rows if level in actual[3].handles(row,'Tracks')] != [location]
            or actual[3].handles(actual[3].row(location),'Tracks').count(level) != 1
            or actual[2].handles(actual[2].row(variant),'SurfaceTypes') != ['Tarmac' if pavement else 'Gravel']*5
            or actual[2].handles(actual[2].row(variant),'TireCompoundsSets') != ['TarmacSnow' if pavement else 'GravelOnly']
            or not _check_lengths(actual[2].row(variant),actual[2].row(HOST_FORWARD),gates)):
        raise ValueError('The new track menu failed registration readback.')
    level_path_index, = struct.unpack_from('<i',actual[0].row(level),10)
    if actual[0].names[level_path_index] != '/Game/Levels/'+level:
        raise ValueError('The new menu references the wrong world path.')
    for row,replacements in (
        (actual[1].row(level),[(f'STAGEGEN_{level}',title)]),
        (actual[2].row(variant),[(f'STAGEGEN_{level}_FullForward_SHORT',title+suffix),
                               (f'STAGEGEN_{level}_FullForward',title+suffix)])):
        if any(row.count(b'\x00'+tables._fstring('Stagegen')+tables._fstring(key)+tables._fstring(text))!=1
               for key,text in replacements):
            raise ValueError('The new menu title failed readback.')
    # If an identical registration round-trips differently, preserve the input
    # package payloads whenever all decoded rows and name inventories agree.
    unchanged = all(
        old.names == new.names and old.rows == new.rows for old,new in zip(before,actual))
    if unchanged:
        payloads = dict(original)
    if loading is not None:
        source, raw, provider, rows = loading
        sources[LOADING_TABLE] = source
        payloads[LOADING_TABLE] = raw
        providers.append(provider)
        audit.append(rows)
    if any(key == COMMUNITY_LOCATION for key, _ in actual[3].rows):
        source, raw, provider, rows = community_background_patch(game, True)
        sources[BACKGROUND_TABLE] = source
        payloads[BACKGROUND_TABLE] = raw
        providers.append(provider)
        audit.append(rows)
    hashes = write_menu(output, stem, payloads, sources)
    return dict(level=level,variant=variant,title=title,location=location,created=created,
                location_changed=moved_to_community and not created,
                registration_unchanged=unchanged,timing_gates_m=gates,
                files=[stem+ext for ext in ('.pak','.utoc','.ucas')],
                bytes=sum((output/(stem+ext)).stat().st_size for ext in ('.pak','.utoc','.ucas')),
                chunks=hashes,providers=providers,notes=notes,row_audit=audit,
                input_tables_changed=sum(original[path]!=payloads[path] for path in TABLE_PATHS),
                menu_tables_changed=sum(item['prior_sha256']!=hashes[item['path']] for item in providers),
                verification='Menu payloads read back; existing rows/order preserved; Forward links and distances checked.')


def write_menu(output, stem, payloads, sources):
    """Write the selected shared data tables with their original chunk identities."""
    entries, chunks, source_headers = {}, [], {}
    for path,raw in payloads.items():
        container,index = sources[path]
        chunk = container.chunk_ids[index]
        package_id, = struct.unpack_from('<Q',chunk)
        if container.container_id not in source_headers:
            source_headers[container.container_id] = headers.parse(container.read_entry(
                container.chunk_index[container_header_chunk_id(container.container_id)]))
        entries[package_id] = source_headers[container.container_id].entries[package_id]
        chunks.append(ChunkIn(chunk,raw,path))
    output.mkdir(parents=True,exist_ok=True)
    container_id = name_hash(stem)
    chunks.append(ChunkIn(container_header_chunk_id(container_id),headers.build(headers.ContainerHeader(container_id,entries))))
    write_container(str(output/stem),container_id,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    archive = Container(str(output/(stem+'.utoc')))
    hashes = {path:_sha(raw) for path,raw in payloads.items()}
    if set(archive.files)!=set(payloads) or any(_sha(archive.read(path))!=hashes[path] for path in archive.files):
        raise ValueError('Menu archive readback failed.')
    return hashes
