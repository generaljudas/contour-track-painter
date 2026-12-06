"""Regressions for omitted original scenery and expensive foliage fallback."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import build_modes
from scenery_audit import verify_coverage


class SceneryPolicyTests(unittest.TestCase):
    def test_default_build_converts_originals_without_a_painted_boxthorn(self):
        grass = '/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01'
        document = dict(stage='ajo', added=[dict(asset=grass)])
        with patch('project.catalog', return_value={grass:dict(group='Grass')}), patch('native_cook.build') as build:
            build_modes.build(document, None, None)
        self.assertTrue(build.call_args.kwargs['include_baseline'])
        self.assertTrue(build.call_args.kwargs['compact_cells'])
        self.assertIn(grass, build.call_args.kwargs['experimental_extra_meshes'])

    def test_unsupported_foliage_cannot_silently_be_baked(self):
        asset = '/Game/Foliage/UnimplementedGrass'
        with patch('project.catalog', return_value={asset:dict(group='Grass')}), patch('native_cook.build') as build:
            with self.assertRaisesRegex(ValueError, 'native rendering support'):
                build_modes.build(dict(stage='ajo', added=[dict(asset=asset)]), None, None)
        build.assert_not_called()

    def test_original_coverage_rejects_omissions_and_duplicates(self):
        track = SimpleNamespace(instances=dict(a={}, b={}, c={}))
        snapshot = dict(removed=['b'])
        audit = dict(records=[dict(placement_ids=['a', 'c'])],
                     baseline_native_instances=2,baseline_baked_instances_remaining=0,
                     baseline_checks=[dict(path='cell', removed_placements=3, remaining_baseline_material_sections=0)],
                     scenery_coverage=dict(original_scenery_cells_checked=1,
                                           unaccounted_procedural_cells=0,excluded_host_cells_reactivated=0))
        with patch('project.validate',return_value=track):
            verify_coverage(audit,snapshot)
            for bad_ids in (['a'], ['a','c','c'], ['a','b','c']):
                bad = copy.deepcopy(audit)
                bad['records'][0]['placement_ids'] = bad_ids
                with self.assertRaises(ValueError):
                    verify_coverage(bad,snapshot)
            bad = copy.deepcopy(audit)
            bad['baseline_checks'][0]['remaining_baseline_material_sections'] = 1
            with self.assertRaises(ValueError):
                verify_coverage(bad,snapshot)


if __name__ == '__main__':
    unittest.main()
