"""Loading-art binary roundtrips and isolated install/recovery transactions."""
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

import loading_photo
import loading_screens as loading
from stagegen.build.rename import export_hash
from stagegen.build.zen_write import _name_batch, SUMMARY
from stagegen.extract.zen import Package
from stagegen.build import tables


def package(names, body, *, bulk=None):
    """Minimal synthetic Zen export; no installed game payloads in fixtures."""
    batch = _name_batch(names, 0xC1640000)
    prefix = struct.pack('<Q', 32) + struct.pack('<QQQII', *bulk, 0) if bulk else b''
    imports = 60 + len(batch) + len(prefix)
    export_end = imports + 72
    header_size = export_end + 4
    summary = struct.pack(SUMMARY, 0, header_size, len(names)-1, 0, 0, header_size,
                          imports, imports, imports, export_end, export_end, export_end,
                          export_end, 0, 0)
    export = struct.pack('<QQIIQQQQQI', 0, len(body), 0, 0, *([2**64-1]*4), export_hash(names[0]), 0) + bytes(4)
    return summary + batch + prefix + export + bytes(4) + body


def texture_template():
    size = 7680*2160//2
    head = bytearray(116)
    head[:6] = bytes.fromhex('040409020f03')
    struct.pack_into('<2I', head, 6, 7680, 2160)
    struct.pack_into('<2I', head, 48, 2, 0)
    struct.pack_into('<Q', head, 56, size+76)
    struct.pack_into('<3I', head, 80, 7680, 2160, 1)
    head[92:116] = struct.pack('<I', 8) + b'PF_DXT1\0' + struct.pack('<3I', 0, 1, 0)
    body = bytes(head) + bytes(size) + struct.pack('<3I', 7680, 2160, 1) + bytes(12)
    return package(['T_Fixture', 'None', 'PF_DXT1', '/Game/Fixture/T_Fixture'], body,
                   bulk=(116, 2**64-1, size, 0x48))


def table_template():
    names = ['Default', 'WalesS4HafrenSouth', '/Game/Stock/Texture', 'Texture', 'DT_LoadingScreen',
             '/Game/Data/UI/Datatable/DT_LoadingScreen']
    rows = [struct.pack('<ii', i, 0) + b'\0\5' + struct.pack('<6i', i, 0, 2, 0, 3, 0) + bytes(4) for i in (0, 1)]
    return package(names, b'\0\1' + struct.pack('<I', len(rows)) + b''.join(rows))


