"""Generate survey-informed original roadside scenery on a Contour LiDAR track."""

from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np


PREFIX = 'greece-soft-fill-'
PROFILE = Path(__file__).parent / 'sample-data' / 'greece-soft-fill' / 'profile.json.gz'
PROFILE_FORMAT = 'contour-greece-soft-fill/1'
PROFILE_SHA256 = '2163d7e9a28137459c25e1ccee682ab3cadcde2d4b456e1370b6f60de28b2cf2'
BLOCK_M = 25.
MAX_OFFSET_M = 72
MIN_CLEARANCE_M = .7
MAX_STATION_ERROR_M = 10.
SOFTEN_SIGMA_M = 22.
BATCH_SIZE = 5000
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


def heading_class(degrees):
    magnitude = abs(degrees)
    return 'gentle' if magnitude < 10 else 'bend' if magnitude < 45 else 'tight'


def _sample_heights(ground, xy):
    """Find the first containing triangle in the same order as Ground.sample."""
    z = np.full(len(xy), np.nan)
    if not len(xy):
        return z
    index = ground.index
    cells = np.floor(xy / index.cell_size).astype(np.int64)
    order = np.lexsort((cells[:, 1], cells[:, 0]))
    sorted_cells = cells[order]
    changes = np.r_[0, np.flatnonzero(np.any(sorted_cells[1:] != sorted_cells[:-1], axis=1)) + 1, len(order)]
    for start, end in zip(changes[:-1], changes[1:]):
        ids = order[start:end]
        candidates = index.cells.get(tuple(sorted_cells[start]), [])
        if index.large:
            candidates = sorted(candidates + index.large)
        for triangle_id in candidates:
            if not len(ids):
                break
            points = xy[ids]
            within = np.all(points >= index.low[triangle_id], axis=1) & np.all(points <= index.high[triangle_id], axis=1)
            if not within.any():
                continue
            triangle = ground.surfaces[triangle_id]
            edge_ab, edge_ac = triangle[1] - triangle[0], triangle[2] - triangle[0]
            det = edge_ab[0]*edge_ac[1] - edge_ab[1]*edge_ac[0]
            if abs(det) < 1e-12:
                continue
            candidates_in_box = np.flatnonzero(within)
            offset = points[within] - triangle[0, :2]
            u = (offset[:, 0]*edge_ac[1] - offset[:, 1]*edge_ac[0]) / det
            v = (edge_ab[0]*offset[:, 1] - edge_ab[1]*offset[:, 0]) / det
            hit = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8)
            accepted = candidates_in_box[hit]
            z[ids[accepted]] = triangle[0, 2] + u[hit]*edge_ab[2] + v[hit]*edge_ac[2]
            keep = np.ones(len(ids), dtype=bool)
            keep[accepted] = False
            ids = ids[keep]
    return z


