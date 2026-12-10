"""Durable draft-to-build-to-reviewed-install jobs for the standalone app."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from painter import DATA, packed, read, write_atomic
from project_store import locked
from drafts import get as draft_get

AUTHOR_WORKSPACE = None  # Set only in a worker launched for another workspace.

ACTIVE={'queued','building','installing'}

def job_path(identity):
    if not isinstance(identity,str) or not re.fullmatch('[0-9a-f]{32}',identity):raise ValueError('Invalid workflow ID.')
    return (AUTHOR_WORKSPACE or DATA)/'workflows'/(identity+'.json')

def status(identity):return read(job_path(identity))

def emit(identity,**changes):
    file=job_path(identity);old=read(file) if file.exists() else {}
    record=dict(old,**changes,updated_at=time.time());write_atomic(file,packed(record));return record

def listing(stage=None,limit=10):
    rows=[read(f) for f in (DATA/'workflows').glob('*.json')]
    return sorted([r for r in rows if not stage or r['stage']==stage],key=lambda r:r['created_at'],reverse=True)[:max(1,min(50,int(limit)))]

def _idle():
    if any(r['status'] in ACTIVE for r in listing(limit=50)):
        raise ValueError('Another build or installation is running. Your draft is saved; wait for that job to finish.')

def spawn(identity,phase):
    folder=DATA/'workflows';folder.mkdir(parents=True,exist_ok=True)
    record = status(identity)
    owner = Path(record.get('build_workspace', DATA))
    args = [sys.executable, '-u', str(Path(__file__).resolve()), '--worker', identity, phase]
    if owner != DATA:
        args.extend(['--author-workspace', str(DATA)])
    with (folder/(identity+'.log')).open('ab') as log:
        child=subprocess.Popen(args,
            stdin=subprocess.DEVNULL,stdout=log,stderr=log,close_fds=True,
            creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP,
            env={**os.environ,'CONTOUR_DATA':str(owner)})
    return child.pid

def start(stage,draft_id):
    draft=draft_get(stage,draft_id)
    from imported_track import is_imported
    if not is_imported(stage) and not draft['project']['added'] and not draft['project']['removed'] and not draft['project'].get('far_away') and draft['project'].get('road_texture_width_m') is None:raise ValueError('Paint an edit or change road appearance before building.')
    owner = DATA
    road_hash = None
    if is_imported(stage):
        from stage_management import registry
        from project import track
        road_hash = track(stage).hash
        row = registry()['stages'].get(stage, {})
        if row.get('state') == 'installed':
            owner = Path(row['workspace']).resolve(strict=True)
            if Path(row['owner']) != owner/'engine-state'/'installed.json' or not Path(row['owner']).is_file():
                raise ValueError('The installed stage ownership record needs repair.')
    with locked('__workflows__'):
        _idle();draft=draft_get(stage,draft_id);identity=uuid.uuid4().hex
        emit(identity,id=identity,stage=stage,build_workspace=str(owner),road_hash=road_hash,draft_id=draft_id,draft_name=draft['name'],
             revision=draft['revision'],painted=draft['painted'],removed=draft['removed'],
             created_at=time.time(),status='queued',message='Saved draft queued for building.')
        try:spawn(identity,'build')
        except Exception as exc:emit(identity,status='error',message=str(exc));raise
    return status(identity)

def install(identity,approval):
    old=status(identity)
    with locked('__workflows__'):
        old=status(identity);_idle()
        if old['status']!='ready':raise ValueError('Build is not ready to install.')
        if old['stage'].startswith('lidar-') and old.get('ground_style') != 'wales-fresh-v2':
            raise ValueError('Build this draft again to include the Wales ground update.')
        if not approval or approval!=old['plan']['plan_id']:raise ValueError('Approve the exact displayed installation plan.')
        emit(identity,status='installing',approval=approval,message='Verifying and installing the approved build.',install_error=None)
        try:spawn(identity,'install')
        except Exception as exc:emit(identity,status='ready',install_error=str(exc),message='Installation did not start. Your draft and build are safe.');raise
    return status(identity)

def worker(identity,phase):
    record=status(identity)
    if phase=='build':
        parent=DATA/'builds';parent.mkdir(parents=True,exist_ok=True)
        tmp=parent/('.working-'+identity);dest=parent/(record['stage']+'-'+identity)
        try:
            draft = draft_get(record['stage'], record['draft_id'], workspace=AUTHOR_WORKSPACE) if AUTHOR_WORKSPACE else draft_get(record['stage'], record['draft_id'])
            if record.get('road_hash'):
                from project import track
                from deployment import discover, validate_root
                validate_root(discover()[1]/'~mods')
                if track(record['stage']).hash != record['road_hash']:
                    raise ValueError('The installed stage and this painting use different surveyed roads.')
            tmp.mkdir()
            if draft['revision']!=record['revision']:raise ValueError('The queued draft changed before the build. Start a new build from its current version.')
            emit(identity,status='building',message='Building the saved draft. You can keep painting.')
            from build_modes import build
            audit=build(draft['project'],tmp,lambda message:emit(identity,message=message),draft_name=record['draft_name'])
            (tmp/'audit.json').write_bytes(packed(audit));(tmp/'project.trackpaint.json').write_bytes(packed(draft['project']))
            tmp.rename(dest)
            emit(identity,folder=str(dest),message='Verifying the installation plan.')
            from install_plan import prepare
            plan=prepare(dest)
            emit(identity,status='ready',plan=plan,bytes=sum(r['bytes'] for r in plan['actions']['install'].values()),
                 ground_style=(audit.get('ground_style') or {}).get('style'),
                 representation=audit.get('representation','baked'),
                 baseline_native=audit.get('baseline_native_instances',0),
                 baseline_baked_remaining=audit.get('baseline_baked_instances_remaining'),
                 scenery_audited=bool(audit.get('scenery_coverage')),
                 message='Build verified. Review the files below, close ACR, then install.')
        except Exception as exc:
            import traceback;traceback.print_exc()
            emit(identity,status='error',message=str(exc) or type(exc).__name__)
        finally:
            if tmp.is_dir() and tmp.resolve().parent==parent.resolve() and tmp.name=='.working-'+identity:shutil.rmtree(tmp)
    else:
        try:
            from install_plan import apply
            receipt=apply(Path(record['folder'])/'install-plan.json',record['approval'])
            emit(identity,status='installed',receipt=receipt,message='Installed successfully. Your current painting is unchanged.')
        except Exception as exc:
            import traceback;traceback.print_exc()
            emit(identity,status='ready',install_error=str(exc) or type(exc).__name__,
                 message='Installation did not complete. Your draft and built files are safe. Resolve the issue, then retry.')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',required=True);parser.add_argument('phase',choices=['build','install'])
    parser.add_argument('--author-workspace', type=Path)
    args=parser.parse_args()
    AUTHOR_WORKSPACE = args.author_workspace
    worker(args.worker,args.phase)
