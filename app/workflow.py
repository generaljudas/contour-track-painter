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

def _configure_stage_cook(draft, directory):
    from project import track
    route=track(draft['stage'])
    from showcases import identify
    if identify(route) or 'event_timing_start_m' not in route.road:
        return False
    try:
        from local_stage_cook import configure
    except ModuleNotFoundError as exc:
        if exc.name!='local_stage_cook':
            raise
        return False
    configure(route,draft,directory)
    return True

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

def _showcase(stage):
    from showcases import catalog
    return next((r for r in catalog() if r['key'] == stage), None)


def _showcase_title(stage):
    row = _showcase(stage)
    return row['title'] if row else None


def requires_rebuild(job):
    from application import forest_pavement_available
    if 'forest_pavement' in (job.get('writers') or {}) and not forest_pavement_available():
        return True
    from new_stage_cook import writers
    from stage_protection import policies, target
    if target(job['stage']) in policies() and not (job.get('plan') or {}).get('protected_parent'):
        return True
    version = (job.get('plan') or {}).get('stage_version') or {}
    if 'writers' in version and version['writers'] != job.get('writers'):
        return True
    from gravel_surface import WEAR_PROFILES
    current = writers(forest=version.get('surround') == 'forest_360',
                      wear=(job.get('writers') or {}).get('gravel_surface') in WEAR_PROFILES,
                      joined_gravel='joined_gravel' in (job.get('writers') or {}),
                      sketch_hills='sketch_hills' in (job.get('writers') or {}),
                      extended='forest_visibility' in (job.get('writers') or {}),
                      power_lines='power_lines' in (job.get('writers') or {}),
                      pavement='forest_pavement' in (job.get('writers') or {}),
                      wide_survey='forest_survey' in (job.get('writers') or {}))
    approved_surface = (job.get('writers') or {}).get('gravel_surface')
    if ('camber' in job or job.get('base_content')) and approved_surface in WEAR_PROFILES:
        current['gravel_surface'] = approved_surface
    if ('camber' in job or job.get('base_content')) and 'gravel_surface' not in (job.get('writers') or {}):
        # Banked builds retain the parent's verified mapping, including the
        # original study installs whose identity lives in build_inputs.
        current.pop('gravel_surface', None)
    if 'camber' in job:
        # Camber keeps the installed layout. A repaint requires the current writer.
        stored = job.get('writers') or {}
        if (stored.get('forest') == 11 and current.get('forest') == 12
                and 'forest_skyline' not in stored and 'terrain_folds' not in stored
                and 'forest_banks' not in stored):
            # A camber-only edit keeps the shipped forest and its original hills.
            current['forest'] = 11
            current.pop('forest_skyline')
        if current.get('surround') in (15, 27) and stored.get('surround') in range(4, current['surround']):
            current['surround'] = stored['surround']
        for detail in ('verge_contact', 'gravel_banks', 'desert_stands', 'desert_cuts', 'desert_audience', 'cut_surface', 'terrain_folds', 'forest_banks'):
            if detail not in stored:
                current.pop(detail, None)
            elif detail == 'cut_surface' and stored[detail] in (1, 2, 3, 4) and current.get(detail, 0) > stored[detail]:
                current[detail] = stored[detail]
            elif (detail == 'desert_cuts' and stored[detail] in (1, 2)
                  and current.get(detail, 0) > stored[detail]):
                current[detail] = stored[detail]
            elif (detail == 'gravel_banks' and stored[detail] in (1, 2, 3)
                  and current.get(detail, 0) > stored[detail]):
                current[detail] = stored[detail]
        if stored.get('replay') == 4:
            current['replay'] = 4
        if 'instance_bounds' not in stored:
            current.pop('instance_bounds')
        elif stored['instance_bounds'] == 2:
            current['instance_bounds'] = 2
    if job.get('writers') != current or (job.get('plan') or {}).get('reverse'):
        return True
    if 'camber' in job or job.get('base_content'):
        return False
    row = _showcase(job['stage'])
    return bool(row and ((job.get('plan') or {}).get('title') != row['title']
                         or (('previous' in row or row.get('practice'))
                             and job.get('showcase_scene') != row['scene_sha256'])))


