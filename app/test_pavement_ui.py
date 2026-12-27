"""Surface selection and prefill clearance, without an installed game."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

import automation
import collaboration
import greece_fill_jobs as jobs
import project
from stage_dressing import defaults
from tape_planner import clear_for_tape, rail_overlap


def painting():
    return dict(format='elatia-painter/1', stage='lidar-0123456789ab', revision='a'*64,
                far_away={'preset': 'forest_360'}, road_texture_width_m=0,
                added=[], removed=[], pavement=True)


class PavedDraftTests(TestCase):
    def test_pavement_stays_with_a_full_forest_track(self):
        doc = painting()
        track = SimpleNamespace(key=doc['stage'], revision=doc['revision'], info={}, instances={})
        with patch('project.track', return_value=track):
            self.assertIs(project.validate(doc), track)
            for bad in (dict(pavement=False), dict(pavement=1), dict(pavement=None),
                        dict(far_away=None), dict(far_away={'preset':'elatia_360'}),
                        dict(road_texture_width_m=.1), dict(road_texture_width_m=False)):
                with self.assertRaises(ValueError):
                    project.validate(dict(doc, **bad))
            track.info['test_window'] = dict(from_m=1., to_m=10.)
            with self.assertRaisesRegex(ValueError, 'full route'):
                project.validate(doc)

    def test_saved_draft_reopens_with_surface_and_settings(self):
        from contextlib import nullcontext
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import drafts

        doc = dict(painting(),stage_dressing=defaults())
        key = doc['stage']
        track = SimpleNamespace(key=key,revision=doc['revision'],info={'supports_dressing':True},instances={})
        with TemporaryDirectory() as tmp, patch('drafts.DATA', Path(tmp)), \
             patch.dict(project.STAGES,{key:('Paved test',)}), patch('project.track',return_value=track), \
             patch('drafts.locked',return_value=nullcontext(Path(tmp)/'painting.json')), \
             patch('drafts.current',return_value=doc):
            saved = drafts.create(doc,drafts.fingerprint(doc),'Forest')
            opened = automation.dispatch('draft.get',dict(stage=key,id=saved['draft']['id']))
            self.assertEqual(opened['project'],doc)
            self.assertEqual(opened['revision'],saved['revision'])

    def test_collaboration_preserves_the_target_surface(self):
        paved = painting()
        gravel = painting()
        del gravel['pavement']
        for a, b in ((paved, gravel), (gravel, paved)):
            merged = collaboration.merge(gravel, a, b)
            self.assertEqual(merged['project'], a)
            self.assertEqual(merged['summary']['kept_settings'], ['pavement'])
        with self.assertRaises(ValueError):
            collaboration.merge(gravel, paved, dict(paved, stage='ajo'))

    def test_patch_sets_and_removes_the_surface_without_mutating_hand_placements(self):
        doc = painting()
        del doc['pavement']
        doc.update(far_away={'preset':'imperial_360'}, road_texture_width_m=5.5, added=[dict(id='hand')])
        request = dict(stage=doc['stage'], expected_revision=1)
        with patch('automation.get',return_value=dict(project=doc, revision=1)), patch('automation.save') as save:
            automation.dispatch('project.patch',dict(request,pavement=True))
            self.assertEqual(save.call_args.args,(dict(painting(),added=[dict(id='hand')]),1))
            automation.dispatch('project.patch',dict(request,pavement=False))
            self.assertNotIn('pavement',doc)
            self.assertEqual(doc['road_texture_width_m'],1.2)
            with self.assertRaises(ValueError):
                automation.dispatch('project.patch',dict(request,pavement=1))

    def test_jobs_reject_bad_road_and_tape_options(self):
        doc = painting()
        track = SimpleNamespace(revision=doc['revision'],info={})
        with patch('project.track',return_value=track):
            for params in (dict(pavement=True),dict(forest=True,pavement=1),
                           dict(forest=True,pavement=True,stage_dressing={'tape':1})):
                with self.assertRaises(ValueError):
                    automation.dispatch('greece_fill.start',dict(stage=doc['stage'],revision=doc['revision'],**params))

    def test_job_reports_only_returned_placements(self):
        generated = [dict(asset='tree'),dict(asset='shrub')]
        with patch('forest_fill.generate',return_value=dict(placements=generated,stats=dict(placed=2))), \
             patch('greece_fill_jobs.paved_clearance',return_value=(generated[1:],dict(cleared_for_tape=1))) as clear:
            job = dict(abandoned=False)
            jobs._generate('route',job,False,[],True,True,defaults())
            clear.assert_called_once_with('route',generated,defaults())
            self.assertEqual((job['total'],job['placements']),(1,generated[1:]))
            self.assertEqual(job['summary'],dict(placed=1,asset_counts={'shrub':1},cleared_for_tape=1))

    def test_clearance_skips_deselected_tape(self):
        rows = [dict(x=1,y=0)]
        with patch('new_stage_cook.paved_track',create=True,return_value='copy'), \
             patch('forest_rails.plan',return_value=dict(reservations=[],boxes=[])), \
             patch('tape_planner.clear_for_tape') as clear:
            for options in (None,dict(defaults(),tape=False)):
                self.assertEqual(jobs.paved_clearance('route',rows,options)[0],rows)
            clear.assert_not_called()

    def test_crowd_ribbon_footprints_exclude_only_small_generated_ground_debris(self):
        from dressing_layout import _crowd_tape
        from forest_fill import MARK, LITTER_MAX_SCALE
        branch = dict(id=MARK+'litter0-5', x=1., y=2., scale=LITTER_MAX_SCALE,
                      asset='/Game/Props/Nature/DeadBranchesqjuwd/SM_DeadBranchesqjuwd01')
        stone = dict(branch, x=3., asset='/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_001')
        rail = np.array([[6., 2., .9]])
        props, feet = _crowd_tape([branch, stone, dict(stone,id='manual',x=4.),
            dict(branch,x=5.,scale=LITTER_MAX_SCALE+.01)],rail)
        np.testing.assert_allclose(feet,[[1.,2.,.46],[3.,2.,.12]])
        np.testing.assert_allclose(props[:,0],[4.,5.,6.])
        np.testing.assert_allclose(props[-1],rail[0])
        self.assertTrue((props[:2,2] >= 1.).all())
        for pack in ('004', '006'):
            pebble = dict(stone, asset=stone['asset'][:-3]+pack)
            props, feet = _crowd_tape([pebble, dict(pebble, id='manual', x=4.)], rail)
            np.testing.assert_allclose(feet, [[3., 2., .12]])
            np.testing.assert_allclose(props[:, 0], [4., 6.])

    def test_paved_tape_stays_near_lane_height(self):
        from dressing_cells import _tape_footing
        self.assertTrue(_tape_footing([.03,.07,.01,.07,0.],True))
        self.assertTrue(_tape_footing([-.7,-.5,-.4,.15,.8],True))
        self.assertFalse(_tape_footing([.1,.5,.81,.3,0.],True))
        for paved in (True,False):
            self.assertFalse(_tape_footing([-.71,.01,.1,.1,.1],paved))
        self.assertTrue(_tape_footing([.1,.5,.81,.3,0.],False))

    def test_tape_reservations_use_the_whole_chain_and_only_the_same_side(self):
        rails = [[-1,52.,83.],[1,130.,153.]]
        self.assertTrue(rail_overlap(rails,-1,30.,49.))
        self.assertTrue(rail_overlap(rails,-1,86.,108.))
        self.assertFalse(rail_overlap(rails,-1,86.1,108.))
        self.assertFalse(rail_overlap(rails,1,50.,71.))
        self.assertTrue(rail_overlap(rails,1,119.,130.))

    def test_rail_tripods_and_sightlines_use_fitted_height(self):
        from forest_rails import ASSET
        from replay_cameras import _SightLines, _eye_heights

        track = SimpleNamespace(ground=SimpleNamespace(surfaces=np.empty((0,3,3))),
            road={'driving_mesh':dict(vertices=[[0.,0.,0.],[4.,0.,0.],[0.,2.,0.]],triangles=[[0,1,2]])})
        boxes = [[2.,1.,.37,0.,0.,0.,4.,.28,.74]]
        rail = dict(id='course-guardrail-0',asset=ASSET,x=0.,y=1.,scale=1.)
        user = dict(rail,id='hand',y=3.)
        scene = _SightLines(track,[rail,user],boxes)
        self.assertLess(scene.rails.query([2.,1.])[0],.2)
        targets = np.array([[2.,0.,.8]])
        edges, props = scene.nearby(targets)
        self.assertEqual(list(props[:,1]),[3.])
        height = _eye_heights(np.array([2.,4.]),targets,edges)[0]
        self.assertTrue(1.5 < height < 2.)
        self.assertEqual(len(_SightLines(track,[rail,user]).props),2)

    def test_tape_gaps_preserve_grass_and_opposite_bank(self):
        stations = np.arange(250.)
        track = SimpleNamespace(points=np.column_stack((stations,np.zeros((250,2)))),
                                station=stations,width=np.full(250,5.))
        obstacle = dict(x=100.,y=3.82,scale=1.,asset='/Game/Props/Nature/SM_Log')
        rows = [obstacle,dict(obstacle,y=-3.82),dict(obstacle,x=101.,asset='/Game/Foliage/GroundCover/SM_Grass')]
        def fit(start,finish,turn,density,groups,reserve,profile):
            reserve(100.,1,5.)
        with patch('new_stage_cook.world_road',return_value=({'contour_long_start':True},None)), \
             patch('tape_planner.bank_profile'),patch('tape_planner.plan_tape',side_effect=fit):
            self.assertEqual(clear_for_tape(track,rows,'auto',[]),rows[1:])
            self.assertEqual(clear_for_tape(track,rows,'auto',[[1,84.,91.]]),rows)
