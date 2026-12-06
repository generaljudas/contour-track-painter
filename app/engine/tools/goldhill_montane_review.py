"""Compare coverage and foreground composition at fixed Gold Hill camera stations."""
from collections import Counter
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from review import camera

W, H = 465, 244
COLORS = {'canopy':'#194733', 'accent_tree':'#194733', 'sapling':'#417451',
          'shrub':'#527d56', 'low_shrub':'#ad8d4d', 'grass':'#8fa65c',
          'stone':'#787068', 'deadwood':'#826751', 'brush':'#547c53'}


def contact_sheet(road,variants,stations,output):
    """Plot native placement positions and heights. Dots are location markers."""
    line = np.asarray(road['centre'])
    distance = np.asarray(road['station'])
    image = Image.new('RGB',(3*W,60+len(stations)*H),'#f2efe4')
    draw = ImageDraw.Draw(image)
    heading = ImageFont.load_default(size=20)
    label = ImageFont.load_default(size=15)
    note = ImageFont.load_default(size=13)
    draw.text((12,8),'Gold Hill Divide     /     Fixed-station scenery coverage',fill='#202e27',font=heading)
    draw.text((12,37),'Driver-eye projection of detailed plant tops. Original proxies, occlusion and in-game culling are omitted.',
              fill='#454e44',font=note)
    metrics = []
    for col,(title,objects,assets) in enumerate(variants):
        points = np.asarray([p['position'] for p in objects])
        heights = np.asarray([assets[p['mesh']]['maximum_m'][2]*p['scale'] for p in objects])
        tips = points.copy()
        tips[:,2] += heights
        colours = [COLORS.get(p['layer'],'#5d6739') for p in objects]
        for row,s in enumerate(stations):
            x0, y0 = col*W, 60+row*H
            draw.rectangle((x0+6,y0+25,x0+W-7,y0+H-25),fill='#e5e8db')
            draw.text((x0+9,y0+3),f'{title}   /   {s-140:,} m after timing',fill='#27362b',font=label)
            eye,axes = camera(road,s)
            focal = (W-18)/(2*math.tan(math.radians(72)/2))
            mid = (x0+W/2,y0+H/2)
            def project(xyz):
                cam = (xyz-eye)@axes
                return np.column_stack((mid[0]+focal*cam[:,0]/np.maximum(.01,cam[:,2]),
                                        mid[1]-focal*cam[:,1]/np.maximum(.01,cam[:,2]),cam[:,2]))

            guide = project(line[(s+1<distance)&(distance<s+145)])
            guide = guide[(guide[:,2]>2)&(guide[:,0]>=x0+8)&(guide[:,0]<x0+W-8)&
                          (guide[:,1]>=y0+28)&(guide[:,1]<y0+H-29)]
            if len(guide)>1:
                draw.line([tuple(v[:2]) for v in guide],fill='#af8c60',width=4)
            view = project(tips)
            keep = np.flatnonzero((view[:,2]>2)&(view[:,2]<=110)&(view[:,0]>=x0+10)&(view[:,0]<x0+W-10)&
                                  (view[:,1]>=y0+29)&(view[:,1]<y0+H-28))
            per_layer = Counter(objects[i]['layer'] for i in keep)
            near = Counter(objects[i]['layer'] for i in keep if view[i,2]<=35)
            for i in keep[np.argsort(-view[keep,2])]:
                x,y,_ = view[i]
                radius = 3 if heights[i]>1.8 else 2
                draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=colours[i])
                if objects[i].get('force_static'):
                    draw.rectangle((x-4,y-4,x+4,y+4),outline='#242920')
            caption = f'35 m view depth   /   grass {near["grass"]+near["low_shrub"]}   /   shrubs {near["shrub"]}   /   trees {near["canopy"]+near["sapling"]}'
            draw.text((x0+9,y0+H-19),caption,fill='#3b4b42',font=note)
            metrics.append(dict(scene=title,station_m=s,frustum_35_m=dict(near),frustum_110_m=dict(per_layer)))
    image.save(output)
    return metrics

