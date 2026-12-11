import struct
import unittest

from native_foliage import GRASS_MATERIALS, _material_component_payload
from stagegen.build.writers import _hdr_for
from stagegen.extract.unversioned import Reader


class GrassMaterialTests(unittest.TestCase):
    def test_override_preserves_original_component_data(self):
        fields=[2,3,4,9,10,15,26,29,30,31,36,161,174,191,220,231]
        zeros=[216]
        mesh,material=-37,-201
        before=_hdr_for(fields,zeros)+b'prefix-data'+struct.pack('<i',mesh)+b'instance-and-component-data'
        after=_material_component_payload(before,mesh,material)
        reader=Reader(after);present,new_zeros=reader.header_full()
        self.assertEqual(present,sorted(fields+[74]))
        self.assertEqual(new_zeros,zeros)
        self.assertEqual(after[reader.p:],b'prefix-data'+struct.pack('<iii',mesh,1,material)+b'instance-and-component-data')

    def test_unknown_component_or_ambiguous_mesh_is_rejected(self):
        fields=[2,3,4,9,10,15,26,29,30,31,36,161,174,191,220,231]
        with self.assertRaises(ValueError):
            _material_component_payload(_hdr_for([36])+struct.pack('<i',-37),-37,-201)
        with self.assertRaises(ValueError):
            _material_component_payload(_hdr_for(fields,[216])+struct.pack('<ii',-37,-37),-37,-201)

    def test_only_the_seven_observed_meshes_receive_overrides(self):
        self.assertEqual({name.rsplit('/',1)[-1] for name in GRASS_MATERIALS}, {
            'SM_WildGrass01','SM_WildGrass01Wide','SM_WildGrassElatia01Wide',
            'SM_WildGrassMonteCarlo01Wide','SM_GrassClump_01','SM_FieldGrass_01','SM_Ribwort_01'})
        self.assertNotIn('/Game/Foliage/GroundCover/WildGrass/SM_WildGrass05',GRASS_MATERIALS)


if __name__ == '__main__':
    unittest.main()
