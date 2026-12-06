"""Split the local pilot's UE 5.6 inline render streams without changing materials."""
import struct

import numpy as np


def split_indices(positions, triangles, axis, plane, crossings):
    """Return disjoint indexed halves. Cache intersections by the original edge."""
    elevation = positions[:,axis]-plane
    values = elevation[triangles]
    low = np.all(values<=0,axis=1)
    high = ~low & np.all(values>=0,axis=1)
    sides = [[triangles[low]], [triangles[high]]]
    for triangle in triangles[~(low | high)]:
        below,above = [],[]
        for a,b in zip(map(int,triangle),map(int,np.roll(triangle,-1))):
            av,bv = elevation[a],elevation[b]
            if av<=0:
                below.append(a)
            if av>=0:
                above.append(a)
            if av*bv<0:
                edge = (min(a,b),max(a,b))
                vertex = crossings.setdefault(edge,len(positions)+len(crossings))
                below.append(vertex)
                above.append(vertex)
        for polygon,side in zip((below,above),sides):
            side.append(np.array([(polygon[0],polygon[i],polygon[i+1])
                                  for i in range(1,len(polygon)-1)],dtype=np.uint32))
    return tuple(np.concatenate(side).astype(np.uint32) for side in sides)


def seam_edges(positions, axis, plane, edges):
    endpoints = np.array(list(edges),dtype=np.intp).reshape(-1,2)
    a,b = endpoints.T
    alpha = (np.float64(plane)-positions[a,axis])/(positions[b,axis]-positions[a,axis])
    return a,b,alpha[:,None]


def new_rows(stream, a, b, alpha, axis=None, plane=None):
    new = stream[a].astype(np.float64)*(1-alpha)+stream[b].astype(np.float64)*alpha
    if axis is not None:
        new[:,axis] = plane
    if np.issubdtype(stream.dtype,np.integer):
        new = np.rint(new)
    return new.astype(stream.dtype)


def extend_stream(stream, a, b, alpha, axis=None, plane=None):
    return np.concatenate((stream,new_rows(stream,a,b,alpha,axis,plane))).tobytes()


def interpolate_stream(stream, interpolation):
    count = len(stream)
    out = np.empty((count+sum(len(a) for a,_,_,_ in interpolation),stream.shape[1]),dtype=stream.dtype)
    out[:count] = stream
    for a,b,alpha,_ in interpolation:
        out[count:count+len(a)] = new_rows(out,a,b,alpha)
        count += len(a)
    return out.tobytes()


