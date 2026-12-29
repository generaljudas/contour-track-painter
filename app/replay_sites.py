"""Find possible landmark framing from the archived poses and the five lens keys.

These are shot-finding cues. Terrain, trees and the car can occlude a site.
The visible car, materials and exact tracking still need playback in ACR.
"""

import re
from collections import defaultdict

import numpy as np

_PATTERN = re.compile(
    r"-site1-[a-z][0-9a-f]{8}-(field|farm|power|timber|solar|cabin|house|hay)-[0-9a-f]{16}-"
)


def interests(snapshot):
    """Trace individual IDs, not group bounds shared with unrelated trees."""
    from landmark_assets import HARD
    from native_lines import COMPONENT
    from replay_scenery import read_instances

    rows, tags, excluded = [], [], []
    index = 0
    for row in snapshot.rows:
        base = index
        index += row["instances"] + (row["component"] == COMPONENT)
        ids = row.get("placement_ids", ())
        if not any("-site1-" in key for key in ids):
            continue
        labels = []
        paths = row.get("meshes") or [row["mesh"]] * len(ids)
        for path, key in zip(paths, ids, strict=True):
            match = _PATTERN.search(key)
            # Hay and other clearings also have hundreds of peripheral grasses.
            # Find the intended prop, not its transition back to the forest.
            if match and (match[1] == "field" or path in HARD):
                labels.append(match[0])
            else:
                labels.append(None)
        if not any(labels):
            continue
        excluded.extend(base + i for i, label in enumerate(labels) if label)
        rows.append(row)
        tags.extend(labels)
        if row["component"] == COMPONENT:
            tags.append(None)  # the wire mesh itself is already in survey space
    snapshot.site_instances = np.asarray(excluded, dtype=int)
    if not rows:
        return {}
    p, _, _, _, _ = read_instances(rows, snapshot.read, snapshot.origin, incremental=snapshot.incremental)
    sites = defaultdict(list)
    offset = 0
    for row in rows:
        count = row["instances"]
        bounds = np.asarray(row["bounds_cm"]) / 100.0 - snapshot.origin
        for i in range(offset, offset + count):
            name = tags[i]
            if name is None:
                continue
            kind = _PATTERN.search(name)[1]
            if kind == "power":
                # Framing the pole rather than a point in the middle of a span
                # also finds low shots that crop the tips of tall supports.
                for z in (1.5, 4.0, 7.0):
                    sites[name].append(p[i] + [0, 0, z])
            elif kind in ("farm", "house", "cabin", "solar") and count == 1:
                sites[name].append(bounds.mean(axis=0))
            else:
                sites[name].append(p[i] + [0, 0, 0.4 if kind in ("field", "hay") else 0.12])
        offset += count + (row["component"] == COMPONENT)
    return {name: np.stack(points) for name, points in sites.items()}


def suggest(shot, points, kind, path, distances, sensor, target_height, visible=None):
    """Prefer a prominent group in the outer two thirds, away from a pan or a cut."""
    eye = np.asarray(shot["eye_m"])
    radius = {"field": 145, "timber": 90, "hay": 115, "power": 185}.get(kind, 220)
    delta = points - eye
    gap = np.linalg.norm(delta, axis=1)
    local = gap < radius
    if not local.any():
        return
    delta, gap = delta[local], gap[local]
    start, end = shot["start_m"], shot["end_m"]
    sample = np.linspace(start, end, int(np.ceil(end - start)) + 1)[1:-1]
    if not len(sample):
        return
    targets = np.stack([np.interp(sample, distances, axis) for axis in path.T], axis=1)
    targets[:, 2] += target_height
    forward = targets - eye
    forward /= np.maximum(1.0e-9, np.linalg.norm(forward, axis=1, keepdims=True))
    x, y, _ = forward.T
    right = np.stack((-y, x, np.zeros_like(y)), axis=1)
    right /= np.maximum(1.0e-9, np.linalg.norm(right, axis=1, keepdims=True))
    up = np.cross(forward, right)
    lens = np.interp(sample, shot["keys_m"], shot["lens_mm"])
    depth = forward @ delta.T
    width = (sensor / (2 * lens))[:, None] * np.maximum(0.05, depth)
    u = (right @ delta.T) / width
    v = (up @ delta.T) / (width * (9 / 16))
    ok = (depth > 1) & (abs(u) <= 0.93) & (abs(v) <= 0.85)
    # A few blades at the edge of the picture do not establish a field.
    minimum = 10 if kind == "field" else 1
    if not (ok.sum(axis=1) >= minimum).any():
        return
    if visible is not None:
        possible = ok.any(axis=0)
        ok[:, possible] &= visible(eye, eye + delta[possible])
        if kind == "power":
            # Reject glimpses of an isolated foot or tip at the frame edge.
            minimum = 2
        if (ok.sum(axis=1) >= minimum).sum() < 3:
            return
    weight = np.maximum(0.0, 1 - 1.5 * abs(abs(u) - 0.52)) * (1 - 0.45 * abs(v))
    weight = np.where(ok, weight * np.clip(8.0 / width, 0.18, 1.0), 0)
    score = np.where(ok.sum(axis=1) >= minimum, weight.sum(axis=1), 0.0)
    # Avoid a fleeting sliver and prefer shots with room for an edit.
    duration = min(9, len(score))
    score *= np.convolve((score > 0).astype(float), np.ones(duration) / duration, "same")
    index = int(score.argmax())
    if score[index] < 0.12:
        return
    spot = int(weight[index].argmax())
    return {
        "kind": kind,
        "at_m": round(float(sample[index]), 2),
        "target_m": (eye + delta[spot]).round(3).tolist(),
        "side": "right" if u[index, spot] > 0 else "left",
        "distance_m": round(float(gap[spot]), 1),
    }