class LoadingScreenTests(unittest.TestCase):
    def test_draft_photo_is_portable_and_preserves_full_1080p_pixels(self):
        photo = Image.new('RGB', (1920, 1080), (37, 89, 149))
        photo.putpixel((1919, 1079), (205, 32, 85))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'Documents sample.png'
            photo.save(path, comment='source metadata')
            setting = loading_photo.import_photo(path)
        self.assertEqual(setting['name'], 'Documents sample.png')
        self.assertEqual(loading_photo.validate(setting).tobytes(), photo.tobytes())
        for invalid in ({**setting, 'png':'data:image/png;base64,wrong'},
                        {**setting, 'name':'C:/Documents sample.png'}):
            with self.assertRaisesRegex(ValueError, 'saved loading photo'):
                loading_photo.validate(invalid)

    def test_loading_view_samples_a_full_1080p_photo_at_half_scale(self):
        name = loading.ART + 'T_' + 'a'*64
        photo = Image.new('RGB', (1920, 1080), (205, 50, 20))
        for point, color in (((0, 0), (10, 20, 30)), ((1919, 0), (42, 59, 76)),
                             ((0, 1079), (209, 118, 28)), ((1919, 1079), (75, 97, 111))):
            photo.putpixel(point, color)
        raw, preview = loading.texture(texture_template(), photo, name)
        pk = Package(raw)
        body = pk.export_bytes(pk.exports[0])
        self.assertEqual(pk.name, name)
        self.assertEqual(preview.size, photo.size)
        self.assertEqual(preview.tobytes(), photo.tobytes())
        self.assertEqual(struct.unpack_from('<2I', body, 6), (7680, 2160))
        self.assertEqual(struct.unpack_from('<2I', body, 80), (7680, 2160))
        self.assertEqual(struct.unpack_from('<3I', body, len(body)-24), (7680, 2160, 1))
        self.assertEqual(struct.unpack_from('<Q', body, 56)[0], len(body)-64)
        start, _, size, flags = struct.unpack_from('<QQQI', raw, pk.imported_hashes_off-32)
        self.assertEqual(flags, 0x48)
        self.assertEqual(size, 7680*2160*4)
        self.assertEqual(body[start:start+4], b'\0\0\0\xff')
        # Sample the outermost 2x2 blocks of the actual viewport crop. The
        # previous build left these black and put the photo at half size.
        for x, y, rgb in ((1920, 0, (10, 20, 30)), (5758, 0, (42, 59, 76)),
                          (1920, 2158, (209, 118, 28)), (5758, 2158, (75, 97, 111))):
            bgra = bytes((*reversed(rgb), 255))
            for row in (y, y + 1):
                pixel = start + 4 * (row * 7680 + x)
                self.assertEqual(body[pixel:pixel + 8], bgra * 2)

    def test_table_keys_bind_each_photo_and_retain_all_other_rows(self):
        first, second = 'ContourLidar'+'1'*12, 'ContourLidar'+'2'*12
        a, b = loading.ART+'T_'+'a'*64, loading.ART+'T_'+'b'*64
        original = table_template()
        raw, audit = loading.loading_table(original, {first:a, second:b})
        table = tables.Table(Package(raw))
        old = tables.Table(Package(original))
        self.assertEqual([key for key, _ in table.rows], ['Default', 'WalesS4HafrenSouth', first, second])
        for key, row in old.rows:
            self.assertEqual(table.row(key), row)
        changed, _ = loading.loading_table(raw, {first:b})
        after = tables.Table(Package(changed))
        self.assertEqual(after.row(second), table.row(second))
        self.assertEqual(after.names[struct.unpack_from('<I', after.row(first), 18)[0]], b)
        self.assertEqual(audit['retained_rows'], 2)
        stage_photo = loading.stage_texture(second)
        updated, _ = loading.loading_table(changed, {second:stage_photo})
        removed, result = loading.loading_table(updated, {second:None})
        final = tables.Table(Package(removed))
        self.assertEqual(result['removed_rows'], [second])
        self.assertEqual(final.row(first), after.row(first))
        for key, row in old.rows:
            self.assertEqual(final.row(key), row)
        with self.assertRaises(KeyError):
            final.row(second)
        with self.assertRaises(ValueError):
            loading.loading_table(original, {first:stage_photo})
        for key in ('WalesS4HafrenSouth', 'ContourLidar123'):
            with self.assertRaises(ValueError):
                loading.loading_table(original, {key:a})

    def test_install_restore_stale_approval_and_unrelated_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, mods = root/'build', root/'game'/'Paks'/'~mods'
            source.mkdir(); mods.mkdir(parents=True); (source/'backup').mkdir()
            (mods/'unrelated.pak').write_bytes(b'keep')
            stem = loading.PREFIX+'81_P'
            incoming = {}
            for ext in loading.EXTENSIONS:
                name = stem+ext
                (source/name).write_bytes(ext.encode())
                incoming[name] = dict(bytes=len(ext), sha256=loading.digest(source/name))
            owner = dict(destination=str(mods), files={})
            plan = dict(kind=loading.FORMAT, build='fixture', destination=str(mods), physical_destination=str(mods.resolve()),
                        source=str(source), owner_before=owner, actions=dict(install=incoming, remove={}), packages={},
                        prior_table_sha256=loading.sha(b'fixture'), photos={})
            plan['plan_id'] = loading.sha(loading.packed(plan))[:16]
            file = source/'install-plan.json'
            loading.write_atomic(file, loading.packed(plan))
            receipt = root/'state'/'installed.json'
            g = SimpleNamespace(build='fixture', paks=mods.parent, read=lambda _:b'fixture')
            with patch.object(loading, 'game', return_value=g), patch.object(loading, 'validate_root', return_value=mods), \
                 patch.object(loading, 'receipt_path', return_value=receipt), patch.object(loading, '_providers', return_value=None), \
                 patch.object(loading, 'closed'), patch.object(loading, 'management_lock'):
                with self.assertRaisesRegex(ValueError, 'exact'):
                    loading.change(file, 'wrong')
                result = loading.change(file, plan['plan_id'])
                self.assertEqual(result['state'], 'installed')
                for name, record in incoming.items():
                    loading.require_file(mods/name, record)
                self.assertEqual(loading.change(file, plan['plan_id'])['state'], 'installed')
                loading.change(file, plan['plan_id'], restore=True)
                self.assertFalse(any((mods/name).exists() for name in incoming))
                self.assertEqual((mods/'unrelated.pak').read_bytes(), b'keep')
                # Resume after power loss during the copy, using the exact journal.
                after = dict(destination=str(mods), files={name:r['sha256'] for name,r in incoming.items()})
                loading.write_atomic(receipt.with_name('menu-swap-pending.json'), loading.packed(after))
                first = next(iter(incoming))
                (mods/first).write_bytes((source/first).read_bytes())
                self.assertEqual(loading.change(file, plan['plan_id'])['state'], 'installed')
                loading.change(file, plan['plan_id'], restore=True)
                # A copy failure must leave the previous files and owner intact.
                from menu_swap import copy_checked
                count = 0
                def fail_second(src, dst, record, **kwargs):
                    nonlocal count
                    count += 1
                    if count == 2:
                        raise OSError('fixture disk failure')
                    return copy_checked(src, dst, record, **kwargs)
                with patch('menu_swap.copy_checked', side_effect=fail_second), self.assertRaisesRegex(OSError, 'disk failure'):
                    loading.change(file, plan['plan_id'])
                self.assertEqual(loading.read(receipt), owner)
                self.assertFalse(any((mods/name).exists() for name in incoming))
                self.assertEqual((mods/'unrelated.pak').read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
