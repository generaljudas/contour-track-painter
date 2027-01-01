"""Named, immutable painting checkpoints shared by the desktop and API."""
import json
import re
import os
import uuid
from datetime import datetime, timezone
from painter import DATA, packed, read, validate, write_atomic
from project_store import locked, current
from scene import fingerprint

def folder(stage):
    from project import STAGES
    if stage not in STAGES:raise ValueError('Unknown stage.')
    return DATA/'drafts'/stage

def path(stage,identity):
    if not isinstance(identity,str) or not re.fullmatch('[0-9a-f]{32}',identity):raise ValueError('Invalid draft ID.')
    return folder(stage)/(identity+'.json')

def _checkpoint(doc,name):
    identity=uuid.uuid4().hex;created=datetime.now(timezone.utc).isoformat()
    name=str(name or '').strip()[:120] or 'Track painting draft'
    meta=dict(id=identity,stage=doc['stage'],name=name,created_at=created,
              revision=fingerprint(doc),painted=len(doc['added']),removed=len(doc['removed']))
    write_atomic(path(doc['stage'],identity),packed(dict(meta,project=doc)))
    return meta

def seed_copy(key, name, painting):
    """Bind a painting to a fresh survey. Original placement IDs remain stable."""
    import project
    blank = project.blank(key)
    doc = dict(painting, stage=key, revision=blank['revision'])
    validate(doc)
    with locked(key) as file:
        if file.exists():
            raise ValueError('The new project already has a painting.')
        write_atomic(file, packed(doc))
        try:
            return _checkpoint(doc, name)
        except Exception:
            file.unlink()
            raise


def copy_original(stage, identity, expected):
    """Start an independent route from a verified working draft, without restoring over it."""
    from imported_track import root, _store
    from stage_protection import original_title, policies
    from free_draw import saved_sketch
    import project
    if not any((stage, identity) == (pin['editor_stage'], pin['draft_id']) for pin in policies().values()):
        raise ValueError('Choose a maintained stage.')
    entry = get(stage, identity)
    if entry['revision'] != expected:
        raise ValueError('The original changed. Reopen Drafts to get the latest version.')
    original = project.track(stage)
    source = original.metadata['source']
    sample = read(root()/stage/'sample.json')
    if source.get('kind') == 'contour-sketch/1':
        sample['sketch'] = saved_sketch(stage)
    key = 'lidar-' + uuid.uuid4().hex[:12]
    sample['id'] = key
    title = original_title(entry['name'])[:63] + ' – copy'
    def initialize(key):
        return dict(draft=seed_copy(key, title, entry['project']))
    return _store(key, title, 'full', dict(sample=sample, road=original.road,
                  source_metadata=source, test_window=None), initialize=initialize)


def create(doc,expected,name=None):
    validate(doc)
    with locked(doc['stage']) as file:
        old=current(doc['stage'])
        if fingerprint(old)!=expected:raise ValueError('REVISION_CONFLICT: saved painting changed. Save or reload before making a draft.')
        # Commit the immutable checkpoint before acknowledging its creation.
        meta=_checkpoint(doc,name)
        if file.exists():write_atomic(file.with_suffix('.previous.json'),file.read_bytes())
        write_atomic(file,packed(doc))
    return dict(revision=meta['revision'],draft=meta)

def replace(doc,expected,identity,expected_draft_revision):
    """Update a named draft, keeping its previous contents recoverable."""
    validate(doc)
    from workflow import ACTIVE, listing as jobs
    with locked('__workflows__'):
        if any(j['draft_id']==identity and j['status'] in ACTIVE for j in jobs(stage=doc['stage'],limit=50)):
            raise ValueError('This draft has a build in progress. Wait for it to finish.')
        with locked(doc['stage']) as file:
            old=current(doc['stage'])
            if fingerprint(old)!=expected:raise ValueError('REVISION_CONFLICT: saved painting changed before updating the draft.')
            entry=get(doc['stage'],identity)
            if entry['revision']!=expected_draft_revision:
                raise ValueError('REVISION_CONFLICT: the selected draft changed before it could be overwritten.')
            prior=dict(entry,id=uuid.uuid4().hex,name='Previous version of '+entry['name'],
                       created_at=datetime.now(timezone.utc).isoformat())
            archive=folder(doc['stage'])/'.trash'/(prior['id']+'.json')
            write_atomic(archive,packed(prior))
            meta=dict(entry,id=identity,created_at=datetime.now(timezone.utc).isoformat(),
                      revision=fingerprint(doc),painted=len(doc['added']),removed=len(doc['removed']),project=doc)
            write_atomic(path(doc['stage'],identity),packed(meta))
            if file.exists():write_atomic(file.with_suffix('.previous.json'),file.read_bytes())
            write_atomic(file,packed(doc))
    return dict(revision=meta['revision'],draft={k:v for k,v in meta.items() if k!='project'},recovery_id=prior['id'])

