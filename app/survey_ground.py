"""Read-only survey diagnostics and bounded, session-local ground conversion."""
from dataclasses import dataclass
import hashlib
import math
from struct import error as StructError
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from PIL import Image
from laspy.errors import LaspyException
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from scipy.ndimage import map_coordinates

UNITS = {9001: ('metres', 1.), 9002: ('feet', .3048), 9003: ('US survey feet', 1200 / 3937)}
LIMIT = 8_000_000
READ_ERRORS = (OSError, RuntimeError, ValueError, TypeError, OverflowError, IndexError, EOFError,
               LaspyException, StructError, SyntaxError, Image.DecompressionBombError)
UNKNOWN = 'The horizontal coordinate system is missing or unrecognised. Export with the correct EPSG code from the survey provider. Guessing a zone can put the road in a different place.'


def _epsg(number):
    if not number or number == 32767:
        raise ValueError(UNKNOWN)
    try:
        return CRS.from_epsg(number)
    except ProjError as error:
        raise ValueError(UNKNOWN) from error


def _unit(axis):
    for code, (_, factor) in UNITS.items():
        if math.isclose(axis.unit_conversion_factor, factor, rel_tol=1e-9):
            return code
    raise ValueError('Export the ground in metres. I cannot identify a supported linear unit here.')


def check_band(image):
    if (image.format != 'TIFF' or len(image.getbands()) != 1
            or image.mode not in ('F', 'I', 'I;16', 'I;16B', 'I;16L')):
        raise ValueError('I need a single elevation band. An aerial photo or shaded relief picture does not contain the original ground heights. Download the bare-earth DEM or DTM.')
    # Pillow reads the data band, but does not apply a separate GDAL validity mask.
    if image.n_frames > 1:
        try:
            for index in range(1, image.n_frames):
                image.seek(index)
                if image.tag_v2.get(254, 0) & 4:
                    raise ValueError('This grid has an internal mask. Export it with invalid cells marked as NoData in the elevation band.')
        finally:
            image.seek(0)


def band_settings(tags, keys):
    """Vertical units are independent of the map unit. Refuse conflicting sources."""
    units = set()
    if 4099 in keys:
        units.add(keys[4099])
    if keys.get(4096) not in (None, 0, 32767):
        vertical = _epsg(keys[4096])
        if not vertical.is_vertical or vertical.axis_info[-1].direction != 'up':
            raise ValueError('Use a height grid with positive heights upward. Check the vertical CRS.')
        units.add(_unit(vertical.axis_info[-1]))
    scale, offset = 1., 0.
    metadata = tags.get(42112)
    if metadata:
        if len(metadata) > 100_000:
            raise ValueError('Export a simpler single-band GeoTIFF with labelled height units.')
        try:
            root = ElementTree.fromstring(metadata)
            for item in root.iter('Item'):
                if item.get('sample', '0') != '0':
                    continue
                role = (item.get('role') or item.get('name', '')).lower()
                value = (item.text or '').strip().lower()
                if role == 'scale':
                    scale = float(value)
                elif role == 'offset':
                    offset = float(value)
                elif role in ('unittype', 'unit') and value:
                    labels = {9001: ('m', 'meter', 'metre', 'meters', 'metres'),
                              9002: ('ft', 'foot', 'feet', 'international foot'),
                              9003: ('us survey foot', 'us survey feet', 'us_survey_foot', 'ftus', 'ft_us', 'us-ft')}
                    units.add(next((k for k, names in labels.items() if value in names), 0))
        except (ValueError, ElementTree.ParseError, LookupError) as error:
            raise ValueError('Check the elevation band scale and offset in the original export.') from error
    if not math.isfinite(scale) or scale <= 0 or not math.isfinite(offset):
        raise ValueError('Export a ground raster with a finite positive height scale and a finite offset.')
    if len(units) > 1 or units - UNITS.keys():
        raise ValueError('The file gives conflicting or unknown elevation units. Verify the height band with the provider before converting.')
    return next(iter(units), None), scale, offset


