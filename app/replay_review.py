"""Read-only replay review of an identified, frozen Forward workflow."""

import hashlib
import json
import math
import threading
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
import workflow
from new_stage_install import _stem_role
from scene import fingerprint


def _require(condition, message="The replay no longer matches this saved build. Reopen Build & Install."):
    if not condition:
        raise ValueError(message)


def _stamp(path):
    _require(
        path.is_file() and not path.is_symlink(),
        "This build is no longer available. Rebuild the saved draft.",
    )
    state = path.stat()
    return state.st_ino, state.st_size, state.st_mtime_ns


def _checked(path, digest):
    with path.open("rb") as src:
        _require(hashlib.file_digest(src, "sha256").hexdigest() == digest)


def _source(identity):
    """A caller can select only a completed local workflow, never a path or package."""
    row = workflow.status(identity)
    plan = row.get("plan") or {}
    _require(
        row.get("id") == identity and row.get("status") in ("ready", "installed"),
        "Finish building this draft before reviewing its cameras.",
    )
    _require(
        plan.get("kind") == "contour-lidar-stage/1"
        and not plan.get("reverse")
        and not row.get("camber")
        and not row.get("base_content")
        and not row.get("target_stage")
        and not plan.get("camber_edits"),
        "Review cameras on a full Forward painting before making camber edits.",
    )
    stage = row["stage"]
    _require(plan["stage"] == stage and plan["painting_revision"] == row["revision"])
    workspace = Path(row.get("build_workspace", workflow.DATA)).resolve(strict=True)
    if workspace != workflow.DATA.resolve(strict=True):
        # An update can belong to a different installation workspace.
        from stage_management import registry

        owner = registry()["stages"].get(stage, {})
        _require(
            owner.get("state") == "installed"
            and Path(owner["workspace"]).resolve(strict=True) == workspace
            and Path(owner["owner"]).resolve(strict=True) == workspace / "engine-state" / "installed.json"
        )
    paint = [k for k, v in plan["container_roles"].items() if v == "paint"]
    _require(len(paint) == 1)
    stem = paint[0]
    _stem_role(stage, stem, "paint")
    folder = Path(row["folder"]).resolve()
    _require(
        folder.parent == (workspace / "builds").resolve()
        and folder.name == stage + "-" + identity
        and Path(plan["source"]).resolve() == folder
    )
    _require(fingerprint({k: v for k, v in plan.items() if k != "plan_id"})[:16] == plan["plan_id"])
    files = ["install-plan.json", "audit.json", stem + ".utoc", stem + ".ucas"]
    stamps = tuple(_stamp(folder / name) for name in files)
    _require(json.loads((folder / "install-plan.json").read_bytes()) == plan)
    with _lock:
        return _open(folder, stem, identity, row["draft_name"], plan["plan_id"], plan["audit_sha256"], stamps)


_lock = threading.Lock()


@lru_cache(1)
def _open(folder, stem, identity, name, token, digest, stamps):
    # Checksum the actual painting once per immutable build. Replacement,
    # cleanup and ordinary file edits invalidate the cached snapshot.
    raw = (folder / "audit.json").read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == digest)
    audit = json.loads(raw)
    plan = json.loads((folder / "install-plan.json").read_bytes())
    _require(
        plan["plan_id"] == token
        and plan["audit_sha256"] == digest
        and plan["build"] == audit["game_build"]
        and plan["stage"] == audit["stage"]
        and plan["project_revision"] == audit["revision"]
        and plan["painting_revision"] == audit["project_sha256"]
        and plan["container_roles"] == audit["container_roles"]
        and audit["level"] == plan["level"]
    )
    _require(
        not audit.get("reverse")
        and audit.get("new_stage")
        and not audit.get("camber")
        and not audit.get("test_window")
        and (audit.get("replay_cameras") or {}).get("cameras"),
        "This build has no automatic replay track. Build the full Forward draft to add cameras.",
    )
    for ext in (".utoc", ".ucas"):
        _checked(folder / (stem + ext), audit["file_hashes"][stem + ext])
    from stagegen.extract.iostore import Container

    file = Container(str(folder / (stem + ".utoc")))
    prefix = "acr/Content/Levels/" + audit["level"] + "/_Generated_/"
    hashes = audit["container_chunks"][stem]

    def read(key):
        path = prefix + key + ".umap"
        data = file.read(path)
        _require(hashlib.sha256(data).hexdigest() == hashes[path])
        return data

    snapshot = Snapshot(audit, read, identity, name, token)
    _require(
        stamps
        == tuple(
            _stamp(folder / key)
            for key in ("install-plan.json", "audit.json", stem + ".utoc", stem + ".ucas")
        )
    )
    return snapshot


