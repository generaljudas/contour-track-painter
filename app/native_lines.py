"""Keep a complete optional power line in one non-colliding native scenery cell."""

import hashlib
import math
import struct
from functools import lru_cache

import native_foliage
import numpy as np
import power_lines
from goldhill_small_cell_transplant import copy_imports
from native import add_materials, import_path
from procmesh import read_component, write_section
from project import game
from stagegen.build.level import TAILS
from stagegen.build.wp_dup import new_cell_id
from stagegen.build.writers import _hdr_for
from stagegen.build.zen_append import NewExport, append_exports
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package
from zen_dependency_edit import groups, replace

VERSION = 1
SOURCE = "acr/Content/Levels/GreeceS3Elatia/_Generated_/0KAAJCQL5UBYCNK5OJ0HBL72L.umap"
CABLE_CLASS = "/Game/Data/SplineSpawner/Blueprints/BC_BakedStaticCableActor"
ACTOR = 37
ROOT = 42
FIRST = 1
COMPONENT = "ContourPowerLine"


def require(ok, field):
    if not ok:
        raise ValueError("Power line failed native verification for " + field + ".")


def deps(pk, i):
    return groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, i)


@lru_cache(maxsize=1)
def templates():
    """Use native class defaults only. No stock actors, wires or positions are imported."""
    source = Package(game().read(SOURCE))
    for i, component in enumerate(source.exports):
        if (
            component.name != "ProceduralMeshComponent"
            or not 0 <= component.outer < len(source.exports)
            or not source.exports[component.outer].name.startswith("BC_BakedStaticCableActor_C_")
        ):
            continue
        reader = Reader(source.export_bytes(component))
        fields = reader.header()
        require(fields[:3] == [2, 3, 5], "cable source")
        j = reader.i32() - 1
        require(0 <= j < len(source.exports), "body reference")
        body = source.exports[j]
        data = source.export_bytes(body)
        dependencies = deps(source, i)
        refs = dependencies[1]
        require(
            body.outer == i
            and body.name == "BodySetup_0"
            and len(data) == 35
            and Reader(data).header_full() == ([9], []),
            "cable body layout",
        )
        require(
            len(refs) == 2
            and all(r < 0 and import_path(source, r) == CABLE_CLASS for r in refs)
            and [source.imports[-r - 1] for r in refs] == [component.template_index, body.template_index]
            and deps(source, j) == [[i + 1], [refs[1]], [], []],
            "cable archetypes",
        )
        require(
            any(r < 0 and import_path(source, r) == power_lines.MATERIAL for r in dependencies[2]),
            "cable material",
        )
        return source, component, body, refs
    raise ValueError("No supported cable layout in the installed game.")


def body_payload(source, template, ident):
    """Retain collision flags with an independent body identifier per cell."""
    data = source.export_bytes(template)
    require(
        data[:7] == _hdr_for([9]) + bytes.fromhex("0100000000") and data[23:] == struct.pack("<III", 1, 0, 0),
        "body layout",
    )
    uid = hashlib.sha256(("ContourLineBody/" + ident).encode()).digest()[:16]
    return data[:7] + uid + data[23:]


def static_payload(names, ref, item, centre):
    """Static support with an explicit no-collision profile and a shared scene parent."""
    forward = item["axes"][0]
    yaw = math.degrees(math.atan2(forward[1], forward[0]))
    local = (np.asarray(item["position"]) - centre) * 100
    scale = item["scale"]
    return b"".join(
        (
            _hdr_for([4, 142, 159, 163, 164, 165]),
            struct.pack("<i", ref),
            _hdr_for([28], [4]),
            struct.pack("<II", names.index("NoCollision"), 0),
            struct.pack("<i9d", ROOT + 1, *local, 0.0, yaw, 0.0, scale, scale, scale),
            TAILS[163],
        )
    )


