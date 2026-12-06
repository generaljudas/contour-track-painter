"""Independent check of staged LiDAR archive wheel contact and mesh joins, without building a stage."""
import json
import struct
import numpy as np

from host import FORWARD, LOCAL, ROOT, load_reader
from triangle_index import TriangleIndex


def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


class Contact:
    def __init__(self, vertices, triangles):
        self.points=vertices[triangles]
        self.low=self.points[:,:,:2].min(axis=1)-.0001
        self.high=self.points[:,:,:2].max(axis=1)+.0001
        self.index=TriangleIndex(self.low,self.high)

    def elevation(self, xy):
        tri=self.points[self.index.at(*xy)]
        delta=xy-tri[:,0,:2]
        ab,ac=tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]
        area=cross2(ab,ac)
        u,v=cross2(delta,ac)/area,cross2(ab,delta)/area
        valid=(u>=-1e-6)&(v>=-1e-6)&(u+v<=1+1e-6)
        if not valid.any(): raise ValueError(f'Missing tyre contact at {xy}')
        z=(tri[:,0,2]+u*ab[:,2]+v*ac[:,2])[valid]
        if np.ptp(z)>.002: raise ValueError('Overlapping road faces disagree by over 2 mm')
        return float(z.mean())


def outside_join(loop,verts,faces):
    # Compare the outside edge of the complete fine corridor with the closest
    # boundary segment of the independently decoded outer-terrain mesh.
    edges=np.sort(np.vstack([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1)
    edges,n=np.unique(edges,axis=0,return_counts=True)
    endpoints=verts[edges[n==1]]
    diff=endpoints[:,1]-endpoints[:,0]
    length2=(diff[:,:2]**2).sum(axis=1)
    max_error=0.
    missed_length=0.
    for a,b in zip(loop,np.roll(loop,-1,axis=0)):
        err=0.
        for t in (.05,.5,.95):
            p=a+t*(b-a)
            d=p-endpoints[:,0]
            s=np.clip(np.sum(d[:,:2]*diff[:,:2],axis=1)/length2,0,1)
            err=max(err,float(np.linalg.norm(d-diff*s[:,None],axis=1).min()))
        max_error=max(max_error,err)
        if err>.002: missed_length+=np.linalg.norm((b-a)[:2])
    return dict(sampled_max_separation_m=max_error,edge_length_without_2mm_match_m=float(missed_length))


def check_course(folder,level):
    from stagegen.build import writers as W
    from stagegen.build.level import decode_components
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from native import import_path, unique
    from procmesh import read_component

    c=Container(str(folder/f'pakchunk99-{level}_9_P.utoc'))
    cp=Package(c.read(f'acr/Content/Levels/{level}/_Generated_/{FORWARD}.umap'))
    bp=Package(c.read(unique((p for p in c.files if p.endswith('BakedData.uasset')),'physics asset')))
    render=unique((e for e in cp.exports if e.name=='MeshComponent' and e.serial_size>100000),'large visible procedural mesh')
    visual,materials=read_component(cp.export_bytes(render))
    physical=W.read_baked_full(bp).meshes
    # Locate generated ground using positions decoded from the visible road.
    # Donor parking is several hundred metres outside the course, including at hairpins.
    surface=visual[0][0]/100
    lo,hi=surface.min(axis=0)-110,surface.max(axis=0)+110
    def nearby(mesh):
        xyz=mesh.vertices[:,[0,2,1]]
        return np.all(xyz.max(axis=0)>=lo) and np.all(xyz.min(axis=0)<=hi)
    ground=[m for m in physical if nearby(m)]
    if len(ground)!=6: raise ValueError(f'Expected six authored meshes around {level}, found {len(ground)}')
    xyz=[m.vertices[:,[0,2,1]] for m in ground]
    ix=[m.indices.reshape(-1,3) for m in ground]
    for v,i in zip(xyz,ix):
        tri=v[i]
        # Serialized winding is clockwise in UE XY / counterclockwise looking down on Kunos XZ.
        if np.any(cross2(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])>=0):
            raise ValueError(f'Inverted or collapsed native ground in {level}')
    if not np.array_equal(visual[0][1],ix[0]):raise ValueError('Road index buffers differ')
    error=float(np.max(abs(surface-xyz[0])))
    if error>.0002: raise ValueError('Mismatch between visible and physical road')
    road=xyz[0].reshape(-1,7,3)
    n=len(road)
    ls,lv,rs,rv=[v.reshape(n,-1,3) for v in xyz[1:5]]
    gaps=[np.linalg.norm(a-b,axis=1).max() for a,b in ((road[:,0],ls[:,-1]),(road[:,-1],rs[:,0]),
                                                       (ls[:,0],lv[:,-1]),(rs[:,-1],rv[:,0]))]
    if max(gaps)>.0002: raise ValueError('Discontinuity in a road/shoulder or shoulder/verge edge')
    # Verify full material-batched terrain also survived the visual packer.
    for j,mesh_ids in ((1,(1,3)),(2,(2,4,5))):
        v,i=visual[j]
        expected_v=np.vstack([xyz[k] for k in mesh_ids])
        idx=[];start=0
        for k in mesh_ids:
            idx.append(ix[k]+start)
            start+=len(xyz[k])
        error=max(error,float(np.max(abs(v/100-expected_v))))
        if error>.0002 or not np.array_equal(i,np.vstack(idx)): raise ValueError('Terrain render/contact mismatch')
    width=np.linalg.norm(road[:,-1,:2]-road[:,0,:2],axis=1)
    direction=(road[:,-1,:2]-road[:,0,:2])/width[:,None]
    wheelpaths=[road[:,3,:2]+offset*direction for offset in (-.8,.8)]
    visible_height=Contact(surface,visual[0][1])
    physical_height=Contact(xyz[0],ix[0])
    sz=0.; tested=0
    for line in wheelpaths:
        for a,b in zip(line,line[1:]):
            for f in (.1,.5,.9):
                xy=a+f*(b-a)
                sz=max(sz,abs(visible_height.elevation(xy)-physical_height.elevation(xy)))
                tested+=1
    if sz>.0003: raise ValueError('Wheel-height discrepancy exceeds 0.3 mm')
    centre=read_spline_points(cp,'CenterSpline')[1]/100
    np.testing.assert_allclose(centre,road[:,3],atol=.0002,rtol=0)
    components=[item for item in decode_components(cp) if item.root and item.loc is not None]
    spawn=unique((v for v in components if cp.exports[v.owner].name.startswith('BC_CompleStartTargetPoint_C_')),'start target').loc/100
    spawn_gap=float(spawn[2]-physical_height.elevation(spawn[:2]))
    if abs(spawn_gap-.65)>.015: raise ValueError(f'Unexpected authored spawn clearance {spawn_gap}')
    full=np.concatenate((lv[:,:-1],ls[:,:-1],road,rs[:,1:],rv[:,1:]),axis=1)
    loop=np.concatenate((full[:,0],full[-1,1:],full[-2::-1,-1],full[0,-2:0:-1]))
    legs=np.diff(centre,axis=0)
    lengths=np.linalg.norm(legs,axis=1)
    chain=np.r_[0,np.cumsum(lengths)]
    gates=[]
    for item in components:
        if not cp.exports[item.owner].name.startswith('RaceSector_'):
            continue
        # Forward gate actors stand 10 cm above the road. Project each actual
        # decoded actor onto the 3-D centreline to obtain its driving station.
        relative=item.loc/100-[0,0,.1]-centre[:-1]
        f=np.clip((relative*legs).sum(axis=1)/lengths**2,0,1)
        distances=np.linalg.norm(relative-f[:,None]*legs,axis=1)
        j=distances.argmin()
        if distances[j]>.002:
            raise ValueError(f'Native sector gate displaced {distances[j]:.3f} m')
        gates.append(float(chain[j]+f[j]*lengths[j]))
    gates.sort()
    if len(gates)!=4 or min(np.diff(gates))<=0:
        raise ValueError('Expected four distinct timing gates')
    return dict(world=level,physical_road_surface=import_path(bp,ground[0].material_ref),visible_road_material=import_path(cp,materials[0]),
                road_length_m=float(chain[-1]),sector_gate_stations_m=gates,timed_m=gates[-1]-gates[0],
                physical_ground_triangles=sum(len(i) for i in ix),all_contact_faces_face_up=True,
                ground_visual_indices_exact=True,max_ground_vertex_error_m=error,wheel_samples=tested,
                max_wheel_height_difference_m=sz,spawn_height_over_contact_m=spawn_gap,
                max_road_shoulder_verge_join_m=float(max(gaps)),survey_outer_join=outside_join(loop,xyz[5],ix[5]),
                hosted_baked_meshes_outside_course=len(physical)-len(ground))


def audit_menu(folder,stem,results):
    from stagegen.build import tables
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    from host import SOURCE

    archive=Container(str(folder/(stem+'.utoc')))
    variants=tables.Table(Package(archive.read(tables.T_VARIANTS)))
    tracks=tables.Table(Package(archive.read(tables.T_TRACKS)))
    template,=[k for k in tracks.handles(tracks.row(SOURCE),'TracksVariants') if k.endswith('FullForward')]
    stock=variants.row(template)
    original=struct.pack('<f',4.8)
    if stock.count(original)!=1:
        raise ValueError('Changed stock forward length layout')
    # Custom names make the row prefix variable. Derive the relative offset
    # from the stock distance and verify its following typed fields as an anchor.
    offset=stock.index(original)-len(stock)
    for result in results:
        row=variants.row(result['world']+'FullForward')
        if row[offset+4:offset+24]!=stock[offset+4:offset+24]:
            raise ValueError('Unexpected menu length field layout')
        total=1000*struct.unpack_from('<f',row,len(row)+offset)[0]
        pattern=b'\x00\x05'+variants.fname('SurfaceTypes')
        refs=[i for i in range(len(row)) if row.startswith(pattern,i)]
        if len(refs)!=5 or any(row[i-6:i-4]!=b'\x00\x07' for i in refs[-3:]):
            raise ValueError('Unexpected sector surface handles')
        surface_names=variants.handles(row,'SurfaceTypes')
        physical=result['physical_road_surface'].rsplit('/',1)[-1]
        expected={'PM_SurfaceGravelFine':'Gravel','PM_SurfaceTarmacSmooth':'Tarmac'}.get(physical)
        if expected is None or surface_names!=[expected]*5:
            raise ValueError(f"Menu surface and native road material differ for {result['world']}")
        sectors=[1000*struct.unpack_from('<f',row,i-4)[0] for i in refs[-3:]]
        if abs(total-result['timed_m'])>.02 or not np.allclose(sectors,np.diff(result['sector_gate_stations_m']),rtol=0,atol=.02):
            raise ValueError(f"Menu and on-road gate distances differ for {result['world']}")
        result['menu_timed_m']=total
        result['menu_sector_lengths_m']=sectors


def main(full=False):
    load_reader()
    from deployment import FULL_SURVEY_MENU, LIDAR_MENU_STEM
    from native import filehash
    target='lidar-full' if full else 'lidar'
    plan=json.loads((LOCAL/f'{target}-swap-plan.json').read_text())
    folder=ROOT/('out/LidarFullStages/deploy' if full else 'out/LidarStages/deploy')
    for name,records in plan['actions']['install'].items():
        if filehash(folder/name)!=records['sha256']: raise ValueError('Different plan input '+name)
    results=[check_course(folder,c['level']) for c in plan['menu']['courses']]
    audit_menu(folder,FULL_SURVEY_MENU if full else LIDAR_MENU_STEM,results)
    if full and min(r['timed_m'] for r in results)<3000:
        raise ValueError('Full stages require at least three kilometres between cooked gates')
    if full:
        for course in results:
            if course['survey_outer_join']['edge_length_without_2mm_match_m']>0:
                raise ValueError(f"Survey terrain leaves an open edge at the verge of {course['world']}")
    report=dict(plan=plan['plan_id'],build=plan['build'],source='staged deployment files',game_test='pending',courses=results)
    dest=folder.parent/'native-audit.json'
    dest.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
