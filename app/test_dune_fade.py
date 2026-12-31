"""Boundary and cache checks without a game or a downloaded survey."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import dune_fade as fade


def plant(i, x, y):
    return dict(id=f'greece-soft-fill-{i}', x=x, y=y, asset='grass', scale=1.)


class FadeTests(unittest.TestCase):
    def setUp(self):
        self.rim = np.array([[0., 0., 0.], [150., 0., 0.], [150., 50., 1.], [0., 50., 1.]])
        self.edges = np.array([[0, 1], [1, 2], [2, 3], [3, 0]])

    def test_mountain_stands_cover_both_slopes_and_taper(self):
        from scipy.spatial import cKDTree
        points = np.column_stack((np.arange(501), np.zeros(501)))
        track = SimpleNamespace(points=points, index=cKDTree(points))
        rows = fade.mountain_rows(track)
        self.assertEqual(rows, fade.mountain_rows(track))
        self.assertEqual(len(rows), len({row['id'] for row in rows}))
        xy = np.array([(row['x'], row['y']) for row in rows])
        distance = track.index.query(xy)[0]
        self.assertTrue(np.all((distance >= 20.) & (distance < 450.)))
        self.assertGreater(xy[:, 1].max(), 350.)
        self.assertLess(xy[:, 1].min(), -350.)
        self.assertLess(np.sum(distance >= 400.), np.sum((distance >= 300.) & (distance < 350.)))
        pines = [i for i, row in enumerate(rows) if 'AleppoPine' in row['asset']]
        self.assertTrue(0 < len(pines) < .1*len(rows))
        self.assertGreater(distance[pines].min(), 65.)

    def test_taper_on_long_segments_is_local_and_stable(self):
        rows = [plant(i, 20+i/100, 1+i%8) for i in range(10000)]
        frozen = [r.copy() for r in rows]
        plants = fade.candidates(rows, self.rim, self.edges)
        self.assertEqual(rows, frozen)
        self.assertEqual(plants, fade.candidates(rows[::-1], self.rim, self.edges)[::-1])
        self.assertEqual(len(plants), len({p['id'] for p in plants}))
        distances = np.array([-p['y'] for p in plants])
        self.assertTrue(np.all((distances > 0) & (distances < 54)))
        counts = np.histogram(distances, np.arange(0, 55, 9))[0]
        self.assertGreater(counts[0], 5000)
        self.assertTrue(np.all(np.diff(counts) < 0), counts)
        self.assertEqual(fade.candidates([dict(rows[0], id='paint-1'), plant(1, 50., 20.)],
                                         self.rim, self.edges), [])

    def test_workspace_layout_follows_survey_and_fill_not_manual_details(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        import hashlib
        track = SimpleNamespace(key='lidar-0123456789ab', hash='survey')
        source = [plant(1, 2., 3.)]
        band = [dict(source[0], id='dune-edge-1', y=-3.)]
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            self.assertIsNone(fade.workspace_band(root, track, source))
            folder = root/'foliage-layouts'/track.key
            folder.mkdir(parents=True)
            raw = json.dumps(band).encode()
            spec = dict(survey=track.hash, source=fade.source_signature(source),
                        count=1, sha256=hashlib.sha256(raw).hexdigest())
            (folder/'profile.json').write_text(json.dumps(spec))
            (folder/'edge.json').write_bytes(raw)
            manual = dict(source[0], id='paint-1')
            self.assertEqual(fade.workspace_band(root, track, source+[manual]), band)
            self.assertIsNone(fade.workspace_band(root, track, [plant(1, 4., 3.)]))
            track.hash = 'different'
            self.assertIsNone(fade.workspace_band(root, track, source))
            track.hash = 'survey'
            (folder/'edge.json').write_bytes(b'[]')
            with self.assertRaisesRegex(ValueError, 'foliage layout changed'):
                fade.workspace_band(root, track, source)

    def test_hairpin_stops_at_nearest_bank(self):
        rim = np.vstack([self.rim, self.rim-[0., 60., 0.]])
        plants = fade.candidates([plant(i, 70., 2.) for i in range(100)],
                                  rim, np.vstack([self.edges,self.edges+4]))
        self.assertTrue(plants)
        self.assertTrue(all(-5.0001 <= p['y'] < 0 for p in plants))

    def test_actual_slope_and_inner_ground_exclusion(self):
        from project import Ground
        faces = np.array([[0, 1, 2], [0, 2, 3]])
        road = dict(centre=self.rim[:2], station=[0.,150.],
                    terrain={'verge':dict(vertices=self.rim,triangles=faces)})
        t = SimpleNamespace(ground=Ground(road), road=road)
        v = np.array([[0., 1., 0.], [150., 1., 0.], [150., -4., 0.],
                      [0., -4., 0.], [0., -8., 4.], [150., -8., 4.]])
        f = np.vstack([faces,[[3,2,4],[2,4,5]]])
        rows = [plant(i, 55., y) for i,y in enumerate([.5,-2.,-7.,-15.])]
        _, kept, rejected = fade.fit_band(t,v,f,self.rim,self.edges,rows)
        self.assertEqual(kept,[rows[1]])
        self.assertEqual(rejected,1)
        self.assertEqual(list(road['terrain']),['verge'])

    def test_cache_invalidates_if_fill_changes_or_disappears(self):
        p=plant(1,2.,3.)
        old=dict(far_away=dict(preset='imperial_360'),added=[p])
        current=dict(old,added=[p,dict(id='manual')])
        report=dict(fade_version=fade.VERSION)
        self.assertTrue(fade.reusable(old,current,report))
        self.assertFalse(fade.reusable(old,current,{}))
        self.assertFalse(fade.reusable(old,dict(old,added=[]),report))
        self.assertFalse(fade.reusable(old,dict(old,added=[dict(p,x=1.)]),report))

    def test_panel_and_build_share_one_verified_download(self):
        import hashlib
        import io
        import imperial_dunes as dunes
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock
        raw = b'survey fixture'
        fetch = Mock(side_effect=lambda *a, **kw: io.BytesIO(raw))
        with TemporaryDirectory() as folder, patch('urllib.request.urlopen', fetch):
            target = Path(folder)/'survey.tif'
            target.write_bytes(b'corrupt')
            with patch.multiple(dunes, cache=lambda: target, SIZE=len(raw),
                                SHA=hashlib.sha256(raw).hexdigest()), ThreadPoolExecutor(2) as pool:
                results = list(pool.map(dunes.prepare, [None, None]))
                self.assertEqual(sum(r['downloaded'] for r in results), 1)
                self.assertEqual(target.read_bytes(), raw)
                fetch.assert_called_once()
                target.unlink()
                fetch.side_effect = OSError('offline')
                with self.assertRaisesRegex(ValueError, 'Preview or build again'):
                    dunes.ensure_survey()
                self.assertFalse(target.exists())

    def test_stock_only_driver_never_fetches_a_missing_or_changed_crop(self):
        import imperial_dunes
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root, patch.dict(os.environ, CONTOUR_DATA=root,
                                                      CONTOUR_SETUP_STOCK_ONLY='1'), patch(
                'urllib.request.urlopen') as fetch:
            with self.assertRaises(FileNotFoundError):
                imperial_dunes.ensure_survey()
            (Path(root)/'imperial.f32').write_bytes(b'damaged')
            with self.assertRaisesRegex(ValueError, 'Incorrect Imperial elevation'):
                imperial_dunes.ensure_survey()
            fetch.assert_not_called()

    def test_survey_repair_on_demand(self):
        import imperial_dunes
        with patch.object(imperial_dunes,'survey',side_effect=[ValueError(),42,42]), patch.object(
                imperial_dunes,'prepare') as prepare:
            self.assertEqual(imperial_dunes.ensure_survey(),42)
            self.assertEqual(imperial_dunes.ensure_survey(),42)
            prepare.assert_called_once_with()
