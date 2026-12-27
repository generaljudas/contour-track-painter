"""Experimental native HISM overlay. Never mutates the saved painting or game."""
import math
import struct
import time
import tempfile
from collections import defaultdict

import numpy as np
from project import game, scene_export, validate, REMIX
from scene import fingerprint
from cook import providers, digest
from native_foliage import encode, SOURCE, MESH, CAPACITY, BASELINE_MESHES, EXTRA_MESHES
from stagegen.build import container_header as headers
from stagegen.build.cityhash import name_hash
from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
from stagegen.extract.iostore import Container
from stagegen.extract.zen import Package
from forest_streaming import asset_refs

# Set to zero for the original Welsh Forest grouping in comparison builds.
FOREST_PACKING = 1


def _subtree_order(batch):
    """Keep nearby plants together in each 56-slot child of a dense component."""
    if len(batch) <= CAPACITY:
        return batch
    # The native hierarchy has two or four contiguous children. Split on
    # the longer axis at a child boundary, keeping any spare slots last.
    span = np.ptp([p['position'][:2] for p in batch], axis=0)
    axis = int(np.argmax(span))
    ordered = sorted(batch, key=lambda p: p['position'][axis])
    cut = CAPACITY if len(batch) <= 2 * CAPACITY else 2 * CAPACITY
    return _subtree_order(ordered[:cut]) + _subtree_order(ordered[cut:])


def compact_batches(tiles, fit, max_span=50, *, capacity=CAPACITY, forest_packing=False):
    """Combine spare batches of the same mesh within the horizontal span limit."""
    rotation = np.asarray(fit['rotation'])
    origin = np.asarray(fit['origin_ue_m'])
    # Keep full components intact. Combine only spare groups in nearby tiles.
    partial = {}
    for (asset, tx, ty), plants in sorted(tiles.items()):
        ordered = sorted(plants, key=lambda p: (p['position'][0], p['position'][1], p['id']))
        for start in range(0, len(ordered), capacity):
            batch = ordered[start:start + capacity]
            if len(batch) == capacity:
                yield asset, _subtree_order(batch) if forest_packing else batch
                continue
            xy = (np.asarray([p['position'] for p in batch]) @ rotation + origin)[:, :2]
            partial[asset, tx, ty] = batch, xy.min(axis=0), xy.max(axis=0)

    for key in sorted(partial, key=lambda k: len(partial[k][0]), reverse=True):
        if key not in partial:
            continue
        asset, tx, ty = key
        batch, low, high = partial.pop(key)
        neighbors = [(asset, tx + x, ty + y) for x in (-1, 0, 1) for y in (-1, 0, 1)]
        while len(batch) < capacity:
            choices = []
            for neighbor in neighbors:
                if neighbor not in partial:
                    continue
                items, left, right = partial[neighbor]
                if len(items) + len(batch) > capacity:
                    continue
                span = np.maximum(high, right) - np.minimum(low, left)
                if max(span) <= max_span:
                    # With the wider forest allowance, prefer a closer
                    # neighbour over a fuller but more dispersed group.
                    if forest_packing:
                        choices.append((sum(span), -len(items), neighbor))
                    else:
                        choices.append((-len(items), sum(span), neighbor))
            if not choices:
                break
            items, left, right = partial.pop(min(choices)[2])
            batch.extend(items)
            low, high = np.minimum(low, left), np.maximum(high, right)
        batch.sort(key=lambda p: (p['position'][0], p['position'][1], p['id']))
        yield asset, _subtree_order(batch) if forest_packing else batch


def boundary_placements(doc, track, band_m=2):
    """Select the surveyed outer band with a conservative road clearance."""
    from scipy.spatial import cKDTree
    if not doc['added']:
        return set()
    survey = track.road['terrain'].get('survey-verge')
    if survey is None:
        raise ValueError('This stage has no survey boundary mesh.')
    vertices = np.asarray(survey['vertices'])[:, :2]
    faces = np.asarray(survey['triangles'])
    edges = np.sort(np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1)
    edges, counts = np.unique(edges, axis=0, return_counts=True)
    segments = vertices[edges[counts == 1]]
    if not len(segments):
        raise ValueError('Survey boundary could not be identified.')
    samples = []
    for start, end in segments:
        steps = max(1, int(np.ceil(np.linalg.norm(end - start) / .25)))
        samples.extend(start + (end - start) * u for u in np.linspace(0, 1, steps + 1))
    xy = np.asarray([[p['x'], p['y']] for p in doc['added']])
    boundary_distance = cKDTree(np.asarray(samples)).query(xy)[0]
    # A nearest road sample overestimates centreline clearance by at most
    # half the longest segment. Subtract the full maximum road half-width too.
    half_step = np.linalg.norm(np.diff(track.points[:, :2], axis=0), axis=1).max() / 2
    road_clearance = track.index.query(xy)[0] - half_step - max(track.width) / 2
    return {p['id'] for p, eligible in zip(doc['added'], (boundary_distance <= band_m) & (road_clearance >= 20)) if eligible}


