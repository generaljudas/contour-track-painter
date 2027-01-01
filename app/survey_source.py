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
        if first.vertical_epsg and tile.vertical_epsg and first.vertical_epsg != tile.vertical_epsg:
            raise ValueError('These tiles use different vertical references. Request one height datum for all tiles.')
        first.vertical_epsg = first.vertical_epsg or tile.vertical_epsg
        if tile.height_unit is None:
            first.height_unit = None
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


def ground_grid(grid, left, top, step, epsg, dy=None):
    # Keep the existing ground GeoTIFF contract and validation at the import boundary.
    tags = TiffImagePlugin.ImageFileDirectory_v2()
    tags[33550] = (float(step), float(step if dy is None else dy), 0.)
    tags[33922] = (0., 0., 0., float(left), float(top), 0.)
    tags[34735] = (1, 1, 0, 4, 1024, 0, 1, 1, 1025, 0, 1, 1,
                   3072, 0, 1, int(epsg), 3076, 0, 1, 9001)
    with tempfile.TemporaryDirectory(prefix='contour-ground-') as folder:
        file = Path(folder)/'ground.tif'
        Image.fromarray(grid).save(file, tiffinfo=tags)
        return TerrainRaster(file)


def cloud_header(path, header):
    """Use identical coordinate and classification requirements in the area browser."""
    end = header.offset_to_point_data + header.point_count*header.point_format.size
    if not header.are_points_compressed and path.stat().st_size < end:
        raise ValueError('The LAS download is incomplete. Get a fresh copy from the provider.')
    try:
        crs = header.parse_crs()
        # A compound horizontal + vertical CRS can have two valid EPSG
        # identifiers even when their combination has no code of its own.
        horizontal = crs.to_2d() if crs else None
    except (ValueError, RuntimeError):
        crs = horizontal = None
    reason = ''
    if not horizontal or not horizontal.is_projected or not horizontal.to_epsg() or horizontal.to_epsg() >= 32767:
        reason = 'View only. Stage creation needs a known projected coordinate system in metres.'
    elif len(crs.axis_info) > 2 and crs.axis_info[2].direction != 'up':
        reason = 'View only. Check the direction of the vertical axis.'
    elif any(abs(axis.unit_conversion_factor - 1) > 1e-8 for axis in crs.axis_info):
        reason = 'View only. Convert the survey to projected metres before marking a stage.'
    return crs, horizontal, reason


def cloud_heights(counts, sums, measured_only):
    shape = counts.shape
    grid = np.divide(sums, counts, out=np.full(shape, np.nan, 'f4'), where=counts > 0)
    measured = int(np.count_nonzero(counts))
    estimated = 0
    if not measured_only:
        # One pass using actual measured neighbours, never a chain of estimates.
        ok = counts > 0
        cross = np.array([[0,1,0],[1,0,1],[0,1,0]])
        n = convolve(ok.astype('u1'), cross, mode='constant')
        holes = (~ok) & (n >= 3)
        estimated = int(np.count_nonzero(holes))
        grid[holes] = convolve(np.nan_to_num(grid), cross, mode='constant')[holes]/n[holes]
    return grid, measured, estimated


def cloud(path, conversion=None, height_factor=1., *, grid_m=None, measured_only=False):
    """Accumulate ground returns by cell with bounded chunks and no long gap filling."""
    import laspy
    with laspy.open(path) as reader:
        header = reader.header
        crs, horizontal, reason = cloud_header(path, header)
        low, high = header.mins[:2], header.maxs[:2]
        project = None
        if conversion:
            from pyproj import CRS, Transformer
            horizontal = CRS.from_epsg(conversion.target)
            project = Transformer.from_crs(conversion.crs, horizontal, always_xy=True, allow_ballpark=False)
            low, high = conversion.low, conversion.high
            reason = ''
        span = high-low
        if not np.isfinite(span).all() or np.any(span <= 0) or header.point_count == 0:
            raise ValueError('The point cloud has no usable horizontal extent.')
        # Allow a small overview even when the source is too large for a road grid.
        step = max(1., math.ceil(math.sqrt(float(np.prod(span))/8_000_000)), float(max(span))/20000)
        minimum = step
        if grid_m is not None:
            if (type(grid_m) not in (int, float) or not minimum <= grid_m <= 4
                    or grid_m != minimum and not float(grid_m).is_integer()):
                raise ValueError('Use the default grid or a whole number of metres from the default spacing to 4 m.')
            step = grid_m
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
        received = 0
        for batch in reader.chunk_iterator(250_000):
            received += len(batch)
            x, y, z = map(np.asarray, (batch.x, batch.y, batch.z))
            if project:
                x, y = project.transform(x, y, errcheck=True)
            if height_factor != 1:
                z = z * height_factor
            col = np.floor((x-low[0])/step).astype(int)
            row = np.floor((high[1]-y)/step).astype(int)
            if np.any((col < 0) | (row < 0) | (col >= w) | (row >= h)) or not np.isfinite(z).all():
                raise ValueError('Point coordinates disagree with the LAS header. Check the survey bounds.')
            np.minimum.at(overview, (row, col), z)
            keep = (np.asarray(batch.classification) == 2) & (np.asarray(batch.withheld) == 0)
            cells = row[keep], col[keep]
            np.add.at(counts, cells, 1)
            np.add.at(sums, cells, z[keep])
        if received != header.point_count:
            raise ValueError('The point cloud download is incomplete. Get a fresh copy from the provider.')
    ground = int(counts.sum())
    if not ground:
        reason = 'View only. This cloud has no classified ground (class 2). Showing lowest returns.'
        grid = overview
        grid[~np.isfinite(grid)] = np.nan
    else:
        grid, measured, estimated = cloud_heights(counts, sums, measured_only)
    detail = dict(filename=path.name, point_count=int(header.point_count), ground_points=ground,
                  width=w, height=h, resolution_m=[step, step], view_only=reason)
    if reason:
        return None, dict(detail, preview_png=shade(grid, (step, step)))
    terrain = ground_grid(grid, low[0], high[1], step, horizontal.to_epsg())
    terrain.height_unit = 9001 if conversion or len(crs.axis_info) > 2 else None
    terrain.vertical_epsg = next((c.to_epsg() for c in crs.sub_crs_list if c.is_vertical), None)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    source = dict(terrain.metadata(), ground_grid_sha256=terrain.sha256,
                  cloud_grid=dict(minimum_m=float(minimum), measured_only=measured_only,
                                  measured_cells=measured, estimated_cells=estimated),
                  sampling='Mean of class 2 returns excluding withheld points. ' +
                           ('Cells without ground returns left empty.' if measured_only else
                            'Interpolate isolated cells with 3+ measured cardinal neighbours.'),
                  **detail)
    source['sha256'] = digest
    return terrain, source


