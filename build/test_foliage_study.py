"""Validation of the minimal input for a disconnected foliage study."""

from copy import deepcopy
import unittest

from FoliageStudy import measured_inputs, signatures


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.names = ['grass', 'a/Trees/oak', 'a/Trees/pine']
        self.data = dict(build='1', profile='hash', tree_radii_m={'2': 3.5}, missing_indices=[1])

    def load(self, **changes):
        return measured_inputs({**self.data, **changes}, self.names, '1', 'hash')

    def test_missing_tree_and_supplied_radius(self):
        assets, radii = self.load()
        self.assertEqual(assets, {'grass', 'a/Trees/pine'})
        self.assertEqual(radii, {'a/Trees/pine': 3.5})

    def test_rejects_stale_or_invalid_measurements(self):
        for data in [dict(build='2'), dict(profile='old'), dict(missing_indices=[-1]),
                     dict(missing_indices=[1, 1]), dict(missing_indices=[True]),
                     dict(missing_indices=[]), dict(tree_radii_m={'1': 8, '2': 3.5}),
                     dict(tree_radii_m={'2': float('nan')}), dict(tree_radii_m={'2': 0})]:
            with self.subTest(changes=data), self.assertRaises(ValueError):
                self.load(**data)

    def test_output_order_and_precision(self):
        first = dict(id='a', asset='test', x=1, y=2, angle=3, scale=1, radius=1)
        rows = [first, dict(first, id='b')]
        a = signatures(rows)
        self.assertNotEqual(a['rounded_sha256'], signatures(rows[::-1])['rounded_sha256'])
        shifted = deepcopy(rows)
        shifted[0]['x'] += .000001
        b = signatures(shifted)
        self.assertNotEqual(a['exact_sha256'], b['exact_sha256'])
        self.assertEqual(a['rounded_sha256'], b['rounded_sha256'])


if __name__ == '__main__':
    unittest.main()
