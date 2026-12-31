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


def check_lane(lane, vertices, edge, position, axes, result):
    """Reserve the whole installed footprint, including the buried apron."""
    probes = np.vstack((vertices, edge))@axes+position
    if not np.isfinite(probes).all():
        raise ValueError("Invalid limestone face transform.")
    gaps = np.empty(len(probes))
    lane.offsets(probes, gaps=gaps)
    result["rock_lane_samples"] += len(probes)
    result["rock_lane_contacts"] += int(np.isfinite(gaps).sum())


def selected(matrices, flags):
    active = matrices[matrices[:, :3, :3].any(axis=(1, 2))]
    return active[np.fromiter(flags, bool, count=len(active))]


def inspect(stage):
    road = reader().RoadArchive(stage)
    road.verify_install(road.plan_id)
    return inspect_surface(road, road.plan_id)


def inspect_surface(road, plan_id):
    """Read identical scenery data from a verified package or an installation."""
    audit = road.audit
    horizon = audit.get("horizon") or {}
    if "road_stones" not in horizon or "rock_faces_m" not in horizon:
        raise ValueError("Choose an installed stage built with the new Desert Gravel fill.")

    from assets import native_mesh
    from camber_geometry import sections
    from camber_scenery import Ground, gravel_cells
    from gravel_banks import _support
    from desert_cells import active_components
    from desert_relief import _outline, wall_cells
    from ground_contact import LIMESTONE, LITTER, stone_contacts
    from gravel_marks import MARK, OUTCROP, projection
    from native_foliage import ROOT, find_instances
    from replay_scenery import _static
    from stagegen.extract.zen import Package

    archive = road.archive("paint")
    expected = audit["container_chunks"][road.stems["paint"]]
    prefix = "acr/Content/Levels/"+audit["level"]+"/_Generated_/"
    data = archive.read(road.forward)
    ground = Ground.visible(data, data)
    rows = [*audit["records"], *audit["course_cells"]]
    pebbles = gravel_cells(rows, verge=bool(horizon.get("verge_contact")))
    walls = wall_cells(rows)
    lane = _support(sections(data)[:1]) if walls else None
    result, litter, rocks = Counter(), Counter(), Counter()
    marks = {MARK: [], OUTCROP: []}
    for row in rows:
        key = row["copy_id"]
        overlay = row.get("component") == "DecalComponent"
        if key not in pebbles and key not in walls and not overlay:
            continue
        path = prefix+key+".umap"
        raw = archive.read(path)
        if sha256(raw).hexdigest() != expected[path]:
            raise ValueError("Installed scenery differs from the reviewed build at "+key)
        package = Package(raw)
        if overlay:
            material, position = projection(package, package.exports[1])
            if row["instances"] != 1 or material != row["mesh"] or not np.isfinite(position).all():
                raise ValueError("Invalid gravel projection at "+key)
            marks[material].append(row["station_m"])
            continue
        if key in walls:
            _, edge = _outline(walls[key], .025)
            position, axes = _static(package, 1, np.zeros(3))
            check_rim(ground, edge, position, axes, result)
            vertices = native_mesh(walls[key])["vertices"]/100.
            check_lane(lane, vertices, edge, position, axes, result)
            continue
        flags = iter(pebbles[key])
        mesh = row["mesh"]
        contacts = stone_contacts(mesh)
        category = litter if mesh in LITTER else rocks if mesh in LIMESTONE else result
        for index in active_components(package):
            body = package.export_bytes(package.exports[index])
            offset, count = find_instances(body)
            matrices = np.frombuffer(body, "<f8", count*16, offset).reshape(count, 4, 4)
            batch = selected(matrices, flags)
            if len(batch):
                check_stones(ground, batch, ROOT, contacts, category)
                if row.get("road_stones"):
                    result["lane_clusters"] += len(batch)
        if next(flags, None) is not None:
            raise ValueError("Mismatch between saved and active placements at "+key)
    if result["lane_clusters"] != horizon["road_stones"] or result["faces"] != len(horizon["rock_faces_m"]):
        raise ValueError("Incomplete installed surface readback.")
    issues = ("missing", "floating_stones", "off_surface_anchors", "exposed_edges", "rock_lane_contacts")
    passed = not any(group[k] for group in (result, litter, rocks) for k in issues)
    report = dict(stage=audit["stage"], title=audit["title"], plan=plan_id, counts=dict(result), passed=passed)
    for material, field in ((MARK, "tyre_marks_m"), (OUTCROP, "exposed_rocks_m")):
        if sorted(marks[material]) != sorted(horizon.get(field, [])):
            raise ValueError("Gravel projection stations disagree with the build.")
        report[field.removesuffix("_m")] = len(marks[material])
    if "cut_section" in horizon:
        from desert_cuttings import verify
        cap = verify(data, horizon["cut_section"])
        report["cliff_surface"] = cap
        report["passed"] &= not (cap["missing"] or cap["exposed"] or cap["lane_contacts"] or cap["collapsed_triangles"])
    if "gravel_bank_section" in horizon:
        from gravel_banks import test_rims
        checks = test_rims(data)
        report["gravel_banks"] = checks
        report["passed"] &= not (checks["missing"] or checks["exposed"] or checks["lane_contacts"])
    if horizon.get("verge_contact"):
        if "floating_stones" in litter:
            litter["unsupported_samples"] = litter.pop("floating_stones")
        report.update(litter=dict(litter), limestone=dict(rocks))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", help="Installed stage ID from inspect_stage.py --choose")
    report = inspect(parser.parse_args().stage)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
