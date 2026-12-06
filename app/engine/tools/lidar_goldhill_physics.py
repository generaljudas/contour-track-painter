"""Full surveyed Gold Hill contact with original Hafren collision ownership and layer ranges."""
import dataclasses
import struct

import numpy as np

from host import BAKED
from scene import fingerprint


def native_bands(road,fit):
    from lidar_native import collision_meshes
    if fingerprint(road)!=fit['road_sha256']:
        raise ValueError('Placement refers to a different survey mesh')
    rotation=np.asarray(fit['placement']['rotation'])
    offset=np.asarray(fit['placement']['origin_ue_m'])
    np.testing.assert_allclose(rotation@rotation.T,np.eye(3),rtol=0,atol=1e-12)
    if abs(np.linalg.det(rotation)-1)>1e-12:
        raise ValueError('Expected a rigid transform without reflection')
    bands=[]
    for name,m,material in collision_meshes(road):
        xyz=np.asarray(m['vertices'])@rotation+offset
        band=(name,xyz[:,[0,2,1]].astype('<f4'),np.asarray(m['triangles'])[:,[0,2,1]].astype('<u4').ravel(),material)
        bands.append(band)
    if len(bands)!=6 or bands[-1][0]!='survey-verge':
        raise ValueError('Expected the Gold Hill road, four contact bands and measured exterior')
    return bands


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


def build_physics(game,road,fit):
    """Return stock-named Zen BakedData bytes, ready for private packaging, and audit."""
    from lidar_collision_control import append_bodies
    from native import import_path
    from stagegen.build.writers import read_baked_full
    from stagegen.extract.zen import Package
    if fit['build']!=game.build:raise ValueError('Gold Hill fit references another game build')
    stock=Package(game.read(BAKED))
    original=read_baked_full(stock)
    bands=native_bands(road,fit)
    footprint=SurveyFootprint(bands)
    replaced,changes=lower_selected(stock,original,footprint,fit)
    base=Package(replaced)
    bf=read_baked_full(base)
    template=bf.meshes[10]
    if base.names[template.group]!='None':raise ValueError('Expected always-active original terrain owner')
    materials={import_path(base,m.material_ref):m.material_ref for m in bf.meshes}
    extra=[dataclasses.replace(template,vertices=v,indices=i,material_ref=materials[p]) for _,v,i,p in bands]
    native=append_bodies(base,bf,extra)
    return native,{**changes,**verify_physics(game,native,road,fit)}


