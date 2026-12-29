"""Prepare local scenery once, then send small camera-centred packets for the viewer."""

import numpy as np

RANGES = {"Grass": 165.0, "Rocks": 230.0, "Bushes": 360.0, "Trees": 800.0, "Structures": 1200.0}


def _inside(points, xy, distance):
    d = points[:, :2] - xy
    return np.einsum("ij,ij->i", d, d) <= distance * distance


def _dressing(layout, xy, distance):
    if not layout:
        return None
    result = {}
    for key in ("people", "marshals", "runners", "signs"):
        points = layout[key]
        result[key] = points[_inside(points, xy, distance)].tolist() if len(points) else []
    tape = layout["tape"]
    result["tape"] = []
    if len(tape):
        keep = _inside(tape[:, 0], xy, distance) | _inside(tape[:, 1], xy, distance)
        result["tape"] = tape[keep].tolist()
    return result


def _instances(positions, matrices):
    """The WebGL instance layout uses an origin, a size, three axes and a picking ID."""
    data = np.empty((len(positions), 14), dtype="<f4")
    data[:, :3] = positions
    size = np.linalg.norm(matrices[:, 0, :], axis=1)
    if np.any(size <= 0.0):
        raise ValueError("The saved replay contains an invalid model size.")
    data[:, 3] = size
    data[:, 4:13] = matrices.reshape(-1, 9) / size[:, None]
    data[:, 13] = 0.0  # No painting, highlighting or selection in this view.
    return data


class PreviewScene:
    def __init__(self, snapshot):
        from dressing_layout import read_layout
        from project import category
        from replay_scenery import read_instances

        p, axes, models, paths, wires = read_instances(
            snapshot.rows, snapshot.read, snapshot.origin, incremental=snapshot.incremental
        )
        self.token = snapshot.info["plan_id"]
        self.parts = []
        self.lines = []
        self.dressing = None
        for points, faces in wires.values():
            vertices = np.zeros((len(points), 8), dtype="<f4")
            vertices[:, :3] = points
            self.lines.append((vertices, faces.astype("<u4")))
        # Each model is loaded and textured once per review. Spatial selection
        # is independent of the editor's mutable spatial index.
        active = _instances(p, axes)
        order = np.argsort(models, kind="stable")
        first = np.r_[0, np.cumsum(np.bincount(models, minlength=len(paths)))]
        for i, path in enumerate(paths):
            if path in wires:
                continue
            ids = order[first[i] : first[i + 1]]
            self.parts.append((path, category(path), active[ids]))
        if snapshot.dressing:
            all_rows = read_layout(snapshot.dressing, snapshot.origin, snapshot.read)
            self.dressing = {
                key: np.asarray(all_rows[key]) for key in ("people", "runners", "marshals", "signs", "tape")
            }

    def packet(self, shot):
        from driver_preview import packet

        xy = np.asarray(shot["eye_m"][:2], np.float32)
        # Include both ends of a long pan, even for small ground-cover meshes.
        minimum = max(shot["end_m"] - shot["pass_m"], shot["pass_m"] - shot["start_m"]) + 30.0
        signals = []
        data = []
        for path, group, points in self.parts:
            take = _inside(points, xy, max(minimum, RANGES.get(group, 400.0)))
            if take.any():
                local = points[take]
                delta = local[:, :2] - xy
                order = np.argsort(np.einsum("ij,ij->i", delta, delta), kind="stable")
                data.append(local[order])
                signals.append({"path": path, "group": group, "count": len(local)})
        lines = []
        for vertices, indices in self.lines:
            if not _inside(vertices, xy, 440.0).any():
                continue
            lines.append({"vertices": len(vertices), "indices": indices.size})
            data.extend((vertices, indices))
        return packet(
            {
                "shot": shot["number"],
                "plan_id": self.token,
                "parts": signals,
                "wires": lines,
                "dressing": _dressing(self.dressing, xy, 360.0),
            },
            *data,
        )
