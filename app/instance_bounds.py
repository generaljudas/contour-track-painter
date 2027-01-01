"""Index maps and 64-byte hierarchy nodes in Contour-generated scenery groups."""
from functools import lru_cache
import struct

import numpy as np

VERSION = 3
CAPACITIES = tuple(range(56, 449, 56))


def layout(body, count):
    """Read both directions of the supported tree order without searching for byte patterns."""
    return _checked(body, count)[:3]


def mesh_cache(body, count):
    """Return the span of field 9, after validating the surrounding property layout."""
    return _checked(body, count)[3]


def _checked(body, count):
    try:
        return _layout(body,count)
    except (IndexError,struct.error) as error:
        raise ValueError('Truncated Contour instance header.') from error


def _layout(body, count):
    from stagegen.extract.unversioned import Reader

    if count not in CAPACITIES:
        raise ValueError('Unexpected Contour instance capacity.')
    r = Reader(body)
    fields, zeros = r.header_full()
    expected = [2,3,4,9,10,15,26,29,30,31,36,161,174,191,220,231]
    extra = [i for i in fields if i in (18,20,21,32,74)]
    # Distant Welsh spruce combines a forced LOD with local canopy materials.
    # Neither property precedes the two instance maps. Require shadows off.
    spruce = extra == [32,74] and zeros == [114,119,216]
    if ((not spruce and extra not in ([],[32],[74],[18,20,21],[18,20,21,74]))
            or fields != sorted(expected+extra)
            or zeros not in ([216],[114,119,216])):
        raise ValueError('Unsupported Contour component properties.')
    if r.u32()!=count:
        raise ValueError('Unexpected sorted instance count.')
    start = r.p
    order = np.frombuffer(r.raw(4*count),'<i4')
    if r.u32()!=count:
        raise ValueError('Unexpected built instance count.')
    r.raw(48)
    if r.u8()!=1 or r.header()!=[0,1,2]:
        raise ValueError('Unexpected cached mesh bounds.')
    cached = slice(r.p, r.p + 56)
    r.raw(56)
    if r.u32()!=count:
        raise ValueError('Unexpected rendered instance count.')
    r.raw(4)
    for prop in extra:
        if prop < 26:
            r.raw(4)
    if r.u32()!=count:
        raise ValueError('Unexpected instance reorder count.')
    reverse = r.p
    inverse = np.frombuffer(r.raw(4*count),'<i4')
    if (order.min()<0 or order.max()>=count or
            not np.array_equal(inverse[order],np.arange(count))):
        raise ValueError('Native instance maps are not inverse permutations.')
    return order, start, reverse, cached


def align(buf, count):
    """Only for a new group whose matrices, placement IDs and bounds all use raw order."""
    order, start, reverse = layout(buf,count)
    identity = np.arange(count,dtype='<i4').tobytes()
    if order.tobytes()!=identity:
        for offset in (start,reverse):
            buf[offset:offset+4*count] = identity


@lru_cache(maxsize=12)
def _ranges(count, raw):
    """Require the children to partition each parent's instance range exactly once."""
    nodes = np.frombuffer(raw,'<i4').reshape(-1,4)
    if not len(nodes) or tuple(nodes[0,2:])!=(0,count-1):
        raise ValueError('Missing native cluster root.')
    visits = np.zeros(len(nodes),int)
    for i,(a,b,first,last) in enumerate(nodes):
        if not 0<=first<=last<count:
            raise ValueError('Invalid native cluster range.')
        if a==b==-1:
            continue
        if not i<a<=b<len(nodes):
            raise ValueError('Invalid native cluster children.')
        children = nodes[a:b+1]
        if (children[0,2]!=first or children[-1,3]!=last or
                not np.array_equal(children[:-1,3]+1,children[1:,2])):
            raise ValueError('Inconsistent native child ranges.')
        visits[a:b+1] += 1
    if np.any(visits[1:]!=1):
        raise ValueError('Disconnected native cluster tree.')
    # reduceat uses an exclusive stop. The last interval may end at the sentinel.
    ranges = nodes[:,2:].copy()
    ranges[:,1] += 1
    return ranges.ravel()


def hierarchy(body, tree, count):
    start, n = tree
    data = np.frombuffer(body,'<i4',16*n,start).reshape(n,16)
    ranges = _ranges(count,data[:,[3,7,8,9]].tobytes())
    return data.view('<f4'), ranges


