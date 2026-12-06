"""Clear donor collision beneath a surveyed footprint while preserving ownership."""
import struct

import numpy as np

class SurveyFootprint:
    """Conservative XY occupancy: every cell touched by a surveyed triangle's bounds."""
    def __init__(self,bands,cell_m=16.):
        self.cell=cell_m
        flat=np.vstack([xyz[:,[0,2,1]] for _,xyz,_,_ in bands])
        self.minimum=flat.min(0)
        self.maximum=flat.max(0)
        self.origin=np.floor((self.minimum[:2]-.02)/cell_m)
        size=np.floor((self.maximum[:2]+.02)/cell_m).astype(int)-self.origin.astype(int)+1
        self.size=size
        grid=np.zeros(size+1,dtype=np.int32)
        for _,vertices,indices,_ in bands:
            tri=vertices[:,[0,2]][indices.reshape(-1,3)]
            lo=self.bin(tri.min(1)-.02)
            hi=self.bin(tri.max(1)+.02)+1
            # Difference-array rectangle rasterization; native float error + lateral guard.
            for x,y,sign in ((lo[:,0],lo[:,1],1),(hi[:,0],lo[:,1],-1),
                             (lo[:,0],hi[:,1],-1),(hi[:,0],hi[:,1],1)):
                np.add.at(grid,(x,y),sign)
        filled=(grid.cumsum(0).cumsum(1)[:-1,:-1]>0)
        self.sums=np.pad(filled.cumsum(0).cumsum(1),((1,0),(1,0)))

    def bin(self,xy):
        return (np.floor(np.asarray(xy)/self.cell)-self.origin).astype(int)

    def intersects(self,lo,hi):
        a=np.clip(self.bin(lo),0,self.size)
        b=np.clip(self.bin(hi)+1,0,self.size)
        total=self.sums[b[...,0],b[...,1]]+self.sums[a[...,0],a[...,1]]
        total-=self.sums[a[...,0],b[...,1]]+self.sums[b[...,0],a[...,1]]
        return total>0

    def mesh_requires_lowering(self,vertices,indices,ceiling):
        xyz=vertices[:,[0,2,1]]
        lo,hi=xyz.min(0),xyz.max(0)
        if hi[2]<=ceiling or not self.intersects(lo[:2],hi[:2]):
            return False
        triangles=xyz[indices.reshape(-1,3)]
        lo,hi=triangles.min(1),triangles.max(1)
        return bool(np.any((hi[:,2]>ceiling)&self.intersects(lo[:,:2],hi[:,:2])))


def mesh_vertex_offsets(raw,count):
    from stagegen.extract.bakeddata import _transform
    from stagegen.extract.unversioned import Reader
    r=Reader(raw)
    if r.header()!=[0,1,2,3] or r.u32()!=count:raise ValueError('Unsupported baked collision header')
    offsets=[]
    for _ in range(count):
        vertex=None
        for field in r.header():
            if field==0:_transform(r)
            elif field in (1,2,3):
                n=r.u32()
                if field==1:vertex=(r.p,n)
                r.p+=4*n
            elif field==4:r.i32()
            elif field==5:
                r.p+=16
                r.fstring()
            else:raise ValueError('Unexpected mesh collision field')
        if vertex is None:raise ValueError('Missing collision vertices')
        offsets.append(vertex)
    return offsets,r.p


def shape_records(raw):
    from stagegen.build.writers import SHAPE_SCHEMAS
    from stagegen.extract.unversioned import Reader
    r=Reader(raw)
    records=[]
    for _ in range(r.u32()):
        for kind in r.header():
            if kind==3:
                r.i32()
                continue
            if kind==4:
                r.p+=16
                r.fstring()
                continue
            for _ in range(r.u32()):
                positions={}
                for key in r.header():
                    positions[key]=r.p
                    r.p+=SHAPE_SCHEMAS[kind][key]
                centre=np.asarray(struct.unpack_from('<3d',raw,positions[0]))/100
                dims={0:(2,3,4),1:(1,),2:(2,3)}[kind]
                dim_offsets=[positions[k] for k in dims]
                values=np.array([struct.unpack_from('<f',raw,p)[0] for p in dim_offsets])
                # Sum full dimensions, giving a conservative bound on a rotated box,
                # a sphere or a tilted native capsule independent of Euler conventions.
                radius=np.sum(abs(values))/100
                records.append((centre,radius,positions[0],dim_offsets,values))
    if r.u32()!=0 or r.p!=len(raw):raise ValueError('Unexpected end of stock simple collision')
    return records


def lower_selected(pk,bf,foot,fit):
    from stagegen.build.zen_write import rewrite_package
    raw=bytearray(pk.export_bytes(pk.exports[0]))
    offsets,mid=mesh_vertex_offsets(raw,len(bf.meshes))
    if raw[mid:mid+len(bf.mid)]!=bf.mid:raise ValueError('Stock simple shape boundary mismatch')
    floor=float(fit['stock_physics_bounds_ue_m'][0][2])+1.0
    ceiling=float(foot.minimum[2])-4.
    usable=ceiling-floor-.02
    if usable<5:raise ValueError('Insufficient vertical room for underlying host objects')
    changed=[]
    for i,((pos,count),m) in enumerate(zip(offsets,bf.meshes,strict=True)):
        if not foot.mesh_requires_lowering(m.vertices,m.indices,ceiling):continue
        vertices=np.frombuffer(raw,'<f4',count,pos).reshape(-1,3)
        if not np.array_equal(vertices,m.vertices):raise ValueError('Unexpected baked vertex location')
        y=m.vertices[:,1]
        scale=min(1.,usable/max(float(np.ptp(y)),1e-12))
        vertices[:,1]=ceiling-.01+(y-y.max())*scale
        changed.append(i)
    shapes=shape_records(bf.mid)
    moved=0
    scaled=0
    for centre,radius,pos,dim_offsets,values in shapes:
        if centre[2]+radius<=ceiling or not foot.intersects(centre[:2]-radius,centre[:2]+radius):continue
        scale=min(1.,usable/max(2*radius,1e-12))
        if scale<1:
            for p,value in zip(dim_offsets,values,strict=True):struct.pack_into('<f',raw,mid+p,value*scale)
            scaled+=1
        struct.pack_into('<d',raw,mid+pos+16,(ceiling-.01-radius*scale)*100)
        moved+=1
    return rewrite_package(pk,{0:raw}),dict(lowered_stock_meshes=len(changed),
                      original_xy_preserved=True,lowered_stock_simple_shapes=moved,
                      size_reduced_simple_shapes=scaled,total_stock_simple_shapes=len(shapes),
                      protected_floor_m=floor,lowered_contact_ceiling_m=ceiling)
