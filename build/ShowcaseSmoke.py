"""Drive a packaged build against a throwaway directory and the stock read-only index."""
import json
import os
from pathlib import Path
import shutil
import math
import sys
import time
from unittest.mock import patch


def main():
    work = Path(sys.argv[1]).resolve()
    identity = sys.argv[2]
    if not __debug__ or not sys.flags.isolated:
        raise RuntimeError('Run with the extracted runtime, -I -B and assertions enabled.')
    work.mkdir(parents=True, exist_ok=True)
    if (work/'Steam').resolve() != work/'Steam':
        raise ValueError('Use a local fixture without links.')
    if Path(os.environ['CONTOUR_DATA']).resolve() != work/'workspace' or Path(os.environ['LOCALAPPDATA']).resolve() != work/'profile':
        raise ValueError('Use isolated test data and profile directories.')
    from automation import dispatch as api
    import project
    import painter
    import new_stage_install as install
    import build_modes
    import new_stage_cook as cook
    import stage_management as manager
    import showcases
    from contextlib import ExitStack
    real = project.game()
    pk = work/'Steam/steamapps/common/ACR Fixture/acr/Content/Paks'
    if pk.resolve() != pk or real.paks.resolve() == pk or real.paks.resolve() in work.parents:
        raise ValueError('Refusing a real or redirected game destination.')
    pk.mkdir(parents=True, exist_ok=True)
    mods = pk/'~mods'
    if mods.resolve() != mods or work not in mods.resolve().parents or work not in painter.DATA.resolve().parents or work not in install.RECEIPT.resolve().parents:
        raise ValueError('Unsafe sandbox destination.')
    # Never change the game root in the stock reader or the child placement workers.
    class Fixture:
        paks = pk
        def __getattr__(self, name):
            return getattr(real, name)
    game = Fixture()
    started = time.monotonic()
    def progress(s):
        usage = shutil.disk_usage(work)
        if usage.free < usage.total*.1+6*1024**3:
            raise ValueError('Preserving the free space reserve.')
        print(round(time.monotonic()-started,1),s,flush=True)
    with ExitStack() as stack:
        for mod in (project,build_modes,cook,install):
            stack.enter_context(patch.object(mod,'game',return_value=game))
        progress(identity)
        rows = api('showcase.list')
        assert {r['id'] for r in rows} == {'hafren', 'north-wales', 'fencing-cones'}
        saved=api('showcase.open',dict(id=identity,editable=False))
        key=saved['stage']
        progress('Reading frozen showcase draft')
        import drafts
        snapshot=drafts.get(key,saved['draft']['id'])['project']
        row=showcases.identify(project.track(key))
        assert row['key']==key and bool(snapshot.get('loading_photo')) == ('photo' in row)
        assert key not in {r['id'] for r in api('stage.list', dict(editor=True))}
        assert showcases.official(row, snapshot)
        folder=painter.DATA/'builds'/identity
        if folder.exists():
            raise ValueError('Choose a fresh fixture for this stage.')
        folder.mkdir(parents=True)
        audit=build_modes.build(snapshot,folder,progress,draft_name=saved['draft']['name'])
        (folder/'project.trackpaint.json').write_bytes(painter.packed(snapshot))
        (folder/'audit.json').write_bytes(painter.packed(audit))
        assert audit['writers'] == cook.writers() and audit['reverse'] == row['reverse']
        assert all(math.isclose(a,b,abs_tol=1e-6,rel_tol=0)
                   for a,b in zip(audit['timing_gates_m'],row['timing'],strict=True))
        assert audit['native_cells']==row['validation']['cells']
        if not row.get('practice'):
            assert audit['replay_cameras']['cameras'] == row['validation']['cameras']
            assert not audit['replay_cameras']['terrain_obstructions']
            assert not audit['replay_cameras']['possible_scenery_obstructions']
            assert not audit['replay_cameras']['sightlines']['moved']
            assert not audit['replay_cameras']['sightlines']['raised']
            assert audit['native_world']['start_approach']['drive_to_line_m']==35
            dressing = audit['stage_dressing']
            assert dressing['showcase'] == identity
            assert dressing['signs'] == len(showcases.layout(identity)['signs'])
            assert dressing['people'] == dressing['spectator_boxes'] == row['validation']['active_spectators']
            assert dressing['escapes'] == dressing['runner_boxes'] == row['validation']['active_runners']
            sequence = audit['native_world']['restored_sequence_cells']
            guide, = [r['marshals']['BC_StopMarshalStartSequence'] for r in sequence.values()
                      if 'BC_StopMarshalStartSequence' in r['marshals']]
            spawn = audit['native_world']['start_approach']['spawn_station_m']
            assert guide['events']['Start']['station_m'] == spawn
            assert spawn < guide['events']['ComeCloser']['station_m'] < row['timing'][0]
            assert audit['loading_photo']['action']=='set'
            assert audit['replay_cameras']['sightlines']['ribbons']==row['validation']['tape_spans']
            assert audit['ground_style']['style'] == 'continuous-dirt-v1'
        else:
            assert audit['ground_style']['style'] == 'greece-gravel-v1'
            assert audit['horizon']['material'].endswith('/DuneSurround/MI_HafrenDuneSand')
            assert audit['replay_cameras'] is None
        if row.get('hillside'):
            horizon = audit['horizon']
            assert (horizon['vertices'], horizon['triangles'], horizon['joined_survey_edges'],
                    horizon['open_survey_edges']) == (114129, 212505, 15497, 0)
        assert not audit.get('omitted_placement_ids')
        assert audit['native_instances']==row['authored']
        progress('Checking installation')
        plan=install.prepare(folder)
        if Path(plan['physical_destination'])!=mods.resolve() or Path(plan['destination'])!=mods:
            raise ValueError('Unsafe installation plan.')
        with patch.object(install,'closed'):
            receipt=install.apply(folder/'install-plan.json',plan['plan_id'])
        assert receipt['state']=='installed' and key in manager.registry()['stages']
        descriptor = json.loads(install._catalog_path(key).read_bytes())
        suffix = ' (Reverse)' if row['reverse'] else ' (Forward)'
        assert descriptor['stages'][0]['name'] == row['title'] + suffix
        assert math.isclose(descriptor['stages'][0]['length_km'],row['distance_km'],abs_tol=.001)
        for n,info in receipt['files'].items():
            assert manager.digest(mods/n)==info['sha256']
        result=dict(key=key,counts={k:audit[k] for k in ('native_instances','native_cells','timing_gates_m','build_timings','replay_cameras','bytes')},
                    dressing={k:v for k,v in (audit.get('stage_dressing') or {}).items() if k!='cells'},plan=plan['plan_id'],stock_writes=False)
        (work/(identity+'.json')).write_text(json.dumps(result,indent=2))
        progress('Installed and verified in fixture')


if __name__=='__main__':
    main()
