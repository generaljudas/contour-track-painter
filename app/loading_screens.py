"""Build and reversibly install loading photographs for explicit local track IDs.

This separate overlay survives ordinary scenery rebuilds. Photos and cooked
game resources stay in the workspace; neither belongs in the source checkout.
"""
import argparse
import hashlib
import io
import json
import re
import struct
from pathlib import Path

from PIL import Image, ImageOps

from project import game, read, REMIX
from painter import DATA, packed, write_atomic
from deployment import closed, digest, validate_root
from menu_swap import require_file, switch
from stage_management import management_lock
from stagegen.build import container_header as headers, tables
from stagegen.build.cityhash import name_hash
from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
from stagegen.build.rename import rename_package
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.iostore import Container
from stagegen.extract.zen import Package
from loading_photo import SCREEN_SIZE

TABLE = 'acr/Content/Data/UI/Datatable/DT_LoadingScreen.uasset'
TEMPLATE = 'acr/Content/Data/UITextures/MenuImages/TrackLoadingBkg/T_HafrenSouthTrackBkgWide.uasset'
ART = '/Game/Contour/LoadingScreens/'
PREFIX = 'pakchunk99-ContourLoadingScreens_'
EXTENSIONS = ('.pak', '.utoc', '.ucas')
FORMAT = 'contour-loading-screens/1'
CANVAS_SIZE = (7680, 2160)
# In ACR's 16:9 loading layout, a centered 1920x1080 texture region appeared
# at 960x540. The full screen samples the center 3840x2160 of the stock canvas.
VISIBLE_TEXTURE_BOX = (1920, 0, 5760, 2160)
VISIBLE_TEXTURE_SIZE = (3840, 2160)
PIXEL_FORMAT = 'PF_B8G8R8A8'
LEVEL_ID = r'ContourLidar[0-9a-f]{12}'
LEGACY_ASSET = re.escape(ART) + r'T_[0-9a-f]{64}'
LEGACY_OVERLAY = PREFIX + r'\d+_P\.utoc'


def stage_texture(level):
    if not re.fullmatch(LEVEL_ID, level):
        raise ValueError('Loading photos require an explicit custom LiDAR track ID.')
    return '/Game/Stagegen/' + level + '/T_LoadingPhoto'


def texture_file(name):
    return 'acr/Content/' + name.removeprefix('/Game/') + '.uasset'


def legacy_inventory(paths):
    return (TABLE in paths and all(path == TABLE or re.fullmatch(
        r'acr/Content/Contour/LoadingScreens/T_[0-9a-f]{64}\.uasset', path) for path in paths))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def receipt_path():
    # Separate transaction directory: menu_swap's pending journal is local here.
    return DATA / 'engine-state' / 'loading-screens' / 'installed.json'


def _scope(records):
    stems = {Path(name).stem for name in records}
    if len(stems) != 1:
        raise ValueError('Expected one loading-art container trio.')
    stem = stems.pop()
    if (not re.fullmatch(PREFIX + r'\d+_P', stem)
            or set(records) != {stem + ext for ext in EXTENSIONS}):
        raise ValueError('Unexpected loading-art file scope.')
    return stem