def read(paths):
    if not isinstance(paths, list) or not 1 <= len(paths) <= 32:
        raise ValueError('Choose one point cloud or up to 32 neighbouring GeoTIFF tiles.')
    paths = [Path(p).resolve(strict=True) for p in paths]
    if len(paths) == 1 and paths[0].suffix.lower() in ('.las', '.laz'):
        return cloud(paths[0])
    if any(p.suffix.lower() in ('.las', '.laz') for p in paths):
        raise ValueError('Select one point cloud or neighbouring GeoTIFFs from a single survey.')
    return mosaic(paths)


def shade(grid, spacing, tint=None):
    """Hillshade plus elevation tint. Transparent holes remain visible on the map."""
    h, w = grid.shape
    stride = max(1, math.ceil(max(h, w)/3072))
    z = grid[::stride, ::stride]
    ok = np.isfinite(z)
    lo, hi = tint if tint is not None else (np.percentile(z[ok], [2, 98]) if ok.any() else (0, 1))
    relief = np.clip((np.nan_to_num(z, nan=lo)-float(lo))/max(.01, float(hi-lo)), 0, 1)
    dy, dx = [np.nan_to_num(np.gradient(z, max(.01, scale*stride), axis=i))
              if z.shape[i] > 1 else 0 for i, scale in enumerate(reversed(spacing))]
    brightness = np.clip(.78+.42*np.tanh((dx+dy)*2.4), .35, 1.18)
    # Avoid materialising several full-size, floating-point colour images.
    del dx, dy
    rgba = np.empty((*z.shape, 4), dtype='u1')
    for channel, (base, tint) in enumerate(((104, 114), (143, 78), (129, 52))):
        rgba[..., channel] = np.clip((base+tint*relief)*brightness, 0, 255)
    rgba[..., 3] = ok.astype('u1')*255
    out = io.BytesIO()
    Image.fromarray(rgba).save(out, format='PNG', compress_level=2)
    return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode('ascii')


def read_gpx(path):
    # The same bounded snapshot can be checked on two grids without opening
    # another file or silently picking up a changed recording.
    path = Path(path)
    if path.suffix.lower() != '.gpx':
        raise ValueError('Choose a GPX track or route.')
    with path.open('rb') as stream:
        data = stream.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError('Choose a GPX under 8 MB. Export a shorter track if the file is larger.')
    return data


def _segments(terrain, path):
    from pyproj import Transformer
    data = path if isinstance(path, bytes) else read_gpx(path)
    if terrain.epsg in (0, 32767):
        raise ValueError('This survey has no known projection. Open georeferenced ground or trace by hand.')
    try:
        xml = ElementTree.fromstring(data)
    except (ElementTree.ParseError, LookupError) as error:
        raise ValueError('The GPX is not readable XML. Export the original track again in GPX format.') from error
    segments = xml.findall('.//{*}trkseg') + xml.findall('.//{*}rte')
    if not segments:
        raise ValueError('No track segments or routes found. Export a track or route instead of individual waypoints.')
    return segments, Transformer.from_crs(4326, terrain.epsg, always_xy=True)


