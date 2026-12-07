"""Experimental Wales-style bare ground for an independent LiDAR stage.

All source textures are read from the owner's ACR installation. Generated art
stays in a local build; no game content is part of the Contour source package.
"""
import hashlib
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from project import game as configured_game  # initializes the bundled native tools
from goldhill_ground import sample_texture, smooth
from goldhill_ground_native import materials, rebuild_sections, slice_section, subset
from goldhill_bend_native import with_dependencies
from native import add_materials, import_path
from procmesh import read_component
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package
from textured_preview import texture


STYLE = 'wales-fresh-exp1'
MATERIAL = 'MI_ContourWalesFreshGround'
SIZE = 4096
TEXTURES = (
    ('/Game/Environments/WalesShared/TerrainTextures/T_GravelOnSoil_00_BC', 3.3),
    ('/Game/Environments/WalesShared/TerrainTextures/T_LowGrass_00_BC', 3.0),
    ('/Game/Environments/WalesShared/TerrainTextures/T_MossyGround_00_BC', 3.5),
    ('/Game/Environments/WalesShared/TerrainTextures/T_CoarseRocks_00_BC', 4.2),
)


def _atlas(bounds, road, origin, progress):
    """Blend locally sourced tiles using only road proximity and gentle variation."""
    progress('Baking an experimental Wales-style bare-ground atlas.')
    source = [(texture(path)[:, :, :3], period) for path, period in TEXTURES]
    line = np.asarray(road['centre'], dtype=float)[:, :2]
    widths = np.asarray(road.get('widths', np.full(len(line), road['width'])), dtype=float)
    if len(line) != len(widths) or len(line) < 2:
        raise ValueError('The LiDAR road cannot guide ground blending.')
    tree = cKDTree(line)
    lo, hi = np.asarray(bounds, dtype=float)
    if np.any(hi <= lo) or np.max(hi-lo) > 500:
        raise ValueError('The experimental atlas needs one short, finite terrain section.')
    grid = SIZE // 8
    gx = lo[0] + (np.arange(grid)+.5)/grid*(hi[0]-lo[0])
    gy = lo[1] + (np.arange(grid)+.5)/grid*(hi[1]-lo[1])
    xx, yy = np.meshgrid(gx, gy)
    points = np.column_stack((xx.ravel(), yy.ravel())) - origin[:2]
    distance, nearest = tree.query(points)
    outside = distance-widths[nearest]/2
    x, y = points.T
    wave = .55*np.sin(x*.21+y*.14)+.35*np.cos(x*.11-y*.28)+.20*np.sin(x*.53-y*.47)
    gravel = 1-smooth((outside-.2-wave*.35)/2.3)
    moss = np.clip(.28+.18*np.sin(x*.10-y*.12)+.10*wave, .08, .58)
    rock = np.clip((outside-6)/10, 0, 1)*np.clip(.10+.10*np.sin(x*.07+y*.18), 0, .22)
    rest = 1-gravel
    weights = np.stack((gravel, rest*(1-moss-rock), rest*moss, rest*rock))
    weights /= weights.sum(axis=0)
    masks = [Image.fromarray(w.reshape(grid, grid).astype(np.float32)).resize(
             (SIZE, SIZE), Image.Resampling.BILINEAR) for w in weights]
    base = np.empty((SIZE, SIZE, 3), np.uint8)
    xs = lo[0] + (np.arange(SIZE)+.5)/SIZE*(hi[0]-lo[0])
    ys = lo[1] + (np.arange(SIZE)+.5)/SIZE*(hi[1]-lo[1])
    for first in range(0, SIZE, 32):
        px, py = np.meshgrid(xs, ys[first:first+32])
        u = px.ravel() + .15*np.sin(py.ravel()*.23)
        v = py.ravel() + .18*np.cos(px.ravel()*.19)
        color = np.zeros((len(u), 3), np.float32)
        for i, (pixels, period) in enumerate(source):
            weight = np.asarray(masks[i].crop((0, first, SIZE, first+32))).reshape(-1, 1)
            tile = sample_texture(pixels, u/period+i*.17, v/period)
            color += (tile**2.2)*weight
        color *= (1+.035*np.sin(u*.08+v*.05))[:, None]
        base[first:first+32] = np.uint8(np.clip(color, 0, 1).reshape(px.shape+(3,))**(1/2.2)*255+.5)
    normal = np.empty_like(base);normal[:] = (128, 128, 255)
    packed = np.empty_like(base);packed[:] = (230, 218, 0)
    return {name:Image.fromarray(pixels) for name, pixels in
            (('BaseColor', base), ('Normal', normal), ('Packed', packed))}


def apply(raw, game, track, progress):
    """Rebind only visual off-road sections, preserving all road and physics data."""
    pk = Package(raw)
    index, = [i for i, e in enumerate(pk.exports) if e.name == 'MeshComponent'
              and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body = pk.export_bytes(pk.exports[index])
    meshes, refs = read_component(body)
    if len(meshes) < 3:
        raise ValueError('Expected road, shoulder and verge in the fresh stage.')
    names = [import_path(pk, r) for r in refs]
    from new_stage_cook import PALETTE
    if names[0] != PALETTE['road'] or not set(names[1:]) <= set(PALETTE.values()):
        raise ValueError('Fresh-ground experiment requires the unchanged LiDAR palette.')
    r = Reader(body);r.header_full();r.i32()
    if r.u32() != len(meshes):
        raise ValueError('Visual section count changed.')
    start = r.p;end = start;sections=[];layouts=[]
    for mesh in meshes:
        layout = slice_section(body[end:], mesh)
        sections.append(body[end:end+layout[2]]);layouts.append(layout);end += layout[2]
    vertices = np.vstack([m[0][:, :2] for m in meshes[1:]])/100
    bounds = (np.floor(vertices.min(axis=0))-.5, np.ceil(vertices.max(axis=0))+.5)
    origin = np.asarray(track.fit['origin_ue_m'], dtype=float)
    images = _atlas(bounds, track.road, origin, progress)
    art = lambda name:'/Game/Stagegen/'+track.level+'/WalesFresh/'+name
    created = materials(game, images, art, MATERIAL)
    resolver = SimpleNamespace(read=lambda path:created[path][1])
    pk, imports = add_materials(pk, resolver, [art(MATERIAL)])
    ref = imports[art(MATERIAL)]
    pk = with_dependencies(pk, {index:[ref]})
    for i in range(1, len(meshes)):
        sections[i] = subset(sections[i], *meshes[i], layouts[i], bounds)
    changed = rebuild_sections(body, start, end, sections, refs, [refs[0]]+[ref]*(len(refs)-1))
    result = rewrite_package(pk, {index:changed})
    checked = Package(result)
    again, checked_refs = read_component(checked.export_bytes(checked.exports[index]))
    if checked_refs != [refs[0]]+[ref]*(len(refs)-1) or sections[0] != body[start:start+len(sections[0])]:
        raise ValueError('Experimental ground changed the road section.')
    for before, after in zip(meshes, again, strict=True):
        np.testing.assert_array_equal(before[0][before[1]], after[0][after[1]])
    if any(import_path(checked, r) != art(MATERIAL) for r in checked_refs[1:]):
        raise ValueError('Experimental ground material did not round trip.')
    return result, created, dict(style=STYLE, material=art(MATERIAL),
                                 source_textures=[p for p,_ in TEXTURES],
                                 bounds_world_m=[p.tolist() for p in bounds],
                                 road_section_sha256=hashlib.sha256(sections[0]).hexdigest(),
                                 terrain_sections=len(meshes)-1)