def texture(template, image, name):
    """Put the whole photo in the visible center of the native loading canvas."""
    if not re.fullmatch(LEGACY_ASSET + '|/Game/Stagegen/' + LEVEL_ID + '/T_LoadingPhoto', name):
        raise ValueError('Unexpected loading texture name.')
    if not all(4 <= side <= 8192 for side in image.size):
        raise ValueError('Loading photos must be between 4 and 8192 pixels per side.')
    source = Package(template)
    if len(source.exports) != 1 or source.imported_package_names():
        raise ValueError('Unexpected loading texture template.')
    body = source.export_bytes(source.exports[0])
    width, height = CANVAS_SIZE
    size = width * height // 2
    entry = source.imported_hashes_off - 32
    if (len(body) != size + 140 or body[:6] != bytes.fromhex('040409020f03')
            or struct.unpack_from('<2I', body, 6) != CANVAS_SIZE
            or 'PF_DXT1' not in source.names
            or struct.unpack_from('<2I', body, 48) != (source.names.index('PF_DXT1'), 0)
            or struct.unpack_from('<Q', body, 56)[0] != len(body) - 64
            or struct.unpack_from('<3I', body, 80) != (*CANVAS_SIZE, 1)
            or body[92:116] != struct.pack('<I', 8) + b'PF_DXT1\0' + struct.pack('<3I', 0, 1, 0)
            or body[-24:] != struct.pack('<3I', *CANVAS_SIZE, 1) + bytes(12)
            or struct.unpack_from('<Q', source.d, entry - 8)[0] != 32
            or struct.unpack_from('<QQQI', source.d, entry) != (116, 2**64-1, size, 0x48)):
        raise ValueError('The supported inline loading texture layout changed.')

    framed = ImageOps.pad(ImageOps.exif_transpose(image).convert('RGB'), SCREEN_SIZE,
                          method=Image.Resampling.LANCZOS, color='black')
    canvas = Image.new('RGBA', CANVAS_SIZE, (0, 0, 0, 255))
    # Give each 1080p pixel a 2x2 texel block so the game's half-scale sampling
    # reproduces the original pixel without interpolation across its neighbors.
    canvas.paste(framed.resize(VISIBLE_TEXTURE_SIZE, Image.Resampling.NEAREST), VISIBLE_TEXTURE_BOX[:2])
    pixels = canvas.tobytes('raw', 'BGRA')
    del canvas

    renamed = {source.name: name, source.exports[0].name: name.rsplit('/', 1)[1],
               'PF_DXT1': PIXEL_FORMAT}
    pk = Package(rename_package(template, lambda value: renamed.get(value, value)))
    pixel_format = PIXEL_FORMAT.encode('ascii') + b'\0'
    head = bytearray(body[:92] + struct.pack('<I', len(pixel_format)) + pixel_format + body[104:116])
    payload_size = len(head) + len(pixels) + len(body[-24:])
    struct.pack_into('<Q', head, 56, payload_size - 64)
    payload = bytes(head) + pixels + body[-24:]
    del pixels
    data = bytearray(rewrite_package(pk, {0: payload}))
    entry = pk.imported_hashes_off - 32
    struct.pack_into('<QQQ', data, entry, len(head), 2**64-1, width * height * 4)
    result = bytes(data)
    del data
    reopened = Package(result)
    export = reopened.exports[0]
    if (reopened.name != name or PIXEL_FORMAT not in reopened.names or export.serial_size != payload_size
            or memoryview(result)[export.data_offset:export.data_offset + payload_size] != payload):
        raise ValueError('Loading texture readback failed.')
    # Read the game's center crop and sample it at its observed 1:2 scale.
    left, top, _, _ = VISIBLE_TEXTURE_BOX
    start = export.data_offset + len(head) + 4 * (top * width + left)
    stride = width * 4
    row_bytes = VISIBLE_TEXTURE_SIZE[0] * 4
    rows = (result[offset:offset + row_bytes]
            for offset in range(start, start + VISIBLE_TEXTURE_SIZE[1] * stride, stride))
    visible = Image.frombytes('RGBA', VISIBLE_TEXTURE_SIZE, b''.join(rows), 'raw', 'BGRA')
    preview = visible.resize(SCREEN_SIZE, Image.Resampling.BOX).convert('RGB')
    if preview.tobytes() != framed.tobytes():
        raise ValueError('Visible loading-screen pixels changed during cooking.')
    return result, preview


