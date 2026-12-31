"""Keep the individual Elatia render clusters, share their streaming actor."""
from collections import defaultdict
from math import floor, hypot
import struct

from stagegen.build.writers import _hdr_for
from stagegen.build.zen_append import NewExport, append_exports
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.zen import Package
from zen_dependency_edit import groups

HISM = 'HierarchicalInstancedStaticMeshComponent'
MAX_COMPONENTS = 24
FIRST_EXTRA = 48
ACTOR = 37
PREFIX = 'HISM_Contour_'


def _deps(pk, index):
    return groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, index)


def active_components(pk):
    """Only our actor's components. The unused source exports are detached."""
    extra = range(FIRST_EXTRA, len(pk.exports))
    if (len(pk.exports) < FIRST_EXTRA or len(extra) >= MAX_COMPONENTS
            or not pk.exports[1].name.startswith('HISM_') or pk.exports[1].outer != ACTOR
            or any(pk.exports[i].name != PREFIX+str(i-FIRST_EXTRA)
                   or pk.exports[i].outer != ACTOR for i in extra)):
        raise ValueError('Unexpected native scenery components.')
    components = [1, *extra]
    if extra:
        expected = [i+1 for i in components]+[43]
        header = _hdr_for([57, 77])+struct.pack(f'<{len(expected)+2}i', 43, len(expected), *expected)
        if not pk.export_bytes(pk.exports[ACTOR]).startswith(header):
            raise ValueError('Scenery actor has an unexpected component list.')
    return components


def _pack(raws):
    # Generated components use the same root transform and import indices.
    # Reuse the original payload (including LOD, shadows, padding and BVH).
    packages = [Package(raw) for raw in raws]
    first = packages[0]
    deps = _deps(first, 1)
    root = first.export_bytes(first.exports[42])
    prev = first.export_bytes(first.exports[ACTOR])
    header = _hdr_for([57, 77])
    before = header+struct.pack('<4i', 43, 2, 2, 43)
    if not prev.startswith(before) or not 2 <= len(raws) <= MAX_COMPONENTS:
        raise ValueError('Unsupported native scenery actor.')
    for pk in packages:
        if (active_components(pk) != [1] or pk.imports != first.imports or _deps(pk, 1) != deps
                or pk.export_bytes(pk.exports[42]) != root or _deps(pk, ACTOR) != [[10], [], [2, 43], []]):
            raise ValueError('Cannot combine scenery with different roots or dependencies.')

    extras = list(range(FIRST_EXTRA, FIRST_EXTRA+len(raws)-1))
    refs = [2, *(i+1 for i in extras), 43]
    actor = header+struct.pack(f'<{len(refs)+2}i', 43, len(refs), *refs)+prev[len(before):]
    changed = rewrite_package(first, {ACTOR: actor})
    bodies = [p.export_bytes(p.exports[1]) for p in packages]
    additions = [NewExport(1, PREFIX+str(i), body, ACTOR) for i, body in enumerate(bodies[1:])]
    result = append_exports(changed, additions, referenced_by={ACTOR: extras})
    check = Package(result)
    if (check.name != first.name or check.imports != first.imports
            or _deps(check, ACTOR) != [[10], [], [2, 43, *(i+1 for i in extras)], []]):
        raise ValueError('Scenery streaming references changed.')
    for i, body in zip(active_components(check), bodies, strict=True):
        if _deps(check, i) != deps or check.export_bytes(check.exports[i]) != body:
            raise ValueError('Native cluster changed while sharing a streaming cell.')
    return result


def _grid(bounds):
    lo, hi = bounds
    return tuple(floor((lo[d]+hi[d])/70000.) for d in range(2))


def _bounds(rows):
    return [[op(r['bounds_cm'][side][d] for r in rows) for d in range(3)]
            for side, op in enumerate((min, max))]


def batches(records):
    # The host assigns a streaming bucket from the bounding-box centre. Never
    # move a cluster into a different bucket or change its streaming policy.
    by_grid = defaultdict(list)
    for r in records:
        if r.get('component') == HISM:
            key = (_grid(r['bounds_cm']), r['mesh'], r.get('material_override'),
                   bool(r.get('distant_tree')), bool(r.get('road_stones')),
                   bool(r.get('hillside_shadow')), bool(r.get('stream_with_route')))
            by_grid[key].append(r)
    for (grid, *_, route), rows in by_grid.items():
        batch = []
        for row in rows:
            if batch:
                bounds = _bounds([*batch, row])
                farthest = hypot(*(max(abs(b[d]-(grid[d]+.5)*35000.) for b in bounds) for d in range(2)))
                if (len(batch) == MAX_COMPONENTS or _grid(bounds) != grid
                        or (not route and farthest >= 38000.)):
                    if len(batch) > 1:
                        yield batch
                    batch = []
            batch.append(row)
        if len(batch) > 1:
            yield batch


def combine(records, course, streams, outputs):
    """After camera checks, before writing the world's streaming table."""
    index = {item[0].rsplit('/', 1)[-1].removesuffix('.umap'): i for i, item in enumerate(outputs)}
    removed = set()
    saved = 0
    for rows in (records, course):
        for batch in batches(rows):
            indices = [index[r['copy_id']] for r in batch]
            path, _, *meta = outputs[indices[0]]
            if any(list(outputs[k][2:]) != meta for k in indices):
                raise ValueError('Streaming cell shader groups differ.')
            packed = _pack([outputs[k][1] for k in indices])
            saved += sum(len(outputs[k][1]) for k in indices)-len(packed)
            first = batch[0]
            first.update(bounds_cm=_bounds(batch), components=len(batch), bytes=len(packed),
                         placement_ids=[p for r in batch for p in r['placement_ids']],
                         **{k: sum(r[k] for r in batch) for k in ('hidden_slots', 'instances', 'cluster_nodes')})
            outputs[indices[0]] = (path, packed, *meta)
            removed.update(r['copy_id'] for r in batch[1:])
    for rows in (records, course, streams):
        rows[:] = [r for r in rows if r['copy_id'] not in removed]
    exclude = {index[key] for key in removed}
    outputs[:] = [o for i, o in enumerate(outputs) if i not in exclude]
    return dict(merged_cells=len(removed), saved_package_bytes=saved)
