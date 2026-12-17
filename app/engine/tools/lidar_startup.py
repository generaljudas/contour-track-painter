"""Fit the two Forward sequence cells and their child triggers to the survey."""
import struct

import numpy as np
from stagegen.build import writers as W
from stagegen.build.level import decode_components
from stagegen.build.wp_hash import CELLDATA_SIZES, _write_levels, read_grid
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package

from host import CELL, FORWARD
from lidar_host import cell_layers, class_fields, property_map, skip_value
from native import export_index, unique


SEQUENCES = {
    'A0I1JHQ2458PSST2XD0UTWQ2I': (
        ('BC_StopMarshalStartSequence', 'BC_StartSequenceTrigger'),
        ('BC_MarshalStartEndSequenceDoc', 'BC_CompleStartTargetPoint'),
    ),
    '0QY7AIYF1F7BYQ1BH0V2NX22R': (
        ('BC_StopMarshalEndSequence', 'BC_EndSequenceTrigger'),
        ('BC_MarshalStartEndSequencePC', 'BC_EndSequenceTrigger'),
    ),
}


def cell_file(cell):
    return CELL.replace(FORWARD,cell)


def streaming_grid(main):
    return unique((i for i,e in enumerate(main.exports)
                   if e.name.startswith('WorldPartitionRuntimeSpatialHash_')),'spatial grid')


def promoted_grid(main, data):
    levels, i, j, _ = read_grid(data)
    forward = export_index(main,FORWARD)+1
    target, = [group for group in levels[-1].layer_cells if forward in group]
    for cell in SEQUENCES:
        ref = export_index(main,cell)+1
        old, = [group for level in levels[:-1] for group in level.layer_cells if ref in group]
        if ref in target or old.count(ref)!=1:
            raise ValueError('Ambiguous sequence cell grid membership')
        old.remove(ref)
        target.append(ref)
    return data[:i]+_write_levels(levels)+data[j:]