def loading_table(raw, mappings):
    """Add/update requested IDs and retain every other row and name index."""
    old = tables.Table(Package(raw))
    table = tables.Table(Package(raw))
    donor = table.row('WalesS4HafrenSouth')
    if len(donor) != 38 or donor[8:10] != b'\x00\x05' or donor[-4:] != bytes(4):
        raise ValueError('The supported loading-table row layout changed.')
    original_keys = [key for key, _ in old.rows]
    for level, path in sorted(mappings.items()):
        private = stage_texture(level)
        if path is None:
            table.rows = [entry for entry in table.rows if entry[0] != level]
            continue
        if path != private and not re.fullmatch(LEGACY_ASSET, path):
            raise ValueError('Unexpected loading photograph path.')
        row = (table.row(level) if level in original_keys else
               table.copy_row('WalesS4HafrenSouth', level, {}))
        row[:] = table.fname(level) + b'\x00\x05' + table.fname(level) + table.fname(path) + table.fname(path.rsplit('/', 1)[1]) + bytes(4)
    result = raw if table.rows == old.rows and table.names == old.names else table.build()
    actual = tables.Table(Package(result))
    if actual.names[:len(old.names)] != old.names:
        raise ValueError('Existing loading-table name indices changed.')
    deleted = {level for level, path in mappings.items() if path is None}
    added = {level for level, path in mappings.items() if path is not None and level not in original_keys}
    expected_keys = [key for key in original_keys if key not in deleted] + sorted(added)
    if [key for key, _ in actual.rows] != expected_keys:
        raise ValueError('Loading-table row inventory changed.')
    for key, row in old.rows:
        if key not in mappings and actual.row(key) != row:
            raise ValueError('An unrelated loading-screen row changed: ' + key)
    for level, path in mappings.items():
        if path is None:
            continue
        row = actual.row(level)
        if (actual.names[struct.unpack_from('<I', row, 10)[0]] != level
                or actual.names[struct.unpack_from('<I', row, 18)[0]] != path
                or actual.names[struct.unpack_from('<I', row, 26)[0]] != path.rsplit('/', 1)[1]):
            raise ValueError('Loading photograph reference readback failed.')
    return result, dict(changed_tracks=sorted(mappings), retained_rows=len(old.rows)-len(set(mappings)&set(original_keys)),
                        added_rows=sorted(added), removed_rows=sorted(deleted.intersection(original_keys)))


def table_source(g, mods, *, allow_foreign=False):
    """Find the active loading table across normal menus and the earlier overlay."""
    from new_stage_menu import TABLE_PATHS, menu_inventory, merged_list
    candidates = []
    for file in mods.glob('*.utoc'):
        archive = Container(str(file))
        if TABLE not in archive.files or merged_list(file, archive):
            continue
        menu = (re.fullmatch(r'pakchunk99-ContourMenuLidar[0-9a-f]{12}_\d+_P\.utoc', file.name)
                and menu_inventory(archive.files, TABLE_PATHS))
        legacy = re.fullmatch(LEGACY_OVERLAY, file.name) and legacy_inventory(archive.files)
        if not (menu or legacy):
            if allow_foreign:
                return None
            raise ValueError('Another overlay supplies the loading-screen table: ' + file.name)
        if any(not file.with_suffix(ext).is_file() for ext in EXTENSIONS):
            raise ValueError('The loading-screen table provider is incomplete: ' + file.name)
        candidates.append((int(file.stem.rsplit('_', 2)[1]), archive))
    candidates.sort(key=lambda entry:entry[0], reverse=True)
    if candidates:
        if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
            raise ValueError('Ambiguous loading-screen table providers.')
        archive = candidates[0][1]
        index = archive.files[TABLE]
        raw = archive.read(TABLE)
    else:
        archive, index = g.index[TABLE]
        raw = g.read(TABLE)
    record = dict(path=TABLE, source=Path(archive.utoc).name, source_mode='loading_table', prior_sha256=sha(raw))
    return (archive, index), raw, record


def menu_patch(g, level, *, photo=False, clear=False):
    """Replace one loading row and keep all other tracks' artwork references."""
    from stage_management import stage_directory
    active = table_source(g, stage_directory(g), allow_foreign=not (photo or clear))
    if active is None:
        return None
    src, raw, provider = active
    private = stage_texture(level)
    if not photo:
        table = tables.Table(Package(raw))
        if not any(key == level for key, _ in table.rows):
            return None
        row = table.row(level)
        if not clear and (len(row) != 38 or row[8:10] != b'\x00\x05'
                          or row[18:26] != (table.fname(private) if private in table.names else b'')):
            return None
    updated, details = loading_table(raw, {level:private if photo else None})
    return src, updated, provider, dict(path=TABLE, **details)


def _owner(mods):
    owner = read(receipt_path()) if receipt_path().exists() else dict(destination=str(mods), files={})
    if Path(owner['destination']) != mods:
        raise ValueError('Loading-art ownership belongs to another game.')
    if owner['files']:
        _scope(owner['files'])
    return owner


