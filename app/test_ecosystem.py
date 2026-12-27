"""Installed palette discovery must be independent of the expensive Wales scan."""
import unittest
from unittest.mock import patch

import automation


class EcosystemTests(unittest.TestCase):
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
