"""Exercise the unpacked preview with development environments removed.

Real stock content is read only. Any installation/restore uses a synthetic
Steam folder under --work, never the user's game directory or ownership data.
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

CREATE = r'''
import json,sys,copy
import numpy as np
from pathlib import Path
from automation import dispatch as api
from lidar_import import TerrainRaster
import project
c=json.loads(Path(sys.argv[1]).read_bytes())
raster=TerrainRaster(c['raster']);sample=json.loads(Path(c['sample']).read_bytes())
points=np.asarray(sample['center'])[:,:2]+np.asarray(sample['source']['source_origin_xy'])
if c['review']:
    survey=api('survey.open',dict(paths=[c['raster']]))
    args=dict(token=survey['token'])
    line=raster.pixels(points).tolist()
    road=api('survey.fit',dict(args,route_pixels=line,lidar_confirmed=True))
    result=api('survey.create',dict(args,name='Reviewed survey',version=road['version'],scale=1.15,
               first=1,last=len(road['line'])-2,repairs=[item['index'] for item in road['repairs']]))
else:
    points=points[list(range(0,len(points)-1,max(1,len(points)//20)))+[-1]]
    route=raster.pixels(points).tolist()
    result=api('stage.create',dict(path=c['raster'],name='Portable team smoke test',route_pixels=route,mode='full',width_m=6,lidar_confirmed=True))
key=result['stage'];state=api('project.get',dict(stage=key));shared=api('collaboration.export',dict(project=state['project'],author='Coordinator'))
t=project.track(key);i=len(t.points)//2;p=t.points[i,:2]+np.asarray(t.road['road_right'])[i,:2]*10
placement=dict(id='team-tree',asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03',x=float(p[0]),y=float(p[1]),angle=0,scale=1,radius=2)
api('project.patch',dict(stage=key,expected_revision=state['revision'],add=[placement]))
Path(c['work'],'shared.json').write_text(json.dumps(shared))
Path(c['work'],'stage.json').write_text(json.dumps(dict(stage=key,grass=dict(placement,id='team-grass',asset='/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01',x=float(p[0]+1)))))
print(json.dumps(dict(stage=key,source_hash=raster.sha256,stage_count=len(api('stage.list')),assets=api('asset.search',dict(limit=1))['total'])),flush=True)
'''

CONTRIBUTE = r'''
import json,sys
from pathlib import Path
from automation import dispatch as api
c=json.loads(Path(sys.argv[1]).read_bytes());work=Path(c['work'])
bundle=json.loads((work/'shared.json').read_bytes());info=api('collaboration.open',dict(bundle=bundle))
key=info['stage'];state=api('project.get',dict(stage=key));grass=json.loads((work/'stage.json').read_bytes())['grass']
state=api('project.patch',dict(stage=key,expected_revision=state['revision'],add=[grass]))
out=api('collaboration.export',dict(project=state['project'],author='Grass artist'))
(work/'contribution.json').write_text(json.dumps(out))
print(json.dumps(dict(shared_track_opened=key,painted=len(state['project']['added']))),flush=True)
'''

COMBINE = r'''
import json,sys
from pathlib import Path
from automation import dispatch as api
c=json.loads(Path(sys.argv[1]).read_bytes());work=Path(c['work'])
bundle=json.loads((work/'contribution.json').read_bytes());key=bundle['baseline']['stage']
state=api('project.get',dict(stage=key));preview=api('collaboration.preview',dict(bundle=bundle,project=state['project']))
assert not preview['conflicts']
result=api('collaboration.apply',dict(bundle=bundle,expected_revision=state['revision']))
assert {p['id'] for p in result['project']['added']}=={'team-tree','team-grass'}
assert api('collaboration.apply',dict(bundle=bundle,expected_revision=result['revision']))['already_imported']
(work/'combined.json').write_text(json.dumps(result['project']))
bad=[getattr(m,'__file__','') for m in sys.modules.values() if any(x in str(getattr(m,'__file__','')) for x in ('CreatorRallyStageLab','ACRStageWorkshop-work','CodexPrimaryRuntime'))]
assert not bad,bad
print(json.dumps(dict(combined=2,reimport_idempotent=True,development_modules=[])),flush=True)
'''

COOK = r'''
import json,os,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from automation import dispatch as api
import project
c=json.loads(Path(sys.argv[1]).read_bytes());work=Path(c['work']);snapshot=json.loads((work/'combined.json').read_bytes())
if c.get('starter'):
    key=api('stage.create_starter',dict(id=c['starter']))['stage']
    snapshot=api('project.get',dict(stage=key))['project']
assert snapshot['far_away']=={'preset':'elatia_360'}
assert snapshot['stage_dressing']=={'density':'auto','tape':True,'officials':True}
if c['no_dressing']:
    snapshot['stage_dressing']=None
if c['review']:
    snapshot['far_away']['variation']=3
    if c['fill']:
        from greece_soft_fill import generate
        fill=generate(project.track(snapshot['stage']),progress=lambda m: print(m,flush=True))
        assert fill['stats']['survey_scale']==1.15 and fill['placements']
        snapshot['added']=fill['placements']
        print('Greece Style Fill:',len(snapshot['added']),flush=True)
elif c.get('continuous_ground'):
    snapshot['far_away']={'preset':'continuous_dunes'}
elif c.get('no_background'):
    snapshot['far_away']=None
if c['updates']:
    from loading_photo import import_photo
    photos = Path(project.__file__).parent/'sample-data/showcases'
    snapshot['loading_photo'] = import_photo(photos/'hafren.png')
real=project.game()
# Preserve read-only stock access while routing all mod/ownership operations to the fixture.
class FixtureGame:
    build=real.build
    fs=real.fs
    index=real.index
    paks=work/'SteamFixture/steamapps/common/ACR Fixture/acr/Content/Paks'
    read=real.read
    read_prefix=real.read_prefix
    read_entry=real.read_entry
    describe=real.describe
g=FixtureGame();g.paks.mkdir(parents=True)
mods=g.paks/'~mods'
if c['linked_mods']:
    from bootstrap import configure
    fixture_game = g.paks.parents[2]
    manifest = fixture_game.parent.parent/'appmanifest_3917090.acf'
    manifest.write_text(f'"appid" "3917090"\n"installdir" "{fixture_game.name}"\n"buildid" "{g.build}"')
    target = work/'SSD Mods'
    target.mkdir()
    subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(mods), str(target)], check=True)
    selection = configure(fixture_game, work/'creator-a')
    assert Path(selection['link_confirmation']) == target
    configure(fixture_game, work/'creator-a', approved_target=selection['link_confirmation'])
    os.environ['CONTOUR_GAME_ROOT'] = str(fixture_game)
assert work.resolve() in mods.resolve().parents
with patch.object(project,'game',return_value=g):
    import painter,build_modes,new_stage_cook,new_stage_menu,new_stage_install
    modules=(build_modes,new_stage_cook,new_stage_install)
    from contextlib import ExitStack
    with ExitStack() as stack:
        for module in modules:stack.enter_context(patch.object(module,'game',return_value=g))
        folder=painter.DATA/'builds/portable-smoke';folder.mkdir(parents=True)
        audit=build_modes.build(snapshot,folder,lambda s:print(s,flush=True))
        cameras=audit['replay_cameras']
        assert cameras['cameras'] >= 2 and cameras['min_height_m'] >= 2.
        assert cameras['spline_length_m'] >= audit['timing_gates_m'][-1]
        ground=audit['ground_style']
        dressing=audit['stage_dressing']
        # Count actors eligible to spawn, not the dormant exports kept for
        # stable references. This includes the no-crowds painting path.
        from sequence_scenery import SEQUENCES, actor_slots
        from stagegen.extract.iostore import Container
        from stagegen.extract.zen import Package
        stem,=[k for k,role in audit['container_roles'].items() if role=='paint']
        archive=Container(str(folder/(stem+'.utoc')))
        for key,roles in SEQUENCES.items():
            pk=Package(archive.read('acr/Content/Levels/'+audit['level']+'/_Generated_/'+key+'.umap'))
            active=[pk.exports[ref-1].name for ref in actor_slots(pk)[2] if ref]
            assert not any(name.startswith(('BC_Gantry','BC_Marshal_C_')) for name in active)
            assert all(any(name.startswith(role+'_') for name in active) for role,_ in roles)
            if c['no_dressing']:
                assert not any(name.startswith('BC_Crowd') for name in active)
        if c['review']:
            course={o['placement']['id']:o for o in audit['course_markings']}
            assert sorted(course)==sorted(pid for row in audit['course_cells'] for pid in row['placement_ids'])
            timing=audit['timing_gates_m']
            for label,station in (('start',timing[0]),('flying-finish',timing[-1])):
                key='course-'+label
                if key+'-gantry' in course:
                    gate=course[key+'-gantry']
                    assert gate['station_m']==station and gate['clearance_m']>=3.
                else:
                    assert {key+'-left',key+'-right'}<=course.keys()
        if c['no_dressing']:
            assert dressing is None
        else:
            assert dressing['settings']==snapshot['stage_dressing']
            # A steep, short survey can have no usable banks. Always report
            # omissions and require complete native groups where space allows.
            assert dressing['people']>0 or dressing['skipped'].get('banks')
            assert sum(dressing['setup'].values()) == dressing['people'] == dressing['spectator_boxes']
            assert dressing['escapes'] == dressing['runner_boxes']
            if c.get('starter') == 'hafren-ridge':
                assert all(dressing[k]>0 for k in ('people','audio','tapes','escapes','added_marshals','signs'))
            assert dressing['tapes']*5==dressing['poles']*4
            assert dressing['overrides']+dressing['added_cells']==len(dressing['cells'])
            assert len(set(r['copy_id'] for r in dressing['cells']))==len(dressing['cells'])
            assert not any(name in sys.modules for name in ('spectator_scan','spectator_probe','hafren_spectators'))
        assert ground['style']=='continuous-dirt-v1'
        assert ground['surface_trial']['profile']==audit['writers']['gravel_surface']=='elatia-blend-v1'
        assert audit['build_inputs']['surface_profile']=='elatia-blend-v1'
        if c.get('no_background'):
            assert audit['horizon'] is None
        else:
            assert audit['horizon']['preset']=='elatia_360'
            if c['review']:
                assert audit['horizon']['variation']==3
            assert audit['horizon']['material']==ground['material']
            assert audit['horizon']['open_survey_edges']==0
            assert audit['horizon']['foreground_sections_sha256'][0]==ground['road_section_sha256']
            assert ground['transition']['triangles']['trim']>0
            assert ground['transition']['extra_width_per_side_m']==snapshot['road_texture_width_m']==5.5
        (folder/'audit.json').write_bytes(painter.packed(audit));(folder/'project.trackpaint.json').write_bytes(painter.packed(snapshot))
        plan=new_stage_install.prepare(folder)
        assert Path(plan['destination']).resolve()==mods.resolve()
        assert Path(plan['physical_destination'])==mods.resolve()
        assert not mods.exists() or c['linked_mods']
        with patch.object(new_stage_install,'closed'):
            # Exercise the desktop's approval gate and installer in this process
            # so every game lookup stays inside the fixture.
            import workflow
            job='a'*32
            workflow.emit(job,stage=plan['stage'],status='ready',created_at=0,plan=plan,
                          folder=str(folder),ground_style=ground['style'],writers=audit['writers'])
            with patch.object(workflow,'spawn',side_effect=workflow.worker):
                installed=workflow.install(job,plan['plan_id'])
            assert installed['status']=='installed',installed.get('install_error')
            assert installed['receipt']['state']=='installed'
            import stage_management
            stage = plan['stage']
            assert stage in stage_management.registry()['stages']
            catalog = new_stage_install._catalog_path(stage)
            assert catalog.is_file()
            if c['updates']:
                from loading_screens import stage_texture, texture_file
                texture = texture_file(stage_texture(audit['level']))
                original_hash = audit['chunks'][texture]
                def update(name, doc):
                    dest = painter.DATA/'builds'/name
                    dest.mkdir()
                    result = build_modes.build(doc, dest, print)
                    (dest/'audit.json').write_bytes(painter.packed(result))
                    (dest/'project.trackpaint.json').write_bytes(painter.packed(doc))
                    next_plan = new_stage_install.prepare(dest)
                    assert Path(next_plan['physical_destination']) == mods.resolve()
                    new_stage_install.apply(dest/'install-plan.json', next_plan['plan_id'])
                    return result, (dest/'install-plan.json', next_plan['plan_id'])

                clipped = dict(snapshot, added=snapshot['added'][:1])
                removed, undo1 = update('one-less', clipped)
                assert removed['incremental_deletion'] and removed['chunks'][texture] == original_hash
                replacement = import_photo(photos/'north-wales.png')
                replacement['name'] = snapshot['loading_photo']['name']
                changed, undo2 = update('new-photo', dict(clipped, loading_photo=replacement))
                assert changed['chunks'][texture] != original_hash and changed['ground_cache_reused']
                clear, undo3 = update('clear-photo', dict(clipped, loading_photo=None))
                assert texture not in clear['chunks'] and clear['loading_photo']['action'] == 'clear'
                for file, approval in (undo3, undo2, undo1):
                    assert new_stage_install.restore(file, approval)['state'] == 'restored'
                print('Incremental deletion, same-name photo replacement, removal and restores passed.',flush=True)
            restored=api('install.restore',dict(file=str(folder/'install-plan.json'),approval=plan['plan_id']))
            assert stage not in stage_management.registry()['stages']
            assert not catalog.exists()
            assert restored['state']=='restored'
        assert not list(mods.glob('*.utoc'))
        result=dict(files=len(audit['files']),bytes=audit['bytes'],replay_cameras=cameras,fixture_install_and_restore=True,
                    linked_mods=c['linked_mods'],game_writes=False,ground=ground['style'],background=snapshot['far_away'])
        result['stage_dressing']={k:v for k,v in (dressing or {}).items() if k!='cells'}
        (work/'cook-result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package',required=True,type=Path)
    parser.add_argument('--raster',required=True,type=Path)
    parser.add_argument('--sample',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--updates', action='store_true', help='Exercise incremental deletion, photo replacement, removal and rollback on the short route.')
    parser.add_argument('--cook',action='store_true')
    parser.add_argument('--no-dressing',action='store_true',help='Check a full build with stage dressing disabled.')
    parser.add_argument('--fill',action='store_true',help='Replace the two fixture placements with Greece Style Fill on the reviewed route.')
    parser.add_argument('--review',action='store_true',help='Fit, trim and scale the sample guide, then cook dune view 4.')
    parser.add_argument('--starter',help='Cook a full prepared road after the collaboration fixture.')
    background=parser.add_mutually_exclusive_group()
    background.add_argument('--continuous-ground',action='store_true',help='Check the saved experimental dune ID.')
    background.add_argument('--no-background',action='store_true',help='Check a route with the surround disabled.')
    parser.add_argument('--linked-mods', action='store_true', help='Cook and test installation through a fixture junction.')
    args=parser.parse_args()
    if args.fill and (not args.review or args.updates):
        parser.error('Use --fill with --review and without --updates.')
    if args.review and (args.starter or args.no_background or args.continuous_ground):
        parser.error('Use --review with the imported route and its own skyline.')
    if args.updates and args.starter:
        parser.error('Use the two-author fixture for incremental updates.')
    package = args.package.resolve()
    work = args.work.resolve()
    if package==work or package in work.parents or work in package.parents:
        raise ValueError('Keep test state separate from the package.')
    work.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,LOCALAPPDATA=str(work/'profile'),PATH=str(package/'runtime/node')+os.pathsep+os.environ['WINDIR']+'/System32'+os.pathsep+os.environ['WINDIR'])
    for name in ('ACR_STAGE_LAB','CONTOUR_DATA','CONTOUR_PYTHON','PYTHONPATH','PYTHONHOME','ACR_AJO_GREEN_SCENE','CONTOUR_GAME_ROOT','CONTOUR_BUNDLED_ENGINE'):
        env.pop(name,None)
    python=package/'runtime/python/python.exe'
    def run(code,workspace):
        subprocess.run([str(python),'-I','-B','-c',code,str(config)],cwd=package,
                       env=dict(env,CONTOUR_DATA=str(workspace)),check=True)
    status=json.loads(subprocess.check_output([str(python),'-B','bootstrap.py','status'],cwd=package,env=env,text=True))
    game=status['candidates'][0]
    setup = [str(python), '-B', 'bootstrap.py', 'configure', '--game', game, '--workspace', str(work/'creator-a')]
    selection = json.loads(subprocess.check_output(setup, cwd=package, env=env, text=True))
    if 'link_confirmation' in selection:
        selection = json.loads(subprocess.check_output(
            setup + ['--approve-mod-target', selection['link_confirmation']], cwd=package, env=env, text=True))
    assert Path(selection['workspace']) == work/'creator-a'
    config=work/'inputs.json';config.write_text(json.dumps(dict(work=str(work),raster=str(args.raster.resolve()),
                                                              sample=str(args.sample.resolve()),linked_mods=args.linked_mods,
                                                              continuous_ground=args.continuous_ground,no_background=args.no_background,
                                                              no_dressing=args.no_dressing,starter=args.starter,updates=args.updates,review=args.review,fill=args.fill)))
    run(CREATE,work/'creator-a');run(CONTRIBUTE,work/'creator-b');run(COMBINE,work/'creator-a')
    if args.review or args.cook or args.updates or args.linked_mods or args.continuous_ground or args.no_background or args.no_dressing or args.starter:
        run(COOK,work/'creator-a')
    print('Portable smoke completed without developer environments or real game writes.',flush=True)


if __name__=='__main__':main()
