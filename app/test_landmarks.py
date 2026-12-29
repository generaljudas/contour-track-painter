"""Offline landmark tests. Synthetic shelves, mock dimensions and no game access."""
from contextlib import ExitStack
from copy import deepcopy
import json
import math
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

import numpy as np

import project
import automation
import greece_fill_jobs as jobs
import landmark_assets as a
import landmark_layout as layout
import landmarks as lm
from landmark_sites import Survey, Site, road_index, route_key
from test_replay_cameras import route


def shape(path):
    shapes = {a.PANEL:(3.89,5.),a.RESIDENCE:(28.42,38.96),a.HOUSE:(13.,14.8),
              a.SHED:(4.86,7.85),a.CABIN:(4.,7.53),a.HUT:(3.72,6.),a.LAMP:(.7,.7),
              a.FARM:(6.38,5.),a.APIARY:(4.8,6.4),a.STORE:(2.4,4.2),a.BARN:(3.1,5.8),
              a.OUTBUILDING:(5.2,6.1),a.STUMP:(.37,.3),
              a.WIDE:(3.81,3.88),a.WIDE_GRASS:(3.81,3.88),a.WILD:(.88,1.),
              a.CLUMP:(.49,.75),a.STRAW:(.71,.71),a.FIELD_GRASS:(.173,.087),
              a.BALE:(1.6,1.3),a.HAY:(1.5,1.8),'tree':(5.8,5.2)}
    if path in a.LOGS:
        return np.array([-.04,-.3,-.2]),np.array([4.62 if path in a.LOGS[:3] else 2.2,.24,.29])
    x,y = shapes[path]
    return np.array([-x/2,-y/2,-.2]),np.array([x/2,y/2,1.])


def survey(length=1320,verge=82.,bank=.004):
    t = route(length,bank=bank,verge=verge)
    t.key='lidar-111111111111'
    t.info={}
    t.metadata={}
    t.revision='r'
    return t


def original(forest=False):
    prefix='welsh-forest-v2-bank0-' if forest else 'greece-soft-fill-v2-s-'
    return dict(placements=[dict(id=prefix+str(i),**layout.placement(a.WILD,(45+i,10.),.2)) for i in range(5)],
                stats=dict(placed=5))


def finish(job):
    limit = time.monotonic()+15.
    while job['status']=='running' and time.monotonic()<limit:
        time.sleep(.01)
        job = jobs.status(job['id'])
    if job['status']!='ready':
        raise AssertionError(job['message'])
    return job


