"""Read back the five cooked tables. Never import a foreign package into a build."""
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import subprocess
import zlib

import recipe
from stage_doctor import Issue, check

DB = 'acr/Content/Data/Database/Main/'
PATHS = (DB+'Common/DT_Levels.uasset', DB+'TrackSelection/DT_Tracks.uasset',
         DB+'TrackSelection/DT_TracksVariants.uasset', DB+'TrackSelection/DT_TracksLocations.uasset',
         'acr/Content/Data/UI/Datatable/DT_LoadingScreen.uasset')
LABELS = ('levels', 'tracks', 'variants', 'locations', 'photos')
CANONICAL = {path.casefold(): path for path in PATHS}
LEVELS = {slug: 'ContourLidar'+stage[6:] for slug, (stage, _, _) in recipe.STAGES.items()}
COMMUNITY_LOCATION = 'ContourCommunityStages'
# The bundled WebAssembly decoder accepts at most 256 KiB per block.
OODLE_BLOCK_LIMIT = 256 * 1024
OODLE_TIMEOUT = 10


class TableReadError(Issue):
    """Carry only a fixed diagnostic label into the copyable report."""
    def __init__(self, reason):
        super().__init__('MENU-READ')
        self.reason = reason


def require_read(condition, reason):
    if not condition:
        raise TableReadError(reason)


def canonical(path):
    return path.replace('\\', '/').lstrip('/').removeprefix('../../../').casefold()


def priority(file):
    match = re.search(r'_(\d+)_p$', file.stem, re.I)
    if not match:
        return 0 if file.stem.casefold().endswith('_p') else -1
    check(len(match[1]) <= 9, 'MENU-READ')
    return int(match[1])


@dataclass(frozen=True)
class Provider:
    file: Path
    kind: str
    rank: int
    paths: frozenset


def provider(file, kind, paths):
    selected = [CANONICAL[p] for raw in paths if (p := canonical(raw)) in CANONICAL]
    check(len(selected) == len(set(selected)), 'MENU-READ')
    if selected or kind == 'unknown':
        return Provider(file, kind, priority(file), frozenset(selected))


def read_container(file):
    # The caller has traversed the bounded, cycle-checked directory in launcher_compat.
    from stagegen.extract.iostore import Container
    with file.open('rb') as stream:
        head = stream.read(100)
    _, entries, blocks, size, methods, width, block_bytes = struct.unpack_from('<7I', head, 20)
    require_read(file.stat().st_size <= 32*1024**2 and entries <= 200000 and blocks <= 250000
                 and size == 12 and methods <= 16 and width <= 256 and 0 < block_bytes <= 1024**2,
                 'container limits or layout')
    return Container(str(file))


