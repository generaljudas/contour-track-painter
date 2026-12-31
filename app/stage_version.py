"""Identity of an imported stage independent of its menu or ZIP wrapper."""
from pathlib import Path

from scene import fingerprint


def describe(audit):
    roles = {role: stem for stem, role in audit['container_roles'].items()
             if role in ('world', 'paint')}
    if set(roles) != {'world', 'paint'}:
        raise ValueError('A stage version needs both the road and the painting.')
    private = {role: audit['container_chunks'][stem] for role, stem in roles.items()}
    members = {name: sha for name, sha in audit['file_hashes'].items()
               if Path(name).stem in roles.values()}
    if len(members) != 6:
        raise ValueError('Incomplete stage version.')
    route = dict(stage=audit['stage'], level=audit['level'], game=audit['game_build'],
                 reverse=bool(audit.get('reverse')), gates=audit.get('timing_gates_m'))
    bank = audit.get('camber', {})
    edits = bank.get('edits')
    ground = audit.get('ground_style') or {}
    contact = (bank.get('scenery') or {}).get('contact_version')
    horizon = audit.get('horizon') or {}
    recipe = dict(route=route, road=audit['revision'], painting=audit.get('project_sha256'),
                  camber=fingerprint(edits) if edits is not None else None,
                  writers=audit.get('writers'), inputs=audit.get('build_inputs'),
                  bank_contact=contact, verge_fit=bank.get('verge_fit'))
    return dict(schema=1, route=route, recipe=fingerprint(recipe),
                content=fingerprint([route, private]), files=fingerprint(members),
                road=recipe['road'], painting=recipe['painting'], camber=recipe['camber'],
                edit_count=len(edits) if edits is not None else None,
                scenery=bool(bank.get('scenery')), verge_fit=bank.get('verge_fit'),
                bank_contact=contact, placements=audit.get('painted_instances'),
                contact=(audit.get('ground_contact') or {}).get('version'),
                lighting=audit.get('lighting'), surround=horizon.get('preset'),
                sand_lighting=horizon.get('sand_lighting'), dune_fade=horizon.get('fade_version'),
                survey=horizon.get('source_sha256'),
                gravel_sections=[s['section'] for s in ground.get('gravel_uv', {}).get('sections', [])],
                extension_m=ground.get('transition', {}).get('extra_width_per_side_m'),
                writers=recipe['writers'], inputs=recipe['inputs'])


def guard(parent, audit):
    """A replacement must carry the selected installation's saved camber."""
    saved = parent.draft()
    candidate = audit.get('camber')
    if candidate is None:
        if parent.installed or saved['edits']:
            raise ValueError('This painting would lose saved or installed camber. Rebuild with the saved profile.')
        return
    if (audit['stage'] != parent.stage or audit['level'] != parent.audit['level']
            or audit.get('reverse') or audit.get('timing_gates_m') != parent.gates
            or candidate['parent'] != parent.token or saved['parent'] != parent.token
            or saved['edits'] != candidate['edits']):
        raise ValueError('The route or saved camber changed. Review and rebuild this stage.')
    if audit.get('repaint') and (candidate['edits'] != parent.installed
            or audit['build_inputs']['parent_plan'] != parent.plan_id
            or audit['build_inputs']['parent'] != describe(parent.audit)['content']):
        raise ValueError('Install the selected camber first, then refresh the painting.')


