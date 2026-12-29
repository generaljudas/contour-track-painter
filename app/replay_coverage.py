"""Refine automatic roadside cameras against the finished scenery, without editing the stage."""

import math
from dataclasses import dataclass, replace
from itertools import chain, islice

import numpy as np
from replay_cameras import (
    MAX_SHOT_M,
    MIN_SHOT_M,
    POSITIONS,
    TARGET_HEIGHT,
    Shot,
    _eye_heights,
    _scenery,
    _SightLines,
)
from replay_clearance import ReplaySpline, sight_edges
from scipy.spatial import cKDTree


def probes(eye, targets):
    """Sample the centre, two flanks, roof and sill of a car-sized screen target."""
    rays = targets - eye
    x, y, _ = rays.T
    right = np.column_stack((y, -x, np.zeros_like(x)))
    right /= np.maximum(np.linalg.norm(right, axis=1, keepdims=True), 1.0e-8)
    direction = rays / np.maximum(np.linalg.norm(rays, axis=1, keepdims=True), 1.0e-8)
    up = np.cross(right, direction)
    points = np.broadcast_to(targets[:, None], (len(targets), 5, 3)).copy()
    points[:, 1] -= 0.70 * right
    points[:, 2] += 0.70 * right
    points[:, 3] += 0.48 * up
    points[:, 4] -= 0.38 * up
    return points


def _runs(flags):
    edges = np.flatnonzero(np.diff(np.r_[False, flags, False]))
    return edges.reshape(-1, 2)


def metrics(mask):
    n = mask.sum(axis=1)
    runs = _runs(mask[:, 0])
    return np.array(
        [
            mask[:, 0].sum(),
            n.sum(),
            (n >= 3).sum(),
            (n == 5).sum(),
            np.max(runs[:, 1] - runs[:, 0], initial=0),
        ],
        int,
    )


def _counts(scores):
    return {
        k: int(v)
        for k, v in zip(("centre", "probes", "majority", "all", "longest_centre"), scores, strict=True)
    }


@dataclass(frozen=True)
class View:
    shot: Shot
    mask: np.ndarray
    distance: np.ndarray
    counts: np.ndarray

    @property
    def risk(self):
        return self.shot.blocked_rays * 20 + int(self.counts @ [4, 1, 4, 5, 3])

    def record(self):
        # Keep exact totals, with the eight longest trouble spots for review.
        centre = self.mask[:, 0]
        hidden = centre | (self.mask.sum(axis=1) >= 3)
        runs = _runs(hidden)
        longest = sorted(runs, key=lambda r: r[0] - r[1])[:8]
        distances = [
            self.distance[[a, b - 1]].round(2).tolist() for a, b in sorted(longest, key=lambda r: r[0])
        ]
        return {**_counts(self.counts), "samples": len(centre), "events": len(runs), "review_m": distances}


def _clearance(xy, targets, edges, floor):
    if not len(edges):
        return floor
    for i in range(0, len(targets), 48):
        floor = max(floor, float(_eye_heights(xy, targets[i : i + 48], edges, floor=floor).max()))
    return floor


def _footprints(xy, targets, props, limit):
    """Keep the existing occupancy margin and never introduce more warning samples."""
    if not len(props):
        return 0
    coarse, occupied = _scenery(xy, targets[:: math.ceil(len(targets) / 32)], props)
    if occupied or coarse > limit:
        return None
    count = 0
    for i in range(0, len(targets), 64):
        count += _scenery(xy, targets[i : i + 64], props)[0]
        if count > limit:
            return None
    return count


def _base(ground, road_z, offset):
    rise = math.sqrt(max(0.0, 36.0 - offset**2))
    return max(ground + 2.4, road_z + max(2.1, TARGET_HEIGHT + rise))


