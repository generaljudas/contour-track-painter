"""Edit the mounted road, independently of painting drafts and showcase recipes."""
import hashlib
import shutil
import time
import uuid
from pathlib import Path

import camber_geometry as geometry
from painter import DATA, packed, read, write_atomic
from deployment import RECEIPT, digest
from host import FORWARD
from new_stage_install import _container, _identity, _stem_role, EXTENSIONS
from project_store import locked
from scene import fingerprint
from stage_management import registry


def sha(data):
    return hashlib.sha256(data).hexdigest()


def list_roads():
    items = []
    for key, row in registry()['stages'].items():
        if row.get('state') == 'installed' and Path(row['workspace']).resolve() == DATA:
            try:
                parent = Installed(key)
            except (ValueError, KeyError, OSError):
                continue
            items.append(dict(stage=key, title=row['title'], length=parent.gates[-1]-parent.gates[0]))
    return sorted(items, key=lambda row: row['title'].casefold())


class Installed:
    def __init__(self, stage):
        _identity(stage)
        row = registry()['stages'].get(stage, {})
        if row.get('state') != 'installed' or Path(row['owner']) != RECEIPT:
            raise ValueError('Choose a managed installation in this workspace.')
        source = Path(row['source']).resolve(strict=True)
        if source.parent != (DATA/'builds').resolve():
            raise ValueError('The installed build is outside this workspace.')
        plan = read(source/'install-plan.json')
        if (plan['stage'] != stage or plan['source'] != str(source)
                or plan['plan_id'] != fingerprint({k:v for k,v in plan.items() if k != 'plan_id'})[:16]
                or digest(source/'audit.json') != plan['audit_sha256']
                or read(source/'installation.json')['plan_id'] != plan['plan_id']):
            raise ValueError('The installed build receipt changed.')
        audit = read(source/'audit.json')
        if (audit['stage'] != stage or audit['level'] != row['level'] or audit.get('reverse')
                or audit.get('test_window') or (audit.get('ground_style') or {}).get('style') != 'continuous-dirt-v1'):
            raise ValueError('Camber requires a full Forward road with continuous dirt.')
        self.stems = {role:stem for stem,role in audit['container_roles'].items() if role in ('paint','world')}
        owner = read(RECEIPT)
        self.files = {}
        for role in ('world', 'paint'):
            stem = self.stems[role]
            _stem_role(stage, stem, role)
            for ext in EXTENSIONS:
                name = stem+ext
                rec = row['files'][name]
                if (owner['files'].get(name) != rec['sha256'] or rec['sha256'] != audit['file_hashes'][name]
                        or Path(owner['destination']) != Path(row['destination'])):
                    raise ValueError('Installed files do not match this build.')
                self.files[name] = rec
        self.mods = Path(row['destination'])
        self.source, self.audit = source, audit
        self.token = fingerprint([plan['plan_id'], self.files])
        self.stage = stage
        self.gates = audit['timing_gates_m']
        self.forward = 'acr/Content/Levels/'+audit['level']+'/_Generated_/'+FORWARD+'.umap'
        self.baked = next((p for p in audit['container_chunks'][self.stems['world']]
                           if p.endswith('BakedData.uasset')), None)
        if not self.baked or len(self.gates) != 4:
            raise ValueError('Missing collision or timing data.')
        self.installed = audit.get('camber', {}).get('edits', [])
        self.repair = bool(self.installed and 'scenery' not in audit['camber'])
        self.file = DATA/'camber'/stage/(self.token+'.json')

    def archive(self, role):
        return _container(self.mods/(self.stems[role]+'.utoc'))

    def original(self, role, path, archive):
        label = 'collision' if path == self.baked else role
        if 'camber' in self.audit:
            raw = (self.source/('original-'+label+'.bin')).read_bytes()
            expected = self.audit['camber']['original'][label]
        else:
            raw = archive.read(path)
            expected = self.audit['container_chunks'][self.stems[role]][path]
        if sha(raw) != expected:
            raise ValueError('The original road data changed. Reopen the installed stage.')
        return label, raw

    def road(self):
        _, raw = self.original('world', self.forward, self.archive('world'))
        return geometry.corridor(raw)

    def draft(self):
        return read(self.file) if self.file.exists() else dict(parent=self.token, edits=self.installed)

    def open(self):
        rows, stations = self.road()
        draft = self.draft()
        return dict(stage=self.stage, title=self.audit['title'], parent=self.token, revision=fingerprint(draft),
                    edits=draft['edits'], installed=self.installed, repair=self.repair, length=self.gates[-1]-self.gates[0],
                    stations=(stations-self.gates[0]).round(4).tolist(), rows=rows.round(5).tolist())

    def save(self, revision, edits):
        _, stations = self.road()
        geometry.profile(stations, edits, self.gates)
        with locked('__workflows__'):
            previous = self.draft()
            if fingerprint(previous) != revision:
                raise ValueError('This camber draft changed. Reopen it before saving.')
            draft = dict(parent=self.token, edits=edits)
            if self.file.exists() and draft != previous:
                write_atomic(self.file.with_suffix('.previous.json'), packed(previous))
            write_atomic(self.file, packed(draft))
        return dict(revision=fingerprint(draft))

    def start(self, revision):
        import workflow
        with locked('__workflows__'):
            workflow._idle()
            draft = self.draft()
            if fingerprint(draft) != revision or (draft['edits'] == self.installed and not self.repair):
                raise ValueError('Save a changed camber draft before building.')
            identity = uuid.uuid4().hex
            workflow.emit(identity, id=identity, stage=self.stage, draft_id='camber', camber=draft,
                          revision=revision, draft_name=self.audit['title'], build_workspace=str(DATA),
                          created_at=time.time(), status='queued', message='Preparing installed road.')
            try:
                workflow.spawn(identity, 'build')
            except Exception as exc:
                workflow.emit(identity, status='error', message=str(exc))
                raise
            return workflow.status(identity)


