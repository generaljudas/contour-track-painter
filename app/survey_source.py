"""Local survey readers for the transient route review. Never edit an input file."""
import base64
import hashlib
import io
import math
from pathlib import Path
import tempfile
from xml.etree import ElementTree

import numpy as np
from PIL import Image, TiffImagePlugin
from scipy.ndimage import convolve, map_coordinates

from lidar_import import MAX_PIXELS, TerrainRaster


def check_size(width, height):
    if min(width, height) < 2 or width * height > MAX_PIXELS:
        raise ValueError('Choose closer tiles covering up to 64 million cells.')


def mosaic(paths):
    """Place matching pixel centres exactly. Uncovered cells stay missing."""
    first = TerrainRaster(paths[0])
    if len(paths) == 1:
        return first, first.metadata()
    if first.epsg in (0, 32767):
        raise ValueError('Joining tiles needs a known projected coordinate system.')
    tiles = [first.metadata()]
    for path in paths[1:]:
        tile = TerrainRaster(path)
        pos = first.pixels(tile.world([0, 0]))
        if (tile.epsg != first.epsg or not np.array_equal(tile.scale, first.scale)
                or not np.allclose(pos, pos.round(), rtol=0, atol=.0001)):
            raise ValueError('Choose tiles from the same survey with aligned grids, projection and spacing.')
        x, y = map(int, pos.round())
        left, top = min(x, 0), min(y, 0)
        w, h = max(first.width, x+tile.width)-left, max(first.height, y+tile.height)-top
        check_size(w, h)
        grid = np.full((h, w), np.nan, dtype='f4')
        grid[-top:first.height-top, -left:first.width-left] = first.values
        target = grid[y-top:y-top+tile.height, x-left:x-left+tile.width]
        valid = np.isfinite(tile.values)
        if np.any(np.abs(target-tile.values) > .01):
            raise ValueError('Overlapping tiles disagree on elevation. Select one survey.')
        target[valid] = tile.values[valid]
        first.values, first.width, first.height = grid, w, h
        first.offset += np.array([left, -top])*first.scale
        tiles.append(tile.metadata())
    first.sha256 = hashlib.sha256(''.join(t['sha256'] for t in tiles).encode()).hexdigest()
    return first, dict(first.metadata(), tiles=tiles)


