"""Visual-only Imperial Sand Dunes from the USGS 1 m bare-earth survey."""
from functools import lru_cache
import hashlib
import math
import os
from pathlib import Path
import tempfile

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from horizon import _inside, _rim, _internal_seam

URL = ('https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/'
       'CA_SaltonSea_EarthMRI_2021_D21/TIFF/USGS_1M_11_x67y365_CA_SaltonSea_EarthMRI_2021_D21.tif')
SHA = 'e6cae0c6a40555b1789d4988ba7b0bcbb7b77281199380217f7593c535b3803e'
SIZE = 390311515
REACH = 2500.
JOIN = 48.


def cache():
    return Path(os.environ['CONTOUR_DATA'])/'surveys'/'imperial'/URL.split('/')[-1]


def check(path):
    with path.open('rb') as f:
        if path.stat().st_size != SIZE or hashlib.file_digest(f, 'sha256').hexdigest() != SHA:
            raise ValueError('Imperial survey verification failed. Get the survey again.')


def prepare(source=None):
    """Only an explicit request downloads data. Never fetch when opening a draft."""
    import shutil
    from urllib.request import urlopen
    from contextlib import closing
    target = cache()
    if target.is_file():
        try:
            check(target)
            return dict(ready=True, downloaded=False)
        except ValueError:
            pass
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        file = Path(tmp)/'survey.tif'
        if source is not None:
            shutil.copyfile(source, file)
        else:
            with closing(urlopen(URL, timeout=60)) as src, file.open('wb') as out:
                while block := src.read(1024*1024):
                    if out.tell()+len(block) > SIZE:
                        raise ValueError('Unexpected Imperial survey size.')
                    out.write(block)
        check(file)
        os.replace(file, target)
    return dict(ready=True, downloaded=source is None)


