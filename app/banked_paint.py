"""Repaint a verified installed road without losing its native frame or camber."""
from copy import copy
from pathlib import Path

import numpy as np

import camber
from deployment import digest
from menu_swap import require_file
from new_stage_install import EXTENSIONS, _container
from scene import fingerprint


def validate_refresh(previous, doc, painting, *, source=None):
    """A placeholder file from a driver installation cannot supply painting history."""
    author = source or previous
    if ('revision' not in previous or not previous.get('added') or fingerprint(previous) != painting
            or author['stage'] != doc['stage'] or author['revision'] != doc['revision']):
        raise ValueError('Recover the matching source painting for this installed road before repainting.')
    for field in ('test_window', 'road_texture_width_m', 'pace_note_edits', 'loading_photo', 'far_away'):
        if previous.get(field) != doc.get(field):
            raise ValueError('A banked scenery refresh cannot change '+field+'.')
    from greece_soft_fill import PREFIX
    if source:
        before = {row['id']:row for row in previous['added'] if row['id'].startswith(PREFIX)}
        if (previous.get('removed') != doc.get('removed')
                or previous.get('stage_dressing') != doc.get('stage_dressing')
                or any(before.get(row['id']) != row for row in doc['added'] if row['id'].startswith(PREFIX))):
            raise ValueError('This edit replaces protected foliage or dressing. Keep the verified layout.')
        del before
    prior = {row['id'] for row in previous['added']}
    generated = {row['id'] for row in previous['added'] if row['id'].startswith(PREFIX)}
    if prior - {row['id'] for row in doc['added']} or generated != {
            row['id'] for row in doc['added'] if row['id'].startswith(PREFIX)}:
        raise ValueError('This draft drops installed placements or switches the generated foliage layout.')


def validate_saved(parent, doc, protected):
    from project import read
    source = None
    if protected:
        inputs = parent.audit['build_inputs']
        source = dict(stage=inputs['source'], revision=inputs['source_revision'])
    previous = read(parent.source/'project.trackpaint.json')
    if previous.get('stage') != parent.stage:
        raise ValueError('The installed painting belongs to another route.')
    validate_refresh(previous, doc, parent.audit['project_sha256'], source=source)


def build(record, doc, directory, progress):
    from tempfile import TemporaryDirectory
    from new_stage_cook import build as cook
    from stage_protection import target
    key = target(record['stage'], record['draft_id'])
    if record.get('target_stage', record['stage']) != key:
        raise ValueError('The protected route changed. Start a new build.')
    parent = camber.Installed(key)
    if record.get('omit_unplaceable') or parent.plan_id != record['base_plan']:
        raise ValueError('A banked refresh needs the complete painting and the original reviewed stage.')
    validate_saved(parent, doc, bool(record.get('target_stage')))
    with TemporaryDirectory(dir=directory.parent, prefix='.refresh-') as folder:
        scratch = Path(folder)
        base = OriginalWorld(parent, scratch/'road', record['base_content'])
        audit = cook(doc, scratch/'paint', progress, installed_base=base)
        return finish(parent, scratch/'paint', audit, doc, directory, record['id'], progress)


def installed_origin(track, rows, stations):
    """Only a uniform translation of every surveyed lane point is permitted."""
    vertices = np.asarray(track.road['driving_mesh']['vertices'])
    if (track.road['driving_columns'] != 7 or vertices.shape != (7*len(rows), 3)
            or not np.allclose(track.station, stations, atol=1.e-4, rtol=0)):
        raise ValueError('The source and installed stations differ.')
    delta = rows[:, 6:13] - vertices.reshape(-1, 7, 3)
    # Preserve the original authoring precision for seam welding.
    origin = np.asarray(track.fit['origin_ue_m'])
    origin = origin + np.round(delta[0, 0] - origin, 8)
    if not np.allclose(delta, origin, atol=1.e-6, rtol=0):
        raise ValueError('The installed road is not the same unbanked survey.')
    return origin.tolist()


