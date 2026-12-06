"""Check four survey corridors and render their north-up plans and elevation profiles."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
COURSES = ('FallRiver', 'WestMagnolia', 'FurkaBelvedere', 'TuriniCampArgent')
FG = '#182a34'
MUTED = '#4d6169'
GRID = '#dce3df'
PAPER = '#f5f4f0'
COLORS = {'gravel':'#24695b', 'asphalt':'#aa5033'}


def wheel_support(source):
    if 'raster_resolution_m' in source:
        return None,None
    if 'quality' in source:
        return (source['quality']['wheel_nearest_p95_m'],
                source['quality']['wheel_nearest_max_m'])
    _, p95, maximum = source['wheel_nearest_m_p50_p95_max']
    return p95, maximum


def cross2(u, v):
    return u[..., 0]*v[..., 1] - u[..., 1]*v[..., 0]


def check_boundary(loop):
    # Non-adjacent boundary segments must not cross each other in plan. A future
    # route with grade separation needs an explicit deck and separate layers.
    end = np.roll(loop, -1, axis=0)
    for k, (a, b) in enumerate(zip(loop[:-2], end[:-2])):
        first = k + 2
        last = len(loop) - (k == 0)
        c = loop[first:last]
        d = end[first:last]
        crossing = ((cross2(b-a, c-a)*cross2(b-a, d-a) < 0) &
                    (cross2(d-c, a-c)*cross2(d-c, b-c) < 0))
        if np.any(crossing):
            raise ValueError(f'Driving-surface boundary intersection at edges {k} and '
                             f'{first + int(np.flatnonzero(crossing)[0])}')


def inspect(course):
    centre = np.asarray(course['center'])
    offsets = np.asarray(course['offsets'])
    heights = np.asarray(course['heights'])
    xy = centre[:, :2]
    widths = np.broadcast_to(course.get('widths', course.get('width_m')), len(xy))
    if (centre.shape != (len(xy), 3) or heights.shape != (len(xy), len(offsets))
            or not all(np.isfinite(x).all() for x in (centre, heights, offsets, widths))
            or not np.all(np.diff(offsets) > 0) or np.min(widths) <= 1.7
            or min(-offsets[0], offsets[-1]) <= np.max(widths)/2):
        raise ValueError('Invalid centre, width or section support')
    centre_z = np.array([np.interp(0, offsets, row) for row in heights])
    if not np.allclose(centre_z, centre[:, 2], atol=1e-4, rtol=0):
        raise ValueError('Section and centre elevations disagree')
    runs = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    if min(runs) < .05:
        raise ValueError('Coincident survey stations')
    tangent = np.gradient(xy, axis=0)
    right = tangent[:, [1, 0]]*[-1, 1]/np.linalg.norm(tangent, axis=1)[:, None]
    left_edge = xy-right*widths[:, None]/2
    right_edge = xy+right*widths[:, None]/2
    forward_left = np.diff(left_edge, axis=0)
    forward_right = np.diff(right_edge, axis=0)
    if (min(cross2(forward_left, right_edge[:-1]-left_edge[:-1])) <= 0 or
            min(cross2(forward_right, right_edge[1:]-left_edge[1:])) <= 0):
        raise ValueError('Folded road face')
    check_boundary(np.vstack((left_edge, right_edge[::-1])))
    source = course['source']
    grid = source['terrain_grid']
    basis = np.asarray([grid['step_e_local_xy'], grid['step_n_local_xy']], dtype=float)
    basis /= np.linalg.norm(basis, axis=1)[:, None]
    if not np.allclose(basis @ basis.T, np.eye(2), atol=1e-5):
        raise ValueError('Survey axis vectors are not orthogonal')
    wheel_p95, wheel_max = wheel_support(source)
    if wheel_p95 is not None and not 0 <= wheel_p95 <= wheel_max <= 1.5:
        raise ValueError(f'Wheel-line ground support out of range: {wheel_p95}, {wheel_max}')
    wheel_z = np.array([np.interp([-.85, .85], offsets, row) for row in heights])
    wheel_crossfall = np.abs(wheel_z[:, 1]-wheel_z[:, 0])/1.7*100
    edge_z = np.array([np.interp([-.5*w,.5*w],offsets,row) for w,row in zip(widths,heights)])
    edge_crossfall = np.abs(edge_z[:,1]-edge_z[:,0])/widths*100
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centre, axis=0), axis=1))]
    return dict(course=course, xy=xy @ basis.T, heights=centre_z-centre_z[0], stations=length,
                wheel_p95=wheel_p95, wheel_max=wheel_max, width_range=(min(widths), max(widths)),
                grade=float(max(np.abs(np.diff(centre_z))/runs)*100),
                crossfall=float(wheel_crossfall.max()),edge_crossfall=float(edge_crossfall.max()))


def rounded_step(value):
    """Choose the first number from a 1/2/5 scale that is at least value."""
    magnitude = 10**math.floor(math.log10(value))
    return next(v*magnitude for v in (1, 2, 5, 10) if v*magnitude >= value-1e-8)


def get_font(size, bold=False):
    candidates = ['segoeuib.ttf', 'arialbd.ttf'] if bold else ['segoeui.ttf', 'arial.ttf']
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def draw_plan(draw, data, box, color):
    x, y, w, h = box
    positions = data['xy']
    lo, hi = positions.min(axis=0), positions.max(axis=0)
    scale = min((w-50)/max(1,hi[0]-lo[0]), (h-40)/max(1,hi[1]-lo[1]))
    projected = (positions-(lo+hi)/2)*np.array([scale,-scale]) + [x+w/2,y+h/2]
    trace = [tuple(p) for p in projected]
    draw.line(trace, fill=color, width=5, joint='curve')
    sx, sy = trace[0]
    fx, fy = trace[-1]
    draw.ellipse((sx-6,sy-6,sx+6,sy+6),fill='white',outline=FG,width=3)
    draw.rectangle((fx-5,fy-5,fx+5,fy+5),fill=FG,outline='white',width=1)
    bar = rounded_step(37/scale)
    draw.line((x,y+h+20,x+bar*scale,y+h+20),fill=MUTED,width=2)
    for off in (0, bar*scale):
        draw.line((x+off,y+h+16,x+off,y+h+22),fill=MUTED,width=2)
    draw.text((x+bar*scale+9,y+h+19),f'{bar:g} m',font=get_font(16),fill=MUTED,anchor='lm')


def draw_profile(draw, data, box, color, scales):
    x, y, w, h = box
    distance, z = data['stations'], data['heights']
    extent, step_x, low, high, step_y = scales
    tx = lambda s: x+s/extent*w
    ty = lambda a: y+h-(a-low)/(high-low)*h
    for tick in np.arange(low, high+.1*step_y, step_y):
        draw.line((x,ty(tick),x+w,ty(tick)),fill=GRID,width=1)
        draw.text((x-7,ty(tick)),f'{tick:g}',font=get_font(16),fill=MUTED,anchor='rm')
    for tick in np.arange(0,extent+1,step_x):
        draw.line((tx(tick),y+h,tx(tick),y+h+5),fill=MUTED,width=1)
        draw.text((tx(tick),y+h+8),f'{tick:g}',font=get_font(16),fill=MUTED,anchor='mt')
    draw.line((x,y+h,x+w,y+h),fill=MUTED,width=1)
    draw.line([(tx(a),ty(b)) for a,b in zip(distance,z)],fill=color,width=4,joint='curve')
    ex, ey = tx(distance[-1]), ty(z[-1])
    draw.ellipse((ex-3,ey-3,ex+3,ey+3),fill=color)
    draw.text((x+w/2,y+h+35),'Distance along road (m)',font=get_font(17),fill=MUTED,anchor='mt')


def source_caption(source):
    if 'raster_resolution_m' in source:
        return f"{source['survey']}  ·  {source['raster_resolution_m']:g} m LiDAR terrain model"
    if 'project' in source:
        return source['project'].replace('_',' ') + '  ·  ' + 'Class 2 ground'
    return f"{source['survey']}  ·  tile {source['tile']}  ·  Class 2 ground"


def card(draw, data, x, y, scales):
    x, y = float(x), float(y)
    w,h = 776,431
    course = data['course']
    color = COLORS[course['surface']]
    draw.rounded_rectangle((x,y,x+w,y+h),radius=14,fill='white',outline=GRID,width=1)
    x += 24
    y += 19
    draw.text((x,y),course['name'].replace(' - ', ' — '),font=get_font(29,True),fill=FG)
    change = data['heights'][-1]
    surface = 'Gravel' if course['surface']=='gravel' else 'Tarmac'
    length = (f"{data['timed_m']/1000:.3f} km timed   ·   {data['stations'][-1]/1000:.2f} km surveyed"
              if 'timed_m' in data else f"{data['stations'][-1]:,.0f} m surveyed")
    subtitle = f"{surface}   ·   {length}   ·   {change:+.1f} m elevation change"
    draw.text((x,y+46),subtitle,font=get_font(20),fill=color)
    draw.text((x,y+99),'Plan  ·  north up',font=get_font(18,True),fill=FG)
    draw_plan(draw,data,(x,y+131,325,173),color)
    draw.text((x+389,y+99),'Height from start (m)',font=get_font(18,True),fill=FG)
    draw_profile(draw,data,(x+418,y+144,299,133),color,scales)
    draw.line((x,y+345,x+728,y+345),fill=GRID,width=1)
    draw.text((x,y+356),source_caption(course['source']),font=get_font(16),fill=MUTED)
    if data['wheel_p95'] is not None:
        draw.text((x,y+381),f"Wheel-line distance to ground returns, 95th percentile   {data['wheel_p95']:.2f} m",
                  font=get_font(16),fill=MUTED)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources',type=Path,default=ROOT/'out/LidarSources')
    parser.add_argument('--output',type=Path,default=ROOT/'out/LidarStages/route-overview.png')
    parser.add_argument('--courses',nargs=4,default=COURSES)
    parser.add_argument('--manifest',type=Path,help='show timed lengths verified by the native exporter')
    args = parser.parse_args(argv)
    records={}
    if args.manifest:
        records={c['name']:c for c in json.loads(args.manifest.read_text())['courses']}
    verified = []
    for ident in args.courses:
        course = json.loads((args.sources/(ident+'.json')).read_text(encoding='utf-8'))
        if course['id'] != ident:
            raise ValueError(f'Unexpected route identifier {course["id"]}')
        reviewed = inspect(course)
        if args.manifest:
            from scene import fingerprint
            record=records[course['name']]
            if record['input_sha256']!=fingerprint(course):
                raise ValueError('Survey differs from the native package manifest')
            gates=record['sector_stations_m']
            reviewed['timed_m']=gates[-1]-gates[0]
        verified.append(reviewed)
        support=(f"ground distance p95/max {reviewed['wheel_p95']:.3f}/{reviewed['wheel_max']:.3f} m"
                 if reviewed['wheel_p95'] is not None else f"LiDAR DTM {course['source']['raster_resolution_m']:g} m")
        print(f"{ident}: survey {reviewed['stations'][-1]:.1f} m, peak grade {reviewed['grade']:.1f}%, "
              f"peak wheel crossfall {reviewed['crossfall']:.1f}%, {support}, boundary OK")
    image = Image.new('RGB',(1632,1078),PAPER)
    draw = ImageDraw.Draw(image)
    draw.text((36,16),'Four surveyed rally roads',font=get_font(45,True),fill=FG)
    draw.text((38,78),'Each plan has its own scale bar. All elevation profiles share distance and height scales.',
              font=get_font(21),fill=MUTED)
    draw.ellipse((1300,78,1314,92),fill='white',outline=FG,width=3)
    draw.text((1322,85),'Survey start',font=get_font(19),fill=FG,anchor='lm')
    draw.rectangle((1450,79,1463,92),fill=FG)
    draw.text((1471,85),'Survey end',font=get_font(19),fill=FG,anchor='lm')
    length = max(d['stations'][-1] for d in verified)
    all_z = np.concatenate([d['heights'] for d in verified])
    step_x = rounded_step(length/5)
    step_y = rounded_step(max(2,(all_z.max()-all_z.min())/4))
    scales = (math.ceil(length/step_x)*step_x, step_x, math.floor(all_z.min()/step_y)*step_y,
              math.ceil(all_z.max()/step_y)*step_y, step_y)
    for i, data in enumerate(verified):
        card(draw,data,34+(i%2)*790,134+(i//2)*445,scales)
    surveys = 'USGS 3DEP, swisstopo and IGN LiDAR HD' if tuple(args.courses)==COURSES else 'the providers named with each road'
    draw.text((38,1035),'Road geometry © OpenStreetMap contributors (ODbL). Survey data from '+surveys+'.',
              font=get_font(17),fill=MUTED)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    image.save(args.output)
    print(args.output)


if __name__ == '__main__':
    main()