def start(stage,draft_id,*,omit_from=None):
    draft=draft_get(stage,draft_id)
    from imported_track import is_imported
    if not is_imported(stage) and not draft['project']['added'] and not draft['project']['removed'] and not draft['project'].get('far_away') and draft['project'].get('road_texture_width_m') is None:raise ValueError('Paint an edit or change road appearance before building.')
    owner = DATA
    road_hash = None
    pinned = {}
    if is_imported(stage):
        from ecosystem import validate_autofill
        validate_autofill(draft['project'])
        from stage_protection import target, policies, verify
        from stage_management import registry
        from project import track
        road_hash = track(stage).hash
        destination = target(stage, draft_id)
        from stage_protection import sketch_target, update_option
        if sketch_target(stage) != stage:
            option = update_option(stage)
            if not option or destination != stage:
                raise ValueError('The linked installation is unavailable. Open Edit sketch to make a separate stage.')
            destination = option['stage']
            pinned.update(target_stage=destination, sketch_update=True)
        protected = destination in policies()
        row = registry()['stages'].get(destination, {})
        if protected and (row.get('state') != 'installed' or omit_from is not None):
            raise ValueError('The protected installation and full painting are required.')
        if row.get('state') == 'installed':
            owner = Path(row['workspace']).resolve(strict=True)
            installed = read(Path(row['source'])/'audit.json')
            if pinned.get('sketch_update') and (installed.get('camber', {}).get('edits')
                    or 'draft_camber' in draft['project']):
                raise ValueError('A changed road cannot reuse installed or draft camber. Make a separate stage to preserve it.')
            if protected and (owner != DATA or not installed.get('camber', {}).get('edits')):
                raise ValueError('Protected drive has a different workspace or missing camber.')
            if installed.get('camber', {}).get('edits') and (protected or 'draft_camber' not in draft['project']):
                from stage_version import verify_active
                active = verify(destination) if protected else verify_active(stage)
                pinned = dict(base_content=active['version']['content'], base_plan=active['plan_id'])
                if protected:
                    pinned['target_stage'] = destination
            if Path(row['owner']) != owner/'engine-state'/'installed.json' or not Path(row['owner']).is_file():
                raise ValueError('The installed stage ownership record needs repair.')
    with locked('__workflows__'):
        _idle();draft=draft_get(stage,draft_id);identity=uuid.uuid4().hex
        if omit_from is not None:
            previous=status(omit_from)
            if (not is_imported(stage) or previous['status']!='error'
                    or not (previous.get('placement_issue') or {}).get('can_omit')
                    or (previous['stage'],previous['draft_id'],previous['revision'])
                    != (stage,draft_id,draft['revision'])):
                raise ValueError('This draft no longer matches the failed build. Build the current draft first.')
        row = _showcase(stage)
        emit(identity,id=identity,stage=stage,build_workspace=str(owner),road_hash=road_hash,draft_id=draft_id,
             draft_name=row['title'] if row else draft['name'], showcase_scene=row['scene_sha256'] if row else None,
             revision=draft['revision'],painted=draft['painted'],removed=draft['removed'],
             omit_unplaceable=omit_from is not None,created_at=time.time(),status='queued',message='Saved draft queued for building.',**pinned)
        try:spawn(identity,'build')
        except Exception as exc:emit(identity,status='error',message=str(exc));raise
    return status(identity)

def _incremental_ground_ready(record, approval):
    """Permit a hash-bound incremental cook that preserves its parent's ground."""
    try:
        import hashlib
        from new_stage_install import _incremental_parent, _metadata
        from scene import fingerprint
        workspace=Path(record.get('build_workspace',DATA)).resolve(strict=True)
        folder=Path(record['folder']).resolve(strict=True)
        if folder.parent != (workspace/'builds').resolve():return False
        plan=read(folder/'install-plan.json')
        if (plan != record.get('plan') or plan.get('plan_id') != approval
                or fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16] != approval
                or Path(plan.get('source','')).resolve() != folder
                or plan.get('stage') != record.get('stage')):return False
        audit_file=folder/'audit.json'
        with audit_file.open('rb') as handle:
            if hashlib.file_digest(handle,'sha256').hexdigest()!=plan.get('audit_sha256'):return False
        audit=read(audit_file)
        if (not (audit.get('incremental_deletion') or audit.get('incremental_edit'))
                or any(not isinstance(audit.get(k),str) or not audit[k] for k in
                       ('incremental_parent_source','incremental_parent_plan_id','incremental_parent_revision'))
                or audit.get('stage') != record.get('stage')
                or (audit.get('ground_style') or {}).get('style') != record.get('ground_style')):return False
        owner=read(workspace/'engine-state/installed.json')
        _incremental_parent(audit,owner,Path(plan['destination']),_metadata(plan),workspace=workspace,
                            snapshot=read(folder/'project.trackpaint.json'))
        return True
    except (OSError,ValueError,KeyError,TypeError):
        return False