def partition_indices(positions, buffers, axis, planes, prebucket=False):
    """Split each buffer into ordered bands, sharing edge vertices across buffers."""
    remaining = list(buffers)
    regions = [[] for _ in remaining]
    interpolation = []
    if prebucket:
        # Most triangles fit in one band. Activate only crossing faces at their
        # first relevant plane so a stage-wide cut list stays cheap to traverse.
        fixed,mixed = [],[]
        for indices in buffers:
            field = positions[indices,axis]
            hi = np.searchsorted(planes,field.max(axis=1),side='left')
            lo = np.minimum(np.searchsorted(planes,field.min(axis=1),side='right'),hi)
            for selected,group in ((lo==hi,fixed),(lo!=hi,mixed)):
                ordered = np.argsort(lo[selected],kind='stable')
                offsets = np.searchsorted(lo[selected][ordered],np.arange(len(planes)+2))
                group.append(np.split(indices[selected][ordered],offsets[1:-1]))
        remaining = [indices[:0] for indices in remaining]
        count = len(positions)
        storage = np.empty((count+max(count//8,1024),positions.shape[1]),dtype=positions.dtype)
        storage[:count] = positions
        positions = storage[:count]
    for band,plane in enumerate(planes):
        crossings = {}
        for i,indices in enumerate(remaining):
            if prebucket:
                indices = np.concatenate((indices,mixed[i][band]))
            low,remaining[i] = split_indices(positions,indices,axis,plane,crossings)
            if prebucket:
                low = np.concatenate((fixed[i][band],low))
            regions[i].append(low)
        if crossings:
            a,b,alpha = seam_edges(positions,axis,plane,crossings)
            interpolation.append((a,b,alpha,plane))
            if prebucket:
                end = count+len(a)
                if end>len(storage):
                    storage = np.empty((max(end,len(storage)*2),positions.shape[1]),dtype=positions.dtype)
                    storage[:count] = positions
                storage[count:end] = new_rows(storage,a,b,alpha,axis,plane)
                count = end
                positions = storage[:count]
            else:
                width = positions.shape[1]
                positions = np.frombuffer(extend_stream(positions,a,b,alpha,axis,plane),
                                          positions.dtype).reshape(-1,width)
    for i,(bands,last) in enumerate(zip(regions,remaining,strict=True)):
        if prebucket:
            last = np.concatenate((fixed[i][-1],last))
        bands.append(last)
    return positions,regions,interpolation


def read_sections(data, lod):
    # Five uint32 fields, then five serialized bools. The LOD footer before the
    # streams is its source bounds, max deviation, cooked/inline and ray flags.
    stop = lod.pos_off-16-2-12-4-56
    triangle_count = lod.index_bufs[0][1]//(3*lod.index_bufs[0][2])
    matches = []
    for count in range(1,17):
        start = stop-40*count
        if start<4 or struct.unpack_from('<I',data,start-4)[0]!=count:
            continue
        records = [struct.unpack_from('<5I',data,start+40*i) for i in range(count)]
        expected = 0
        for _,first,num,lo,hi in records:
            if first!=expected or not 0<=lo<=hi<lod.n:
                break
            expected += num*3
        else:
            if expected==3*triangle_count:
                matches.append((start,records))
    if len(matches)!=1:
        raise ValueError('Unable to identify the cooked material sections')
    return matches[0]


def split_lod(data, lod, planes, project=None):
    if len(lod.index_bufs)!=2:
        raise ValueError('Expected exactly the main and depth-only triangle buffers')
    n,p = lod.n,lod.pos_off
    positions = np.frombuffer(data,'<f4',3*n,p).reshape(n,3)
    tangent_meta = p+12*n
    channels = struct.unpack_from('<I',data,tangent_meta+2)[0]
    tangent = tangent_meta+26
    uv_meta = tangent+8*n
    uv = uv_meta+8
    color_meta = uv+8*channels*n
    color = color_meta+18
    if (struct.unpack_from('<4I',data,p-16)!=(12,n,12,n)
            or channels not in (3,5)
            or struct.unpack_from('<6I',data,tangent_meta+2)!=(channels,n,1,0,8,n)
            or struct.unpack_from('<2I',data,uv_meta)!=(8,channels*n)
            or struct.unpack_from('<4I',data,color_meta+2)!=(4,n,4,n)
            or color+4*n!=lod.index_bufs[0][0]-12):
        raise ValueError('Unexpected mesh stream layout for this pilot')
    meshes = [np.frombuffer(data,f'<u{width}',size//width,offset).reshape(-1,3)
              for offset,size,width in lod.index_bufs]
    section_start,sections = read_sections(data,lod)
    buffers = [meshes[0][first//3:first//3+count] for _,first,count,_,_ in sections]+[meshes[1]]
    outside = [indices[:0] for indices in buffers]
    axis = 1
    coordinates = positions
    if project is not None:
        stations,near = project(positions)
        coordinates = np.c_[positions,stations]
        axis = 3
        for i,indices in enumerate(buffers):
            keep = near[indices].any(axis=1)
            buffers[i],outside[i] = indices[keep],indices[~keep]
        bounds = [stations[index] for index in buffers if len(index)]
        if not bounds:
            return [],None,None
        lo,hi = min(v.min() for v in bounds),max(v.max() for v in bounds)
        planes = tuple(p for p in planes if lo<p<hi)
        if not planes:
            return [],None,None
    vertices,bands,interpolation = partition_indices(coordinates,buffers,axis,planes,project is not None)
    if not interpolation and (len(planes)==1 or all(sum(bool(len(band)) for band in region)<=1 for region in bands)):
        return [],None,None

    total = len(vertices)
    grouped = [(*band,far) for band,far in zip(bands,outside,strict=True)]
    pieces = (np.concatenate([piece for section in grouped[:-1] for piece in section]),np.concatenate(grouped[-1]))
    section_counts = [tuple(map(len,region)) for region in bands[:-1]]
    stream_edits = [(p,tangent_meta,vertices[:,:3].astype('<f4').tobytes())]
    for start,count in ((p-12,total),(p-4,total),(tangent_meta+6,total),
                        (tangent_meta+22,total),(uv_meta+4,total*channels),
                        (color_meta+6,total),(color_meta+14,total)):
        stream_edits.append((start,start+4,struct.pack('<I',count)))
    streams = ((tangent,uv_meta,np.frombuffer(data,'i1',8*n,tangent).reshape(n,8)),
               (uv,color_meta,np.frombuffer(data,'<f4',2*channels*n,uv).reshape(n,2*channels)),
               (color,color+4*n,np.frombuffer(data,'u1',4*n,color).reshape(n,4)))
    for start,end,stream in streams:
        stream_edits.append((start,end,interpolate_stream(stream,interpolation)))
    first = 0
    for i,region in enumerate(section_counts):
        count = sum(region)+len(outside[i])
        indices = pieces[0][first//3:first//3+count]
        start = section_start+40*i+4
        stream_edits.append((start,start+16,struct.pack('<4I',first,count,indices.min(),indices.max())))
        first += 3*count
    widths = []
    for indices,(offset,size,width) in zip(pieces,lod.index_bufs):
        width = 4 if int(indices.max())>65535 else width
        widths.append(width)
        result = indices.astype(f'<u{width}').tobytes()
        stream_edits.append((offset-12,offset+size,struct.pack('<3I',int(width==4),1,len(result))+result))
    depth_off,depth_size,depth_width = lod.index_bufs[-1]
    end_depth = depth_off+depth_size
    serialized = end_depth-(p-18)-114
    trailer_bytes = struct.pack('<3I',serialized,depth_size,0)
    trailers = [end_depth+size for size in (44,56,68)
                if data[end_depth:end_depth+size]==bytes(8)+struct.pack('<I',1)+bytes(size-12)
                and data[end_depth+size:end_depth+size+12]==trailer_bytes]
    if len(trailers)!=1:
        raise ValueError('Unexpected inline LOD buffer-size trailer')
    trailer = trailers[0]
    growth = sum(len(buf)-(end-start) for start,end,buf in stream_edits)
    stream_edits.append((trailer,trailer+12,struct.pack('<3I',serialized+growth,
                        pieces[1].size*widths[1],0)))
    return (stream_edits,dict(old_vertices=n,new_vertices=total,sections=section_counts,
                              depth_regions=[len(region) for region in bands[-1]],outside_faces=[len(f) for f in outside]),
            (vertices,axis,planes,interpolation))


def split_render(data, planes, project=None, paint=None, witness=None):
    from stagegen.build.mesh_clip import Lod, find_lods

    lods = find_lods(data)
    if len(lods) not in (1,3):
        raise ValueError('Expected one or three inline render LODs')
    edits,reports,fields = [],[],[]
    for lod in lods:
        changes,report,field = split_lod(data,lod,planes,project)
        edits.extend(changes)
        reports.append(report)
        fields.append(field)
    result = bytearray(data)
    for start,end,replacement in sorted(edits,reverse=True):
        result[start:end] = replacement

    def relocated(offset):
        return offset+sum(len(buf)-(end-start) for start,end,buf in edits if end<=offset)

    check = []
    for old in lods:
        p = relocated(old.pos_off)
        stride,n,element,count = struct.unpack_from('<4I',result,p-16)
        if stride!=12 or element!=12 or n!=count:
            raise ValueError('Rebuilt position array failed readback')
        buffers = []
        for offset,_,_ in old.index_bufs:
            header = relocated(offset-12)
            wide,entry,byte_count = struct.unpack_from('<3I',result,header)
            if wide not in (0,1) or entry!=1 or not byte_count:
                raise ValueError('Rebuilt index header failed readback')
            buffers.append((header+12,byte_count,4 if wide else 2))
        check.append(Lod(p,n,buffers))
    for lod_index,(old,new,report,field) in enumerate(zip(lods,check,reports,fields,strict=True)):
        _,sections = read_sections(result,new)
        if report is None:
            continue
        if new.n!=report['new_vertices'] or len(new.index_bufs)!=len(old.index_bufs):
            raise ValueError('Rebuilt mesh buffer counts could not be read back')
        positions = np.frombuffer(result,'<f4',3*new.n,new.pos_off).reshape(-1,3)
        vertices,axis,levels,interpolation = field
        np.testing.assert_array_equal(positions,vertices[:,:3].astype('<f4'))
        if paint is not None:
            paint(old.n,new.n,interpolation)
        if witness is not None and lod_index==0:
            witness(vertices[old.n:])
        for index,(off,size,width) in enumerate(new.index_bufs):
            indices = np.frombuffer(result,f'<u{width}',size//width,off).reshape(-1,3)
            y = vertices[indices,axis]
            ranges = ([(0,report['depth_regions'])] if index else
                      [(first//3,counts) for (_,first,_,_,_),counts in zip(sections,report['sections'],strict=True)])
            for start,counts in ranges:
                for count,lo,hi in zip(counts,(-np.inf,*levels),(*levels,np.inf),strict=True):
                    assigned = y[start:start+count]
                    if np.any((assigned<lo)|(assigned>hi)):
                        raise ValueError('A serialized render triangle crosses a boundary or is in the wrong band')
                    start += count
    return bytes(result),reports