def procedural_payload(geometry, origin, ref, body):
    """Use the same absolute transform and visible, collision-free layout as survey visuals."""
    xyz, indices, normals, tangents, uv = geometry
    vertices = (origin + xyz) * 100
    section = write_section(
        vertices,
        indices,
        source_uv=uv,
        source_normals=normals,
        source_tangents=tangents,
        source_colors=np.full(len(xyz), 0xFFFFFFFF, dtype="<u4"),
    )
    extent = np.ptp(vertices, axis=0) / 2
    middle = vertices.min(axis=0) + extent
    return b"".join(
        (
            _hdr_for([2, 3, 5, 7, 124, 133, 134, 135, 136], [142]),
            struct.pack("<iI", body + 1, 1),
            section,
            _hdr_for([0, 1, 2]),
            struct.pack("<7d", *middle, *extent, np.linalg.norm(extent)),
            struct.pack("<Iii4B", 1, ref, ROOT + 1, 1, 1, 1, 1),
            bytes(8),
        )
    )


def verify_bounds(raw, points):
    """Check both saved boxes, the bounding sphere and absolute transform flags."""
    lo, hi = points.min(axis=0), points.max(axis=0)
    # One section, one material count/reference and the 16-byte trailer.
    middle, extent = (lo + hi) * 0.5, (hi - lo) * 0.5
    box = -16 - 8 - 56
    minimum = box - len(_hdr_for([0, 1, 2])) - 50
    require(np.array_equal(np.frombuffer(raw, "<f8", 6, len(raw) + minimum), np.r_[lo, hi]), "section box")
    actual = np.frombuffer(raw, "<f8", 7, len(raw) + box)
    require(
        np.allclose(actual, np.r_[middle, extent, np.linalg.norm(extent)], rtol=0, atol=1e-7), "wire bounds"
    )
    require(raw[-12:] == bytes([1] * 4) + bytes(8), "absolute transform")


def set_type(raw, pk, index, template, archetype=None):
    offset = pk.export_map_off + index * 72
    require(template.public_hash == 0, "private component")
    struct.pack_into("<Q", raw, offset + 32, template.class_index)
    struct.pack_into("<Q", raw, offset + 48, archetype if archetype is not None else template.template_index)
    struct.pack_into("<I", raw, offset + 64, template.flags)