def extrema(values, ranges, *, high=False):
    # Each adjacent start/stop pair describes one independent interval, including parents.
    padded = np.concatenate((values,values[:1]))
    return (np.maximum if high else np.minimum).reduceat(padded,ranges,axis=0)[::2]


def outward(values, *, high=False):
    """Avoid losing the outermost fraction of a centimetre to float32 rounding."""
    if not np.isfinite(values).all():
        raise ValueError('Nonfinite native cluster bounds.')
    with np.errstate(over='ignore',under='ignore'):
        saved = values.astype('<f4')
        mask = (saved<values) if high else (saved>values)
        saved[mask] = np.nextafter(saved[mask],np.float32(np.inf if high else -np.inf))
    if not np.isfinite(saved).all():
        raise ValueError('Native cluster bounds exceed the supported coordinate range.')
    return saved


def write(buf, tree, matrices, bounds, shift, *, legacy=False):
    count = len(matrices)
    if not legacy:
        align(buf,count)
    fields,ranges = hierarchy(buf,tree,count)
    low = extrema(bounds[:,0],ranges)-shift
    high = extrema(bounds[:,1],ranges,high=True)-shift
    fields[:,:3] = low if legacy else outward(low)
    fields[:,4:7] = high if legacy else outward(high,high=True)
    scales = np.linalg.norm(matrices[:,:3,:3],axis=2)
    fields[:,10:13] = extrema(scales,ranges)
    fields[:,13:16] = extrema(scales,ranges,high=True)


def verify(body, tree, bounds, shift, *, legacy=False):
    """Follow the serialized order, including padding, through every leaf and ancestor."""
    count = len(bounds)
    order, _, _ = layout(body,count)
    fields,ranges = hierarchy(body,tree,count)
    if not legacy:
        if not np.array_equal(order,np.arange(count)):
            raise ValueError('Native cluster order changed during encoding.')
        bounds = bounds[order]
    tolerance = .1 if legacy else 0.
    low = extrema(bounds[:,0],ranges)-shift
    high = extrema(bounds[:,1],ranges,high=True)-shift
    if not (np.all(fields[:,:3]<=low+tolerance) and np.all(fields[:,4:7]>=high-tolerance)):
        raise ValueError('A native culling node underbounds its instances.')


def move(buf, tree, matrices, low, high, mesh, component_box):
    """Expand existing boxes in saved order, including displaced legacy cells in a camber copy."""
    count = len(matrices)
    order, _, _ = layout(buf,count)
    fields, ranges = hierarchy(buf,tree,count)
    # Older dense builds rounded to the nearest float32, sometimes inward. Allow one
    # representable step before adding deltas, even when their maps are already aligned.
    with np.errstate(under='ignore'):
        lower = np.nextafter(fields[:,:3],np.float32(-np.inf))
        upper = np.nextafter(fields[:,4:7],np.float32(np.inf))
    lo = lower.astype(float)+extrema(low[order],ranges)
    hi = upper.astype(float)+extrema(high[order],ranges,high=True)
    if not np.array_equal(order,np.arange(count)):
        # Earlier Contour cells had raw-order boxes with a donor permutation. A shifted box
        # alone cannot repair the mismatch. Keep the map and include each assigned mesh.
        from native_foliage import mesh_corners
        centre = (fields[0,:3].astype(float)+fields[0,4:7])/2
        if mesh is None or np.max(np.abs(centre-np.mean(component_box,axis=0)))>=1.:
            raise ValueError('Cannot verify the mesh or coordinate frame of a legacy cluster.')
        slots = matrices[order]
        corners = mesh_corners(mesh)@slots[:,:3,:3]+slots[:,None,3,:3]
        lo = np.minimum(lo,extrema(corners.min(axis=1),ranges))
        hi = np.maximum(hi,extrema(corners.max(axis=1),ranges,high=True))
    fields[:,:3] = outward(lo)
    fields[:,4:7] = outward(hi,high=True)
    scales = np.linalg.norm(matrices[order,:3,:3],axis=2)
    fields[:,10:13] = extrema(scales,ranges)
    fields[:,13:16] = extrema(scales,ranges,high=True)
