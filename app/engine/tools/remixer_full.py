"""Cut the full driven route by distance along its unchanged forward spline."""
import json
import re
import shutil
import struct
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from cooked_seam import interpolate_stream, partition_indices, split_render
from deployment import FULL_NAMES, MICRO_NAMES, digest, validate_root
from host import FORWARD, LOCAL, ROOT, StageFiles, load_reader
from menu_swap import require_file
from remixer_baseline import BASELINE
from remixer_seam import LEVEL, MICRO_OUTPUT, export_world
from scene import fingerprint
from small_tiles import sample_heights


OUTPUT = ROOT/'out/RemixerFull7'
PIECE_M = 7.
CORRIDOR_M = 24.
TILE = re.compile(r'Track(\d{4})_(?:GEN|Road_|Terrain_)')
FALLBACK = 'SM_WalesS4HafrenSouthTerrain0100'


class RouteStation:
    def __init__(self, centre):
        from scipy.spatial import cKDTree

        self.stations = np.r_[0.,np.linalg.norm(np.diff(centre,axis=0),axis=1).cumsum()]
        self.centre = centre
        self.lower = centre.min(axis=0)-CORRIDOR_M
        self.upper = centre.max(axis=0)+CORRIDOR_M
        dense_s = np.unique(np.r_[np.linspace(0,self.stations[-1],int(self.stations[-1])+1),self.stations])
        dense = self.at(dense_s)
        self.starts = dense[:-1]
        self.vectors = np.diff(dense,axis=0)
        self.length2 = (self.vectors**2).sum(axis=1)
        self.segment_s = dense_s[:-1]
        self.segment_lengths = np.diff(dense_s)
        self.tree = cKDTree(self.starts+self.vectors/2)
        pieces = int(np.ceil(self.stations[-1]/PIECE_M))
        self.edges = np.linspace(0.,self.stations[-1],pieces+1)

    def at(self, station):
        return np.stack([np.interp(station,self.stations,self.centre[:,axis]) for axis in range(3)],axis=-1)

    def project(self, xyz):
        if np.any((xyz.min(axis=0)>self.upper)|(xyz.max(axis=0)<self.lower)):
            return np.zeros(len(xyz)),np.zeros(len(xyz),dtype=bool)
        _,i = self.tree.query(xyz,k=6)
        delta = xyz[:,None,:]-self.starts[i]
        vectors = self.vectors[i]
        f = np.clip((delta*vectors).sum(axis=2)/self.length2[i],0.,1.)
        distance2 = ((delta-f[:,:,None]*vectors)**2).sum(axis=2)
        best = np.argmin(distance2,axis=1)
        row = np.arange(len(xyz))
        idx = i[row,best]
        stations = self.segment_s[idx]+f[row,best]*self.segment_lengths[idx]
        return stations,distance2[row,best]<=CORRIDOR_M**2


def owner_key(name):
    if FALLBACK in name:
        return FALLBACK
    match = TILE.search(name)
    return match[1] if match else None


def placements(world, main):
    from stagegen.build.level import decode_components, learn_rules
    from stagegen.extract.zen import Package

    packages = [main]+[Package(world.read(p)) for p in world.files if '/_Generated_/' in p and p.endswith('.umap')]
    rules = learn_rules(packages)
    roots = {}
    for pk in packages:
        for c in decode_components(pk,rules):
            if not c.root or c.loc is None or c.owner>=len(pk.exports):
                continue
            name = pk.exports[c.owner].name
            key = owner_key(name)
            if key is None:
                continue
            if key in roots or (c.scale is not None and not np.allclose(c.scale,1.)):
                raise ValueError(f'Unexpected placement of {name}')
            pitch,yaw,roll = c.rot if c.rot is not None else (0.,0.,0.)
            if abs(pitch)>1e-5 or abs(roll)>1e-5:
                raise ValueError(f'Expected yaw-only placement of {name}')
            angle = np.deg2rad(yaw)
            a,b = np.cos(angle),np.sin(angle)
            matrix = np.array([[a,-b,0.],[b,a,0.],[0.,0.,1.]])
            roots[key] = (c.loc,matrix,c.export)
    return roots


