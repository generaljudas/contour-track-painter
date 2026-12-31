"""Bake measured ground, ACR surfaces and gameplay into a private Hafren-derived world."""
import dataclasses
import hashlib
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path

import numpy as np
from stagegen.build import container_header as CH, writers as W
from stagegen.build.cityhash import name_hash
from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
from stagegen.build.rename import level_renamer, rename_package
from stagegen.build.wp_hash import read_grid
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.iostore import Container
from stagegen.extract.pacenote_table import read_pacenote_table
from stagegen.extract.splines import read_spline_points
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package
from stagegen.pacenotes import generate

from forest_streaming import STREAMING_PREFIX, asset_refs
from host import BAKED, CELL, FORWARD, LEVEL, REMIX, SOURCE
from lidar_host import REVERSE, cell_layers, main_world, reset_walls
from lidar_bounds import verify_bounds
from native import add_materials, dependencies, export_index, filehash, gameplay, import_path, path_name, pose, unique
from native import CONTOUR_START_LINE_M, contour_start_line, contour_start_poses
from stagegen.build.level import decode_components
from procmesh import MATERIALS, ORIGIN, make_sections, read_component

NOTES='acr/Content/Data/Pacenote/Tables/DT_PacenoteHafrenSouthForward.uasset'
BULK=LEVEL.removesuffix('.umap')+'.ubulk'
PHYS='/Game/Data/Gameplay/PhysicalMaterials/'
REGISTRY='acr/Content/Data/Gameplay/PhysicalMaterials/DA_PhysMaterialsMappingCommon.uasset'
ASPHALT='/Game/Environments/AlsaceS2Munster/AsphaltMaterial/MI_MunsterAsphalt1'
PHYS_ROAD={'asphalt':'PM_SurfaceTarmacSmooth','fine_gravel':'PM_SurfaceGravelFine'}
# PhysicsWorldBounds, in UE-aligned metres. Also stay inside the forward gameplay cell loading envelope.
MIN=np.array([-1950.,-964.,305.])
MAX=np.array([802.,2048.,534.])
PARK=np.array([-1880.,-890.,311.])


def finish_runout(road):
    length = road['station'][-1]
    if length < 3041:
        return road.get('finish_runout_m', 25.)
    if road.get('contour_ridge'):
        return road['event_timing_runout_m']
    return road.get('showcase_runout_m', road.get('authored_runout_m', min(120., length-3016.)))


def fit_world(road,placements):
    ground=np.vstack([m['vertices'] for m in [road['driving_mesh'],*road['terrain'].values()]])
    lo,hi=ground.min(axis=0),ground.max(axis=0)
    origin=(MIN+MAX-lo-hi)/2
    extended=(lo+origin<MIN+10).any() or (hi+origin>MAX-10).any()
    parked_overlap=lo[0]+origin[0]<PARK[0]+120 and lo[1]+origin[1]<PARK[1]+120
    if extended or parked_overlap:
        # Rigid translation; retain original road dimensions, elevation changes and cambers.
        # Place the course east of parked donor collision and above its highest point.
        origin[0]=max(origin[0],PARK[0]+120-lo[0])
        origin[2]=max(origin[2],345-lo[2])
        box=np.vstack((np.minimum([-2050,-965,304],np.floor(lo+origin-[100,100,40])),
                       np.maximum([805,2050,535],np.ceil(hi+origin+[100,100,75]))))
        road={**road,'native_bounds_m':box.tolist()}
    shift=origin-ORIGIN
    def moved(m): return {**m,'vertices':np.asarray(m['vertices'])+shift}
    result={**road,'centre':np.asarray(road['centre'])+shift,'mesh':moved(road['mesh']),
            'driving_mesh':moved(road['driving_mesh']),'terrain':{k:moved(m) for k,m in road['terrain'].items()}}
    if road.get('guardrail_boxes'):
        if road['surface'] != 'asphalt':
            raise ValueError('Guardrails require a paved survey.')
        # Like the visible pieces, boxes use survey metres until this single translation.
        result['guardrail_boxes'] = [[*(np.asarray(row[:3]) + origin), *row[3:]]
                                     for row in road['guardrail_boxes']]
    if road['station'][-1]>=3041:
        from lidar_walls import course_perimeters
        result['finish_runout_m'] = finish_runout(road)
        perimeter = result
        if road.get('contour_ridge'):
            if road['contour_ridge'] == 'reverse':
                # Reset walls need the forward winding even though the timing runs backwards.
                perimeter = dict(result, centre=result['centre'][::-1],
                                 mesh=dict(result['mesh'], vertices=result['mesh']['vertices'][::-1]))
        result['reset_loops_cm'] = course_perimeters(perimeter)
    instances=[{**p,'position':np.asarray(p['position'])+shift} for p in placements]
    if road.get('visual_terrain'):
        result['visual_terrain']={key:moved(m) for key,m in road['visual_terrain'].items()}
    return result,instances,origin


