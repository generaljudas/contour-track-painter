"""Measure virtual subdivisions and split one local Hafren road sample offline."""
import json
import math
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from host import LOCAL, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder


OUTPUT = ROOT/'out/RemixerSmallTiles'
EPSILON = 1e-8


def split_triangles(triangles, axis, boundary):
    """Intersect XYZ triangles with a plane. Return both sides in original winding."""
    distance = triangles[:, :, axis] - boundary
    triangles = triangles.copy()
    triangles[:, :, axis][np.abs(distance) <= EPSILON] = boundary
    negative = np.any(distance < -EPSILON, axis=1)
    positive = np.any(distance > EPSILON, axis=1)
    low, high = [triangles[~positive]], [triangles[positive & ~negative]]
    for triangle in triangles[negative & positive]:
        below, above = [], []
        for a, b in zip(triangle, np.roll(triangle, -1, axis=0)):
            av, bv = a[axis]-boundary, b[axis]-boundary
            if av <= 0:
                below.append(a)
            if av >= 0:
                above.append(a)
            if av*bv < 0:
                crossing = a+(b-a)*(-av/(bv-av))
                crossing[axis] = boundary
                below.append(crossing)
                above.append(crossing)
        for polygon, side in ((below, low), (above, high)):
            side.append(np.asarray([[polygon[0],polygon[i],polygon[i+1]]
                                    for i in range(1,len(polygon)-1)]))
    return np.concatenate(low), np.concatenate(high)


def area(triangles):
    a = triangles[:,1]-triangles[:,0]
    b = triangles[:,2]-triangles[:,0]
    return float(np.linalg.norm(np.cross(a,b),axis=1).sum()/2)


def check_cut(triangles, axis, boundary, box):
    edges = triangles[:,1:]-triangles[:,:1]
    triangles = triangles[np.linalg.norm(np.cross(edges[:,0],edges[:,1]),axis=1)>EPSILON]
    # Count the triangles for which centroid-based ownership leaks across the plane.
    d = triangles[:,:,axis]-boundary
    mixed = d[(d.min(axis=1)<-EPSILON) & (d.max(axis=1)>EPSILON)]
    if not len(mixed):
        raise ValueError('Pilot does not cross the requested road geometry')
    leak = np.where(mixed.mean(axis=1)<0,mixed.max(axis=1),-mixed.min(axis=1))
    low,high = split_triangles(triangles,axis,boundary)
    if not (len(low) and len(high)
            and low[:,:,axis].max() <= boundary+EPSILON
            and high[:,:,axis].min() >= boundary-EPSILON):
        raise ValueError('Plane split leaked or lost a side')
    original_area = area(triangles)
    area_error = abs(area(low)+area(high)-original_area)
    if area_error > max(1e-7,original_area*1e-10):
        raise ValueError('Plane split lost surface area')
    def seam_vertices(part):
        vertices = part.reshape(-1,3)
        return {tuple(v) for v in vertices[vertices[:,axis]==boundary].round(8)}

    shared = seam_vertices(low) & seam_vertices(high)
    if len(shared)<2:
        raise ValueError('Plane split did not create a shared edge')

    square = triangles
    lower, upper = box
    for j in range(2):
        _,square = split_triangles(square,j,lower[j])
        square,_ = split_triangles(square,j,upper[j])
    if (not len(square) or np.any(square[:,:,:2]<lower-EPSILON)
            or np.any(square[:,:,:2]>upper+EPSILON)):
        raise ValueError('Square clip is empty or extends beyond its bounds')
    return dict(source_triangles=len(triangles),plane_crossing_triangles=len(mixed),
                centroid_max_leak_m=float(leak.max()),plane_area_error_m2=area_error,
                shared_plane_vertices=len(shared),square_triangles=len(square),
                square_surface_area_m2=area(square)), square