def _affine(tags, keys):
    # Map pixel centres to the original horizontal CRS. A point grid already
    # refers to pixel centres. Area grids use the upper-left pixel edge.
    if keys.get(1025, 1) not in (1, 2):
        raise ValueError('The GeoTIFF pixel convention is unknown. Export a georeferenced north-up grid.')
    if 34264 in tags:
        m = np.asarray(tags[34264], float).reshape(4, 4)
        if (33550 in tags or 33922 in tags or not np.allclose(m[3], [0, 0, 0, 1])
                or np.any(m[:2, 2]) or np.any(m[2, [0, 1, 3]]) or m[2, 2] not in (0, 1)):
            raise ValueError('Export a ground grid with a single 2D affine transform.')
        matrix, origin = m[:2, :2], m[:2, 3]
    else:
        size, tie = tags.get(33550, ()), tags.get(33922, ())
        if len(size) != 3 or len(tie) != 6 or size[2] not in (0, 1) or tie[2] or tie[5]:
            raise ValueError('The GeoTIFF needs a usable pixel scale and map tie point. Export a georeferenced DEM.')
        matrix = np.diag([size[0], -size[1]])
        origin = np.array(tie[3:5]) - matrix @ tie[:2]
    if (not np.isfinite(matrix).all() or not np.isfinite(origin).all()
            or abs(np.linalg.det(matrix)) < 1e-18 or np.linalg.cond(matrix) > 1e4):
        raise ValueError('The map transform is incomplete or singular. Re-export from the original survey.')
    if keys.get(1025, 1) == 1:
        origin = origin + matrix @ [.5, .5]
    return matrix, origin