class _RoadProfiles:
    def __init__(self, track):
        from project import Ground

        self.track = track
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
        # Destination terrain is authoritative, even when the portable source
        # sample only recorded the original narrow road ribbon.
        road = {**track.road, 'terrain': {'driving_surface': track.road['driving_mesh'], **track.road['terrain']}}
        measurement = Ground(road)
        offsets = np.arange(-MAX_OFFSET_M, MAX_OFFSET_M + 1, dtype=float)
        normal = self.right / np.linalg.norm(self.right, axis=1)[:, None]
        positions = self.centres[:, None, :] + offsets[None, :, None]*normal[:, None, :]
        heights = _sample_heights(measurement, positions.reshape(-1, 2)).reshape(len(self.station), -1)
        self.heights = {-1: heights[:, MAX_OFFSET_M::-1], 1: heights[:, MAX_OFFSET_M:]}
        self.cumulative = {side: self._arc_length(rows) for side, rows in self.heights.items()}
        self.maximum_distance = max(float(np.nanmax(values)) for values in self.cumulative.values())

    @staticmethod
    def _arc_length(heights):
        segments = np.hypot(1., np.diff(heights, axis=1))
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

    def _continuous_offset(self, station, side, distances, *, soften):
        rows, weight = self._rows(station)
        offsets = np.full(len(station), np.nan)
        for direction in (-1, 1):
            ids = np.flatnonzero((side == direction) & np.isfinite(distances))
            if not len(ids):
                continue
            source = self.cumulative[direction] if soften else self.heights[direction]
            u, fraction = rows[ids], weight[ids, None]
            profile = source[u]*(1-fraction) + source[u+1]*fraction
            if not soften:
                profile = self._arc_length(profile)
                profile[~np.isfinite(source[u, 0]) | ~np.isfinite(source[u+1, 0])] = np.nan
            reaches = (profile >= distances[ids, None]) & np.isfinite(profile)
            upper = np.argmax(reaches, axis=1)
            keep = reaches.any(axis=1)
            zero = keep & (upper == 0)
            if not soften:
                offsets[ids[zero]] = 0.
            keep &= upper > 0
            indices = np.flatnonzero(keep)
            edge = upper[indices]
            lo, hi = profile[indices, edge-1], profile[indices, edge]
            offsets[ids[indices]] = direction*(edge-1 + (distances[ids[indices]]-lo)/(hi-lo))
        centre = self.centres[rows]*(1-weight[:, None]) + self.centres[rows+1]*weight[:, None]
        normal = self.right[rows]*(1-weight[:, None]) + self.right[rows+1]*weight[:, None]
        normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
        return centre + normal*offsets[:, None]

    def check(self, xy, expected=None, *, soften=False):
        """Reject absent ground, road clearance and attachment to another arm."""
        clearance = np.full(len(xy), -np.inf)
        ids = np.flatnonzero(np.isfinite(xy).all(axis=1))
        if not len(ids):
            return clearance
        station, _, _, clear = self._project(xy[ids], sorted_candidates=not soften)
        keep = clear >= MIN_CLEARANCE_M
        if self.window:
            keep &= (station >= self.start) & (station <= self.end)
        if expected is not None:
            keep &= np.abs(station-expected[ids]) <= MAX_STATION_ERROR_M
        ids, clear = ids[keep], clear[keep]
        usable = np.isfinite(_sample_heights(self.track.ground, xy[ids]))
        clearance[ids[usable]] = clear[usable]
        return clearance

    def positions(self, station, side, distances):
        xy = self._continuous_offset(station, side, distances, soften=False)
        return xy, self.check(xy, station)

    def softened(self, xy, rng):
        old_station, side, offset, _ = self._project(xy, sorted_candidates=False)
        desired = np.clip(old_station + rng.normal(0., SOFTEN_SIGMA_M, len(xy)), self.start+.1, self.end-.1)
        rows, weight = self._rows(old_station)
        distances = np.full(len(xy), np.nan)
        for direction, cumulative in self.cumulative.items():
            ids = np.flatnonzero((side == direction) & (offset < MAX_OFFSET_M))
            lower = np.floor(offset[ids]).astype(int)
            fraction = offset[ids] - lower
            i, alpha = rows[ids], weight[ids]
            lo = (1-alpha)*cumulative[i, lower] + alpha*cumulative[i+1, lower]
            hi = (1-alpha)*cumulative[i, lower+1] + alpha*cumulative[i+1, lower+1]
            distances[ids] = lo*(1-fraction) + hi*fraction
        moved = self._continuous_offset(desired, side, distances, soften=True)
        return moved, self.check(moved, desired, soften=True), np.abs(desired-old_station)


def _sample_lateral_distances(records, turn, side, lo, hi):
    same_side = [row for row in records if row[0] == side]
    matching = [row for row in same_side if row[1] == turn]
    pool = matching if len(matching) >= 5 else (same_side if len(same_side) >= 5 else records)
    return np.asarray([distance for _, _, distance in pool if lo <= distance < hi], dtype=float)


