"""Installed palette discovery must be independent of the expensive Wales scan."""
import unittest
from unittest.mock import patch

import automation


class EcosystemTests(unittest.TestCase):
    def test_only_known_fern_meshes_skip_the_standard_name_filter(self):
        import project
        from types import SimpleNamespace
        index = ['acr/Content/Foliage/GroundCover/Fern/'+name+'.uasset'
                 for name in ('Fern_01', 'Fern_02', 'FT_Fern_01', 'T_Fern_01', 'Fern_03')]
        with patch('project.game', return_value=SimpleNamespace(index=index)):
            rows = project.catalog.__wrapped__()
        self.assertEqual(set(rows), {'/Game/Foliage/GroundCover/Fern/Fern_01',
                                     '/Game/Foliage/GroundCover/Fern/Fern_02'})
        self.assertTrue(all(row['available'] and row['group'] == 'Grass' for row in rows.values()))

    def test_pavement_painter_includes_generated_birches_and_flowers(self):
        from ecosystem import collection
        from munster_canopy import BIRCHES
        from munster_forest import FLOWERS
        catalog = {p: {'available': True} for p in (*BIRCHES, FLOWERS)}
        self.assertEqual(collection('forest_pavement', catalog)['assets'], sorted(catalog))
        self.assertEqual(collection('forest_gravel', catalog)['assets'], [])
        catalog[FLOWERS]['available'] = False
        self.assertEqual(collection('forest_pavement', catalog)['assets'], sorted(BIRCHES))

    def test_recipe_assets_and_legacy_collection(self):
        spruce = '/Game/Foliage/Trees/SpruceWales/SM_SpruceWales05'
        maple = '/Game/Foliage/Trees/Blackmaple/SM_Blackmaple01'
        desert = '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01'
        sign = '/Game/Props/FranceTrafficSigns/SM_Sign'
        hidden = '/Game/Props/AlsaceBuildings/SM_Hidden'
        catalog = {path: {} for path in (spruce, maple, desert, sign)}
        catalog[hidden] = {'available': False}
        with patch.object(automation, 'catalog', return_value=catalog), \
             patch('ecosystem.wales_assets', return_value=(spruce, hidden)) as legacy:
            for style, expected in (('forest_gravel', [spruce]), ('forest_pavement', [maple, sign]),
                                    ('desert_gravel', [desert])):
                result = automation.dispatch('asset.ecosystem', {'style': style})
                self.assertEqual(result['assets'], expected)
                self.assertTrue(result['basis'])
            with self.assertRaises(ValueError):
                automation.dispatch('asset.ecosystem', {'style': 'other'})
            legacy.assert_not_called()
            self.assertEqual(automation.dispatch('asset.ecosystem'), {
                'assets': [spruce], 'basis': 'Wales stage references and the tested imported palette'})
            legacy.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
