"""A transient overview and bounded, native-resolution work areas.

Pixel coordinates on the overview refer to the original grid, even when its
thumbnail is tiny. A point cloud uses a virtual 1 m grid on the same convention
as survey_source.cloud. No thumbnail pixels enter road fitting.
"""
from pathlib import Path

import laspy
import numpy as np

from scipy.ndimage import uniform_filter

from lidar_import import MAX_PIXELS
from survey_blocks import RasterTile
from survey_ground import CloudGrid, READ_ERRORS, _stamp, inspect_native
from survey_source import cloud_header, cloud_heights, ground_grid, read, shade

AREA_CELLS = 16_000_000
OVERVIEW_SIDE = 1900
CHUNK = 250_000
MAP_POINT_BUDGET = 5_000_000
EMPTY = 'There’s no usable ground in this box. Move it onto the shaded terrain.'


class NoGround(ValueError):
    pass


class _Cloud:
    def __init__(self, path):
        self.path = path
        self.blocks = []
        with laspy.open(path) as reader:
            h = reader.header
            crs, horizontal, reason = cloud_header(path, h)
            if reason:
                raise ValueError(reason)
            self.epsg = horizontal.to_epsg()
            self.height_unit = 9001 if len(crs.axis_info) > 2 else None
            self.vertical_epsg = next((c.to_epsg() for c in crs.sub_crs_list if c.is_vertical), None)
            self.count = int(h.point_count)
            self.low, self.high = h.mins[:2], h.maxs[:2]
            if (not self.count or not np.isfinite([self.low, self.high]).all()
                    or (self.high <= self.low).any()):
                raise ValueError('The point cloud has no usable horizontal extent.')

    @staticmethod
    def ground(batch):
        use = (np.asarray(batch.classification) == 2) & (np.asarray(batch.withheld) == 0)
        return tuple(np.asarray(a)[use] for a in (batch.x, batch.y, batch.z))

    def index(self, origin, shape, counts, sums):
        """Read once. Retain only a bounding box and file range per chunk."""
        received = 0
        ratio = np.asarray(counts.shape[::-1]) / shape
        with laspy.open(self.path) as reader:
            for batch in reader.chunk_iterator(CHUNK):
                x, y, z = self.ground(batch)
                if len(z):
                    low = np.array([x.min(), y.min()])
                    high = np.array([x.max(), y.max()])
                    if (np.any(low < self.low) or np.any(high > self.high)
                            or not np.isfinite([low, high]).all() or not np.isfinite(z).all()):
                        raise ValueError('Point coordinates disagree with the LAS header. Check the survey bounds.')
                    self.blocks.append((received, len(batch), low, high))
                    cells = ((origin[1]-y)*ratio[1]).astype(int), ((x-origin[0])*ratio[0]).astype(int)
                    np.add.at(counts, cells, 1)
                    np.add.at(sums, cells, z)
                received += len(batch)
                yield len(batch)
        if received != self.count:
            raise ValueError('The point cloud download is incomplete. Get a fresh copy from the provider.')

    def intersecting(self, left, top, right, bottom):
        for start, count, low, high in self.blocks:
            if high[0] >= left and high[1] > bottom and low[0] < right and low[1] <= top:
                yield start, count

    def add(self, left, top, right, bottom, step, counts, sums):
        with laspy.open(self.path) as reader:
            for start, count in self.intersecting(left, top, right, bottom):
                if reader.points_read != start:
                    reader.seek(start)
                batch = reader.read_points(count)
                if len(batch) != count:
                    raise ValueError('The point cloud changed. Open the survey again.')
                x, y, z = self.ground(batch)
                use = (x >= left) & (x < right) & (y <= top) & (y > bottom)
                cells = ((top-y[use])/step).astype(int), ((x[use]-left)/step).astype(int)
                np.add.at(counts, cells, 1)
                np.add.at(sums, cells, z[use])