def _sample(path, distances, at):
    return np.array([np.interp(at, distances, column) for column in path.T])


def _features(path, distances, a, b):
    """Signed total and largest change of heading over this camera's road interval."""
    sample = np.linspace(a, b, max(4, math.ceil((b - a) / 4) + 1))
    points = _sample(path, distances, sample)
    x, y, _ = np.diff(points, axis=1)
    heading = np.degrees(np.unwrap(np.arctan2(y, x)))
    return {
        "turn_deg": round(float(heading[-1] - heading[0]), 1),
        "sweep_deg": round(float(np.ptp(heading)), 1),
        "rise_m": round(float(points[2, -1] - points[2, 0]), 2),
    }


def _shots(layout, coverage, path, distances):
    rows = coverage.get("shots")
    result = []
    _require((not coverage and rows is None) or (isinstance(rows, list) and len(layout) == len(rows)))
    for index, native in enumerate(layout):
        start, _, middle, _, end = native["keys_m"]
        row = dict(
            native,
            number=index + 1,
            start_m=start,
            pass_m=middle,
            end_m=end,
            **_features(path, distances, start, end),
        )
        if rows is not None:
            saved = rows[index]
            _require(
                native["keys_m"] == saved["keys_m"]
                and native["lens_mm"] == saved["lens_mm"]
                and np.allclose(native["eye_m"], saved["eye_m"], atol=1.0e-6, rtol=0.0)
            )
            row["offset_m"] = saved["offset_m"]
            if not coverage.get("retained"):
                row.update(
                    {
                        k: saved[k]
                        for k in (
                            "height_m",
                            "review_m",
                            "events",
                            "samples",
                            "centre",
                            "probes",
                            "majority",
                            "all",
                            "longest_centre",
                            "footprint",
                            "terrain",
                        )
                    }
                )
        result.append(row)
    return result


def frame(shots, path, distances, at):
    from replay_native import SENSOR_WIDTH_MM, TARGET_HEIGHT

    _require(
        type(at) in (float, int) and math.isfinite(at) and 0.0 <= at <= shots[-1]["end_m"],
        "Choose a distance on this replay in metres from the start of the approach.",
    )
    # At a shared cut the next camera becomes active. The final endpoint
    # belongs to the last view.
    shot = next((s for s in shots if s["end_m"] > at), shots[-1])
    lens = float(np.interp(at, shot["keys_m"], shot["lens_mm"]))
    target = _sample(path, distances, at) + [0.0, 0.0, TARGET_HEIGHT]
    eye = shot["eye_m"]
    delta = target - eye
    return {
        "at_m": at,
        "shot": shot["number"],
        "eye_m": eye,
        "target_m": target.tolist(),
        "distance_m": float(np.linalg.norm(delta)),
        "lens_mm": lens,
        "horizontal_fov_deg": math.degrees(2 * math.atan(SENSOR_WIDTH_MM / (2 * lens))),
        "yaw_deg": math.degrees(math.atan2(delta[1], delta[0])),
        "pitch_deg": math.degrees(math.atan2(delta[2], math.hypot(*delta[:2]))),
    }


