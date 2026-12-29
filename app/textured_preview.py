"""Render source meshes with their native UVs, colour textures and alpha masks."""
import io
import struct
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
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
    if not path.startswith('/Game/'):
        raise ValueError('Material outside the game catalog.')
    pk=Package(game().read("acr/Content/"+path[6:]+".uasset"))
    refs=[p for p in pk.imported_package_names() if p.startswith("/Game/") and
          p.lower().endswith(("_b","_bc","_c","_basecolor","_albedo","_alb","_color_png_tex")) and not any(n in p.lower() for n in ("snow","placeholder"))]
    refs.sort(key=lambda p:(p.lower().endswith("_color_png_tex"),"foliage" not in p.lower(),path.split("/")[-2].lower() not in p.lower()))
    for p in refs:
        try:return texture(p)
        except ValueError:continue
    if depth<5:
        for parent in pk.imported_package_names():
            if parent.startswith("/Game/") and parent.rsplit("/",1)[-1].startswith("MI_") and parent!=path:
                try:return material_texture(parent,depth+1)
                except ValueError:continue
    raise ValueError("Base colour texture unavailable: "+path)


# Bounded scan conversion. A long diagonal blade has a large bounding box
# but covers very few pixels per row. Only visit those spans, then use the
# same pixel centres, barycentric test and draw order as the scalar renderer.
_SIZE = 384
_NEUTRAL = np.array([[[190, 201, 211, 255]]], dtype=np.uint8)
UNSUPPORTED = (KeyError, ValueError, struct.error, IndexError)


def _runs(counts, budget=65536):
    """Expand variable lengths in chunks, retaining input order and offsets."""
    ends = np.cumsum(counts, dtype=np.intp)
    first = 0
    while first < len(ends):
        base = int(ends[first - 1]) if first else 0
        # A single span never exceeds the preview width.
        stop = int(np.searchsorted(ends, base + budget, side="right"))
        if stop == first:
            raise ValueError('Preview span exceeds the pixel budget.')
        run = np.repeat(np.arange(first, stop), counts[first:stop])
        yield run, np.arange(base, int(ends[stop - 1])) - (ends[run] - counts[run])
        first = stop


def _spans(a, b, c):
    """Yield bounded batches of (triangle, pixel x, pixel y) candidates."""
    lo = np.ceil(np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1]) - .5).astype(np.intp)
    hi = np.floor(np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1]) - .5).astype(np.intp)
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, _SIZE - 1)
    for row, dy in _runs(np.maximum(0, hi - lo + 1)):
        y = lo[row] + dy
        centre = y + .5
        left = np.full(len(row), float(_SIZE))
        right = np.full(len(row), -1.)
        for p, q in ((a, b), (b, c), (c, a)):
            py, qy = p[row, 1], q[row, 1]
            hit = (centre >= np.minimum(py, qy)) & (centre <= np.maximum(py, qy)) & (py != qy)
            # Horizontal sides contribute their two endpoints via the other sides.
            slope = np.divide(q[row, 0] - p[row, 0], qy - py, out=np.zeros_like(py), where=hit)
            x = p[row, 0] + (centre - py) * slope
            np.minimum(left, x, out=left, where=hit)
            np.maximum(right, x, out=right, where=hit)
        x0 = np.maximum(0, np.ceil(left - .5000001).astype(np.intp))
        x1 = np.minimum(_SIZE - 1, np.floor(right - .4999999).astype(np.intp))
        for span, dx in _runs(np.maximum(0, x1 - x0 + 1)):
            yield row[span], x0[span] + dx, y[span]


def _section(buffers, faces, xy, depth, uv, lighting, tex):
    image, zbuf, winner = buffers
    h, w = tex.shape[:2]
    a, b, c = xy[faces].transpose(1, 0, 2)
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    good = np.abs(den) >= 1e-5
    a, b, c, den, faces = (values[good] for values in (a, b, c, den, faces))
    for tri, x, y in _spans(a, b, c):
        dx, dy = x + .5 - c[tri, 0], y + .5 - c[tri, 1]
        u = ((b[tri, 1] - c[tri, 1]) * dx + (c[tri, 0] - b[tri, 0]) * dy) / den[tri]
        t = ((c[tri, 1] - a[tri, 1]) * dx + (a[tri, 0] - c[tri, 0]) * dy) / den[tri]
        q = 1 - u - t
        keep = (u >= 0) & (t >= 0) & (q >= 0)
        pixel = y * _SIZE + x
        i, j, k = faces[tri].T
        z = u * depth[i] + t * depth[j] + q * depth[k]
        keep &= z > zbuf[pixel]
        if not keep.any():
            continue
        pixel, z, u, t, q, i, j, k = (v[keep] for v in (pixel, z, u, t, q, i, j, k))
        uu = u * uv[i, 0] + t * uv[j, 0] + q * uv[k, 0]
        vv = u * uv[i, 1] + t * uv[j, 1] + q * uv[k, 1]
        colours = tex[np.floor(vv * h).astype(np.intp) % h, np.floor(uu * w).astype(np.intp) % w]
        opaque = colours[:, 3] >= 90
        # Resolve occlusion *after* cutouts. Identical depths keep the first
        # source face, even if several faces share a pixel in one batch.
        np.maximum.at(zbuf, pixel[opaque], z[opaque])
        candidates = np.flatnonzero(opaque & (z == zbuf[pixel]))
        dest = pixel[candidates]
        winner[dest] = len(pixel)
        np.minimum.at(winner, dest, candidates)
        take = candidates[winner[dest] == candidates]
        light = u[take] * lighting[i[take]] + t[take] * lighting[j[take]] + q[take] * lighting[k[take]]
        image[pixel[take], :3] = np.clip(colours[take, :3] * light[:, None], 0, 255)
        image[pixel[take], 3] = 255