def install(identity,approval,replace_content=None):
    from continuous_ground import STYLE as CONTINUOUS_STYLE
    old=status(identity)
    with locked('__workflows__'):
        old=status(identity);_idle()
        if old['status']!='ready':raise ValueError('Build is not ready to install.')
        if not approval or approval!=old['plan']['plan_id']:raise ValueError('Approve the exact displayed installation plan.')
        if old['stage'].startswith('lidar-'):
            if old.get('sketch_update'):
                from stage_protection import update_option
                option = update_option(old['stage'])
                if not option or option['stage'] != old['plan']['stage'] or old['target_stage'] != option['stage']:
                    raise ValueError('This sketch no longer targets the reviewed installation.')
            if old['plan'].get('reverse'):
                raise ValueError('This reverse showcase build requires Contour 0.3.0-beta.3.')
            if requires_rebuild(old):
                raise ValueError('Build this draft again with this version of Contour before installing.')
            style = old.get('ground_style')
            row = _showcase(old['stage'])
            original_test = row and row.get('practice') and style == 'greece-gravel-v1'
            if 'forest_pavement' in old['writers']:
                from forest_pavement import STYLE as PAVEMENT_STYLE
                version = old['plan'].get('stage_version') or {}
                if (style != PAVEMENT_STYLE or version.get('writers') != old['writers']
                        or version.get('surround') != 'forest_360' or version.get('extension_m') != 0):
                    raise ValueError('Build the complete forest pavement draft again before installing.')
            elif not original_test and (style == 'greece-gravel-v1' or
                    (style not in ('wales-fresh-v2', CONTINUOUS_STYLE) and not _incremental_ground_ready(old,approval))):
                raise ValueError('Build this draft again to use the updated ground materials.')
        from stage_protection import confirm
        confirm(old['plan'], replace_content)
        emit(identity,status='installing',approval=approval,replace_content=replace_content,message='Verifying and installing the approved build.',install_error=None)
        try:spawn(identity,'install')
        except Exception as exc:emit(identity,status='ready',install_error=str(exc),message='Installation did not start. Your draft and build are safe.');raise
    return status(identity)

def _lists_stage(path, level):
    from new_stage_menu import Container, Package, tables
    archive = Container(str(path))
    for table in (tables.T_LEVELS, tables.T_TRACKS):
        if level not in dict(tables.Table(Package(archive.read(table))).rows):
            return False
    locations = tables.Table(Package(archive.read(tables.T_LOCATIONS)))
    if not any(level in locations.handles(row, 'Tracks') for _, row in locations.rows):
        return False
    # Other mods can use different variant layouts. Check the name map
    # without rewriting or deserializing their variant records.
    return level+'FullForward' in Package(archive.read(tables.T_VARIANTS)).names


def refresh_daily(plan):
    from new_stage_install import daily_client
    from new_stage_menu import DAILY_LIST
    client = daily_client()
    if not client or client != plan.get('daily_refresh'):
        return 'Open ACR Daily to refresh its stage list before driving.'
    result = subprocess.run([client['exe'], '--rebuild-lists'], cwd=Path(client['exe']).parent,
                            creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=930)
    if result.returncode:
        return {2:'Close the game and reopen ACR Daily to refresh its lists.',
                3:'ACR Daily is busy. Reopen it after the current job finishes.',
                4:'ACR Daily could not find the game. Check its Steam installation.'}.get(
                    result.returncode, 'Open ACR Daily and rebuild its stage list before driving.')
    mods = Path(plan['destination'])
    if not _lists_stage(mods/DAILY_LIST, plan['level']):
        return 'ACR Daily did not list this stage. Check its stage list before driving.'
    launcher = mods/'AcrLauncher Merged Tables'
    if any(not _lists_stage(path, plan['level']) for path in launcher.glob('AcrLauncherTables_*_P.utoc')
           if re.fullmatch(r'AcrLauncherTables_\d+_P', path.stem) and int(path.stem.split('_')[1]) >= 999):
        return 'A higher-priority ACR Launcher list can hide this stage. Give ACR Daily priority or refresh the Launcher list before driving.'
    return 'ACR Daily lists this stage.'


