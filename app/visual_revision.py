"""Narrow changes to an installed LiDAR painting, independent of scene placement."""

from horizon import uses_dunes
from scene import fingerprint

# DirectionalLightComponent fields in the verified Wales template.
SUN_FIELDS = {17: ('LightSourceAngle', (3,), 1), 18: ('LightSourceSoftAngle', (3,), 1),
              19: ('bUsePrecomputedShadows', (1,), 1)}


def _sun(pk):
    from native import export_index
    from stagegen.extract.unversioned import Reader
    i = export_index(pk, 'Sun')
    export = pk.exports[i]
    body = pk.export_bytes(export)
    reader = Reader(body)
    present, zero = reader.header_full()
    enabled = 19 in present
    if (export.class_index != 0x602e8be94ff98fbb or present[:2] != [17, 18]
            or enabled == (19 in zero) or (enabled and body[reader.p+8:reader.p+9] != b'\x01')):
        raise ValueError('Unsupported native Sun component layout.')
    return i, body, enabled


def sunlight(raw, build, enabled):
    """Change one property, then verify the flag, imports and other exports."""
    from lidar_host import bool_slot
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package
    if build != '26756580':
        raise ValueError('Dynamic sun needs a supported ACR build.')
    pk = Package(raw)
    i, body, old = _sun(pk)
    if old == enabled:
        return raw
    changed = bool_slot(body, SUN_FIELDS, 'bUsePrecomputedShadows', enabled)
    result = rewrite_package(pk, {i: changed})
    after = Package(result)
    if (_sun(after) != (i, changed, enabled)
            or bool_slot(changed, SUN_FIELDS, 'bUsePrecomputedShadows', old) != body
            or pk.imported_package_names() != after.imported_package_names()
            or len(pk.exports) != len(after.exports)
            or any(pk.export_bytes(e) != after.export_bytes(after.exports[j])
                   for j, e in enumerate(pk.exports) if j != i)):
        raise ValueError('Sun revision changed a protected world export.')
    return result


def sand_parent(audit):
    """Recognize the earlier golden sand test with its frozen outer band."""
    from continuous_ground import STYLE
    h = audit.get('horizon') or {}
    ground = audit.get('ground_style') or {}
    return (ground.get('style') == STYLE and uses_dunes(h) and bool(h.get('dune_band_cells'))
            and h.get('previous_foreground_material') == ground.get('material')
            and h.get('material') == '/Game/Stagegen/'+audit['level']+'/DuneSurround/MI_HafrenDuneSand')


def plan(previous, current, audit):
    """Return the exact package roles to revise, or decline the shortcut."""
    from far_away import validate_config
    if audit.get('experimental_notice') or audit.get('omitted_placement_ids'):
        return None
    a, b = previous.get('far_away'), current.get('far_away')
    old_photo, photo = previous.get('loading_photo'), current.get('loading_photo')
    if a == b and old_photo == photo:
        if (audit.get('horizon') or {}).get('dune_band_cells') and fingerprint(previous) == fingerprint(current):
            return ['settings']
        return None
    if (fingerprint({**previous, 'far_away': b, 'loading_photo': photo})
            != fingerprint({**current, 'far_away': b, 'loading_photo': photo})):
        return None
    roles = []
    if a != b:
        if not (uses_dunes(a) and uses_dunes(b)):
            return None
        validate_config(a)
        validate_config(b)
        prior = audit.get('horizon') or {}
        if (prior.get('variation') != a.get('variation', 0)
                or prior.get('soft_dunes', False) != (a.get('lighting') == 'soft')):
            return None
        if a.get('variation', 0) != b.get('variation', 0) and prior.get('dune_band_cells'):
            return None  # Height changes require fitting the outer vegetation again.
        if prior.get('precomputed_sun_shadows', True) != (b.get('lighting', 'default') == 'default'):
            roles.append('sun')
        if (a.get('variation', 0) != b.get('variation', 0)
                or (a.get('lighting') == 'soft') != (b.get('lighting') == 'soft')):
            if not prior.get('foreground_sections_sha256') or 'added_bytes' not in prior:
                return None
            roles.append('dunes')
    if old_photo != photo:
        if not old_photo or not photo:
            return None  # Adding or dropping a package changes the archive inventory.
        roles.append('photo')
    return roles or ['settings']


def paths(level):
    from host import FORWARD
    from loading_screens import stage_texture, texture_file
    root = 'acr/Content/Levels/'+level
    return {'sun': root+'.umap', 'dunes': root+'/_Generated_/'+FORWARD+'.umap',
            'photo': texture_file(stage_texture(level))}


def patch(old, audit, current, roles, route, progress):
    from continuous_ground import surround
    from project import game
    files = paths(route.level)
    patches = {}
    value = current.get('far_away') or {}
    mode = value.get('lighting', 'default')
    report = audit.get('horizon')
    if 'sun' in roles:
        progress('Updating the stage sun. Reusing all scenery cells.')
        path = files['sun']
        patches[path] = sunlight(old.read(path), audit['game_build'], mode == 'default')
    if 'dunes' in roles:
        progress('Replacing only the visual dune section. Keeping road, foliage and cameras.')
        path = files['dunes']
        # Some earlier worlds used a rigid translation to clear the donor terrain.
        # Use the frozen world origin and leave the editor's cached track alone.
        from copy import copy
        route = copy(route)
        route.fit = dict(route.fit, origin_ue_m=audit['native_world']['origin_ue_m'])
        patches[path], report = surround(old.read(path), route, progress, audit['ground_style']['material'],
                                         variation=value.get('variation', 0), soft=mode == 'soft', previous=report)
    if 'sun' in roles or 'dunes' in roles:
        report = dict(report, precomputed_sun_shadows=mode == 'default')
    if 'photo' in roles:
        from loading_photo import validate
        from loading_screens import TEMPLATE, stage_texture, texture
        progress('Replacing the loading photo. Reusing the installed scene.')
        patches[files['photo']], _ = texture(game().read(TEMPLATE), validate(current['loading_photo']),
                                            stage_texture(route.level))
    return patches, report


def verify(before, after, snapshot, roles, old, new):
    """Limit a visual revision to its selected packages and protected foreground."""
    files = paths(before['level'])
    allowed = {files[k] for k in roles if k in files}
    if (old.keys() != new.keys() or not allowed <= old.keys()
            or any(new[k] != old[k] for k in old.keys() - allowed)
            or any(new[files[k]] == old[files[k]] for k in ('sun', 'dunes') if k in roles)
            or before['records'] != after['records']
            or before.get('replay_cameras') != after.get('replay_cameras')
            or after.get('photo_sha256') != fingerprint(snapshot.get('loading_photo'))):
        raise ValueError('A visual revision changed an unrelated package or scenery record.')
    prior, report = before.get('horizon'), after.get('horizon')
    if 'sun' in roles or 'dunes' in roles:
        value = snapshot['far_away']
        mode = value.get('lighting', 'default')
        if (report.get('precomputed_sun_shadows') is not (mode == 'default')
                or report.get('soft_dunes', False) != (mode == 'soft')
                or report.get('variation') != value.get('variation', 0)
                or any(prior.get(k) != report.get(k) for k in
                       ('foreground_sections_sha256', 'dune_band_cells', 'dune_band_instances'))
                or ('dunes' in roles and report.get('material') != before['ground_style']['material'])):
            raise ValueError('The dune revision does not match the saved lighting or skyline.')
        if 'dunes' not in roles:
            prior = dict(prior, precomputed_sun_shadows=mode == 'default')
    if 'dunes' not in roles and prior != report:
        raise ValueError('Unexpected change to the installed surround.')
