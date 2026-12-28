"""Opt-in local drive baselines. Keep authoring IDs separate from installed routes."""
import hashlib
import json
import re
from pathlib import Path

from scene import fingerprint

NAME = 'stage-protection.json'


def archived_routes():
    """Hide local archive entries from the editor without changing install ownership."""
    from painter import DATA
    path = DATA/'archived-stages.json'
    if not path.exists():
        return set()
    entries = json.loads(path.read_bytes())
    if not isinstance(entries, list) or not all(
            isinstance(key, str) and re.fullmatch('lidar-[0-9a-f]{12}', key) for key in entries):
        raise ValueError('Check the workspace archived-stages.json list of stage IDs.')
    return set(entries)


def original_title(name):
    return name.removesuffix(' · Protected edit')


def policies():
    from painter import DATA
    local, checksum = DATA/NAME, DATA/(NAME+'.sha256')
    if not local.exists() and not checksum.exists():
        return {}
    raw = local.read_bytes()
    if checksum.exists() and hashlib.sha256(raw).hexdigest() != checksum.read_text(encoding='ascii').strip():
        raise ValueError('The workspace drive pins changed. Check the saved stage baselines before continuing.')
    config = json.loads(raw)
    entries = config['stages']
    if config.get('format') != 'contour-stage-protection/1' or not entries:
        raise ValueError('Invalid drive protection configuration.')
    sources = set()
    for key, row in entries.items():
        source = row['editor_stage']
        if (not re.fullmatch('lidar-[0-9a-f]{12}', key)
                or not re.fullmatch('lidar-[0-9a-f]{12}', source)
                or source in sources or (source != key and source in entries)
                or not re.fullmatch('[0-9a-f]{32}', row['draft_id'])
                or not re.fullmatch('[0-9a-f]{16}', row['plan_id'])
                or not all(re.fullmatch('[0-9a-f]{64}', row[n])
                           for n in ('content', 'files', 'camber', 'recipe', 'baseline'))
                or not row['menu_provider'] or not row['edit_count']):
            raise ValueError('Incomplete or ambiguous drive pins.')
        sources.add(source)
    return entries


def target(stage, draft_id=None):
    for key, pin in policies().items():
        if stage in (key, pin['editor_stage']):
            if draft_id is not None and (stage != pin['editor_stage'] or draft_id != pin['draft_id']):
                raise ValueError('This route is protected. Choose Maintain original in Drafts before building.')
            return key
    return stage


def validate_lineage(key, pin, active, plan):
    """Follow the approved plans back to the frozen drive. Never adopt a live mismatch."""
    from painter import DATA, read
    directory = (DATA/'builds').resolve()
    if not active['verified'] or active['menu_provider'] != pin['menu_provider']:
        raise ValueError('The protected menu changed.')
    expected = active['plan_id']
    version = active['version']
    seen = set()
    while True:
        if (expected in seen or plan['plan_id'] != expected or plan['stage'] != key
                or fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16] != expected
                or plan['stage_version'] != version):
            raise ValueError('The protected installation history has changed.')
        seen.add(expected)
        if expected == pin['plan_id']:
            if any(version[n] != pin[n] for n in ('content', 'files', 'camber', 'recipe', 'edit_count')):
                raise ValueError('The installation differs from the protected drive.')
            return
        link = plan.get('protected_parent') or {}
        if link.get('baseline') != pin['plan_id']:
            raise ValueError('This build is outside the protected drive history.')
        prior = Path(plan['previous_metadata']['registration']['source']).resolve(strict=True)
        if prior.parent != directory:
            raise ValueError('The protected parent is outside this workspace.')
        plan = read(prior/'install-plan.json')
        expected = link['plan_id']
        version = plan['stage_version']
        if version['content'] != link['content'] or version['camber'] != link['camber']:
            raise ValueError('The protected parent has changed.')


def verify(key):
    from painter import read
    from camber import Installed
    from stage_version import verify_active
    pin = policies()[key]
    active = verify_active(key)
    parent = Installed(key)
    validate_lineage(key, pin, active, read(parent.source/'install-plan.json'))
    return active


def validate_features(old, new):
    for key in ('surface_trial', 'surface_profile'):
        if key in (old.get('inputs') or {}) and (new.get('inputs') or {}).get(key) != old['inputs'][key]:
            raise ValueError('Protected gravel recipe changed: '+key)
    # A camber edit may change the profile. A repaint may add scenery.
    # Neither operation may silently change the protected road or ground recipe.
    for attr in ('route', 'road', 'writers', 'extension_m', 'lighting', 'survey',
                 'surround', 'sand_lighting', 'dune_fade', 'gravel_sections'):
        if new[attr] != old[attr]:
            raise ValueError('Protected stage setting changed: '+attr)
    if (not new['edit_count'] or not new['scenery'] or not new['verge_fit']
            or new['bank_contact'] != 2 or new['contact'] != 2 or new['gravel_sections'] != [0]
            or new['writers'].get('gravel_uv') != 2 or not new['placements']
            or new['placements'] < old['placements']
            or new['lighting'] != dict(precomputed_sun=False, sky_isolated=True)
            or new['sand_lighting'] != 2 or new['surround'] != 'imperial_360'
            or new['dune_fade'] != 1 or not new['survey']):
        raise ValueError('The build would drop a protected camber, lighting, terrain or foliage fix.')


def check_saved_painting(pin, inputs):
    from drafts import _read_verified, path
    stage, identity = pin['editor_stage'], pin['draft_id']
    draft = _read_verified(path(stage, identity), stage, identity)
    if inputs['source'] != stage or inputs['painting'] != draft['revision']:
        raise ValueError('The protected draft changed after this build. Build the latest save before installing.')


def review(audit):
    from stage_version import describe
    from camber import Installed
    key = audit['stage']
    if target(key) != key:
        raise ValueError('This authoring copy cannot replace a protected route. Choose Maintain original in Drafts.')
    pin = policies().get(key)
    if not pin:
        return None
    active = verify(key)
    old, new = active['version'], describe(audit)
    validate_features(old, new)
    if audit.get('repaint'):
        check_saved_painting(pin, new['inputs'])
    parent = Installed(key)
    horizon = audit['horizon']
    if (audit.get('reverse') or audit.get('test_window') or audit.get('omitted_placement_ids')
            or audit['camber']['scenery']['counts'].get('unresolved')
            or audit['ground_style']['transition']['nominal_blend_m'] !=
                parent.audit['ground_style']['transition']['nominal_blend_m']
            or horizon['dune_scale'] != 3.2 or not horizon['wind_ripples']
            or horizon['precomputed_sun_shadows']
            or any(new['inputs'].get(k) != old['inputs'][k]
                   for k in ('habitat_version', 'fill_profile', 'imperial_survey_sha256', 'resolved_road'))
            or (not audit.get('repaint') and new['painting'] != old['painting'])):
        raise ValueError('The protected painting, foliage or dune recipe has changed.')
    return dict(baseline=pin['plan_id'], plan_id=active['plan_id'], content=old['content'],
                camber=old['camber'], edit_count=old['edit_count'])


def confirm(plan, code):
    parent = plan.get('protected_parent')
    if parent and code != parent['content'][:12]:
        raise ValueError('Enter the current 12-character build ID to replace this protected drive.')


def check_apply(plan, audit, code):
    if plan.get('protected_parent') != review(audit):
        raise ValueError('Protected drive changed. Rebuild from the current working draft.')
    confirm(plan, code)


def block_restore(stage):
    if target(stage) in policies():
        raise ValueError('Protected drive. Use its reviewed recovery procedure before restoring an older build.')