def annotate(snapshot):
    """Tag shots near the road and suggest distinct distances where a site projects into frame."""
    from scipy.spatial import cKDTree

    groups = snapshot.sites = interests(snapshot)
    if not groups:
        return
    index = cKDTree(snapshot.path[:, :2])
    for name, points in groups.items():
        kind = _PATTERN.search(name)[1]
        gaps, at = index.query(points[:, :2])
        nearby = snapshot.distances[at[gaps < 125]]
        for shot in snapshot.shots:
            if ((nearby >= shot["start_m"]) & (nearby < shot["end_m"])).any():
                shot["nearby"] = sorted(set(shot.get("nearby", ())) | {kind})
            cue = suggest(
                shot,
                points,
                kind,
                snapshot.path,
                snapshot.distances,
                snapshot.info["sensor_width_mm"],
                snapshot.info["target_height_m"],
            )
            if cue:
                shot.setdefault("sites", []).append(cue)
    for shot in snapshot.shots:
        if cues := shot.get("sites"):
            cues.sort(key=lambda cue: (cue["distance_m"], cue["at_m"]))


def scout(snapshot):
    """Optional second pass for shortlisting shots against the loaded local scene."""
    import project
    from replay_cameras import _eye_heights, _SightLines
    from replay_scenery import obstacles, read_instances

    info = snapshot.info
    shots = [dict(s, sites=[]) for s in snapshot.shots]
    result = dict(info, shots=shots, site_check="sightlines")
    if not snapshot.sites:
        return result
    track = project.track(info["stage"])
    if track.revision != info["revision"]:
        raise ValueError("Reopen the survey for this build before checking landmark sight lines.")
    terrain = _SightLines(track, [])
    p, axes, models, paths, wires = read_instances(
        snapshot.rows, snapshot.read, snapshot.origin, incremental=snapshot.incremental
    )
    # A sight line to the centre of a building should not be blocked by its
    # own front wall. Site props can still hide one another in the final view.
    remove = snapshot.site_instances
    keep = np.ones(len(p), dtype=bool)
    keep[remove] = False
    horizon = info["surface"]["far_away"]
    scene, _ = obstacles(
        p[keep],
        axes[keep],
        models[keep],
        paths,
        wires,
        greece=bool(horizon),
        forest=bool(horizon and horizon["preset"] == "forest_360"),
    )

    def visible(eye, targets):
        edges, _ = terrain.nearby(np.vstack((eye, targets)))
        # _eye_heights includes a 25 cm car clearance. This is an optical
        # check, so cancel the allowance at both ends.
        good = np.zeros(len(targets), dtype=bool)
        for i in range(0, len(targets), 48):
            group = targets[i : i + 48]
            good[i : i + 48] = _eye_heights(eye[:2], group + [0, 0, 0.25], edges) <= eye[2] + 0.25
        if good.any():
            good[good] = ~scene.blocked(eye, targets[good])
        return good

    for old, shot in zip(snapshot.shots, shots, strict=True):
        if not old.get("sites"):
            continue
        for name, points in snapshot.sites.items():
            kind = _PATTERN.search(name)[1]
            cue = suggest(
                shot,
                points,
                kind,
                snapshot.path,
                snapshot.distances,
                info["sensor_width_mm"],
                info["target_height_m"],
                visible,
            )
            if cue:
                shot["sites"].append(cue)
        shot["sites"].sort(key=lambda cue: (cue["distance_m"], cue["at_m"]))
    return result
