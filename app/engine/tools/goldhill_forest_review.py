"""Driver-height review of the actual exported ground geometry and baked albedo."""
import math
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image,ImageDraw,ImageFont

from procmesh import read_component
from review import camera
from stagegen.extract.zen import Package


def preview(folder,road,frame,visual,cooked):
    width,height = 560,315
    stations = [170,250,298]
    lo,hi = np.asarray(visual['bounds_world_m'])
    atlas_size = 2048
    with Image.open(folder/'BaseColor.png') as atlas:
        texture = atlas.resize((atlas_size,atlas_size),Image.Resampling.BOX).tobytes()
    sheet = Image.new('RGB',(3*width,2*(height+26)+50),'#efede4')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=18)
    draw.text((12,13),'Gold Hill  /  Driver-height ground review  /  Offline diffuse lighting',font=font,fill='#23322b')

    def ground(package):
        pk = Package(package)
        body, = [pk.export_bytes(e) for e in pk.exports if e.name=='MeshComponent'
                 and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
        meshes,_ = read_component(body)
        selected = [0,1,2,7,*range(8,len(meshes))]
        return [(i,meshes[i][0][meshes[i][1]]/100) for i in selected]

    geometry = ground(cooked)
    fills = {0:(156,137,113),1:(114,109,75),2:(96,93,62),7:(86,102,73)}
    for row,(lighting,sun) in enumerate([('Diffuse sun',[-.42,-.55,.72]),('Overcast',[-.14,-.31,.94])]):
        for col,station in enumerate(stations):
            eye,axes = camera(road,station)
            eye = frame.world(eye)
            axes = frame.rotation.T @ axes
            packets = []
            for i,tri in geometry:
                close = np.linalg.norm(tri.mean(axis=1)-eye,axis=1)<330
                tri = tri[close]
                norm = np.cross(tri[:,2]-tri[:,0],tri[:,1]-tri[:,0])
                norm /= np.maximum(1e-8,np.linalg.norm(norm,axis=1))[:,None]
                light = np.clip(norm@sun,0,1)
                light = .62+.41*light if row==0 else .82+.14*light
                color = np.asarray(fills.get(i,(255,255,255)))*light[:,None]
                uv = (tri[:,:,:2]-lo)/(hi-lo)
                cam = (tri-eye)@axes
                packets.append(np.column_stack((cam.reshape(-1,9),color,uv.reshape(-1,6),
                                                np.full(len(tri),i>=8))).astype('<f4'))
            focal = width/(2*math.tan(math.radians(72)/2))
            binary = np.concatenate(packets).tobytes()+texture
            data = subprocess.run(['node',str(Path(__file__).with_name('raster.mjs')),
                                  *map(str,(width,height,focal,177,190,192,atlas_size))],
                                  input=binary,stdout=subprocess.PIPE,check=True).stdout
            top = 50+row*(height+26)
            sheet.paste(Image.frombytes('RGB',(width,height),data),(col*width,top+22))
            draw.text((col*width+10,top),f'{station-140} m after timing  /  {lighting}',
                      font=font,fill='#23322b')
    sheet.save(folder/'driver-views.jpg',quality=94)