def readback(pk, ident, level, items, ids, origin, line, body, geometry):
    """Decode poses and dependencies independently of the data used to write them."""
    require(pk.name == f"/Game/Levels/{level}/_Generated_/{ident}", "cell identity")
    require(pk.exports[ACTOR].outer == 9 and pk.exports[ROOT].outer == ACTOR, "actor root")
    visible = [*ids, ROOT, line]
    data = Reader(pk.export_bytes(pk.exports[ACTOR]))
    require(data.header() == [57, 77] and data.i32() == ROOT + 1, "actor fields")
    require(data.u32() == len(visible) and [data.i32() - 1 for _ in visible] == visible, "component list")
    require(deps(pk, ACTOR) == [[10], [], [i + 1 for i in visible], []], "actor imports")
    reader = Reader(pk.export_bytes(pk.exports[ROOT]))
    require(reader.header() == [5], "root pose")
    centre = np.frombuffer(reader.raw(24), "<f8")
    static = native_foliage._static_component_template()
    corners = []
    for index, item in zip(ids, items, strict=True):
        export = pk.exports[index]
        require(
            export.outer == ACTOR
            and export.class_index == static.class_index
            and export.template_index == static.template_index,
            "static support",
        )
        r = Reader(pk.export_bytes(export))
        require(r.header() == [4, 142, 159, 163, 164, 165], "static fields")
        ref = r.i32()
        require(
            ref < 0
            and import_path(pk, ref) == item["asset"]
            and deps(pk, index) == [[ACTOR + 1], [], [ref, ROOT + 1], []],
            "pole mesh",
        )
        require(
            r.header_full() == ([28], [4]) and r.fname(pk.names) == "NoCollision" and r.i32() == ROOT + 1,
            "pole attachment",
        )
        position = centre + np.frombuffer(r.raw(24), "<f8")
        pitch, yaw, roll, *scale = struct.unpack("<6d", r.raw(48))
        axes = power_lines.axes(math.radians(yaw))
        require(
            r.d[r.p :] == TAILS[163]
            and pitch == roll == 0
            and np.allclose(scale, item["scale"], atol=1e-10, rtol=0)
            and np.allclose(axes, item["axes"], atol=1e-10, rtol=0)
            and np.allclose(position, (origin + item["position"]) * 100, atol=1e-6, rtol=0),
            "support pose",
        )
        corners.append(native_foliage.mesh_corners(item["asset"]) @ (axes * scale[0]) + position)
    e = pk.exports[line]
    source, component, template, _ = templates()
    require(
        e.outer == ACTOR
        and e.class_index == component.class_index
        and pk.exports[body].outer == line
        and pk.exports[body].class_index == template.class_index,
        "component ownership",
    )
    require(pk.export_bytes(pk.exports[body]) == body_payload(source, template, ident), "private body")
    raw = pk.export_bytes(e)
    sections, refs = read_component(raw)
    reader = Reader(raw)
    reader.header()
    require(
        reader.i32() == body + 1 and struct.unpack_from("<i", raw, len(raw) - 16)[0] == ROOT + 1,
        "wire attachment",
    )
    require(
        len(sections) == len(refs) == 1 and import_path(pk, refs[0]) == power_lines.MATERIAL, "wire material"
    )
    points, triangles = sections[0]
    verify_bounds(raw, points)
    require(
        np.array_equal(points, (geometry[0] + origin) * 100)
        and np.array_equal(triangles, geometry[1][:, [0, 2, 1]]),
        "wire geometry",
    )
    first, defaults, dependencies, last = deps(pk, line)
    require(
        first == [ACTOR + 1]
        and len(defaults) == 2
        and dependencies == [body + 1, refs[0], ROOT + 1]
        and not last
        and deps(pk, body) == [[line + 1], [defaults[1]], [], []]
        and all(import_path(pk, r) == CABLE_CLASS for r in defaults)
        and [pk.imports[-r - 1] for r in defaults] == [e.template_index, pk.exports[body].template_index],
        "wire dependencies",
    )
    created = set()
    for i, op in struct.iter_unpack("<II", pk.d[pk.export_bundle_off : pk.dep_hdr_off]):
        if op == 0:
            created.add(i)
        elif i in {*visible, ACTOR, body}:
            require(all(r <= 0 or r - 1 in created for r in deps(pk, i)[2]), "creation order")
    everything = np.vstack([*corners, points])
    return [everything.min(axis=0).tolist(), everything.max(axis=0).tolist()]


