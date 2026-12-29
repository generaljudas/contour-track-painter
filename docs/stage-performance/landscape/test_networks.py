"""Synthetic geometry regressions for the overhead line study. No local build required."""

import struct
import unittest
from types import SimpleNamespace

import numpy as np
from measure import landmarks
from network_probe import frame, world_frame
from networks import Support, Wire, analyse, sag


def origin(x=0.0, y=0.0, z=0.0, yaw=0.0, scale=(1.0, 1.0, 1.0)):
    return frame(np.array([x, y, z]), [0.0, yaw, 0.0], np.array(scale))


ROAD = np.array([[300.0, -50.0, 0.0], [300.0, 0.0, 0.0], [300.0, 50.0, 0.0]])


def endpoint(x, y=0.0, z=600.0):
    socket = origin(x, y, z)
    return Support("Pylon", socket.position, {"tip": socket})


def strand(y=0.0, offset=0.0):
    path = np.array([[0.0, 0.0, 0.0], [300.0, y / 2, -50.0], [600.0, y, 0.0]])
    return Wire((0, 0), "tip", origin(z=offset), path, 1.5)


class CableStudy(unittest.TestCase):
    def test_parent(self):
        parent = SimpleNamespace(
            rule=SimpleNamespace(L=5),
            present=[5, 6],
            loc=np.array([500.0, 200.0, 50.0]),
            rot=[0, 90, 0],
            scale=None,
        )
        child = SimpleNamespace(
            rule=SimpleNamespace(L=163),
            present=[159, 163],
            loc=np.array([20.0, 1.0, -2.0]),
            rot=None,
            scale=None,
            block_start=6,
            hdr_end=2,
        )
        package = SimpleNamespace(d=b"xx" + struct.pack("<i", 8))
        resolved = world_frame(package, {7: parent}, child)
        np.testing.assert_allclose(resolved.position, [499, 220, 48])
        child.present = [158, 163]
        np.testing.assert_array_equal(world_frame(package, {}, child).position, child.loc)
        child.present = [159, 160, 163]
        with self.assertRaisesRegex(ValueError, "attachment"):
            world_frame(package, {7: parent}, child)

    def test_mirror(self):
        support = origin(50, 100, 0, yaw=90, scale=(1, -1, 1))
        socket = origin(15, 3, 2, yaw=20)
        local = np.array([0.0, 32.0, 7.0])
        np.testing.assert_allclose(support.compose(socket).apply(local), support.apply(socket.apply(local)))
        with self.assertRaisesRegex(ValueError, "mirror"):
            origin(scale=(2, -1, 1)).compose(socket)

    def test_nearest_is_not_always_connected(self):
        supports = {(0, 0): endpoint(0.0), (0, 1): endpoint(600.0), (0, 2): endpoint(250.0, 10.0)}
        row = analyse("test", supports, [strand()] * 3, ROAD)
        self.assertEqual((row["matched"], row["pairs"], row["triple"]), (3, 1, 1))
        self.assertEqual((row["nearest_tested"], row["nearest_unconfirmed"]), (2, 2))
        self.assertEqual((row["spans"], row["crossings"], row["lowest_gap_m"]), (1, 1, 5.5))
        self.assertEqual((row["length_m_50"], row["sag_m_50"]), (6.0, 0.5))

    def test_multiple_candidates_and_missing(self):
        supports = {(0, 0): endpoint(0.0), (0, 1): endpoint(600.0), (1, 2): endpoint(600.0)}
        row = analyse("test", supports, [strand(), strand(y=0.2)], ROAD)
        self.assertEqual((row["ambiguous"], row["missing"], row["pairs"]), (1, 1, 0))
        self.assertEqual(row["sag_pct_50"], "")

    def test_offset_and_cross_cell(self):
        supports = {(0, 0): endpoint(0.0), (1, 1): endpoint(600.0, z=620.0)}
        row = analyse("test", supports, [strand(offset=20.0)], ROAD)
        self.assertEqual((row["start_offset"], row["matched"], row["other_cell"]), (1, 1, 1))
        self.assertEqual(row["lowest_gap_m"], 5.7)

    def test_slope(self):
        slope = np.array([[0.0, 0.0, -50.0], [100.0, 0.0, -10.0], [300.0, 0.0, 160.0]])
        self.assertAlmostEqual(sag(slope), 30.0)
        self.assertAlmostEqual(sag(slope[::-1]), 30.0)

    def test_stale_positions(self):
        with self.assertRaisesRegex(ValueError, "world-space"):
            landmarks({"roots": []}, {})


if __name__ == "__main__":
    unittest.main()