class OriginalWorld:
    """Stage the original chunks in isolation. Never recalculate gates, notes or physics."""
    def __init__(self, parent, cache, expected):
        from stage_version import describe
        self.parent = parent
        self.cache = Path(cache)
        self.cache.mkdir()
        parent.verify_install(parent.plan_id)
        if (describe(parent.audit)['content'] != expected or not parent.installed
                or parent.draft() != dict(parent=parent.token, edits=parent.installed)):
            raise ValueError('Reconcile the saved and installed bank before refreshing scenery.')
        for name, record in parent.files.items():
            require_file(parent.mods/name, record)
        stem = parent.stems['world']
        archive = parent.archive('world')
        patches = {p:parent.original('world', p, archive)[1] for p in (parent.forward, parent.baked)}
        chunks = camber.clone(archive, self.cache/stem, parent.mods/(stem+'.pak'),
                              parent.audit['container_chunks'][stem], patches)
        files = {stem+ext:digest(self.cache/(stem+ext)) for ext in EXTENSIONS}
        self.saved = dict(stem=stem, chunks=chunks, file_hashes=files, cache_key=fingerprint(chunks),
                          native_world=dict(level=parent.audit['level'], build=parent.audit['game_build'],
                                            sector_stations_m=parent.gates))

    def track_for_painting(self, source):
        from project import track, game
        from showcases import identify
        target = track(self.parent.stage)
        if (target.hash != source.hash or target.level != self.parent.audit['level']
                or game().build != self.parent.audit['game_build']
                or source.metadata['mode'] != 'full' or source.metadata.get('test_window')
                or (identify(source) or {}).get('reverse')):
            raise ValueError('The source must match the complete installed Forward road.')
        selected = copy(source)
        selected.level = target.level
        origin = installed_origin(source, *self.parent.road())
        selected.fit = dict(source.fit, origin_ue_m=origin)
        self.saved['native_world']['origin_ue_m'] = origin
        return selected


def verify_verge_repair(parent, change, candidate):
    """Compare a legacy repaint with a camber-only repair of its original paint."""
    from camber_geometry import sections, visual
    from cook import arrays
    from elatia_road_shoulder import attrs

    archive = parent.archive('paint')
    installed = sections(archive.read(parent.forward))
    _, original = parent.original('paint', parent.forward, archive)
    repaired, _ = visual(original, change, paint=True)
    reference = sections(repaired)
    for i in (1, 2):
        # The old verge heights and shading may change. The mask, UVs,
        # triangles and horizontal footprint must remain exactly as installed.
        a, b = attrs(installed[i]), attrs(reference[i])
        if (candidate[i] != reference[i]
                or not np.array_equal(arrays(installed[i])[1], arrays(reference[i])[1])
                or not np.array_equal(a['position'][:, :2], b['position'][:, :2])
                or not all(np.array_equal(a[key], b[key]) for key in ('color', 'uv'))):
            raise ValueError('The repaint differs from the verified verge repair.')


