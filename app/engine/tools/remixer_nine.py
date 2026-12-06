"""Build, check and stage a long-form Wales remix using the pinned exporter."""
import json
import shutil
import struct
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from deployment import NINE_NAMES, SHORT_NAMES, digest, validate_root
from host import FORWARD, LOCAL, REMIX, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder
from menu_swap import require_file
from remixer_baseline import BUILD_OUTPUT, stock_decoder
from remixer_full import SurfaceAudit
from remixer_nine_search import OUTPUT
from scene import fingerprint


LEVEL = 'CreatorNineHafren'
DISPLAY = 'Hafren Nine - Switchback Run'
RECIPE = ROOT/'recipes/hafren-nine.json'
DEPLOY = OUTPUT/'deploy'


def hairpin_group(points):
    from stagegen.geometry import arclength, headings, resample, smooth

    p = resample(points,2.)
    s = arclength(p)
    h = smooth(headings(p,s),5)
    k = np.gradient(h,s)
    turns = []
    for sign in (-1,1):
        indices = np.flatnonzero(k*sign>0.006)
        groups = np.split(indices,np.flatnonzero(np.diff(indices)>3)+1)
        for group in groups:
            if not len(group):
                continue
            a,b = group[0],group[-1]
            angle = abs(np.degrees(h[b]-h[a]))
            if angle>=45.:
                peak = group[np.argmax(np.abs(k[group]))]
                turns.append(dict(station_m=float(s[peak]),angle_deg=float(angle),
                                  radius_m=float(1/abs(k[peak])),direction='right' if sign>0 else 'left'))
    turns.sort(key=lambda turn:turn['station_m'])
    for i in range(len(turns)-2):
        group = turns[i:i+3]
        if (all(t['angle_deg']>=103. and t['radius_m']<=15. for t in group)
                and group[-1]['station_m']-group[0]['station_m']<=230.
                and len({t['direction'] for t in group})==2):
            return group
    raise ValueError('Cooked route lacks three consecutive tight switchbacks within 230 m')


def find_straight(points):
    from stagegen.geometry import arclength, headings, resample, smooth

    p = resample(points,2.)
    s = arclength(p)
    yaw = smooth(headings(p,s),3)
    for count in range(201,90,-1):
        spread = np.ptp(np.lib.stride_tricks.sliding_window_view(yaw,count),axis=1)
        for i in np.flatnonzero(spread<=np.radians(9.)):
            j = i+count-1
            chord = p[j,:2]-p[i,:2]
            normal = np.array([-chord[1],chord[0]])/np.linalg.norm(chord)
            deviation = float(np.max(np.abs((p[i:j+1,:2]-p[i,:2])@normal)))
            if deviation<=3.:
                return dict(start_m=float(s[i]),end_m=float(s[j]),length_m=float(s[j]-s[i]),
                            max_lateral_m=deviation,total_heading_range_deg=float(np.degrees(spread[i])))
    raise ValueError('Cooked route lacks the intended long straight')


def gravel_contact_check(package, meshes, points):
    from native import import_path
    from stagegen.geometry import arclength, resample

    p = resample(points,2.)
    audit = SurfaceAudit(p[:,:2])
    for mesh in meshes:
        if mesh.material_ref>=0 or not len(mesh.indices) or 'Gravel' not in import_path(package,mesh.material_ref):
            continue
        vertices = mesh.vertices[:,[0,2,1]]
        audit.add(vertices[mesh.indices.reshape(-1,3)])
    miss = np.flatnonzero(~np.isfinite(audit.height))
    heights = audit.height-p[:,2]
    covered = np.isfinite(heights)
    over = np.flatnonzero(covered & (np.abs(heights)>0.5))
    stations = arclength(p)
    deviations = np.abs(np.diff(heights))[covered[:-1] & covered[1:]]
    return dict(probes=len(p),hits=int(covered.sum()),missing_indices=miss.tolist(),
                height_diff_over_half_m=len(over),
                outliers=[dict(station_m=float(stations[i]),height_delta_m=float(heights[i])) for i in over],
                max_height_delta_m=float(np.max(np.abs(heights[covered]))),
                max_step_relative_to_spline_m=float(deviations.max()))