def _requests(profile, road, eligible, rng):
    groups = defaultdict(list)
    for template in profile['blocks']:
        groups[template['class']].append(template)

    # Draw all the templates first. This preserves the independent block
    # selection phase of the original Hafren recipe and its seeded sequence.
    stop = road.end if road.window else road.end-BLOCK_M
    starts = np.arange(road.start, stop, BLOCK_M)
    selections = []
    for start in starts:
        length = min(road.end-start, BLOCK_M)
        heading = road.heading(start + length/2)
        turn = heading_class(heading)
        pool = groups[turn] or groups['bend' if turn == 'tight' else 'gentle']
        same_direction = [template for template in pool if heading*template['turn_sign'] >= 0]
        if len(same_direction) >= 3:
            pool = same_direction
        template = pool[int(rng.integers(len(pool)))]
        selections.append((start, length, turn, template['counts']))

    distributions = {}
    for start, length, turn, counts in selections:
        for asset, side, band, count in counts:
            lo, hi = profile['band_bounds'][band]
            if asset not in eligible or not count or lo >= road.maximum_distance:
                continue
            wanted = int(rng.binomial(count, length/BLOCK_M))
            if not wanted:
                continue
            model = eligible[asset]
            sigma = min(6., max(.6, 2*model['nearest_xy_m']))
            centers = rng.uniform(0., length, min(5, math.ceil(wanted/12)))
            local = np.clip(rng.normal(rng.choice(centers, wanted), sigma), .05, max(.05, length-.05))
            key = asset, side, band, turn
            if key not in distributions:
                distributions[key] = _sample_lateral_distances(model['samples'], turn, side, lo, math.inf if hi is None else hi)
            values = distributions[key]
            distance = values[rng.integers(0, len(values), size=wanted)] if len(values) else rng.uniform(
                lo, road.maximum_distance if hi is None else hi, size=wanted)
            yield asset, -1 if side == 'left' else 1, start + local, distance


def _placement(identifier, asset, xy, scale, rng):
    return dict(id=identifier, asset=asset, x=float(xy[0]), y=float(xy[1]), scale=scale,
                angle=float(rng.uniform(-math.pi, math.pi)), radius=1.)


def _anchor_requests(requests, road, eligible, tree_radii, rng, progress):
    positions = np.concatenate([row[2] for row in requests])
    sides = np.repeat([row[1] for row in requests], [len(row[2]) for row in requests])
    distances = np.concatenate([row[3] for row in requests])
    xy = np.empty((len(positions), 2))
    clear = np.empty(len(positions))
    for start in range(0, len(positions), BATCH_SIZE):
        section = slice(start, start+BATCH_SIZE)
        xy[section], clear[section] = road.positions(positions[section], sides[section], distances[section])
        if start % 50_000 == 0:
            progress(f'Anchoring scenery {min(start+BATCH_SIZE, len(positions)):,} of {len(positions):,}.')

    placed, wide = [], []
    rejected_ground = int(np.count_nonzero(~np.isfinite(clear)))
    rejected_footprint = 0
    start = 0
    for asset, _, stations, _ in requests:
        scale = eligible[asset]['scale_proxy']
        median = scale['median']
        measured_scale = [scale.get('p10', median), median, scale.get('p90', median)]
        radius = tree_radii.get(asset, 0.)
        end = start + len(stations)
        for i in start + np.flatnonzero(np.isfinite(clear[start:end])):
            size = min(10., max(.05, float(np.interp(rng.random(), [0., .5, 1.], measured_scale))))
            if clear[i] < radius*size:
                rejected_footprint += 1
                continue
            row = _placement(f'{PREFIX}{i:07d}', asset, xy[i], size, rng)
            (wide if asset == WIDE_GRASS else placed).append(row)
        start = end
    return placed, wide, dict(requests=len(positions), rejected_ground_or_road=rejected_ground,
                              rejected_tree_footprint=rejected_footprint)