class Landscape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.route = survey()

    def setUp(self):
        self.catalog = {p:dict(group='Props',available=True,name=p) for p in a.HARD|a.COVER|{'tree'}}
        self.catalog['ground'] = dict(group='Terrain',available=True)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(a,'bounds',side_effect=shape))
        stack.enter_context(patch.object(project,'catalog',return_value=self.catalog))
        stack.enter_context(patch.object(project,'track',return_value=self.route))
        stack.enter_context(patch.object(jobs,'_job',None))
        a._native_radius.cache_clear()
        self.addCleanup(a._native_radius.cache_clear)

    def test_only_selected_families_and_valid_settings(self):
        self.assertIsNone(lm.options(None,False))
        for bad in (False,[],dict(mode='all'),dict(seed=-1),dict(seed=True),dict(seed=2**32),
                    dict(families=['field','field']),dict(families=[]),dict(families=['timber']),
                    dict(families=['solar'],mode='fields'),dict(extra=1)):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                lm.options(bad,False)
        for manual in ([{}],None,[dict(asset='x',x=float('nan'),y=0,scale=1,radius=1)]):
            with self.assertRaises(ValueError):
                lm.manual_inputs(manual)
        result=original()
        self.assertIs(lm.enrich(self.route,result,None),result)
        with self.assertRaisesRegex(ValueError,'fresh matching'):
            lm.enrich(self.route,result,{},forest=True)
        with self.assertRaises(ValueError):
            lm.enrich(self.route,result,{},verge=13.)

    def test_route_hash_is_geometric_and_profiles_are_repeatable(self):
        t=self.route
        clone=SimpleNamespace(points=t.points+[1000.,-410.,22.],width=t.width,key='another')
        self.assertEqual(route_key(t,10),route_key(clone,10))
        clone.points[28,2]+=.02
        self.assertNotEqual(route_key(t,10),route_key(clone,10))
        self.assertNotEqual(route_key(t,10),route_key(t,11))
        old=original()
        request=dict(mode='varied',families=['field','farm'],seed=10)
        before=deepcopy(old)
        result=lm.enrich(t,old,request)
        self.assertEqual(old,before)
        self.assertEqual(result,lm.enrich(t,old,request))
        self.assertNotEqual(result,lm.enrich(t,old,dict(request,seed=11)))
        json.dumps(result,allow_nan=False)
        rows=result['placements']
        report=result['stats']['landmarks']
        self.assertEqual(result['stats']['placed'],len(rows))
        self.assertEqual(len(rows),len(old['placements'])+report['added']-report['cleared'])
        self.assertEqual(len(set(p['id'] for p in rows)),len(rows))
        self.assertTrue(all(len(p['id'])<=100 for p in rows))
        self.assertGreater(len(report['sites']),0)
        for row in rows:
            self.assertTrue(row['id'].startswith('greece-soft-fill-v2-s-'))
        with self.assertRaisesRegex(ValueError,'fresh matching'):
            lm.enrich(t,result,request)

    def test_footprint_support_and_clearance_include_other_arms_and_edge(self):
        track=self.route
        road=SimpleNamespace(points=np.array([[0,0,0],[300,0,0],[300,21,0],[5,21,0]]),width=np.array([6]*4))
        index,pad=road_index(road)
        for q in ([155,22],[155,0],[299,12]):
            self.assertLess(index.query(q)[0]-pad,0.)
        centre=np.array([512.,28.])
        manual=lm.manual_inputs([dict(asset=a.LOGS[0],x=525.,y=28.,scale=2.5,radius=1.),
                                 dict(asset='ground',x=380.,y=15.,scale=1,radius=18.)])
        discs=a.manual_discs(manual,self.catalog)
        self.assertGreater(discs[0,2],11.)
        self.assertEqual(discs[1,2],18.)
        clear=Survey(track,np.empty((0,3)),9,5.5)
        reserved=Survey(track,discs,9,5.5)
        # Large off-centre objects must protect far corners, even if a pivot alone would fit.
        self.assertIsNotNone(clear.support(a.HOUSE,centre,.1))
        self.assertIsNone(reserved.support(a.HOUSE,centre,.1))
        self.assertIsNone(clear.support(a.HOUSE,np.array([500.,79.]),0.))
        self.assertIsNone(clear.support(a.PANEL,np.array([512.,9.]),0.))
        self.assertIsNone(clear.support(a.SHED,np.array([48.,16.]),0.))
        self.assertIsNone(clear.support(a.SHED,np.array([1150.,16.]),0.))
        self.assertTrue(np.array_equal([s.key for s in clear.sites()],[s.key for s in reserved.sites()]))
        with self.assertRaises(ValueError):
            a.manual_discs([dict(asset='missing')],self.catalog)

    def test_broad_sites_ground_all_corners_and_are_geometrically_distinct(self):
        t=self.route
        sc=Survey(t,np.empty((0,3)),3,5.5)
        for forest in (False,True):
            for kind in lm.TYPES[forest]:
                with self.subTest(forest=forest,kind=kind):
                    site=Site(np.array([520.,36.]),520.,1,-math.pi/2,36.,.004,74.,17)
                    g=layout.compose(sc,site,kind,a.available(forest),forest)
                    self.assertIsNotNone(g)
                    self.assertTrue(g.plants or g.pieces)
                    if kind in ('field','hay'):
                        self.assertGreater(g.area,390.)
                        self.assertGreater(len(g.plants),35)
                        xy=np.asarray([(r['x'],r['y']) for r in g.plants])
                        radius=[a.radius(r['asset'])*r['scale'] for r in g.plants]
                        self.assertTrue(sc.clear(xy,np.asarray(radius)).all())
                        self.assertTrue((g.distance(xy)>radius).all())
                        if kind=='field':
                            self.assertTrue({r['asset'] for r in g.plants} & {a.WIDE,a.WIDE_GRASS})
                    for i,b in enumerate(g.boxes):
                        self.assertFalse(any(b.intersects(k,0.) for k in g.boxes[i+1:]))
                    if kind=='solar':
                        self.assertGreaterEqual(len(g.pieces),3)
                        self.assertEqual(len({p['angle'] for p in g.pieces}),1)
                        local=np.array([[r['x'],r['y']] for r in g.pieces])@g.boxes[0].axes.T
                        self.assertLess(np.ptp(local[:,0]),1e-6)
                        spacing=np.diff(np.sort(local[:,1]))
                        self.assertTrue(np.all((spacing>5.01)&(spacing<5.1)))
                    if kind=='timber':
                        self.assertGreaterEqual(sum(p['asset'] in a.LOGS for p in g.pieces),2)
                    if kind=='hay':
                        self.assertTrue(g.pieces)
                        for i,b in enumerate(g.boxes):
                            self.assertTrue(all(np.linalg.norm(b.centre-k.centre)>19.9 for k in g.boxes[i+1:]))


    def test_cliffs_narrow_banks_and_unavailable_assets_have_no_side_effects(self):
        result=original()
        for t in (survey(length=420,verge=9.),survey(length=580,bank=.55)):
            planted=lm.enrich(t,result,dict(mode='varied',seed=7))
            self.assertIs(planted['placements'],result['placements'])
            self.assertFalse(planted['stats']['landmarks']['sites'])
        self.catalog[a.PANEL]['available']=False
        planted=lm.enrich(self.route,result,dict(families=['solar']))
        self.assertEqual(planted['stats']['landmarks']['unavailable'],['solar'])
        self.assertEqual(planted['placements'],result['placements'])
        self.assertEqual(result,original())

    def test_body_bounds_clear_generated_growth_previews_and_outer_trees(self):
        from replay_cameras import _obstacles
        from stage_dressing import obstacles
        p=dict(id='welsh-forest-v2-site1-q00000000-house-0000000000000123-0',
               **layout.placement(a.HOUSE,(200.,25.),0.))
        box=layout.Box.of(p)
        plants=[dict(id='welsh-forest-v2-0-'+str(i),**layout.placement('tree',(x,25.),0.))
                for i,x in enumerate((200.,207.,300.))]
        self.assertEqual(lm.clear_apron([p],plants),plants[-1:])
        self.assertIs(lm.clear_apron([],plants),plants)
        self.assertIs(lm.clear_apron([dict(p,id='manual')],plants),plants)
        self.assertEqual(lm.clear_apron([p],[]),[])
        cam=np.asarray(list(_obstacles([p])))
        crowd=obstacles([p],[])
        self.assertGreater(len(cam),12)
        self.assertTrue(np.allclose(crowd[:,2],cam[:,2]+.5))
        for sign in ((1,1),(-1,-1),(-1,1),(1,-1)):
            q=box.centre+box.half*np.array(sign)
            self.assertTrue(np.any(np.linalg.norm(cam[:,:2]-q,axis=1)<=cam[:,2]))
        # A saved group's representative is in the painted list itself.
        self.assertTrue(a.generated(p))
        self.assertFalse(a.generated(dict(p,id='manual-site1-anything')))

    def test_imperial_preview_does_not_change_cached_scenery(self):
        import driver_preview
        t = survey(length=500)
        t.info['new_stage'] = True
        t.instances = {}
        q = dict(key=[t.key],revision=[t.revision])
        prop = dict(id='greece-soft-fill-v2-i-site1-v00000002-farm-0000000000000123-0',
                    **layout.placement(a.STORE,(100.,20.),0.))
        rows = [dict(placement=dict(id='dune-'+str(x),**layout.placement('tree',(x,20.),0.)),
                     position=[x,20.,0.]) for x in (100,185)]
        before = deepcopy(rows)
        def request(body,query=q,method='POST'):
            return driver_preview.request(method,'habitat',query,body,lambda key:t)
        with patch.object(driver_preview,'habitat_preview',return_value=rows),patch.object(project,'track',return_value=t):
            self.assertEqual(request([prop]),rows[1:])
            self.assertEqual(request([dict(prop,x=185.)]),rows[:1])
            self.assertIs(request(None,method='GET'),rows)
            self.assertEqual(before,rows)
            for bad in (None,prop,[None],[dict(prop,id=None)],[dict(prop,asset=[])],
                        [dict(prop,id='manual-site1-2')],[dict(prop,asset=a.STRAW)],[dict(prop,x=1e8)]):
                with self.assertRaises(ValueError):
                    request(bad)
            with self.assertRaisesRegex(ValueError,'refresh the survey'):
                request([prop],dict(q,revision=['expired']))

    def test_tagged_logs_follow_the_support_plane_only_in_their_generated_pose(self):
        t=self.route
        paint=dict(id='welsh-forest-v2-site1-q00000000-timber-0000000000000123-0',
                   **layout.placement(a.LOGS[0],(350.,18.),.2))
        with patch('hafren_dressing.poses',return_value={}):
            normal,placed=project._locate_placements(t,[dict(paint,id='manual'),paint])
        self.assertGreater(placed[3]-normal[3],.17)
        self.assertEqual(normal[4][2],[0,0,1])
        self.assertGreater(abs(placed[4][2][1]),.002)
        self.assertTrue(np.allclose(np.asarray(placed[4])@np.asarray(placed[4]).T,np.eye(3)))

    def test_pin_a_site_preserves_every_piece_and_rejects_incompatible_requests(self):
        t=self.route
        options=dict(mode='varied',seed=45,families=['field','farm'])
        with patch('greece_soft_fill.generate',return_value=original()) as generate:
            start=finish(jobs.start(t.key,t.revision,landmarks=options))
            first=start['summary']['landmarks']['sites']
            self.assertGreater(len(first),1)
            k=first[0]['group']
            def preserved(job):
                return [row for row in jobs.page(job['id'],0)['placements'] if row['id'].startswith(k)]
            rows=preserved(start)
            self.assertTrue(rows)
            for invalid in [['x'],[k,k],[{}],None,k]:
                with self.assertRaises(ValueError):
                    jobs.remix(start['id'],options,invalid)
            for bad in [dict(options,mode='quiet'),dict(options,families=['solar'])]:
                with self.assertRaisesRegex(ValueError,'pinned'):
                    jobs.remix(start['id'],bad,[k])
            next_job=finish(automation.dispatch('greece_fill.remix',dict(
                id=start['id'],landmarks=dict(options,seed=12),keep=[k])))
            self.assertNotIn('_proposals',next_job)
            self.assertEqual(preserved(next_job),rows)
            sites=next_job['summary']['landmarks']['sites']
            self.assertEqual([s for s in sites if s['pinned']],[dict(first[0],pinned=True)])
            self.assertTrue(all(abs(s['station_m']-first[0]['station_m'])>=204.99
                                for s in sites if s['group']!=k))
            self.assertFalse({s['group'] for s in first[1:]} & {s['group'] for s in sites})
            last=finish(jobs.remix(next_job['id'],dict(options,seed=33)))
            self.assertFalse(preserved(last))
            self.assertEqual(generate.call_count,1)
            jobs.close(last['id'])

    def test_recognisable_buildings_cannot_repeat_around_a_hairpin(self):
        def point(x,s):
            return Site(np.array([x,18.]),s,1,-math.pi/2,18.,.004,22.,3)
        group=layout.Group(point(120,120),'farm',pieces=[{'asset':a.BARN},{'asset':a.LOGS[0]}])
        self.assertEqual(lm.models_near([group],point(1850,1850)),{a.BARN})
        self.assertEqual(lm.models_near([group],point(220,7100)),{a.BARN})
        self.assertEqual(lm.models_near([group],point(2200,7100)),set())

    def test_paging_remix_cancel_and_survey_guard(self):
        t=self.route
        params=dict(stage=t.key,revision=t.revision,landmarks=dict(families=['farm'],seed=3),
                    manual_items=[dict(x=60.,y=-10.,asset='tree',scale=1.,radius=1.)])
        for data in (dict(manual=[[2,3]]),dict(road_texture_width_m=20.),dict(landmarks={'families':['timber']}),
                     dict(revision='other'),dict(landmarks=None)):
            with self.assertRaises(ValueError):
                automation.dispatch('greece_fill.start',dict(params,**data))
        base=original()
        with patch('greece_soft_fill.generate',return_value=base) as run,patch.object(jobs,'PAGE_SIZE',2):
            a1=finish(automation.dispatch('greece_fill.start',params))
            json.dumps(a1,allow_nan=False)
            self.assertFalse({'_source','placements'} & a1.keys())
            self.assertEqual(run.call_args.kwargs['manual'].tolist(),[[60.,-10.]])
            first=automation.dispatch('greece_fill.page',dict(id=a1['id'],offset=0))
            self.assertEqual(first['next_offset'],2)
            with self.assertRaises(ValueError):
                jobs.remix(a1['id'],{'seed':False})
            self.assertEqual(jobs.status(a1['id']),a1)
            with patch('project.track',return_value=SimpleNamespace(revision='changed')):
                with self.assertRaisesRegex(ValueError,'REVISION_CONFLICT'):
                    jobs.remix(a1['id'],dict(seed=13))
            a2=finish(automation.dispatch('greece_fill.remix',dict(id=a1['id'],landmarks=dict(seed=82))))
            self.assertNotEqual(a2['id'],a1['id'])
            with self.assertRaises(ValueError):
                jobs.page(a1['id'],0)
            a3=finish(jobs.remix(a2['id'],params['landmarks']))
            self.assertEqual(a1['summary'],a3['summary'])
            self.assertEqual(first,jobs.page(a3['id'],0))
            self.assertEqual(run.call_count,1)
            jobs.close(a1['id'])
            self.assertEqual(jobs.status(a3['id']),a3)
            jobs.close(a3['id'])
            self.assertIsNone(jobs._job)
            self.assertEqual(base,original())

    def test_style_collection_includes_site_pieces_and_rejects_unavailable_entries(self):
        from ecosystem import collection
        self.catalog[a.LAMP]['available']=False
        for forest,style in [(True,'forest_gravel'),(False,'desert_gravel')]:
            selected=set(collection(style,self.catalog)['assets'])
            self.assertLessEqual(a.available(forest)-{a.LAMP},selected)
            self.assertNotIn(a.LAMP,selected)

    def test_modes_preserve_ecosystem_and_existing_id_rules(self):
        for forest,pavement,imperial,prefix in (
            (False,False,False,'greece-soft-fill-v2-s-site1-'),
            (False,False,True,'greece-soft-fill-v2-i-site1-'),
            (True,False,False,'welsh-forest-v2-site1-'),
            (True,True,False,'welsh-forest-v2-munster-site1-')):
            tag=lm.prefix(forest,pavement,imperial,dict(mode='fields',seed=0xffffffff))
            self.assertEqual(tag,prefix+'fffffffff-')
        with self.assertRaises(ValueError):
            lm.enrich(self.route,original(True),{},imperial=True,forest=True)


if __name__=='__main__':
    unittest.main()
