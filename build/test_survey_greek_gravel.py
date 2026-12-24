"""Synthetic checks for read-only gravel measurements."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import SurveyGreekGravel as survey


class SurveyTests(unittest.TestCase):
    def test_lane_pack_and_whole_repeats(self):
        uv = np.array([[0, 0, .25, .5], [.5, 3, 2.5, 2], [1, 7, .75, -4],
                       [.5, 3, .5, 1.5], [.6, 0, .6, .5]])
        self.assertEqual(survey.fit_counts(uv), dict(lateral=4, along=4, paired=3))

    def test_metric_repeat_ignores_skew_and_degenerate_uv(self):
        points = np.array([[0., 0., 0.], [450., 105., 0.], [0., 360., 0.]])
        uv = np.array([[0., 0.], [1., 0.], [0., 1.]])
        faces = np.array([[0, 1, 2], [1, 0, 2], [0, 0, 0]])
        np.testing.assert_allclose(survey.local_periods(points, uv, faces), [3.6]*5)
        self.assertIsNone(survey.local_periods(points, uv, faces[-1:]))

    def test_road_assets_and_terrain_sections_remain_distinct(self):
        self.assertEqual(survey.section_role('/Game/MI_LoutrakiGravel1'), 'lane')
        self.assertEqual(survey.section_role('/Game/MI_ElatiaAsphaltRoadside1011'), 'other')
        self.assertEqual(survey.section_role('/Game/MI_ElatiaGravelRoadside1030'), 'shoulder')
        self.assertEqual(survey.section_role('/Game/MI_ElatiaTerrainMatBlend1030'), 'ground')
        self.assertIsNone(survey.SPLIT.fullmatch(
            '/Game/Environments/GreeceS3Elatia/GeneratedSplits/SM_GreeceS4LoutrakiTrack0906_Road_0'))


if __name__ == '__main__':
    unittest.main()
