"""Check Elatia streaming boundaries and shadow policies without game data."""
import unittest

import project  # configure the portable engine
from desert_cells import HISM, MAX_COMPONENTS, batches, _bounds, _grid


def cluster(x, *, reach=2200., mesh='shrub', **kw):
    return dict(component=HISM, mesh=mesh, bounds_cm=[
        [x-reach, 17000., -250.], [x+reach, 18000., 300.]], **kw)


class CellTests(unittest.TestCase):
    def test_policy_and_species_are_not_combined(self):
        pair = [cluster(13000), cluster(16000)]
        records = [pair[0], cluster(15000, mesh='tree'), cluster(13100, distant_tree=True),
                   cluster(15500, stream_with_route=True, hillside_shadow=True),
                   cluster(14500, road_stones=True), cluster(16000, material_override='dry'), cluster(12000, stream_with_route=True),
                   cluster(35000), cluster(-1), dict(component='StaticMeshComponent'), pair[1]]
        self.assertEqual(list(batches(records)), [pair])

    def test_no_overflow_or_change_in_grid_for_combined_bounds(self):
        records = [cluster(3500.*i/MAX_COMPONENTS-5000.) for i in range(MAX_COMPONENTS+3)]
        groups = list(batches(records))
        self.assertEqual([len(g) for g in groups], [MAX_COMPONENTS, 3])
        self.assertEqual([r for g in groups for r in g], records)
        for g in groups:
            self.assertEqual(_grid(_bounds(g)), (-1, 0))

    def test_route_residency_does_not_enlarge_streaming_buckets(self):
        rows = [cluster(600., reach=24500), cluster(25000., reach=24500)]
        self.assertEqual(list(batches(rows)), [])
        pinned = [dict(row, stream_with_route=True) for row in rows]
        self.assertEqual(list(batches(pinned)), [pinned])
        self.assertEqual(list(batches([rows[0], pinned[1]])), [])

    def test_combined_centre_cannot_move_to_adjacent_grid(self):
        # Narrow bounds and wide bounds have their centres on opposite
        # sides of the bucket, but their union remains in that same bucket.
        records = [cluster(500., reach=70., stream_with_route=True),
                   cluster(34300., reach=19000., stream_with_route=True)]
        self.assertEqual(_grid(_bounds(records)), (0, 0))
        self.assertEqual(list(batches(records)), [records])
        records.append(cluster(35001., stream_with_route=True))
        self.assertEqual(list(batches(records)), [records[:2]])