def _providers(g, mods, owner, targets, *, transitioning=False):
    found = []
    for file in mods.glob('*.utoc'):
        archive = Container(str(file))
        if set(archive.files).intersection(targets):
            if file.name not in owner['files']:
                raise ValueError('Another overlay supplies loading artwork: ' + file.name)
            found.append(archive)
    if transitioning:
        return None  # A checked pending swap can temporarily contain both trios.
    if len(found) > 1:
        raise ValueError('Ambiguous loading-art providers.')
    return found[0] if found else None


def prepare(photos, folder):
    """Read stock/installed resources, build locally and save an exact file plan."""
    g = game()
    mods = validate_root(g.paks / '~mods')
    source = Path(folder).resolve()
    if source == g.paks.resolve() or g.paks.resolve() in source.parents or source == mods.resolve() or mods.resolve() in source.parents:
        raise ValueError('Build loading artwork outside the game folders.')
    if source.exists():
        raise ValueError('Choose a fresh loading-art output folder.')
    if not isinstance(photos, dict) or not photos:
        raise ValueError('Supply a mapping from custom track IDs to photograph paths.')
    from new_stage_menu import _menu_sources
    _, menus, _ = _menu_sources(g, None, '')
    tracks = tables.Table(Package(menus[tables.T_TRACKS]))
    for level in photos:
        if not re.fullmatch(r'ContourLidar[0-9a-f]{12}', level) or level not in {key for key, _ in tracks.rows}:
            raise ValueError('Choose an installed local Contour track: ' + str(level))
    owner = _owner(mods)
    if receipt_path().with_name('menu-swap-pending.json').exists():
        raise ValueError('Finish the pending loading-art apply/restore before preparing another update.')
    prior = _providers(g, mods, owner, {TABLE})
    raw = prior.read(TABLE) if prior else g.read(TABLE)
    template = g.read(TEMPLATE)
    payloads, mappings, evidence, previews = {}, {}, {}, {}
    for level, filename in sorted(photos.items()):
        photo = Path(filename).read_bytes()
        identity = sha(photo)
        name = ART + 'T_' + identity
        path = 'acr/Content/' + name[6:] + '.uasset'
        if path not in payloads:
            with Image.open(io.BytesIO(photo)) as image:
                payloads[path], previews[identity] = texture(template, image, name)
        mappings[level] = name
        evidence[level] = dict(photo_sha256=identity, texture=name, size=list(SCREEN_SIZE),
                               canvas_size=list(CANVAS_SIZE), visible_box=list(VISIBLE_TEXTURE_BOX),
                               pixel_format=PIXEL_FORMAT)
    payloads[TABLE], audit = loading_table(raw, mappings)
    # Retain earlier photographs when updating only some of the mapped tracks.
    if prior:
        for path in prior.files:
            if path != TABLE and path not in payloads:
                if not re.fullmatch(r'acr/Content/Contour/LoadingScreens/T_[0-9a-f]{64}\.uasset', path):
                    raise ValueError('Unexpected package in prior loading-art overlay.')
                payloads[path] = prior.read(path)
    _providers(g, mods, owner, set(payloads))
    outgoing = {name: dict(bytes=(mods/name).stat().st_size, sha256=value) for name, value in owner['files'].items()}
    for name, record in outgoing.items():
        require_file(mods/name, record)
    versions = [int(re.fullmatch(PREFIX+r'(\d+)_P', Path(n).stem)[1]) for n in outgoing]
    stem = PREFIX + str(max([80, *versions]) + 1) + '_P'
    source.mkdir(parents=True)
    entries, chunks = {}, []
    for path, data in sorted(payloads.items()):
        pk = Package(data)
        pid = headers.package_id(pk.name)
        entries[pid] = headers.StoreEntry([headers.package_id(n) for n in pk.imported_package_names()])
        chunks.append(ChunkIn(struct.pack('<QHBB', pid, 0, 0, 1), data, path))
    cid = name_hash(stem)
    chunks.append(ChunkIn(container_header_chunk_id(cid), headers.build(headers.ContainerHeader(cid, entries))))
    write_container(str(source/stem), cid, chunks, (REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    expected = {path: sha(data) for path, data in payloads.items()}
    archive = Container(str(source/(stem+'.utoc')))
    if set(archive.files) != set(expected) or any(sha(archive.read(path)) != value for path, value in expected.items()):
        raise ValueError('Loading-art archive readback failed.')
    for identity, preview in previews.items():
        preview.save(source/('preview-'+identity[:12]+'.png'))
    incoming = {stem+ext: dict(bytes=(source/(stem+ext)).stat().st_size, sha256=digest(source/(stem+ext))) for ext in EXTENSIONS}
    backup = source/'backup'
    backup.mkdir()
    from menu_swap import copy_checked
    for name, record in outgoing.items():
        copy_checked(mods/name, backup/name, record)
    plan = dict(kind=FORMAT, build=g.build, destination=str(mods), physical_destination=str(mods.resolve()), source=str(source),
                owner_before=owner, actions=dict(install=incoming, remove=outgoing), packages=expected,
                prior_table_sha256=sha(raw), photos=evidence, table_audit=audit)
    plan['plan_id'] = sha(packed(plan))[:16]
    write_atomic(source/'install-plan.json', packed(plan))
    return plan


def change(file, approval, *, restore=False):
    file = Path(file).resolve(strict=True)
    plan = read(file)
    content = {key: value for key, value in plan.items() if key != 'plan_id'}
    if plan.get('kind') != FORMAT or approval != plan['plan_id'] or sha(packed(content))[:16] != approval:
        raise ValueError('Approve the exact loading-art plan ID.')
    source = Path(plan['source'])
    incoming, outgoing = plan['actions']['install'], plan['actions']['remove']
    _scope(incoming)
    if outgoing:
        _scope(outgoing)
    if source != file.parent:
        raise ValueError('Unexpected loading-art plan location.')
    g = game()
    mods = validate_root(g.paks/'~mods')
    if g.build != plan['build'] or str(mods) != plan['destination'] or str(mods.resolve()) != plan['physical_destination']:
        raise ValueError('Game installation changed since the plan.')
    with management_lock():
        closed()
        owner = _owner(mods)
        after = {**plan['owner_before'], 'files': {name: record['sha256'] for name, record in incoming.items()}}
        receipt = receipt_path()
        pending = receipt.with_name('menu-swap-pending.json')
        desired = plan['owner_before'] if restore else after
        resuming = pending.exists()
        if resuming and read(pending) != desired:
            raise ValueError('A different loading-art transaction is pending.')
        installed = not restore and owner == after and not resuming
        if not restore and not installed and owner != plan['owner_before']:
            raise ValueError('Loading artwork changed since this plan.')
        conflict_owner = {**owner, 'files': {**owner['files'], **desired['files']}} if resuming else owner
        _providers(g, mods, conflict_owner, set(plan['packages']), transitioning=resuming)
        if not restore:
            for name, record in incoming.items():
                require_file(source/name, record)
            if installed:
                for name, record in incoming.items():
                    require_file(mods/name, record)
            elif not resuming:
                prior = _providers(g, mods, owner, {TABLE})
                if sha(prior.read(TABLE) if prior else g.read(TABLE)) != plan['prior_table_sha256']:
                    raise ValueError('The loading table changed since this plan.')
        if not receipt.exists():
            write_atomic(receipt, packed(owner))
        if restore:
            switch(mods, incoming, outgoing, source, source/'backup', receipt, False)
        elif not installed:
            switch(mods, outgoing, incoming, source/'backup', source, receipt, False)
        result = dict(state='restored' if restore else 'installed', plan_id=approval, destination=str(mods),
                      files=outgoing if restore else incoming, photos=plan['photos'])
        write_atomic(source/'installation.json', packed(result))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('prepare')
    build.add_argument('--photos', required=True, help='JSON object: custom track ID -> local photo path')
    build.add_argument('--output', required=True, help='Fresh build folder outside the game')
    for command in ('apply', 'restore'):
        child = sub.add_parser(command)
        child.add_argument('--plan', required=True)
        child.add_argument('--approval', required=True)
    args = parser.parse_args()
    result = (prepare(read(Path(args.photos)), args.output) if args.command == 'prepare' else
              change(args.plan, args.approval, restore=args.command == 'restore'))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
