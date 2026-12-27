"""Verify the authored road adapter using the browser geometry and real meshes."""
import hashlib
import json
import unittest
from unittest.mock import patch

import numpy as np

import project
from automation import dispatch
from free_draw import evaluate, prepare, geometry_folder


class FreeDrawImportTests(unittest.TestCase):
    def example(self):
        import subprocess
        return subprocess.check_output(
            ['node', '-e', "process.stdout.write(JSON.stringify(require('./geometry.js').example()))"],
            cwd=geometry_folder(), text=True)

    def test_native_road_preserves_authored_banking_and_distance(self):
        sketch = self.example()
        _, raw, original = evaluate(sketch)
        result = prepare(sketch, 'Hairpin', 'lidar-123456789abc')
        sample, road, source = (result[k] for k in ('sample', 'road', 'source_metadata'))
        a, b = source['authored_start_index'], source['authored_end_index']
        self.assertEqual(source['kind'], 'contour-sketch/1')
        self.assertEqual(source['sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(sample['sketch'], json.loads(sketch))
        centre = np.asarray(original['center'])
        s = np.asarray(road['station'])
        self.assertAlmostEqual(s[a], 40)
        self.assertAlmostEqual(s[-1]-s[b], 25)
        np.testing.assert_allclose(np.diff(s[a:b+1]), np.linalg.norm(np.diff(centre, axis=0), axis=1), atol=1e-8)
        wheels = np.asarray(road['driving_mesh']['vertices']).reshape(-1, 7, 3)[a:b+1]
        np.testing.assert_allclose(wheels[:, 4, 2]-wheels[:, 2, 2], np.asarray(original['camber'])*.017, atol=2e-6)
        self.assertNotIn('terrain_grid', source)

    def test_generated_stage_survives_native_mesh_preparation(self):
        import subprocess
        script = """
const g=require('./geometry.js'), generate=require('./stage.js');
let seed=137;
const random=()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296);
process.stdout.write(JSON.stringify(generate(g,4200,'wild','rolling',5.5,random).road.doc));
"""
        sketch = subprocess.check_output(['node', '-e', script], cwd=geometry_folder(), text=True)
        result = prepare(sketch, 'Blind run', 'lidar-123456789abc')
        self.assertEqual(result['road']['authored_runout_m'], 120)
        self.assertEqual(result['sample']['sketch'], json.loads(sketch))
        self.assertGreater(np.ptp(np.asarray(result['road']['centre'])[:, 2]), 5)

    def test_create_assigns_independent_keys(self):
        sketch = self.example()
        with patch('imported_track._store', side_effect=lambda key, name, mode, result: key):
            first = dispatch('stage.create_sketch', dict(name='Hairpin', sketch=sketch))
            second = dispatch('stage.create_sketch', dict(name='Hairpin', sketch=sketch))
        self.assertRegex(first, r'^lidar-[0-9a-f]{12}$')
        self.assertNotEqual(first, second)

    def test_reopen_original_profiles_and_legacy_sketch(self):
        import tempfile
        from pathlib import Path
        text = self.example()
        sketch = json.loads(text)
        key = 'lidar-123456789abc'
        with tempfile.TemporaryDirectory() as tmp, patch('imported_track.root', return_value=Path(tmp)):
            folder = Path(tmp)/key
            folder.mkdir()
            source = dict(kind=sketch['format'], sha256=hashlib.sha256(text.encode()).hexdigest())
            (folder/'stage.json').write_text(json.dumps(dict(key=key, source=source)))
            (folder/'sample.json').write_text(json.dumps(dict(sketch=sketch)))
            self.assertEqual(dispatch('stage.get_sketch', dict(stage=key)), sketch)
            (folder/'sample.json').write_text('{}')
            with self.assertRaises(ValueError):
                dispatch('stage.get_sketch', dict(stage=key))
            (folder/'Contour-sketch.json').write_bytes(text.encode())
            self.assertEqual(dispatch('stage.get_sketch', dict(stage=key)), sketch)
            (folder/'Contour-sketch.json').write_bytes(text.encode()+b' ')
            for other in [key, '../'+key, 'hafren', None]:
                with self.assertRaises(ValueError):
                    dispatch('stage.get_sketch', dict(stage=other))

    def test_invalid_sketch_fails_before_storage(self):
        with patch('imported_track._store') as store:
            for sketch in ['{}', 'not json', 'x'*2_000_001,
                           json.dumps(dict(format='contour-sketch/1'))]:
                with self.subTest(sketch=sketch[:25]), self.assertRaises(ValueError):
                    dispatch('stage.create_sketch', dict(name='Broken', sketch=sketch))
            store.assert_not_called()

    def test_long_stage_runout_keeps_finish_and_native_perimeter(self):
        doc = json.loads(self.example())
        doc['path'] = [[0, 0], [3000, 0]]
        doc['elevation'] = [[0, 0], [1, 0]]
        road = prepare(json.dumps(doc), 'Long straight', 'lidar-123456789abc')['road']
        self.assertEqual(road['authored_runout_m'], 120)
        self.assertAlmostEqual(road['station'][-1], 3160)
        from lidar_native import fit_world
        fitted, _, _ = fit_world(road, [])
        self.assertEqual(fitted['finish_runout_m'], 120)
        self.assertTrue(fitted['reset_loops_cm'])


if __name__ == '__main__':
    unittest.main()