def build_menu(game, km, source=SOURCE, level=LEVEL, display=DISPLAY, location='Wales', stock_km=4.8,
               output=DEPLOY, menu_filename=NINE_NAMES[3], existing_menu=None):
    from stagegen.build import tables
    from stagegen.extract.zen import Package

    packages,_ = tables.stage_entries(existing_menu or game,source,level,display,km)
    tracks = tables.Table(Package(packages[tables.T_TRACKS]))
    variants = tables.Table(Package(packages[tables.T_VARIANTS]))
    locations = tables.Table(Package(packages[tables.T_LOCATIONS]))
    for suffix in ('FullForward','FullReverse'):
        row = variants.row(level+suffix)
        stock = struct.pack('<f',stock_km)
        if row.count(stock)!=1:
            raise ValueError(f'Cannot identify the distance in {suffix}')
        row[:] = row.replace(stock,struct.pack('<f',km))
    packages[tables.T_VARIANTS] = variants.build()
    if (tracks.handles(tracks.row(level),'Levels')!=[level]
            or level not in locations.handles(locations.row(location),'Tracks')):
        raise ValueError(f'Generated stage cannot be selected from {location}')
    return write_menu_archive(game, packages, output, Path(menu_filename).stem)


def write_menu_archive(game, packages, output, stem):
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container

    container_id = name_hash(stem)
    entries,chunks = {},[]
    for path,data in packages.items():
        host,index = game.index[path]
        store_id = container_header_chunk_id(host.container_id)
        store = headers.parse(host.read_entry(host.chunk_index[store_id]))
        chunk = host.chunk_ids[index]
        pid = struct.unpack_from('<Q',chunk)[0]
        entries[pid] = store.entries[pid]
        chunks.append(ChunkIn(chunk,data,path))
    store = headers.ContainerHeader(container_id,entries)
    chunks.append(ChunkIn(container_header_chunk_id(container_id),headers.build(store)))
    template = REMIX/'stagegen/build/empty_mod.pak'
    write_container(str(output/stem),container_id,chunks,template.read_bytes())
    menu = Container(str(output/(stem+'.utoc')))
    if any(menu.read(p)!=data for p,data in packages.items()):
        raise ValueError('Stage menu archive failed round-trip readback')
    return menu


def compare_map(points, hairpins, straight):
    from PIL import Image, ImageDraw, ImageFont
    from stagegen.geometry import arclength

    old = np.array(json.loads((BUILD_OUTPUT/'layout.json').read_text())['preview'])
    canvas = Image.new('RGB',(1250,625),'#f5f3ec')
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=19)
    large = ImageFont.load_default(size=28)
    draw.text((36,24),'Hafren South · whole-piece route comparison',font=large,fill='#152c29')
    extents = [np.ptp(x[:,:2],axis=0) for x in (old,points)]
    scale = min(505/max(e[0] for e in extents),430/max(e[1] for e in extents))
    for i,path in enumerate((old,points)):
        left = 36+i*615
        origin = path[:,:2].min(axis=0)
        xy = np.c_[(path[:,0]-origin[0])*scale+left,540-(path[:,1]-origin[1])*scale]
        draw.text((left,72),('Seed 1 · 4.8 km' if i==0 else 'Switchback Run · 9 km'),font=font,fill='#193c37')
        draw.line([tuple(p) for p in xy],fill='#426e65',width=4)
        start,end = xy[0],xy[-1]
        for p,label in ((start,'Start'),(end,'Finish')):
            x,y = p
            draw.ellipse((x-5,y-5,x+5,y+5),fill='#293835')
            draw.text((x+10,y-12),label,font=font,fill='#293835')
        if i==1:
            station = arclength(path)
            sel = (station>=straight['start_m'])&(station<=straight['end_m'])
            draw.line([tuple(p) for p in xy[sel]],fill='#2985b0',width=8)
            for turn in hairpins:
                nearest = int(np.argmin(abs(station-turn['station_m'])))
                x,y = xy[nearest]
                draw.ellipse((x-6,y-6,x+6,y+6),fill='#c45f34')
    draw.text((36,578),'Same scale. Orange marks the three switchbacks. Blue marks the long straight.',font=font,fill='#193c37')
    canvas.save(OUTPUT/'route-comparison.png')


