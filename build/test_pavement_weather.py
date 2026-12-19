"""Synthetic coverage for the Gates Pass rain experiment and stock parameter reader."""

from collections import defaultdict
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

import PavementRain as rain
from PavementWeather import override

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app/engine/remixer"))


def strip():
    y, x = np.mgrid[0:33, 0:21]
    x = (x - 10) * 0.35
    y = y * 0.25 + 12
    v = np.zeros(
        x.shape,
        dtype=[
            ("position", "f8", 3),
            ("normal", "f8", 3),
            ("tangent", "f8", 3),
            ("uv", "f8", 8),
            ("color", "u4"),
        ],
    )
    v["position"] = np.stack([x, y, 0.02 * y + 0.005 * x * x], axis=2) * 100
    v["normal"][:, :, 0] = -0.01 * x
    v["normal"][:, :, 2] = 1
    v["tangent"][:, :, 0] = 1
    v["tangent"][:, :, 2] = 0.01 * x
    v["uv"][:, :, 0] = (4 - x) / 32
    v["uv"][:, :, 1] = y / 32
    v["uv"][:, :, 5] = x * y
    v["color"] = 0xFFFFFFFF
    a = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    faces = np.vstack([a[:, None] + [0, 1, 21], a[:, None] + [1, 22, 21]])
    return v, x, y[:, 0], faces


class WeatherTests(unittest.TestCase):
    def test_false_override_and_inheritance_are_distinct(self):
        key = struct.pack("<HIIBi", 0x700, 42, 0, 2, -1)

        def record(value, enabled):
            header = bytes.fromhex("000901") if value else bytes.fromhex("800901")
            return header + key + bytes([enabled]) + bytes(16)

        self.assertIs(override(record(False, True), 42), False)
        self.assertIs(override(record(True, True), 42), True)
        self.assertIsNone(override(record(True, False), 42))
        self.assertIsNone(override(record(True, True), 43))

    def test_spill_follows_lowest_outlet(self):
        z = np.ones((7, 7))
        z[2:5, 2:5] = 0
        z[3, :2] = 0.03
        np.testing.assert_allclose(rain.spill_depth(z)[2:5, 2:5], 0.03)
        z[3, :2] = 0
        self.assertFalse(rain.spill_depth(z).any())
        with self.assertRaises(ValueError):
            rain.spill_depth([[np.nan, 0], [1, 1]])

    def test_weather_parameters(self):
        settings = np.array([row[1:] for row in rain.LEVELS])
        np.testing.assert_allclose(settings[[0, -1]], [[0.72, 1.12, 0.94], [0.12, 2, 1.30]])
        self.assertEqual(len(set(row[0] for row in rain.LEVELS)), 25)
        self.assertLess(np.max(abs(np.diff(settings, axis=0))), 0.037)

    def test_unused_sheet_stays_intact(self):
        rows, x, s, tri = strip()
        v = rows.ravel()
        vertices, bands = rain.refine(v, tri, np.zeros(len(tri), int), [])
        self.assertIs(vertices, v)
        np.testing.assert_array_equal(bands[0][0], tri)
        self.assertFalse(any(len(faces) for faces, _ in bands[1:]))

    def test_pothole_preserves_surface_mapping_and_joins(self):
        rows, x, s, tri = strip()
        sites = rain.sites(rows, s, x, [0], [(16, 0.85, 0.03, 0.68)])
        self.assertEqual([len(sheet) for sheet in sites], [1, 0, 0, 0, 0, 0])
        v = rows.ravel()
        before = v.copy()
        out, bands = rain.refine(v, tri, np.zeros(len(tri), int), sites[0])
        np.testing.assert_array_equal(v, before)
        np.testing.assert_array_equal(out[: len(v)], before)
        self.assertTrue(np.all(out["color"] == 0xFFFFFFFF))
        area = np.zeros(len(tri))
        edges = defaultdict(list)
        for level, (faces, parent) in enumerate(bands):
            self.assertGreater(len(faces), 0)
            src = tri[parent]
            fraction, weights = rain.coverage(out["position"][faces], v["position"][src])
            np.add.at(area, parent, fraction)
            for field in ("normal", "tangent", "uv"):
                mapped = np.einsum("ijk,ikl->ijl", weights, v[field][src])
                np.testing.assert_allclose(out[field][faces], mapped, atol=1e-9)
            for a, b, c in faces:
                for edge in ((a, b), (b, c), (c, a)):
                    edges[tuple(sorted(edge))].append(level)
        np.testing.assert_allclose(area, 1, atol=1e-9, rtol=0)
        self.assertEqual(sum(len(e) == 1 for e in edges.values()), 2 * (32 + 20))
        for levels in edges.values():
            self.assertLessEqual(len(levels), 2)
            self.assertLessEqual(max(levels) - min(levels), 1)
        for column in (1, 19):
            for i in range(32):
                k = i * 21 + column
                self.assertEqual(edges[k, k + 21], [0, 0])


if __name__ == "__main__":
    unittest.main()