@lru_cache(1)
def _grid(path, stamp):
    import warnings
    from PIL import Image
    check(path)
    # The verified tile is 10012 x 10012. Decode only after the exact hash check.
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', Image.DecompressionBombWarning)
        with Image.open(path) as im:
            if im.size != (10012, 10012) or im.tag_v2[33550][:2] != (1., 1.):
                raise ValueError('Unsupported Imperial survey grid.')
            patch = np.array(im.crop((4771, 2946, 8191, 6366)), dtype='f')
    # Keep the actual ridges. Prefilter each scale before sampling more distant ground.
    levels = []
    for _ in range(5):
        levels.append(gaussian_filter(patch, 1.05))
        n = 2*(len(patch)//2)
        patch = patch[:n, :n].reshape(n//2, 2, n//2, 2).mean((1, 3))
    return levels


def survey():
    path = cache()
    if not path.is_file():
        raise ValueError('Get the Imperial survey in the 360° background panel first.')
    return _grid(path, path.stat().st_mtime_ns)


def smooth(t):
    t = np.clip(t, 0., 1.)
    return t**3*(10+t*(-15+6*t))


def sample(levels, xy, spacing):
    """Overlapping crops of a single dunefield, in world metres, at native scale."""
    # Translate adjacent crops without changing the prevailing wind orientation.
    # Always use the tested valley at the centre. Blend only the overlap strips.
    base = np.floor((xy+1120)/2240).astype(np.int64)
    q = xy-2240*base
    side = np.where(q < 0, -1, 1)
    # Use symmetric weights with nonzero derivative through tile centres of overlap.
    blend = smooth((abs(q)-950)/340)
    z = np.zeros(len(xy))
    lod = np.clip(np.log2(np.maximum(1., spacing)), 0, len(levels)-1)
    for offset in ((0, 0), (1, 0), (0, 1), (1, 1)):
        weight = np.prod(np.where(offset, blend, 1-blend), axis=1)
        idx = np.flatnonzero(weight > 0)
        if not len(idx):
            continue
        tiles = base[idx]+offset*side[idx]
        i, j = tiles.T
        shift = np.stack((((i*563+j*211+i*j*97+345) % 691)-345,
                          ((j*419-i*263+i*j*73+345) % 691)-345), axis=1)
        pixels = xy[idx]-2240*tiles+shift+1710
        for k, grid in enumerate(levels):
            w = weight[idx]*np.maximum(0., 1-abs(lod[idx]-k))
            used = w > 0
            if np.any(used):
                coord = (pixels[used]+.5)/(2**k)-.5
                z[idx[used]] += w[used]*map_coordinates(grid, coord[:, ::-1].T, order=1, cval=np.nan)
    if not np.isfinite(z).all():
        raise ValueError('Missing ground in the Imperial survey.')
    return z


def field(rim, tree, length, preview):
    """Sample occupied blocks along the entire corridor, including both caps."""
    # Progressively coarsen only outside the foreground. A fixed global lattice
    # gives neighbouring bends exactly one surface even on a hairpin.
    factor = np.clip(math.sqrt(length/2500.), 1., 4.)
    if preview:
        factor *= 2.5
    points, steps = [], []
    previous = 0.
    for end, step in ((65, factor), (220, 2*factor), (550, 5*factor),
                      (1200, 10*factor), (REACH, 20*factor)):
        block = max(96, int(64*step))
        seeds = np.unique(np.floor(rim[:, :2]/block).astype(int), axis=0)
        r = math.ceil(end/block)
        around = np.mgrid[-r:r+1, -r:r+1].reshape(2, -1).T
        cells = np.unique((seeds[:, None]+around).reshape(-1, 2), axis=0)
        axis = np.arange(math.ceil(block/step))
        pitch = block/len(axis)
        grid = (np.stack(np.meshgrid(axis, axis), axis=-1).reshape(-1, 2)+.5)*pitch
        for start in range(0, len(cells), 32):
            xy = (cells[start:start+32, None]*block+grid).reshape(-1, 2)
            d = tree.query(xy, distance_upper_bound=end+1)[0]
            xy = xy[(d > max(.78, previous+.2*pitch)) & (d <= end)]
            if len(xy):
                points.append(xy)
                steps.append(np.full(len(xy), pitch))
        previous = end
    return np.vstack(points), np.concatenate(steps)


def elevation(rim, tree, xy, pitch, centre, rotation, levels):
    # World coordinates, independent of nearest guide station. Blend a smooth
    # base elevation across adjacent bends, even where their heights differ.
    source = sample(levels, (xy-centre)@rotation, pitch)
    reference = sample(levels, (rim[:, :2]-centre)@rotation, np.ones(len(rim)))
    distance = tree.query(xy)[0]
    values = np.zeros(len(xy))
    scale = np.clip(np.log2(np.maximum(1., distance/2)), 0., 9.)
    small = np.ptp(rim[:, :2], axis=0).max() < 160
    for k in range(10):
        size = 2**k
        weight = np.maximum(0., 1-abs(scale-k))
        chosen = np.flatnonzero(weight > 0)
        if not len(chosen):
            continue
        # Bin control points before averaging to bound work on dense or long
        # guides. The influence becomes broader as the viewer moves outward.
        _, group = np.unique(np.floor(rim[:, :2]/size), axis=0, return_inverse=True)
        controls = np.c_[rim, reference]
        mean = np.column_stack([np.bincount(group, col) for col in controls.T])/np.bincount(group)[:, None]
        coarse = cKDTree(mean[:, :2])
        for first in range(0, len(chosen), 16384):
            idx = chosen[first:first+16384]
            d, ids = coarse.query(xy[idx], k=list(range(1, min(len(mean), 32)+1)))
            penalty = .5*(d/(size*1.8))**2
            w = np.exp(penalty[:, :1]-penalty)
            w /= w.sum(axis=1, keepdims=True)
            base, level = (w[:, :, None]*mean[ids, 2:]).sum(axis=1).T
            if small:
                # Elevation datum of the selected interdune valley (metres).
                level = 69.
            values[idx] += weight[idx]*(base+(source[idx]-level)*smooth(distance[idx]/JOIN))
    return values


def unit(v):
    return v/np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1.e-12)


def subdivide(rim, normals, edges):
    """Sample long rim segments before fitting, including both end caps."""
    data = np.c_[rim, normals]
    length = np.linalg.norm(rim[edges[:, 1], :2]-rim[edges[:, 0], :2], axis=1)
    long = length > 2.1
    if not long.any():
        return data, edges
    extra, segments = [], []
    for (a, b), metres in zip(edges[long], length[long], strict=True):
        steps = math.ceil(metres/2)
        start = len(data)+len(extra)
        extra.extend(np.linspace(data[a], data[b], steps+1)[1:-1])
        chain = [a, *range(start, start+steps-1), b]
        segments.extend(zip(chain, chain[1:]))
    return np.vstack((data, extra)), np.vstack((edges[~long], segments))


def terrain(track, *, rim_normals=None, preview=False):
    from horizon import _triangulate
    levels = survey()
    rim, edges = _rim(track.road)
    rim_n = np.tile([0., 0., 1.], (len(rim), 1)) if rim_normals is None else rim_normals(rim)
    data, edges = subdivide(rim, rim_n, edges)
    rim = data[:, :3]
    tree = cKDTree(rim[:, :2])
    line = np.asarray(track.points)[:, :2]
    length = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
    centre = (line.max(axis=0)+line.min(axis=0))/2
    theta = np.deg2rad(125)-np.arctan2(*(line[-1]-line[0])[::-1])
    rotation = np.array([[np.cos(theta), np.sin(theta)], [-np.sin(theta), np.cos(theta)]])
    xy, pitch = field(rim, tree, length, preview)
    # Keep a coarse apron around the bounding rectangle. This also fills the
    # centre of a wide U and prevents a long chord closing off the horizon.
    lo = np.floor((rim[:, :2].min(0)-REACH-150)/100)
    hi = np.ceil((rim[:, :2].max(0)+REACH+150)/100)
    outside = np.mgrid[lo[0]:hi[0]+1, lo[1]:hi[1]+1].reshape(2, -1).T*100
    outside = outside[tree.query(outside, distance_upper_bound=REACH+25)[0] > REACH+25]
    xy = np.vstack((xy, outside))
    pitch = np.r_[pitch, np.full(len(outside), 100.)]
    possible = np.flatnonzero(np.all((xy >= rim[:, :2].min(0)) & (xy <= rim[:, :2].max(0)), axis=1))
    keep = np.ones(len(xy), dtype=bool)
    keep[possible] = ~_inside(xy[possible], rim[edges, :2])
    xy, pitch = xy[keep], pitch[keep]
    z = elevation(rim, tree, xy, pitch, centre, rotation, levels)
    vertices, top, constraints = _triangulate(
        data, edges, np.c_[xy, z, np.zeros((len(z), 3))], exterior_only=True)
    p = vertices[:, :3]
    # Positive Z winding on every triangle. Compute lighting from the actual
    # rendered elevations instead of an independent analytic approximation.
    area = np.cross(p[top[:, 1]]-p[top[:, 0]], p[top[:, 2]]-p[top[:, 0]])
    if not np.isfinite(area).all() or (area[:, 2] <= 0).any():
        raise ValueError('Invalid triangle in the measured dune surface.')
    n = np.zeros_like(p)
    for column in top.T:
        np.add.at(n, column, area)
    n = unit(n)
    neighbours = np.zeros_like(p)
    total = n[top].sum(axis=1)
    for column in top.T:
        np.add.at(neighbours, column, total)
    n = unit(n+.38*unit(neighbours))
    seam = np.unique(constraints)
    if rim_normals is not None:
        n[seam] = unit(vertices[seam, 3:])
    # Require exactly two incident faces everywhere except the recovered
    # survey boundary and outer skirt. Encode edge IDs without Python tuples.
    def codes(pairs):
        a, b = pairs.T
        return np.minimum(a, b).astype('int64')*len(p)+np.maximum(a, b)
    keys, count = np.unique(np.concatenate([codes(top[:, [i, (i+1)%3]]) for i in range(3)]),
                            return_counts=True)
    boundary = keys[count == 1]
    missing = np.setdiff1d(codes(constraints), boundary)
    for code in missing:
        if code in keys or not _internal_seam(track.road, p, divmod(int(code), len(p))):
            raise ValueError('The dune surface left an open survey edge.')
    outer = np.setdiff1d(boundary, codes(constraints))
    endpoints = np.unique(np.concatenate(divmod(outer, len(p))))
    centreline = p[endpoints, :2]
    if len(endpoints) < 3 or count.max() > 2 or tree.query(centreline)[0].min() < REACH:
        raise ValueError('Incomplete 360 degree dune coverage.')
    d = centreline-centre
    ring = endpoints[np.argsort(np.arctan2(d[:, 1], d[:, 0]))]
    if not np.array_equal(np.sort(codes(np.c_[ring, np.roll(ring, -1)])), outer):
        raise ValueError('Unexpected outer dune boundary.')
    lower = len(p)+np.arange(len(ring))
    faces = np.vstack((top, np.c_[ring, lower, np.roll(ring, -1)],
                       np.c_[np.roll(ring, -1), lower, np.roll(lower, -1)]))
    p = np.vstack((p, np.c_[p[ring, :2], np.full(len(ring), p[:, 2].min()-1000)]))
    n = np.vstack((n, n[ring]))
    if not np.isfinite(n).all() or (np.linalg.norm(n, axis=1) < .99).any():
        raise ValueError('Undefined dune surface normal.')
    report = dict(variation=0, vertices=len(p), triangles=len(faces), coverage_degrees=360,
                  minimum_extent_m=REACH, joined_survey_edges=len(constraints)-len(missing),
                  interior_seam_edges_ignored=len(missing), open_survey_edges=0, collision=False,
                  shared_normal_vertices=len(seam), source_url=URL, source_sha256=SHA,
                  source_pitch_m=1., join_m=JOIN, skirt_triangles=2*len(ring))
    return p, faces, n, report
