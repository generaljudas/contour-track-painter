"""Measure stock overhead lines without saving any game geometry or world coordinates."""

import argparse
import csv
import re
import struct
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from networks import Frame, Support, Wire, analyse
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "app"))
SOCKET_CLASS = 7800580028108262897
SUPPORT = re.compile(r"Pylon|SocketedWoodenNarrowBeam|MonBolStreetLampB", re.IGNORECASE)


def check(ok, label):
    if not ok:
        raise ValueError("Unexpected geometry or layout for " + label)


def vector(reader):
    return np.array(struct.unpack("<3d", reader.raw(24)))


def frame(position=None, angles=None, scale=None):
    pitch, yaw, roll = np.zeros(3) if angles is None else angles
    orientation = Rotation.from_euler("ZYX", [yaw, -pitch, -roll], degrees=True)
    return Frame(
        np.zeros(3) if position is None else position,
        orientation.as_matrix(),
        np.ones(3) if scale is None else scale,
    )


def read_frame(reader, fields, first):
    return frame(*(vector(reader) if k in fields else None for k in range(first, first + 3)))


def world_frame(pk, components, component):
    """Resolve just the observed one-parent layout. Reject unknown attachments."""
    local = frame(component.loc, component.rot, component.scale)
    k = component.rule.L
    if k - 4 not in component.present:
        return local
    for offset in (-3, -2, -1, 5, 6, 7):
        check(k + offset not in component.present, "support attachment")
    check(component.block_start - 4 >= component.hdr_end, "attachment index")
    parent_id = struct.unpack_from("<i", pk.d, component.block_start - 4)[0] - 1
    parent = components.get(parent_id)
    check(parent is not None and parent.rule.L - 4 not in parent.present, "support parent")
    return frame(parent.loc, parent.rot, parent.scale).compose(local)


def sole_mesh(pk, i, names):
    first, a, b, count, _ = struct.unpack_from("<i4I", pk.d, pk.dep_hdr_off + 20 * i)
    pos = pk.dep_entries_off + (first + a + b) * 4
    refs = struct.unpack_from(f"<{count}i", pk.d, pos)
    packages = [pk.imports[-x - 1] for x in refs if x < 0]
    paths = {names[(v >> 32) & 0x3FFFFFFF] for v in packages if v >> 62 == 2}
    matches = [p for p in paths if "/SM_" in p]
    return matches[0] if len(matches) == 1 else ""


@lru_cache(maxsize=128)
def mesh_sockets(path):
    import project
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    pk = Package(project.game().read("acr/Content/" + path[6:] + ".uasset"))
    sockets = {}
    for e in pk.exports:
        if e.class_index != SOCKET_CLASS:
            continue
        r = Reader(pk.export_bytes(e))
        fields = r.header()
        check(0 in fields and set(fields) <= set(range(5)), "static socket")
        name = r.fname(pk.names)
        check(name not in sockets, "socket name")
        sockets[name] = read_frame(r, fields, 1)
    return sockets


def section(reader):
    """Validate a complete four-sided strip and recover its eleven axis samples."""
    fields, zeros = reader.header_full()
    check(fields == [0, 1, 2, 4] and zeros == [3], "collision-free section")
    n = reader.u32()
    check(n == 55, "vertex count")
    grid = np.empty((n, 3))
    normals = np.empty_like(grid)
    for j in range(n):
        fields = reader.header()
        check({0, 1, 2, 3} <= set(fields) <= set(range(8)), "cable vertex")
        grid[j], normals[j] = vector(reader), vector(reader)
        tangent = reader.header()
        check(set(tangent) <= {0, 1}, "tangent")
        reader.raw(24 * (0 in tangent) + (1 in tangent) + 4 + 16 * (len(fields) - 4))
    count = reader.u32()
    check(count == 240, "triangle count")
    indices = np.frombuffer(reader.raw(count * 4), "<u4").reshape(-1, 6)
    starts = np.arange(50).reshape(10, 5)[:, :4].reshape(-1, 1)
    check(np.array_equal(indices, starts + [0, 1, 5, 5, 1, 6]), "strip topology")
    check(reader.raw(49)[-1] == 1 and reader.u8() == 1, "section box and visibility")
    grid = grid.reshape(-1, 5, 3)
    # Last vertex duplicates the first for texture wrapping.
    centres = grid[:, :4].mean(axis=1)
    offsets = grid - centres[:, None, :]
    radius = float(np.median(np.linalg.norm(offsets, axis=2)))
    check(
        radius > 0
        and np.isfinite(radius)
        and np.allclose(grid[:, 0], grid[:, -1], rtol=0, atol=1e-6)
        and np.allclose(offsets, radius * normals.reshape(grid.shape), rtol=0, atol=1e-6),
        "cross sections",
    )
    return centres, radius