def _refill(wide, road, installed):
    if not wide:
        return [], 0
    rng = np.random.default_rng(612121)
    locations = np.asarray([[row['x'], row['y']] for row in wide], dtype=float)
    replacements = ((STRAW, 0., 0., 2.1, 3.6), (STRAW, .70, 0., 2.1, 3.6), (CLUMP, .70, math.pi, .83, 1.42))
    rows, skipped = [], 0
    # Preserve the conditional seeded draw order of the first dry-grass refill.
    for row, position in zip(wide, locations):
        angle = float(rng.uniform(-math.pi, math.pi))
        points = np.asarray([position + radius*np.array([math.cos(angle+turn), math.sin(angle+turn)])
                             for _, radius, turn, _, _ in replacements])
        for i, (asset, _, _, low, high) in enumerate(replacements):
            if asset not in installed:
                skipped += 1
                continue
            station, _, clearance, hit = road.track.anchor(*points[i])
            if hit is None or clearance < MIN_CLEARANCE_M or (road.window and not road.start <= station <= road.end):
                skipped += 1
                continue
            size = float(rng.uniform(low, high))
            identifier = f'{PREFIX}refill-{row["id"].removeprefix(PREFIX)}-{i}'
            rows.append(_placement(identifier, asset, points[i], size, rng))
    return rows, skipped


def _soften(placements, road, tree_radii, progress):
    rng = np.random.default_rng(121221)
    moved, total_shift = 0, 0.
    for start in range(0, len(placements), BATCH_SIZE):
        batch = placements[start:start+BATCH_SIZE]
        xy = np.asarray([[row['x'], row['y']] for row in batch], dtype=float)
        candidate, clearance, shift = road.softened(xy, rng)
        need = np.asarray([max(MIN_CLEARANCE_M, tree_radii.get(row['asset'], 0.)*row['scale']) for row in batch])
        accepted = np.flatnonzero(clearance >= need)
        for i in accepted:
            batch[i]['x'], batch[i]['y'] = map(float, candidate[i])
        moved += len(accepted)
        total_shift += float(np.sum(shift[accepted]))
        if start % 50_000 == 0:
            progress(f'Softening section boundaries {min(start+BATCH_SIZE, len(placements)):,} of {len(placements):,}.')
    return dict(moved=moved, retained_original_position=len(placements)-moved,
                mean_absolute_station_shift_m=total_shift/max(1, moved), sigma_m=SOFTEN_SIGMA_M)


def generate(track, progress=lambda _: None):
    """Produce an unsaved painting preview from the current surveyed road."""
    from assets import mesh
    from imported_track import is_imported
    from project import catalog

    if not is_imported(track.key):
        raise ValueError('Greece Soft Fill needs a Contour LiDAR track.')
    profile = load_profile()
    installed = catalog()
    eligible = {asset: row for asset, row in profile['assets'].items() if asset in installed}
    if not eligible:
        raise ValueError('The installed game catalog has no assets for Greece Soft Fill.')
    progress('Measuring the surveyed ground beside the road.')
    road = _RoadProfiles(track)
    rng = np.random.default_rng(681211)
    requests = list(_requests(profile, road, eligible, rng))
    if not requests:
        raise ValueError('Greece Soft Fill found no usable terrain beside this road.')
    tree_radii = {asset: float(np.max(np.linalg.norm(mesh(asset)[3][:, :2], axis=1))/100.)
                  for asset in eligible if '/Trees/' in asset}
    placements, wide, stats = _anchor_requests(requests, road, eligible, tree_radii, rng, progress)
    progress('Replacing wide grass with smaller dry grass.')
    refill, skipped = _refill(wide, road, installed)
    placements.extend(refill)
    if not placements:
        raise ValueError('No placements fit this road’s surveyed ground and clearance.')
    stats.update(_soften(placements, road, tree_radii, progress))
    stats.update(placed=len(placements), replaced_wide_grass=len(wide), refill_placed=len(refill),
                 refill_skipped=skipped, missing_assets=sorted(set(profile['assets'])-set(eligible)),
                 asset_counts=dict(Counter(row['asset'] for row in placements)))
    return dict(placements=placements, stats=stats)