def cloud(path):
    """Accumulate ground returns by cell with bounded chunks and no long gap filling."""
    import laspy
    with laspy.open(path) as reader:
        header = reader.header
        try:
            crs = header.parse_crs()
        except (ValueError, RuntimeError):
            crs = None
        reason = ''
        if not crs or not crs.is_projected or not crs.to_epsg() or crs.to_epsg() >= 32767:
            reason = 'View only. Stage creation needs a known projected coordinate system in metres.'
        elif any(abs(axis.unit_conversion_factor - 1) > 1e-8 for axis in crs.axis_info):
            reason = 'View only. Convert the survey to projected metres before marking a stage.'
        low, high = header.mins[:2], header.maxs[:2]
        span = high-low
        if not np.isfinite(span).all() or np.any(span <= 0) or header.point_count == 0:
            raise ValueError('The point cloud has no usable horizontal extent.')
        # Allow a small overview even when the source is too large for a road grid.
        step = max(1., math.ceil(math.sqrt(float(np.prod(span))/8_000_000)), float(max(span))/20000)
        if reason:
            step = max(span)/1536
        elif step > 4:
            reason = 'View only. Choose a smaller point cloud for ground spacing of 4 m or finer.'
        w, h = [int(v/step)+1 for v in span]
        w, h = max(w, 2), max(h, 2)
        check_size(w, h)
        shape = (h, w)
        counts = np.zeros(shape, dtype='u4')
        sums = np.zeros(shape, dtype='f8')
        overview = np.full(shape, np.inf, dtype='f4')
        for batch in reader.chunk_iterator(250_000):
            x, y, z = map(np.asarray, (batch.x, batch.y, batch.z))
            col = np.floor((x-low[0])/step).astype(int)
            row = np.floor((high[1]-y)/step).astype(int)
            if np.any((col < 0) | (row < 0) | (col >= w) | (row >= h)) or not np.isfinite(z).all():
                raise ValueError('Point coordinates disagree with the LAS header. Check the survey bounds.')
            np.minimum.at(overview, (row, col), z)
            keep = (np.asarray(batch.classification) == 2) & (np.asarray(batch.withheld) == 0)
            cells = row[keep], col[keep]
            np.add.at(counts, cells, 1)
            np.add.at(sums, cells, z[keep])
    ground = int(counts.sum())
    if not ground:
        reason = 'View only. This cloud has no classified ground (class 2). Showing lowest returns.'
        grid = overview
        grid[~np.isfinite(grid)] = np.nan
    else:
        grid = np.divide(sums, counts, out=np.full(shape, np.nan, 'f4'), where=counts > 0)
        # Interpolate isolated holes only, between measured neighbours on opposing sides.
        ok = counts > 0
        cross = np.array([[0,1,0],[1,0,1],[0,1,0]])
        n = convolve(ok.astype('u1'), cross, mode='constant')
        holes = (~ok) & (n >= 3)
        grid[holes] = convolve(np.nan_to_num(grid), cross, mode='constant')[holes]/n[holes]
    detail = dict(filename=path.name, point_count=int(header.point_count), ground_points=ground,
                  width=w, height=h, resolution_m=[step, step], view_only=reason)
    if reason:
        return None, dict(detail, preview_png=shade(grid, (step, step)))
    # Keep the existing ground GeoTIFF contract and validation at the import boundary.
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[33550] = (step, step, 0.)
    tags[33922] = (0., 0., 0., float(low[0]), float(high[1]), 0.)
    tags[34735] = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1,
                   3072, 0, 1, crs.to_epsg(), 3076, 0, 1, 9001)
    with tempfile.TemporaryDirectory(prefix='contour-ground-') as folder:
        file = Path(folder)/'ground.tif'
        Image.fromarray(grid).save(file, tiffinfo=tags)
        terrain = TerrainRaster(file)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    source = dict(terrain.metadata(), ground_grid_sha256=terrain.sha256,
                  sampling='Mean of class 2 returns excluding withheld points. Interpolate isolated cells with 3+ cardinal neighbours.',
                  **detail)
    source['sha256'] = digest
    return terrain, source


def read(paths):
    if not isinstance(paths, list) or not 1 <= len(paths) <= 32:
        raise ValueError('Choose one point cloud or up to 32 neighbouring GeoTIFF tiles.')
    paths = [Path(p).resolve(strict=True) for p in paths]
    if len(paths) == 1 and paths[0].suffix.lower() in ('.las', '.laz'):
        return cloud(paths[0])
    return mosaic(paths)


def shade(grid, spacing):
    """Hillshade plus elevation tint. Transparent holes remain visible on the map."""
    h, w = grid.shape
    stride = max(1, math.ceil(max(h, w)/3072))
    z = grid[::stride, ::stride]
    ok = np.isfinite(z)
    lo, hi = np.percentile(z[ok], [2, 98]) if ok.any() else (0, 1)
    relief = np.clip((np.nan_to_num(z, nan=lo)-lo)/max(.01, hi-lo), 0, 1)
    dy, dx = [np.nan_to_num(np.gradient(z, max(.01, scale*stride), axis=i))
              if z.shape[i] > 1 else 0 for i, scale in enumerate(reversed(spacing))]
    brightness = np.clip(.78+.42*np.tanh((dx+dy)*2.4), .35, 1.18)
    rgb = np.stack([104+114*relief, 143+78*relief, 129+52*relief], axis=2)
    brightness = np.broadcast_to(brightness, z.shape)
    rgba = np.dstack((np.clip(rgb*brightness[..., None], 0, 255), ok*255)).astype('u1')
    out = io.BytesIO()
    Image.fromarray(rgba).save(out, format='PNG', compress_level=2)
    return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode('ascii')


def _segments(terrain, path):
    from pyproj import Transformer
    path = Path(path)
    if path.suffix.lower() != '.gpx' or path.stat().st_size > 8_000_000:
        raise ValueError('Choose a GPX under 8 MB. Export a shorter track if the file is larger.')
    if terrain.epsg in (0, 32767):
        raise ValueError('This survey has no known projection. Open georeferenced ground or trace by hand.')
    try:
        xml = ElementTree.parse(path)
    except (ElementTree.ParseError, LookupError) as error:
        raise ValueError('The GPX is not readable XML. Export the original track again in GPX format.') from error
    segments = xml.findall('.//{*}trkseg') + xml.findall('.//{*}rte')
    if not segments:
        raise ValueError('No track segments or routes found. Export a track or route instead of individual waypoints.')
    return segments, Transformer.from_crs(4326, terrain.epsg, always_xy=True)


