"""Required, local LiDAR-derived DTM import for the first Contour alpha.

The alpha accepts one north-up, projected-metre, single-band GeoTIFF. A file
format cannot establish how its elevations were acquired; the UI must obtain
the explicit LiDAR/bare-earth declaration passed to prepare().
"""
import base64
import hashlib
import io
import math
from pathlib import Path

import numpy as np
from PIL import Image


MAX_PIXELS = 64_000_000
MAX_ROUTE_SAMPLES = 20000
TEST_LENGTH_M = 18.288


def _geokeys(tags):
    values = tuple(tags.get(34735, ()))
    # Some GeoTIFF writers pad their directory with zero words.
    end = 4 + 4 * values[3] if len(values) >= 4 else 0
    if len(values) < 4 or len(values) < end or any(values[end:]):
        raise ValueError('The GeoTIFF needs valid projection metadata.')
    return {values[i]: values[i+3] for i in range(4, end, 4)
            if values[i+1] == 0 and values[i+2] == 1}


class TerrainRaster:
    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)
        if self.path.suffix.lower() not in ('.tif', '.tiff'):
            raise ValueError('This alpha accepts a LiDAR bare-earth GeoTIFF (.tif), not raw LAS/LAZ or drawing files.')
        with Image.open(self.path) as image:
            if image.format != 'TIFF' or len(image.getbands()) != 1:
                raise ValueError('Select a single-band LiDAR ground-elevation GeoTIFF, not a colour image.')
            self.width, self.height = image.size
            if min(image.size) < 2 or self.width * self.height > MAX_PIXELS:
                raise ValueError('Select a smaller terrain crop of at most 64 million elevation samples for this alpha.')
            tags = dict(image.tag_v2)
            from survey_ground import check_band
            check_band(image)
            self.read_grid(tags)
            if not np.issubdtype(np.asarray(image).dtype, np.number):
                raise ValueError('The GeoTIFF must contain numeric elevations.')
            self.values = np.asarray(image, dtype=np.float32).copy()
            self.clean(self.values)
        if not np.isfinite(self.values).any():
            raise ValueError('The elevation file contains no usable ground samples.')
        with self.path.open('rb') as source:
            self.sha256 = hashlib.file_digest(source, 'sha256').hexdigest()

    def read_grid(self, tags):
        """Use identical georeferencing rules for a full raster and a window."""
        keys = _geokeys(tags)
        if keys.get(1024) != 1 or 34264 in tags:
            raise ValueError('Select a north-up projected GeoTIFF; geographic longitude/latitude and rotated grids are not supported yet.')
        self.epsg = int(keys.get(3072, 0))
        known_metre_crs = (32601 <= self.epsg <= 32660 or 32701 <= self.epsg <= 32760
                           or 26901 <= self.epsg <= 26923 or 6340 <= self.epsg <= 6348
                           or self.epsg in (27700, 2154, 2193, 3067))
        if keys.get(3076) != 9001 and not (3076 not in keys and known_metre_crs):
            raise ValueError('The GeoTIFF horizontal coordinate units must be metres.')
        from survey_ground import band_settings
        z_unit, band_scale, band_offset = band_settings(tags, keys)
        self.height_unit = z_unit
        self.vertical_epsg = keys.get(4096) if keys.get(4096) not in (None, 0, 32767) else None
        if z_unit not in (None, 9001) or band_scale != 1 or band_offset:
            raise ValueError('Convert the elevation band to heights in metres before importing.')
        if not known_metre_crs and self.epsg not in (0, 32767):
            from survey_ground import _epsg, _unit
            actual = _epsg(self.epsg)
            if not actual.is_projected or any(_unit(a) != 9001 for a in actual.axis_info[:2]):
                raise ValueError('The map unit disagrees with the projection. Check the horizontal units.')
        scale = tags.get(33550, ())
        tie = tags.get(33922, ())
        if len(scale) != 3 or len(tie) != 6 or not all(math.isfinite(v) for v in (*scale, *tie)):
            raise ValueError('The GeoTIFF needs one finite pixel scale and tie point.')
        self.scale = np.asarray(scale[:2], float)
        if not np.all((self.scale > 0) & (self.scale <= 10)):
            raise ValueError('Use a ground-elevation grid with a resolution of 10 metres or better.')
        if keys.get(1025, 1) not in (1, 2) or scale[2] not in (0, 1) or tie[2] or tie[5]:
            raise ValueError('Check the pixel convention and vertical transform before importing this grid.')
        point_pixels = keys.get(1025, 1) == 2
        self.offset = np.array([tie[3] - tie[0]*scale[0], tie[4] + tie[1]*scale[1]], float)
        self.pixel_shift = 0.0 if point_pixels else 0.5
        self.nodata = tags.get(42113)

    def clean(self, values):
        nodata = self.nodata
        if nodata is not None:
            try:
                if isinstance(nodata, bytes):
                    nodata = nodata.decode('ascii')
                missing = float(str(nodata).strip('\x00 '))
            except ValueError as exc:
                raise ValueError('The GeoTIFF has unreadable NoData metadata.') from exc
            values[values == missing] = np.nan
        values[~np.isfinite(values)] = np.nan

    def world(self, pixels):
        pixels = np.asarray(pixels, float)
        return self.offset + (pixels+self.pixel_shift)*self.scale*[1, -1]

    def pixels(self, coordinates):
        return (np.asarray(coordinates)-self.offset)/self.scale*[1, -1]-self.pixel_shift

    def sample(self, coordinates):
        shape = np.asarray(coordinates).shape[:-1]
        pixels = self.pixels(coordinates).reshape(-1, 2)
        if (np.any(pixels < 0) or np.any(pixels[:, 0] > self.width-1)
                or np.any(pixels[:, 1] > self.height-1)):
            raise ValueError('The road and its surrounding paintable corridor must fit inside the LiDAR tile.')
        ij = np.floor(pixels).astype(int)
        ij = np.minimum(ij, [self.width-2, self.height-2])
        x, y = ij.T
        u, v = (pixels-ij).T
        corners = np.stack((self.values[y, x], self.values[y, x+1],
                            self.values[y+1, x], self.values[y+1, x+1]), axis=1)
        if not np.isfinite(corners).all():
            raise ValueError('The selected road or verge crosses missing LiDAR ground data. Choose another route or tile.')
        heights = ((1-u)*(1-v)*corners[:, 0] + u*(1-v)*corners[:, 1]
                   + (1-u)*v*corners[:, 2] + u*v*corners[:, 3])
        return heights.reshape(shape)

    def metadata(self):
        return dict(filename=self.path.name, sha256=self.sha256, width=self.width,
                    height=self.height, resolution_m=self.scale.tolist(), crs_epsg=self.epsg,
                    format='lidar-dtm-geotiff/1', sample_axes='east-north',
                    pixel_coordinates='full raster columns and rows, at pixel centres',
                    requires_lidar_confirmation=True)


