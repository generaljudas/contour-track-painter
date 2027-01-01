"""Small, workspace-local Wizard briefs. Never included in a road or draft export."""
import hashlib
import json
import math
import re

LIMIT = 49152


def _target(scope):
    from painter import DATA
    from project import STAGES
    if not isinstance(scope, dict):
        raise ValueError('Choose a saved road.')
    if set(scope) == {'sketch', 'revision'}:
        from free_draw import read_drawing
        key = scope['sketch']
        if read_drawing(key)['revision'] != scope['revision']:
            raise ValueError('This sketch changed. Reopen it first.')
        name = 'sketch-' + key
    elif set(scope) in ({'stage'}, {'stage', 'draft'}):
        stage = scope['stage']
        if not isinstance(stage, str) or stage not in STAGES:
            raise ValueError('Unknown stage.')
        name = 'stage-' + hashlib.sha256(stage.encode()).hexdigest()
        if 'draft' in scope:
            from drafts import path
            if not path(stage, scope['draft']).is_file():
                raise ValueError('Unknown draft.')
            name += '-' + scope['draft']
    else:
        raise ValueError('Invalid Wizard memory scope.')
    return DATA / 'wizard-memory' / (name + '.json')


def _corner(data):
    """Keep measurements for conversational revisions, never a replayable edit."""
    if not isinstance(data, dict) or set(data) - {'heightAfter'} != {
            'number', 'goal', 'dimension', 'before', 'after', 'peak',
            'bankBefore', 'widthBefore', 'widthAfter'}:
        return False
    goal = data['goal']
    axes = {'percent', 'width', 'widthDelta', 'camber', 'apexShift', 'relief'}
    if (type(data['number']) is not int or not 1 <= data['number'] <= 10000
            or not isinstance(goal, dict) or not isinstance(data['dimension'], str)
            or data['dimension'] not in axes or data['dimension'] not in goal
            or set(goal) - axes - {'part'}
            or goal.get('part', 'entry') not in ('entry', 'exit')):
        return False
    values = [v for k, v in data.items() if k not in ('goal', 'dimension')]
    values.extend(v for k, v in goal.items() if k in axes)
    return all(type(v) in (int, float) and abs(v) <= 30000 and math.isfinite(v) for v in values)


def _validate(records):
    if not isinstance(records, list):
        raise ValueError('Invalid Wizard brief.')
    for row in records:
        if not isinstance(row, dict) or set(row) - {
                'request', 'preference', 'originalBrief', 'measurements', 'feel',
                'drive', 'protect', 'anchor', 'settings', 'corner'}:
            raise ValueError('Invalid Wizard record.')
        for field in ('request', 'preference', 'originalBrief', 'measurements', 'settings'):
            if field in row and not isinstance(row[field], str):
                raise ValueError('Invalid Wizard note.')
        for field in ('drive', 'feel', 'protect', 'anchor'):
            if field in row and not isinstance(row[field], dict):
                raise ValueError('Invalid Wizard setting.')
        if 'corner' in row and not _corner(row['corner']):
            raise ValueError('Invalid corner measurements.')
        if 'feel' in row and (row['feel'].get('zone') not in ('opening', 'middle', 'finish')
                              or not isinstance(row['feel'].get('delta'), (int, float))):
            raise ValueError('Invalid section memory.')
    if sum('preference' not in row for row in records) > 24:
        raise ValueError('Too many recent Wizard edits.')
    return records


def access(params, save=False):
    from painter import write_atomic
    from project_store import locked
    scope = params['scope']
    with locked('__sketches__'):
        path = _target(scope)
        version, records = '', []
        if path.exists():
            if path.stat().st_size > LIMIT:
                raise ValueError('Wizard brief is too large.')
            data = path.read_bytes()
            entry = json.loads(data)
            if not isinstance(entry, dict) or entry.get('format') != 1:
                raise ValueError('Unknown Wizard brief format.')
            # A separately edited sketch may have a newer revision than its notes.
            if entry.get('scope') == scope:
                records = _validate(entry.get('records'))
                version = hashlib.sha256(data).hexdigest()
        if save:
            if version != params.get('expected'):
                raise ValueError('Wizard notes changed elsewhere. Reopen the road first.')
            records = _validate(params['records'])
            if not records:
                path.unlink(missing_ok=True)
                return dict(records=[], version='')
            data = json.dumps(dict(format=1, scope=scope, records=records),
                              separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
            if len(data) > LIMIT:
                raise ValueError('Wizard brief is too large.')
            write_atomic(path, data)
            version = hashlib.sha256(data).hexdigest()
        return dict(records=records, version=version)
