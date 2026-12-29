"""Synthetic static mesh sections and nested box/sphere records."""
import struct
import unittest

import numpy as np
from mesh_bounds import inspect

TABLE = 164
POSITION = TABLE + 136
POINTS = np.array([[-1., -1., -1.], [1., 1., 1.], [1., -1., .5]])
BOX = (0., 0., 0., 2., 1., 1., 2.2)


def record(values=BOX, extended=False):
    data = bytearray(POSITION + 100)
    data[TABLE:TABLE+6] = b'\x05\x08' + struct.pack('<I', 1)
    data[TABLE-38:TABLE-24] = b'\x05\x00' + struct.pack('<3I', 1, 1, 0)
    data[TABLE-4:TABLE] = struct.pack('<I', 2)
    trailer = struct.pack('<2I', 1, 0) if extended else bytes(4)
    payload = struct.pack('<7d', *values)
    data[TABLE-96-len(trailer):TABLE-38] = b'\x00\x07' + payload + trailer
    return data, payload


class Envelopes(unittest.TestCase):
    def test_exact_bytes_and_padded_mesh(self):
        for extended in (False, True):
            data, payload = record(extended=extended)
            shape = inspect(data, POSITION, POINTS, fields=(26, 28) if extended else (26,))
            self.assertEqual(shape.payload, payload)
            self.assertEqual(shape.source, 'mesh')
            np.testing.assert_array_equal(shape.corners.max(axis=0), [2., 1., 1.])
            np.testing.assert_array_equal(shape.corners.min(axis=0), [-2., -1., -1.])

    def test_tiny_roundoff_keeps_visible_hull(self):
        data, payload = record((0., 0., 0., .9999, 1., 1., 1.732))
        shape = inspect(data, POSITION, POINTS)
        self.assertEqual(shape.payload, payload)
        np.testing.assert_array_equal(shape.corners.max(axis=0), [1., 1., 1.])
        np.testing.assert_array_equal(shape.corners.min(axis=0), [-1., -1., -1.])

    def fallback(self, data, reason):
        shape = inspect(data, POSITION, POINTS)
        self.assertIsNone(shape.payload)
        self.assertEqual(shape.source, 'template-' + reason)
        np.testing.assert_array_equal(shape.corners.max(axis=0), [1., 1., 1.])
        np.testing.assert_array_equal(shape.corners.min(axis=0), [-1., -1., -1.])

    def test_mesh_sockets_are_checked_against_the_package(self):
        data, payload = record()
        data[TABLE-8:TABLE-4] = struct.pack('<3I', 2, 4, 3)
        for refs in (set(), {3}, {3, 5}, {3, 4, 5}):
            self.assertIsNone(inspect(data, POSITION+8, POINTS, refs).payload)
        self.assertEqual(inspect(data, POSITION+8, POINTS, {3, 4}).payload, payload)
        data[TABLE:TABLE+4] = struct.pack('<I', 4)
        self.assertIsNone(inspect(data, POSITION+8, POINTS, {3, 4}).payload)

    def test_only_checked_imports_can_follow_the_box(self):
        data, payload = record()
        data[TABLE-42:TABLE-42] = struct.pack('<BIii', 1, 2, -4, -5)
        args = data, POSITION + 13, POINTS
        fields = (26, 31, 32)
        self.assertEqual(inspect(*args, fields=fields, materials={-4, -5}).payload, payload)
        self.assertIsNone(inspect(*args, fields=fields, materials={-4}).payload)
        self.assertIsNone(inspect(*args, fields=(26, 27, 31, 32), materials={-4, -5}).payload)
        self.assertIsNone(inspect(*args).payload)
        data[TABLE-41] = 3
        self.assertIsNone(inspect(*args, fields=fields, materials={-4, -5}).payload)

    def test_unknown_and_ambiguous_layouts(self):
        for at in (TABLE, TABLE+2, TABLE-38, TABLE-26, TABLE-100, TABLE-39):
            data, _ = record()
            data[at] ^= 1
            self.fallback(data, 'layout')
        data, _ = record(extended=True)
        self.fallback(data, 'layout')
        data, _ = record()
        data[TABLE-40:TABLE-34] = b'\x05\x08' + struct.pack('<I', 2)
        self.fallback(data, 'layout')
        self.fallback(data[:25], 'layout')

    def test_reject_nonfinite_and_impossible_envelopes(self):
        for field, value in ((0, np.nan), (5, np.inf), (3, -2), (6, 0), (6, 1.9), (6, 3.)):
            values = list(BOX)
            values[field] = value
            data, _ = record(values)
            self.fallback(data, 'shape')
        for values in ((0., 0., 0., 1., 1., 1., 1.5), (0., .1, 0., 2., 1., 1., 2.2)):
            data, _ = record(values)
            self.fallback(data, 'coverage')


if __name__ == '__main__':
    unittest.main()