def _pavement_contacts(road):
    """Use the visible asphalt seam and the foot of each bank for tyre contact.

    Split the original contact faces in place, including their diagonals.
    Changes to the profile, camber or relief must reach both sides of a cut.
    The visual builder uses world centimetres, collision uses local metres.
    """
    from forest_pavement import _bank_limit, _clip_triangles, _lane_coordinates

    if road['surface'] != 'asphalt' or road['driving_columns'] != 7:
        raise ValueError('Forest pavement contact requires seven asphalt columns.')
    station = np.asarray(road['station'])
    driving = road['driving_mesh']
    lane = np.asarray(driving['vertices']).reshape(len(station), 7, 3)
    shoulders = ('left-shoulder', 'right-shoulder')
    terrain = road['terrain']
    banks = np.stack([np.asarray(terrain[key]['vertices']).reshape(len(station), 2, 3)
                      for key in shoulders])
    # Use the same centimetre inputs as procmesh.make_sections. Retain the
    # original metre positions for interpolation and all unsplit vertices.
    profile = _lane_coordinates(station, (lane+ORIGIN)*100., (banks+ORIGIN)*100.)

    def divide(mesh, field, **options):
        positions = np.asarray(mesh['vertices'])
        faces = np.asarray(mesh['triangles'])
        xyz, _, _, _, inside, outside = _clip_triangles(positions, faces, field.ravel(), **options)
        for ids in (inside, outside):
            used, remap = np.unique(ids, return_inverse=True)
            yield dict(vertices=xyz[used], triangles=remap.reshape(-1, 3))

    gravel = PHYS+PHYS_ROAD['fine_gravel']
    grass = PHYS+'PM_SurfaceGrass'
    asphalt, margin = divide(driving, profile.u, lane=True)
    yield 'road', asphalt, PHYS+PHYS_ROAD['asphalt']
    yield 'road-margin', margin, gravel
    for name, mesh in terrain.items():
        if name not in shoulders:
            yield name, mesh, grass
            continue
        i = shoulders.index(name)
        field = np.zeros((len(station), 2))
        field[:, i] = _bank_limit(profile.rise[i])
        field[[0, -1], i] = 1.
        if field.max() > 1.:
            mesh, bank = divide(mesh, field, bank=True)
            yield name.replace('-shoulder', '-bank'), bank, grass
        yield name, mesh, gravel


def ground_meshes(road):
    if road.get('forest_pavement_contact'):
        yield from _pavement_contacts(road)
        return
    yield 'road',road['driving_mesh'],PHYS+PHYS_ROAD[road['surface']]
    for name,m in road['terrain'].items():
        yield name,m,PHYS+('PM_SurfaceGravelHard' if name.endswith('-shoulder') else 'PM_SurfaceGrassWales')


def collision_meshes(road):
    for name,m,p in ground_meshes(road):
        if len(m['vertices'])<=60000:
            yield name,m,p
            continue
        # Each block references at most 60k unique vertices. Retaining contiguous
        # triangle order makes the partition exactly reversible during readback.
        v=np.asarray(m['vertices'])
        faces=np.asarray(m['triangles'])
        for i in range(0,len(faces),20000):
            used,ix=np.unique(faces[i:i+20000],return_inverse=True)
            yield name,dict(vertices=v[used],triangles=ix.reshape(-1,3)),p


def _rail_group(bf, ref, boxes):
    # ACR's fixed metal wall shape stores full dimensions and a UE rotation.
    # Only physical space uses centimetres. Keep the survey fit in metres.
    values = np.array(boxes, dtype=float)
    if (values.ndim != 2 or values.shape[1] != 9 or not np.all(np.isfinite(values))
            or np.any(values[:, 6:] <= 0)):
        raise ValueError('Invalid guardrail collision boxes')
    values[:, :3] *= 100.
    values[:, 6:] *= 100.
    header = W._hdr_for(list(range(9)), [5, 6])
    shapes = b''.join(header + struct.pack('<6d3fBB', *row, 1, 3) for row in values)
    owner = bf.meshes[10]
    soft = struct.pack('<4I', *owner.soft_pkg, *owner.soft_asset) + owner.soft_sub
    return (W._hdr(5) + struct.pack('<I', len(values)) + shapes
            + struct.pack('<IIi', 0, 0, ref) + soft)