def worker(identity,phase):
    record=status(identity)
    if phase=='build':
        from project import PlacementError
        parent=DATA/'builds';parent.mkdir(parents=True,exist_ok=True)
        tmp=parent/('.working-'+identity);dest=parent/(record.get('target_stage',record['stage'])+'-'+identity)
        try:
            if 'camber' in record:
                import camber
                tmp.mkdir()
                emit(identity,status='building',message='Reading installed stage.')
                audit=camber.build(record,tmp,lambda message:emit(identity,message=message))
                (tmp/'audit.json').write_bytes(packed(audit))
            else:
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
                doc=draft['project']
                if record.get('sketch_update'):
                    from stage_protection import update_option
                    from project import bind_sketch_build, validate
                    option = update_option(record['stage'])
                    if not option or option['stage'] != record['target_stage']:
                        raise ValueError('The installed stage changed. Review the road update again.')
                    bind_sketch_build(record['stage'], record['target_stage'])
                    doc = dict(doc, stage=record['target_stage'])
                    validate(doc)
                if record.get('base_content'):
                    if 'draft_camber' in doc:
                        raise ValueError('Use installed camber to maintain this protected drive.')
                    import banked_paint
                    audit=banked_paint.build(record,doc,tmp,lambda message:emit(identity,message=message))
                else:
                    audit=build(doc,tmp,lambda message:emit(identity,message=message),draft_name=record['draft_name'],
                                omit_unplaceable=record.get('omit_unplaceable',False),custom_timing=_configure_stage_cook(doc,tmp))
                    (tmp/'project.trackpaint.json').write_bytes(packed(doc))
                (tmp/'audit.json').write_bytes(packed(audit))
            tmp.rename(dest)
            emit(identity,folder=str(dest),message='Verifying the installation plan.')
            from install_plan import prepare
            plan=prepare(dest)
            if record.get('sketch_update') and (plan['stage'] != record['target_stage']
                    or (plan['previous_metadata']['registration'] or {}).get('state') != 'installed'):
                raise ValueError('The installation disappeared. No replacement plan was created.')
            emit(identity,status='ready',plan=plan,bytes=sum(r['bytes'] for r in plan['actions']['install'].values()),
                 omitted_placements=len(audit.get('omitted_placement_ids',[])),
                 writers=audit.get('writers'),
                 ground_style=(audit.get('ground_style') or {}).get('style'),
                 stage_dressing={k:v for k,v in (audit.get('stage_dressing') or {}).items() if k != 'cells'},
                 incremental_paint=bool(audit.get('incremental_edit') or audit.get('incremental_deletion')),
                 incremental_edit=audit.get('incremental_edit'),
                 representation=audit.get('representation','baked'),
                 baseline_native=audit.get('baseline_native_instances',0),
                 baseline_baked_remaining=audit.get('baseline_baked_instances_remaining'),
                 scenery_audited=bool(audit.get('scenery_coverage')),
                 message='Build verified. Review the files below, close ACR, then install.')
        except Exception as exc:
            import traceback;traceback.print_exc()
            emit(identity,status='error',message=str(exc) or type(exc).__name__,
                 placement_issue=exc.issue if isinstance(exc,PlacementError) else None)
        finally:
            if tmp.is_dir() and tmp.resolve().parent==parent.resolve() and tmp.name=='.working-'+identity:shutil.rmtree(tmp)
    else:
        try:
            from install_plan import apply
            receipt=apply(Path(record['folder'])/'install-plan.json',record['approval'],
                          replace_content=record.get('replace_content'))
            message = 'Installed successfully. Your current painting is unchanged.'
            if receipt.get('cleanup_error'):
                message += ' Automatic cleanup was incomplete. ' + receipt['cleanup_error']
            elif receipt.get('cleanup', {}).get('bytes'):
                message += ' Freed {:.1f} GB from older builds and temporary backups.'.format(receipt['cleanup']['bytes']/1e9)
            # The managed installation has committed. A downstream refresh
            # failure must never offer to apply the same installation again.
            if 'daily_refresh' in record['plan']:
                try:
                    emit(identity,message='Stage installed. Checking the ACR Daily stage list…')
                    notice = refresh_daily(record['plan'])
                except Exception:
                    import traceback
                    traceback.print_exc()
                    notice = 'Check the stage list in ACR Daily before driving. The stage is already installed.'
                receipt['daily_notice'] = notice
                message += ' '+notice
            emit(identity,status='installed',receipt=receipt,message=message)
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
