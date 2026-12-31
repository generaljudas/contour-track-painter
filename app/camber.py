"""Preview survey drafts and apply camber to fresh or verified installed roads."""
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


def _needs_gravel_shading(audit):
    """Offer one reviewed camber rebuild on previously banked gravel profiles."""
    from gravel_surface import BLEND_PROFILE, WEAR_PROFILES, FOREST_PROFILE
    bank = audit.get('camber') or {}
    profile = (audit['ground_style'].get('surface_trial') or {}).get('profile')
    return bool(bank.get('edits') and not bank.get('gravel_shading')
                and profile in (BLEND_PROFILE, *WEAR_PROFILES, FOREST_PROFILE))


def _same_lane(track, parent):
    # A showcase copy has its own stage ID. Compare all seven lane columns in
    # driving order to the unbanked installation, even after a camber rebuild.
    import numpy as np
    if track.metadata.get('mode') != 'full' or track.metadata.get('test_window'):
        return False
    rows, stations = parent.road()
    vertices = np.asarray(track.road['driving_mesh']['vertices'], dtype=float)
    if track.road['driving_columns'] != 7 or vertices.shape != (len(rows)*7, 3):
        return False
    lane = vertices.reshape(len(rows), 7, 3) + track.fit['origin_ue_m']
    return (np.allclose(lane, rows[:, 6:13], rtol=0, atol=1e-6)
            and np.allclose(track.station, stations, rtol=0, atol=1e-4))


def _installed_copy(stage, parents):
    from imported_track import is_imported
    if not is_imported(stage):
        return None
    from project import track
    from showcases import identify
    route = track(stage)
    row = identify(route)
    if not row or row['reverse'] or row['key'] == stage:
        return None
    parent = parents.get(row['key'])
    if parent and _same_lane(route, parent):
        return row['key']
    return None


def list_roads(stage=None, *, inspection=False):
    from stage_protection import policies, target
    mapped = target(stage) if stage else None
    aliases = {p['editor_stage'] for k,p in policies().items() if k != p['editor_stage']}
    items, parents = [], {}
    stages = registry()['stages']
    for key, row in stages.items():
        if key in aliases:
            continue
        if row.get('state') == 'installed' and Path(row['workspace']).resolve() == DATA:
            try:
                parent = RoadArchive(key) if inspection else Installed(key)
            except (ValueError, KeyError, OSError):
                continue
            parents[key] = parent
            items.append(dict(stage=key, title=row['title'], length=parent.gates[-1]-parent.gates[0]))
    if mapped != stage:
        for item in items:
            item['matches_draft'] = item['stage'] == mapped
    elif stage and stage not in parents and stages.get(stage, {}).get('state') != 'installed':
        try:
            match = _installed_copy(stage, parents)
        except (ValueError, KeyError, OSError, TypeError):
            match = None
        for item in items:
            if item['stage'] == match:
                item['matches_draft'] = True
    return sorted(items, key=lambda row: row['title'].casefold())


class RoadArchive:
    """Read and verify the original corridor for an offline replay inspection."""
    def _accept(self, audit):
        from forest_pavement import STYLE
        style = (audit.get('ground_style') or {}).get('style')
        return (style == 'continuous-dirt-v1' or
                (style == STYLE and audit.get('road_surface') == 'asphalt'
                 and (audit.get('writers') or {}).get('forest_pavement')))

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
                or audit.get('test_window') or not self._accept(audit)):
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
        self.plan_id = plan['plan_id']
        self.token = fingerprint([plan['plan_id'], self.files])
        self.stage = stage
        self.gates = audit['timing_gates_m']
        self.forward = 'acr/Content/Levels/'+audit['level']+'/_Generated_/'+FORWARD+'.umap'
        self.baked = next((p for p in audit['container_chunks'][self.stems['world']]
                           if p.endswith('BakedData.uasset')), None)
        if not self.baked or len(self.gates) != 4:
            raise ValueError('Missing collision or timing data.')
        self.installed = audit.get('camber', {}).get('edits', [])
        self.repair = bool(self.installed and not audit['camber'].get('verge_fit'))
        self.can_refit = self.repair or _needs_gravel_shading(audit)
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

    def verify_install(self, plan_id):
        if not plan_id or plan_id != self.plan_id:
            raise ValueError('The installed stage changed. Reopen Camber in 3D to check it.')
        for role, paths in [('world', (self.forward, self.baked)), ('paint', (self.forward,))]:
            archive = self.archive(role)
            expected = self.audit['container_chunks'][self.stems[role]]
            for path in paths:
                if sha(archive.read(path)) != expected[path]:
                    raise ValueError('The installed road or tyre surface differs from the reviewed build.')