def _coordinates(segment):
    for point in segment:
        if point.tag.split('}')[-1] not in ('trkpt', 'rtept'):
            continue
        try:
            lon, lat = float(point.attrib['lon']), float(point.attrib['lat'])
            if -180 <= lon <= 180 and -90 <= lat <= 90:
                yield lon, lat
                continue
        except (KeyError, ValueError):
            pass
        yield None


def guide(terrain, path):
    segments, transform = _segments(terrain, path)
    if len(segments) != 1:
        raise ValueError('Choose a single continuous GPX segment. Gaps cannot be joined automatically.')
    points = list(_coordinates(segments[0]))
    if not 2 <= len(points) <= 10000:
        raise ValueError('Use 2 to 10,000 GPX points and a survey with a known projection.')
    if None in points:
        raise ValueError('Check the GPX for missing or invalid latitude and longitude values.')
    pixels = terrain.pixels(np.column_stack(transform.transform(*zip(*points), errcheck=True)))
    if not np.isfinite(pixels).all() or np.any(pixels < 0) or np.any(pixels > [terrain.width-1, terrain.height-1]):
        raise ValueError('Part of the GPX lies outside the survey. Add neighbouring tiles or mark the road by hand.')
    return pixels.tolist()


def inspect_guide(terrain, path):
    """Keep separate recordings and missing coordinates separate. Only return guide proposals."""
    segments, transform = _segments(terrain, path)
    counts = dict(segments=len(segments), duplicates=0, invalid=0, outside=0, missing=0, short=0, split=0)
    choices = []
    total = 0
    for index, segment in enumerate(segments, 1):
        points = list(_coordinates(segment))
        total += len(points)
        if total > 100_000:
            raise ValueError('Export a shorter recording. Use at most 10,000 points for each guide.')
        if not points:
            continue
        coords = np.array([p or (np.nan, np.nan) for p in points])
        xy = np.column_stack(transform.transform(coords[:, 0], coords[:, 1]))
        pixels = terrain.pixels(xy)
        inside = (np.isfinite(pixels).all(axis=1) & (pixels >= 0).all(axis=1)
                  & (pixels <= [terrain.width-1, terrain.height-1]).all(axis=1))
        covered = inside.copy()
        covered[inside] = np.isfinite(probe(terrain, xy[inside]))
        run, length = [], 0.

        def finish():
            if len(run) >= 2 and length >= 40:
                choices.append(dict(segment=index, first=run[0]+1, last=run[-1]+1,
                                    length=round(length, 1), points=pixels[run].tolist()))
            elif run:
                counts['short'] += 1

        for i, point in enumerate(points):
            if not covered[i]:
                counts['invalid' if point is None else 'missing' if inside[i] else 'outside'] += 1
                finish()
                run, length = [], 0.
                continue
            if run:
                gap = math.dist(xy[run[-1]], xy[i])
                if gap < .05:
                    counts['duplicates'] += 1
                    continue
                if gap > 29000:
                    finish()
                    counts['split'] += 1
                    run, length = [], 0.
                else:
                    if len(run) == 10000 or length+gap > 29000:
                        finish()
                        counts['split'] += 1
                        run, length = [run[-1]], 0.
                    length += gap
            run.append(i)
        finish()
    if not total:
        raise ValueError('The segments have no track or route points. Export a recorded GPX track.')
    choices.sort(key=lambda item: -item['length'])
    clean = len(choices) == 1 and len(segments) == 1 and len(choices[0]['points']) == total
    return dict(counts=counts, total=total, clean=clean, available=len(choices), choices=choices[:20])


def probe(terrain, xy):
    pixels = terrain.pixels(xy)
    return map_coordinates(terrain.values, np.moveaxis(pixels[..., ::-1], -1, 0),
                           order=1, mode='constant', cval=np.nan)