class Unbanked:
    """A newly cooked unbanked painting can be fitted exactly once."""
    def __init__(self, parent, folder, audit):
        self.parent = parent
        self.mods = self.source = Path(folder)
        self.audit = audit
        self.stems = {role:name for name, role in audit['container_roles'].items()}
        self.forward, self.baked, self.gates = parent.forward, parent.baked, parent.gates
        if ('camber' in audit or audit['test_window'] or audit['omitted_placement_ids']
                or audit['timing_gates_m'] != self.gates or audit['level'] != parent.audit['level']
                or audit['game_build'] != parent.audit['game_build']
                or audit['container_chunks'][self.stems['world']][self.forward] != parent.audit['camber']['original']['world']
                or audit['container_chunks'][self.stems['world']][self.baked] != parent.audit['camber']['original']['collision']):
            raise ValueError('Changing the base road, tyre data or timing is not a repaint.')
        # The visible cut and its gravel UVs must be rebuilt before any
        # terrain strokes or horizon sections are appended.
        self.forest_cuttings = parent.audit['ground_style'].get('forest_cuttings') is True
        if self.forest_cuttings != (audit['ground_style'].get('forest_cuttings') is True):
            raise ValueError('The repaint changed the installed forest cutting recipe.')

    def archive(self, role):
        return _container(self.mods/(self.stems[role]+'.utoc'))

    def original(self, role, path, archive):
        label, raw = camber.Installed.original(self, role, path, archive)
        trial = self.parent.audit['ground_style'].get('surface_trial')
        inputs = self.parent.audit.get('build_inputs') or {}
        version = inputs.get('surface_trial')
        if role == 'paint' and (self.forest_cuttings or trial is not None or version is not None or 'surface_profile' in inputs):
            # Only inherit a previously installed trial. Recreate it on
            # fresh bytes before fitting camber, then preserve_edges checks
            # the complete UVs and keeps the approved shoulder shading.
            from gravel_surface import (WEAR_PROFILES, PROFILE_NAME, VERSION,
                                        FOREST_PROFILE, FOREST_LABEL, BLEND_PROFILE, BLEND_LABEL, apply)
            counts = self.audit['ground_style'].get('transition', {}).get('triangles', {})
            sections = [0, 1, 2] if counts.get('road', 1) else [0, 1]
            if (not isinstance(trial, dict) or trial.get('version') != VERSION
                    or trial.get('sections') != sections or version != VERSION):
                raise ValueError('Unsupported gravel trial on the installed road.')
            forest = (self.audit.get('horizon') or {}).get('preset') == 'forest_360'
            wear = not forest and trial.get('profile') in WEAR_PROFILES
            expected, profile_label = (FOREST_PROFILE, FOREST_LABEL) if forest else (
                (trial['profile'], PROFILE_NAME) if wear else (BLEND_PROFILE, BLEND_LABEL))
            # The original study builds predate named profiles.
            if forest or 'profile' in trial or 'label' in trial or 'surface_profile' in inputs:
                if (trial.get('profile') != expected or trial.get('label') != profile_label
                        or inputs.get('surface_profile') != expected):
                    raise ValueError('Inconsistent gravel profile on the installed road.')
            ground = self.audit['ground_style']
            if self.forest_cuttings:
                if not forest or ground.get('surface_trial') != trial:
                    raise ValueError('The repaint changed the installed forest gravel surface.')
                lane = ground['road_section_sha256']
            else:
                raw, lane = apply(raw, ground, forest=forest, wear=wear, wear_profile=expected)
            if lane != self.parent.audit['ground_style']['road_section_sha256']:
                raise ValueError('The replacement gravel lane has changed.')
        return label, raw

    road = camber.Installed.road

    def preserve_edges(self, raw, change):
        """Keep approved shoulder shading when only the lane has new UV seams."""
        from camber_geometry import sections
        from cook import arrays, component
        from elatia_road_shoulder import attrs
        from stagegen.extract.zen import Package
        if self.parent.repair:
            verify_verge_repair(self.parent, change, sections(raw))
            return raw
        prior = sections(self.parent.archive('paint').read(self.forward))
        pk = Package(raw)
        index, head, parts, *_ = component(pk, True)
        offset = pk.exports[index].data_offset + len(head) + 4 + len(parts[0])
        out = bytearray(raw)
        profile = self.parent.audit['ground_style'].get('surface_trial') or {}
        indices = profile.get('sections', [0, 1, 2])[1:]
        for i in indices:
            before, after = prior[i], parts[i]
            if before != after:
                old, new = attrs(before), attrs(after)
                if (len(before) != len(after) or not np.array_equal(arrays(before)[1], arrays(after)[1])
                        or not all(np.array_equal(old[f], new[f]) for f in ('position', 'color', 'uv'))):
                    raise ValueError('The repaint changed the approved shoulder or fade.')
                out[offset:offset+len(after)] = before
            offset += len(after)
        result = bytes(out)
        if sections(result)[1:1+len(indices)] != prior[1:1+len(indices)]:
            raise ValueError('Could not retain the approved road edges.')
        return result