def _sites(shot, track):
    span = shot.end - shot.start
    frac = (shot.station - shot.start) / span
    bank = np.sign(shot.offset)
    half = np.interp(shot.station, track.station, track.width) / 2
    gap = abs(shot.offset) - half
    # Try a small slide on the same bank before crossing the road.
    for delta, step in (
        (0.0, -1.0),
        (0.0, 1.0),
        (0.0, -2.0),
        (0.035, 0.0),
        (-0.035, 0.0),
        (0.065, -1.0),
        (-0.065, -1.0),
    ):
        if 0.22 <= frac + delta <= 0.78 and 0.1 <= gap + step <= 5.5:
            yield shot.station + span * delta, bank, gap + step
    for fraction in dict.fromkeys((frac, *POSITIONS)):
        for extra in (5.5, 3.0, 1.5, 0.5, 0.1, 4.0, 2.0, 1.0):
            for side in (bank, -bank):
                yield shot.start + fraction * span, side, extra


def _fine_sites(shot):
    span = shot.end - shot.start
    fraction = (shot.station - shot.start) / span
    for delta in (-0.01, 0.01, -0.03, 0.03, -0.05, 0.05):
        if 0.22 <= fraction + delta <= 0.78:
            for extra in np.linspace(5.5, 0.1, 19):
                for bank in (np.sign(shot.offset), -np.sign(shot.offset)):
                    yield shot.station + span * delta, bank, extra


def _near_sites(shot, track):
    """A small tripod adjustment can move a thin branch clear of the roof."""
    half = np.interp(shot.station, track.station, track.width) / 2
    gap = abs(shot.offset) - half
    span = shot.end - shot.start
    for delta, shifts in (
        (0.0, (0.16, 0.32, 0.48)),
        (-0.12, (0.0, 0.12)),
        (0.12, (0.0, 0.12)),
        (0.30, (0.0, 0.24, 0.12)),
        (-0.30, (0.0, 0.24, 0.12)),
        (0.80, (0.0, 0.08, 0.32)),
        (-0.80, (0.0, 0.08, 0.32)),
    ):
        station = shot.station + delta
        if 0.22 <= (station - shot.start) / span <= 0.78:
            for shift in shifts:
                for step in (shift, -shift) if shift else (0.0,):
                    if 0.1 <= gap + step <= 5.5:
                        yield station, np.sign(shot.offset), gap + step


