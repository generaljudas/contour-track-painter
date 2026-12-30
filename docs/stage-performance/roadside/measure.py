"""Compare forward and reverse roadside scenery budgets from local coordinate surveys."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
RADII = (40, 150, 640)
WORLDS = (
    "MonteCarloS1Bollene",
    "MonteCarloS2Sisteron",
    "GreeceS3Elatia",
    "WalesS4HafrenSouth",
    "Habal",
    "Habal2",
    "Habal4",
    "Hairpin",
)


def rows(path):
    with path.open(encoding="utf8", newline="") as stream:
        return {row["key"]: row for row in csv.DictReader(stream)}


def sizes(path):
    with path.open(encoding="utf8", newline="") as stream:
        return {
            row["asset"]: tuple(map(int, row["triangles"].split(" / ")))
            for row in csv.DictReader(stream)
            if row["triangles"]
        }


def read(info, path, dims, meshes, expected=None):
    groups = info["components"]
    with np.load(path, allow_pickle=False) as arrays:
        route, xyz, scale = (arrays[k].astype("float64") for k in ("route", "pts", "scale"))
    counts = np.array([row["live"] for row in groups], dtype=np.int32)
    if (
        not len(groups)
        or np.any(counts < 1)
        or xyz.shape != (counts.sum(), 3)
        or route.ndim != 2
        or route.shape[1] != 3
        or len(route) < 2
        or scale.ndim != 2
        or scale.shape[0] != len(xyz)
        or scale.shape[1] < 3
        or not all(np.isfinite(x).all() for x in (route, xyz, scale))
    ):
        raise ValueError("Invalid route or normalized instance survey.")
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(route, axis=0), axis=1))]
    if expected is not None and (
        len(xyz) != int(expected["live"])
        or len(groups) != int(expected["groups"])
        or abs(s[-1] - float(expected["km"]) * 1000) > 1
    ):
        raise ValueError("The normalized instance survey differs from the published control.")
    owner = np.repeat(np.arange(len(groups), dtype=np.int32), counts)
    height = scale[:, 2] * np.array([dims[r["asset"]][2] for r in groups])[owner]
    woody = np.array([r["role"] == "TreeFolder" for r in groups])[owner]
    tall = woody & (height >= 6.0)
    low = height <= 1.5
    # Offset the pivot by half its measured local height as an approximate aim point.
    # Tilt, exact bounds, screen coverage and terrain occlusion are outside this model.
    centers = xyz.copy()
    centers[:, 2] += height * 0.5
    limit = (
        np.array(
            [r["end_cm"] if r.get("end_cm") not in ("", None, "written") else 0.0 for r in groups],
            dtype=float,
        )
        * 0.01
    )
    dynamic = np.array(
        [r.get("dynamic") in (0, "0", "0.0") or r.get("cast") in (0, "0", "0.0") for r in groups]
    )
    chains = [meshes.get(r["asset"]) for r in groups]
    missing = sorted({r["asset"] for r, chain in zip(groups, chains, strict=True) if chain is None})
    values = np.array(
        [
            [chain[min(i, len(chain) - 1)] for i in (0, 1, 2)] + [chain[-1]] if chain else [0, 0, 0, 0]
            for chain in chains
        ],
        dtype=np.int64,
    )
    return route, s, centers, owner, height, tall, low, limit, dynamic, values, missing


def samples(route, distance, step):
    """Uniform arc-length stations with a local 20 m forward axis and the opposite view."""

    def point(t):
        return np.array([np.interp(t, distance, route[:, i]) for i in range(3)])

    for station in np.arange(step * 0.5, distance[-1] - 10.0, step):
        center = point(station)
        delta = point(station + 10) - point(max(0.0, station - 10.0))
        delta /= np.linalg.norm(delta)
        right = np.r_[-delta[1], delta[0], 0.0]
        right /= np.linalg.norm(right)
        up = np.cross(delta, right)
        yield center, delta, right, up


def summary(values):
    return {
        "p50": round(float(np.percentile(values, 50)), 2),
        "p95": round(float(np.percentile(values, 95)), 2),
    }


def view(key, layout, step=100.0):
    route, distance, xyz, owners, height, tall, low, end, off, triangles, missing = layout
    spatial = cKDTree(xyz)
    values = defaultdict(list)
    for center, front, right, up in samples(route, distance, step):
        eye = center + (0.0, 0.0, 1.6)
        found = np.array(spatial.query_ball_point(eye, RADII[-1]), dtype=np.int32)
        relative = xyz[found] - eye
        groups = owners[found]
        lengths = np.linalg.norm(relative, axis=1)
        depth = relative @ front
        right_dist = np.abs(relative @ right)
        up_dist = np.abs(relative @ up)
        passes_end = (end[groups] <= 0) | (lengths <= end[groups])
        for direction in (1.0, -1.0):
            z = depth * direction
            in_view = (z > 0) & (right_dist <= z) & (up_dist <= z * 9 / 16)
            for radius in RADII:
                visible = in_view & (lengths <= radius)
                eligible = visible & passes_end
                ids = found[eligible]
                g = groups[eligible]
                # The hypothetical detail policy uses projected height at 1920x1080 / 90 deg HFOV.
                apparent = height[ids] * 960.0 / z[eligible]
                count = triangles[g]
                lod = (apparent < 96).astype(np.intp) + (apparent < 24).astype(np.intp)
                modeled = count[np.arange(len(g)), lod]
                stats = {
                    "origins": eligible.sum(),
                    "before_ends": visible.sum(),
                    "groups": len(np.unique(g)),
                    "tall": tall[ids].sum(),
                    "short": low[ids].sum(),
                    "shadow_disabled": off[g].sum(),
                    "cheap_tall": ((count[:, -1] <= 12) & (count[:, -1] > 0) & tall[ids]).sum(),
                    "top_triangles": count[:, 0].sum(),
                    "last_triangles": count[:, -1].sum(),
                    "model_triangles": modeled.sum(),
                    "tall_triangles_initial": count[tall[ids], 0].sum(),
                    "tall_triangles_model": modeled[tall[ids]].sum(),
                    "tall_small_on_screen": ((apparent < 24) & tall[ids]).sum(),
                    "no_mesh_count": (count[:, 0] == 0).sum(),
                }
                for name, value in stats.items():
                    values[radius, name].append(int(value))
    if missing:
        print(key, "mesh chains absent:", ", ".join(missing), flush=True)
    return [
        dict(
            key=key,
            radius_m=radius,
            views=len(values[radius, "origins"]),
            **{f"{k}_{p}": v for (r, k), vs in values.items() if r == radius for p, v in summary(vs).items()},
        )
        for radius in RADII
    ]


def archive_load(norm, meshes):
    doc = json.loads((norm / "archive.json").read_bytes())
    return doc, read(doc, norm / "archive.npz", doc["dimensions"], meshes)


def packing(key, doc, layout, step=25.0):
    groups = doc["components"]
    route, distance, *_ = layout
    grid = np.array([r["grid"][:3] for r in groups])
    ext = doc["grid_half_m"]
    radius = doc["grid_radius_m"]
    payload = np.array([r["package_bytes"] for r in groups], dtype=np.int64)
    report = {
        name: sum(r[field] for r in groups)
        for name, field in (
            ("live", "live"),
            ("slots", "slots"),
            ("leaves", "leaves"),
            ("nodes", "nodes"),
            ("bytes", "package_bytes"),
            ("active_component_bytes", "component_bytes"),
            ("other_exports_bytes", "other_exports_bytes"),
            ("header_bytes", "header_bytes"),
        )
    }
    total = len(groups)
    report.update(
        key=key,
        groups=total,
        pinned=int(grid[:, 2].sum()),
        one_package_groups=sum(r["live"] == 1 for r in groups),
        boxes=len({(r["grid"][3], r["grid"][4]) for r in groups}),
    )
    values = defaultdict(list)
    pack_counts = {capacity: [] for capacity in (1, 4, 8, 16)}
    all_keys = [(r["grid"][3], r["grid"][4]) for r in groups]
    prev = None
    for center, _, _, _ in samples(route, distance, step):
        delta = np.maximum(0.0, np.abs(grid[:, :2] - center[:2]) - ext)
        mask = (np.einsum("ij,ij->i", delta, delta) <= radius**2) | grid[:, 2].astype(bool)
        entry = defaultdict(int)
        for keep, cell in zip(mask, all_keys, strict=True):
            if keep:
                entry[cell] += 1
        for capacity, counts in pack_counts.items():
            counts.append(sum((n + capacity - 1) // capacity for n in entry.values()))
        values["selected"].append(mask.sum())
        values["selected_bytes"].append(payload[mask].sum())
        values["selected_boxes"].append(len(entry))
        if prev is not None:
            values["entries"].append(np.count_nonzero(mask & ~prev))
        prev = mask
    report["stations"] = len(values["selected"])
    report.update({f"{k}_{p}": v for k, items in values.items() for p, v in summary(items).items()})
    report["entries_max"] = int(max(values["entries"], default=0))
    groups_at_box = defaultdict(int)
    for cell in all_keys:
        groups_at_box[cell] += 1
    trials = [
        dict(
            key=key,
            per_package=capacity,
            groups=total,
            boxes=len(groups_at_box),
            packages=sum((n + capacity - 1) // capacity for n in groups_at_box.values()),
            views=len(counts),
            **summary(counts),
        )
        for capacity, counts in pack_counts.items()
    ]
    return report, trials


def save(file, data):
    with file.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, data[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def main(args):
    meshes = sizes(HERE.parent / "mesh-buffers.csv")
    world_reference = rows(HERE.parent / "worlds.csv")
    dimensions = json.loads((args.survey / "dimensions.json").read_bytes())
    all_views, storage, packing_trials = [], [], []
    for key in WORLDS:
        print(key, flush=True)
        doc = json.loads((args.survey / (key + ".json")).read_bytes())
        if world_reference[key]["source"] == "ACR" and doc.get("frame") != "world-v2":
            raise ValueError("Stock positions require the corrected measurement frame.")
        all_views.extend(
            view(key, read(doc, args.survey / (key + ".npz"), dimensions, meshes, world_reference[key]))
        )
    seen = set(WORLDS)
    for label, source in args.archive:
        if label in seen or not label.replace("-", "").isalnum():
            raise ValueError("Use a unique short label for each measured archive.")
        seen.add(label)
        print(label, flush=True)
        doc, layout = archive_load(Path(source), meshes)
        all_views.extend(view(label, layout))
        recorded, trials = packing(label, doc, layout)
        storage.append(recorded)
        packing_trials.extend(trials)
    args.output.mkdir(parents=True)
    save(args.output / "views.csv", all_views)
    if storage:
        save(args.output / "storage.csv", storage)
        save(args.output / "packing.csv", packing_trials)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("survey", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--archive", action="append", default=[], nargs=2, metavar=("LABEL", "DIRECTORY"))
    main(cli.parse_args())