def finish(parent, folder, audit, doc, directory, identity, progress):
    from build_modes import next_stem
    from project import track
    from stage_version import describe, guard
    from painter import packed
    from sand_transition import _sun, isolate_sky
    from stagegen.extract.zen import Package

    base = Unbanked(parent, folder, audit)
    target = track(parent.stage)
    source = track(doc['stage'])
    if (source.hash != target.hash or doc['stage'] != audit['stage']
            or fingerprint(doc) != audit['project_sha256'] or doc['revision'] != source.revision
            or parent.draft() != dict(parent=parent.token, edits=parent.installed)):
        raise ValueError('The selected road, painting or camber changed.')
    transition = audit['ground_style']['transition']
    old = parent.audit['ground_style']['transition']
    for field in ('extra_width_per_side_m', 'nominal_blend_m'):
        if transition[field] != old[field]:
            raise ValueError('A visual refresh must preserve the approved gravel boundary.')
    world = parent.stems['world'][:-12] + identity[:8] + '_9_P'
    roles = {world:'world', next_stem(parent.stage):'paint'}
    result = camber.fit_archives(base, parent.installed, roles, directory, progress, fit_roots=True)
    paint = next(name for name,role in roles.items() if role == 'paint')
    main = _container(directory/(paint+'.utoc')).read('acr/Content/Levels/'+target.level+'.umap')
    if _sun(Package(main))[-1] or isolate_sky(main, audit['game_build']) != main:
        raise ValueError('The rebuilt lighting still contains donor sun or sky settings.')
    result['camber']['parent'] = parent.token
    # A scenery refresh retains the approved shoulders, including their version.
    if parent.repair or parent.audit['camber'].get('gravel_shading'):
        result['camber']['gravel_shading'] = 1
    snapshot = dict(doc, stage=parent.stage, revision=target.revision)
    (directory/'project.trackpaint.json').write_bytes(packed(snapshot))
    inputs = dict(source=source.key, source_revision=source.revision, painting=audit['project_sha256'],
                  resolved_road=source.hash, origin=audit['native_world']['origin_ue_m'],
                  parent=describe(parent.audit)['content'], parent_plan=parent.plan_id,
                  unbanked_paint=fingerprint(audit['container_chunks'][base.stems['paint']]))
    from stage_protection import policies
    if parent.stage in policies():
        from greece_soft_fill import PREFIX, PROFILE_SHA256
        prior = parent.audit['build_inputs']
        manual = [p for p in doc['added'] if not p['id'].startswith(PREFIX)]
        inputs.update(manual_count=len(manual), manual_hash=fingerprint(manual),
                      original_camber=fingerprint(parent.installed), fill_profile=PROFILE_SHA256,
                      habitat_version=prior['habitat_version'], fill_stats=prior.get('fill_stats'),
                      imperial_survey_sha256=audit['horizon']['source_sha256'])
    built = dict(stage=parent.stage, new_stage=True, level=target.level, title=parent.audit['title'],
                 reverse=False, game_build=audit['game_build'], revision=target.revision,
                 project_sha256=fingerprint(snapshot), providers=[], representation=audit['representation'],
                 timing_gates_m=parent.gates, menu_tables_changed=0, build_inputs=inputs, repaint=True,
                 lighting=dict(precomputed_sun=False, sky_isolated=True), **result)
    for key in ('ground_style', 'writers', 'ground_contact', 'horizon', 'painted_instances',
                'stage_dressing', 'replay_cameras', 'photo_sha256'):
        built[key] = audit[key]
    trial = parent.audit.get('ground_style', {}).get('surface_trial')
    # Refreshing a banked stage keeps the installed surface writer identity.
    if 'gravel_surface' not in (parent.audit.get('writers') or {}):
        built['writers'] = {k:v for k,v in built['writers'].items() if k != 'gravel_surface'}
    elif trial and trial.get('profile'):
        built['writers'] = dict(built['writers'], gravel_surface=trial['profile'])
    if trial:
        built['ground_style'] = dict(audit['ground_style'], surface_trial=trial,
                                     road_section_sha256=parent.audit['ground_style']['road_section_sha256'])
        inputs['surface_trial'] = trial['version']
        if 'profile' in trial:
            inputs['surface_profile'] = trial['profile']
    guard(parent, built)
    from replay_coverage import retain_layout
    return retain_layout(built)