def cell_data_prefix(main,cell):
    parent=export_index(main,cell)
    i=unique((i for i,e in enumerate(main.exports) if e.outer==parent
              and e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')),'cell metadata')
    data=main.export_bytes(main.exports[i])
    r=Reader(data)
    for f in r.header():
        r.raw(CELLDATA_SIZES[f])
    return i,data[:r.p],data[r.p:]


def restore_streaming(main):
    grid=streaming_grid(main)
    payload={grid:promoted_grid(main,main.export_bytes(main.exports[grid]))}
    forward=main.export_bytes(main.exports[export_index(main,FORWARD)])
    if Reader(forward).header_full()!=([0,3,9,11],[]):
        raise ValueError('Unexpected Forward cell mode')
    layers=cell_layers(main,forward)
    if len(layers)!=1:
        raise ValueError('Expected one Forward data layer')
    # The generated Forward envelope already encloses the surveyed road. Copy
    # those properties to the two restored cells; keep their own debug tails.
    _,prefix,_=cell_data_prefix(main,FORWARD)
    for cell in SEQUENCES:
        i=export_index(main,cell)
        restored=cell_layers(main,main.export_bytes(main.exports[i]),layers)
        r=Reader(restored)
        if r.header_full()!=([0,2,3,9,11],[]):
            raise ValueError('Unexpected sequence cell mode')
        streaming_ref=r.i32()
        if r.u8()!=1: raise ValueError('Expected spatial source cell')
        payload[i]=W._hdr_for([0,3,9,11])+struct.pack('<i',streaming_ref)+restored[r.p:]
        index,_,tail=cell_data_prefix(main,cell)
        payload[index]=prefix+tail
    return rewrite_package(main,payload)


def anchors(forward):
    components=decode_components(forward)
    return {key:unique((c for c in components if c.root and c.loc is not None
                        and forward.exports[c.owner].name.startswith(key+'_C_')),key)
            for key in {role for roles in SEQUENCES.values() for _,role in roles}}


def marshal_pose(pk,name,fields):
    owner=unique((i for i,e in enumerate(pk.exports) if e.name.startswith(name+'_C_UAID_')),name)
    i=unique((i for i,e in enumerate(pk.exports) if e.outer==owner and e.name=='BodySkeletalMesh'),'marshal body')
    data=pk.export_bytes(pk.exports[i])
    r=Reader(data)
    present,zeros=r.header_full()
    if zeros or present != [3,72,73,117,238,239,262]:
        raise ValueError('Unexpected marshal component layout')
    if (fields[234][0],fields[238][0],fields[239][0])!=('AttachParent','RelativeLocation','RelativeRotation'):
        raise ValueError('Unsupported CrowdSkeletalMeshComponent properties')
    for field in present[:4]: skip_value(r,fields[field][1])
    offset=r.p
    loc=np.array(struct.unpack('<3d',r.raw(24)))
    rot=np.array(struct.unpack('<3d',r.raw(24)))
    return i,offset,loc,rot


def trigger_links(pk):
    links=[]
    for i,e in enumerate(pk.exports):
        if '_SplineEventTrigger_CAT_' not in e.name: continue
        root,=[q for q in pk.exports if q.outer==i and q.name=='Root']
        r=Reader(pk.export_bytes(root))
        if r.header()!=[1]: raise ValueError('Expected trigger Root.AttachParent')
        child_component=pk.exports[r.i32()-1]
        if child_component.name not in ('Start','ComeCloser'):
            raise ValueError('Unexpected marshal trigger component')
        r=Reader(pk.export_bytes(child_component))
        if r.header()[:2]!=[1,6] or r.i32()!=i+1:
            raise ValueError('Invalid marshal ChildActor link')
        body=pk.exports[r.i32()-1]
        if body.name!='BodySkeletalMesh' or body.outer!=child_component.outer:
            raise ValueError('Trigger detached from its marshal')
        links.append((e.name,child_component.name,pk.exports[body.outer].name))
    return links


def guide_ground(road, world_cm):
    """Use the actual triangle below the guide, including road camber."""
    from procmesh import ORIGIN
    from scene import Ground
    point = world_cm[:2] / 100 - ORIGIN[:2]
    meshes = dict(lane=road['driving_mesh'], **road['terrain'])
    hit = Ground(dict(road, terrain=meshes)).sample(*point)
    if hit is None:
        raise ValueError('The start marshal needs surveyed ground beside the timing line.')
    return float(hit[0] + ORIGIN[2])


def guide_events(road, location, yaw):
    from native import pose, contour_start_poses
    spawn, line = 7., 15.
    if road.get('contour_long_start'):
        starts = contour_start_poses(road)
        spawn = starts['BC_CompleStartTargetPoint_C'][0]
        line = starts['BC_StartSequenceTrigger_C'][0]
    # The donor Start event is about 75 m before the trigger. On the
    # shorter approach that would project off the beginning of the spline.
    stations = {'Start': spawn, 'ComeCloser': max(spawn + 3., line - 23.)}
    co, si = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))
    inverse = np.array([[co, si, 0], [-si, co, 0], [0, 0, 1]])
    return {name: dict(station_m=station,
                       relative_cm=(inverse @ (pose(road, station)[0] - location)).tolist())
            for name, station in stations.items()}


def event_payload(pk, name, relative):
    i = export_index(pk, name)
    data = pk.export_bytes(pk.exports[i])
    r = Reader(data)
    if r.header_full() != ([1, 6, 10, 38, 46], [37]):
        raise ValueError('Unexpected start marshal child transform')
    at = r.p + 8  # ChildActor and AttachParent precede RelativeLocation.
    return i, data[:at] + struct.pack('<3d', *relative) + data[at+24:]


