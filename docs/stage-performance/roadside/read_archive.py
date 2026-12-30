"""Read Contour foliage groups and streaming metadata from a local cooked archive."""

import argparse
import hashlib
import json
import os
import struct
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "app"))


def grid(main):
    from stagegen.build.wp_hash import GRID_FIELD_SIZES, read_grid
    from stagegen.extract.unversioned import Reader

    (export,) = (item for item in main.exports if item.name.startswith("WorldPartitionRuntimeSpatialHash_"))
    body = main.export_bytes(export)
    levels, _, _, offset = read_grid(body)
    radius = struct.unpack_from("<f", body, offset)[0] * 0.01
    reader = Reader(body, 8)
    fields = reader.header()
    if not {2, 3, 6} <= set(fields) or not 0 < radius <= 10_000:
        raise ValueError("Unsupported runtime grid.")
    size_offset = reader.p + sum(GRID_FIELD_SIZES[f] for f in fields if f < 2)
    (cell_size,) = struct.unpack_from("<i", body, size_offset)
    if cell_size != 35_000:
        raise ValueError("Expected the 350 m Contour grid.")
    return levels, radius


def grid_rows(main, records):
    """Verify cell ownership and measure only the actual current overlay packages."""
    from stagegen.build.wp_hash import CELLDATA_SIZES
    from stagegen.extract.unversioned import Reader

    levels, radius = grid(main)
    placements = {}
    for n, level in enumerate(levels):
        for coordinate, index in level.mapping:
            for ref in level.layer_cells[index]:
                placements.setdefault(main.exports[ref - 1].name, []).append((n, coordinate, ref - 1))
    metadata = {
        item.outer: item
        for item in main.exports
        if item.name.startswith("WorldPartitionRuntimeCellDataSpatialHash_")
    }
    rows = []
    for row in records:
        key = row["copy_id"]
        ((level, coordinate, index),) = placements[key]
        pinned = row.get("stream_with_route", False)
        if pinned and level != len(levels) - 1:
            raise ValueError("The pinned foliage is outside the gameplay level.")
        if not pinned and (level != 0 or coordinate != row.get("grid_coordinate")):
            raise ValueError("Grid placement does not match the audited cell.")
        body = main.export_bytes(metadata[index])
        reader = Reader(body)
        fields = {k: reader.raw(CELLDATA_SIZES[k]) for k in reader.header()}
        if pinned:
            xy = (0.0, 0.0)
        else:
            xy = np.array(struct.unpack_from("<2d", fields[0])) * 0.01
            if struct.unpack("<f", fields[1]) != (17_500.0,):
                raise ValueError("Unexpected Contour grid half width.")
        rows.append([*xy, pinned, level, coordinate])
    return rows, radius


def component(pk, row):
    """Accept the supported foliage layout only. Verify transforms against the cook audit."""
    import instance_bounds
    from native_foliage import ROOT, find_instances
    from stagegen.extract.unversioned import Reader

    entry = pk.exports[1]
    if len(pk.exports) != 48 or entry.outer != 37 or not entry.name.startswith("HISM_"):
        raise ValueError("Unsupported foliage component layout.")
    if row["mesh"] not in pk.imported_package_names():
        raise ValueError("Foliage mesh dependency differs from the audit.")
    data = pk.export_bytes(entry)
    start, slots = find_instances(data)
    order, _, _ = instance_bounds.layout(data, slots)
    if not np.array_equal(order, np.arange(slots)):
        raise ValueError("The foliage group uses the legacy slot order.")
    matrix = np.frombuffer(data, "<f8", slots * 16, start).reshape(-1, 4, 4)
    mask = (matrix[:, :3, :3] ** 2).sum(axis=(1, 2)) > 1.0e-10
    if (
        not np.isfinite(matrix).all()
        or int(mask.sum()) != row["instances"]
        or slots - mask.sum() != row["hidden_slots"]
    ):
        raise ValueError("Foliage counts differ from the audit.")
    active = matrix[mask]
    xyz = (active[:, 3, :3] + ROOT) * 0.01
    scale = np.linalg.norm(active[:, :3, :3], axis=2)
    reader = Reader(data)
    fields, zeros = reader.header_full()
    end, fade, lod_scale = None, None, None
    if {18, 20, 21} <= set(fields):
        lod_scale, fade, end = struct.unpack_from("<fii", data, reader.p + slots * 4 + 123)
        if not 0 <= fade <= end <= 120_000 or not 0.01 < lod_scale <= 8.0:
            raise ValueError("Unsupported written draw ranges.")
    row = {
        "asset": row["mesh"].split("/")[-1],
        "path": row["mesh"],
        "role": "TreeFolder" if "/Trees/" in row["mesh"] else "OtherFoliage",
        "live": len(xyz),
        "slots": slots,
        "nodes": row["cluster_nodes"],
        "leaves": slots,
        "package_bytes": len(pk.d),
        "component_bytes": len(data),
        "other_exports_bytes": (sum(entry.serial_size for entry in pk.exports) - len(data)),
        "fade_cm": fade,
        "end_cm": end,
        "lod_scale": lod_scale,
        "dynamic": 0 if 114 in zeros else None,
        "cast": 0 if 113 in zeros else None,
        "field": 0 if 119 in zeros else None,
        "wpo_cm": None,
    }
    row["header_bytes"] = len(pk.d) - row["component_bytes"] - row["other_exports_bytes"]
    return xyz, scale, row


