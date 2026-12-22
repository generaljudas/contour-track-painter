"""The outer band preserves the creator's editable rows and keeps a stable seed."""
import unittest
import numpy as np

from DuneFoliageStudy import select


class FadeTest(unittest.TestCase):
    def test_taper(self):
        rows = [dict(id=str(i), asset='grass', x=i, y=1.) for i in range(3000)]
        distance = np.repeat([0., 27., 54.], 1000)
        result = select(rows, distance)
        self.assertEqual(result, select(rows, distance))
        self.assertEqual(len([p for p in result if p['x'] < 1000]), 1000)
        self.assertTrue(1450 <= len(result) <= 1550)
        self.assertTrue(all(p['x'] < 2000 for p in result))
        for p in result:
            self.assertEqual(p, dict(rows[p['x']], id='dune-edge-' + str(p['x'])))
        self.assertEqual(rows[0]['id'], '0')

    def test_empty_and_mismatched(self):
        self.assertEqual(select([], []), [])
        with self.assertRaises(ValueError):
            select([], [1.])


if __name__ == '__main__':
    unittest.main()