def _rail_ranges(pk, bf, index, *, append=False):
    """Keep the host shape registry byte-for-byte except for one active span."""
    r = Reader(bf.rest)
    W._read_list(r)
    offset = None
    owners = []
    for _ in range(r.i32()):
        key, _number = r.i32(), r.i32()
        r.raw(2)
        if r.i32():
            raise ValueError('Unexpected removed entries in the collision registry')
        size_at = r.p
        count = r.i32()
        for _ in range(count):
            fields = {k: r.i32() for k in r.header()}
            start = fields.get(0, 0)
            if start <= index < start + fields.get(1, 0):
                owners.append(pk.names[key])
        if pk.names[key] == 'None':
            if offset is not None:
                raise ValueError('Multiple always-active collision groups')
            offset = (size_at, count, r.p)
    if bf.rest[r.p:] != bytes(4) or offset is None or owners != ([] if append else ['None']):
        raise ValueError('Guardrail shape registry failed verification')
    if append:
        size_at, count, end = offset
        bf.rest = (bf.rest[:size_at] + struct.pack('<i', count + 1) + bf.rest[size_at+4:end]
                   + W._hdr(2) + struct.pack('<ii', index, 1) + bf.rest[end:])


def _add_guardrails(pk, bf, ref, boxes, bounds):
    from forest_rails import MATERIAL
    if import_path(pk, ref) != MATERIAL or pk.names[bf.meshes[10].group] != 'None':
        raise ValueError('Guardrails require a registered metal wall and active owner')
    body = _rail_group(bf, ref, boxes)
    values = np.asarray(boxes)
    radius = np.linalg.norm(values[:, 6:], axis=1)[:, None]/2
    if np.any(values[:, :3]-radius < bounds[0]) or np.any(values[:, :3]+radius > bounds[1]):
        raise ValueError('Guardrail leaves the physics world')
    index, = struct.unpack_from('<I', bf.mid)
    if bf.mid[-4:] != bytes(4):
        raise ValueError('Unexpected end of collision data')
    _rail_ranges(pk, bf, index, append=True)
    bf.mid = struct.pack('<I', index+1) + bf.mid[4:-4] + body + bytes(4)


def _verify_guardrails(pk, bf, boxes):
    from forest_rails import MATERIAL
    ref = unique((-i-1 for i, obj in enumerate(pk.imports)
                  if obj >> 62 == 2 and import_path(pk, -i-1) == MATERIAL), 'guardrail material')
    if not bf.mid.endswith(_rail_group(bf, ref, boxes) + bytes(4)):
        raise ValueError('Guardrail collision differs from the visible layout')
    count, = struct.unpack_from('<I', bf.mid)
    _rail_ranges(pk, bf, count-1)