def boundary_batches(batches, fit, outer_ids):
    """Repack wholly outer components; preserve every mixed and roadside group."""
    rotation = np.asarray(fit['rotation'])
    origin = np.asarray(fit['origin_ue_m'])
    tiles = defaultdict(list)
    for asset, batch in batches:
        if len(batch) == CAPACITY or not all(p['id'] in outer_ids for p in batch):
            yield asset, batch
            continue
        for plant in batch:
            world = np.asarray(plant['position']) @ rotation + origin
            tiles[asset, math.floor(world[0] / 100), math.floor(world[1] / 100)].append(plant)
    yield from compact_batches(tiles, fit, max_span=100)


def build(doc, directory, progress, experimental_green=False, experimental_grass=False, experimental_extra_meshes=(), compact_cells=False, outer_grouping=False, include_baseline=False):
    started=time.perf_counter();t=validate(doc)
    progress('Sampling terrain for the frozen project snapshot.')
    scene=scene_export(doc)
    supported={MESH}
    if experimental_green:supported.add('/Game/Foliage/Trees/Boxthorn/SM_Boxthorn02')
    if experimental_grass:supported.add('/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_01')
    allowed_extra=EXTRA_MESHES
    if not set(experimental_extra_meshes)<=allowed_extra:raise ValueError('Unsupported experimental native mesh.')
    supported.update(experimental_extra_meshes)
    baseline_ids = set()
    if include_baseline:
        if t.key != 'ajo':
            raise ValueError('Full baseline conversion is currently implemented for Ajo.')
        baseline_paths = BASELINE_MESHES
        unknown = {t.paths[p['mesh']] for p in t.instances.values()} - baseline_paths
        if unknown:
            raise ValueError('Unaccounted original scenery assets: '+str(sorted(unknown)))
        supported.update(baseline_paths)
        baseline_ids = set(t.instances) - set(doc['removed'])
    ids={p['id'] for p in doc['added'] if p['asset'] in supported}
    if not ids and not baseline_ids:raise ValueError('No supported native bush placements.')
    extras=dict(doc,added=[p for p in doc['added'] if p['asset'] not in supported])
    if include_baseline:
        # Strip every original object once, including artist-deleted objects.
        # Only the surviving IDs are recreated as native instances.
        extras['removed'] = list(t.instances)
    baked_outputs=[];baked_audit=None;baked_main=None
    # Preserve the proven native path when the artist adds other asset types.
    # Only other objects, baseline removals and material edits enter the baked writer.
    if extras['added'] or extras['removed'] or extras.get('far_away') or extras.get('road_texture_width_m') is not None:
        from cook import build as bake
        with tempfile.TemporaryDirectory(prefix='hybrid-',dir=directory) as tmp:
            from pathlib import Path
            baked_audit=bake(extras,Path(tmp),progress,verify_baseline_removal=include_baseline)
            archive=Container(str(Path(tmp)/next(n for n in baked_audit['files'] if n.endswith('.utoc'))))
            header=headers.parse(archive.read_entry(archive.chunk_index[container_header_chunk_id(archive.container_id)]))
            for path in archive.files:
                data=archive.read(path);pk=Package(data)
                if path=='acr/Content/Levels/'+t.level+'.umap':baked_main=data
                else:baked_outputs.append((path,data,header.entries[headers.package_id(pk.name)].shader_maps))
    native_ids = ids | baseline_ids
    plants=[p for p in scene['instances'] if p['id'] in native_ids]
    if len(plants)!=len(native_ids):raise ValueError('Native placement identity mismatch.')
    # Stable, compact 50 m tiles keep each native component locally cullable.
    tiles=defaultdict(list)
    rot=np.asarray(t.fit['rotation']);origin=np.asarray(t.fit['origin_ue_m'])
    for p in plants:
        world=np.asarray(p['position'])@rot+origin
        asset=scene['assets'][p['mesh']]['path']
        tiles[(asset,)+tuple(math.floor(v/50) for v in world[:2])].append(p)
    if compact_cells:
        batches = list(compact_batches(tiles, t.fit))
    else:
        batches = []
        for key,items in sorted(tiles.items()):
            items.sort(key=lambda p:(p['position'][0],p['position'][1],p['id']))
            batches.extend((key[0],items[i:i+CAPACITY]) for i in range(0,len(items),CAPACITY))
    outer_ids = set()
    if outer_grouping:
        outer_ids = boundary_placements(doc, t)
        candidate = list(boundary_batches(batches, t.fit, outer_ids))
        if len(candidate) < len(batches):
            batches = candidate
    resolve=providers(t);base='acr/Content/Levels/'+t.level;mainpath=base+'.umap'
    parent,source_index=game().index[SOURCE]
    source_pid=struct.unpack_from('<Q',parent.chunk_ids[source_index])[0]
    stock_header=headers.parse(game().read_entry(parent,parent.chunk_index[container_header_chunk_id(parent.container_id)]))
    shaders=stock_header.entries[source_pid].shader_maps
    records=[];outputs=list(baked_outputs);selected=[]
    for i,(asset,batch) in enumerate(batches):
        if i%25==0:progress(f'Encoding shared-mesh foliage cell {i+1} of {len(batches)}.')
        data,record=encode(batch,t.fit,t.level,i,mesh_path=asset)
        record['mesh']=asset
        record['placement_ids']=[p['id'] for p in batch]
        records.append(record);selected.extend(record['placement_ids'])
        outputs.append((base+'/_Generated_/'+record['copy_id']+'.umap',data,shaders))
    if set(selected)!=native_ids or len(selected)!=len(native_ids):raise ValueError('A native placement was lost or duplicated.')
    progress('Adding native foliage to the existing spatial streaming grid.')
    main_provider=resolve(mainpath);prior=main_provider.read(mainpath)
    spatial_source=baked_main if baked_main is not None else prior
    import goldhill_full_baked_package as spatial
    old_level=spatial.LEVEL
    try:
        spatial.LEVEL=t.level;main=spatial.spatial_main(spatial_source,records)
    finally:spatial.LEVEL=old_level
    before,after=Package(spatial_source),Package(main)
    for i,e in enumerate(before.exports):
        if not e.name.startswith('WorldPartitionRuntimeSpatialHash_') and before.export_bytes(e)!=after.export_bytes(after.exports[i]):
            raise ValueError('Protected existing world export changed: '+e.name)
    for record in records:
        stream=next(e for e in after.exports if e.name=='WorldPartitionLevelStreaming_'+record['copy_id'])
        path,world,_=asset_refs(after,stream)
        if path!='/Game/Levels/'+t.level+'/_Generated_/'+record['copy_id'] or world!=t.level:
            raise ValueError('Native foliage streaming reference mismatch.')
    coverage = None
    if include_baseline:
        from scenery_audit import audit_world
        coverage = audit_world(main,t,resolve,records,baked_audit['baseline_checks'])
    main_header=headers.parse(main_provider.read_entry(main_provider.chunk_index[container_header_chunk_id(main_provider.container_id)]))
    main_pid=headers.package_id(after.name)
    outputs.append((mainpath,main,main_header.entries[main_pid].shader_maps))
    from build_modes import next_stem
    stem=next_stem(t.key)
    cid=name_hash(stem);entries={};chunks=[];hashes={}
    for path,data,shader_maps in outputs:
        pk=Package(data);pid=headers.package_id(pk.name)
        if pid in entries:raise ValueError('Duplicate native package identity.')
        entries[pid]=headers.StoreEntry([headers.package_id(n) for n in pk.imported_package_names()],shader_maps)
        chunks.append(ChunkIn(struct.pack('<Q',pid)+parent.chunk_ids[source_index][8:],data,path))
        hashes[path]=digest(data)
    chunks.append(ChunkIn(container_header_chunk_id(cid),headers.build(headers.ContainerHeader(cid,entries))))
    progress('Packaging native foliage and verifying every output chunk.')
    write_container(str(directory/stem),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    archive=Container(str(directory/(stem+'.utoc')))
    if set(archive.files)!=set(hashes) or any(digest(archive.read(p))!=h for p,h in hashes.items()):
        raise ValueError('Native archive binary readback failed.')
    # IoStore identities also cover engine and plugin mount points.
    available={struct.unpack_from('<Q',c.chunk_ids[i])[0] for p,(c,i) in game().index.items() if p.endswith(('.uasset','.umap'))}
    # The authored stage also contains managed custom materials and gameplay data.
    # Their package IDs live in the owned mod containers, not the stock index.
    from deployment import RECEIPT
    from project import read
    for name in read(RECEIPT)['files']:
        if name.endswith('.utoc') and 'ContourPaint' not in name:
            owned=Container(str(game().paks/'~mods'/name))
            available.update(struct.unpack_from('<Q',owned.chunk_ids[i])[0] for path,i in owned.files.items() if path.endswith(('.uasset','.umap')))
    available.add(main_pid);available.update(entries)
    missing={n for _,d,_ in outputs for n in Package(d).imported_package_names() if headers.package_id(n) not in available and not n.startswith('/Script/')}
    if missing:raise ValueError('Unresolved native package dependencies: '+str(sorted(missing)))
    files=[stem+e for e in ('.pak','.utoc','.ucas')]
    provider_records=[dict(path=mainpath,source=main_provider.utoc.rsplit('\\',1)[-1].rsplit('/',1)[-1],prior_sha256=digest(prior))]
    if baked_audit:
        known={r['path'] for r in provider_records}
        provider_records.extend(r for r in baked_audit['providers'] if r['path'] not in known)
    return dict(stage=t.key,revision=t.revision,project_sha256=fingerprint(doc),game_build=game().build,
        representation=('native-extra-experimental-hybrid' if baked_audit else 'native-extra-experimental') if experimental_extra_meshes else (('native-grass-experimental-hybrid' if baked_audit else 'native-grass-experimental') if experimental_grass else (('native-green-experimental-hybrid' if baked_audit else 'native-green-experimental') if experimental_green else ('native-hism-hybrid' if baked_audit else 'native-hism'))),changes=len(doc['added'])+len(doc['removed']),terrain_faces=baked_audit['terrain_faces'] if baked_audit else 0,
        painted_instances=len(ids),native_instances=len(plants),native_cells=len(records),records=records,compact_cells=compact_cells,
        baseline_native_instances=len(baseline_ids),baseline_total_instances=len(t.instances),
        baseline_baked_instances_remaining=0 if include_baseline else len(t.instances)-len(doc['removed']),
        baseline_checks=baked_audit.get('baseline_checks',[]) if baked_audit else [],
        include_baseline=include_baseline,
        road_appearance=baked_audit.get('road_appearance',[]) if baked_audit else [],
        scenery_coverage=coverage,
        outer_grouping=outer_grouping,outer_band_m=2 if outer_grouping else None,outer_eligible_placements=len(outer_ids),
        baked_additions=len(extras['added']),baseline_removals=len(doc['removed']),
        native_meshes=sorted({scene['assets'][p['mesh']]['path'] for p in plants}),experimental_green=experimental_green,experimental_grass=experimental_grass,experimental_extra_meshes=list(experimental_extra_meshes),
        shared_mesh_reference=True,protected_existing_world_exports_unchanged=True,
        providers=provider_records,
        chunks=hashes,files=files,bytes=sum((directory/n).stat().st_size for n in files),
        seconds=round(time.perf_counter()-started,2),
        verification=('Baseline mesh variants require a visual drive. ' if include_baseline else '')+('Experimental Green boxthorn mesh swap is not validated in ACR. ' if experimental_green else '')+('Experimental Field Grass mesh swap is not validated in ACR. ' if experimental_grass else '')+('Experimental extra mesh variants are not validated in ACR. ' if experimental_extra_meshes else '')+'Binary readback, exact saved transforms, cluster bounds, streaming links and package dependencies passed. Visibility, appearance, collision, shadow cost and FPS require ACR. '+('All authored baseline objects were stripped and accounted for.' if include_baseline else 'Baseline scenery remains baked.'))
