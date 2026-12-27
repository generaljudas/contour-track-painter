"""Synthetic terrain checks for the 360 degree paved forest canopy."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

import dune_fade
import forest_fill
from project import Ground


def strip(width):
    edge = np.array([[0.,0.,0.],[150.,0.,0.],[150.,width,0.],[0.,width,0.]])
    faces = np.array([[0,1,2],[0,2,3]])
    centre = np.column_stack((np.arange(151.),np.zeros((151,2))))
    road = dict(centre=centre,station=centre[:,0],
                terrain={'survey-verge':dict(vertices=edge, triangles=faces)})
    track = SimpleNamespace(points=centre,index=cKDTree(centre[:,:2]),ground=Ground(road),road=road)
    vertices = edge + [0.,width,0.]
    indices = np.array([[0,1],[1,2],[2,3],[3,0]])
    return track, (vertices, faces, edge, indices)


class PavedWoodlandTests(TestCase):
    def test_measured_apron_starts_where_editable_canopy_ends(self):
        track, mesh = strip(70.)
        rows = [dict(x=50.,y=y,id=str(i)) for i,y in enumerate((8.,21.9,22.,40.,69.,75.,145.))]
        extended, kept, cliffs = dune_fade.fit_band(track,*mesh,rows,fill_apron=True)
        self.assertEqual(kept,rows[2:-1])
        self.assertEqual(cliffs,0)
        self.assertEqual(list(track.road['terrain']),['survey-verge'])
        self.assertIsNot(extended.ground,track.ground)
        # The gravel and dune recipes remain exterior-only.
        self.assertEqual(dune_fade.fit_band(track,*mesh,rows)[1],[rows[5]])

    def test_wide_gravel_reuses_original_recipe_and_keeps_every_exterior_row(self):
        track, mesh = strip(70.)
        self.assertTrue(dune_fade.wide_survey(track))
        rows = [dict(x=50.,y=y,id=str(i)) for i,y in enumerate((14.,26.,47.,69.,71.,90.))]
        manual = dict(id='hand',x=50.,y=69.)
        observed = []
        def capture(t,terrain,band,progress,*,width,fill_apron):
            self.assertEqual(width,forest_fill.REACH)
            observed.extend(dune_fade.fit_band(t,*terrain,band,width=width,fill_apron=fill_apron)[1])
            return [],None,0
        with patch('forest_fill.outer_rows',return_value=rows) as original, \
             patch('dune_fade.fit_scene',side_effect=capture):
            dune_fade.encode(track,mesh,[manual],None,0,lambda msg: None,forest=True)
            original.assert_called_once_with(track)
        self.assertEqual(observed,rows[1:3]+rows[4:])
        # The original exterior rows keep their transforms, including the
        # one beside the hand-painted prop on the other side of the rim.
        self.assertEqual(dune_fade.fit_band(track,*mesh,rows)[1],rows[4:])

    def test_narrow_gravel_uses_unchanged_exterior_only_fit(self):
        for width in (9.,16.,22.):
            track, mesh = strip(width)
            for name in ('survey-verge','left-verge'):
                track.road['terrain']={name:next(iter(track.road['terrain'].values()))}
                self.assertFalse(dune_fade.wide_survey(track))
                rows = [dict(x=50.,y=width+1.,id='forest-edge-0-0')]
                with patch('forest_fill.outer_rows',return_value=rows), \
                     patch('dune_fade.fit_scene',return_value=([],None,0)) as fit:
                    dune_fade.encode(track,mesh,[],None,0,lambda msg: None,forest=True)
                    self.assertIs(fit.call_args.args[2],rows)
                    self.assertEqual(fit.call_args.kwargs,dict(width=forest_fill.REACH,fill_apron=False))

    def test_narrow_survey_keeps_the_outer_fringe_and_rejects_cliffs(self):
        track, mesh = strip(9.)
        rows = [dict(x=50.,y=y,id=str(i)) for i,y in enumerate((5.,10.,15.))]
        self.assertEqual(dune_fade.fit_band(track,*mesh,rows,fill_apron=True)[1],rows[1:])
        mesh[0][2:,2]=10.
        _, kept, cliffs = dune_fade.fit_band(track,*mesh,rows,fill_apron=True)
        self.assertEqual(kept,[])
        self.assertEqual(cliffs,2)
        with patch('forest_fill.palette',return_value=forest_fill.TREES+forest_fill.COVER), \
             patch('forest_fill.outer_rows',return_value=rows):
            band = dune_fade.paved_woodland(track,[],mesh[2])
            self.assertEqual(band[-3:],rows)

    def test_manual_edits_only_remove_local_conflicts(self):
        track, mesh = strip(70.)
        with patch('forest_fill.palette',return_value=forest_fill.TREES+forest_fill.COVER):
            outer_edge = mesh[2][2:]
            band = dune_fade.paved_woodland(track,[],outer_edge)
            edit = dict(id='manual',x=band[12]['x'],y=band[12]['y'])
            modified = dune_fade.paved_woodland(track,[edit],outer_edge)
            self.assertEqual(modified,[p for p in band if np.hypot(p['x']-edit['x'],p['y']-edit['y'])>=5.])
        self.assertEqual(len(band),len({p['id'] for p in band}))
        xy = np.asarray([(p['x'],p['y']) for p in band])
        d = track.index.query(xy)[0]
        self.assertGreaterEqual(d.min(),22.)
        self.assertLess(d.max(),dune_fade.WOODLAND_REACH)
        self.assertGreater(np.sum((d >= 30.) & (d <= 60.)),250)
        self.assertGreater(np.sum(d>450.),250)
        self.assertEqual(len({p['asset'] for p,r in zip(band,d) if r>345.}),1)

    def test_apron_groves_vary_spacing_and_age_without_moving_the_skyline(self):
        track, mesh = strip(70.)
        rim = mesh[2][2:]
        band = dune_fade.paved_woodland(track, [], rim)
        near = [p for p in band if p['id'].startswith('forest-edge-paved-0-')]
        xy = np.array([(p['x'], p['y']) for p in near])
        distance = track.index.query(xy)[0]
        self.assertTrue(np.all((distance >= 22.) & (distance < 65.)))
        spacing = cKDTree(xy).query(xy, k=2)[0][:, 1]
        self.assertTrue(5. < np.median(spacing) < 7.5)
        self.assertGreater(np.ptp(np.percentile(spacing, [5, 95])), 4.)
        self.assertGreater(np.ptp(np.percentile([p['scale'] for p in near], [5, 95])), 1.)
        with patch('munster_canopy.apron_groves', return_value=([], [], [])):
            self.assertEqual(band[len(near):], dune_fade.paved_woodland(track, [], rim))

    def test_pavement_cannot_be_mixed_with_other_surrounds(self):
        from dune_fade import encode
        for surface, forest in (('asphalt',False),('fine_gravel',True)):
            track = SimpleNamespace(road=dict(surface=surface))
            with self.assertRaisesRegex(ValueError,'forest asphalt'):
                encode(track,None,[],None,0,lambda msg: None,forest=forest,pavement=True)