def encode(items, spans, fit, level, index):
    """One scene root, several supported static meshes and one original wire section."""
    require(np.allclose(fit["rotation"], np.eye(3), atol=1e-12, rtol=0), "survey alignment")
    origin = np.asarray(fit["origin_ue_m"])
    paths = [p["asset"] for p in items]
    key = "ContourPower/" + items[0]["id"]
    ident = new_cell_id(key, index)
    centre = np.mean([p["position"] for p in items], axis=0)
    geometry = power_lines.section_geometry(spans)
    source, actor, tail = native_foliage.template()
    # Start from the same small plain actor as native foliage. Replace the HISM
    # slot with a static pole and keep the scene root for all other components.
    model = native_foliage._static_component_template()
    base = native_foliage._cell_package(
        source, actor, tail, level, ident, source.export_bytes(source.exports[FIRST])
    )
    pk, refs = add_materials(base, game(), [*paths, power_lines.MATERIAL])
    cable_source, wire_model, body_model, originals = templates()
    pk, mapping = copy_imports(pk, cable_source, originals)
    defaults = [mapping[v] for v in originals]
    begin = len(pk.exports)
    ids = [FIRST, *range(begin, begin + len(items) - 1)]
    line, body = begin + len(items) - 1, begin + len(items)
    static = [static_payload(pk.names, refs[p["asset"]], p, centre) for p in items]
    line_data = procedural_payload(geometry, origin, refs[power_lines.MATERIAL], body)
    additions = [
        NewExport(FIRST, f"StaticMeshComponent{i}", data, ACTOR) for i, data in enumerate(static[1:], 1)
    ]
    additions.extend(
        [
            NewExport(FIRST, "ProceduralMeshComponent", line_data, ACTOR),
            NewExport(FIRST, "BodySetup_0", body_payload(cable_source, body_model, ident), line),
        ]
    )
    visible = [*ids, ROOT, line]
    pk = Package(
        append_exports(
            pk.d, additions, extra_names=["StaticMeshComponent0"], referenced_by={ACTOR: [*ids[1:], line]}
        )
    )
    old = Reader(pk.export_bytes(pk.exports[ACTOR]))
    require(old.header() == [57, 77] and old.i32() == ROOT + 1, "old root")
    old.raw(old.u32() * 4)
    payload = (
        _hdr_for([57, 77])
        + struct.pack("<ii", ROOT + 1, len(visible))
        + struct.pack(f"<{len(visible)}i", *(i + 1 for i in visible))
        + old.d[old.p :]
    )
    pk = Package(
        rewrite_package(
            pk,
            {
                ACTOR: payload,
                FIRST: static[0],
                ROOT: _hdr_for([5]) + struct.pack("<3d", *((origin + centre) * 100)) + bytes(8),
            },
        )
    )
    data = bytearray(pk.d)
    struct.pack_into(
        "<II", data, pk.export_map_off + FIRST * 72 + 16, pk.names.index("StaticMeshComponent0"), 0
    )
    changes = {}
    for i, path in zip(ids, paths, strict=True):
        set_type(data, pk, i, model)
        changes[i] = [[ACTOR + 1], [], [refs[path], ROOT + 1], []]
    set_type(data, pk, line, wire_model, pk.imports[-defaults[0] - 1])
    set_type(data, pk, body, body_model, pk.imports[-defaults[1] - 1])
    changes[ACTOR] = [[10], [], [i + 1 for i in visible], []]
    changes[line] = [[ACTOR + 1], defaults, [body + 1, refs[power_lines.MATERIAL], ROOT + 1], []]
    changes[body] = [[line + 1], [defaults[1]], [], []]
    pk = replace(Package(bytes(data)), changes)
    bounds = readback(pk, ident, level, items, ids, origin, line, body, geometry)
    return pk.d, {
        "copy_id": ident,
        "bounds_cm": bounds,
        "instances": len(items),
        "hidden_slots": 0,
        "bytes": len(pk.d),
        "position_error_cm": 0,
        "actor_class": "Actor",
        "component": COMPONENT,
        "mesh": paths[0],
        "meshes": paths,
        "placement_ids": [p["id"] for p in items],
        "wire_version": VERSION,
        "spans": len(spans),
        "wires": sum(len(s.paths) for s in spans),
        "wire_triangles": len(geometry[1]),
    }


def build_runs(tagged, fit, track, first_index, verge):
    """Re-evaluate all surviving spans against the actual survey at build time."""
    from landmark_sites import road_index

    road, edge = road_index(track)
    lane = power_lines.lane_surface(track)
    for k, (key, run) in enumerate(power_lines.connected(tagged)):
        try:
            spans, gap = power_lines.checked_run(run, track, road, edge, verge, lane)
            if not spans:
                (pole,) = run
                raw, record = native_foliage.encode_structure(
                    pole, fit, track.level, first_index + k, pole["asset"]
                )
                record.update(mesh=pole["asset"], placement_ids=[pole["id"]], isolated_support=True)
            else:
                raw, record = encode(run, spans, fit, track.level, first_index + k)
                record.update(gap)
        except (ValueError, KeyError, NotImplementedError) as exc:
            station = run[0].get("station_m", 0.0) / 1000
            raise ValueError(
                f"Power line near {station:.2f} km needs attention. {exc} "
                "Select the site from Landmarks, adjust or remove its poles and save again."
            ) from exc
        yield raw, record