def move_sequence(pk,cell,source,dest,fields,road=None):
    # Standalone legacy writers use different start plans and coordinate frames.
    payload={}
    report={}
    for role,anchor in SEQUENCES[cell]:
        old,new=source[anchor],dest[anchor]
        i,at,pos,rot=marshal_pose(pk,role,fields)
        delta=pos-old.loc
        if np.linalg.norm(delta)>700:
            raise ValueError(f'{role} is over 7 m from its original {anchor}')
        yaw=new.rot[1]-old.rot[1]
        angle=np.deg2rad(yaw)
        co,si=np.cos(angle),np.sin(angle)
        rotated=delta.copy()
        rotated[:2]=[[co,-si],[si,co]]@delta[:2]
        transformed=new.loc+rotated
        rot[1]=(rot[1]+yaw+180)%360-180
        if road is not None and role == 'BC_StopMarshalStartSequence':
            transformed[2] = guide_ground(road, transformed) * 100
            events = guide_events(road, transformed, rot[1])
            for name, event in events.items():
                index, raw = event_payload(pk, name, event['relative_cm'])
                payload[index] = raw
        data=bytearray(pk.export_bytes(pk.exports[i]))
        struct.pack_into('<6d',data,at,*transformed,*rot)
        payload[i]=data
        report[role]=dict(anchor=anchor,offset_m=float(np.linalg.norm(delta)/100),
                          world_position_m=(transformed/100).tolist(),rotation_deg=rot.tolist())
        if road is not None and role == 'BC_StopMarshalStartSequence':
            report[role]['events'] = events
    links=trigger_links(pk)
    expected={'Start','ComeCloser'} if 'BC_StopMarshalStartSequence' in report else {'ComeCloser'}
    if len(links)!=len(expected) or {name for _,name,_ in links}!=expected:
        raise ValueError('Incomplete marshal trigger links')
    return rewrite_package(pk,payload),dict(marshals=report,child_trigger_links=links)


def restore_sequence_files(game,main_bytes,forward_bytes,road):
    source=anchors(Package(game.read(CELL)))
    dest=anchors(Package(forward_bytes))
    fields=class_fields(property_map(game.build),'CrowdSkeletalMeshComponent')
    files={}
    report={}
    for cell in SEQUENCES:
        path=cell_file(cell)
        files[path],report[cell]=move_sequence(Package(game.read(path)),cell,source,dest,fields,road)
    return restore_streaming(Package(main_bytes)),files,report


def check_sequence(main,read_cell,stock_cell,report,build):
    fields=class_fields(property_map(build),'CrowdSkeletalMeshComponent')
    levels=read_grid(main.export_bytes(main.exports[streaming_grid(main)]))[0]
    fwd_group,=[group for group in levels[-1].layer_cells if export_index(main,FORWARD)+1 in group]
    _,prefix,_=cell_data_prefix(main,FORWARD)
    for cell,record in report.items():
        ref=export_index(main,cell)+1
        if fwd_group.count(ref)!=1 or any(ref in group for level in levels[:-1] for group in level.layer_cells):
            raise ValueError('Sequence cell not exclusively registered with Forward')
        meta=main.export_bytes(main.exports[ref-1])
        if Reader(meta).header()!=[0,3,9,11] or cell_data_prefix(main,cell)[1]!=prefix:
            raise ValueError('Restored sequence cell does not share Forward streaming bounds')
        pk,original=read_cell(cell),stock_cell(cell)
        changed=[]
        for role,pose in record['marshals'].items():
            i,at,loc,rot=marshal_pose(pk,role,fields)
            np.testing.assert_allclose(loc/100,pose['world_position_m'],rtol=0,atol=1.e-9)
            np.testing.assert_allclose(rot,pose['rotation_deg'],rtol=0,atol=1.e-9)
            before=original.export_bytes(original.exports[i])
            after=pk.export_bytes(pk.exports[i])
            if before[:at]!=after[:at] or before[at+48:]!=after[at+48:]:
                raise ValueError('Unexpected change outside marshal transform')
            changed.append(i)
            for name, event in pose.get('events', {}).items():
                index, expected = event_payload(original, name, event['relative_cm'])
                if pk.export_bytes(pk.exports[index]) != expected:
                    raise ValueError('Archived marshal child transform changed')
                changed.append(index)
        if len(original.exports)!=len(pk.exports) or any(original.export_bytes(e)!=pk.export_bytes(pk.exports[i])
                         for i,e in enumerate(original.exports) if i not in changed):
            raise ValueError('Unexpected change to incidental actor, component or level membership')
        if trigger_links(pk)!=record['child_trigger_links']:
            raise ValueError('Archived marshal trigger links do not resolve')
        record['other_exports_byte_identical_to_stock']=len(pk.exports)-len(changed)