def check_replacement(audit, previous):
    from camber import Installed
    from project import read

    bank = audit.get('camber', {})
    if 'draft_revision' in bank:
        if (not bank.get('original') or not bank.get('scenery')
                or not bank['draft_revision'] or bank['draft_revision'] != audit.get('project_sha256')
                or 'parent' in bank or audit.get('reverse') or audit.get('test_window')
                or set(audit['container_roles'].values()) != {'world', 'paint', 'menu'}):
            raise ValueError('A draft bank requires the complete saved Forward build.')
        if previous and previous.get('state') == 'installed':
            parent = Installed(audit['stage'])
            if (parent.audit['revision'] != audit['revision'] or parent.gates != audit['timing_gates_m']
                    or parent.audit['level'] != audit['level'] or parent.draft()['edits'] != parent.installed):
                raise ValueError('The installed road or its separate camber save differs. Reconcile it first.')
            if parent.installed and parent.installed != bank['edits']:
                return len(parent.installed)
        return
    if not previous or previous.get('state') != 'installed':
        if 'camber' in audit:
            raise ValueError('The original installation is missing.')
        return
    if 'camber' in audit:
        guard(Installed(audit['stage']), audit)
        return
    # Driver installations may be in another workspace and have only a
    # placeholder painting. Do not treat missing source as an empty edit list.
    source = Path(previous['source'])
    if not (source/'audit.json').is_file():
        raise ValueError('Cannot verify the previous stage. Restore its build records first.')
    prior = read(source/'audit.json')
    if prior.get('camber', {}).get('edits'):
        raise ValueError('This replacement would discard installed camber.')
    if (prior.get('ground_style') or {}).get('style') == 'continuous-dirt-v1' and not (
            prior.get('reverse') or prior.get('test_window')):
        guard(Installed(audit['stage']), audit)


def verify_recovery(source, audit):
    """A good mounted archive is insufficient for a second, reversible edit."""
    from deployment import digest
    bank = audit.get('camber') or {}
    if not bank.get('original'):
        return
    backups = {'original-'+label+'.bin':bank['original'][label] for label in ('world','collision','paint')}
    if bank.get('scenery'):
        backups['original-scenery.zip'] = bank['scenery']['sha256']
    for name, expected in backups.items():
        file = source/name
        if file.is_symlink() or not file.is_file() or digest(file) != expected:
            raise ValueError('Missing or changed camber recovery file: '+name)


def verify_active(stage):
    """Reconstruct identity from registry, receipt, audit and live private files."""
    from deployment import digest
    from project import read
    from stage_management import registry
    from new_stage_install import _catalog_path

    row = registry()['stages'][stage]
    if row['state'] != 'installed':
        raise ValueError('Stage is not installed.')
    src, mods = Path(row['source']), Path(row['destination'])
    plan = read(src/'install-plan.json')
    receipt = read(src/'installation.json')
    owner = read(Path(row['owner']))
    if (row['stage'] != stage or plan['stage'] != stage or row['level'] != plan['level']
            or row['build'] != plan['build'] or Path(plan['destination']) != mods
            or Path(plan['physical_destination']) != mods.resolve()
            or Path(plan['source']) != src or Path(owner['destination']) != mods
            or plan['plan_id'] != fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16]
            or plan['plan_id'] != receipt['plan_id'] or receipt['state'] != 'installed'
            or digest(src/'audit.json') != plan['audit_sha256']):
        raise ValueError('Inconsistent active stage receipts.')
    audit = read(src/'audit.json')
    verify_recovery(src, audit)
    version = describe(audit)
    if (version['route']['stage'] != stage or version['route']['level'] != row['level']
            or audit['game_build'] != row['build']
            or ('snapshot_sha256' in plan and digest(src/'project.trackpaint.json') != plan['snapshot_sha256'])
            or plan.get('stage_version', version) != version
            or receipt.get('stage_version') != plan.get('stage_version')):
        raise ValueError('Stage version differs from the approved build.')
    checked = {}
    for name, rec in row['files'].items():
        if (Path(name).name != name or (mods/name).is_symlink()
                or rec != receipt['stage_files'][name] or owner['files'].get(name) != rec['sha256']
                or digest(mods/name) != rec['sha256']):
            raise ValueError('Installed stage file missing or changed: '+name)
        checked[name] = rec['sha256']
    if fingerprint(checked) != version['files']:
        raise ValueError('The installed private file set has changed.')
    catalog = _catalog_path(stage)
    provider = None
    if catalog and catalog.is_file():
        descriptor = read(catalog)
        provider = descriptor['provider']
        if (Path(provider).name != provider or not provider.endswith('.utoc')
                or descriptor['build'] != row['build']
                or not any(item['world'] == row['level'] for item in descriptor['stages'])
                or (mods/provider).is_symlink() or digest(mods/provider) != descriptor['sha256']):
            raise ValueError('The Quick Drive menu no longer matches this stage.')
    return dict(title=row['title'], plan_id=plan['plan_id'], version=version, verified=True,
                menu_provider=provider)
