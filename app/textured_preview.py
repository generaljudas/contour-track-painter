"""Render source meshes with their native UVs, colour textures and alpha masks."""
import io
import struct
from functools import lru_cache
import numpy as np
from PIL import Image
from project import game
from stagegen.extract.zen import Package

@lru_cache(32)
def texture(path):
    package=Package(game().read("acr/Content/"+path[6:]+".uasset"))
    for e in package.exports:
        if e.name!=path.rsplit("/",1)[-1]:continue
        data=package.export_bytes(e)
        for fmt,(codec,block) in {"PF_DXT1":(1,8),"PF_DXT5":(3,16),"PF_BC7":(7,16)}.items():
            a=data.find(fmt.encode()+b"\0")
            if a<0:continue
            at=a+len(fmt)+1;first,count=struct.unpack_from("<2I",data,at)
            if not 0<=first<count or not 1<=count<=18:continue
            start=package.imported_hashes_off-count*32
            if struct.unpack_from("<Q",package.d,start-8)[0]!=count*32:continue
            cur=at+8
            for mip in range(count):
                offset,_,size,flag=struct.unpack_from("<QQQI",package.d,start+32*mip)
                end=cur+4+(size if flag==0x48 else 0)
                w,h,z=struct.unpack_from("<3I",data,end)
                if z!=1 or ((w+3)//4)*((h+3)//4)*block!=size:break
                if w<=1024 and h<=1024:
                    if flag==0x48:blob=data[cur+4:end]
                    elif flag==0x10501:
                        bulk=game().read("acr/Content/"+path[6:]+".ubulk");blob=bulk[offset:offset+size]
                    else:break
                    return np.asarray(Image.frombytes("RGBA",(w,h),blob,"bcn",(codec,fmt))).copy()
                cur=end+12
    raise ValueError("Texture layout unsupported: "+path)

@lru_cache(50)
def material_texture(path,depth=0):
    pk=Package(game().read("acr/Content/"+path[6:]+".uasset"))
    refs=[p for p in pk.imported_package_names() if p.startswith("/Game/") and
          p.lower().endswith(("_b","_bc","_c","_basecolor","_albedo","_alb","_color_png_tex")) and not any(n in p.lower() for n in ("snow","placeholder"))]
    refs.sort(key=lambda p:(p.lower().endswith("_color_png_tex"),"foliage" not in p.lower(),path.split("/")[-2].lower() not in p.lower()))
    for p in refs:
        try:return texture(p)
        except ValueError:continue
    if depth<5:
        for parent in pk.imported_package_names():
            if parent.rsplit("/",1)[-1].startswith("MI_") and parent!=path:
                try:return material_texture(parent,depth+1)
                except ValueError:continue
    raise ValueError("Base colour texture unavailable: "+path)

def render(model,angle=0):
    v=model["vertices"];normals=model["normals"]
    yaw=.62+angle
    right=np.array([np.cos(yaw),-np.sin(yaw),0])
    up=np.array([np.sin(yaw)*.22,np.cos(yaw)*.22,-.9755])
    towards=np.cross(right,up)
    xy=np.column_stack((v@right,v@up));depth=v@towards
    size=384;lo=xy.min(axis=0);hi=xy.max(axis=0);s=min(344/max(.1,hi[0]-lo[0]),344/max(.1,hi[1]-lo[1]))
    xy=(xy-(lo+hi)/2)*s+[size/2,size/2]
    image=np.zeros((size,size,4),np.uint8);zbuf=np.full((size,size),-np.inf)
    uv=model["uv"][:,0]
    lighting=.72+.28*np.abs(normals@np.array([.3,-.4,.866]))
    for part in model["sections"]:
        material = part["material"]
        tex = material_texture(material)
        if material.startswith("/Game/Data/Crowd/CrowdMeshes/") and material.endswith("_Generated"):
            # The stock crowd shader selects a skin from a 2 x 2 atlas.
            # Preview one complete skin with the mesh's original UV0.
            tex = tex[:tex.shape[0] // 2, :tex.shape[1] // 2]
        h,w=tex.shape[:2]
        for face in part["faces"]:
            p=xy[face];minx,miny=np.maximum(0,np.floor(p.min(axis=0)).astype(int))
            maxx,maxy=np.minimum(size-1,np.ceil(p.max(axis=0)).astype(int))
            if maxx<minx or maxy<miny:continue
            a,b,c=p;den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)<1e-5:continue
            xx,yy=np.meshgrid(np.arange(minx,maxx+1)+.5,np.arange(miny,maxy+1)+.5)
            u=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den
            t=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den
            q=1-u-t;inside=(u>=0)&(t>=0)&(q>=0)
            zz=u*depth[face[0]]+t*depth[face[1]]+q*depth[face[2]]
            zzview=zbuf[miny:maxy+1,minx:maxx+1]
            uu=u*uv[face[0],0]+t*uv[face[1],0]+q*uv[face[2],0]
            vv=u*uv[face[0],1]+t*uv[face[1],1]+q*uv[face[2],1]
            colors=tex[(np.floor(vv*h).astype(int)%h),(np.floor(uu*w).astype(int)%w)].copy()
            mask=inside&(zz>zzview)&(colors[:,:,3]>=90)
            if not mask.any():continue
            light=u*lighting[face[0]]+t*lighting[face[1]]+q*lighting[face[2]]
            colors[:,:,:3]=np.clip(colors[:,:,:3]*light[:,:,None],0,255).astype(np.uint8);colors[:,:,3]=255
            image[miny:maxy+1,minx:maxx+1][mask]=colors[mask];zzview[mask]=zz[mask]
    img=Image.fromarray(image)
    out=io.BytesIO();img.save(out,"PNG");return out.getvalue()

