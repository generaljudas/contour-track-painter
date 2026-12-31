"""Installed palette discovery must be independent of the expensive Wales scan."""
import unittest
from unittest.mock import patch

import automation


class EcosystemTests(unittest.TestCase):
    def test_generated_plants_require_the_matching_landscape(self):
        from ecosystem import validate_autofill
        from horizon import DUNE_PRESETS

        cases = [('greece-soft-fill-v2-s-rock', DUNE_PRESETS),
                 ('greece-soft-fill-v2-i-grass', ('imperial_360',)),
                 ('welsh-forest-v2-tree', ('forest_360',))]
        for preset in (*DUNE_PRESETS, 'forest_360', 'imperial_360', None):
            project = dict(far_away=dict(preset=preset) if preset else None, added=[dict(id='hand')])
            validate_autofill(project)
            for key, allowed in cases:
                doc = dict(project, added=[*project['added'], dict(id=key)])
                if preset in allowed:
                    validate_autofill(doc)
                else:
                    with self.assertRaisesRegex(ValueError, 'Autofill preset'):
                        validate_autofill(doc)
            with self.assertRaisesRegex(ValueError, 'Autofill preset'):
                validate_autofill(dict(project, added=[dict(id=key) for key, _ in cases]))
        paved = dict(far_away=dict(preset='forest_360'), added=[dict(id='welsh-forest-v2-munster-tree')])
        validate_autofill(dict(paved, pavement=True))
        with self.assertRaisesRegex(ValueError, 'Autofill preset'):
            validate_autofill(paved)

    def test_packaged_gravel_edition_preserves_preview_drafts(self):
        import application
        import greece_fill_jobs
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        import project
        import workflow
        from ecosystem import collection

        with TemporaryDirectory() as temp, patch.object(application, 'APP', Path(temp)):
            self.addCleanup(application.forest_pavement_available.cache_clear)
            application.forest_pavement_available.cache_clear()
            self.assertTrue(automation.dispatch('api.describe')['forest_pavement_available'])
            manifest = Path(temp) / 'PACKAGE-MANIFEST.json'
            manifest.write_text(json.dumps(dict(forest_pavement_available=False)))
            application.forest_pavement_available.cache_clear()
            api = automation.dispatch('api.describe')
            self.assertFalse(api['forest_pavement_available'])
            self.assertNotIn('pavement', str(api['methods']).lower())
            self.assertEqual(collection('forest_gravel', {})['assets'], [])
            project.validate_pavement({'far_away': {'preset': 'forest_360'}})
            route = 'lidar-1234567890ab'
            draft = dict(pavement=True, stage=route, far_away={'preset': 'forest_360'}, road_texture_width_m=0)
            with self.assertRaisesRegex(ValueError, 'compatible preview'):
                project.validate_pavement(draft)
            self.assertTrue(draft['pavement'])
            with self.assertRaisesRegex(ValueError, 'compatible preview'):
                collection('forest_pavement', {})
            with patch.object(project, 'track', return_value=SimpleNamespace(info={}, revision='r')):
                with self.assertRaisesRegex(ValueError, 'compatible preview'):
                    greece_fill_jobs.start(route, 'r', forest=True, pavement=True)
            self.assertTrue(workflow.requires_rebuild(dict(stage=route, writers={'forest_pavement': 19})))
            self.assertIn('forest_pavement', automation.METHODS['asset.ecosystem'])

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
