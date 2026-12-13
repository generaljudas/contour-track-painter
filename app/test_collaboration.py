"""Additive blends, portable track identity, idempotence and interrupted recovery."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
import collaboration as c


def doc(*items):
    return dict(format='elatia-painter/1',stage='lidar-0123456789ab',revision='a'*64,
                added=[dict(id=i,asset='tree',x=x,y=1,angle=0,scale=1,radius=2) for i,x in items],removed=[])


class MergeTests(unittest.TestCase):
    def test_browser_number_spelling_does_not_change_shared_identity(self):
        self.assertEqual(c.fingerprint(dict(numbers=[1.0,-0.0,0.125])),c.fingerprint(dict(numbers=[1,0,0.125])))

    def test_independent_layers_combine_and_roundtrip(self):
        base=doc(('original',0));a=doc(('original',0),('tree',1));b=doc(('original',0),('grass',2))
        result=c.merge(base,a,b)
        self.assertEqual({p['id'] for p in result['project']['added']},{'original','tree','grass'})
        self.assertEqual(result['conflicts'],[])
        self.assertEqual(c.merge(base,result['project'],b)['project'],result['project'])

    def test_placement_present_on_one_side_survives_even_with_a_painted_checkpoint(self):
        for base in (doc(), doc(('a',0))):
            for painted in (doc(('a',0)), doc(('a',2))):
                for target, source in ((doc(),painted), (painted,doc())):
                    self.assertEqual(c.merge(base,target,source)['project'], painted)

    def test_thousands_of_differences_produce_one_summary_and_preserve_target_order(self):
        target = doc(*[(str(i),i) for i in reversed(range(5000))], ('match',0))
        source = doc(*[(str(i),i+1) for i in range(5000)], ('match',0), ('new',0))
        result = c.merge(doc(),target,source)
        self.assertEqual(result['conflicts'], [])
        self.assertEqual(result['project']['added'], target['added'] + [source['added'][-1]])
        self.assertEqual(result['summary'], dict(mine=5001,incoming=5002,combined=5002,
                         added=1,matching=1,different=5000,removed=0,kept_settings=[],ignored_removals=0))
        self.assertEqual(c.merge(doc(),source,target)['project'], source)

    def test_target_keeps_settings_and_original_scenery_removals(self):
        base=doc();a=dict(base,road_texture_width_m=2);b=dict(base,road_texture_width_m=4)
        a['removed']=['original-a']
        b['removed']=['original-b']
        result=c.merge(base,a,b)
        self.assertEqual(result['project'],a)
        self.assertEqual(result['summary']['kept_settings'],['road_texture_width_m'])
        self.assertEqual(result['summary']['ignored_removals'],1)
        self.assertEqual(c.merge(base,base,b)['project'], base)

    def test_different_track_or_revision_rejected(self):
        for change in ({'stage':'lidar-abcdef012345'},{'revision':'b'*64}):
            with self.assertRaisesRegex(ValueError,'different tracks'):
                c.merge(doc(),doc(),dict(doc(),**change))

    def test_duplicate_ids_and_nonfinite_data_rejected(self):
        with self.assertRaises(ValueError):c.merge(doc(),doc(),doc(('a',0),('a',1)))
        with self.assertRaises(ValueError):c.merge(doc(),doc(),doc(('a',float('nan'))))

    def test_unknown_settings_rejected(self):
        with self.assertRaises(ValueError):c.merge(doc(),doc(),dict(doc(),execute='anything'))

    def test_empty_works(self):
        self.assertEqual(c.merge(doc(),doc(),doc())['conflicts'],[])

    def test_mutating_result_does_not_mutate_inputs(self):
        a=doc(('a',1));result=c.merge(doc(),a,doc());result['project']['added'][0]['x']=5
        self.assertEqual(a['added'][0]['x'],1)


class PortableTests(unittest.TestCase):
    def test_two_separate_workspaces_merge_reject_wrong_baseline_and_recover(self):
        code=r'''
        import copy,json,os
        from pathlib import Path
        from unittest.mock import patch
        import numpy as np
        from PIL import Image,TiffImagePlugin
        import project,painter,drafts,imported_track,collaboration as c
        from project_store import get,save
        root=Path(os.environ['TEST_HOME']);source=root/'scan.tif'
        y,x=np.mgrid[:150,:450];tags=TiffImagePlugin.ImageFileDirectory_v2()
        tags[33550]=(1.,1.,0.);tags[33922]=(0.,0.,0.,500000.,4000000.,0.)
        tags[34735]=(1,1,0,4,1024,0,1,1,1025,0,1,1,3072,0,1,32612,3076,0,1,9001)
        Image.fromarray((100+x*.01+y*.001).astype('f4')).save(source,tiffinfo=tags)
        low='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'
        grass='/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01'
        def switch(name):
            os.environ['CONTOUR_DATA']=str(root/name);painter.DATA=drafts.DATA=root/name
            imported_track.refresh(project.STAGES);project.track.cache_clear()
        with patch('project.catalog',return_value={low:{},grass:{}}):
            switch('a')
            key=imported_track.create(dict(path=str(source),name='Team track',route_pixels=[[30,70],[380,70]],lidar_confirmed=True,mode='full',survey_scale=1.15))['stage']
            initial=get(key);shared=c.export(initial['project'],'Owner')
            assert shared['base']==initial['project']
            # Emulate the JSON.parse/JSON.stringify boundary used by the UI.
            def browser(value):
                if isinstance(value,float) and value.is_integer():return int(value)
                if isinstance(value,list):return [browser(v) for v in value]
                if isinstance(value,dict):return {k:browser(v) for k,v in value.items()}
                return value
            shared=browser(shared)
            # A coordinator may receive work before ever saving a painting file.
            c.apply(shared,initial['revision'])
            mine=copy.deepcopy(initial['project']);mine['added']=[dict(id='owner-tree',asset=low,x=0,y=10,angle=0,scale=1,radius=2)]
            save(mine,initial['revision'])
            target=c.export(mine,'Shrub artist')
            switch('b');c.open_shared(shared)
            assert project.track(key).metadata['source']['simulation_derivation']['xyz_scale'] == 1.15
            assert c.baseline(key)[0]==shared['baseline']
            snap=get(key);their=copy.deepcopy(snap['project'])
            their['added']=[dict(mine['added'][0],scale=1.5),dict(id='other-grass',asset=grass,x=1,y=10,angle=0,scale=1,radius=2)]
            their['road_texture_width_m']=2
            save(their,snap['revision']);work=c.export(their,'Grass artist')
            assert c.fingerprint(target['base'])==c.fingerprint(work['base'])
            saved_grass=get(key)
            c.open_target(target,saved_grass['revision'])
            assert get(key)['project']==target['project']
            assert any(entry['project']==saved_grass['project'] for entry in
                       (drafts.get(key,row['id']) for row in drafts.listing(key)))
            switch('a');snap=get(key)
            assert c.open_target(target)['existing']
            preview=c.preview(work,snap['project'])
            assert preview['conflicts']==[] and preview['summary']['different']==1 and preview['summary']['added']==1
            assert preview['project']['added']==mine['added']+[their['added'][1]]
            assert preview['summary']['kept_settings']==['road_texture_width_m']
            try:c.apply(work,snap['revision'],{'placement:owner-tree':'incoming'})
            except ValueError as exc:assert 'Omit per-item choices' in str(exc)
            else:raise AssertionError('Legacy choice overrode the target')
            other_base=copy.deepcopy(work);other_base['base']['road_texture_width_m']=2;other_base['id']=c._pack_id(other_base)
            try:c.inspect(other_base)
            except ValueError:pass
            else:raise AssertionError('unrelated sharing checkpoint accepted')
            damaged=copy.deepcopy(work);damaged['track']['road']['widths'][0]+=1
            damaged['baseline']['road_sha256']=c.fingerprint(damaged['track']['road']);damaged['id']=c._pack_id(damaged)
            try:c.inspect(damaged)
            except ValueError:pass
            else:raise AssertionError('different road accepted')
            assert get(key)['project']==snap['project']
            try:c.apply(work,'wrong')
            except ValueError:pass
            else:raise AssertionError('stale revision accepted')
            original=painter.write_atomic
            def interrupted(file,data):
                if file.parent.name=='accepted':raise OSError('simulated interruption')
                return original(file,data)
            with patch('painter.write_atomic',side_effect=interrupted):
                try:c.apply(work,snap['revision'])
                except OSError:pass
                else:raise AssertionError('interruption not exercised')
            recovered=get(key)
            assert recovered['project']==preview['project']
            assert c.preview(work,recovered['project'])['already_imported']
            assert len(drafts.listing(key))==2
            edited=copy.deepcopy(recovered['project']);edited['added']=[edited['added'][0]]
            saved=save(edited,recovered['revision'])
            assert c.apply(work,saved['revision'])['already_imported']
            assert get(key)['project']==edited
            assert not any(p.suffix in ('.pak','.utoc','.ucas') for p in root.rglob('*'))
        print('portable roundtrip and recovery passed')
        '''
        with tempfile.TemporaryDirectory(prefix='contour-team-') as tmp:
            env=dict(os.environ,TEST_HOME=tmp,CONTOUR_DATA=str(Path(tmp)/'initial'))
            result=subprocess.run([sys.executable,'-B','-c',textwrap.dedent(code)],cwd=Path(__file__).parent,
                                  env=env,capture_output=True,text=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__=='__main__':unittest.main()