def build_nine(reuse_world=False):
    load_reader()
    prepare_decoder()
    sys.path.insert(0,str(LOCAL/'remixer-python'))
    from stagegen import cli
    from stagegen.build import writers
    from stagegen.extract.iostore import Container
    from stagegen.extract.pacenote_table import read_pacenote_table
    from stagegen.extract.splines import read_spline_curve, sample_spline
    from stagegen.extract.zen import Package
    from stagegen.geometry import arclength

    started = time.perf_counter()
    game = StageFiles()
    recipe = json.loads(RECIPE.read_text())
    previous = json.loads((LOCAL/'remixer-short-swap-plan.json').read_text())
    outgoing = previous['actions']['install']
    if recipe['version']!=1 or recipe['source']!=SOURCE or previous['build']!=game.build or set(outgoing)!=set(SHORT_NAMES):
        raise ValueError('Expected the driven Wales source and Short Piece control on this build')
    if shutil.disk_usage(OUTPUT).free<6*1024**3:
        raise ValueError('Reserve 6 GiB for the local 9 km archive and deployment copy')
    mods = validate_root(game.paks/'~mods')
    for name,record in outgoing.items():
        require_file(mods/name,record)
        require_file(ROOT/'out/RemixerShort'/name,record)
    sequence = recipe['sequence']
    tag = cli._seq_tag(SimpleNamespace(sequence=sequence))
    result_dir = OUTPUT/f'{SOURCE}_seq{tag}'
    if not reuse_world:
        with stock_decoder(game):
            code = cli.main(['build','--paks',str(game.paks),'--level',SOURCE,'--length',str(recipe['length_m']),
                             '--seed',str(recipe['seed']),'--sequence',sequence,'--out',str(OUTPUT),
                             '--cfg',f'own_level={LEVEL!r}','--cfg',f'display_name={DISPLAY!r}'])
            if code:
                raise RuntimeError(f'Pinned exporter returned {code}')

    DEPLOY.mkdir(exist_ok=True)
    for name in NINE_NAMES[:3]:
        shutil.copyfile(result_dir/name,DEPLOY/name)
    world = Container(str(DEPLOY/NINE_NAMES[2]))
    forward, = [p for p in world.files if p.endswith(f'/{FORWARD}.umap')]
    centre = read_spline_curve(Package(world.read(forward)),'CenterSpline')
    points = sample_spline(centre,step_cm=100.)/100
    distance = float(arclength(points)[-1])
    if abs(distance-9000.)>170.:
        raise ValueError(f'Readback is {distance:.1f} m instead of approximately 9000 m')
    hairpins,straight = hairpin_group(points),find_straight(points)
    baked, = [p for p in world.files if p.endswith('BakedData.uasset')]
    physics = Package(world.read(baked))
    writers.check_baked(physics)
    meshes = writers.read_baked_full(physics).meshes
    contact = gravel_contact_check(physics,meshes,points)
    notes, = [p for p in world.files if '/Data/Pacenote/' in p and p.endswith('Forward.uasset')]
    note_rows = read_pacenote_table(Package(world.read(notes)))
    (OUTPUT/'offline-validation.json').write_text(json.dumps(dict(length_m=distance,hairpins=hairpins,
                                                                   straight=straight,contact=contact),indent=2))
    compare_map(points,hairpins,straight)
    # Contact and abrupt height changes govern road continuity. A smooth
    # separation from the gameplay spline is retained as a reset test witness.
    if contact['hits']!=contact['probes'] or contact['max_step_relative_to_spline_m']>0.4:
        raise ValueError(f'Course failed the gravel contact check: {contact}')
    with stock_decoder(game):
        menu = build_menu(game,distance/1000.)
    incoming = {n:dict(bytes=(DEPLOY/n).stat().st_size,sha256=digest(DEPLOY/n)) for n in NINE_NAMES}
    plan = dict(build=game.build,destination=str(mods),actions=dict(remove=outgoing,install=incoming),
                restore_source='out/RemixerShort',install_source='out/RemixerNine/deploy',
                packages=sorted(set(world.files)|set(menu.files)),level=LEVEL,label=DISPLAY)
    token = fingerprint(plan)[:16]
    (LOCAL/'remixer-nine-swap-plan.json').write_text(json.dumps(dict(plan_id=token,**plan),indent=2))
    report = dict(build=game.build,level=LEVEL,label=DISPLAY,length_m=distance,recipe=recipe,hairpins=hairpins,
                  straight=straight,gravel_contact=contact,forward_note_rows=len(note_rows),
                  baked_meshes=len(meshes),baked_triangles=sum(len(m.indices)//3 for m in meshes),
                  elapsed_s=time.perf_counter()-started,reused_world=reuse_world,plan_id=token,files=incoming,
                  validation='offline archive readback')
    (OUTPUT/'manifest.json').write_text(json.dumps(report,indent=2))
    print(f'{DISPLAY}: {distance:.1f} m, {straight["length_m"]:.1f} m straight. Swap plan {token}.')