def painted_component(data, old_n, new_n, interpolation):
    header = struct.pack('<4I',4,old_n,4,old_n)
    start = data.find(header)
    if start<0 or data.find(header,start+1)>=0 or len(data)-start-16-4*old_n!=8:
        raise ValueError('Cannot locate the fallback terrain paint stream')
    colors = np.frombuffer(data,'u1',4*old_n,start+16).reshape(-1,4)
    painted = interpolate_stream(colors,interpolation)
    if len(painted)!=new_n*4:
        raise ValueError('Paint and position counts disagree')
    return data[:start]+struct.pack('<4I',4,new_n,4,new_n)+painted+data[start+16+4*old_n:]


def cut_mesh(mesh, route, planes, witness=None):
    xyz = mesh.vertices[:,[0,2,1]]
    stations,near = route.project(xyz)
    projected = np.c_[mesh.vertices,stations]
    all_faces = mesh.indices.reshape(-1,3)
    keep = near[all_faces].any(axis=1)
    indices,outside = all_faces[keep],all_faces[~keep]
    if not len(indices):
        return [mesh]
    values = stations[indices]
    lo,hi = values.min(),values.max()
    levels = tuple(p for p in planes if lo<p<hi)
    if not levels:
        return [mesh]
    vertices,regions,_ = partition_indices(projected,[indices],3,levels,True)
    if witness is not None:
        witness(vertices[len(mesh.vertices):][:,[0,2,1,3]])
    result = []
    for band,lo,hi in zip(regions[0],(-np.inf,*levels),(*levels,np.inf),strict=True):
        if not len(band):
            continue
        values = vertices[band,3]
        if np.any((values<lo)|(values>hi)):
            raise ValueError('Baked face crossed a partition')
        used,mapped = np.unique(band,return_inverse=True)
        result.append(replace(mesh,vertices=vertices[used,:3],indices=mapped.ravel().astype(np.uint32)))
    if len(outside):
        used,mapped = np.unique(outside,return_inverse=True)
        result.append(replace(mesh,vertices=mesh.vertices[used],indices=mapped.ravel().astype(np.uint32)))
    return result if len(result)>1 else [mesh]


class SurfaceAudit:
    def __init__(self, xy):
        from scipy.spatial import cKDTree

        self.xy = xy
        self.tree = cKDTree(xy)
        self.height = np.full(len(xy),-np.inf)

    def add(self, triangles):
        vertices = triangles[:,:,:2]
        centres = vertices.mean(axis=1)
        radius = np.linalg.norm(vertices-centres[:,None,:],axis=2).max(axis=1)
        hits = self.tree.query_ball_point(centres,radius+1e-6)
        by_probe = {}
        for face,queries in enumerate(hits):
            for query in queries:
                by_probe.setdefault(query,[]).append(face)
        for query,faces in by_probe.items():
            height, = sample_heights(triangles[faces],self.xy[query:query+1])
            if height is not None:
                self.height[query] = max(self.height[query],height)


def route_audit(route):
    stations = np.r_[route.edges,(route.edges[:-1]+route.edges[1:])/2]
    at = route.at(stations)
    tangent = route.at(stations+0.3)-route.at(stations-0.3)
    across = tangent[:,:2][:,::-1]*np.array([-1.,1.])
    across /= np.linalg.norm(across,axis=1)[:,None]
    xy = (at[:,None,:2]+across[:,None,:]*np.array([-1.25,0.,1.25])[None,:,None]).reshape(-1,2)
    return {surface:[SurfaceAudit(xy),SurfaceAudit(xy)] for surface in ('render','gravel')}


def mark_seams(new_vertices, route, witness):
    if len(new_vertices):
        stations = new_vertices[:,3]
        close = np.linalg.norm(new_vertices[:,:3]-route.at(stations),axis=1)<=6.
        for index in np.searchsorted(route.edges,stations[close]):
            witness.add(int(index))