def baked_world(game,road):
    pk=Package(game.read(BAKED))
    bf=W.read_baked_full(pk)
    materials={import_path(pk,m.material_ref):m.material_ref for m in bf.meshes if m.material_ref<0}
    wanted={p for _,_,p in ground_meshes(road)}
    if road.get('guardrail_boxes'):
        from forest_rails import MATERIAL
        wanted.add(MATERIAL)
    registry=set(Package(game.read(REGISTRY)).imported_package_names())
    if wanted-registry: raise ValueError(f'Unregistered Kunos surface: {wanted-registry}')
    missing=sorted(wanted-materials.keys())
    if missing:
        pk,refs=add_materials(pk,game,missing)
        pk=dependencies(pk,0,add=list(refs.values()))
        materials.update(refs)
    sources=len(bf.meshes)
    template=bf.meshes[10]  # same always-active terrain owner and flags used by Extra Stages StageBuild
    if pk.names[template.group]!='None': raise ValueError('Donor template is not always active')
    from lidar_bounds import physics_brush
    _,_,centre,half=physics_brush(Package(game.read(LEVEL)))
    box=np.asarray(road.get('native_bounds_m',[(centre-half)/100,(centre+half)/100]))
    # Preserve the host collision and move only geometry under the new footprint.
    # A driven host and a Contour service-park comparison both use this approach.
    from lidar_collision_clear import SurveyFootprint, lower_selected, shape_records
    bands=[]
    for name,m,p in collision_meshes(road):
        xyz=np.asarray(m['vertices'])+ORIGIN
        if np.any(xyz.min(axis=0)<box[0]) or np.any(xyz.max(axis=0)>box[1]): raise ValueError('Out-of-bounds '+name)
        tris=np.asarray(m['triangles'],dtype=np.int64)
        if np.any(np.cross(xyz[tris[:,1]]-xyz[tris[:,0]],xyz[tris[:,2]]-xyz[tris[:,0]])[:,2]<=0):
            raise ValueError(f'Folded or inverted ground in {name}')
        if len(xyz)>60000: raise ValueError(f'{name} exceeds the native collision mesh vertex budget')
        bands.append((name,xyz[:,[0,2,1]].astype('<f4'),
                      np.ascontiguousarray(tris[:,[0,2,1]],dtype='<u4').ravel(),p))
    footprint=SurveyFootprint(bands)
    lowered,changes=lower_selected(pk,bf,footprint,{'stock_physics_bounds_ue_m':box.tolist()})
    pk=Package(lowered)
    bf=W.read_baked_full(pk)
    ceiling=float(footprint.minimum[2])-4.
    original=W.read_baked_full(Package(game.read(BAKED)))
    for m,old in zip(bf.meshes,original.meshes,strict=True):
        if footprint.mesh_requires_lowering(m.vertices,m.indices,ceiling):
            raise ValueError('A donor collision mesh overlaps the authored ground')
        if not np.array_equal(m.vertices,old.vertices):
            tri=m.indices.reshape(-1,3)
            def valid(vertices):
                q=vertices[tri]
                return np.any(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)
            if np.any(valid(old.vertices)&~valid(m.vertices)):
                raise ValueError('Clearing donor collision produced degenerate triangles')
    for centre,radius,*_ in shape_records(bf.mid):
        if centre[2]+radius>ceiling and footprint.intersects(centre[:2]-radius,centre[:2]+radius):
            raise ValueError('A donor collision shape overlaps the authored ground')
    template=bf.meshes[10]
    for _,vertices,indices,p in bands:
        bf.meshes.append(dataclasses.replace(template,vertices=vertices,indices=indices,material_ref=materials[p]))
    if road.get('guardrail_boxes'):
        _add_guardrails(pk, bf, materials[MATERIAL], road['guardrail_boxes'], box)
    return rewrite_package(pk,{0:W.baked_payload_full(bf,bf.meshes)}),sources,changes