def read(folder, dest):
    # Configure the bundled decoder before opening the first package.
    from project import game

    if game().build != "26756580":
        raise ValueError("Expected supported local stock assets.")
    from host import FORWARD
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_curve, sample_spline
    from stagegen.extract.zen import Package

    doc = json.loads((folder / "audit.json").read_bytes())
    if doc["game_build"] != "26756580" or doc["writers"].get("instance_bounds") != 3:
        raise ValueError("Expected a checked native Contour archive.")
    prefix = "acr/Content/Levels/" + doc["level"]
    (toc,) = (
        folder / name
        for name in doc["files"]
        if name.startswith("pakchunk99-ContourPaintLidar") and name.endswith(".utoc")
    )
    archive = Container(str(toc))

    def checked(path):
        raw = archive.read(path)
        if hashlib.sha256(raw).hexdigest() != doc["chunks"][path]:
            raise ValueError("The package changed since the build audit.")
        package = Package(raw)
        if package.name != "/Game" + path.removeprefix("acr/Content").removesuffix(".umap"):
            raise ValueError("The package name differs from its archive path.")
        return package

    main = checked(prefix + ".umap")
    forward = checked(prefix + "/_Generated_/" + FORWARD + ".umap")
    route = sample_spline(read_spline_curve(forward, "CenterSpline"), step_cm=100.0) * 0.01
    all_records = doc["records"] + doc["course_cells"]
    records = [row for row in all_records if row["component"] == "HierarchicalInstancedStaticMeshComponent"]
    if not records or sum(row["instances"] for row in doc["records"]) != doc["native_instances"]:
        raise ValueError("Archive inventory does not match the audit.")

    cells, radius = grid_rows(main, records)
    points, scales, summaries, dimensions = [], [], [], {}
    bounds_count = Counter()
    for record, meta in zip(records, cells, strict=True):
        pk = checked(prefix + "/_Generated_/" + record["copy_id"] + ".umap")
        xyz, scale, row = component(pk, record)
        # Mesh size and projected height come from the same reader as the editor.
        # Exclude source geometry from the normalized survey.
        if row["asset"] not in dimensions:
            from assets import mesh

            _, _, _, vertices, _ = mesh(record["mesh"])
            dimensions[row["asset"]] = (np.ptp(vertices, axis=0) * 0.01).tolist()
        row["grid"] = [float(meta[0]), float(meta[1]), bool(meta[2]), int(meta[3]), int(meta[4])]
        bounds_count["trees" if row["role"] == "TreeFolder" else "other"] += row["live"]
        points.append(xyz)
        scales.append(scale)
        summaries.append(row)
    if len({row["copy_id"] for row in records}) != len(records):
        raise ValueError("Duplicate foliage cell in the audit.")
    dest.mkdir(parents=True)
    data = {
        "frame": "world-v2",
        "components": summaries,
        "dimensions": dimensions,
        "grid_half_m": 175.0,
        "grid_radius_m": radius,
        "game_build": doc["game_build"],
    }
    (dest / "archive.json").write_text(json.dumps(data), encoding="utf-8")
    np.savez_compressed(
        dest / "archive.npz", route=route, pts=np.concatenate(points), scale=np.concatenate(scales)
    )
    print(f"{len(summaries):,} foliage groups / {sum(bounds_count.values()):,} active transforms")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("new_directory", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory(prefix="contour-roadside-") as scratch:
        os.environ["CONTOUR_DATA"] = scratch
        read(args.archive, args.new_directory)