def audit_result(audits, route):
    report = {}
    for name,(before,after) in audits.items():
        a,b = before.height,after.height
        mask = np.isfinite(a)
        retained = mask & np.isfinite(b)
        if not retained.any():
            raise ValueError(f'No {name} probes returned usable contact')
        loss = np.flatnonzero(mask & ~retained)
        diff = np.abs(a[retained]-b[retained])
        report[name] = dict(probes=len(a),baseline_hits=int(mask.sum()),new_missing=len(loss),
                            new_missing_probe_indices=loss.tolist(),height_change_m=float(diff.max()),
                            above_one_mm=int((diff>0.001).sum()),cut_centre_contact=int(np.isfinite(b[1:3*len(route.edges):3]).sum()))
        if len(loss) or np.count_nonzero(diff>0.001):
            raise ValueError(f'{name} surface contact changed: {report[name]}')
    return report


def render_triangles(payload, transform):
    from stagegen.build.mesh_clip import find_lods

    pivot,matrix,_ = transform
    lod = find_lods(payload)[0]
    positions = np.frombuffer(payload,'<f4',3*lod.n,lod.pos_off).reshape(-1,3)
    off,count,width = lod.index_bufs[0]
    triangles = np.frombuffer(payload,f'<u{width}',count//width,off).reshape(-1,3)
    live = (triangles[:,0]!=triangles[:,1]) & (triangles[:,1]!=triangles[:,2]) & (triangles[:,2]!=triangles[:,0])
    return ((positions @ matrix.T+pivot)/100)[triangles[live]]


def build_full():
    load_reader()
    sys.path.insert(0,str(LOCAL/'remixer-python'))
    from native import import_path
    from stagegen.build.mesh_clip import find_lods, mesh_export_index
    from stagegen.build.writers import baked_payload_full, check_baked, read_baked_full
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package

    started = time.perf_counter()
    game = StageFiles()
    previous = json.loads((LOCAL/'remixer-micro-swap-plan.json').read_text())
    control = json.loads((LOCAL/'remixer-baseline-swap-plan.json').read_text())
    mods = validate_root(game.paks/'~mods')
    outgoing,retained = previous['actions']['install'],previous['retain']
    if game.build!=previous['build'] or game.build!=control['build'] or set(outgoing)!=set(MICRO_NAMES):
        raise ValueError('Expected the same-build micro test and driven source')
    for name,record in (outgoing | retained).items():
        require_file(mods/name,record)
    for name,record in outgoing.items():
        require_file(MICRO_OUTPUT/name,record)
    source = BASELINE/'deploy'
    for name,record in control['actions']['install'].items():
        require_file(source/name,record)
    toc, = [n for n in control['actions']['install'] if LEVEL in n and n.endswith('.utoc')]
    base = Container(str(source/toc))
    if shutil.disk_usage(OUTPUT).free<Path(base.ucas).stat().st_size+512*1024**2:
        raise ValueError('Insufficient workspace space for the full-route world')
    map_path = f'acr/Content/Levels/{LEVEL}.umap'
    main = Package(base.read(map_path))
    forward = f'acr/Content/Levels/{LEVEL}/_Generated_/{FORWARD}.umap'
    route = RouteStation(read_spline_points(Package(base.read(forward)),'CenterSpline')[1]/100)
    planes = tuple(route.edges[1:-1])
    audits = route_audit(route)
    witnesses = dict(render=set(),gravel=set())
    changed,painted,unsupported = {},{},[]
    roots = placements(base,main)
    for path in sorted(base.files):
        if '/GeneratedSplits/' not in path and not path.endswith(f'/{FALLBACK}.uasset'):
            continue
        key = owner_key(path)
        if key is None:
            continue
        transform = roots[key]
        pivot,matrix,export = transform
        package = Package(base.read(path))
        i = mesh_export_index(package)
        original = package.export_bytes(package.exports[i])
        lods = find_lods(original)
        if any(len(l.index_bufs)!=2 for l in lods):
            unsupported.append(path)
            continue

        def project(pos):
            return route.project((pos @ matrix.T+pivot)/100)

        def paint(old_n,new_n,interpolation):
            original_component = main.export_bytes(main.exports[export])
            painted[export] = painted_component(original_component,old_n,new_n,interpolation)

        def witness(vertices):
            mark_seams(np.c_[(vertices[:,:3] @ matrix.T+pivot)/100,vertices[:,3]],route,witnesses['render'])

        driving_asset = '_Road_' in path or key==FALLBACK
        try:
            new,_ = split_render(original,planes,project,paint if key==FALLBACK else None,
                                 witness if driving_asset else None)
        except ValueError as exc:
            raise ValueError(f'{path}: {exc}') from exc
        if original!=new:
            changed[path] = rewrite_package(package,{i:new})
        if driving_asset:
            for audit,data in zip(audits['render'],(original,new),strict=True):
                audit.add(render_triangles(data,transform))
    if painted:
        changed[map_path] = rewrite_package(main,painted)
    print(f'Render assets processed: {len(changed)} edits, {len(unsupported)} alternate mesh layouts',flush=True)
    baked_path, = [p for p in base.files if p.endswith('BakedData.uasset')]
    baked = Package(base.read(baked_path))
    physics = read_baked_full(baked)
    meshes = []
    for mesh in physics.meshes:
        material = import_path(baked,mesh.material_ref).rsplit('/',1)[-1] if mesh.material_ref<0 else ''
        surface = 'Gravel' in material or material=='PM_SurfaceGrassWales'
        owner = owner_key(mesh.soft_sub[4:].decode('latin1'))
        def witness(vertices):
            mark_seams(vertices,route,witnesses['gravel'])

        parts = (cut_mesh(mesh,route,planes,witness if 'Gravel' in material else None)
                 if surface and owner is not None and len(mesh.indices) else [mesh])
        meshes.extend(parts)
        if 'Gravel' in material:
            for audit,group in zip(audits['gravel'],([mesh],parts),strict=True):
                for m in group:
                    audit.add(m.vertices.astype(np.float32)[:,[0,2,1]][m.indices.reshape(-1,3)])
    changed[baked_path] = rewrite_package(baked,{0:baked_payload_full(physics,meshes)})
    verified = Package(changed[baked_path])
    check_baked(verified)
    for a,b in zip(meshes,read_baked_full(verified).meshes,strict=True):
        np.testing.assert_array_equal(a.indices,b.indices)
        np.testing.assert_array_equal(a.vertices.astype(np.float32),b.vertices)
        if (a.material_ref,a.group,a.soft_sub)!=(b.material_ref,b.group,b.soft_sub):
            raise ValueError('Baked surface or ownership changed on readback')
    report = dict(build=game.build,piece_count=len(route.edges)-1,seam_count=len(planes),
                  length_m=route.edges[-1],piece_m=float(np.diff(route.edges).max()),
                  corridor_vertex_radius_m=CORRIDOR_M,
                  partition_stations_m=route.edges.tolist(),changed_packages=sorted(changed),
                  unsupported_render=unsupported,collision_meshes=[len(physics.meshes),len(meshes)],
                  seams_without_nearby_split_vertex={k:route.edges[sorted(set(range(1,len(route.edges)-1))-v)].tolist()
                                                    for k,v in witnesses.items()},
                  validation='offline in-place subdivision')
    (OUTPUT/'manifest.json').write_text(json.dumps(report,indent=2))
    report['contact'] = audit_result(audits,route)
    built = export_world(base,source,toc,changed,OUTPUT,FULL_NAMES)
    incoming = {n:dict(bytes=(OUTPUT/n).stat().st_size,sha256=digest(OUTPUT/n)) for n in FULL_NAMES}
    plan = dict(build=game.build,destination=str(mods),actions=dict(remove=outgoing,install=incoming),
                retain=retained,packages=sorted(built.files),restore_source='out/RemixerMicro',
                install_source=OUTPUT.relative_to(ROOT).as_posix(),level=LEVEL,label=control['label'])
    token = fingerprint(plan)[:16]
    (LOCAL/'remixer-full-swap-plan.json').write_text(json.dumps(dict(plan_id=token,**plan),indent=2))
    report.update(files=incoming,plan_id=token,build_seconds=time.perf_counter()-started)
    (OUTPUT/'manifest.json').write_text(json.dumps(report,indent=2))
    print(f"{report['piece_count']} sections of {report['piece_m']:.3f} m. Verified full world. Plan {token}.")
