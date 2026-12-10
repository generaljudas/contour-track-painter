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
points=points[list(range(0,len(points),max(1,len(points)//20)))+([len(points)-1] if len(points)>1 else [])]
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
        (folder/'audit.json').write_bytes(painter.packed(audit));(folder/'project.trackpaint.json').write_bytes(painter.packed(snapshot))
        plan=new_stage_install.prepare(folder)
        assert Path(plan['destination']).resolve()==mods.resolve()
        assert Path(plan['physical_destination'])==mods.resolve()
        assert not mods.exists() or c['linked_mods']
        with patch.object(new_stage_install,'closed'):
            receipt=new_stage_install.apply(folder/'install-plan.json',plan['plan_id'])
            assert receipt['state']=='installed'
            import stage_management
            stage = plan['stage']
            assert stage in stage_management.registry()['stages']
            catalog = new_stage_install._catalog_path(stage)
            assert catalog.is_file()
            restored=api('install.restore',dict(file=str(folder/'install-plan.json'),approval=plan['plan_id']))
            assert stage not in stage_management.registry()['stages']
            assert not catalog.exists()
            assert restored['state']=='restored'
        assert not list(mods.glob('*.utoc'))
        result=dict(files=len(audit['files']),bytes=audit['bytes'],fixture_install_and_restore=True,
                    linked_mods=c['linked_mods'],game_writes=False)
        (work/'cook-result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package',required=True,type=Path)
    parser.add_argument('--raster',required=True,type=Path)
    parser.add_argument('--sample',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--cook',action='store_true')
    parser.add_argument('--linked-mods', action='store_true', help='Cook and test installation through a fixture junction.')
    args=parser.parse_args();package=args.package.resolve();work=args.work.resolve()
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
                                                              sample=str(args.sample.resolve()),linked_mods=args.linked_mods)))
    run(CREATE,work/'creator-a');run(CONTRIBUTE,work/'creator-b');run(COMBINE,work/'creator-a')
    if args.cook or args.linked_mods:run(COOK,work/'creator-a')
    print('Portable smoke completed without developer environments or real game writes.',flush=True)


if __name__=='__main__':main()
