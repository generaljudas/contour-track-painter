"""Sample the installed road in driving order, including both timing lines."""
import math
import sys
from pathlib import Path

import numpy as np

# One optical centre and a little overlap between successive quadrants.
SWEEP = {"ahead": 0, "right": 90, "behind": 180, "left": -90}
VIEWS = {
    # height, distance back, pitch relative to grade, horizontal FOV
    "road": (2.5, 4, -11, 82),
    "wide": (6, 8, -26, 78),
    "gravel": (1.35, 2, -19, 75),
    "driver": (1.35, 2, -3, 82),
    "ridge": (4.5, 6, -6, 82),
    **{view: (4.5, 0, -6, 96) for view in SWEEP},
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
            if view in SWEEP:
                grade = 0.
                yaw = (yaw+SWEEP[view]+180) % 360 - 180
            p[2] += height
            shots.append(dict(metres=mark, view=view,
                              pose=[*list(p * 100), pitch + grade, yaw, fov]))
    return shots


def reader():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
    import project  # Configure the engine before importing the installed reader.
    import camber
    return camber


def installed(stage, step, views, extra):
    p = reader().RoadArchive(stage)
    p.verify_install(p.plan_id)
    rows, distances = p.road()
    shots = plan(rows[:, 9], distances, p.gates, step, views, extra)
    info = dict(title=p.audit["title"], level=p.audit["level"], stage=stage,
                plan=p.plan_id, length=p.gates[-1] - p.gates[0], shots=shots)
    return info, p.mods.parents[2] / "Binaries" / "Win64"