class _Review:
    def __init__(self, track, spline, mesh, lines, volumes, ribbons):
        self.track, self.spline, self.mesh, self.lines = track, spline, mesh, lines
        self.right = np.asarray(track.road["road_right"])
        self.volumes = np.asarray(volumes, dtype=float).reshape(-1, 5)
        self.edges = sight_edges(self.volumes, ribbons)
        self.index = cKDTree(self.edges[:, :, :2].mean(axis=1))
        self.margin = (
            np.linalg.norm(self.edges[:, 1, :2] - self.edges[:, 0, :2], axis=1).max(initial=0.0) * 0.5
        )

    def _near(self, targets):
        low, high = targets[:, :2].min(axis=0), targets[:, :2].max(axis=0)
        mid = (low + high) * 0.5
        radius = (high - mid).max() + 20.0 + self.margin
        local = self.index.query_ball_point(mid, radius, p=np.inf)
        terrain, props = self.lines.nearby(targets)
        return terrain, props, self.edges[local]

    def _road(self, stations):
        return np.stack(
            [np.interp(stations, self.track.station, axis) for axis in self.track.points.T], axis=-1
        )

    def _focus(self, shot):
        points = self._road(shot.knots)
        points[:, 2] += TARGET_HEIGHT
        return replace(shot, targets=points)

    def _alternatives(self, shot, targets, terrain, props, edges, *, sites=None, nearby=False):
        t = self.track
        seen = set()
        if sites is None:
            sites = _sites(shot, t)
        for station, side, extra in sites:
            offset = side * (np.interp(station, t.station, t.width) / 2 + extra)
            key = (round(station, 2), round(offset, 2))
            if key in seen:
                continue
            seen.add(key)
            centre = self._road(station)
            normal = np.array([np.interp(station, t.station, v) for v in self.right.T])
            xy = centre[:2] + normal * (offset / np.linalg.norm(normal))
            if np.linalg.norm(xy - shot.eye[:2]) < 0.10:
                continue
            if self.lines.rails is not None and self.lines.rails.query(xy)[0] < 0.8:
                continue
            if len(self.volumes):
                gap = np.linalg.norm(self.volumes[:, :2] - xy, axis=1)
                if (gap < np.maximum(1.55, self.volumes[:, 3] + 0.55)).any():
                    continue
            hits = _footprints(xy, targets, props, shot.scenery_rays)
            if hits is None:
                continue
            _, _, gap, hit = t.anchor(*xy)
            if not hit or gap < 0.04:
                continue
            base = _base(hit[0], centre[2], offset)
            z = _clearance(xy, targets, edges, base)
            if z > base + 4.0:
                continue
            z = _clearance(xy, targets, terrain, z)
            if z > base + 4.0:
                continue
            alternative = self._focus(
                Shot(shot.start, shot.end, station, np.r_[xy, z], hit[0], offset, shot.targets, 0, hits)
            )
            if nearby:
                # Prefer the same vantage. Follow the new ground when the
                # original tripod sat near its minimum height.
                prior_base = _base(shot.ground_z, shot.targets[2, 2] - TARGET_HEIGHT, shot.offset)
                near_z = max(z, base + np.clip(shot.eye[2] - prior_base, 0.0, 4.0))
                if abs(near_z - shot.eye[2]) <= 1.0:
                    yield replace(alternative, eye=np.r_[xy, near_z])
                continue
            yield alternative
            # An overhanging branch can block a high camera and leave
            # a low one clear. Test each actual elevation independently.
            for extra_height in (1.8, 4.0):
                if base + extra_height > z + 0.3:
                    yield replace(alternative, eye=np.r_[xy, base + extra_height])

    def _lifts(self, shot, targets, terrain):
        floor = shot.eye[2]
        if shot.blocked_rays:
            floor = _clearance(shot.eye[:2], targets, terrain, floor)
        limit = _base(shot.ground_z, shot.targets[2, 2] - TARGET_HEIGHT, shot.offset) + 4.0
        previous = shot.eye[2]
        for rise in (0.0, 0.7, 1.5, 2.5, 4.0):
            height = min(limit, max(floor, shot.eye[2] + rise))
            if height >= floor and height > previous + 0.001:
                yield replace(shot, eye=np.r_[shot.eye[:2], height], blocked_rays=0)
                previous = height

    def trace(self, shot):
        targets, distance = self.spline.sample(shot)
        mask = self.mesh.blocked(shot.eye, probes(shot.eye, targets))
        return View(shot, mask, distance, metrics(mask))

    def improve(self, original):
        if original.risk < 10:
            return original
        shot = original.shot
        targets, _ = self.spline.sample(shot)
        terrain, props, edges = self._near(targets)
        lifts = self._lifts(shot, targets, terrain)
        alternatives = self._alternatives(shot, targets, terrain, props, edges)

        def score(view):
            # Prefer a lower bank-side view over a high crane position.
            # A single blade of grass need not move the tripod across the road.
            b = view.shot
            height = b.eye[2] - b.ground_z
            motion = np.linalg.norm(b.eye[:2] - shot.eye[:2])
            return (
                view.risk
                + 0.12 * motion
                + 1.5 * (b.offset * shot.offset < 0)
                + 1.65 * max(0.0, height - 6.4) ** 2
                + 0.45 * max(0.0, b.eye[2] - shot.eye[2])
            )

        best = original
        # Limit complete mesh tests per shot. Sparse probes can only
        # reject a proposal, never approve it.
        fine = self._alternatives(shot, targets, terrain, props, edges, sites=_fine_sites(shot))
        for index, b in enumerate(chain(lifts, islice(alternatives, 24), islice(fine, 30))):
            if (index >= 10 and best.risk < 16) or (index >= 28 and best.risk < 40):
                break
            if b.eye[2] - b.ground_z > max(9.6, shot.eye[2] - shot.ground_z):
                continue
            if index >= 4:
                short = self.mesh.blocked(b.eye, probes(b.eye, targets[::8]))
                if np.any(metrics(short)[:4] > original.counts[:4]):
                    continue
            candidate = self.trace(b)
            if (
                candidate.risk < original.risk
                and np.all(candidate.counts <= original.counts)
                and candidate.shot.blocked_rays <= original.shot.blocked_rays
                and score(candidate) < score(best)
            ):
                best = candidate
                if score(best) <= 4:
                    break
        return best

    def finish(self, view):
        """Try nearby ground on the same bank for residual centre or majority hits."""
        if not (view.counts[0] or view.counts[2]):
            return view
        shot = view.shot
        targets, _ = self.spline.sample(shot)
        options = self._alternatives(
            shot, targets, *self._near(targets), sites=_near_sites(shot, self.track), nearby=True
        )
        best = view
        for alt in options:
            if alt.eye[2] - alt.ground_z > max(9.6, shot.eye[2] - shot.ground_z):
                continue
            test = self.trace(alt)
            if test.risk < best.risk and np.all(test.counts <= view.counts):
                best = test
                if best.risk <= 3:
                    break
        return best

    def _resize(self, prior, shot, limit):
        """Recheck the full span whenever a cut changes."""
        targets, _ = self.spline.sample(shot)
        terrain, props, edges = self._near(targets)
        z = shot.eye[2]
        if (
            _clearance(shot.eye[:2], targets, edges, z) > z + 0.000001
            or _clearance(shot.eye[:2], targets, terrain, z) > z + 0.001
        ):
            return None
        scenery = _footprints(shot.eye[:2], targets, props, limit)
        if scenery is None:
            return None
        view = self.trace(self._focus(replace(shot, scenery_rays=scenery, blocked_rays=0)))
        return view if np.all(view.counts <= prior.counts) else None

    def _extend(self, prior, shot, limit):
        result = self._resize(prior, shot, limit)
        if result:
            return result
        # A shift can need both a later cut and a slight change of bank.
        # Never move the obstruction into the neighbouring view.
        targets, _ = self.spline.sample(shot)
        options = self._alternatives(replace(shot, scenery_rays=limit), targets, *self._near(targets))
        for alt in islice(options, 8):
            if alt.eye[2] - alt.ground_z <= max(9.6, prior.shot.eye[2] - prior.shot.ground_z):
                view = self.trace(alt)
                if np.all(view.counts <= prior.counts):
                    return view
        return None

    def recut(self, left, right, timing):
        """Only move a cut when the other bank can cover a problem at its boundary."""
        if left.shot.blocked_rays or right.shot.blocked_rays:
            return left, right
        original = left.shot.end
        gates = timing[0], timing[-1]
        if any(abs(original - gate) < 80.0 for gate in gates):
            return left, right
        best = (left, right)
        best_score = left.risk + right.risk
        for delta in _shifts(left, right):
            seam = original + delta
            if any(abs(seam - gate) < 80.0 for gate in gates):
                continue
            a = replace(left.shot, end=seam)
            b = replace(right.shot, start=seam)
            if not all(
                MIN_SHOT_M <= s.end - s.start <= MAX_SHOT_M
                and 0.22 <= (s.station - s.start) / (s.end - s.start) <= 0.78
                for s in (a, b)
            ):
                continue
            # This is the same road interval. Preserve the pair's
            # footprint warning budget, even if a tripod moves.
            budget = a.scenery_rays + b.scenery_rays
            if delta > 0:
                v = self._resize(right, b, b.scenery_rays)
                u = self._extend(left, a, budget - v.shot.scenery_rays) if v else None
            else:
                u = self._resize(left, a, a.scenery_rays)
                v = self._extend(right, b, budget - u.shot.scenery_rays) if u else None
            if u and v and u.risk + v.risk < best_score:
                best = u, v
                best_score = u.risk + v.risk
        return best