def decode(raw, path):
    from stagegen.build.tables import Table
    from stagegen.extract.zen import Package
    require_read(64 <= len(raw) <= 2*1024**2, 'cooked package size')
    version_flag, header_size = struct.unpack_from('<II', raw)
    require_read(version_flag in (0, 1), 'invalid Zen version flag')
    require_read(version_flag == 0, 'versioned Zen package')
    imports, exports, bundle = struct.unpack_from('<iii', raw, 28)
    require_read(60 <= imports <= exports <= bundle <= header_size <= len(raw), 'Zen package offsets')
    if (bundle-exports) % 72 != 0:
        raise TableReadError('Zen export map layout')
    count = (bundle-exports) // 72
    require_read(count == 1, f'Zen export count {count}')
    require_read(struct.unpack_from('<I', raw, 60)[0] <= 32768, 'Zen name map size')
    try:
        package = Package(raw)
    except (ValueError, IndexError, struct.error) as error:
        raise TableReadError('Zen name or import map') from error
    expected = '/Game/'+path[len('acr/Content/'):-7]
    require_read(package.name.casefold() == expected.casefold(), 'Zen package name mismatch')
    export = package.exports[0]
    require_read(2 <= export.serial_size <= len(raw)-export.data_offset, 'cooked table export range')
    data = package.export_bytes(package.exports[0])
    require_read(any(word & 256 for word, in struct.iter_unpack('<H', data[:min(64, len(data)//2*2)])),
                 'data table property header')
    if path == PATHS[0]:
        # Build 26756580 stores a soft world reference and an empty subpath.
        # Scanning for row headers can mistake the object for a second key
        # when the next key's name index happens to look like a fragment.
        class Levels(Table):
            def _row_offsets(self, data, start, count):
                record = struct.Struct('<IIHIIIII')
                require_read(count <= 4096 and len(data)-start == count*record.size, 'levels row size')
                offsets = list(range(start, len(data), record.size))
                for offset in offsets:
                    key, kn, header, world, wn, obj, on, tail = record.unpack_from(data, offset)
                    require_read(header == 0x0300 and kn == wn == on == tail == 0
                                 and max(key, world, obj) < len(self.names), 'levels row fields')
                    name = self.names[world]
                    require_read(name.startswith('/Game/') and name.rsplit('/', 1)[-1] == self.names[obj]
                                 and self.names[key] not in ('', 'None') and not self.names[key].startswith('/'),
                                 'levels world reference')
                return offsets
        try:
            table = Levels(package)
        except TableReadError:
            raise
        except (ValueError, IndexError, struct.error) as error:
            raise TableReadError('levels row count or property header') from error
    elif path == PATHS[2]:
        # Some cooked variants omit the trailing property (21 instead of 22).
        # Accept only the observed single-fragment header in this read-only
        # decoder. Leave the stock writer and its row boundary rules untouched.
        class Variants(Table):
            @staticmethod
            def _covered(data, offset):
                if data[offset:offset+2] == b'\x00\x2b':
                    return 22
                return Table._covered(data, offset)
        table = Variants(package)
        for _, row in table.rows:
            if row[8:10] == b'\x00\x2b':
                check(len(table.handles(row, 'Tracks')) == 1, 'MENU-READ')
    else:
        table = Table(package)
    require_read(len(table.rows) <= 4096, 'data table row limit')
    require_read(len({k.casefold() for k, _ in table.rows}) == len(table.rows), 'duplicate data table row keys')
    return table


def read_table(game, archive, path):
    actual, = [p for p in archive.files if canonical(p) == path.casefold()]
    index = archive.files[actual]
    original, i = game.index[path]
    require_read(archive.chunk_ids[index] == original.chunk_ids[i], 'chunk identity')
    require_read(archive.partition_count == 1, 'container partitions')
    start, size = archive.offlen[index]
    bs = archive.block_size
    first, last = start // bs, (start+size-1) // bs
    require_read(0 < size <= 2*1024**2 and last < len(archive.blocks) and last-first < 256, 'table block range')
    decoded = bytearray()
    with open(archive.ucas, 'rb') as stream:
        for number in range(first, last+1):
            block = archive.blocks[number]
            method = archive.methods[block.method].lower()
            check(0 < block.usize <= bs and 0 < block.csize <= 2*bs, 'MENU-READ')
            check(number == last or block.usize == bs, 'MENU-READ')
            stream.seek(block.offset)
            data = stream.read(block.csize)
            require_read(len(data) == block.csize, 'truncated payload')
            if method == 'oodle':
                from application import portable_decoder
                require_read(block.csize <= OODLE_BLOCK_LIMIT and block.usize <= OODLE_BLOCK_LIMIT,
                             'Oodle block exceeds decoder limit')
                try:
                    data = portable_decoder(data, block.usize, timeout=OODLE_TIMEOUT)
                except subprocess.TimeoutExpired as error:
                    raise TableReadError('Oodle decoder timed out') from error
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    raise TableReadError('Oodle block could not be decoded') from error
            elif method != 'none':
                require_read(method in ('gzip', 'zlib'), 'unknown compression')
                decoder = zlib.decompressobj(31 if method == 'gzip' else 15)
                data = decoder.decompress(data, block.usize+1)
                check(decoder.eof and not decoder.unused_data, 'MENU-READ')
            check(len(data) == block.usize, 'MENU-READ')
            decoded.extend(data)
    raw = bytes(decoded[start % bs:start % bs+size])
    check(len(raw) == size, 'MENU-READ')
    try:
        return decode(raw, path)
    except TableReadError:
        raise
    except Exception as error:
        raise TableReadError('cooked table layout') from error


def name_at(table, row, offset):
    index, number = struct.unpack_from('<II', row, offset)
    check(index < len(table.names) and number == 0, 'MENU-READ')
    return table.names[index]


class Menu:
    def __init__(self, tables):
        levels, tracks, variants, locations, photos = tables
        self.worlds = {k: (name_at(levels, r, 10), name_at(levels, r, 18)) for k, r in levels.rows}
        self.tracks = {k: tuple(tuple(tracks.handles(r, field))
                                for field in ('Levels', 'TracksVariants', 'TracksLocations'))
                       for k, r in tracks.rows}
        self.variants = {k: tuple(variants.handles(r, 'Tracks')) for k, r in variants.rows}
        self.locations = {k: tuple(locations.handles(r, 'Tracks')) for k, r in locations.rows}
        self.photos = {k: tuple(name_at(photos, r, off) for off in (10, 18, 26))
                       for k, r in photos.rows if len(r) == 38 and r[8:10] == b'\x00\x05'}
        for key, row in photos.rows:
            if key == 'SplashLoading' and len(row) == 31 and row[8:11] == b'\x80\x05\x01':
                self.photos[key] = (key, name_at(photos, row, 11), name_at(photos, row, 19))
        check(len(self.photos) == len(photos.rows), 'MENU-READ')
        # Include both directions. A changed Wales list can hide otherwise intact rows.
        self.links = set()
        for label, rows in (('world', self.worlds), ('track', self.tracks), ('variant', self.variants),
                            ('photo', self.photos)):
            self.links.update((label, key, value) for key, value in rows.items())
        self.links.update(('location', track, k) for k, members in self.locations.items() for track in members)

    def broken_tracks(self):
        broken = set()
        for track, (worlds, variants, rallies) in self.tracks.items():
            if (not worlds or not variants or not rallies or any(w not in self.worlds for w in worlds)
                    or any(track not in self.variants.get(v, ()) for v in variants)
                    or any(track not in self.locations.get(loc, ()) for loc in rallies)):
                broken.add(track)
        return broken

    def retained(self, except_level=None):
        return {link for link in self.links
                if not except_level or link[1] not in (except_level, except_level+'FullForward')}

    def status(self, level):
        forward = level+'FullForward'
        if (level not in self.worlds and level not in self.tracks and forward not in self.variants
                and level not in self.photos and not any(level in members for members in self.locations.values())):
            return 'absent'
        if self.worlds.get(level) != ('/Game/Levels/'+level, level):
            return 'level missing or wrong'
        if level not in self.tracks:
            return 'track missing'
        worlds, variants, locations = self.tracks[level]
        if worlds != (level,) or variants != (forward,) or self.variants.get(forward) != (level,):
            return 'Forward link broken'
        if (locations not in (('Wales',), (COMMUNITY_LOCATION,))
                or self.locations.get(locations[0], ()).count(level) != 1
                or [key for key, members in self.locations.items() if level in members] != list(locations)):
            return 'Wales link broken' if locations == ('Wales',) else 'Contour Stages link broken'
        if self.photos.get(level) != (level, '/Game/Stagegen/'+level+'/T_LoadingPhoto', 'T_LoadingPhoto'):
            return 'photo link broken'
        return 'linked'


def resolve(providers, notes=None):
    chosen = []
    for path in PATHS:
        sources = sorted((p for p in providers if path in p.paths), key=lambda p:p.rank, reverse=True)
        if len(sources) > 1 and sources[0].rank == sources[1].rank:
            if notes is not None:
                notes.append(f'Equal priority — {LABELS[len(chosen)]}, patch {sources[0].rank}')
            raise Issue('MENU-TIE')
        chosen.append(sources[0] if sources else None)
    return chosen


def managed(files):
    from launcher_compat import _index
    menus, assets = [], set()
    for file in files:
        if file.suffix.lower() != '.utoc' or not file.exists():
            continue
        check(file.resolve() == file and file.with_suffix('.ucas').resolve() == file.with_suffix('.ucas'),
              'LAUNCHER-LINK')
        paths = list(_index(file))
        source = provider(file, 'Contour', paths)
        if source:
            menus.append(source)
        assets.update(canonical(p) for p in paths if p.endswith(('.umap', 't_loadingphoto.uasset')))
    return menus, assets


def payload(level, assets):
    if ('acr/content/levels/'+level+'.umap').casefold() not in assets:
        return 'world missing'
    if ('acr/content/stagegen/'+level+'/T_LoadingPhoto.uasset').casefold() not in assets:
        return 'photo texture missing'
    return 'present'


class Audit:
    def __init__(self, game, external, launcher):
        self.game, self.external, self.launcher = game, external, launcher
        self.cache = {}
        self.notes = []
        self.state = 'unverified'
        self.code = None

    def read(self, sources, describe=False, *, contribution=None, collect_faults=False):
        selected = resolve(sources, self.notes)
        if describe:
            ranks = [p.kind+' '+str(p.rank) if p else 'stock' for p in selected]
            self.notes.append('Predicted providers — '+', '.join(f'{k} {s}' for k,s in zip(LABELS, ranks)))
        archives, tables = {}, []
        failed = False
        for label, path, source in zip(LABELS, PATHS, selected):
            key = (path, source)
            if key not in self.cache:
                try:
                    if source is None:
                        if not hasattr(self.game, 'doctor_stock'):
                            self.game.doctor_stock = {}
                        if path not in self.game.doctor_stock:
                            self.game.doctor_stock[path] = decode(self.game.read(path), path)
                        self.cache[key] = self.game.doctor_stock[path]
                    else:
                        if source not in archives:
                            archives[source] = read_container(source.file)
                        self.cache[key] = read_table(self.game, archives[source], path)
                except Exception as error:
                    context = ('stock' if source is None else f'{source.kind}, patch {source.rank}')
                    if contribution is not None:
                        context = f'input {contribution}, {context}'
                    reason = error.reason if isinstance(error, TableReadError) else 'table or container read'
                    self.notes.append(f'Unreadable table — {label} · {context} · {reason}')
                    code = 'MENU-INPUT-READ' if contribution is not None else 'MENU-READ'
                    if collect_faults and contribution is not None:
                        failed = True
                        continue
                    raise Issue(code) from error
            tables.append(self.cache[key])
        if failed:
            raise Issue('MENU-INPUT-READ')
        try:
            return Menu(tables)
        except (ValueError, IndexError, struct.error) as error:
            if contribution is None:
                raise
            self.notes.append(f'Unreadable table references — input {contribution}')
            raise Issue('MENU-INPUT-READ') from error

    def inspect(self, files, *, editor=None, editor_levels=(), incomplete=(), report_all_inputs=False):
        self.no_photo = set()
        files = list(files)
        local, assets = managed(files)
        if any(p.kind == 'unknown' for p in self.external):
            self.notes.append('MENU-OWNER — unfamiliar combined output. Do not force a refresh.')
        combined = self.external+local
        effective = self.read(combined, True)
        self.effective = effective
        self.local = self.read(local)
        stock = self.read([])
        lost = stock.links-effective.links
        self.notes.append(f'Menu rows — {len(effective.tracks)} tracks, {len(effective.variants)} variants, '
                          f'{len(lost)} changed or missing stock references')
        broken = effective.broken_tracks()
        self.notes.append(f'Tracks with incomplete links — {len(broken)}')
        pending = bool(broken)
        for slug, level in LEVELS.items():
            status, content = effective.status(level), payload(level, assets)
            # A readable index can still reference a missing data file.
            if slug in incomplete:
                content = 'incomplete'
            own = self.local.status(level)
            installed = any(level.removeprefix('ContourLidar') in file.name and 'ContourMenu' not in file.name for file in files)
            if not installed and own == status == 'absent' and content == 'world missing':
                self.notes.append(f'{slug} — absent')
                continue
            # Preserve older editor rows without requiring an unrelated photo upgrade.
            if ((level == editor or level in editor_levels) and own == 'photo link broken'
                    and level not in self.local.photos and content == 'photo texture missing'):
                self.no_photo.add(level)
                self.notes.append(f'{slug} — editor copy without a loading photo')
                if status != own:
                    pending = True
                continue
            self.notes.append(f'{slug} — menu {status}, files {content}, Contour menu {own}')
            if status == 'linked':
                category = effective.tracks[level][2][0]
                self.notes.append(f'{slug} — rally category: '+('Contour Stages' if category == COMMUNITY_LOCATION else 'Wales'))
            if (installed and own == 'absent') or (own != 'absent' and (own != 'linked' or content != 'present')) or (
                    own == 'absent' and content != 'world missing'):
                self.code = 'MENU-CONTENT'
            if status != own or (status == own == 'linked' and effective.tracks[level][2] != self.local.tracks[level][2]):
                pending = True
                if own == 'absent':
                    self.notes.append(f'{slug} — stale listing without a managed stage. Avoid selecting it.')
        if any(p.kind == 'unknown' for p in self.external):
            raise Issue('MENU-OWNER')
        if self.external and not self.launcher:
            raise Issue('MENU-EXTERNAL')
        # The published launcher raises its patch above competing inputs.
        # Require that it actually wins every contested table, not just that
        # its filename contains a larger number.
        for path, winner in zip(PATHS, resolve(combined)):
            if any(p.kind == 'mod' and p.rank >= 9 and path in p.paths for p in self.external):
                check(winner.kind == 'launcher', 'LAUNCHER-PRIORITY')
        # A launcher output may be complete for Contour but omit another creator.
        # Compare each input's non-stock references with the predicted winners.
        inputs = sorted((p for p in self.external if p.kind == 'mod'),
                        key=lambda p: (p.rank, str(p.file).casefold(), str(p.file)))
        check(len(inputs) <= 64, 'MENU-READ')
        additions = set()
        unreadable = 0
        for number, source in enumerate(inputs, 1):
            try:
                contribution = self.read([source], contribution=f'{number}/{len(inputs)}',
                                         collect_faults=report_all_inputs)
                additions.update(contribution.links-stock.links)
            except Issue as error:
                if not report_all_inputs or error.code != 'MENU-INPUT-READ':
                    raise
                unreadable += 1
            finally:
                # Bound memory independently of the number of large mod containers.
                for path in source.paths:
                    self.cache.pop((path, source), None)
        if unreadable:
            self.notes.append(f'Other stage inputs — {len(inputs)} packages, {unreadable} unreadable')
            raise Issue('MENU-INPUT-READ')
        missing = additions-effective.links
        if inputs:
            self.notes.append(f'Other stage inputs — {len(inputs)} packages, {len(additions)} custom references, '
                              f'{len(missing)} missing from predicted menu')
        if missing:
            pending = True
        if self.code:
            raise Issue(self.code)
        if not self.launcher:
            check(not lost and not broken, 'MENU-LOSS')
        if pending or lost:
            self.state = 'pending'
        else:
            self.state = 'checked'

    def validate(self, files, level, removing):
        local, assets = managed(files)
        # Validate the planned Contour input independently of the launcher's stale output.
        menu = self.read(local)
        check(menu.status(level) == ('absent' if removing else 'linked'), 'MENU-LINK')
        check(self.local.retained(level) <= menu.links and not menu.broken_tracks(), 'MENU-LOSS')
        check(self.read([]).links <= menu.links, 'MENU-LOSS')
        for other in LEVELS.values():
            if menu.status(other) != 'absent':
                if (other != level and other in self.no_photo and menu.status(other) == 'photo link broken'
                        and other not in menu.photos and payload(other, assets) == 'photo texture missing'):
                    continue
                check(menu.status(other) == 'linked', 'MENU-LINK')
                check(payload(other, assets) == 'present', 'MENU-CONTENT')
        after = self.read(self.external+local)
        check(self.effective.retained(level) <= after.links, 'MENU-LOSS')
        if not self.launcher:
            check(after.links == menu.links, 'MENU-LINK')
        self.state = 'reviewed'
        self.notes.append('Proposed Contour menu checked. Existing links preserved in the predicted layout.')
        self.expected = menu.links, after.links
