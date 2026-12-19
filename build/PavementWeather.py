"""Read stock road weather settings in memory. Emit parameter values only."""

import argparse
import json
import os
from pathlib import Path
import struct
import sys
import tempfile

# Parameter names and offsets belong to Steam build 26756580.
MASTERS = {
    "M_Simple": (3524, 81, 6291),
    "M_AsphaltMaster_Adv": (8255, 184, 14591),
}
LANES = (
    "MI_BolleneAsphalt1",
    "MI_SisteronAsphalt1",
    "MI_MunsterAsphalt1",
    "MI_SaverneAsphalt3",
    "MI_ElatiaGravel1",
    "MI_LoutrakiGravel1",
)
SWITCHES = (
    "EnableSnowLayer",
    "IdealTrajectory_UseNewTrajectoryData",
    "SnowLayer_IdealTrajectoryNormalmap",
    "SnowLayer_UseIdealTrajectoryMasking",
    "SnowLayer_UseWorldNoise",
    "SnowLayer_EnableTransitionAdjustment",
    "SnowLayer_EvaluateTrajectoryData",
    "Wet_Enabled",
    "Wet_UseStandingWaterPuddles",
    "AsphaltTyreMarks_Enabled",
    "UseWSPlanarUV",
)
TEXTURES = ("SnowLayer - Transition Mask", "MacroVariation/PuddleMask", "AsphaltTyreMarks_Mask")
SCALARS = (
    "Wet_PuddleMaskIntensity",
    "Wet_PuddleMasksNormalContribution",
    "AsphaltTyreMarks_PuddleMaskContrib",
    "AsphaltTyreMarks_PersistentTyreMarksIntensity",
    "SnowLayer_MaskPower",
    "SnowLayer_MaskMultiply",
)


def require(ok):
    if not ok:
        raise ValueError("Unexpected material layout for the supported game build")


def defaults(pk, layout):
    start, count, offset = layout
    raw = pk.export_bytes(pk.exports[0])
    for pos in (start, offset):
        require(struct.unpack_from("<I", raw, pos - 4)[0] == count)
    values = {}
    for i in range(count):
        header, name, number, association, index = struct.unpack_from("<HIIBi", raw, start + 15 * i)
        require((header, number, association, index) == (0x0700, 0, 2, -1))
        key = pk.names[name]
        value = raw[offset + i]
        require(value in (0, 1))
        if key in SWITCHES:
            require(key not in values)
            values[key] = bool(value)
    return values


def override(raw, name):
    # In this cooked layout a zero value can be omitted. Read the override
    # independently so a false setting cannot be mistaken for inheritance.
    key = struct.pack("<IIBi", name, 0, 2, -1)
    at = raw.find(key)
    if at < 5 or raw[at - 4 : at] != bytes.fromhex("09010007"):
        return None
    from stagegen.extract.unversioned import Reader

    r = Reader(raw[at - 5 : at + 30])
    fields, zero = r.header_full()
    require((fields, zero) in (([0, 1, 2, 3], []), ([1, 2, 3], [0])))
    value = r.raw(1)[0] if 0 in fields else 0
    require(r.header() == [0, 1, 2] and r.raw(13) == key)
    enabled = r.raw(1)[0]
    require(enabled in (0, 1) and value in (0, 1))
    return bool(value) if enabled else None


def parameters(pk):
    from native import import_path
    from stagegen.extract.unversioned import Reader

    raw = pk.export_bytes(pk.exports[0])
    r = Reader(raw)
    fields, _ = r.header_full()
    result = {}
    for field in fields:
        if field >= 29:
            break
        if field <= 10:
            r.i32()
        elif field == 13:
            r.raw(1)
        else:
            require(field in (20, 21, 23))
            count = r.u32()
            require(count < 1000)
            for _ in range(count):
                active, zero = r.header_full()
                require(
                    0 in active and sorted(active + zero) == [0, 1, 2] and r.header() == [0, 1, 2]
                )
                key = pk.names[r.u32()]
                require(r.i32() == 0)
                r.raw(5)
                size = 16 if field == 21 else 4
                value = r.raw(size) if 1 in active else bytes(size)
                if 2 in active:
                    r.raw(16)
                if field == 23 and key in TEXTURES:
                    (ref,) = struct.unpack("<i", value)
                    result[key] = import_path(pk, ref).split("/")[-1] if ref < 0 else None
                if field == 20 and key in SCALARS:
                    result[key] = round(struct.unpack("<f", value)[0], 6)
    for i, name in enumerate(pk.names):
        if name in SWITCHES:
            setting = override(raw, i)
            if setting is not None:
                result[name] = setting
    return result


def survey(game):
    from stagegen.extract.zen import Package

    def read(n):
        (path,) = (p for p in game.index if p.endswith("/" + n + ".uasset"))
        return Package(game.read(path))

    masters = {n: defaults(read(n), layout) for n, layout in MASTERS.items()}
    instances = {}
    for n in LANES:
        pk = read(n)
        (parent,) = (p.split("/")[-1] for p in pk.imported_package_names() if "/M_" in p)
        instances[n] = dict(parent=parent, overrides=parameters(pk))
    return dict(build=game.build, master_defaults=masters, instances=instances)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="ACR Steam installation folder")
    root = parser.parse_args().game.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="contour-weather-") as scratch:
        for name in list(os.environ):
            if name.startswith(("ACR_", "CONTOUR_")):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=scratch, CONTOUR_DATA=scratch, CONTOUR_GAME_ROOT=str(root))
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
        import project
        from host import prepare_decoder

        prepare_decoder()
        game = project.game()
        if game.build != "26756580" or game.paks.resolve() != (root / "acr/Content/Paks").resolve():
            raise ValueError("Expected the supported stock installation")
        print(json.dumps(survey(game), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
