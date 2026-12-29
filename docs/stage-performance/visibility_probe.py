"""Compare actual camera tracks from two full offline Contour builds of the same painting."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from camera_probe import inspect_build

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import project
import replay_native as cameras
from horizon import FOREST_PRESET, uses_dunes
from host import FORWARD
from new_stage_install import _audit
from replay_cameras import TARGET_HEIGHT
from replay_scenery import read_scene
from stagegen.extract.iostore import Container
from stagegen.extract.splines import read_spline_curve, sample_spline
from stagegen.extract.zen import Package


def read_pair(before, after):
    if before.samefile(after):
        raise ValueError("Use two separate build folders.")
    a, b = map(inspect_build, (before, after))
    for key in (
        "stage",
        "level",
        "game_build",
        "project_sha256",
        "revision",
        "ground_cache_key",
        "stage_dressing",
        "native_world",
        "records",
        "course_cells",
        "container_roles",
        "sector_stations_m",
    ):
        if a[key] != b[key]:
            raise ValueError("Different inputs or generated scenery: " + key)
    if project.game().build != b["game_build"]:
        raise ValueError("Choose the same local ACR build that provided the original meshes.")
    for folder, audit in ((before, a), (after, b)):
        _audit(folder, audit)
    prefix = "acr/Content/Levels/" + b["level"] + "/_Generated_/"
    target = prefix + FORWARD + ".umap"
    for stem, role in b["container_roles"].items():
        old, new = (audit["container_chunks"][stem] for audit in (a, b))
        allowed = {target} if role == "paint" else set()
        if old.keys() != new.keys() or any(old[p] != new[p] for p in old.keys() - allowed):
            raise ValueError("Package differences extend beyond the replay cell.")
    (paint,) = (k for k, v in b["container_roles"].items() if v == "paint")
    files = [Container(str(folder / (paint + ".utoc"))) for folder in (before, after)]
    packages = [Package(file.read(target)) for file in files]
    owner, root, active, *_ = cameras._actor(packages[0])
    if cameras._actor(packages[1])[:3] != (owner, root, active):
        raise ValueError("This comparison requires the same camera inventory.")
    for first, next_ in zip(*(pk.exports for pk in packages), strict=True):
        if first.name != next_.name or first.outer != next_.outer:
            raise ValueError("Different replay exports.")
        if first.outer != owner and packages[0].export_bytes(first) != packages[1].export_bytes(next_):
            raise ValueError("An export outside the replay components changed.")
    coverage = b["replay_cameras"].get("coverage")
    if not coverage or coverage.get("retained"):
        raise ValueError("Use a complete, newly measured automatic layout for the second build.")
    origin = np.asarray(b["native_world"]["origin_ue_m"])
    layouts = [cameras.camera_track(package, origin) for package in packages]
    for actual, saved in zip(layouts[1], coverage["shots"], strict=True):
        np.testing.assert_allclose(actual["eye_m"], saved["eye_m"], rtol=0.0, atol=1.0e-6)
        for key in ("keys_m", "lens_mm"):
            np.testing.assert_array_equal(actual[key], saved[key])
    scene, counts = read_scene(
        b["records"] + b["course_cells"],
        lambda key: files[1].read(prefix + key + ".umap"),
        origin,
        greece=uses_dunes(b.get("horizon")),
        forest=(b.get("horizon") or {}).get("preset") == FOREST_PRESET,
    )
    path = sample_spline(read_spline_curve(packages[1], "CenterSpline"), step_cm=50) / 100 - origin
    path[:, 2] += TARGET_HEIGHT
    return layouts, path, coverage, scene, counts


def body_grid(path, timing):
    """Use midpoints and vehicle-relative targets withheld from the fit."""
    delta = np.diff(path, axis=0)
    distance = np.r_[0.0, np.cumsum(np.linalg.norm(delta, axis=1))]
    at = (distance[1:] + distance[:-1]) * 0.5
    take = (at >= timing[0]) & (at < timing[1])
    direction = delta[take, :2]
    direction /= np.linalg.norm(direction, axis=1, keepdims=True)
    x, y = direction.T
    forward = np.column_stack((x, y, np.zeros(len(x))))
    right = np.column_stack((-y, x, np.zeros(len(x))))
    centre = (path[1:] + path[:-1])[take] * 0.5
    lines = centre[:, None] + right[:, None] * np.array([-0.55, 0.0, 0.55])[None, :, None]
    offsets = [
        forward * i + right * j + [0.0, 0.0, z]
        for z in (-0.22, 0.20)
        for i in (-1.5, 1.5)
        for j in (-0.6, 0.6)
    ]
    offsets.append(np.zeros_like(forward) + [0.0, 0.0, 0.52])
    return at[take], lines[:, :, None] + np.stack(offsets, axis=1)[:, None]


def measure(scene, shots, distances, body):
    tests = []
    for shot in shots:
        start, end = shot["keys_m"][0], shot["keys_m"][-1]
        a, b = distances.searchsorted([start, end])
        if b > a:
            tests.append(scene.blocked(shot["eye_m"], body[a:b]))
    blocked = np.vstack(tests).sum(axis=2)
    if len(blocked) != len(distances):
        raise ValueError("Missing camera range.")
    return {
        "body_positions": blocked.size,
        "rays": blocked.size * 9,
        "intersections": int(blocked.sum()),
        "five_or_more": int((blocked >= 5).sum()),
        "five_or_more_by_line": (blocked >= 5).sum(axis=0).tolist(),
        "all_nine": int((blocked == 9).sum()),
    }


def compare(before, after):
    layouts, path, report, scene, counts = read_pair(before, after)
    distances, body = body_grid(path, report["timing_m"])
    pairs = [measure(scene, shots, distances, body) for shots in layouts]
    return {
        "cameras": len(layouts[1]),
        "stations": len(distances),
        "scene": counts(),
        "earlier": pairs[0],
        "updated": pairs[1],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.before, args.after), indent=2))
