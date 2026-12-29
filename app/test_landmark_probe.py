"""The portable survey probe must agree with an actual clean-painting proposal."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import numpy as np

import landmark_assets as assets
import landmark_probe as probe
import landmarks
from test_landmarks import original, shape, survey


def measurements():
    data = dict(format=probe.FORMAT,build='test',
                boxes={path:[v.tolist() for v in shape(path)]
                       for path in assets.available(False)|assets.available(True)})
    data['sha256'] = probe.fingerprint(data)
    return json.loads(json.dumps(data,allow_nan=False))


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.track = survey(length=770)
        self.profile = measurements()
        self.addCleanup(assets._native_radius.cache_clear)
        assets._native_radius.cache_clear()

    def test_matching_proposals_all_styles(self):
        params = dict(mode='varied',seed=18)
        track = self.track
        raw = deepcopy(track.road)
        library = {p:dict(available=True) for p in self.profile['boxes']}
        original_hash = probe.fingerprint(raw)
        for style in probe.STYLES:
            with self.subTest(style=style):
                forest = style in ('forest','pavement')
                with patch.object(assets,'_native_bounds',side_effect=AssertionError('game read')):
                    study = probe.Study(raw,self.profile,style)
                    proposal = study.proposal(params)
                    study.proposal(dict(params,seed=91))
                    self.assertEqual(study.proposal(params),proposal)
                with patch('project.catalog',return_value=library),patch.object(assets,'_native_bounds',side_effect=shape):
                    filled = landmarks.enrich(track,original(forest),params,forest=forest,
                                              pavement=style=='pavement',imperial=style=='imperial')
                sites = [p for p in filled['placements'] if assets.generated(p)]
                self.assertTrue(sites)
                report = filled['stats']['landmarks']
                for name in ('settings','families','candidates','attempts','added','placement_digest'):
                    self.assertEqual(report[name],proposal[name])
                self.assertEqual(proposal['placement_digest'],landmarks.placement_digest(sites))
                self.assertEqual(proposal['survey'],original_hash)
                self.assertEqual(proposal['profile'],self.profile['sha256'])
                self.assertNotIn('cleared',proposal['sites'][0])
                self.assertNotIn('placements',proposal)
                json.dumps(proposal,allow_nan=False)
        self.assertEqual(probe.fingerprint(raw),original_hash)

    def test_cached_radii_and_measurements_are_scoped_to_one_task(self):
        second = deepcopy(self.profile)
        path = assets.STORE
        large = np.array(second['boxes'][path])*2.
        first = probe.validate(self.profile)
        with patch.object(assets,'_native_bounds',side_effect=lambda p:np.array(first[p])*3.):
            native = assets.radius(path)
            with assets.measured(first):
                with ThreadPoolExecutor(max_workers=1) as pool:
                    self.assertEqual(pool.submit(assets.radius,path).result(),native)
                self.assertAlmostEqual(assets.radius(path)*3,native)
                with self.assertRaises(KeyError):
                    with assets.measured({path:large}):
                        self.assertAlmostEqual(assets.radius(path)*1.5,native)
                        assets.bounds(assets.LAMP)
                self.assertAlmostEqual(assets.radius(path)*3,native)
            self.assertEqual(assets.radius(path),native)

    def test_profile_integrity_missing_mesh_and_bad_road(self):
        track = self.track.road
        profile = self.profile
        self.assertTrue(probe.validate(profile))
        del profile['boxes'][assets.PANEL]
        with self.assertRaisesRegex(ValueError,'changed'):
            probe.validate(profile)
        def sign():
            profile['sha256'] = probe.fingerprint({k:v for k,v in profile.items() if k!='sha256'})
        sign()
        res = probe.Study(track,profile,'desert').proposal(dict(families=['solar']))
        self.assertEqual(res['unavailable'],['solar'])
        self.assertEqual(res['placement_digest'],landmarks.placement_digest([]))
        self.assertFalse(res['sites'])
        for style,verge in [('other',5.),('forest',True),('pavement',.1),('desert',-1)]:
            with self.assertRaises(ValueError):
                probe.Study(track,profile,style,verge=verge)
        for road in [None,{},dict(track,station=[0]),dict(track,widths=None),dict(track,terrain={}),
                     dict(track,driving_mesh={'vertices':[[0,0,0]],'triangles':[[0,-1,9]]})]:
            with self.assertRaises(ValueError):
                probe.Study(road,profile,'desert')
        for bad in [[],[[1.,1.,1.],[0.,0.,0.]],[[0.,0.,0.],[1.,1.,900.]]]:
            profile['boxes'][assets.PANEL] = bad
            sign()
            with self.assertRaises(ValueError):
                probe.validate(profile)
        for invalid in [None,{'boxes':{}},dict(profile,extra=[]),dict(profile,format='wrong')]:
            with self.assertRaises(ValueError):
                probe.validate(invalid)


if __name__=='__main__':
    unittest.main()