def _coordinates(segment, swap=False):
    for point in segment:
        if point.tag.split('}')[-1] not in ('trkpt', 'rtept'):
            continue
        try:
            lon, lat = float(point.attrib['lon']), float(point.attrib['lat'])
            if swap:
                lon, lat = lat, lon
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
    result = _candidates(terrain, segments, transform)
    counts = result['counts']
    if counts['invalid'] + counts['outside'] == result['total']:
        other = _candidates(terrain, segments, transform, swap=True)
        bad = sum(other['counts'][key] for key in ('invalid', 'outside', 'missing'))
        if bad <= .2*other['total'] and any(c['length'] >= 80 for c in other['choices']):
            # Never override a single in-bounds fix. An alternative always
            # requires an explicit preview, even for a single clean recording.
            other.update(swapped=True, clean=False, matched=other['total']-bad)
            return other
    return result


def _thin(xy):
    # Check the actual natural cubic at every original fix, including those
    # removed. A noisy recording falls back to separate chunks if this fails.
    from scipy.interpolate import CubicSpline
    stations = np.r_[0., np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    for count in sorted({min(10000, math.ceil(stations[-1]/2)+1), 10000}):
        keep = np.linspace(0, len(xy)-1, count, dtype=int)
        spans = np.linalg.norm(np.diff(xy[keep], axis=0), axis=1)
        if np.min(spans) < .05:
            continue
        knots = np.r_[0., np.cumsum(spans)]
        if knots[-1] < 40:
            continue
        t = np.interp(stations, stations[keep], knots)
        curve = CubicSpline(knots, xy[keep], axis=0, bc_type='natural')(t)
        error = np.linalg.norm(curve-xy, axis=1).max()
        if error <= .25:
            return keep, float(knots[-1]), math.ceil(float(error)*1000)/1000
    return None


def _candidates(terrain, segments, transform, swap=False):
    counts = dict(segments=len(segments), duplicates=0, invalid=0, outside=0, missing=0, short=0, split=0)
    nearest = math.inf
    direction = ''
    choices = []
    total = 0
    missing_fix = None
    for index, segment in enumerate(segments, 1):
        points = list(_coordinates(segment, swap))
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
        if not inside.any():
            outside = pixels[np.isfinite(pixels).all(axis=1)]
            if len(outside):
                delta = (outside - np.clip(outside, 0, [terrain.width-1, terrain.height-1])) * terrain.scale
                distances = np.hypot(*delta.T)
                k = int(distances.argmin())
                if distances[k] < nearest:
                    nearest = distances[k]
                    dx, dy = delta[k]
                    direction = ('south' if dy > 0 else 'north') if abs(dy) > abs(dx) else ('east' if dx > 0 else 'west')
        covered = inside.copy()
        covered[inside] = np.isfinite(probe(terrain, xy[inside]))
        if missing_fix is None and np.any(inside & ~covered):
            i = int(np.argmax(inside & ~covered))
            missing_fix = dict(segment=index, point=i+1, pixel=pixels[i].tolist())
        first_choice = len(choices)
        run, length = [], 0.

        def finish():
            if not run:
                return
            if length < 40:
                counts['short'] += 1
                return
            if len(run) > 10000:
                result = _thin(xy[run])
                if result:
                    keep, distance, error = result
                    choices.append(dict(segment=index, first=run[0]+1, last=run[-1]+1,
                                        length=round(distance, 1), points=pixels[run][keep].tolist(),
                                        simplified=dict(original=len(run), kept=len(keep), error_m=error)))
                    return
            for start in range(0, len(run)-1, 9999):
                part = run[start:start+10000]
                if start:
                    counts['split'] += 1
                distance = np.linalg.norm(np.diff(xy[part], axis=0), axis=1).sum()
                if distance < 40:
                    counts['short'] += 1
                    continue
                choices.append(dict(segment=index, first=part[0]+1, last=part[-1]+1,
                                    length=round(float(distance), 1), points=pixels[part].tolist()))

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
                    if length+gap > 29000:
                        finish()
                        counts['split'] += 1
                        run, length = [run[-1]], 0.
                    length += gap
            run.append(i)
        finish()
        # A break at a GPS fix splits the recording before checking the
        # shoulders. Keep its position distinct from a length/point limit.
        for choice in choices[first_choice:]:
            left, right = choice['first']-2, choice['last']
            choice['after_gap'] = left >= 0 and not covered[left]
            choice['before_gap'] = right < len(covered) and not covered[right]
    if not total:
        raise ValueError('The segments have no track or route points. Export a recorded GPX track.')
    choices.sort(key=lambda item: -item['length'])
    clean = len(choices) == 1 and len(segments) == 1 and len(choices[0]['points']) == total
    result = dict(counts=counts, total=total, clean=clean, available=len(choices), choices=choices[:20])
    if missing_fix:
        result['missing_fix'] = missing_fix
    if counts['outside']+counts['invalid'] == total and nearest < 100000:
        result['nearest'] = dict(metres=round(nearest), direction=direction)
    return result


def probe(terrain, xy):
    pixels = terrain.pixels(xy)
    return map_coordinates(terrain.values, np.moveaxis(pixels[..., ::-1], -1, 0),
                           order=1, mode='constant', cval=np.nan)
