"""Check an installed Desert Gravel surface without starting the game."""
import argparse
from collections import Counter
from hashlib import sha256
import json

import numpy as np

from route import reader


def check_stones(ground, matrices, origin, contacts, result):
    """Test only active, generated clusters against the final visible faces."""
    anchors = (matrices[:, 3, :3]+origin)/100.
    samples = contacts@matrices[:, :3, :3]+anchors[:, None, :]
    gaps = np.empty(samples.shape[:2])
    error = np.empty(len(anchors))
    ground.offsets(anchors, gaps=error)
    ground.offsets(samples.reshape(-1, 3), gaps=gaps.ravel())
    result["clusters"] += len(anchors)
    result["contact_samples"] += gaps.size
    result["missing"] += int((~np.isfinite(gaps)).sum()+(~np.isfinite(error)).sum())
    result["floating_stones"] += int((gaps > .0040001).sum())
    result["off_surface_anchors"] += int((np.abs(error) > .0001).sum())
    if np.isfinite(gaps).any():
        result["max_gap_mm"] = max(result["max_gap_mm"], round(float(np.nanmax(gaps))*1000., 4))


def check_rim(ground, edge, position, axes, result):
    points = edge@axes+position
    gaps = np.empty(len(points))
    ground.offsets(points, gaps=gaps)
    result["faces"] += 1
    result["rim_samples"] += len(points)
    result["missing"] += int((~np.isfinite(gaps)).sum())
    result["exposed_edges"] += int((gaps >= 0.).sum())
    if np.isfinite(gaps).any():
        buried = round(-float(np.nanmax(gaps))*1000., 2)
        result["min_rim_depth_mm"] = min(result.get("min_rim_depth_mm", buried), buried)


def selected(matrices, flags):
    active = matrices[matrices[:, :3, :3].any(axis=(1, 2))]
    return active[np.fromiter(flags, bool, count=len(active))]


def inspect(stage):
    road = reader().RoadArchive(stage)
    road.verify_install(road.plan_id)
    audit = road.audit
    horizon = audit.get("horizon") or {}
    if "road_stones" not in horizon or "rock_faces_m" not in horizon:
        raise ValueError("Choose an installed stage built with the new Desert Gravel fill.")

    from camber_scenery import Ground, gravel_cells
    from desert_cells import active_components
    from desert_relief import _outline, wall_cells
    from ground_contact import stone_contacts
    from native_foliage import ROOT, find_instances
    from replay_scenery import _static
    from stagegen.extract.zen import Package

    archive = road.archive("paint")
    expected = audit["container_chunks"][road.stems["paint"]]
    prefix = "acr/Content/Levels/"+audit["level"]+"/_Generated_/"
    data = archive.read(road.forward)
    ground = Ground.visible(data, data)
    rows = [*audit["records"], *audit["course_cells"]]
    pebbles, walls = gravel_cells(rows), wall_cells(rows)
    result = Counter()
    for row in rows:
        key = row["copy_id"]
        if key not in pebbles and key not in walls:
            continue
        path = prefix+key+".umap"
        raw = archive.read(path)
        if sha256(raw).hexdigest() != expected[path]:
            raise ValueError("Installed scenery differs from the reviewed build at "+key)
        package = Package(raw)
        if key in walls:
            _, edge = _outline(walls[key], .025)
            position, axes = _static(package, 1, np.zeros(3))
            check_rim(ground, edge, position, axes, result)
            continue
        flags = iter(pebbles[key])
        contacts = stone_contacts(row["mesh"])
        for index in active_components(package):
            body = package.export_bytes(package.exports[index])
            offset, count = find_instances(body)
            matrices = np.frombuffer(body, "<f8", count*16, offset).reshape(count, 4, 4)
            batch = selected(matrices, flags)
            if len(batch):
                check_stones(ground, batch, ROOT, contacts, result)
                if row.get("road_stones"):
                    result["lane_clusters"] += len(batch)
        if next(flags, None) is not None:
            raise ValueError("Mismatch between saved and active placements at "+key)
    if result["lane_clusters"] != horizon["road_stones"] or result["faces"] != len(horizon["rock_faces_m"]):
        raise ValueError("Incomplete installed surface readback.")
    passed = not any(result[k] for k in ("missing", "floating_stones", "off_surface_anchors", "exposed_edges"))
    return dict(stage=stage, title=audit["title"], plan=road.plan_id, counts=dict(result), passed=passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", help="Installed stage ID from inspect_stage.py --choose")
    report = inspect(parser.parse_args().stage)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
