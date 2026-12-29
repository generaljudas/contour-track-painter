"""Read camera obstacles from the generated painting after the last ground adjustment."""

import io
from functools import lru_cache

import numpy as np
from PIL import Image
from replay_mesh import Mesh, RayScene


def _asset(path, greece, forest, boxes, solid):
    from assets import native_mesh
    from driver_preview import colour
    from textured_preview import UNSUPPORTED

    # An unavailable material cannot prove a hole in a hedge. Never use a
    # preview-only recovered index list as verified native geometry here.
    try:
        model = native_mesh(path)
    except UNSUPPORTED:
        boxes.add(path)
        return None
    parts = model["sections"]
    count = sum(len(part["faces"]) for part in parts)
    if not 0 < count <= 120_000 or not np.isfinite(model["uv"][:, 0]).all():
        boxes.add(path)
        return None

    @lru_cache(16)
    def alpha(index):
        try:
            with Image.open(io.BytesIO(colour(path, index, greece, forest))) as image:
                if "A" not in image.getbands():
                    return None
                mask = np.asarray(image.getchannel("A")).copy()
        except UNSUPPORTED + (OSError,):
            solid.add((path, index))
            return None
        return mask

    return Mesh(
        model["vertices"] / 100.0,
        np.vstack([p["faces"] for p in parts]),
        uv=model["uv"][:, 0],
        alpha=alpha,
        sections=np.concatenate([np.full(len(p["faces"]), i, dtype=np.int32) for i, p in enumerate(parts)]),
    )


def _static(package, index, origin, parent=None):
    from dressing_native import world_pose
    from stagegen.extract.unversioned import Reader

    reader = Reader(package.export_bytes(package.exports[index]))
    expected = [4, 142, 163, 164, 165] if parent is None else [4, 142, 159, 163, 164, 165]
    if reader.header() != expected or reader.i32() >= 0 or reader.header_full() != ([28], [4]):
        raise ValueError("Unexpected static scenery layout in the replay check.")
    reader.raw(8)
    if parent is not None:
        from native_lines import ROOT

        if reader.i32() != ROOT + 1:
            raise ValueError("Unexpected power support attachment.")
    data = np.frombuffer(reader.raw(72), "<f8").reshape(3, 3)
    position = data[0] if parent is None else data[0] + parent
    pos, rot = world_pose({"RelativeLocation": position, "RelativeRotation": data[1].tolist()}, np.zeros(3))
    return pos - origin, rot.as_matrix().T * data[2, :, None]


def _line(package, paths, origin):
    from native_lines import FIRST, ROOT
    from procmesh import read_component
    from stagegen.extract.unversioned import Reader

    reader = Reader(package.export_bytes(package.exports[ROOT]))
    if reader.header() != [5]:
        raise ValueError("Missing power line root in the replay check.")
    parent = np.frombuffer(reader.raw(24), "<f8")
    index = len(package.exports) - 2
    sections, _ = read_component(package.export_bytes(package.exports[index]))
    ((points, faces),) = sections
    ids = [FIRST, *range(index - len(paths) + 1, index)]
    supports = [_static(package, i, origin, parent) for i in ids]
    return supports, (points / 100.0 - origin, faces)


def read_instances(rows, read, origin, *, incremental=False):
    """Use the written, seated matrices. Hidden HISM slots have no geometry."""
    from native_foliage import ROOT, STATIC_COMPONENT, find_instances
    from native_lines import COMPONENT
    from stagegen.extract.zen import Package

    total = sum(r["instances"] + (r["component"] == COMPONENT) for r in rows)
    positions = np.empty((total, 3))
    matrices = np.empty((total, 3, 3))
    models = np.empty(total, dtype=np.int32)
    names, wires = {}, {}
    start = 0
    for row in rows:
        count = row["instances"]
        payload = Package(read(row["copy_id"]))
        if row["component"] == COMPONENT:
            supports, line = _line(payload, row["meshes"], origin)
            for path, (pos, axes) in zip(row["meshes"], supports, strict=True):
                positions[start], matrices[start] = pos, axes
                models[start] = names.setdefault(path, len(names))
                start += 1
            # Procedural vertices are already in survey space.
            key = row["copy_id"]
            wires[key] = line
            positions[start], matrices[start] = 0.0, np.eye(3)
            models[start] = names.setdefault(key, len(names))
            start += 1
            continue
        area = slice(start, start + count)
        if row["component"] == STATIC_COMPONENT and count == 1:
            positions[start], matrices[start] = _static(payload, 1, origin)
        elif row["component"] == "HierarchicalInstancedStaticMeshComponent":
            body = payload.export_bytes(payload.exports[1])
            offset, capacity = find_instances(body)
            slots = np.frombuffer(body, "<f8", capacity * 16, offset).reshape(-1, 4, 4)
            if incremental:
                # A deletion can retire a slot in the middle of a cell.
                slots = slots[np.linalg.norm(slots[:, :3, :3], axis=(1, 2)) > 1.0e-8]
                if len(slots) != count:
                    raise ValueError("Retained scenery no longer matches the visible instances.")
            if count > capacity or slots[count:, :3, :3].any():
                raise ValueError("Unexpected visible slot count in the replay check.")
            positions[area] = (slots[:count, 3, :3] + ROOT) / 100.0 - origin
            matrices[area] = slots[:count, :3, :3]
        else:
            raise ValueError("Unsupported scenery group in the replay check.")
        models[area] = names.setdefault(row["mesh"], len(names))
        start += count
    if start != total or not np.isfinite(matrices).all() or not np.isfinite(positions).all():
        raise ValueError("Incomplete scenery transforms in the replay check.")

    return positions, matrices, models, tuple(names), wires


def read_scene(rows, read, origin, *, greece, forest):
    """Build the visibility index from the same poses used by the replay viewer."""
    return obstacles(*read_instances(rows, read, origin), greece=greece, forest=forest)


def obstacles(positions, matrices, models, paths, wires, *, greece, forest):
    from native_foliage import mesh_corners

    total = len(positions)
    bounds = np.empty((len(paths), 2, 3))
    for index, path in enumerate(paths):
        points = wires[path][0] if path in wires else mesh_corners(path) / 100.0
        bounds[index] = points.min(axis=0), points.max(axis=0)
    boxes, solid = set(), set()

    def load(index):
        path = paths[index]
        if path in wires:
            return Mesh(*wires[path])
        return _asset(path, greece, forest, boxes, solid)

    scene = RayScene(positions, matrices, models, bounds, load)

    def coverage():
        return {
            "instances": total - len(wires),
            "wire_sections": len(wires),
            "models": len(paths) - len(wires),
            "box_fallbacks": len(boxes),
            "opaque_fallbacks": len(solid),
        }

    return scene, coverage
