"""Export placement statistics from the local Greece foliage research reports.

Keep counts, scale and spacing summaries, and separate sampled ground
distances. The export omits source positions, station numbers and geometry.
"""

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path


FORMAT = "contour-greece-soft-fill/1"
GAME_BUILD = "26756580"
BAND_BOUNDS = {
    "0-5": [0, 5],
    "5-10": [5, 10],
    "10-20": [10, 20],
    "20-40": [20, 40],
    "40-100": [40, 100],
    "100-250": [100, 250],
    "250-500": [250, 500],
    "500-1000": [500, 1000],
    "1000-2000": [1000, 2000],
    "2000-4000": [2000, 4000],
    "4000+": [4000, None],
}


def heading_class(degrees):
    if abs(degrees) < 10:
        return "gentle"
    return "bend" if abs(degrees) < 45 else "tight"


def load(path):
    contents = path.read_bytes()
    report = json.loads(contents)
    if str(report.get("build")) != GAME_BUILD or report.get("failures"):
        raise ValueError(f"{path.name} is not a complete report for build {GAME_BUILD}")
    return report, hashlib.sha256(contents).hexdigest()


def export(research, templates):
    inputs = {
        "near": research / "elatia-ground-distance-patterns-exact.json",
        "wide": research / "elatia-ground-distance-patterns-wide.json",
        "census": research / "elatia-full-ground-census.json",
        "scales": research / "elatia-instance-statistics.json",
        "templates": templates,
    }
    reports = {}
    digests = {}
    for name, path in inputs.items():
        reports[name], digests[path.name] = load(path)
    near = reports["near"]
    wide = reports["wide"]
    if near["coverage_fraction"] < 0.8:
        raise ValueError("Insufficient near-road ground samples")

    samples = defaultdict(list)
    for report in (near, wide):
        for source in report["accepted_samples"]:
            distance = float(source["ground_distance_m"])
            degrees = float(source["turn_40m_degrees"])
            side = source["side"]
            if not math.isfinite(distance) or distance < 0 or not math.isfinite(degrees) or side not in ("left", "right"):
                raise ValueError("Invalid ground-distance observation")
            samples[source["mesh"]].append([side, heading_class(degrees), distance])

    assets = {}
    for mesh in near["assets"]:
        statistics = reports["scales"]["assets"].get(mesh, {})
        scale = statistics.get("scale_proxy", {})
        if not 0.05 <= scale.get("median", 0) <= 10:
            continue
        assets[mesh] = {
            "scale_proxy": {key: scale.get(key, scale["median"]) for key in ("p10", "median", "p90")},
            "nearest_xy_m": statistics.get("same_mesh_nearest_xy_m", {}).get("median", 2.0),
            "samples": samples[mesh],
        }

    blocks = []
    for template in reports["templates"]["templates"]:
        counts = reports["census"]["blocks_25m"].get(str(template["bin"]))
        if not counts:
            continue
        degrees = float(template["heading_change_deg"])
        if not math.isfinite(degrees) or template["class"] not in ("gentle", "bend", "tight"):
            raise ValueError("Invalid composition class")
        rows = []
        for key, count in counts.items():
            mesh, side, band = key.rsplit("|", 2)
            if side not in ("left", "right") or band not in BAND_BOUNDS or type(count) is not int or count < 0:
                raise ValueError("Invalid composition count")
            if mesh in assets and count:
                rows.append([mesh, side, band, count])
        blocks.append({
            "class": template["class"],
            "turn_sign": (degrees > 0) - (degrees < 0),
            "counts": rows,
        })

    if not assets or any(not any(block["class"] == label for block in blocks) for label in ("gentle", "bend")):
        raise ValueError("The census needs eligible assets and gentle and bend compositions")
    return {
        "format": FORMAT,
        "game_build": GAME_BUILD,
        "band_bounds": BAND_BOUNDS,
        "assets": assets,
        "blocks": blocks,
        "source": {
            "inputs_sha256": digests,
            "near_ground_samples": near["valid_profiles"],
            "wide_ground_samples": wide["valid_profiles"],
            "census_summary": reports["census"]["counts"],
            "considered_templates": len(reports["templates"]["templates"]),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research", type=Path, help="Directory containing the four local Elatia research reports")
    parser.add_argument("templates", type=Path, help="source-composition-templates.json from the Hafren study")
    parser.add_argument("output", type=Path, help="New profile.json.gz path")
    args = parser.parse_args()
    profile = export(args.research, args.templates)
    raw = json.dumps(profile, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    with args.output.open("xb") as target:
        target.write(compressed)
    print(f"{len(profile['assets'])} assets, {len(profile['blocks'])} compositions")
    print(f"SHA-256 {hashlib.sha256(compressed).hexdigest()}")


if __name__ == "__main__":
    main()