def _shifts(left, right):
    for view, sign in ((left, -1), (right, 1)):
        indices = np.flatnonzero(view.mask[:, 0] | (view.mask.sum(axis=1) >= 3))
        edge = view.distance[-1] if sign < 0 else view.distance[0]
        distances = np.abs(view.distance[indices] - edge)
        nearby = distances[distances <= 20.0]
        if len(nearby) >= 3:
            first = min(20, math.ceil(float(nearby.max())) + 1)
            for step in dict.fromkeys((first, 4.0, 8.0, 12.0, 16.0, 20.0)):
                yield sign * step


def _summary(views, timing):
    def counts(masks):
        scores = np.array([metrics(mask) for mask in masks])
        totals = scores.sum(axis=0)
        totals[-1] = scores[:, -1].max()
        return {
            **_counts(totals),
            "samples": sum(len(m) for m in masks),
            "affected": int(np.count_nonzero(scores[:, 0])),
        }

    before, timed, after = [], [], []
    for view in views:
        d = view.distance
        before.append(view.mask[d < timing[0]])
        timed.append(view.mask[(d >= timing[0]) & (d <= timing[-1])])
        after.append(view.mask[d > timing[-1]])
    return {
        "route": counts([v.mask for v in views]),
        "approach": counts(before),
        "timed": counts(timed),
        "runoff": counts(after),
    }


