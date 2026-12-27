"""Synthetic package and failure-path tests. Requires the local Contour checkout."""

from copy import deepcopy
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

if __name__ == '__main__':
    scratch = tempfile.TemporaryDirectory()
    for name in list(os.environ):
        if name.startswith(('ACR_', 'CONTOUR_')):
            del os.environ[name]
    os.environ.update(LOCALAPPDATA=scratch.name, CONTOUR_DATA=scratch.name,
                      CONTOUR_GAME_ROOT=str(Path(scratch.name)/'no-game'))

import project  # Configure the vendored package reader.
import forest_shade as trial
import forest_grass
from goldhill_bend_native import asset_file
from native import add_materials
from native_foliage import FOREST_STEMS
from stagegen.build.rename import rename_package
from stagegen.extract.zen import Package
from test_loading_screens import package


class CanopyMaterialTests(unittest.TestCase):
    def setUp(self):
        self.level = 'ContourLidar0123456789ab'
        source = forest_grass.STEMS
        leaf = source.rsplit('/', 1)[1]
        old = forest_grass.destination(self.level, source)
        body = struct.pack('<IIBif', 1, 0, 2, -1, .4)+b'unchanged'
        stock = package([leaf, 'Color Intensity', source], body)
        self.game = SimpleNamespace(build='26756580', read={asset_file(source): stock}.__getitem__)
        self.art = forest_grass.override(self.game, source, old, forest_grass.TUNING[source])
        self.rows, self.items = [], []
        tree = '/Game/Foliage/Trees/SpruceWales/SM_SpruceWales05'
        for key, mesh, x in (('trees', tree, 0.), ('closed', FOREST_STEMS, 0.),
                             ('clear', FOREST_STEMS, 50.), ('more', FOREST_STEMS, 1.)):
            path = '/Game/Levels/'+self.level+'/_Generated_/'+key
            original = Package(package([key, path], b'opaque sample cell'))
            self.rows.append(dict(mesh=mesh, copy_id=key, x=x))
            if key != 'trees':
                fake = SimpleNamespace(read=lambda name: self.art[name][1])
                original, _ = add_materials(original, fake, [old])
                self.rows[-1]['material_override'] = old
            # Mirror the writer's canonical name batch version for the
            # initially import-free synthetic fixture.
            raw = rename_package(original.d, lambda n: n)
            self.items.append(('acr/Content/'+path[6:]+'.umap', raw, (), b'suffix'))

    def apply(self):
        def pivots(raw, row, level):
            if row['copy_id'] == 'trees':
                return np.array([[x, y, 0.] for x in range(-2, 3) for y in range(-2, 3)]), np.ones(25)
            return np.array([[row['x'], 0., 0.]]), np.ones(1)

        with patch.object(trial, '_pivots', side_effect=pivots), patch(
                'native_foliage.mesh_corners', return_value=np.array([[0., 0., 1800.]])):
            return trial.apply(self.game, self.level, self.rows, self.items, self.art)

    def test_two_groups_share_an_asset_and_open_ground_is_untouched(self):
        before = deepcopy((self.rows, self.items, self.art))
        report = self.apply()
        self.assertEqual(report['changed_cells'], 2)
        self.assertEqual(report['new_materials'], 1)
        self.assertEqual(report['instances_by_grade'], [1, 0, 0, 2])
        for i in (0, 2):
            self.assertEqual(self.rows[i], before[0][i])
            self.assertEqual(self.items[i], before[1][i])
        for i in (1, 3):
            target = self.rows[i]['material_override']
            self.assertIn('/GrassShade3/', target)
            cell = Package(self.items[i][1])
            self.assertEqual(cell.imported_package_names(), [target])
            self.assertEqual(cell.export_bytes(cell.exports[0]), b'opaque sample cell')
            material = Package(self.art[asset_file(target)][1])
            value = material.export_bytes(material.exports[0])
            self.assertAlmostEqual(struct.unpack_from('<f', value, 13)[0], .17*.88)
            self.assertTrue(value.endswith(b'unchanged'))
        self.assertEqual(self.rows[1]['material_override'], self.rows[3]['material_override'])

    def test_late_readback_failure_leaves_earlier_groups_and_materials_untouched(self):
        path, raw, refs, suffix = self.items[-1]
        corrupted = bytearray(raw)
        struct.pack_into('<Q', corrupted, Package(raw).imported_hashes_off, 123)
        self.items[-1] = path, bytes(corrupted), refs, suffix
        before = deepcopy((self.rows, self.items, self.art))
        with self.assertRaisesRegex(ValueError, 'round trip'):
            self.apply()
        self.assertEqual(before, (self.rows, self.items, self.art))

    def test_reject_unexpected_material_or_missing_output(self):
        self.rows[-1]['material_override'] = '/Game/Unrelated'
        with self.assertRaisesRegex(ValueError, 'unmodified'):
            self.apply()
        self.rows[-1]['material_override'] = self.rows[1]['material_override']
        self.items.pop()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            self.apply()

    def test_reject_foreign_host_and_asset_collision(self):
        level = self.level
        self.level = 'WalesS4HafrenSouth'
        with self.assertRaisesRegex(ValueError, 'host'):
            self.apply()
        self.level = level
        existing = next(iter(self.art))
        self.art[existing.replace('/ForestGrass/', '/GrassShade3/')] = self.art[existing]
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.apply()


class CoverReuseTests(unittest.TestCase):
    def test_forest_edit_refreshes_shade_even_when_only_removing_a_tree(self):
        from forest_canopy import SLOTS
        tree = {'asset': next(iter(SLOTS)), 'x': 5}
        grass = {'asset': FOREST_STEMS, 'x': 10}
        previous = dict(added=[tree, grass])
        self.assertFalse(trial.same_cover(previous, dict(added=[grass])))
        self.assertFalse(trial.same_cover(previous, dict(added=[tree, dict(grass, x=11)])))
        self.assertTrue(trial.same_cover(previous, dict(added=[tree, grass, {'asset':'marker'}])))


if __name__ == '__main__':
    unittest.main()