def verify_physics(game,packaged_bytes,road,fit):
    """Open actual package and use the original transformed survey arrays as oracle."""
    from lidar_audit import Contact
    from lidar_collision_control import ground_below,verify_strides
    from native import import_path
    from stagegen.build import writers
    from stagegen.extract.zen import Package
    stock=Package(game.read(BAKED))
    pk=Package(packaged_bytes)
    original=writers.read_baked_full(stock)
    native=writers.read_baked_full(pk)
    n=len(original.meshes)
    additions=native.meshes[n:]
    bands=native_bands(road,fit)
    foot=SurveyFootprint(bands)
    ceiling=float(foot.minimum[2])-4.
    world_box=np.asarray(fit['stock_physics_bounds_ue_m'])
    if np.any(foot.minimum<world_box[0]) or np.any(foot.maximum>world_box[1]):
        raise ValueError('Gold Hill contact lies outside the stock physics volume')
    np.testing.assert_allclose([foot.minimum,foot.maximum],fit['placement']['ground_bounds_ue_m'],
                               rtol=0,atol=.0002)
    native_check=writers.check_baked(pk)
    group_counts=verify_strides(stock,pk,original,native,len(bands))
    if native.rest!=original.rest:raise ValueError('Stock simple layer groups or trailer differ')
    stock_unchanged=0
    for m,old in zip(native.meshes[:n],original.meshes,strict=True):
        if (m.soft_pkg!=old.soft_pkg or m.soft_asset!=old.soft_asset or m.soft_sub!=old.soft_sub or m.group!=old.group
                or m.material_ref!=old.material_ref or not np.array_equal(m.indices,old.indices)
                or not np.array_equal(m.extra,old.extra) or not np.array_equal(m.vertices[:,[0,2]],old.vertices[:,[0,2]])):
            raise ValueError('Stock mesh owner, material, XY or topology changed')
        equal=np.array_equal(m.vertices[:,1],old.vertices[:,1])
        stock_unchanged+=int(equal)
        # Newly flat native triangles must not collapse into invalid contact faces.
        if not equal:
            t=m.indices.reshape(-1,3)
            def nondegenerate(x):
                q=x[t]
                return np.any(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)
            if np.any(nondegenerate(old.vertices)&~nondegenerate(m.vertices)):
                raise ValueError('Stock vertical reduction introduced a degenerate triangle')
        if foot.mesh_requires_lowering(m.vertices,m.indices,ceiling):
            raise ValueError('A host triangle overlaps the protected survey projection')
    nr,orr=shape_records(native.mid),shape_records(original.mid)
    if len(nr)!=len(orr):raise ValueError('Stock simple-shape count changed')
    shape_unchanged=0
    protected=bytearray(native.mid)
    for (c,r,p,q,v),(oc,_,op,oq,ov) in zip(nr,orr,strict=True):
        if p!=op or q!=oq or not np.array_equal(c[:2],oc[:2]):
            raise ValueError('Changed XY or layout in stock simple shape')
        if c[2]+r>ceiling and foot.intersects(c[:2]-r,c[:2]+r):
            raise ValueError('A host primitive overlaps the surveyed contact')
        shape_unchanged+=int(np.array_equal(c,oc) and np.array_equal(v,ov))
        protected[p+16:p+24]=original.mid[p+16:p+24]
        for field in q:
            protected[field:field+4]=original.mid[field:field+4]
    if protected!=original.mid:
        raise ValueError('Changed stock simple-shape owners, rotations, flags or native layout')
    if len(additions)!=len(bands):raise ValueError('Unexpected appended Gold Hill mesh count')
    surface_counts={}
    for m,(name,verts,indices,material) in zip(additions,bands,strict=True):
        if (not np.array_equal(m.vertices,verts) or not np.array_equal(m.indices,indices)
                or import_path(pk,m.material_ref)!=material or pk.names[m.group]!='None'):
            raise ValueError('Archived survey triangle, position, layer or material changed: '+name)
        t=m.vertices[m.indices.reshape(-1,3)]
        if np.any(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])[:,1]<=0):raise ValueError('Bad authored winding '+name)
        surface_counts[name]=dict(vertices=len(verts),triangles=len(indices)//3,surface=material)
    rotation=np.asarray(fit['placement']['rotation'])
    offset=np.asarray(fit['placement']['origin_ue_m'])
    surveyed=np.asarray(road['driving_mesh']['vertices'])@rotation+offset
    src_faces=np.asarray(road['driving_mesh']['triangles'])
    native_v=additions[0].vertices[:,[0,2,1]]
    survey_height=Contact(surveyed,src_faces)
    native_height=Contact(native_v,additions[0].indices.reshape(-1,3))
    rows=surveyed.reshape(-1,7,3)
    # Explicit wheel lines plus near-edge, centre and intermediate positions across the road.
    probes=rows.copy()
    probes[:,0]=.99*rows[:,0]+.01*rows[:,3]
    probes[:,-1]=.99*rows[:,-1]+.01*rows[:,3]
    height_error=0.
    for fraction in (.25,.75):
        points=(probes[:-1]+fraction*(probes[1:]-probes[:-1])).reshape(-1,3)
        for xy in points[:,:2]:
            height_error=max(height_error,abs(survey_height.elevation(xy)-native_height.elevation(xy)))
    if height_error>.00035:raise ValueError('Gold Hill road contact disagrees with original survey')
    service={}
    for i,m in enumerate(original.meshes):
        if 'ServicePark' in stock.names[m.soft_pkg[0]]:
            if not np.array_equal(m.vertices,native.meshes[i].vertices):
                raise ValueError('Changed service area collision')
            service[i]=stock.names[m.soft_pkg[0]]
    # Positions previously decoded from the original Hafren persistent world.
    target_hits={}
    for name,point in [('service',[3244.78,1163.41,542.98]),('refuel',[3192.19,769.76,543.19])]:
        p=np.array(point)
        old_z=ground_below(p,stock,original)
        new_z=ground_below(p,pk,native)
        if old_z is None or new_z is None or abs(old_z-new_z)>1e-5:
            raise ValueError('Service or refuel target lost its original support')
        target_hits[name]=new_z
    return dict(native_check=native_check,stock_meshes=n,unchanged_stock_meshes=stock_unchanged,
                retained_stock_mesh_ranges_by_group=group_counts,stock_simple_shapes=len(nr),
                unchanged_simple_shapes=shape_unchanged,new_survey_bands=surface_counts,
                matched_wheel_and_width_rays=(len(rows)-1)*7*2,max_survey_ray_error_m=height_error,
                minimum_stock_clearance_below_all_survey_contact_m=float(foot.minimum[2])-ceiling,
                service_meshes_preserved=list(service),service_and_refuel_target_ground_distances_m=target_hits)