def _target(crs, centre):
    if crs.is_projected and all(_unit(a) == 9001 for a in crs.axis_info[:2]):
        code = crs.to_epsg()
        if code and code < 32767:
            return code
    if not (crs.is_projected or crs.is_geographic):
        raise ValueError(UNKNOWN)
    lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform(*centre, errcheck=True)
    if not (-180 <= lon <= 180 and -80 <= lat <= 84):
        raise ValueError('This area is outside the UTM range. Export a local projected grid in metres.')
    zone = min(60, int((lon + 180) // 6) + 1)
    return (32600 if lat >= 0 else 32700) + zone


@dataclass
class Conversion:
    path: Path
    kind: str
    crs: CRS
    target: int
    height_unit: int | None
    low: np.ndarray
    high: np.ndarray
    stamp: tuple
    matrix: np.ndarray | None = None
    origin: np.ndarray | None = None
    scale: float = 1.
    offset: float = 0.
    spacing: float = 1.
    nodata: float | None = None
    fill: float | None = None

    def describe(self):
        source = self.crs.to_epsg()
        if self.crs.is_geographic:
            problem = 'This ground uses longitude and latitude in degrees.'
        elif source != self.target:
            problem = 'This map needs a local metre grid.'
        elif self.matrix is not None and (self.matrix[0, 1] or self.matrix[1, 0]):
            problem = 'The grid is rotated relative to north.'
        else:
            problem = 'The elevation band needs conversion to a standard metre grid.'
        unit = UNITS[self.height_unit][0] if self.height_unit else None
        summary = f'{problem} I can prepare a north-up copy in EPSG:{self.target} in this session.'
        if unit:
            summary += f' Heights are labelled in {unit}.'
        else:
            summary += ' What units are the heights in? Check the source notes. Map units alone do not tell us.'
        if self.fill is not None:
            summary += f' Check whether {self.fill:.7g} is missing ground. Only use this preview if the provider confirms it.'
        return dict(summary=summary, convertible=True, units=unit, target=self.target,
                    input_epsg=source, kind=self.kind, masked_value=self.fill)

    def verify(self):
        if self.stamp != _stamp(self.path):
            raise ValueError('The source changed. Choose the ground file again.')

    def prepare(self, unit):
        from survey_source import cloud
        self.verify()
        if unit is not None and (type(unit) is not int or unit not in UNITS):
            raise ValueError('Choose metres, international feet or US survey feet for the heights.')
        if unit and self.height_unit and self.height_unit != unit:
            raise ValueError('That contradicts the height metadata. Check the source before continuing.')
        unit = self.height_unit or unit
        if not unit:
            raise ValueError('Confirm the elevation units from the survey notes first.')
        factor = UNITS[unit][1]
        if self.kind == 'cloud':
            terrain, info = cloud(self.path, self, factor)
            if terrain is None:
                raise ValueError(info['view_only'])
        else:
            terrain, info = self.raster(factor)
        self.verify()
        info['conversion'] = dict(input_epsg=self.crs.to_epsg(), output_epsg=self.target,
                                  height_units=UNITS[unit][0], metres_per_unit=factor,
                                  units_from='metadata' if self.height_unit else 'user',
                                  band_scale=self.scale, band_offset=self.offset, masked_value=self.fill)
        return terrain, info

    def raster(self, factor):
        from survey_source import ground_grid
        with Image.open(self.path) as im:
            values = np.asarray(im, dtype='f4').copy()
        if self.nodata is not None:
            values[values == np.float32(self.nodata)] = np.nan
        values[~np.isfinite(values)] = np.nan
        if self.fill is not None:
            values[values == self.fill] = np.nan
        values *= self.scale
        values += self.offset
        values *= factor
        if not np.isfinite(values).any():
            raise ValueError('All terrain cells are empty. Choose another area.')
        if self.same_grid():
            dx, dy = self.matrix[0, 0], -self.matrix[1, 1]
            terrain = ground_grid(values, self.origin[0]-.5*dx, self.origin[1]+.5*dy, dx, self.target, dy)
            sampling = 'Heights converted at the original pixel centres. No resampling.'
        else:
            terrain = self.reproject(values)
            sampling = 'North-up, bilinear at pixel centres. NoData and off-grid areas left empty.'
        info = terrain.metadata()
        with self.path.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        info.update(filename=self.path.name, sha256=digest, ground_grid_sha256=terrain.sha256, sampling=sampling)
        return terrain, info

    def same_grid(self):
        m = self.matrix
        return (self.crs.to_epsg() == self.target and m is not None
                and m[0, 1] == m[1, 0] == 0 and m[0, 0] > 0 and m[1, 1] < 0)

    def reproject(self, values):
        from survey_source import ground_grid
        # Inverse sampling keeps the destination grid regular. A missing input
        # neighbour is never filled from another tile or extrapolated.
        w, h = np.ceil((self.high - self.low) / self.spacing).astype(int)
        if min(w, h) < 2 or int(w) * int(h) > LIMIT:
            raise ValueError('Crop to a smaller area before converting. Keep the road and at least 16 m on each side.')
        inverse = Transformer.from_crs(self.target, self.crs, always_xy=True, allow_ballpark=False)
        transform = np.linalg.inv(self.matrix)
        # NaN times a zero interpolation weight is still NaN. Sample validity
        # separately so a single void rotated by 90° remains a single void.
        missing = ~np.isfinite(values)
        if missing.any():
            values[missing] = 0.
        else:
            missing = None
        out = np.empty((h, w), 'f4')
        for start in range(0, h, max(1, 250000 // w)):
            stop = min(h, start + max(1, 250000 // w))
            y, x = np.mgrid[start:stop, :w]
            east = self.low[0] + (x + .5) * self.spacing
            north = self.high[1] - (y + .5) * self.spacing
            sx, sy = inverse.transform(east.ravel(), north.ravel(), errcheck=True)
            col, row = transform @ (np.array([sx, sy]) - self.origin[:, None])
            # Suppress coordinate round-off only at exact pixel centres.
            for v in (row, col):
                near = np.abs(v - v.round()) < 1e-7
                v[near] = v[near].round()
            part = map_coordinates(values, [row, col], order=1, mode='constant', cval=np.nan)
            if missing is not None:
                weight = map_coordinates(missing, [row, col], order=1, mode='constant', cval=1., output='f4')
                part[weight > 0] = np.nan
            out[start:stop] = part.reshape(stop - start, w)
        return ground_grid(out, self.low[0], self.high[1], self.spacing, self.target)


def _stamp(path):
    try:
        stat = path.stat()
    except OSError as error:
        raise ValueError('The source is no longer available. Choose the ground file again.') from error
    return stat.st_size, stat.st_mtime_ns


def raster_plan(path):
    from lidar_import import MAX_PIXELS, _geokeys
    with Image.open(path) as image:
        check_band(image)
        w, h = image.size
        if min(w, h) < 2 or w * h > MAX_PIXELS:
            raise ValueError('Crop the original terrain around the road first. Keep at least 16 m of ground on each side.')
        tags = dict(image.tag_v2)
        keys = _geokeys(tags)
        projected = keys.get(1024) == 1
        code = keys.get(3072) if projected else keys.get(2048)
        crs = _epsg(code)
        if (keys.get(1024) not in (1, 2) or projected != crs.is_projected
                or not projected and (not crs.is_geographic or keys.get(2054, 9102) != 9102)):
            raise ValueError(UNKNOWN)
        if projected and 3076 in keys and any(_unit(a) != keys[3076] for a in crs.axis_info[:2]):
            raise ValueError('The map unit disagrees with its EPSG code. Check the source projection and export with consistent units.')
        z, scale, offset = band_settings(tags, keys)
        matrix, origin = _affine(tags, keys)
        nodata = tags.get(42113)
        if nodata is not None:
            if isinstance(nodata, bytes):
                nodata = nodata.decode('ascii')
            nodata = float(str(nodata).strip('\x00 '))
    centre = origin + matrix @ [(w-1)/2, (h-1)/2]
    target = _target(crs, centre)
    project = Transformer.from_crs(crs, target, always_xy=True, allow_ballpark=False)
    # Sample all four edges because a projected latitude line can curve.
    x = np.linspace(-.5, w-.5, 33)
    y = np.linspace(-.5, h-.5, 33)
    edges = np.vstack([np.r_[x, x, x[0]+0*y, x[-1]+0*y], np.r_[y[0]+0*x, y[-1]+0*x, y, y]])
    native = origin[:, None] + matrix @ edges
    if crs.is_geographic and (np.max(abs(native[0])) > 180 or np.max(abs(native[1])) > 90):
        raise ValueError('The bounding box is outside valid longitude and latitude. Verify the coordinate system.')
    corners = np.asarray(project.transform(*native, errcheck=True))
    low, high = corners.min(axis=1), corners.max(axis=1)
    samples = np.column_stack([centre, centre + matrix[:, 0], centre + matrix[:, 1]])
    xy = np.asarray(project.transform(*samples, errcheck=True))
    sizes = np.linalg.norm(xy[:, 1:] - xy[:, :1], axis=0)
    if np.min(sizes) < .01 or np.max(sizes) > 10.000001:
        raise ValueError('The source is too coarse or has an implausible pixel size. Choose a local bare-earth grid with spacing up to 10 m.')
    spacing = min(10., round(float(max(sizes)), 6))
    if w*h > LIMIT or not np.isfinite(corners).all() or np.prod(np.ceil((high-low)/spacing)) > LIMIT:
        raise ValueError('This conversion would exceed 8 million terrain cells. Crop a smaller area around the road.')
    with Image.open(path) as image:
        values = np.array(image, dtype='f4')
    if nodata is not None:
        values[values == np.float32(nodata)] = np.nan
    values[~np.isfinite(values)] = np.nan
    if not np.isfinite(values).any():
        raise ValueError('The file contains only empty cells. Choose a tile with measured elevations.')
    return Conversion(path, 'grid', crs, target, z, low, high, _stamp(path), matrix, origin,
                      scale, offset, spacing, nodata, suspect_fill(values))


def cloud_plan(path):
    import laspy
    with laspy.open(path) as reader:
        header = reader.header
        crs = header.parse_crs()
        if not crs:
            raise ValueError(UNKNOWN)
        z = None
        if len(crs.axis_info) == 3:
            if crs.axis_info[2].direction != 'up':
                raise ValueError('Check the vertical axis. Contour needs ground elevation increasing upward.')
            z = _unit(crs.axis_info[2])
        crs = crs.to_2d()
        target = _target(crs, (header.mins[:2]+header.maxs[:2])/2)
        transform = Transformer.from_crs(crs, target, always_xy=True, allow_ballpark=False)
        bounds = transform.transform_bounds(*header.mins[:2], *header.maxs[:2], densify_pts=41, errcheck=True)
        low, high = np.asarray(bounds[:2]), np.asarray(bounds[2:])
        if not np.isfinite(bounds).all() or np.any(high <= low):
            raise ValueError('Verify the original point cloud bounds.')
        return Conversion(path, 'cloud', crs, target, z, low, high, _stamp(path))


def diagnose(paths, message, source=None):
    """Only suggest repairs that have an identified CRS and readable metadata."""
    source = source or {}
    hint = message
    if 'ground_points' in source and not source['ground_points']:
        hint = ('There are no usable class 2 ground returns. The picture shows the lowest returns, which may include roofs or trees. '
                'Choose a classified LAS or LAZ, or a bare-earth DTM from the provider.')
    elif len(paths) > 1:
        if any(Path(p).suffix.lower() in ('.las', '.laz') for p in paths):
            hint = 'Open a single point cloud or select matching ground GeoTIFF tiles together. Avoid mixing rasters with point clouds.'
        elif 'different vertical references' in message:
            hint = message
        elif 'Overlapping tiles disagree' in message:
            hint = 'Overlapping tiles disagree by more than 1 cm. Check the survey date, vertical datum and units. Try tiles from one delivery.'
        else:
            hint = 'These tiles need the same projected system, spacing and pixel alignment. Open one tile first to check its units. Export the others on that same grid.'
    elif Path(paths[0]).suffix.lower() in ('.las', '.laz') and 'ground_points' not in source:
        if message.startswith(('The LAS download', 'The point cloud', 'Point coordinates')):
            hint = message
        else:
            hint = 'I could not read a complete LAS or LAZ point cloud. Check that the download finished, extract any ZIP and try the original file again.'
    elif 'smaller point cloud' in message:
        hint = message + ' Clip the cloud to the route with space for both verges.'
    elif message == 'Check the original survey file.':
        hint = 'I could not read this terrain. Check that the download finished and extract the original GeoTIFF from any ZIP.'
    elif 'no usable ground samples' in message:
        hint = 'Every cell is empty or marked NoData. Choose a tile with measured elevations.'
    else:
        path = Path(paths[0]).resolve()
        try:
            plan = cloud_plan(path) if path.suffix.lower() in ('.las', '.laz') else raster_plan(path)
            return plan.describe(), plan
        except READ_ERRORS as error:
            if isinstance(error, ValueError) and not isinstance(error, ProjError) and str(error).startswith(
                    ('The ', 'Check ', 'I need ', 'Choose ', 'Export ', 'Crop ', 'Use ', 'This ')):
                hint = str(error)
            else:
                hint = 'I could not read reliable survey metadata. Check the download, extract any archive and try the original GeoTIFF, LAS or LAZ.'
    return dict(summary=hint, convertible=False), None


def coverage(terrain):
    values = terrain.values
    valid = np.isfinite(values)
    return dict(cells=int(valid.size), missing=int(valid.size-valid.sum()),
                low=round(float(np.nanmin(values)), 2), high=round(float(np.nanmax(values)), 2))


# Some exports silently lose the NoData tag. Values alone are not proof.
# Only propose masking a familiar extreme and require an explicit preview.
def suspect_fill(values):
    low, high = float(np.nanmin(values)), float(np.nanmax(values))
    for value in (low, high):
        if value not in (-9999, -32767, -32768, 65535) and abs(value) < 3e38:
            continue
        if low == high:
            continue
        # Avoid allocating a second full copy of a large terrain.
        if value == low and not np.any((values > value) & (values <= value+100)):
            return value
        if value == high and not np.any((values < value) & (values >= value-100)):
            return value
    return None


@dataclass
class HeightCopy:
    path: Path
    terrain: object
    source: dict
    stamp: tuple
    fill: float | None

    def verify(self):
        if self.stamp != _stamp(self.path):
            raise ValueError('The source changed. Choose the ground file again.')

    def prepare(self, unit):
        from survey_source import ground_grid
        self.verify()
        if unit is not None and (type(unit) is not int or unit not in UNITS):
            raise ValueError('Choose metres, international feet or US survey feet for the heights.')
        if self.terrain.height_unit and unit and self.terrain.height_unit != unit:
            raise ValueError('That contradicts the labelled height units.')
        unit = self.terrain.height_unit or unit
        if not unit:
            raise ValueError('Check the elevation units in the survey notes first.')
        factor = UNITS[unit][1]
        before = self.terrain
        grid = before.values.copy()
        if self.fill is not None:
            grid[grid == self.fill] = np.nan
        grid *= factor
        left, top = before.world([-.5, -.5])
        terrain = ground_grid(grid, left, top, before.scale[0], before.epsg, before.scale[1])
        self.verify()
        info = dict(self.source, ground_grid_sha256=terrain.sha256,
                    conversion=dict(input_epsg=before.epsg, output_epsg=before.epsg, same_grid=True,
                                    height_units=UNITS[unit][0], metres_per_unit=factor,
                                    units_from='metadata' if before.height_unit else 'user',
                                    masked_value=self.fill))
        info.pop('height_adjust', None)
        info.pop('advice', None)
        info.pop('view_only', None)
        return terrain, info


@dataclass
class CloudGrid:
    """Re-bin the approved raw returns, never upsample an earlier overview."""
    path: Path
    stamp: tuple
    projection: Conversion | None = None

    @classmethod
    def open(cls, path, projection=None):
        path = Path(path).resolve(strict=True)
        return cls(path, _stamp(path), projection)

    def verify(self):
        if self.stamp != _stamp(self.path):
            raise ValueError('The point cloud changed. Open the file again.')

    def prepare(self, previous, spacing, measured_only):
        from survey_source import cloud
        self.verify()
        grid = previous['cloud_grid']
        if type(measured_only) is not bool or type(spacing) not in (int, float):
            raise ValueError('Choose a numeric grid spacing and a measured-cell setting.')
        if spacing == previous['resolution_m'][0] and measured_only == grid['measured_only']:
            raise ValueError('That grid is already in use.')
        conversion = previous.get('conversion')
        factor = conversion['metres_per_unit'] if conversion else 1.
        terrain, source = cloud(self.path, self.projection, factor, grid_m=spacing, measured_only=measured_only)
        self.verify()
        if not terrain or source['sha256'] != previous['sha256']:
            raise ValueError('The point cloud changed. Open the file again.')
        if conversion:
            source['conversion'] = conversion
            terrain.height_unit = 9001
        source, plan = inspect_native([self.path], terrain, source)
        if source.get('view_only'):
            raise ValueError(source['view_only'])
        return terrain, source, plan


def inspect_native(paths, terrain, source):
    """A grid in projected metres can still have unlabelled heights in feet."""
    source = dict(source, coverage=coverage(terrain))
    unit = terrain.height_unit
    source['height_unit'] = UNITS[unit][0] if unit else None
    if terrain.vertical_epsg:
        source['vertical_epsg'] = terrain.vertical_epsg
    fill = suspect_fill(terrain.values)
    if unit and fill is None:
        return source, None
    plan = None
    if len(paths) == 1 and terrain.values.size <= LIMIT and terrain.epsg not in (0, 32767):
        path = Path(paths[0]).resolve()
        plan = HeightCopy(path, terrain, source.copy(), _stamp(path), fill)
        source['height_adjust'] = not unit
    if fill is not None:
        hint = f'The extreme value {fill:.7g} may mean missing ground. '
        if plan:
            hint += 'Check the provider’s NoData value. If it matches, preview leaving those cells empty.'
            if not unit:
                hint += ' Confirm the height units as well.'
        else:
            hint += 'Check the provider’s NoData value and export a smaller tile with missing cells marked.'
        source.update(view_only=hint, advice=dict(summary=hint, convertible=bool(plan),
                      units=source.get('height_unit'), target=terrain.epsg, masked_value=fill))
    return source, plan