def read_wire(pk, e, cell):
    from stagegen.extract.unversioned import Reader

    raw = pk.export_bytes(e)
    r = Reader(raw)
    fields = r.header()
    check(3 in fields and set(fields) <= {2, 3, 5, 7, 124, 125, 128, 129, 130}, "baked wire")
    if 2 in fields:
        r.i32()
    check(r.u32() == 1, "wire section count")
    points, radius = section(r)
    if 5 in fields:
        bounds = r.header()
        check(set(bounds) <= {0, 1, 2}, "local bounds")
        r.raw(sum(24 if k < 2 else 8 for k in bounds))
    if 7 in fields:
        r.raw(4 * r.u32())
    parent = r.i32() - 1 if 124 in fields else -1
    socket = r.fname(pk.names) if 125 in fields else ""
    relative = read_frame(r, fields, 128)
    check(r.p + 8 == len(raw), "native tail")
    return Wire((cell, parent), socket, relative, points, radius)


def scan(game, key):
    from stagegen.build.level import decode_components, learn_rules
    from stagegen.extract.splines import read_spline_curve, sample_spline
    from stagegen.extract.zen import Package

    level = "acr/Content/Levels/" + key
    main = Package(game.read(level + ".umap"))
    rules = learn_rules([main])
    check({5, 163} <= {r.L for r in rules.values()}, "transform rules")
    paths = sorted(
        p
        for p in game.index
        if p.startswith(level + "/_Generated_/") and p.endswith(".umap") and p.count("/") == 5
    )
    supports, wires, routes = {}, [], []
    attached = mesh_count = actors = 0
    for cell, path in enumerate([None, *paths]):
        pk = main if path is None else Package(game.read(path))
        names = pk.imported_package_names()
        if any(e.name == "CenterSpline" for e in pk.exports):
            routes.append(sample_spline(read_spline_curve(pk, "CenterSpline"), step_cm=100))
        for e in pk.exports:
            if e.name.startswith("BC_BakedStaticCableActor_C_"):
                actors += 1
            if (
                e.name == "ProceduralMeshComponent"
                and 0 <= e.outer < len(pk.exports)
                and pk.exports[e.outer].name.startswith("BC_BakedStaticCableActor_C_")
            ):
                wires.append(read_wire(pk, e, cell))
        # Candidate layouts can contain signalling NaNs. The reader rejects
        # non-finite transforms before returning a component.
        with np.errstate(invalid="ignore"):
            components = {c.export: c for c in decode_components(pk, rules)}
        selected = {
            c.owner: c for c in components.values() if c.loc is not None and 0 <= c.owner < len(pk.exports)
        }
        for owner, c in selected.items():
            # Keep the original census population. Resolve attachments before measuring.
            if pk.exports[owner].name.startswith(("PCG", "HLOD", "InstancedFoliage")):
                check(c.rule.L - 4 not in c.present, "instance origin")
                continue
            mesh_path = sole_mesh(pk, c.export, names)
            if not mesh_path:
                continue
            mesh_count += 1
            attached += c.rule.L - 4 in c.present
            mesh = mesh_path.rsplit("/", 1)[-1]
            if SUPPORT.search(mesh):
                pose = world_frame(pk, components, c)
                sockets = {name: pose.compose(s) for name, s in mesh_sockets(mesh_path).items()}
                supports[cell, c.export] = Support(mesh, pose.position, sockets)
    check(len(routes) == 2, "road references")
    check(len(wires) == actors, "actor and section counts")
    result = analyse(key, supports, wires, max(routes, key=len))
    result.update(mesh_count=mesh_count, attached=attached)
    return result


def run(output, subset):
    import project

    game = project.game()
    check(game.build == "26756580", "ACR build")
    with (HERE / "inventory.csv").open(encoding="utf-8-sig") as f:
        worlds = {row["key"]: row for row in csv.DictReader(f)}
    if set(subset or []) - worlds.keys():
        raise ValueError("Choose a world from inventory.csv.")
    rows = []
    for key, source in worlds.items():
        if subset and key not in subset:
            continue
        row = scan(game, key)
        check(row["mesh_count"] == int(source["resolved"]), key + " census")
        check(row["wires"] == int(source["baked_cable_actors"]), key + " cables")
        rows.append(row)
        print(key, row["wires"], "wires,", row["pairs"], "support pairs", flush=True)
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--world", nargs="+")
    args = parser.parse_args()
    run(args.output, args.world)
