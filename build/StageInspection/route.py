"""Sample the installed road in driving order, including both timing lines."""
import math
import sys
from pathlib import Path

import numpy as np

# One optical centre and a little overlap between successive quadrants.
SWEEP = {"ahead": 0, "right": 90, "behind": 180, "left": -90}
OBLIQUE = {"cut-left": -39., "cut-right": 39., "valley-left": -51., "valley-right": 51.}
MAX_REVIEW = 24
VIEWS = {
    # height, distance back, pitch relative to grade, horizontal FOV
    "road": (2.5, 4, -11, 82),
    "wide": (6, 8, -26, 78),
    "gravel": (1.35, 2, -19, 75),
    "driver": (1.35, 2, -3, 82),
    "ridge": (4.5, 6, -6, 82),
    **{view: (4.5, 0, -6, 96) for view in SWEEP},
    **{view: (4.5, 6, -10, 74) if view.startswith("cut") else (4.5, 6, -7.5, 77) for view in OBLIQUE},
}


def stations(length, step, extra=()):
    if not (math.isfinite(length) and length > 0 and math.isfinite(step) and step > 0):
        raise ValueError("Expected positive, finite distances in metres.")
    if length / step > 2000:
        raise ValueError("Choose a wider spacing (maximum 2,001 regular views).")
    if any(not 0 <= mark <= length for mark in extra):
        raise ValueError("Extra station outside timing.")
    return sorted({*(i * step for i in range(math.ceil(length / step))), length, *extra})


def plan(points, distances, gates, step, views, extra=()):
    start, finish = gates[0], gates[-1]
    if (not distances[0] <= start < finish <= distances[-1] or
            not np.isfinite(points).all() or not (np.diff(distances) > 0).all()):
        raise ValueError("Road does not cover the timing gates.")

    def at(d):
        return np.array([np.interp(d, distances, column) for column in points.T])

    shots = []
    for mark in stations(finish - start, step, extra):
        for view in views:
            height, setback, pitch, fov = VIEWS[view]
            # The stationary grid car can obstruct the low lens at the start.
            if mark == 0 and view == "gravel":
                setback = -4
            s = max(distances[0], start + mark - setback)
            p = at(s)
            dx, dy, dz = at(s + 8) - p
            grade = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
            yaw = math.degrees(math.atan2(dy, dx))
            if view in SWEEP or view in OBLIQUE:
                grade = 0.
                yaw = (yaw+(SWEEP[view] if view in SWEEP else OBLIQUE[view])+180) % 360 - 180
            p[2] += height
            shots.append(dict(metres=mark, view=view,
                              pose=[*list(p * 100), pitch + grade, yaw, fov]))
    return shots


def reader():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
    import project  # Configure the engine before importing the installed reader.
    import camber
    return camber


def desert_points(points, distances, gates, horizon):
    """Choose installed features, fitted banks where available and a full skyline sweep."""
    if "tyre_marks_m" not in horizon or "rock_faces_m" not in horizon:
        raise ValueError("This build has no Desert Gravel review stations.")
    start, end = gates[0], gates[-1]
    length = end-start
    chosen = []

    def add(samples, fallback, name, views):
        # Rank candidates, preferring previously unvisited parts of the road.
        marks = [round(s-start, 3) for s in samples if start < s < end]
        if not marks:
            marks = [round(fallback*length, 3)]
            name = "Road sample"
        margin = min(length/12., 55.)

        def space(mark):
            return min([margin]+[abs(mark-old) for old, _, _ in chosen])

        mark = max(marks, key=space)
        for view in views:
            if not any(view == angle and abs(mark-d) < .001 for d, angle, _ in chosen):
                chosen.append((mark, view, name))

    # Saved stations include the untimed run-in. Approach the detail so that
    # even a low lens has room to see its transition into the gravel.
    tyre = np.asarray(horizon["tyre_marks_m"])
    order = sorted(tyre, key=lambda s: -np.count_nonzero(abs(tyre-s) < 23.))
    add((s-4.5 for s in order), .19, "Wheel wear", ["driver", "gravel"])
    banks = sorted(horizon.get("gravel_banks_m", []), key=lambda r: r[0]-r[1])
    add((a+min((b-a)*.37, 10.) for a, b, _ in banks), .39, "Gravel shoulder", ["driver", "gravel"])
    add((s-9. for s in horizon["rock_faces_m"]), .61, "Limestone cut", ["driver"])
    add((s-5. for s in horizon.get("exposed_rocks_m", [])), .8, "Exposed rock", ["gravel"])
    # Upper cuts, when present, follow the low cuts in the build report.
    # Match the oblique angle to the rising side and approach the toe.
    runs = horizon.get("cut_runs_m", [])
    split = len(runs)-horizon.get("upper_cut_runs", 0)
    for name, faces in (("Rock bank", runs[:split]), ("Upper slope", runs[split:])):
        if faces:
            a, b, side = max(faces, key=lambda row: row[1]-row[0])
            mark = a+min(6., (b-a)*.12)
            views = ["driver", "cut-right" if side == 1 else "cut-left"]
            add([mark], .5, name, views)
    s = start+np.linspace(.05, .95, 201)*length
    h = np.interp(s, distances, points[:, 2])
    score = h-np.interp(np.minimum(s+120., end), distances, points[:, 2])+.25*(h-h.min())
    add(s[np.argsort(-score, kind="stable")], .5, "Ridge", SWEEP)
    return sorted(chosen, key=lambda row: row[0])


def review_plan(points, distances, gates, picks):
    shots = []
    length = gates[-1]-gates[0]
    for mark, view, label in picks:
        if view not in VIEWS:
            raise ValueError("Unknown review view.")
        # Always calculate the camera from the current installation. A saved
        # file may request timing distances and angles, never raw game poses.
        shot, = [s for s in plan(points, distances, gates, length, [view], [mark])
                 if s["metres"] == mark]
        if label:
            shot["feature"] = label
        shots.append(shot)
    return shots


def repeat_points(info, stage, gates):
    """Reuse the views of an earlier review after rebuilding the same stage."""
    length = gates[-1]-gates[0]
    if (info.get("stage") != stage or not math.isclose(info.get("length", -1.), length, abs_tol=.001)
            or not 0 < len(info.get("shots", [])) <= MAX_REVIEW):
        raise ValueError(f"Choose a review of the same stage and length with one to {MAX_REVIEW} views.")
    return [(float(s["metres"]), s["view"], s.get("feature", "")) for s in info["shots"]]


def installed(stage, step, views, extra, *, desert=False, repeat=None):
    p = reader().RoadArchive(stage)
    p.verify_install(p.plan_id)
    rows, distances = p.road()
    if desert or repeat is not None:
        picks = (desert_points(rows[:, 9], distances, p.gates, p.audit.get("horizon") or {})
                 if desert else repeat_points(repeat, stage, p.gates))
        shots = review_plan(rows[:, 9], distances, p.gates, picks)
    else:
        shots = plan(rows[:, 9], distances, p.gates, step, views, extra)
    info = dict(title=p.audit["title"], level=p.audit["level"], stage=stage,
                plan=p.plan_id, length=p.gates[-1] - p.gates[0], shots=shots)
    # Read the mounted build. The checkout used for inspection may be newer.
    writers = p.audit.get("writers") or {}
    horizon = p.audit.get("horizon") or {}
    if "forest_version" in horizon:
        info["forest_terrain"] = horizon["forest_version"]
        if "forest" in writers:
            info["forest_writer"] = writers["forest"]
    return info, p.mods.parents[2] / "Binaries" / "Win64"