def inspect_file(path):
    terrain = TerrainRaster(path)
    step = max(1, math.ceil(max(terrain.width, terrain.height)/768))
    preview = terrain.values[::step, ::step]
    valid = np.isfinite(preview)
    lo, hi = np.percentile(preview[valid], [2, 98]) if valid.any() else (0, 1)
    shade = np.clip((np.nan_to_num(preview, nan=lo)-lo)/max(float(hi-lo), .01), 0, 1)
    rgba = np.zeros((*preview.shape, 4), np.uint8)
    rgba[:, :, :3] = np.stack((105+shade*105, 120+shade*100, 85+shade*95), axis=2)
    rgba[:, :, 3] = valid*255
    image = Image.fromarray(rgba)
    output = io.BytesIO()
    image.save(output, format='PNG')
    return dict(terrain.metadata(), preview_png='data:image/png;base64,'+base64.b64encode(output.getvalue()).decode('ascii'),
                preview_width=image.width, preview_height=image.height)


def prepare(path, route_pixels, stage_id, name, width_m=6, test_length_m=None,
            test_start_m=None, padding_m=40, *, lidar_confirmed=False):
    if not lidar_confirmed:
        raise ValueError('Confirm that this file is LiDAR-derived bare-earth ground data with elevations in metres.')
    terrain = TerrainRaster(path)
    route = np.asarray(route_pixels, float)
    if route.ndim != 2 or route.shape[1] != 2 or not 2 <= len(route) <= 10000 or not np.isfinite(route).all():
        raise ValueError('Mark at least two finite route points on the terrain preview.')
    if not isinstance(width_m, (int, float)) or not math.isfinite(width_m) or not 2 <= width_m <= 12:
        raise ValueError('Choose a road width between 2 and 12 metres.')
    route = terrain.world(route)
    distances = np.r_[0., np.cumsum(np.linalg.norm(np.diff(route, axis=0), axis=1))]
    if np.any(np.diff(distances) < .05):
        raise ValueError('Route points overlap; separate or remove repeated points.')
    start, end = 0., float(distances[-1])
    test_window = None
    if test_length_m is not None:
        if not isinstance(test_length_m, (int, float)) or not math.isfinite(test_length_m) or not 5 <= test_length_m <= 200:
            raise ValueError('Choose a test painting section between 5 and 200 metres.')
        if not isinstance(padding_m, (int, float)) or not math.isfinite(padding_m) or padding_m < 0:
            raise ValueError('Invalid surveyed approach/runout distance.')
        core = float(test_start_m) if test_start_m is not None else float(padding_m)
        start, end = core-padding_m, core+test_length_m+padding_m
        if not 0 <= start < end <= distances[-1]:
            raise ValueError('The selected route needs enough measured LiDAR coverage before and after the short test section.')
        test_window = dict(from_m=float(padding_m), to_m=float(padding_m+test_length_m),
                           length_m=float(test_length_m), source_route_from_m=core,
                           approach_m=float(padding_m), runout_m=float(padding_m))
    if end-start < 10:
        raise ValueError('Select at least 10 metres of surveyed road.')
    if math.ceil((end-start)/2) + 1 + len(route) > MAX_ROUTE_SAMPLES:
        raise ValueError('Select a shorter route for this alpha; the route may contain at most 20,000 surveyed cross-sections.')
    # Subdivide each authored segment, rather than inserting corners into a
    # uniform chain (which can create two near-identical samples). A corner
    # within 5cm of the crop boundary is represented by that boundary sample.
    knots = np.r_[start, distances[(distances > start+.05) & (distances < end-.05)], end]
    stations = np.concatenate([np.linspace(a, b, max(1, int(math.ceil((b-a)/2)))+1)[:-1]
                               for a, b in zip(knots[:-1], knots[1:])] + [np.array([end])])
    xy = np.column_stack([np.interp(stations, distances, route[:, axis]) for axis in (0, 1)])
    tangent = np.gradient(xy, axis=0)
    normal = tangent[:, [1, 0]]*[-1, 1]
    magnitude = np.linalg.norm(normal, axis=1)
    if not np.isfinite(magnitude).all() or np.any(magnitude < .025):
        raise ValueError('The selected route doubles back too sharply. Mark a continuous road without overlapping turns.')
    normal /= magnitude[:, None]
    offsets = np.linspace(-max(16, width_m/2+10), max(16, width_m/2+10), 33)
    measured = terrain.sample(xy[:, None, :] + normal[:, None, :]*offsets[None, :, None])
    heights = terrain.sample(xy)
    origin = xy[0]
    metadata = terrain.metadata()
    metadata.update(source_type='user-confirmed LiDAR-derived bare-earth DTM', horizontal_units='metres',
                    vertical_units='metres', source_origin_xy=origin.tolist(), test_window=test_window)
    sample = dict(id=stage_id, name=str(name).strip() or 'New LiDAR track', surface='gravel',
                  center=np.column_stack((xy-origin, heights)).tolist(), heights=measured.tolist(),
                  offsets=offsets.tolist(), width_m=float(width_m), source=metadata)
    # Configure the same authoring paths as the desktop/server entry points.
    import project
    from lidar_scene import build_scene
    road, _ = build_scene(sample, decorate=False)
    if test_window is not None:
        # Authoring selects the core by projected ground distance; the painter
        # and gameplay use the generated road's three-dimensional chainage.
        horizontal = np.array([test_window['from_m'], test_window['to_m']])
        chainage = np.interp(horizontal, stations-start, road['station'])
        test_window.update(horizontal_from_m=float(horizontal[0]), horizontal_to_m=float(horizontal[1]),
                           from_m=float(chainage[0]), to_m=float(chainage[1]),
                           road_length_m=float(chainage[1]-chainage[0]),
                           approach_station_m=float(chainage[0]),
                           runout_station_m=float(road['station'][-1]-chainage[1]))
    return dict(sample=sample, road=road, source_metadata=metadata, test_window=test_window)