def dispatch(method, p):
    if method == 'camber.list':
        return list_roads()
    parent = Installed(p['stage'])
    if method == 'camber.open':
        return parent.open()
    if parent.token != p['parent']:
        raise ValueError('The installed stage changed. Reopen it before continuing.')
    if method == 'camber.save':
        return parent.save(p['revision'], p['edits'])
    if method == 'camber.build':
        return parent.start(p['revision'])
    raise ValueError('Unknown camber action.')


def clone(archive, destination, original_pak, hashes, patches, scenery=None):
    """Keep package IDs, ordering, dependencies and every unrelated chunk intact."""
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import (ChunkIn, container_header_chunk_id,
                                              retarget_container_header, write_container)
    cid = name_hash(destination.name)
    if set(archive.files) != hashes.keys() or len(archive.chunk_ids) != len(hashes)+1:
        raise ValueError('Unexpected source package inventory.')
    header = archive.read_entry(archive.chunk_index[container_header_chunk_id(archive.container_id)])
    updated = dict(hashes)

    def chunks():
        for path, index in sorted(archive.files.items(), key=lambda entry: entry[1]):
            data = archive.read_entry(index)
            if sha(data) != hashes[path]:
                raise ValueError('Installed package changed during build.')
            if path in patches:
                data = patches[path]
                updated[path] = sha(data)
            elif scenery:
                data = scenery(path, data)
                updated[path] = sha(data)
            yield ChunkIn(archive.chunk_ids[index], data, path)
        yield ChunkIn(container_header_chunk_id(cid), retarget_container_header(header, cid))

    write_container(str(destination), cid, chunks(), original_pak.read_bytes())
    return updated


def build(record, directory, progress):
    from build_modes import next_stem
    from menu_swap import require_file
    from new_stage_cook import writers

    parent = Installed(record['stage'])
    draft = record['camber']
    if parent.token != draft['parent'] or fingerprint(draft) != record['revision']:
        raise ValueError('The installed stage or frozen draft changed. Reopen Camber in 3D.')
    progress('Verifying the installed road, collision and scenery.')
    for name, rec in parent.files.items():
        require_file(parent.mods/name, rec)
    paint = next_stem(parent.stage)
    world = parent.stems['world'][:-12] + record['id'][:8] + '_9_P'
    roles = {world:'world', paint:'paint'}
    result = fit_archives(parent, draft['edits'], roles, directory, progress)
    result['camber'].update(draft)
    prior = parent.audit
    shutil.copyfile(parent.source/'project.trackpaint.json', directory/'project.trackpaint.json')
    return dict(stage=parent.stage, new_stage=True, level=prior['level'], title=prior['title'], reverse=False,
                game_build=prior['game_build'], revision=prior['revision'], project_sha256=prior['project_sha256'],
                providers=[], representation=prior['representation'], timing_gates_m=parent.gates,
                menu_tables_changed=0, ground_style=prior['ground_style'], writers=writers(),
                **result)


def fit_archives(parent, edits, roles, directory, progress):
    """Apply a checked profile to road geometry, physics and attached scenery."""
    rows, stations = parent.road()
    import camber_scenery
    angles, widths = geometry.profile(stations, edits, parent.gates, widths=True)
    change = geometry.Surface(rows, geometry.displacements(rows, angles, widths)) if angles.any() else None
    prior = parent.audit
    original, counts, chunks, hashes = {}, {}, {}, {}
    error = 0.
    for stem, role in roles.items():
        progress('Checking road and tyre contact.' if role == 'world' else 'Fitting scenery, spectators and tape to the banked ground.')
        old = parent.archive(role)
        if change:
            geometry.check_physics(old.read('acr/Content/Levels/'+prior['level']+'.umap'), change)
        source = parent.stems[role]
        patches = {}
        for path in ([parent.forward, parent.baked] if role == 'world' else [parent.forward]):
            label, raw = parent.original(role, path, old)
            original[label] = sha(raw)
            (directory/('original-'+label+'.bin')).write_bytes(raw)
            if change:
                patch = geometry.collision if label == 'collision' else geometry.visual
                raw, counts[label] = patch(raw, change)
            if label == 'world':
                after, _ = geometry.corridor(raw)
                error = geometry.verify_relief(rows, after, angles)
            patches[path] = raw
        def copy_archive(scenery=None):
            return clone(old, directory/stem, parent.mods/(source+'.pak'),
                         prior['container_chunks'][source], patches, scenery)
        if role == 'paint':
            chunks[stem], report = camber_scenery.transfer(parent, directory, change, copy_archive)
        else:
            chunks[stem] = copy_archive()
        for ext in EXTENSIONS:
            hashes[stem+ext] = digest(directory/(stem+ext))
    return dict(files=list(hashes), file_hashes=hashes, container_roles=roles, container_chunks=chunks,
                camber=dict(edits=edits, original=original, scenery=report, vertices=counts,
                            max_relief_error_m=error))