def refine(track, line, shots, scene, lines, volumes, ribbons, timing):
    check = _Review(track, line, scene, lines, volumes, ribbons)
    earlier = [check.trace(shot) for shot in shots]
    revised = [check.improve(view) for view in earlier]
    for i in range(len(revised) - 1):
        revised[i : i + 2] = check.recut(revised[i], revised[i + 1], timing)
    revised = [check.finish(view) for view in revised]
    gates = line.cuts([timing[0], timing[-1]])
    result = [v.shot for v in revised]
    report = {
        "version": 1,
        "method": "five-point-preview",
        "timing_m": gates.tolist(),
        "before": _summary(earlier, gates),
        "after": _summary(revised, gates),
        "changed_cuts": sum(int(a.start != b.start) for a, b in zip(shots, result, strict=True)),
        "moved": sum(
            int(not np.array_equal(a.eye[:2], b.eye[:2])) for a, b in zip(shots, result, strict=True)
        ),
        "lifted": sum(
            int(np.array_equal(a.eye[:2], b.eye[:2]) and b.eye[2] > a.eye[2] + 0.001)
            for a, b in zip(shots, result, strict=True)
        ),
        "shots": [v.record() for v in revised],
    }
    return result, report


def eligible(*, driver_trial, banked, window, showcase, key, obstacles):
    """Keep short windows, official editions, driver trials and banked layouts unchanged."""
    return not (
        driver_trial or banked or window or (showcase and key == showcase["key"]) or obstacles is None
    )


def review(
    raw,
    track,
    placements,
    shots,
    obstacles,
    timing,
    rows,
    outputs,
    progress,
    *,
    greece,
    forest,
    rail_boxes=(),
):
    from replay_cameras import plan
    from replay_clearance import verify
    from replay_scenery import read_scene
    from stagegen.extract.zen import Package

    progress("Checking replay cameras against the finished grass, trees and landmarks.")
    pk = Package(raw)
    line = ReplaySpline(pk, track)
    visibility = None
    if shots is None:
        # A full survey can have crowd dressing switched off. It still has
        # painted scenery, timing fixtures and a complete centre spline.
        shots = plan(track, placements, timing=timing, rail_boxes=rail_boxes)
        shots, visibility = verify(pk, track, placements, shots, [], [], rail_boxes=rail_boxes)
    cells = {path.rsplit("/", 1)[-1][:-5]: data for path, data, _, _ in outputs if path.endswith(".umap")}
    mesh, summary = read_scene(
        rows, cells.__getitem__, np.asarray(track.fit["origin_ue_m"]), greece=greece, forest=forest
    )
    lines = _SightLines(track, placements, rail_boxes)
    result, report = refine(track, line, shots, mesh, lines, *obstacles, timing)
    from replay_native import camera_details

    details = camera_details(result, track, np.asarray(track.fit["origin_ue_m"]), pk)
    for row, detail in zip(report["shots"], details, strict=True):
        row.update(detail)
    report["scene"] = summary()
    old = report["before"]["timed"]["centre"]
    new = report["after"]["timed"]["centre"]
    progress(f"Timed replay section: {old:,} centre samples at risk before fitting, {new:,} after.")
    return result, report, visibility


def retain_layout(audit):
    """Keep the frozen camera poses, but discard scores for a different painting or road."""
    replay = audit.get("replay_cameras") or {}
    prior = replay.get("coverage")
    if prior:
        details = ("eye_m", "offset_m", "keys_m", "lens_mm")
        shots = [{key: row[key] for key in details} for row in prior["shots"]]
        kept = {"version": prior["version"], "retained": True, "shots": shots}
        audit["replay_cameras"] = dict(replay, coverage=kept)
    return audit
