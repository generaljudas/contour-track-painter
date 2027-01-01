"""Read local elevation windows with Pillow's TIFF directory reader and codecs.

Keep the source closed between requests. The reduced image is for navigation
only. A road always uses native samples from the first image directory.
"""
import io
import math
import warnings

import numpy as np
from PIL import Image, TiffImagePlugin

from lidar_import import TerrainRaster


class _Directories:
    """Bound the total metadata read, independently of the raster dimensions."""
    def __init__(self, file):
        self.file = file
        self.remaining = 32 << 20
        self.seek = file.seek
        self.tell = file.tell

    def read(self, count):
        if not 0 <= count <= self.remaining:
            raise ValueError('This TIFF directory is too large. Export smaller tiled ground files.')
        self.remaining -= count
        return self.file.read(count)


def _directories(file):
    reader = _Directories(file)
    head = reader.read(8)
    if head[:4] == b'II+\0':
        head += reader.read(8)
    elif head[:4] not in (b'II*\0', b'MM\0*'):
        raise ValueError('Choose a GeoTIFF with a readable image directory.')
    directory = TiffImagePlugin.ImageFileDirectory_v2(head)
    seen = set()
    while directory.next:
        if directory.next in seen or len(seen) >= 32:
            raise ValueError('Check the TIFF image directories and overviews.')
        seen.add(directory.next)
        reader.seek(directory.next)
        with warnings.catch_warnings():
            warnings.simplefilter('error', UserWarning)
            try:
                directory.load(reader)
                yield head[:2], dict(directory)
            except UserWarning as error:
                raise ValueError('The TIFF directory is incomplete. Check the download.') from error


class _Level:
    def __init__(self, prefix, tags, size):
        self.prefix, self.tags = prefix, tags
        self.w, self.h = tags[256], tags[257]
        tiled = 324 in tags
        self.dx = tags[322] if tiled else self.w
        self.dy = tags[323] if tiled else min(self.h, tags.get(278, self.h))
        self.offsets = np.atleast_1d(tags[324 if tiled else 273])
        self.sizes = np.atleast_1d(tags[325 if tiled else 279])
        bits, fmt = tags.get(258), tags.get(339, (1,))
        if (tags.get(277, 1) != 1 or tags.get(262) != 1 or tags.get(274, 1) != 1
                or (bits, fmt) not in (((32,), (3,)), ((32,), (2,)), ((16,), (1,)), ((16,), (2,)))
                or tags.get(259, 1) not in (1, 5, 8, 32946, 32773)
                or tags.get(317, 1) not in (1, 2, 3)):
            raise ValueError('Export one north-up elevation band with lossless TIFF compression.')
        self.tiled = tiled
        if min(self.w, self.h, self.dx, self.dy) < 1 or max(self.w, self.h, self.dx, self.dy) > 2**31-1:
            raise ValueError('Check the dimensions of the terrain grid.')
        self.nx = math.ceil(self.w / self.dx)
        count = self.nx * math.ceil(self.h / self.dy)
        if (self.offsets.shape != (count,) or self.sizes.shape != (count,)
                or any(int(o) < 0 or int(s) < 0 or int(o)+int(s) > size
                       or bool(o) != bool(s) for o, s in zip(self.offsets, self.sizes))):
            raise ValueError('Some TIFF blocks are missing or incomplete. Check the download.')
        self.dtype = None
        if tags.get(259, 1) == 1 and tags.get(317, 1) == 1:
            self.dtype = np.dtype(('<' if prefix == b'II' else '>') + ('', 'u', 'i', 'f')[fmt[0]] + str(bits[0] // 8))
        elif self.dx*self.dy > 4_194_304 or self.sizes.max() > 32 << 20:
            raise ValueError('This TIFF uses very large compressed blocks. Export a tiled GeoTIFF.')

    def decode(self, file, offset, length, height):
        # A compressed tile or strip is independently decodable. Wrap just that
        # block as a single-strip TIFF so libtiff handles predictors and endian
        # conversion without decoding or allocating the entire original image.
        tags = TiffImagePlugin.ImageFileDirectory_v2(prefix=self.prefix)
        for key in (258, 259, 262, 277, 317, 339):
            if key in self.tags:
                tags[key] = self.tags[key]
        tags[256], tags[257], tags[273], tags[278], tags[279] = self.dx, height, (0,), height, (length,)
        stream = io.BytesIO()
        tags.save(stream)
        file.seek(offset)
        raw = file.read(length)
        if len(raw) != length:
            raise ValueError('This elevation tile is incomplete. Check the download.')
        stream.write(raw)
        stream.seek(0)
        with Image.open(stream) as image:
            return np.asarray(image, dtype='f4')

    def samples(self, path, cols, rows):
        result = np.full((len(rows), len(cols)), np.nan, 'f4')

        def pieces(indices, step):
            sectors, starts = np.unique(indices // step, return_index=True)
            for key, a, b in zip(sectors, starts, [*starts[1:], len(indices)]):
                yield int(key), slice(a, b), indices[a:b] - key * step

        xs = list(pieces(cols, self.dx))
        with path.open('rb') as file:
            for j, ys, y in pieces(rows, self.dy):
                height = self.dy if self.tiled else min(self.dy, self.h - j*self.dy)
                for i, dest, x in xs:
                    k = j * self.nx + i
                    offset, length = int(self.offsets[k]), int(self.sizes[k])
                    if not length:
                        continue  # A sparse tile has no measured elevations.
                    if self.dtype:
                        if length != self.dx*height*self.dtype.itemsize:
                            raise ValueError('Check the size of the uncompressed TIFF blocks.')
                        block = np.memmap(file, self.dtype, 'r', offset, (height, self.dx))
                    else:
                        block = self.decode(file, offset, length, height)
                    result[ys, dest] = block[np.ix_(y, x)]
                    del block
        return result


class RasterTile(TerrainRaster):
    def __init__(self, path):
        self.path = path
        self.levels = []
        size = path.stat().st_size
        with path.open('rb') as file:
            for prefix, tags in _directories(file):
                if tags.get(254, 0) & 4 or 330 in tags:
                    raise ValueError('Export ground with missing cells marked in the elevation band and no separate masks.')
                if not self.levels:
                    self.read_grid(tags)
                    self.width, self.height = tags[256], tags[257]
                elif not tags.get(254, 0) & 1:
                    continue
                level = _Level(prefix, tags, size)
                if abs(level.w - self.width * level.h / self.height) <= 2:
                    self.levels.append(level)
        if not self.levels or min(self.width, self.height) < 2:
            raise ValueError('Choose a ground elevation TIFF with a usable extent.')

    def read(self, x, y, preview=False, spacing=None):
        level = self.levels[0]
        if preview:
            # A small crop of a big tile still needs its full-resolution
            # directory when the user zooms in to see an individual road.
            w, h = (np.array([self.width, self.height])/spacing if spacing is not None
                    else (len(x), len(y)))
            level = min((m for m in self.levels if m.w >= w and m.h >= h),
                        key=lambda m: m.w, default=level)
            x = ((x+.5)*level.w/self.width).astype(int)
            y = ((y+.5)*level.h/self.height).astype(int)
        values = level.samples(self.path, x, y)
        self.clean(values)
        return values