def _summary(file):
    # _checkpoint and replace write a compact JSON object with project last.
    # Only full-document operations such as get() validate the painting.
    with file.open('rb') as stream:
        prefix = stream.read(4096)
        header, marker, _ = prefix.partition(b',"project":{')
        if marker:
            try:
                row = json.loads(header + b'}')
            except ValueError:
                pass
            else:
                if isinstance(row, dict) and tuple(row) == (
                        'id', 'stage', 'name', 'created_at', 'revision', 'painted', 'removed'):
                    return row
        # Older, reordered or pretty-printed documents keep the original reader.
        stream.seek(0)
        entry = json.load(stream)
    return {k: v for k, v in entry.items() if k != 'project'}


def _summaries(directory):
    rows = (_summary(file) for file in directory.glob('*.json'))
    return sorted(rows, key=lambda row: row['created_at'], reverse=True)


def listing(stage,limit=50):
    return _summaries(folder(stage))[:max(1,min(200,int(limit)))]


def browse(*, include_official=False):
    """List draft summaries across routes without constructing any terrain."""
    from project import STAGES, refresh_stages
    from showcases import RETIRED_REVERSE_KEY, catalog
    refresh_stages(STAGES)
    official = {row['key']: row['id'] for row in catalog()}
    from stage_protection import installation_links, installation_link, sketch_target
    installed = installation_links() if include_official else None
    from stage_protection import archived_routes, original_title, policies
    archived = archived_routes()
    protected = policies()
    targets = {v['editor_stage']: k for k,v in protected.items()}
    pins = {(p['editor_stage'], p['draft_id']):p for p in protected.values()}
    rows = []
    for key, stage in STAGES.copy().items():
        if key in archived or key == RETIRED_REVERSE_KEY or (key in official and not include_official):
            continue
        labels = dict(route=stage[0])
        if key in official:
            labels.update(official=True, showcase=official[key],
                          installed=installation_link(installed, key)['installed'])
        elif include_official:
            labels.update(installation=installation_link(installed, targets.get(key, sketch_target(key))))
        rows.extend(dict(row, **labels) for row in listing(key, 200))
    for row in rows:
        pin = pins.get((row['stage'], row['id']))
        if pin:
            row['name'] = original_title(row['name'])
            row['drive_baseline'] = pin['content'][:12]
            row['baseline_edits'] = pin['edit_count']
    return rows

def _read_verified(file, stage, identity):
    """Check the saved snapshot without requiring this editor to open it."""
    entry = read(file)
    doc = entry['project']
    if (entry['stage'] != stage or entry['id'] != identity or
            not isinstance(doc, dict) or doc.get('stage') != stage or
            fingerprint(doc) != entry['revision']):
        raise ValueError('Draft integrity check failed.')
    return entry

def get(stage,identity,*,workspace=None):
    file = path(stage,identity)
    if workspace is not None:
        file = workspace / file.relative_to(DATA)
    entry = _read_verified(file, stage, identity)
    validate(entry['project'])
    return entry

def rename(stage, identity, name):
    name = str(name or '').strip()
    if not name or len(name) > 120 or any(ord(c) < 32 for c in name):
        raise ValueError('Choose a draft name of 1 to 120 characters.')
    with locked(stage):
        entry = get(stage, identity)
        entry['name'] = name
        write_atomic(path(stage, identity), packed(entry))
    return {k:v for k,v in entry.items() if k!='project'}

def trash(stage, identity):
    from stage_protection import policies
    if any((p['editor_stage'], p['draft_id']) == (stage, identity) for p in policies().values()):
        raise ValueError('The working draft is protected. Use Save As for an independent experiment.')
    with locked(stage):
        source=path(stage, identity)
        entry=_read_verified(source, stage, identity)
        target=source.parent/'.trash'/source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():raise ValueError('A deleted draft with this ID already exists.')
        os.rename(source, target)
    return {k:v for k,v in entry.items() if k!='project'}

def trashed(stage):
    return _summaries(folder(stage)/'.trash')

def untrash(stage, identity):
    target=path(stage, identity)
    source=folder(stage)/'.trash'/target.name
    with locked(stage):
        entry=_read_verified(source, stage, identity)
        if target.exists():raise ValueError('This draft already exists.')
        os.rename(source,target)
    return {k:v for k,v in entry.items() if k!='project'}

def delete_trashed(stage, identity):
    """Permanently remove one recovery draft, never an active draft."""
    source=folder(stage)/'.trash'/path(stage,identity).name
    with locked(stage):
        entry=read(source)
        if entry['stage']!=stage or entry['id']!=identity:
            raise ValueError('Draft identity check failed.')
        source.unlink()
    return {k:v for k,v in entry.items() if k!='project'}

def restore(stage,identity,expected):
    entry=get(stage,identity)
    with locked(stage) as file:
        old=current(stage)
        if fingerprint(old)!=expected:raise ValueError('REVISION_CONFLICT: painting changed before opening the draft.')
        recovery=_checkpoint(old,'Recovery before opening '+entry['name'])
        recovery_path=path(stage,recovery['id'])
        archive=folder(stage)/'.trash'/recovery_path.name
        archive.parent.mkdir(parents=True,exist_ok=True)
        os.replace(recovery_path,archive)
        if file.exists():write_atomic(file.with_suffix('.previous.json'),file.read_bytes())
        write_atomic(file,packed(entry['project']))
    return dict(project=entry['project'],revision=entry['revision'],draft={k:v for k,v in entry.items() if k!='project'},recovery=recovery)