class Snapshot:
    def __init__(self, audit, read, identity, name, token):
        import replay_native as native
        from host import FORWARD
        from stagegen.extract.splines import read_spline_curve, sample_spline
        from stagegen.extract.zen import Package

        self.read = read
        self.origin = np.asarray(audit["native_world"]["origin_ue_m"])
        pk = Package(read(FORWARD))
        layout = native.camera_track(pk, self.origin)
        replay = audit["replay_cameras"]
        _require(len(layout) == replay["cameras"] and bool(layout))
        self.path = sample_spline(read_spline_curve(pk, "CenterSpline"), step_cm=50) / 100.0 - self.origin
        self.distances = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(self.path, axis=0), axis=1))]
        length = layout[-1]["keys_m"][-1]
        _require(
            abs(float(replay["spline_length_m"]) - length) < 0.02
            and abs(self.distances[-1] - length) < max(0.5, 0.0002 * length)
        )
        coverage = replay.get("coverage") or {}
        state = "retained" if coverage.get("retained") else "measured" if coverage else "unmeasured"
        self.shots = _shots(layout, coverage, self.path, self.distances)
        gates = audit.get("timing_gates_m") or audit.get("sector_stations_m")
        timing = coverage.get("timing_m") or ([gates[0], gates[-1]] if gates else None)
        horizon = audit.get("horizon") or {}
        widths = audit.get("road_appearance") or []
        self.info = {
            "format": "contour-replay/1",
            "id": identity,
            "plan_id": token,
            "stage": audit["stage"],
            "name": name,
            "revision": audit["revision"],
            "painting_revision": audit["project_sha256"],
            "game_build": audit["game_build"],
            "writer": replay["version"],
            "length_m": length,
            "target_height_m": native.TARGET_HEIGHT,
            "sensor_width_mm": native.SENSOR_WIDTH_MM,
            "timing_m": timing,
            "approximate_timing": "timing_m" not in coverage,
            "site_check": "projection",
            "shots": self.shots,
            "coverage": dict({k: v for k, v in coverage.items() if k != "shots"}, state=state),
            "surface": {
                "far_away": {"preset": horizon["preset"], "variation": horizon.get("variation", 0)}
                if horizon.get("preset")
                else None,
                "road_texture_width_m": widths[0].get("extra_width_per_side_m", 0.0) if widths else 0.0,
                "pavement": audit.get("road_surface") == "asphalt",
            },
            "omitted": len(audit.get("omitted_placement_ids", [])),
        }
        self.rows = audit.get("records", []) + audit.get("course_cells", [])
        self.dressing = audit.get("stage_dressing")
        self.incremental = bool(audit.get("incremental_deletion") or audit.get("incremental_edit"))
        self.scene_lock = threading.Lock()
        from replay_sites import annotate

        annotate(self)
        # A long painting can contain over a million ID strings. The
        # camera-centred reader needs the cell layout, not its edit history.
        fields = ("copy_id", "component", "mesh", "meshes", "instances")
        self.rows = [{k: row[k] for k in fields if k in row} for row in self.rows]

    @cached_property
    def checked(self):
        from replay_sites import scout

        return scout(self)

    @cached_property
    def scene(self):
        from replay_scene import PreviewScene

        return PreviewScene(self)

    def for_shot(self, number):
        _require(type(number) is int and 1 <= number <= len(self.shots), "Choose a shot in this build.")
        with self.scene_lock:
            return self.scene.packet(self.shots[number - 1])

    def line(self):
        from driver_preview import packet

        return packet(
            dict(self.info, points=len(self.distances)),
            np.column_stack((self.distances, self.path)).astype("<f4"),
        )


def review(identity, *, at_m=None, check_sites=False):
    _require(type(check_sites) is bool, "Use true or false for the landmark sight line check.")
    snap = _source(identity)
    target = {} if at_m is None else {"frame": frame(snap.shots, snap.path, snap.distances, at_m)}
    with snap.scene_lock:
        return dict(snap.checked if check_sites else snap.info, **target)


def packet_for(path, query):
    snap = _source(query["id"][0])
    _require(snap.info["plan_id"] == query["plan"][0])
    if path == "replay-line":
        return snap.line()
    if path == "replay-scene":
        return snap.for_shot(int(query["shot"][0]))
    raise ValueError("Unknown replay view.")
