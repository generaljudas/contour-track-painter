"""Measure proposed line geometry against a real survey and local footprint profile, without ACR."""

import argparse
import json
import sys
from copy import copy
from pathlib import Path

import numpy as np
from networks import road_crossings
from scipy.spatial import cKDTree

APP = Path(__file__).resolve().parents[3] / "app"
sys.path[:0] = [str(APP), str(APP / "engine" / "tools")]
import landmark_assets
import landmark_probe
import landmarks
import power_lines
from ground_sampling import sample_heights
from landmark_sites import route_key
from scene import Ground


def measure(study, seed, lane, index):
    survey = copy(study.survey)
    track = survey.track
    survey.key = route_key(track, seed)
    spec = landmarks.options({"mode": "varied", "seed": seed, "families": ["power"]}, study.forest)
    groups, _ = landmarks.plan(survey, spec, study.forest, study.library, lambda _: None)
    prefix = landmarks.prefix(study.forest, False, False, spec)
    rows, _ = landmarks.blend([], groups, prefix)
    # Ignore labels, enumeration order and sub-millimetre noise when comparing layouts.
    poses = sorted([p["asset"], *(round(p[k], 4) for k in ("x", "y", "angle", "scale"))] for p in rows)
    geometry = landmark_probe.fingerprint(poses) if poses else None
    count = conductors = cross = long_cross = mixed = samples = triples = 0
    ground_gaps, verge_gaps, centre_gaps, distances = [], [], [], []
    for _, run in power_lines.connected(rows):
        poles = []
        for p in run:
            hit = track.ground.sample(p["x"], p["y"])
            if not hit:
                raise ValueError("A pole has no terrain support.")
            poles.append(power_lines.support(p, hit[0]))
        for a, b, span in zip(poles[:-1], poles[1:], power_lines.chain(poles), strict=True):
            count += 1
            conductors += len(span.paths)
            triples += int(len(span.paths) == 3)
            mixed += int(a["asset"] != b["asset"])
            distances.append(round(span.width, 3))
            gaps = [g - span.radius for path in span.paths for g in road_crossings(path, track.points, index)]
            if gaps:
                cross += 1
                long_cross += int(len(poles) > 2)
                centre_gaps.append(min(gaps))
            # Sample at <= 10 cm, including the joints and the far end. The planner
            # uses <= 50 cm. Use independently located supports and the actual lane.
            q = power_lines.samples(span, interval=0.1).reshape(-1, 3)
            samples += len(q)
            deck = sample_heights(lane, q[:, :2])
            gap = q[:, 2] - span.radius - np.fmax(deck, sample_heights(track.ground, q[:, :2]))
            corridor = np.isfinite(deck) | (
                survey.road.query(q[:, :2])[0] <= survey.edge + max(2.0, survey.verge) + 0.5
            )
            if not np.isfinite(gap).all():
                raise ValueError("A generated wire leaves surveyed ground.")
            ground_gaps.append(float(gap.min()))
            if corridor.any():
                verge_gaps.append(float(gap[corridor].min()))
    return {
        "style": study.style,
        "seed": seed,
        "layout": geometry,
        "sites": len(groups),
        "supports": len(rows),
        "spans": count,
        "wires": conductors,
        "triples": triples,
        "mixed": mixed,
        "crossings": cross,
        "extended_crossings": long_cross,
        "lengths_m": distances,
        "samples": samples,
        "gap_m": min(ground_gaps, default=None),
        "road_gap_m": min(verge_gaps, default=None),
        "centre_gap_m": min(centre_gaps, default=None),
    }


def check(path, profile, seeds):
    data = json.loads(path.read_bytes())
    rows = []
    for style in ("desert", "forest"):
        study = landmark_probe.Study(data, profile, style)
        track = study.survey.track
        lane = Ground(dict(track.road, terrain={"drive": track.road["driving_mesh"]}))
        road = track.points[:, :2]
        index = (cKDTree(road[:-1]), np.linalg.norm(np.diff(road, axis=0), axis=1).max())
        with landmark_assets.measured(study.boxes), power_lines.measured(study.sockets):
            for seed in seeds:
                r = measure(study, seed, lane, index)
                rows.append(dict(survey=study.survey_hash, **r))
        print(style, len(rows), flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("roads", type=Path, nargs="+")
    parser.add_argument("--seeds", type=int, default=32)
    args = parser.parse_args()
    if not 1 <= args.seeds <= 10000 or args.output.exists():
        parser.error("Choose 1 to 10000 seeds per survey and a new output file.")
    profile = json.loads(args.profile.read_bytes())
    if not profile.get("sockets"):
        parser.error("Measure a local profile with --power.")
    rows = [row for path in args.roads for row in check(path, profile, range(args.seeds))]
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(rows, out, allow_nan=False, separators=(",", ":"))
    for k in ("sites", "supports", "spans", "wires", "crossings", "samples"):
        print(k, sum(r[k] for r in rows))
    print("distinct nonempty layouts", len({r["layout"] for r in rows if r["layout"]}))
    for key, limit in [
        ("gap_m", power_lines.MIN_GAP),
        ("road_gap_m", power_lines.ROAD_GAP),
        ("centre_gap_m", power_lines.ROAD_GAP),
    ]:
        low = min((r[key] for r in rows if r[key] is not None), default=None)
        print(key, low)
        if low is not None and low < limit:
            raise ValueError("Closer sampling found a gap below the planning threshold on " + key)


if __name__ == "__main__":
    main()