class _CloudArea:
    """The wizard can re-bin a chosen area from the same classified returns."""
    def __init__(self, survey, bounds):
        self.survey, self.bounds = survey, bounds

    def verify(self):
        self.survey.verify()

    def prepare(self, previous, spacing, measured_only):
        if type(measured_only) is not bool or type(spacing) not in (int, float) or spacing not in (1, 2, 3, 4):
            raise ValueError('Choose a grid spacing of 1, 2, 3 or 4 metres and a measured-cell setting.')
        if spacing == previous['resolution_m'][0] and measured_only == previous['cloud_grid']['measured_only']:
            raise ValueError('That grid is already in use.')
        conversion = previous.get('conversion')
        return self.survey.read_area(self.bounds, int(spacing), measured_only, conversion)


class SurveyBrowser:
    def __init__(self, paths):
        self.paths = paths
        self.stamps = [_stamp(p) for p in paths]
        self.cloud = paths[0].suffix.lower() in ('.las', '.laz')
        self.tiles = [(_Cloud if self.cloud else RasterTile)(p) for p in paths]
        first = self.tiles[0]
        self.epsg = first.epsg
        if self.epsg in (0, 32767) or any(t.epsg != self.epsg for t in self.tiles):
            raise ValueError('Browse tiles from one survey in the same projected metre coordinate system.')
        vertical = {t.vertical_epsg for t in self.tiles if t.vertical_epsg}
        if len(vertical) > 1:
            raise ValueError('These tiles use different vertical references. Request one height datum for all tiles.')
        self.vertical = next(iter(vertical), None)
        self.unit = 9001 if all(t.height_unit == 9001 for t in self.tiles) else None
        if self.cloud:
            lo = np.min([t.low for t in self.tiles], axis=0)
            hi = np.max([t.high for t in self.tiles], axis=0)
            self.origin = np.array([lo[0], hi[1]])
            self.scale = np.ones(2)
            self.size = np.floor(hi-lo)+1
            for i, t in enumerate(self.tiles):
                for other in self.tiles[:i]:
                    overlap = np.minimum(t.high, other.high)-np.maximum(t.low, other.low)
                    if np.all(overlap > 2):
                        raise ValueError('Choose adjacent classified tiles without overlapping scans.')
            self.count = sum(t.count for t in self.tiles)
        else:
            offsets = []
            for t in self.tiles:
                pos = first.pixels(t.world([0, 0]))
                if not np.array_equal(first.scale, t.scale) or not np.allclose(pos, pos.round(), rtol=0, atol=.0001):
                    raise ValueError('Choose tiles from the same survey with aligned grids, projection and spacing.')
                offsets.append(pos.round())
            starts = np.array(offsets)
            low = starts.min(axis=0)
            self.origin = first.world(low-.5)
            self.scale = first.scale
            self.size = (starts+[[t.width, t.height] for t in self.tiles]).max(axis=0)-low
            for pos, t in zip(starts-low, self.tiles):
                t.start = pos
        if (not np.isfinite(self.size).all() or min(self.size) < 2 or max(self.size) > 2**31-1
                or not np.isfinite(self.origin).all()):
            raise ValueError('Check the ground bounds or choose neighbouring tiles.')
        self.size = self.size.astype(int)
        self.name = paths[0].name if len(paths) == 1 else str(len(paths))+' survey tiles'
        self.preview = None
        self.progress = 0
        self.reader = None

    def needed(self):
        w, h = map(int, self.size)
        return ((self.cloud and len(self.tiles) > 1) or w*h > MAX_PIXELS
                or w*h*float(np.prod(self.scale)) > 16_000_000 or self.cloud and max(w, h) > 40_000)

    @property
    def full_grid(self):
        # Keep the original full-survey workflow available for a long GPX or
        # manual route when the native import still fits its existing limits.
        w, h = map(int, self.size)
        if self.cloud:
            return len(self.tiles) == 1 and (w-1)*(h-1) <= 128_000_000 and max(w, h) <= 80_001
        return w*h <= MAX_PIXELS

    def whole(self):
        if not self.full_grid:
            raise ValueError('Open a smaller section of this survey.')
        self.verify()
        terrain, source = read(self.paths)
        self.verify()
        if not terrain:
            raise ValueError(source['view_only'])
        source['area'] = [[0, 0], self.size.tolist()]
        source, plan = inspect_native(self.paths, terrain, source)
        if source.get('view_only'):
            raise ValueError(source['view_only'])
        return terrain, source, plan, CloudGrid.open(self.paths[0]) if self.cloud else None

    def verify(self):
        if [_stamp(path) for path in self.paths] != self.stamps:
            raise ValueError('A survey file changed. Open the survey again.')

    def _raster(self, x, y, preview, spacing=None):
        grid = np.full((len(y), len(x)), np.nan, dtype='f4')
        for tile in self.tiles:
            local_x, local_y = x-int(tile.start[0]), y-int(tile.start[1])
            a, b = local_x.searchsorted([0, tile.width])
            c, d = local_y.searchsorted([0, tile.height])
            if a == b or c == d:
                continue
            values = tile.read(local_x[a:b], local_y[c:d], preview, spacing)
            target = grid[c:d, a:b]
            if not preview and np.any(np.abs(target-values) > .01):
                raise ValueError('Overlapping tiles disagree on elevation. Select one survey.')
            np.copyto(target, values, where=np.isfinite(values))
        return grid

    def _overview(self):
        w, h = np.maximum(2, np.rint(self.size * min(1., OVERVIEW_SIDE / max(self.size))).astype(int))
        ratio = self.size / [w, h]
        if self.cloud:
            counts = np.zeros((h, w), 'u8')
            sums = np.zeros((h, w), 'f8')
            for tile in self.tiles:
                for n in tile.index(self.origin, self.size, counts, sums):
                    self.progress += n
                    yield
            if not counts.any():
                raise ValueError('No usable class 2 ground points. Ask the provider for classified ground or a bare-earth DEM.')
            values = np.divide(sums, counts, out=np.full((h, w), np.nan, 'f4'), where=counts > 0)
            del sums, counts
        else:
            x, y = [((np.arange(n)+.5)*factor).astype(int) for n, factor in zip((w, h), ratio)]
            values = self._raster(x, y, True, ratio)
        self.verify()
        if not np.isfinite(values).any():
            raise NoGround('No measured ground is visible. Try a smaller group of neighbouring tiles.')
        # A rectangular tile can be mostly empty at its centre. Start on
        # nearby measured ground, leaving the full extent visible for context.
        stride = max(1, max(w, h)//160)
        finite = np.isfinite(values[::stride, ::stride])
        spacing = self.scale*ratio*stride
        span = np.minimum(finite.shape, np.maximum(1, np.round(2100/spacing[::-1]))).astype(int)
        support = uniform_filter(finite.astype(float), size=span, mode='constant')
        y, x = np.indices(finite.shape)
        distance = np.hypot(x-(finite.shape[1]-1)/2, y-(finite.shape[0]-1)/2)
        j, i = np.unravel_index(np.argmax(support - distance/max(w, h)), finite.shape)
        self.focus = np.minimum(self.size-1, ([i*stride+.5, j*stride+.5]*ratio)-.5).tolist()
        self.tint = np.percentile(values[np.isfinite(values)], [2, 98])
        self.preview = shade(values, self.scale*ratio, self.tint)

    def overview(self):
        self.verify()
        if self.preview is None:
            if self.reader is None:
                self.reader = self._overview()
            for _ in range(6):
                if next(self.reader, False) is False:
                    break
            if self.preview is None:
                return dict(progress=dict(points=self.progress, total=self.count))
        source = dict(overview=True, filename=self.name, width=int(self.size[0]), height=int(self.size[1]),
                      resolution_m=self.scale.tolist(), crs_epsg=self.epsg, cloud=self.cloud,
                      area_limit=AREA_CELLS, tile_count=len(self.tiles), focus=self.focus, full_grid=self.full_grid)
        return dict(source=source, preview=self.preview)

    def close(self):
        if self.reader is not None:
            self.reader.close()

    def window(self, bounds, *, map_only=False):
        if self.preview is None:
            raise ValueError('Finish opening the survey before choosing a section.')
        box = np.asarray(bounds)
        if (box.shape != (2, 2) or box.dtype.kind not in 'iu' or np.any(box < 0)
                or np.any(box > self.size) or np.any(box[1] <= box[0])):
            raise ValueError('Choose a box inside the survey.')
        w, h = (int(q) for q in box[1]-box[0])
        if min(w, h) < 2 or (not map_only and w*h > AREA_CELLS):
            raise ValueError('Choose a smaller area. This box can hold up to 16 million ground cells.')
        return box.astype(int)

    def map_detail(self, bounds):
        '''Sharper hillshade for navigation. Never changes the selected terrain.'''
        self.verify()
        box = self.window(bounds, map_only=True)
        (x, y), (x1, y1) = box
        size = box[1]-box[0]
        if self.cloud:
            # A scattered LAZ can require reading nearly every point for
            # even a tiny view. Reserve long reads for explicit user actions.
            left, top = self.origin + [x, -y]
            region = left, top, left+size[0], top-size[1]
            if (max(size) > OVERVIEW_SIDE or
                    sum(n for t in self.tiles for _, n in t.intersecting(*region)) > MAP_POINT_BUDGET):
                return dict(deferred=True)
            counts = np.zeros(size[::-1], 'u4')
            sums = np.zeros_like(counts, 'f8')
            for tile in self.tiles:
                tile.add(*region, 1, counts, sums)
            values, _, _ = cloud_heights(counts, sums, False)
            spacing = self.scale
        else:
            shape = np.maximum(2, np.rint(size*min(1., OVERVIEW_SIDE/max(size))).astype(int))
            ratio = size / shape
            cols, rows = [((np.arange(n)+.5)*f).astype(int) for n, f in zip(shape, ratio)]
            values = self._raster(x+cols, y+rows, True, ratio)
            spacing = self.scale*ratio
        self.verify()
        return dict(preview=shade(values, spacing, self.tint))

    def read_area(self, bounds, step=1, measured_only=False, conversion=None):
        self.verify()
        box = self.window(bounds)
        (x, y), (end_x, end_y) = box
        left, top = self.origin + [1, -1]*self.scale*box[0]
        detail = {}
        if self.cloud:
            w, h = np.ceil((box[1]-box[0]) / step).astype(int)
            counts, sums = np.zeros((h, w), 'u4'), np.zeros((h, w), 'f8')
            for tile in self.tiles:
                tile.add(left, top, left+end_x-x, top-end_y+y, step, counts, sums)
            if not counts.any():
                raise NoGround(EMPTY)
            grid, measured, estimated = cloud_heights(counts, sums, measured_only)
            detail.update(point_count=self.count, ground_points=int(counts.sum()),
                          cloud_grid=dict(minimum_m=1., measured_only=measured_only,
                                          measured_cells=measured, estimated_cells=estimated),
                          sampling='Mean of non-withheld class 2 returns inside the selected area. ' +
                          ('Unmeasured cells left empty.' if measured_only else 'Isolated gaps use 3+ measured neighbours.'))
        else:
            grid = self._raster(np.arange(x, end_x), np.arange(y, end_y), False)
            if not np.isfinite(grid).any():
                raise NoGround(EMPTY)
        self.verify()
        if conversion:
            grid *= conversion['metres_per_unit']
            detail['conversion'] = conversion
        dx, dy = step*self.scale
        terrain = ground_grid(grid, left, top, dx, self.epsg, dy)
        terrain.height_unit = 9001 if conversion else self.unit
        terrain.vertical_epsg = self.vertical
        source = dict(terrain.metadata(), filename=self.name, area=box.tolist(),
                      inputs=[path.name for path in self.paths],
                      ground_grid_sha256=terrain.sha256, hash_scope='selected ground grid', **detail)
        source, plan = inspect_native(self.paths, terrain, source)
        if source.get('view_only'):
            raise ValueError(source['view_only'])
        return terrain, source, plan

    def area_cloud(self, bounds):
        return _CloudArea(self, bounds) if self.cloud else None


def open_browser(paths, mode):
    """Desktop opts into discovery. Existing strict imports stay unchanged."""
    if mode not in ('auto', True) or not isinstance(paths, list) or not 1 <= len(paths) <= 32:
        return None
    paths = [Path(p).resolve(strict=True) for p in paths]
    extensions = {p.suffix.lower() for p in paths}
    if not (extensions <= {'.las', '.laz'} or extensions <= {'.tif', '.tiff'}):
        return None
    try:
        browser = SurveyBrowser(paths)
    except (*READ_ERRORS, KeyError):
        # Let the existing diagnostics offer reprojection or unit conversion.
        if mode == 'auto' and (len(paths) == 1 or '.las' not in extensions and '.laz' not in extensions):
            return None
        raise
    return browser if mode is True or browser.needed() else None
