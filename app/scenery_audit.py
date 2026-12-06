"""Inventory every registered Ajo streaming cell, including retained host cells."""
from pathlib import Path

from project import read
from cook import component
from host import FORWARD
from forest_streaming import asset_refs
from stagegen.build.wp_hash import read_grid
from stagegen.extract.zen import Package


def verify_coverage(audit, snapshot):
    """Reject a purported complete conversion with missing or duplicate objects."""
    from collections import Counter
    from project import validate
    track = validate(snapshot)
    originals = set(track.instances)
    removed = set(snapshot['removed'])
    counts = Counter(pid for record in audit['records'] for pid in record['placement_ids'])
    if any(counts[pid] != 1 for pid in originals - removed) or any(counts[pid] for pid in removed):
        raise ValueError('Original scenery is missing, duplicated or incorrectly restored.')
    checks = audit['baseline_checks']
    coverage = audit['scenery_coverage']
    if (audit['baseline_baked_instances_remaining'] != 0
            or audit['baseline_native_instances'] != len(originals - removed)
            or sum(c['removed_placements'] for c in checks) != len(originals)
            or len({c['path'] for c in checks}) != len(checks)
            or len(checks) != coverage['original_scenery_cells_checked']
            or any(c['remaining_baseline_material_sections'] for c in checks)
            or coverage['unaccounted_procedural_cells']
            or coverage['excluded_host_cells_reactivated']):
        raise ValueError('Whole-stage scenery audit did not pass.')


def audit_world(data, track, resolve, native_records, stripped_cells):
    package = Package(data)
    grid = next(e for e in package.exports if e.name.startswith('WorldPartitionRuntimeSpatialHash_'))
    levels, _, _, _ = read_grid(package.export_bytes(grid))
    registered = {
        ref for level in levels for _, group in level.mapping
        for ref in level.layer_cells[group]
    }
    names = {package.exports[ref - 1].name for ref in registered}
    exclusions = set(read(track.folder / 'host-scenery-off/audit.json')['removed_grid_references'])
    if names & exclusions:
        raise ValueError('Previously excluded host scenery was reactivated.')
    native = {r['copy_id'] for r in native_records}
    stripped = {Path(r['path']).stem for r in stripped_cells}
    expected = {read(p)['copy_id'] for p in (track.folder / 'cells').glob('section-*.json')} | {FORWARD}
    if stripped != expected or not (native | expected) <= names:
        raise ValueError('Incomplete whole-stage scenery coverage.')
    forward_path = 'acr/Content/Levels/'+track.level+'/_Generated_/'+FORWARD+'.umap'
    forward = Package(resolve(forward_path).read(forward_path))
    index, *_ = component(forward, True)
    procedural_class = forward.exports[index].class_index
    rows = []
    for ref in sorted(registered):
        name = package.exports[ref - 1].name
        if name in native:
            rows.append(dict(cell=name,kind='native_authored_scenery'))
            continue
        if name in stripped:
            rows.append(dict(cell=name,kind='protected_road_and_horizon' if name == FORWARD else 'stripped_baked_scenery'))
            continue
        stream = next((e for e in package.exports if e.name == 'WorldPartitionLevelStreaming_'+name), None)
        if stream is None:
            # The inherited always-loaded world cell has no separate level
            # streaming export. Record it rather than dropping it from coverage.
            rows.append(dict(cell=name,kind='inherited_world_registration',runtime_validation_required=True))
            continue
        asset, _, _ = asset_refs(package, stream)
        path = 'acr/Content/'+asset.removeprefix('/Game/')+'.umap'
        provider = resolve(path)
        source = Package(provider.read(path))
        procedural = []
        for export in source.exports:
            if export.class_index != procedural_class:
                continue
            owner = source.exports[export.outer].name if 0 <= export.outer < len(source.exports) else ''
            # These four small inherited components were inspected individually.
            # Keep the sequence triggers and explicit cable exception visible.
            cable = owner.startswith('BC_BakedStaticCableActor_C_') and export.serial_size <= 16384
            trigger = owner.startswith(('BC_StartSequenceTrigger_C_', 'BC_EndSequenceTrigger_C_')) and export.serial_size <= 4096
            if not (cable or trigger):
                raise ValueError('Unaccounted procedural geometry in retained host cell '+name+': '+export.name)
            procedural.append(dict(component=export.name,owner=owner,bytes=export.serial_size,
                                   reason='small inherited cable' if cable else 'protected sequence trigger'))
        rows.append(dict(cell=name,kind='retained_host_native_or_gameplay',path=path,
                         provider=Path(provider.utoc).name,
                         procedural_exceptions=procedural,
                         native_foliage_components=sum(
                             'FoliageInstancedStaticMeshComponent' in e.name or
                             'PCGManagedISMComponent' in e.name for e in source.exports)))
    return dict(registered_cells=len(registered),cells=rows,
                excluded_host_cells=len(exclusions),excluded_host_cells_reactivated=0,
                original_scenery_cells_checked=len(expected),unaccounted_procedural_cells=0,
                scope='Registered spatial-grid cells and all authored original placements. '
                      'Retained host native/gameplay and inherited world registrations remain explicit. '
                      'Registration is not proof of runtime activation, visibility or FPS.')