class Installed(RoadArchive):
    """Editing camber requires the continuous gravel layout."""
    def _accept(self, audit):
        return (audit.get('ground_style') or {}).get('style') == 'continuous-dirt-v1'

    def draft(self):
        return read(self.file) if self.file.exists() else dict(parent=self.token, edits=self.installed)

    def open(self):
        from stage_version import describe
        rows, stations = self.road()
        draft = self.draft()
        return dict(stage=self.stage, title=self.audit['title'], parent=self.token, revision=fingerprint(draft),
                    stage_version=describe(self.audit), plan_id=self.plan_id,
                    edits=draft['edits'], installed=self.installed, repair=self.can_refit, length=self.gates[-1]-self.gates[0],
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
        from stage_protection import policies, verify
        if self.stage in policies():
            if not self.draft()['edits']:
                raise ValueError('This protected drive must retain its camber. Reopen the installed edits.')
            verify(self.stage)
        with locked('__workflows__'):
            workflow._idle()
            draft = self.draft()
            if fingerprint(draft) != revision or (draft['edits'] == self.installed and not self.can_refit):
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


def draft_gates(track, doc):
    from imported_track import is_imported
    from new_stage_cook import world_road
    from stage_protection import policies, target
    from native import contour_start_line
    from lidar_native import finish_runout
    if (not is_imported(track.key) or track.metadata.get('mode') != 'full'
            or track.metadata.get('test_window') or doc.get('test_window') or doc.get('pavement')):
        raise ValueError('Draft camber requires a full Forward gravel route.')
    if target(track.key) in policies():
        raise ValueError('Choose Installed stages to maintain this protected drive.')
    road, row = world_road(track)
    if row and (row['reverse'] or row['key'] == track.key):
        raise ValueError('Open an editable Forward copy to bank this road.')
    start = contour_start_line(road) if road['contour_long_start'] else 16.
    return start, road['station'][-1] - finish_runout(road)


def preview(p):
    import numpy as np
    from project import track
    route = track(p['stage'])
    if route.revision != p['revision']:
        raise ValueError('The road changed. Reopen the draft.')
    start, finish = draft_gates(route, p)
    road = route.road
    n = len(route.station)
    def strip(mesh, columns):
        return np.asarray(mesh['vertices'], dtype=float).reshape(n, columns, 3)
    if road['driving_columns'] != 7:
        raise ValueError('Unsupported draft lane layout.')
    rows = np.concatenate((strip(road['terrain']['left-verge'], 6),
                           strip(road['driving_mesh'], 7),
                           strip(road['terrain']['right-verge'], 6)), axis=1)
    return dict(stage=route.key, length=finish-start, stations=(route.station-start).round(4).tolist(),
                rows=rows.round(5).tolist())


def dispatch(method, p):
    if method == 'camber.preview':
        return preview(p)
    if method == 'camber.list':
        return list_roads(p.get('stage'))
    from stage_protection import target
    if target(p['stage']) != p['stage']:
        raise ValueError('Select the protected installed route for camber edits.')
    parent = Installed(p['stage'])
    if method == 'camber.open':
        if 'verify_plan' in p:
            parent.verify_install(p['verify_plan'])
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


class FreshRoad(RoadArchive):
    """The unbanked cook in a private scratch folder, before registration."""
    def __init__(self, folder, audit):
        self.mods = self.source = folder
        self.audit = audit
        self.stems = {role:stem for stem, role in audit['container_roles'].items()}
        self.gates = audit['timing_gates_m']
        self.forward = 'acr/Content/Levels/'+audit['level']+'/_Generated_/'+FORWARD+'.umap'
        self.baked, = (path for path in audit['container_chunks'][self.stems['world']]
                       if path.endswith('BakedData.uasset'))


def cook_draft(track, doc, directory, progress, cook, omit):
    from tempfile import TemporaryDirectory
    import numpy as np
    gates = draft_gates(track, doc)
    edits = doc['draft_camber']
    geometry.profile(track.station, edits, gates)
    with TemporaryDirectory(dir=directory.parent, prefix='.unbanked-') as scratch:
        folder = Path(scratch)
        audit = cook(doc, folder, progress, omit_unplaceable=omit)
        base = FreshRoad(folder, audit)
        if (not np.allclose(gates, [base.gates[0], base.gates[-1]], rtol=0, atol=1e-6)
                or not _same_lane(track, base) or audit['ground_style']['style'] != 'continuous-dirt-v1'):
            raise ValueError('The cooked road or timing differs from the camber draft.')
        world = base.stems['world'][:-12] + uuid.uuid4().hex[:8] + '_9_P'
        roles = {world:'world', base.stems['paint']:'paint'}
        result = fit_archives(base, edits, roles, directory, progress, fit_roots=True)
        result['camber'].update(gravel_shading=1, draft_revision=fingerprint(doc))
        audit.update(result)
        audit['chunks'] = {k:v for chunks in result['container_chunks'].values() for k,v in chunks.items()}
        for stem, role in roles.items():
            audit['ground_bytes' if role == 'world' else 'painting_bytes'] = sum(
                (directory/(stem+ext)).stat().st_size for ext in EXTENSIONS)
        audit['bytes'] = audit['ground_bytes'] + audit['painting_bytes']
        return audit


def build(record, directory, progress):
    from build_modes import next_stem
    from menu_swap import require_file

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
    result = fit_archives(parent, draft['edits'], roles, directory, progress, fit_roots=True)
    result['camber'].update(draft, gravel_shading=1)
    prior = parent.audit
    shutil.copyfile(parent.source/'project.trackpaint.json', directory/'project.trackpaint.json')
    built = dict(stage=parent.stage, new_stage=True, level=prior['level'], title=prior['title'], reverse=False,
                game_build=prior['game_build'], revision=prior['revision'], project_sha256=prior['project_sha256'],
                providers=[], representation=prior['representation'], timing_gates_m=parent.gates,
                menu_tables_changed=0, ground_style=prior['ground_style'], writers=prior.get('writers'),
                **{key:prior[key] for key in ('build_inputs', 'ground_contact', 'horizon', 'painted_instances',
                   'stage_dressing', 'photo_sha256', 'replay_cameras', 'lighting') if key in prior}, **result)
    from replay_coverage import retain_layout
    return retain_layout(built)


def fit_archives(parent, edits, roles, directory, progress, *, fit_verges=True, fit_roots=False):
    """Apply a checked profile to road geometry, physics and attached scenery."""
    rows, stations = parent.road()
    import camber_scenery
    angles, widths = geometry.profile(stations, edits, parent.gates, widths=True)
    change = None
    if angles.any():
        dz = geometry.displacements(rows, angles, widths, fit_verges=fit_verges)
        change = geometry.Surface(rows, dz)
        if change.notches:
            _, world = parent.original('world', parent.forward, parent.archive('world'))
            _, paint = parent.original('paint', parent.forward, parent.archive('paint'))
            change.inspect_fill(world, paint, len(rows))
            del world, paint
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
        visible = None
        for path in ([parent.forward, parent.baked] if role == 'world' else [parent.forward]):
            label, raw = parent.original(role, path, old)
            if role == 'paint' and fit_roots:
                visible = raw
            original[label] = sha(raw)
            (directory/('original-'+label+'.bin')).write_bytes(raw)
            if change:
                if label == 'collision':
                    raw, counts[label] = geometry.collision(raw, change)
                else:
                    before = raw
                    visual_change = change
                    folds = (prior.get('ground_style') or {}).get('terrain_folds')
                    if role == 'paint' and folds:
                        from desert_folds import banked_soil
                        _, world = parent.original('world', parent.forward, parent.archive('world'))
                        visual_change = banked_soil(change, world, raw, folds['sections'])
                    raw, counts[label] = geometry.visual(raw, visual_change, paint=role == 'paint')
                    if role == 'paint' and hasattr(parent, 'preserve_edges'):
                        raw = parent.preserve_edges(raw, change)
                    cut = (prior.get('horizon') or {}).get('cut_section')
                    if role == 'paint' and cut is not None:
                        from desert_cuttings import follow_banking as follow_cut
                        raw = follow_cut(before, raw, cut, prior['horizon'].get('upper_cut_vertices', 0))
                    bank = (prior.get('horizon') or {}).get('gravel_bank_section')
                    if role == 'paint' and bank is not None:
                        from gravel_banks import follow_banking
                        raw = follow_banking(before, raw, bank)
            if label == 'world':
                after, _ = geometry.corridor(raw)
                error = geometry.verify_relief(rows, after, angles)
            patches[path] = raw
        def copy_archive(scenery=None):
            return clone(old, directory/stem, parent.mods/(source+'.pak'),
                         prior['container_chunks'][source], patches, scenery)
        if role == 'paint':
            pair = (visible, patches[parent.forward]) if visible is not None else None
            chunks[stem], report = camber_scenery.transfer(parent, directory, change, copy_archive, visible=pair)
        else:
            chunks[stem] = copy_archive()
        for ext in EXTENSIONS:
            hashes[stem+ext] = digest(directory/(stem+ext))
    return dict(files=list(hashes), file_hashes=hashes, container_roles=roles, container_chunks=chunks,
                camber=dict(edits=edits, original=original, scenery=report, vertices=counts,
                            verge_fit=fit_verges, filled_notches=change.bridged if change else 0,
                            max_relief_error_m=error))