def png(image, mode, *, preview_only=False):
    info = PngImagePlugin.PngInfo()
    info.add_text("ContourPreview", mode)
    if preview_only:
        info.add_text("ContourSource", "recovered")
    out = io.BytesIO()
    image.save(out, "PNG", pnginfo=info, compress_level=3)
    return out.getvalue()


def _stamp(image, label, size=27):
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size)
    width = round(draw.textlength(label, font=font)) + 24
    x, y = image.width // 2, image.height - size // 2 - 10
    draw.rounded_rectangle((x - width // 2, y - size // 2 - 7, x + width // 2, y + size // 2 + 7),
                           radius=8, fill="#243441")
    draw.text((x, y), label, fill="#eef5f6", anchor="mm", font=font)


def missing(material, *, edge_on=False):
    """A labelled schematic, never a fabricated sample of a stock resource."""
    image = Image.new("RGBA", (192, 128))
    draw = ImageDraw.Draw(image)
    for y in (52, 39, 26):
        draw.polygon([(96, y - 19), (142, y), (96, y + 19), (50, y)],
                     fill="#495c6a", outline="#bdcbd3", width=3)
    if edge_on:
        _stamp(image, "ROTATE", 18)
        return png(image, "edge-on")
    _stamp(image, "NO SWATCH" if material else "NO MESH", 18)
    return png(image, "no-swatch" if material else "no-mesh")


def geometry(vertices, faces):
    """Estimate normals for a shape whose native material streams aren't readable."""
    a, b, c = vertices[faces].transpose(1, 0, 2)
    cross = np.cross(b - a, c - a)
    normals = np.zeros_like(vertices, dtype=float)
    for indices in faces.T:
        np.add.at(normals, indices, cross)
    normals /= np.maximum(1e-10, np.linalg.norm(normals, axis=1, keepdims=True))
    return dict(vertices=vertices, normals=normals, uv=np.zeros((len(vertices), 1, 2)),
                sections=[dict(faces=faces, material=None)])


def _material(path):
    if not path:
        return None
    try:
        tex = material_texture(path)
    except UNSUPPORTED:
        return None
    if path.startswith("/Game/Data/Crowd/CrowdMeshes/") and path.endswith("_Generated"):
        # The crowd shader selects a skin from a 2 x 2 atlas. Use one complete skin.
        tex = tex[:tex.shape[0] // 2, :tex.shape[1] // 2]
    return tex if np.any(tex[:, :, 3] >= 90) else None


# Preserve the original field kit projection. Above and Top expose the outline
# of flat ground pieces whose profile is hard to judge from the side.
ELEVATIONS = {"standard": (.22, .9755), "level": (0., 1.),
              "above": (2 ** -.5, 2 ** -.5), "top": (1., 0.)}


def render(model, angle=0, *, elevation="standard"):
    if elevation not in ELEVATIONS:
        raise ValueError("Unknown preview angle.")
    vertical, horizontal = ELEVATIONS[elevation]
    vertices = model["vertices"]
    yaw = .62 + angle
    right = np.array([np.cos(yaw), -np.sin(yaw), 0])
    up = np.array([np.sin(yaw) * vertical, np.cos(yaw) * vertical, -horizontal])
    depth = vertices @ np.cross(right, up)
    xy = np.column_stack((vertices @ right, vertices @ up))
    lo, hi = xy.min(axis=0), xy.max(axis=0)
    scale = 344 / max(.1, *(hi - lo))
    xy = (xy - (lo + hi) / 2) * scale + _SIZE / 2
    uv = model["uv"][:, 0]
    lighting = .72 + .28 * np.abs(model["normals"] @ np.array([.3, -.4, .866]))
    count = _SIZE ** 2
    buffers = (np.zeros((count, 4), np.uint8), np.full(count, -np.inf), np.empty(count, np.intp))
    kinds = set()
    for part in model["sections"]:
        tex = _material(part["material"])
        kinds.add(tex is not None)
        if tex is None:
            tex = _NEUTRAL
        faces = np.asarray(part["faces"])
        for start in range(0, len(faces), 8192):
            _section(buffers, faces[start:start + 8192], xy, depth, uv, lighting, tex)
    pixels = buffers[0].reshape(_SIZE, _SIZE, 4)
    if not pixels[:, :, 3].any():
        # A texture can have an opaque corner without covering any face.
        if True in kinds:
            sections = [dict(part, material=None) for part in model["sections"]]
            return render(dict(model, sections=sections), angle, elevation=elevation)
        return missing(False, edge_on=True)
    image = Image.fromarray(pixels)
    if False in kinds:
        mode = "partial" if True in kinds else "shape"
        # Reserve space below the silhouette so the label cannot cover the base.
        labelled = Image.new("RGBA", (_SIZE, _SIZE + 44))
        labelled.paste(image)
        _stamp(labelled, mode.upper(), 34)
        image = labelled
    else:
        mode = "textured"
    return png(image, mode, preview_only=model.get("preview_only", False))
