"""Generate survey-informed original roadside scenery on a Contour LiDAR track."""

from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from ground_sampling import sample_heights as _sample_heights


PREFIX = 'greece-soft-fill-'
PROFILE = Path(__file__).parent / 'sample-data' / 'greece-soft-fill' / 'profile.json.gz'
PROFILE_FORMAT = 'contour-greece-soft-fill/1'
PROFILE_SHA256 = '2163d7e9a28137459c25e1ccee682ab3cadcde2d4b456e1370b6f60de28b2cf2'
BLOCK_M = 25.
MAX_OFFSET_M = 72
MIN_CLEARANCE_M = .7
CLIFF_GRADE = 1.  # 45 degrees from horizontal
WIDE_GRASS = '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassElatia01Wide'
STRAW = '/Game/Foliage/GroundCover/Greece/DryStrawGrass/SM_DryStrawGrass_01'
CLUMP = '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01'


@lru_cache(maxsize=1)
def load_profile():
    """Read the aggregate counts and lateral distributions packaged with Contour."""
    packet = PROFILE.read_bytes()
    if hashlib.sha256(packet).hexdigest() != PROFILE_SHA256:
        raise ValueError('Contour’s Greece Soft Fill profile failed its integrity check.')
    profile = json.loads(gzip.decompress(packet))
    if profile.get('format') != PROFILE_FORMAT:
        raise ValueError('Contour’s Greece Soft Fill profile has an unsupported format.')
    return profile


class _RoadProfiles:
    def __init__(self, track, scale=1., *, measure=True):
        from project import Ground

        self.track = track
        self.scale = scale
        self.station = np.asarray(track.station, dtype=float)
        self.centres = np.asarray(track.points[:, :2], dtype=float)
        self.right = np.asarray(track.road['road_right'], dtype=float)[:, :2]
        self.width = np.asarray(track.width, dtype=float)
        self.segment = np.diff(self.centres, axis=0)
        self.segment_length_sq = (self.segment * self.segment).sum(axis=1)
        if len(self.station) < 2 or np.any(np.diff(self.station) <= 0):
            raise ValueError('Greece Soft Fill requires a continuous surveyed road.')
        self.window = track.info.get('test_window')
        self.start = float(self.window['from_m']) if self.window else 0.
        self.end = float(self.window['to_m']) if self.window else float(self.station[-1])
        if not measure:
            # Paved woodland samples the actual placement faces. It needs
            # the same road projection but no 145-column ground transect.
            return
        # Destination terrain is authoritative, even when the portable source
        # sample only recorded the original narrow road ribbon.
        road = {**track.road, 'terrain': {'driving_surface': track.road['driving_mesh'], **track.road['terrain']}}
        measurement = Ground(road)
        offsets = np.arange(-MAX_OFFSET_M, MAX_OFFSET_M + 1, dtype=float) * self.scale
        normal = self.right / np.linalg.norm(self.right, axis=1)[:, None]
        positions = self.centres[:, None, :] + offsets[None, :, None]*normal[:, None, :]
        heights = _sample_heights(measurement, positions.reshape(-1, 2)).reshape(len(self.station), -1)
        self.heights = {-1: heights[:, MAX_OFFSET_M::-1], 1: heights[:, MAX_OFFSET_M:]}
        self.cumulative = {side: self._arc_length(rows) for side, rows in self.heights.items()}
        self.maximum_distance = max(float(np.nanmax(values)) for values in self.cumulative.values())

    def _arc_length(self, heights):
        segments = np.hypot(self.scale, np.diff(heights, axis=1))
        return np.c_[np.zeros(len(heights)), np.cumsum(segments, axis=1)]

    def _rows(self, stations):
        i = np.clip(np.searchsorted(self.station, stations) - 1, 0, len(self.station) - 2)
        weight = (stations-self.station[i]) / (self.station[i+1]-self.station[i])
        return i, weight

    def heading(self, middle):
        station = self.station
        index = np.minimum(np.searchsorted(station, [middle-20, middle, middle+20]), len(station)-1)
        before, after = np.diff(self.centres[index], axis=0)
        length_before, length_after = np.linalg.norm(before), np.linalg.norm(after)
        if min(length_before, length_after) < 1e-9:
            return 0.
        cross = before[0]*after[1]-before[1]*after[0]
        magnitude = abs(math.degrees(math.atan2(cross, before @ after)))
        sign = (after/length_after - before/length_before) @ self.right[index[1]]
        return math.copysign(magnitude, sign)

    def _project(self, xy, *, sorted_candidates):
        nearest = self.track.index.query(xy, k=min(8, len(self.station)))[1]
        segments = np.clip(np.concatenate((nearest, nearest-1), axis=1), 0, len(self.station)-2)
        if sorted_candidates:
            # Match Track.anchor when candidates tie at a shared road vertex.
            segments.sort(axis=1)
        start = self.centres[segments]
        vector = self.segment[segments]
        fraction = np.clip(np.sum((xy[:, None, :]-start)*vector, axis=2)
                           / np.maximum(self.segment_length_sq[segments], 1e-12), 0., 1.)
        delta = xy[:, None, :] - (start + fraction[:, :, None]*vector)
        distance = np.linalg.norm(delta, axis=2)
        closest = np.argmin(distance, axis=1)
        rows = np.arange(len(xy))
        index = segments[rows, closest]
        station = self.station[index] + fraction[rows, closest]*(self.station[index+1]-self.station[index])
        side = np.where(np.sum(delta[rows, closest]*self.right[index], axis=1) >= 0, 1, -1)
        widths = self.width[segments] + fraction*(self.width[segments+1]-self.width[segments])
        return station, side, distance[rows, closest], np.min(distance-widths/2, axis=1)


def exclude_cliffs(ground, placements):
    """Validate a proposed layout on the actual survey faces."""
    if not placements:
        return []
    xy = np.asarray([(row['x'], row['y']) for row in placements])
    grades = np.empty(len(xy))
    heights = _sample_heights(ground, xy, grades=grades)
    keep = np.isfinite(heights) & (grades < CLIFF_GRADE)
    return [row for row, ok in zip(placements, keep, strict=True) if ok]


def generate(track, progress=lambda _: None, *, select_candidates=None, imperial=False, exterior=False, manual=(), trial=None):
    """Produce an unsaved painting preview from the current surveyed road."""
    from assets import mesh
    from project import catalog

    def tree_radius(asset):
        return float(np.max(np.linalg.norm(mesh(asset)[3][:, :2], axis=1))/100.)

    return generate_for_catalog(track, catalog, tree_radius, progress, select_candidates=select_candidates,
                                imperial=imperial, exterior=exterior, trial=trial, manual=manual)


def generate_for_catalog(track, catalog, tree_radius, progress=lambda _: None, *, select_candidates=None, imperial=False, exterior=False, manual=(), trial=None):
    """Run the same seeded fill with either live or previously measured inputs."""
    from imported_track import is_imported, validate_survey_scale

    if not is_imported(track.key):
        raise ValueError('Greece Soft Fill needs a Contour LiDAR track.')
    derivation = track.metadata['source'].get('simulation_derivation', {})
    scale = validate_survey_scale(derivation.get('xyz_scale', 1)) if isinstance(derivation, dict) else 1.
    from habitat import generate as grow
    return grow(track, load_profile(), catalog(), tree_radius, scale, progress, imperial=imperial,
                exterior=exterior, trial=trial, manual=manual, select_candidates=select_candidates)
