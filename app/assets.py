"""Local mesh inspection. Render small previews without copying game models into the app."""
import io
import hashlib
import json
import os
import struct
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from project import game, catalog
from stagegen.extract.zen import Package
from stagegen.extract.unversioned import Reader
from stagegen.build.mesh_clip import find_lods
from native import import_path
from native_foliage_mesh import read_colors

@lru_cache(12)
def mesh(path):
    asset=catalog()[path]
    if asset["group"]=="Terrain":raise ValueError("Ground materials have no placement mesh.")
    pk=Package(game().read("acr/Content/"+path[6:]+".uasset"))
    exp,=[e for e in pk.exports if e.name==asset["source"] and e.public_hash]
    data=pk.export_bytes(exp);lods=find_lods(data)
    if not lods or not lods[0].index_bufs: raise ValueError("No readable static LOD in "+asset["name"])
    lod=lods[0];idx,size,width=lod.index_bufs[0];n=lod.n
    verts=np.frombuffer(data,"<f4",n*3,lod.pos_off).reshape(-1,3).astype(float)
    faces=np.frombuffer(data,"<u"+str(width),size//width,idx).reshape(-1,3)
    if not len(faces) or faces.max()>=n or not np.isfinite(verts).all():raise ValueError("Invalid mesh geometry.")
    return pk,data,lod,verts,faces

def material_slots(path):
    pk,data,*_=mesh(path)
    r=Reader(data);fields,_=r.header_full()
    if 3 not in fields:raise ValueError("No supported material slots for "+path)
    if path == '/Game/Foliage/GroundCover/GreenGrassLong02/SM_GreengrassLong02':
        # This installed grass has a per-platform LOD entry before the slots.
        if fields != [1, 3, 4, 26] or (r.u32(), r.u32()) != (1, 1):
            raise ValueError("Unsupported Munster grass layout.")
    count=r.u32();mats=[]
    if not 1<=count<=128:raise ValueError("Unexpected material slot count.")
    for i in range(count):
        at=r.p
        if r.header_full()!=([0,1,2,3],[4]): raise ValueError("Unsupported material slot layout: "+path)
        header=data[at:r.p]
        mats.append(import_path(pk,r.i32()))
        r.raw(16) # slot and imported slot names
        if i<count-1:
            following=data.find(header,r.p,r.p+128)
            if following<0:raise ValueError("Unsupported UV-channel info in "+path)
            r.p=following
    return tuple(mats)


@lru_cache(10)
def native_mesh(path):
    return _material_model(path)


def _surface_indices(data, offset, n):
    """Read only the index list directly after a complete native colour stream."""
    wide, element, size = struct.unpack_from("<III", data, offset)
    width = 4 if wide else 2
    if wide not in (0, 1) or element != 1 or not size or size % (3 * width) or offset + 12 + size > len(data):
        raise ValueError("Invalid preview index header.")
    faces = np.frombuffer(data, "<u" + str(width), size // width, offset + 12).reshape(-1, 3)
    if faces.max() >= n or len(np.unique(faces)) != n:
        raise ValueError("Incomplete preview index coverage.")
    return faces


@lru_cache(4)
def _recover_surface(path):
    return dict(_material_model(path, recover=True), preview_only=True)


def display_model(path):
    """Preview-only recovery. The cooker and placement checks call native_mesh."""
    import textured_preview as preview
    try:
        return native_mesh(path)
    except preview.UNSUPPORTED:
        _, _, _, vertices, faces = mesh(path)
        # Some generated landscapes have short lists inside the vertex data.
        # Do not present those fragments as the complete object. Require both
        # the typed stream boundary and matching sections before using another.
        if len(np.unique(faces)) != len(vertices):
            return _recover_surface(path)
        return dict(preview.geometry(vertices, faces), preview_only=True)


def _material_model(path, *, recover=False):
    pk,data,lod,vertices,faces=mesh(path)
    mats=material_slots(path)
    count=len(mats)
    a=lod.pos_off+12*lod.n
    if data[a:a+2]!=b'\x05\x00':raise ValueError("Unsupported vertex stream.")
    channels,n=struct.unpack_from("<II",data,a+2)
    if n!=lod.n or not 1<=channels<=8 or struct.unpack_from("<II",data,a+18)!=(8,n):raise ValueError("Unsupported tangent stream.")
    packed=np.frombuffer(data,"i1",8*n,a+26).reshape(n,8)
    u=a+26+8*n;uv_size,uv_count=struct.unpack_from("<II",data,u)
    if uv_size not in (4,8) or uv_count!=n*channels: raise ValueError("Unsupported UV layout.")
    uv=np.frombuffer(data,"<f"+str(uv_size//2),uv_count*2,u+8).reshape(n,channels,2).astype(float)
    uv=uv[:,:2] if channels>1 else np.repeat(uv,2,axis=1)
    colour_offset = u + 8 + uv_size * uv_count
    colors, kind = read_colors(data, colour_offset, n, lod.index_bufs[0][0])
    if recover:
        if kind != "native":
            raise ValueError("Cannot verify the preview index offset.")
        faces = _surface_indices(data, colour_offset + 18 + 4*n, n)
    m=data.rfind(b'\x05\x08',0,lod.pos_off-18)
    if m<0:raise ValueError("Missing native material sections.")
    ns=struct.unpack_from("<I",data,m+2)[0];parts=[];cursor=0
    if not 1<=ns<=count:raise ValueError("Invalid material sections.")
    for j in range(ns):
        slot,first,nt,lo,hi=struct.unpack_from("<5I",data,m+6+40*j)
        block=faces[first//3:first//3+nt]
        if slot>=count or first!=cursor or len(block)!=nt or nt==0 or block.min()<lo or block.max()>hi:
            raise ValueError("Invalid native material range.")
        if recover and (block.min() != lo or block.max() != hi or hi >= n):
            raise ValueError("Preview section bounds disagree.")
        parts.append(dict(material=mats[slot],faces=block));cursor+=3*nt
    if cursor!=faces.size or not np.isfinite(uv).all():raise ValueError("Incomplete native mesh.")
    return dict(vertices=vertices,sections=parts,normals=packed[:,4:7].astype(float)/127,
                tangents=packed[:,:3].astype(float)/127,uv=uv,colors=colors)

def texture_swatch(path):
    """Use a resident mip of one referenced base-colour texture for the material tile."""
    mat=Package(game().read("acr/Content/"+path[6:]+".uasset"))
    refs=[p for p in mat.imported_package_names() if p.startswith("/Game/") and
          p.lower().endswith(("_bc","_c","_basecolor","_albedo")) and "placeholder" not in p.lower()]
    preferred={"MI_ElatiaTerrainParent":"T_TrampledSoil_BC","MI_ElatiaGravel1RoadsideParent":"T_GroundGravel_00_BC"}
    refs.sort(key=lambda p:p.rsplit("/",1)[-1]!=preferred.get(path.rsplit("/",1)[-1]))
    for ref in refs[:4]:
        pkg=Package(game().read("acr/Content/"+ref[6:]+".uasset"))
        for e in pkg.exports:
            if e.name!=ref.rsplit("/",1)[-1]:continue
            data=pkg.export_bytes(e)
            for fmt,(codec,block) in {"PF_DXT1":(1,8),"PF_DXT5":(3,16),"PF_BC7":(7,16)}.items():
                tag=fmt.encode()+b"\0";a=data.find(tag)
                if a<0:continue
                at=a+len(tag);first,count=struct.unpack_from("<2I",data,at)
                if not 0<=first<count or not 1<=count<=18:continue
                start=pkg.imported_hashes_off-count*32
                if struct.unpack_from("<Q",pkg.d,start-8)[0]!=count*32:continue
                cur=at+8
                for m in range(count):
                    _,_,size,flag=struct.unpack_from("<QQQI",pkg.d,start+32*m)
                    if flag not in (0x48,0x10501) or struct.unpack_from("<I",data,cur)[0]!=m:break
                    off=cur+4;end=off+(size if flag==0x48 else 0)
                    if end+12>len(data):break
                    w,h,z=struct.unpack_from("<3I",data,end);cur=end+12
                    if flag==0x48 and z==1 and 8<=min(w,h)<=max(w,h)<=256 and ((w+3)//4)*((h+3)//4)*block==size:
                        tex=Image.frombytes("RGBA",(w,h),data[off:end],"bcn",(codec,fmt))
                        return _tile(tex, "swatch")
    raise ValueError("No supported resident base-colour mip.")


def _tile(texture, mode):
    from textured_preview import png
    # Terrain uses its own opacity. An albedo's alpha often stores other data.
    tex = texture.convert("RGB").resize((142, 70), Image.Resampling.BILINEAR)
    mask = Image.new("L", tex.size)
    ImageDraw.Draw(mask).ellipse((0, 0, 141, 69), fill=255)
    image = Image.new("RGBA", (192, 128))
    image.paste(tex, (25, 29), mask)
    return png(image, mode)


def render_thumbnail(path, angle, elevation="standard"):
    import textured_preview as preview
    asset = catalog()[path]  # Do not accept arbitrary package references from the view.
    if asset["group"] == "Terrain":
        try:
            return texture_swatch(path)
        except preview.UNSUPPORTED:
            # The parent or a streamed mip can still provide an indicative tile.
            try:
                pixels = preview.material_texture(path)
            except preview.UNSUPPORTED:
                return preview.missing(True)
            return _tile(Image.fromarray(pixels), "reference")

    try:
        model = display_model(path)
    except preview.UNSUPPORTED:
        return preview.missing(False)
    return preview.render(model, angle, elevation=elevation)


def preview_info(data):
    with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
        return dict(mode=image.info.get("ContourPreview", "unknown"),
                    preview_only=image.info.get("ContourSource") == "recovered")


def preview_mode(data):
    return preview_info(data)["mode"]


@lru_cache(1)
def preview_directory():
    stock = game()
    # Materials and textures may live in different containers from their mesh.
    sources = []
    for archive in sorted(stock.paks.iterdir()):
        if archive.suffix.lower() in ('.utoc', '.ucas'):
            stat = archive.stat()
            sources.append((archive.name, stat.st_size, stat.st_mtime_ns))
    renderer = hashlib.sha256()
    for module in (Path(__file__), Path(__file__).with_name('textured_preview.py')):
        renderer.update(module.read_bytes())
    signature = json.dumps([renderer.hexdigest(), str(stock.paks), stock.build, sources])
    key = hashlib.sha256(signature.encode()).hexdigest()
    return Path(os.environ['CONTOUR_DATA']) / 'engine-state' / 'asset-previews' / key


@lru_cache(1024)
def preview_file(path, angle, elevation="standard"):
    from textured_preview import ELEVATIONS
    if elevation not in ELEVATIONS:
        raise ValueError("Unknown preview angle.")
    if catalog()[path]['group'] == 'Terrain':
        angle, elevation = 0, "standard"
    key = hashlib.sha256(f'{path}\n{float(angle).hex()}\n{elevation}'.encode()).hexdigest()
    return preview_directory() / (key + '.png')


@lru_cache(180)
def read_preview(file):
    data = file.read_bytes()
    with Image.open(io.BytesIO(data), formats=['PNG']) as image:
        image.verify()
    return data


def cached_thumbnail(path, angle, elevation="standard"):
    try:
        return read_preview(preview_file(path, angle, elevation))
    except (OSError, SyntaxError, ValueError, struct.error):
        return None


_preview_locks = [threading.Lock() for _ in range(64)]


@lru_cache(180)
def thumbnail(path, angle=0, elevation="standard"):
    # The library and inspector can request the same preview simultaneously.
    with _preview_locks[hash(path) % len(_preview_locks)]:
        saved = cached_thumbnail(path, angle, elevation)
        if saved is not None:
            return saved
        data = render_thumbnail(path, angle, elevation)
        temp = None
        try:
            file = preview_file(path, angle, elevation)
            file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(data)
            os.replace(temp, file)
        except OSError:
            pass  # A read-only or full cache still allows the preview to display.
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
        return data
