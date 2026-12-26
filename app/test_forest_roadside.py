"""Exercise the full forest material chain using synthetic Zen exports."""
import struct
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import project  # configure the bundled engine before loading its package readers
import ground_masks as masks
from goldhill_bend_native import asset_file
from native import add_materials, import_path
from stagegen.extract.zen import Package
from test_loading_screens import package


def fixture(path, body=b'', names=()):
    return package([path.rsplit('/', 1)[1], *names, path], body)


class ForestRoadsideTests(TestCase):
    def setUp(self):
        self.files = {}
        self.game = SimpleNamespace(build='26756580', read=self.files.__getitem__)

        def store(path, body, names=(), imports=()):
            pkg = Package(fixture(path, body, names))
            if imports:
                pkg, _ = add_materials(pkg, self.game, imports)
            self.files[asset_file(path)] = pkg.d

        gravel = masks.gravel_parameters()
        store(masks.FOREST_ROAD, b''.join(struct.pack('<IIBi4f', i, 0, 2, -1, *before)
                                         for i, (before, _) in enumerate(gravel.values(), 1)), gravel)
        self.other = '/Game/Synthetic/Unrelated'
        store(self.other, b'keep')
        store(masks.FOREST_TRIM_PARENT, struct.pack('<IIBi4f3f', 1, 0, 2, -1, 1., 1., 2., 3., .3, .7, .3),
              ['ExternalBlendingParams'], [self.other, masks.FOREST_ROAD])
        tiles = [masks.WELSH + 'TerrainMasks/T_HafrenSouth1003_' + s for s in masks.INPUTS.values()]
        for path in tiles:
            store(path, b'tile')
        slots = b''.join(struct.pack('<IIBii', i, 0, 2, -1, -i) for i in range(1, 4))
        store(masks.FOREST_TRIM, slots, masks.INPUTS, tiles + [masks.FOREST_TRIM_PARENT])
        store(masks.FOREST_SOIL, slots, masks.INPUTS, tiles + [self.other])

    def build(self):
        def texture(game, path, image, normal):
            return {asset_file(path): ('template', fixture(path))}

        with patch('ground_masks._texture', texture):
            return masks.materials(self.game, 'ContourLidar0123456789ab', forest=True)

    def test_shoulder_inherits_lane_gravel_and_keeps_local_soil_maps(self):
        art, trim, soil, targets = self.build()
        road = masks.forest_road(soil)
        parent = trim.rsplit('/', 1)[0] + '/' + masks.FOREST_TRIM_PARENT.rsplit('/', 1)[1]
        for original, path, expected in (
                (masks.FOREST_TRIM, trim, [*targets.values(), parent]),
                (masks.FOREST_TRIM_PARENT, parent, [self.other, road]),
                (masks.FOREST_SOIL, soil, [*targets.values(), self.other])):
            template, raw = art[asset_file(path)]
            self.assertEqual(template, asset_file(original))
            before, after = Package(self.game.read(template)), Package(raw)
            self.assertEqual(after.name, path)
            self.assertEqual(after.imported_package_names(), expected)
            self.assertEqual(after.imports, before.imports)
            expected_body = before.export_bytes(before.exports[0])
            if original == masks.FOREST_TRIM_PARENT:
                self.assertNotEqual(masks.FOREST_EDGE_BLEND, (1., 1., 2., 3.))
                expected_body = struct.pack('<IIBi4f3f', 1, 0, 2, -1, *masks.FOREST_EDGE_BLEND, .3, .7, .3)
            self.assertEqual(after.export_bytes(after.exports[0]), expected_body)
            for i, obj in enumerate(after.imports):
                target = asset_file(import_path(after, -1-i))
                source = art[target][1] if target in art else self.game.read(target)
                at = after.imported_hashes_off + 8*(obj & 0xffffffff)
                self.assertEqual(struct.unpack_from('<Q', raw, at)[0], Package(source).exports[0].public_hash)

    def test_rejects_changed_reference_blend(self):
        path = asset_file(masks.FOREST_TRIM_PARENT)
        self.files[path] = self.files[path].replace(struct.pack('<4f', 1., 1., 2., 3.),
                                                   struct.pack('<4f', 2., 1., 2., 3.))
        with self.assertRaisesRegex(ValueError, 'ExternalBlendingParams'):
            self.build()

    def test_rejects_detached_or_mismatched_roadside(self):
        for source, index in ((masks.FOREST_TRIM_PARENT, 1), (masks.FOREST_TRIM, 3)):
            path = asset_file(source)
            stock = Package(self.files[path])
            for offset in (stock.import_map_off, stock.imported_hashes_off):
                with self.subTest(source=source, offset=offset):
                    data = bytearray(stock.d)
                    struct.pack_into('<Q', data, offset + 8*index, 0)
                    self.files[path] = bytes(data)
                    with self.assertRaisesRegex(ValueError, 'roadside parent'):
                        self.build()
            self.files[path] = stock.d