def tile_samples(game, world, baked, meshes, stock_key):
    from native import import_path
    from stagegen.build.level import decode_components
    from stagegen.build.mesh_clip import find_lods, mesh_export_index
    from stagegen.extract.zen import Package

    tile = f'Track{stock_key[0]:02d}{stock_key[1]:02d}'
    actor_prefix = f'SM_{SOURCE}{tile}_GEN'
    roots = []
    for cell in world.cells:
        raw = game.read(cell)
        if actor_prefix.encode() not in raw:
            continue
        package = Package(raw)
        roots.extend(c for c in decode_components(package)
                     if c.root and c.loc is not None and c.owner<len(package.exports)
                     and package.exports[c.owner].name.startswith(actor_prefix))
    if len(roots)!=1:
        raise ValueError(f'Expected one stock track actor for {tile}, found {len(roots)}')
    root = roots[0]
    if ((root.rot is not None and not np.allclose(root.rot,0))
            or (root.scale is not None and not np.allclose(root.scale,1))):
        raise ValueError('This pilot requires an untranslated mesh orientation and unit scale')
    groups = {'road_render': [],'terrain_render': [],'gravel_collision': [],'grass_collision': []}
    asset_names = []
    pattern = re.compile(rf'SM_{SOURCE}{tile}_(Road|Terrain)_\d+')
    for path in sorted(p for p in game.index if '/GeneratedSplits/' in p and pattern.fullmatch(Path(p).stem)):
        package = Package(game.read(path))
        payload = package.export_bytes(package.exports[mesh_export_index(package)])
        lod = find_lods(payload)[0]
        offset,nbytes,width = lod.index_bufs[0]
        positions = np.frombuffer(payload,'<f4',3*lod.n,lod.pos_off).reshape(-1,3)
        indices = np.frombuffer(payload,f'<u{width}',nbytes//width,offset).reshape(-1,3)
        kind = pattern.fullmatch(Path(path).stem)[1].lower()
        groups[f'{kind}_render'].append((positions[indices]+root.loc)/100)
        asset_names.append(Path(path).name)
    surfaces = {}
    for mesh in meshes:
        if not re.search(tile.encode()+rb'(?!\d)',mesh.soft_sub) or not len(mesh.indices):
            continue
        surface = import_path(baked,mesh.material_ref).rsplit('/',1)[-1]
        kind = {'PM_SurfaceGravelHard': 'gravel_collision','PM_SurfaceGrassWales': 'grass_collision'}[surface]
        groups[kind].append(mesh.vertices[:,[0,2,1]][mesh.indices.reshape(-1,3)])
        surfaces[surface] = surfaces.get(surface,0)+1
    if not all(groups.values()):
        raise ValueError(f'Missing render or physics samples for {tile}: {groups.keys()}')
    return tile, {name:np.concatenate(buf) for name,buf in groups.items()}, asset_names, surfaces


def sample_heights(triangles, xy):
    """Sample the highest surface at each XY using barycentric coordinates."""
    a,b,c = np.moveaxis(triangles,1,0)
    u,v = b[:,:2]-a[:,:2], c[:,:2]-a[:,:2]
    det = u[:,0]*v[:,1]-u[:,1]*v[:,0]
    valid = np.abs(det)>EPSILON
    heights = []
    for point in xy:
        d = point-a[:,:2]
        s = np.divide(d[:,0]*v[:,1]-d[:,1]*v[:,0],det,where=valid,out=np.zeros_like(det))
        t = np.divide(u[:,0]*d[:,1]-u[:,1]*d[:,0],det,where=valid,out=np.zeros_like(det))
        hits = valid & (s>=-EPSILON) & (t>=-EPSILON) & (s+t<=1+EPSILON)
        z = a[hits,2]+s[hits]*(b[hits,2]-a[hits,2])+t[hits]*(c[hits,2]-a[hits,2])
        heights.append(float(z.max()) if len(z) else None)
    return heights


def draw_grid_comparison(points, grids, cuts, summary, bounds, corner_station, path):
    from PIL import Image,ImageDraw,ImageFont

    image = Image.new('RGB',(1200,540),'#f4f2ec')
    draw = ImageDraw.Draw(image)
    title = ImageFont.load_default(size=23)
    label = ImageFont.load_default(size=16)
    draw.text((25,18),'Hafren South · square-left approach',font=title,fill='#172624')
    near = points[(points[:,3]>=corner_station-175)&(points[:,3]<=corner_station+175)]
    lo,hi = near[:,:2].min(axis=0)-15,near[:,:2].max(axis=0)+15
    scale = min(340/(hi[0]-lo[0]),365/(hi[1]-lo[1]))
    for j,(grid,stats) in enumerate(zip(grids,summary)):
        left,top = 25+395*j,91
        draw.text((left,54),f'{grid.cell:g} m grid',font=label,fill='#263833')

        def pixel(x,y):
            return left+(x-lo[0])*scale, top+(hi[1]-y)*scale

        if j == 1:
            a,b = bounds
            x0,y0 = pixel(a[0],b[1])
            x1,y1 = pixel(b[0],a[1])
            draw.rectangle((max(x0,left),max(y0,top),min(x1,pixel(hi[0],lo[1])[0]),
                            min(y1,pixel(hi[0],lo[1])[1])),fill='#dce8d3')
        for axis,origin in enumerate((grid.x0,grid.y0)):
            for k in range(math.ceil((lo[axis]-origin)/grid.cell),
                           math.floor((hi[axis]-origin)/grid.cell)+1):
                coord = origin+k*grid.cell
                ends = [pixel(coord,v) for v in (lo[1],hi[1])] if axis==0 else [pixel(v,coord) for v in (lo[0],hi[0])]
                draw.line(ends,fill='#aebab0',width=1)
        draw.line([pixel(*row[:2]) for row in near],fill='#879891',width=5)
        start,end = stats['interval_m']
        stations = np.r_[max(start,near[0,3]),near[(near[:,3]>start)&(near[:,3]<end),3],min(end,near[-1,3])]
        highlighted = np.stack([np.interp(stations,points[:,3],points[:,j]) for j in range(2)],axis=1)
        draw.line([pixel(*xy) for xy in highlighted],fill='#243d37',width=5)
        for cut in cuts[j]:
            if near[0,3]<=cut.s<=near[-1,3]:
                x,y = pixel(*cut.p[:2])
                draw.ellipse((x-4,y-4,x+4,y+4),fill='#bd5a36')
        draw.text((left,474),f"Dark segment · {stats['local_span_m']:.1f} m",font=label,fill='#263833')
    draw.text((25,505),'Orange marks eligible cuts. Green tint marks the 87.5 m pilot square.',font=label,fill='#263833')
    image.save(path)


def run_small_tiles():
    load_reader()
    prepare_decoder()
    sys.path.insert(0,str(LOCAL/'remixer-python'))
    from stagegen.build.writers import read_baked_raw
    from stagegen.extract.real import load_wp_source
    from stagegen.extract.zen import Package
    from stagegen.tiles import TileGrid, find_cuts

    game = StageFiles()
    source = SimpleNamespace(index=game.index,read=game.read,find=game.fs.find)
    world = load_wp_source(source,SOURCE)
    stage = world.stage
    baked = Package(game.read(world.baked))
    meshes,*_ = read_baked_raw(baked)
    stock = TileGrid.from_baked(meshes)
    call = next(n for n in stage.pacenotes if 'Junction LeftSquare' in n.text)
    grids,cuts,summary = [],[],[]
    for divisor in (1,2,4,8):
        fine = TileGrid(stock.cell/divisor,stock.x0,stock.y0,
                        {(y*divisor+i,x*divisor+j) for y,x in stock.tiles
                         for i in range(divisor) for j in range(divisor)})
        crossings = find_cuts(stage,fine,2,min_gap=12)
        before = max((c for c in crossings if c.s<=call.s),key=lambda c:c.s)
        after = min((c for c in crossings if c.s>call.s),key=lambda c:c.s)
        summary.append(dict(square_m=fine.cell,interior_cuts=len(crossings)-2,
                            local_span_m=after.s-before.s,interval_m=[before.s,after.s]))
        grids.append(fine)
        cuts.append(crossings)
    pilot = grids[2]
    next_cut = next(c for c in cuts[2] if c.s>call.s)
    xy = np.array([np.interp(call.s,stage.station,stage.points[:,j]) for j in range(2)])
    key = tuple(pilot.of(xy)[0])
    lower = pilot.lo(key)
    bounds = lower, lower+pilot.cell
    stock_key = tuple(stock.of(xy)[0])
    axis = 1 if math.isclose(next_cut.line,0) else 0
    boundary = next_cut.p[axis]
    if not np.isclose(boundary,[bounds[0][axis],bounds[1][axis]],rtol=0,atol=1e-7).any():
        raise ValueError('The next cut is outside the chosen pilot square')
    tile,groups,assets,surfaces = tile_samples(game,world,baked,meshes,stock_key)
    measures,clips = {},{}
    for name,triangles in groups.items():
        measures[name],clips[name] = check_cut(triangles,axis,boundary,bounds)

    stations = next_cut.s+np.linspace(-2,2,9)
    xy = np.stack([np.interp(stations,stage.station,stage.points[:,j]) for j in range(2)],axis=1)
    forward = xy[-1]-xy[0]
    across = np.array([-forward[1],forward[0]])/np.linalg.norm(forward)
    probes = (xy[:,None,:]+across*np.array([-1.5,0,1.5])[None,:,None]).reshape(-1,2)
    inside = np.all((probes>=bounds[0]-EPSILON)&(probes<=bounds[1]+EPSILON),axis=1)
    heights = {}
    for name in ('road_render','gravel_collision'):
        original = sample_heights(groups[name],probes)
        clipped = sample_heights(clips[name],probes[inside])
        errors = [abs(before-after) for before,after in zip(np.asarray(original)[inside],clipped)
                  if before is not None and after is not None]
        if len(errors)!=int(inside.sum()) or max(errors)>1e-6:
            raise ValueError(f'{name} height changed or lost contact in a road probe in the pilot square')
        measures[name]['probe_max_height_change_m'] = max(errors)
        heights[name] = original
    disagreement = [abs(a-b) for a,b in zip(heights['road_render'],heights['gravel_collision'])
                    if a is not None and b is not None]
    OUTPUT.mkdir(parents=True,exist_ok=True)
    report = dict(build=game.build,source=SOURCE,corner_pacenote_m=call.s,min_cut_gap_m=12,
                  grids=summary,pilot=dict(square_m=pilot.cell,tile=tile,
                  seam_axis='xy'[axis],seam_coordinate_m=boundary,seam_station_m=next_cut.s,
                  bounds_xy_m=[v.tolist() for v in bounds],assets=assets,physical_meshes=surfaces,
                  layers=measures,probes_inside_square=int(inside.sum()),
                  paired_stock_probes=len(disagreement),stock_render_collision_max_delta_m=max(disagreement)),
                  validation='offline geometry')
    (OUTPUT/'report.json').write_text(json.dumps(report,indent=2))
    panels = (0,2,3)
    draw_grid_comparison(np.c_[stage.points,stage.station], [grids[i] for i in panels],
                         [cuts[i] for i in panels],[summary[i] for i in panels],
                         bounds,call.s,OUTPUT/'grid-comparison.png')
    print(json.dumps(report,indent=2))