def pack_world(game,level_name,updates,base):
    ren_level=level_renamer(SOURCE,level_name)
    private={path_name(p):'/Game/Stagegen/'+level_name+'/'+path_name(p)[6:] for p in [BAKED,NOTES]}
    def rename(n):
        head,dot,tail=n.partition('.')
        if head in private: return private[head]+dot+tail
        return ren_level(n)
    cells=sorted(p for p in game.index if p.startswith(f'acr/Content/Levels/{SOURCE}/_Generated_/'))
    if any(not p.endswith('.umap') for p in cells): raise ValueError('Unexpected companion of a gameplay cell')
    chunks=[]
    entries={}
    headers={}
    paths={}
    for p in [LEVEL,BULK,*cells,BAKED,NOTES]:
        dest='acr/Content/'+rename(path_name(p))[6:]+Path(p).suffix
        paths[p]=dest
        data=updates[p] if p in updates else game.read(p)
        c,i=game.index[p]
        oldid=CH.package_id(path_name(p))
        newid=CH.package_id(path_name(dest))
        if struct.unpack_from('<Q',c.chunk_ids[i])[0]!=oldid: raise ValueError('Source package id mismatch')
        if p!=BULK:
            data=rename_package(data,rename)
            package=Package(data)
            if package.name!=path_name(dest): raise ValueError('Renamed package path mismatch')
            if c.utoc not in headers:
                ix=c.chunk_index[container_header_chunk_id(c.container_id)]
                headers[c.utoc]=CH.parse(game.read_entry(c,ix))
            entries[newid]=CH.StoreEntry([CH.package_id(n) for n in package.imported_package_names()],
                                         headers[c.utoc].entries[oldid].shader_maps)
        chunks.append(ChunkIn(struct.pack('<Q',newid)+c.chunk_ids[i][8:],data,dest))
    cid=name_hash(base.name)
    chunks.append(ChunkIn(container_header_chunk_id(cid),CH.build(CH.ContainerHeader(cid,entries))))
    write_container(str(base),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    container=Container(str(base)+'.utoc')
    if set(container.files)!=set(paths.values()): raise ValueError('Incomplete world package set')
    for chunk in chunks:
        if container.read_entry(container.chunk_index[chunk.chunk_id])!=chunk.data: raise ValueError('Container readback mismatch')
    return paths,container


def verify_start_approach(road):
    """Check representative wheel contact along the surveyed approach on both starts."""
    from lidar_audit import Contact

    stations = np.asarray(road['station'])
    start = contour_start_line(road)
    poses = contour_start_poses(road)
    spawn = poses['BC_CompleStartTargetPoint_C'][0]
    finish = stations[-1] - road.get('finish_runout_m', 25)
    if stations[0] != 0 or not CONTOUR_START_LINE_M <= start < finish <= stations[-1]:
        raise ValueError('Both start modes need 40 m of surveyed road before the timing line and room for the finish.')
    mesh = road['driving_mesh']
    columns = road['driving_columns']
    first = max(0, np.searchsorted(stations, spawn - 2.) - 1)
    stop = min(len(stations), np.searchsorted(stations, start + 2.) + 1)
    triangles = np.asarray(mesh['triangles'])
    local = triangles[((triangles >= first * columns) & (triangles < stop * columns)).all(axis=1)]
    contact = Contact(np.asarray(mesh['vertices']) + ORIGIN, local)
    samples = np.linspace(spawn, start, int(np.ceil(start - spawn)) + 1)
    samples = np.unique(np.r_[samples, stations[(stations > spawn) & (stations < start)]])
    try:
        for station in samples:
            centre, rotation = pose(road, station)
            yaw = np.deg2rad(rotation[1])
            forward = np.array([np.cos(yaw), np.sin(yaw)])
            right = np.array([-forward[1], forward[0]])
            for axle in (-1.35, 1.35):
                for side in (-.85, .85):
                    xy = centre[:2] / 100 + axle * forward + side * right
                    contact.elevation(xy)
    except ValueError as exc:
        raise ValueError(f'The start approach loses road contact at {station:.1f} m. '
                         'Mark the start on a continuous surveyed road.') from exc
    return dict(spawn_station_m=spawn, quick_start_trigger_station_m=poses['BC_StartSequenceTrigger_C'][0],
                timing_line_station_m=start, drive_to_line_m=start - spawn,
                surveyed_road_behind_spawn_m=spawn, wheel_contact_samples=4 * len(samples))


def _contact_error(name, vertices, native, *, pavement):
    """Compare survey metres with the cooked native XZY tyre-contact buffer."""
    expected = np.asarray(vertices)+ORIGIN
    actual = native[:, [0, 2, 1]]
    if pavement:
        # Beyond 4096 m even a correctly rounded seam can be 0.244 mm
        # from the double input. Require the exact nearest native point,
        # and keep native steps below 1 mm (under 0.5 mm rounding error).
        rounded = expected.astype('<f4')
        if not np.array_equal(actual, rounded):
            raise ValueError('Unexpected native tyre-contact vertex in '+name)
        if not np.isfinite(rounded).all() or np.spacing(np.max(np.abs(rounded))) >= .001:
            raise ValueError('Insufficient native tyre-contact precision in '+name)
    error = float(np.max(np.abs(expected-actual)))
    if not pavement and error > .0002:
        raise ValueError(f'Ground readback discrepancy {error} m')
    return error


def verify_world(c,paths,game,road,visual_index,sections,palette,old_count,sequence=None,*,
                 stock_layer_eligibility=False,gameplay_plan=None,extra_visual_sections=0):
    main=Package(c.read(paths[LEVEL]))
    cp=Package(c.read(paths[CELL]))
    bp=Package(c.read(paths[BAKED]))
    grid=unique((e for e in main.exports if e.name.startswith('WorldPartitionRuntimeSpatialHash_')),'native spatial hash')
    stock=Package(game.read(LEVEL))
    physics_box=verify_bounds(stock,main,road)
    expected_grid=stock.export_bytes(stock.exports[export_index(stock,grid.name)])
    if sequence:
        from lidar_startup import promoted_grid
        expected_grid=promoted_grid(stock,expected_grid)
    if main.export_bytes(grid)!=expected_grid:
        raise ValueError('Forward build altered registered spatial grid')
    grid_data=main.export_bytes(grid)
    levels=read_grid(grid_data)[0]
    registered={main.exports[ref-1].name for lv in levels for group in lv.layer_cells for ref in group}
    forward=export_index(main,FORWARD)
    if forward+1 not in [v for group in levels[-1].layer_cells for v in group]:
        raise ValueError('Forward gameplay is missing from the top-level grid')
    rd=Reader(grid_data,4)
    if rd.u32()!=1 or rd.header()[:3]!=[0,2,3] or rd.fname(main.names)!='MainGrid':
        raise ValueError('Unrecognised native world partition grid')
    rd.i32()
    loading_range=rd.f32()/100
    spatial=unique((e for e in main.exports if e.outer==forward and e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')),'forward cell data')
    rd=Reader(main.export_bytes(spatial))
    if rd.header()!=[1,2,4,6]: raise ValueError('Unsupported forward cell bounds')
    rd.f32()
    bounds=np.array([rd.f64() for _ in range(6)]).reshape(2,3)/100
    if rd.u8()!=1 or rd.fname(main.names)!='MainGrid' or rd.i32()!=len(levels)-1:
        raise ValueError('Forward world partition bounds or level invalid')
    ground=np.vstack([m['vertices'] for _,m,_ in ground_meshes(road)])+ORIGIN
    if (ground.min(axis=0)<physics_box[0]).any() or (ground.max(axis=0)>physics_box[1]).any():
        raise ValueError('Cooked convex brush does not enclose the course')
    distance=np.linalg.norm(np.maximum(np.maximum(bounds[0,:2]-ground[:,:2],ground[:,:2]-bounds[1,:2]),0),axis=1)
    if distance.max()>=loading_range-10: raise ValueError('Ground or spawn outside active cell loading range')
    for e in main.exports:
        if not e.name.startswith(STREAMING_PREFIX): continue
        cell=e.name.removeprefix(STREAMING_PREFIX)
        path,world,_=asset_refs(main,e)
        deps=Package(c.read('acr/Content/'+path[6:]+'.umap'))
        if deps.name!=path or world!=main.name.split('/')[-1] or not any(x.name==world for x in deps.exports):
            raise ValueError(f'Unresolved streaming world {path}.{world}')
        record=main.exports[export_index(main,cell)]
        layers=cell_layers(main,main.export_bytes(record))
        if sequence and cell in sequence:
            if layers!=cell_layers(main,main.export_bytes(main.exports[forward])):
                raise ValueError('Sequence cell has a different data layer from Forward')
        elif stock_layer_eligibility:
            original=stock.exports[export_index(stock,cell)]
            if stock.export_bytes(original)!=main.export_bytes(record):
                raise ValueError(f'Changed stock streaming eligibility in {cell}')
        elif cell!=FORWARD and (not layers or set(layers)-set(REVERSE)):
            raise ValueError(f'Unexpected layer for {cell}')
        if cell not in registered:
            raise ValueError(f'Unexpected streaming record for {cell}')
    if sequence:
        from lidar_startup import check_sequence,cell_file
        check_sequence(main,lambda cell:Package(c.read(paths[cell_file(cell)])),
                       lambda cell:Package(game.read(cell_file(cell))),sequence,game.build)
    binding=unique((e for e in main.exports if e.name.startswith('BC_TrackAvatar_C_UAID_')),'track avatar')
    r=Reader(main.export_bytes(binding))
    if r.header()[:2]!=[0,11]: raise ValueError('Unexpected track avatar')
    r.i32()
    if (r.fname(main.names),r.fname(main.names))!=(bp.name,bp.exports[0].name):
        raise ValueError('Native track avatar does not resolve to stage physics')
    baked=W.read_baked_full(bp)
    if road.get('guardrail_boxes'):
        _verify_guardrails(bp, baked, road['guardrail_boxes'])
    meshes=baked.meshes
    visual,refs=read_component(cp.export_bytes(cp.exports[visual_index]))
    if len(visual)!=len(sections)+extra_visual_sections or len(refs)!=len(visual):
        raise ValueError('Unexpected visual section count')
    for (name,v,t),(rv,ri),ref in zip(sections,visual[:len(sections)],refs[:len(sections)],strict=True):
        if not np.array_equal(v,rv) or not np.array_equal(t[:,[0,2,1]],ri) or import_path(cp,ref)!=palette[name]:
            raise ValueError('Wrong visible geometry or material in '+name)
    error=0.
    contact_triangles = {}
    for (name,m,p),bm in zip(collision_meshes(road),meshes[old_count:],strict=True):
        error=max(error, _contact_error(name, m['vertices'], bm.vertices,
                                        pavement=road.get('forest_pavement_contact', False)))
        if p!=import_path(bp,bm.material_ref) or not np.array_equal(np.asarray(m['triangles'])[:,[0,2,1]].ravel(),bm.indices):
            raise ValueError('Physical indices or surface binding differ for '+name)
        if bp.names[bm.group]!='None': raise ValueError('Authored physics group must be always active')
        xyz=bm.vertices[bm.indices.reshape(-1,3)]
        if np.any(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])[:,1]<=0):
            raise ValueError('Native float32 contact triangle is degenerate or overturned in '+name)
        if road.get('forest_pavement_contact'):
            material = p.removeprefix(PHYS)
            contact_triangles[material] = contact_triangles.get(material, 0) + len(xyz)
    np.testing.assert_allclose(read_spline_points(cp,'CenterSpline')[1]/100,np.asarray(road['centre'])+ORIGIN,atol=1e-7,rtol=0)
    if 'reset_loops_cm' in road:
        np.testing.assert_allclose(read_spline_points(cp,'ContourSpline')[1],road['reset_loops_cm'][0],atol=.0001,rtol=0)
    if gameplay_plan is not None:
        from lidar_goldhill_gameplay import verify_gameplay
        verify_gameplay(Package(game.read(CELL)),cp,road,gameplay_plan,bp)
    else:
        length=road['station'][-1]
        roles={'BC_CompleStartTargetPoint_C':(7,0.65),'BC_StartSequenceTrigger_C':(15,0.1),
               'BC_EndSequenceTrigger_C':(length-7,0.1),'BC_PostRaceCamera_C':(length-4,2.2)}
        if road.get('contour_long_start'):
            roles.update(contour_start_poses(road))
        comps=[item for item in decode_components(cp) if item.root and item.loc is not None]
        for name,(s,h) in roles.items():
            comp=unique((v for v in comps if cp.exports[v.owner].name.startswith(name)),name)
            np.testing.assert_allclose(comp.loc,pose(road,s,h)[0],rtol=0,atol=.001)
        actual=np.array([v.loc for v in comps if cp.exports[v.owner].name.startswith('RaceSector_')])
        expected=np.array([pose(road,s,.1)[0] for s in np.linspace(16,length-road.get('finish_runout_m',25),4)])
        if road.get('contour_long_start'):
            expected = np.array([pose(road, s, .1)[0] for s in np.linspace(
                contour_start_line(road), length - road.get('finish_runout_m', 25), 4)])
        if len(actual)!=4 or np.max(np.min(np.linalg.norm(actual[:,None]-expected,axis=2),axis=0))>.001:
            raise ValueError('Native timing gate locations do not match the route')
    return dict(physics_check=W.check_baked(bp),physics_bounds_ue_m=physics_box.tolist(),
                expanded_native_volume='native_bounds_m' in road,max_ground_axis_error_m=error,visible_triangles=sum(len(t) for _,t in visual),
                registered_grid_cells=len(registered),physics_surface=import_path(bp,meshes[old_count].material_ref),
                gameplay_cell_bounds_ue_m=bounds.tolist(),gameplay_cell_loading_range_m=loading_range,
                ground_max_horizontal_distance_to_cell_m=float(distance.max()),verified_spawn_gates_camera=True,
                baked_sha256=hashlib.sha256(bp.d).hexdigest(),
                **({'pavement_contact_triangles': contact_triangles} if contact_triangles else {}))


def build_world(game,level_name,road,placements,out,*,archive_name=None,restore_sequence_cells=False,
                stock_layer_eligibility=False,pace_note_edits=None):
    """Write world files to an isolated build directory. The caller owns shared menu integration."""
    if not re.fullmatch('[A-Za-z][A-Za-z0-9]{2,56}',level_name) or level_name==SOURCE: raise ValueError('Unsafe world name')
    archive_name=archive_name or level_name
    if not re.fullmatch('[A-Za-z][A-Za-z0-9]{2,60}',archive_name): raise ValueError('Unsafe archive name')
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(out).free<450*1024**2: raise ValueError('Allow at least 450 MiB of temporary output per course')
    road,instances,origin=fit_world(road,placements)
    start_approach = verify_start_approach(road) if road.get('contour_long_start') else None
    sections=make_sections({**road,'mesh':road['driving_mesh']},instances)
    palette={**MATERIALS}
    if road.get('visual_terrain'):
        palette['backdrop']=palette['soil']
    if road['surface']=='asphalt': palette['road']=ASPHALT
    main,visibility=main_world(game,road,stock_layer_eligibility=stock_layer_eligibility)
    cell,visual_index,timings=gameplay(game,road,sections,material_palette=palette,road_columns=road['driving_columns'])
    cell,walls=reset_walls(cell,road)
    baked,old_count,collision_changes=baked_world(game,road)
    tpk=Package(game.read(NOTES))
    line=np.asarray(road['centre'])
    note_report=None
    if start_approach and 'event_timing_start_m' not in road:
        from lidar_notes import long_notes
        notes, note_report = long_notes(line, road['station'], timings[-1], read_pacenote_table(tpk),
                                        start=timings[0])
    elif 'finish_runout_m' in road:
        from lidar_notes import long_notes
        notes,note_report=long_notes(line,road['station'],timings[-1],read_pacenote_table(tpk))
        if road.get('contour_ridge'):
            from ridge_route import group_calls
            notes, note_report = group_calls(notes, note_report, line, road['station'], timings[0],
                                             road['contour_ridge'] == 'reverse')
    else:
        notes=[W.NoteOut(float(n.s),30,n.text.split()) for n in generate(line)]
    overrides, expected_notes = {}, notes
    if pace_note_edits is not None:
        from pace_note_edits import apply
        overrides, expected_notes = apply(notes, pace_note_edits, timings[0], timings[-1])
        if note_report is not None:
            note_report['draft_edits'] = pace_note_edits
            note_report['rows'] = len(expected_notes)
            note_report['shortest_gap_m'] = min(
                (b.distance - a.distance for a, b in zip(expected_notes, expected_notes[1:])),
                default=None)
    body,names=W.pacenote_payload(tpk,notes,overrides=overrides)
    updates={LEVEL:main,CELL:cell,BAKED:baked,NOTES:rewrite_package(tpk,{0:body},names)}
    sequence=None
    if restore_sequence_cells:
        from lidar_startup import restore_sequence_files
        updates[LEVEL],sequence_files,sequence=restore_sequence_files(game,main,cell,road)
        updates.update(sequence_files)
        if not stock_layer_eligibility:
            visibility['reverse_only_cells']-=len(sequence)
        visibility['forward_sequence_cells']=len(sequence)
    with tempfile.TemporaryDirectory(prefix='native-',dir=out) as tmp:
        base=Path(tmp)/f'pakchunk99-{archive_name}_9_P'
        paths,c=pack_world(game,level_name,updates,base)
        checks=verify_world(c,paths,game,road,visual_index,sections,palette,old_count,sequence,
                            stock_layer_eligibility=stock_layer_eligibility)
        saved=read_pacenote_table(Package(c.read(paths[NOTES])))
        if len(saved)!=len(expected_notes) or any(s.tokens!=n.tokens or abs(s.distance-n.distance)>.001 or abs(s.length-n.length)>.001
                                                 for s,n in zip(saved,expected_notes)):
            raise ValueError('Archived forward pacenote rows disagree with route stationing')
        files={p.name:filehash(p) for p in sorted(Path(tmp).glob(base.name+'.*'))}
        report=dict(build=game.build,level=level_name,level_path=path_name(paths[LEVEL]),files=files,
                    sector_stations_m=timings,origin_ue_m=origin.tolist(),packages=len(paths),visible_sections=len(sections),
                    surveyed_finish_runout_m=float(road['station'][-1]-timings[-1]),
                    placements=len(instances),pacenotes=len(expected_notes),host_collision=collision_changes,
                    reset_walls=walls,visibility=visibility,game_test='pending',**checks)
        if note_report is not None:report['pace_note_review']=note_report
        if start_approach: report['start_approach'] = start_approach
        if sequence: report['restored_sequence_cells']=sequence
        manifest=Path(tmp)/'native-manifest.json'
        manifest.write_text(json.dumps(report,indent=2),encoding='utf-8')
        for name in [*files,manifest.name]: (Path(tmp)/name).replace(out/name)
    return report
