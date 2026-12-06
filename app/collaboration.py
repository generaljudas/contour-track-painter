"""Portable authoring snapshots and explicit three-way painting merges.

Files contain authoring data only. They never build, execute code or install.
"""
import copy
import hashlib
import json
import math
import re
from pathlib import Path

FORMAT = 'contour-collaboration/1'
MAX_BYTES = 64 * 1024**2
MISSING = object()


def fingerprint(value):
    # JSON passes through JavaScript and the C# bridge: 1.0 becomes 1, and
    # negative zero becomes zero. Hash numeric values rather than their spelling.
    def normalized(item):
        if isinstance(item, float):
            if not math.isfinite(item):raise ValueError('Shared numbers must be finite.')
            return int(item) if item.is_integer() else item
        if isinstance(item, list):return [normalized(v) for v in item]
        if isinstance(item, dict):return {k:normalized(v) for k,v in item.items()}
        return item
    return hashlib.sha256(json.dumps(normalized(value), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _project(doc):
    if not isinstance(doc, dict) or doc.get('format') != 'elatia-painter/1':
        raise ValueError('This is not a Contour painting snapshot.')
    if set(doc) - {'format', 'stage', 'revision', 'added', 'removed', 'far_away', 'road_texture_width_m'}:
        raise ValueError('The shared painting has unsupported fields. Use compatible Contour versions.')
    if not isinstance(doc.get('added'), list) or not isinstance(doc.get('removed'), list) or len(doc['added']) > 100000:
        raise ValueError('Shared painting is malformed or too large.')
    ids = [p.get('id') for p in doc['added'] if isinstance(p, dict)]
    if len(ids) != len(doc['added']) or any(not isinstance(i, str) or not 1 <= len(i) <= 100 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Shared painting has invalid or duplicate placement IDs.')
    if any(not isinstance(i, str) for i in doc['removed']) or len(set(doc['removed'])) != len(doc['removed']):
        raise ValueError('Shared painting has invalid removal IDs.')
    fingerprint(doc)  # rejects NaN/Infinity as well as non-JSON payloads
    return doc


def merge(base, mine, theirs, choices=None):
    """Pure three-way merge. Unresolved conflicts keep both proposals in review."""
    for doc in (base, mine, theirs):
        _project(doc)
    for key in ('format', 'stage', 'revision'):
        if len({doc.get(key) for doc in (base, mine, theirs)}) != 1:
            raise ValueError('The paintings use different tracks or baseline revisions.')
    choices = choices or {}
    conflicts = []

    def choose(key, before, local, incoming):
        if local == incoming or incoming == before:
            return local
        if local == before:
            return incoming
        selected = choices.get(key)
        if selected not in (None, 'mine', 'incoming'):
            raise ValueError('Unknown conflict choice.')
        if selected:
            return local if selected == 'mine' else incoming
        conflicts.append(dict(id=key, mine=None if local is MISSING else local,
                              incoming=None if incoming is MISSING else incoming,
                              deletion=local is MISSING or incoming is MISSING))
        return local

    result = {k: mine[k] for k in ('format', 'stage', 'revision')}
    maps = [{p['id']: p for p in doc['added']} for doc in (base, mine, theirs)]
    items = []
    for identity in sorted(set().union(*[set(m) for m in maps])):
        item = choose('placement:'+identity, *[m.get(identity, MISSING) for m in maps])
        if item is not MISSING:
            items.append(copy.deepcopy(item))
    result['added'] = items
    # Removal is a boolean operation on immutable baseline objects.
    removed = [set(doc['removed']) for doc in (base, mine, theirs)]
    result['removed'] = sorted(i for i in set().union(*removed)
                               if choose('remove:'+i, *[i in values for values in removed]))
    for key in ('far_away', 'road_texture_width_m'):
        value = choose('setting:'+key, *[doc.get(key, None) for doc in (base, mine, theirs)])
        if value is not None:
            result[key] = copy.deepcopy(value)
    return dict(project=result, conflicts=conflicts, summary=dict(
        mine=len(mine['added']), incoming=len(theirs['added']), combined=len(items),
        added=len(set(maps[2])-set(maps[1])), removed=len(set(maps[1])-set(p['id'] for p in items))))


def baseline(stage):
    from project import track, read
    from imported_track import is_imported
    t = track(stage)
    descriptor = dict(stage=stage, revision=t.revision, road_sha256=fingerprint(t.road),
                      originals_sha256=fingerprint(t.instances))
    data = None
    if is_imported(stage):
        metadata = copy.deepcopy(t.metadata)
        metadata.pop('collaboration_revision', None)
        # Export source metadata/credits, never workstation file paths.
        if any(k in metadata.get('source', {}) for k in ('path', 'original_path')):
            raise ValueError('Remove private source paths before exporting this project.')
        sample = read(t.folder/'sample.json')
        descriptor.update(source_sha256=metadata['source']['sha256'],
                          source=fingerprint(metadata['source']), sample_sha256=fingerprint(sample),
                          metadata_sha256=fingerprint(metadata),
                          environment=metadata['environment'], test_window=metadata.get('test_window'))
        data = dict(metadata=metadata, road=t.road, sample=sample)
    return descriptor, data


def _folder(stage):
    from painter import DATA
    if not isinstance(stage, str) or not re.fullmatch(r'(?:lidar-[0-9a-f]{12}|ajo|elatia)', stage):
        raise ValueError('Invalid shared project identifier.')
    return DATA/'collaboration'/stage


def _pack_id(bundle):
    return fingerprint({k: bundle[k] for k in ('format', 'baseline', 'base', 'project')})


def inspect(bundle):
    if not isinstance(bundle, dict) or bundle.get('format') != FORMAT:
        raise ValueError('Choose a Contour shared-project file.')
    if len(json.dumps(bundle, allow_nan=False).encode()) > MAX_BYTES:
        raise ValueError('Shared project exceeds the 64 MiB limit.')
    if set(bundle) != {'format', 'id', 'baseline', 'track', 'base', 'project', 'author'}:
        raise ValueError('Shared project has unsupported fields.')
    if bundle['id'] != _pack_id(bundle):
        raise ValueError('Shared project integrity check failed.')
    _project(bundle['base']);_project(bundle['project'])
    descriptor = bundle['baseline'];stage = descriptor['stage']
    _folder(stage)
    if any(doc['stage'] != stage or doc['revision'] != descriptor['revision'] for doc in (bundle['base'], bundle['project'])):
        raise ValueError('Shared painting does not match its track baseline.')
    if not isinstance(bundle['author'], str) or len(bundle['author']) > 80:
        raise ValueError('Invalid contributor name.')
    from imported_track import is_imported
    data = bundle['track']
    if is_imported(stage):
        if not isinstance(data, dict) or set(data) != {'metadata', 'road', 'sample'}:
            raise ValueError('The shared track is missing its survey/road authoring data.')
        metadata = data['metadata']
        if (metadata.get('format') != 'contour-lidar-stage/1' or metadata.get('key') != stage
                or metadata.get('level') != 'ContourLidar'+stage[6:]
                or metadata.get('environment') != 'elatia-gravel-alpha'
                or metadata.get('mode') not in ('test', 'full')
                or 'collaboration_revision' in metadata):
            raise ValueError('Shared track metadata is incompatible.')
        if (fingerprint(data['road']) != descriptor['road_sha256']
                or fingerprint(metadata) != descriptor['metadata_sha256']
                or fingerprint(data['sample']) != descriptor['sample_sha256']
                or fingerprint(metadata['source']) != descriptor['source']
                or metadata['source']['sha256'] != descriptor['source_sha256']
                or metadata.get('test_window') != descriptor['test_window']):
            raise ValueError('The shared survey, road or terrain changed.')
    elif data is not None:
        raise ValueError('Prepared stages must use their existing matching installation.')
    from project import STAGES
    from imported_track import refresh
    refresh(STAGES)
    exists = stage in STAGES
    if exists and baseline(stage)[0] != descriptor:
        raise ValueError('Different track, survey, road or baseline. The projects cannot be combined.')
    anchor=_folder(stage)/'base.json'
    if exists and anchor.is_file():
        from painter import read
        if fingerprint(read(anchor)['project'])!=fingerprint(bundle['base']):
            raise ValueError('Different sharing checkpoint. Start from the same shared project file before combining.')
    return dict(stage=stage, name=(data['metadata']['name'] if data else stage),
                existing=exists, author=bundle['author'], painted=len(bundle['project']['added']),
                shared_id=bundle['id'],needs_join=exists and not anchor.is_file())


def export(project, author=''):
    from project import validate, read, blank
    from painter import packed, write_atomic
    from project_store import locked
    validate(project)
    descriptor, data = baseline(project['stage'])
    with locked(project['stage']):
        file = _folder(project['stage'])/'base.json'
        if file.is_file():
            anchor = read(file)
            if anchor['baseline'] != descriptor:
                raise ValueError('The sharing baseline changed. Start a new compatible project.')
            base = anchor['project']
        else:
            # An imported track begins with an empty painting. Using that stable
            # base lets separately exported drafts from this track blend directly.
            base = blank(project['stage'])
            write_atomic(file, packed(dict(baseline=descriptor, project=base)))
    bundle = dict(format=FORMAT, baseline=descriptor, track=data, base=base,
                  project=copy.deepcopy(project), author=str(author).strip()[:80])
    bundle['id'] = _pack_id(bundle)
    inspect(bundle)
    return bundle


def open_target(bundle, expected_revision=None):
    """Open the selected target, retaining any prior painting as a recovery draft."""
    from project_store import locked, current
    from painter import packed, write_atomic, project_path
    from drafts import _checkpoint
    from scene import fingerprint as saved_revision
    info = inspect(bundle)
    if info['existing']:
        with locked(info['stage']) as file:
            old = current(info['stage'])
            if fingerprint(old) != fingerprint(bundle['project']):
                if expected_revision is None or saved_revision(old) != expected_revision:
                    raise ValueError('The saved painting changed. Open the target track first, then review the blend again.')
                _checkpoint(old, 'Recovery before opening target draft')
                if file.exists():write_atomic(file.with_suffix('.previous.json'),file.read_bytes())
                write_atomic(project_path(info['stage']),packed(bundle['project']))
    return open_shared(bundle)


def open_shared(bundle):
    info = inspect(bundle)
    if info['existing']:
        if info['needs_join']:
            from project_store import locked,current
            from painter import write_atomic,packed
            with locked(info['stage']):
                local=current(info['stage'])
                if fingerprint(local) not in (fingerprint(bundle['base']),fingerprint(bundle['project'])):
                    raise ValueError('This local painting has no common sharing checkpoint. Export it for safekeeping, then open the original shared project in a separate workspace.')
                write_atomic(_folder(info['stage'])/'base.json',packed(dict(baseline=bundle['baseline'],project=bundle['base'])))
        return info  # opening never replaces existing work
    from imported_track import root, refresh
    from project import STAGES, track, validate
    from painter import packed, write_atomic, project_path
    from project_store import locked
    stage = info['stage'];data = bundle['track']
    if data is None:
        raise ValueError('Install/open the same prepared track before combining this work.')
    directory = root()/stage
    with locked(stage, allow_new=True):
        if directory.exists():
            raise ValueError('This project was opened concurrently. Reopen the file to inspect it.')
        directory.mkdir(parents=True)
        try:
            metadata = dict(data['metadata'], collaboration_revision=bundle['baseline']['revision'])
            for name, value in [('stage.json', metadata), ('road.json', data['road']), ('sample.json', data['sample'])]:
                write_atomic(directory/name, packed(value))
            refresh(STAGES);track.cache_clear()
            validate(bundle['project'])
            write_atomic(_folder(stage)/'base.json', packed(dict(baseline=bundle['baseline'], project=bundle['base'])))
            write_atomic(project_path(stage), packed(bundle['project']))
        except Exception:
            # Only remove files created by this attempted import, never existing work.
            for name in ('stage.json', 'road.json', 'sample.json'):
                (directory/name).unlink(missing_ok=True)
            directory.rmdir();STAGES.pop(stage, None);track.cache_clear()
            raise
    return dict(info, existing=True)


def preview(bundle, project, choices=None):
    info = inspect(bundle)
    if not info['existing'] or project['stage'] != info['stage']:
        raise ValueError('Open this same shared track before combining work.')
    if info['needs_join']:
        raise ValueError('Open the original shared project checkpoint before combining work.')
    from project import validate
    from painter import read
    validate(project);validate(bundle['base']);validate(bundle['project'])
    applied = _folder(info['stage'])/'accepted'/ (bundle['id']+'.json')
    if applied.is_file():
        return dict(project=project, conflicts=[], summary=dict(combined=len(project['added'])), already_imported=True)
    result = merge(bundle['base'], project, bundle['project'], choices)
    validate(result['project'])
    positions={}
    overlaps=0
    for item in result['project']['added']:
        key=(item['asset'], round(item['x']*10), round(item['y']*10))
        if key in positions:overlaps+=1
        positions[key]=item['id']
    result['overlaps']=overlaps
    return dict(result, already_imported=False)


def recover_pending(stage):
    from painter import read, packed, write_atomic, project_path
    pending=_folder(stage)/'pending.json'
    if not pending.is_file():return
    transaction=read(pending)
    file=project_path(stage)
    actual=fingerprint(read(file)) if file.exists() else None
    if actual not in (transaction['before'],transaction['after']):
        raise ValueError('A combine transaction needs recovery; the saved painting changed unexpectedly.')
    if actual!=transaction['after']:write_atomic(file,packed(transaction['project']))
    record=transaction['record']
    write_atomic(_folder(stage)/'accepted'/(record['id']+'.json'),packed(record))
    pending.unlink()


def apply(bundle, expected_revision, choices=None):
    from project_store import locked, current
    from scene import fingerprint as saved_revision
    from painter import packed, write_atomic, project_path
    from drafts import _checkpoint
    info = inspect(bundle)
    with locked(info['stage']):
        old = current(info['stage'])
        if saved_revision(old) != expected_revision:
            raise ValueError('REVISION_CONFLICT: the painting changed since review. Review the combine again.')
        result = preview(bundle, old, choices)
        if result['conflicts']:
            raise ValueError('Resolve every overlapping edit before combining.')
        if result['already_imported']:
            return dict(result, revision=saved_revision(old), recovery=None)
        recovery = _checkpoint(old, 'Recovery before combining '+(bundle['author'] or 'shared work'))
        file = project_path(info['stage'])
        if file.exists():
            write_atomic(file.with_suffix('.previous.json'), file.read_bytes())
        else:
            write_atomic(file,packed(old))
        record=dict(id=bundle['id'], author=bundle['author'], recovery=recovery['id'], revision=fingerprint(result['project']))
        write_atomic(_folder(info['stage'])/'pending.json',packed(dict(before=fingerprint(old),
                     after=record['revision'],project=result['project'],record=record)))
        recover_pending(info['stage'])
        return dict(result, revision=saved_revision(result['project']), recovery=recovery)
