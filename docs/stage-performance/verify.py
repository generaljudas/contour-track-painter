"""Verify the published study without game files or third-party packages."""

import csv
import json
import math
from pathlib import Path
import runpy
from statistics import median

HERE = Path(__file__).resolve().parent
BANDS = ("0-10", "10-25", "25-40", "40-72", "72-125", "125-250", "250+")
ROLES = ("TreeFolder", "OtherFoliage", "Rock", "Other")


def rows(name):
    with (HERE / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def index(records, key):
    result = {r[key]: r for r in records}
    check(len(result) == len(records), f"Duplicate {key}")
    return result


def total(records, field):
    return sum(int(r[field]) for r in records)


def check_forest_banks():
    captures = rows("forest-banks")
    check(len(captures) == 20, "Welsh bank captures")
    starts = [0.015, 0.370, 0.425, 1.110, 1.460]
    for run, direction in enumerate(("forward", "reverse", "reverse", "forward"), 1):
        views = [r for r in captures if int(r["run"]) == run]
        expected = starts if direction == "forward" else starts[::-1]
        check([float(r["from_km"]) for r in views] == expected, "Welsh camera order")
        version = "0.3.29" if run <= 2 else "Welsh banks and hills"
        for i, r in enumerate(views, 1):
            check(r["build_or_variant"] == version and r["status"] == "measured"
                  and r["order"] == f"{i} {direction}", "Welsh build or view")
            length = float(r["to_km"]) - float(r["from_km"])
            check(math.isclose(length, 0.320), "Welsh segment length")
            times = [float(r["frame_" + k + "_ms"]) for k in ("p50", "p95", "p99", "max")]
            check(times == sorted(times) and 0 < times[0] and times[-1] < 33.3,
                  "Welsh replay intervals")
            fps = int(r["intervals"]) / float(r["duration_s"])
            check(abs(fps - float(r["average_fps"])) < 0.03, "Welsh frame rate")
    for name, count, worst in (("0.3.29", 9835, 25.49), ("Welsh banks and hills", 10063, 23.78)):
        subset = [r for r in captures if r["build_or_variant"] == name]
        check(total(subset, "intervals") == count
              and max(float(r["frame_max_ms"]) for r in subset) == worst, "Welsh replay totals")
    print("Verified 20 matched Forest Gravel replay segments.")


def check_world(w, tables, meshes, scan, grid, proxy, audit):
    name = w["world"]
    groups = {k: [r for r in table if r["world"] == name] for k, table in tables.items()}
    census = groups["census"]
    live = [r for r in census if r["positioned"] == "1"]
    km = float(scan["route_m"]) / 1000

    def expect(field, actual):
        target = float(w[field])
        check(math.isclose(target, actual, rel_tol=0, abs_tol=0.000051),
              f"{name} {field}: expected {target}, got {actual}")

    expect("km", km)
    expect("live", int(scan["positioned"]))
    check(total(census, "components") == int(scan["records"]), name + " records")
    expect("groups", total(live, "components"))
    for key in ("live", "nodes", "leaves", "slots"):
        expect(key, total(live, key))
    for key in ("live", "nodes", "leaves", "groups", "n25", "n40", "veg", "veg40",
                "tree72", "detail40"):
        expect(key + "Km", int(w[key]) / km)
    for table in ("properties", "assets"):
        expect("groups", total(groups[table], "groups" if table == "properties" else "components"))
        expect("live", total(groups[table], "instances"))

    by_asset = index(groups["assets"], "asset")
    expect("meshes", len(by_asset))
    for asset, summary in by_asset.items():
        check(all(summary[k] == v for k, v in meshes[asset].items()), name + " " + asset)
        selected = [r for r in live if r["asset"] == asset]
        for field, key in (("live", "instances"), ("leaves", "leaves"), ("components", "components")):
            check(total(selected, field) == int(summary[key]), f"{name} {asset} {key}")

    bands = index(groups["bands"], "band")
    check(set(bands) == set(BANDS), name + " bands")
    for i, label in enumerate(BANDS):
        band = bands[label]
        for role in ROLES:
            count = total((r for r in live if r["role"] == role), f"b{i}")
            check(count == int(band[role]), f"{name} {label} {role}")
        check(sum(int(band[k]) for k in ROLES) == int(band["total"]), name + " role totals")
    expect("live", total(bands.values(), "total"))
    near = [bands[b] for b in BANDS[:3]]
    expect("n25", total(near[:2], "total"))
    expect("n40", total(near, "total"))
    expect("veg40", total(near, "TreeFolder") + total(near, "OtherFoliage"))
    expect("tree72", total([bands[b] for b in BANDS[4:]], "TreeFolder"))
    expect("veg", total([r for r in live if r["role"] in ROLES[:2]], "live"))
    expect("detail40", sum(sum(int(r[f"b{i}"]) for i in range(3)) *
                           int(meshes[r["asset"]]["detail0"]) for r in live))
    expect("grass", total([r for r in live if r["component"] == "GrassRegister"], "live"))
    expect("grasspcg", total([r for r in live if r["owner"] == "PCGGrassContainer"], "live"))
    expect("limited", total([r for r in live if r["end_cm"].isdigit() and int(r["end_cm"]) > 0],
                            "live"))

    circles = groups["circles"]
    check([int(r["station"]) for r in circles] == list(range(50, math.ceil(1000 * km), 100)),
          name + " circle stations")
    for key in ("r50", "r150", "groups50", "groups150", "r150_end"):
        values = sorted(int(r[key]) for r in circles)
        expect(key, median(values))
        lo, frac = divmod(0.95 * (len(values) - 1), 1)
        expect(key + "P95", values[int(lo)] * (1 - frac) + values[int(lo) + 1] * frac)
    for field, key in (("gridRefs", "Median near"), ("peakNew", "Peak new per 25 m"),
                       ("peakBin", "Peak per square"), ("gridCount", "Packages")):
        expect(field, int(grid[key]))

    if w["source"] == "Contour":
        paint = [r for r in audit if r["content_or_build"] == w["build"]]
        for field, key in (("groups", "components"), ("slots", "slots"), ("live", "active")):
            expect(field, total(paint, key))
        check(total(paint, "cell_bytes") == int(scan["bytes"]), name + " payload")
        check(int(proxy["hidden_true"]) == int(proxy["track_and_tree_exports"]) == 87,
              name + " host proxies")
    else:
        forced = [r for r in census if r["owner"] == "HLOD" and r["forced_lod"] == "3"]
        expect("forced3", total(forced, "live"))
        expect("forced3", float(proxy["forced3"]))
        for level in (0, 2):
            terms = [(int(r["live"]), int(meshes[r["asset"]]["triangles"].split("/")[level]))
                     for r in forced]
            check(sum(n * t for n, t in terms) == float(proxy[f"triangles_lod{level}"]),
                  name + " proxy geometry")
            if level == 2:
                check(sum(n for n, t in terms if t <= 12) == float(proxy["at_most_12"]),
                      name + " small proxies")


def main():
    worlds = index(rows("worlds"), "world")
    stock = [r for r in worlds.values() if r["source"] == "ACR"]
    custom = [r for r in worlds.values() if r["source"] == "Contour"]
    check(len(worlds) == 16 and len(stock) == 10 and len(custom) == 6, "World coverage")
    tables = {k: rows(k) for k in ("census", "properties", "bands", "assets", "circles")}
    scans = index(rows("scans"), "world")
    meshes = index(rows("mesh-buffers"), "asset")
    grid = index(rows("geometry/partition"), "World")
    proxies = index(rows("proxies"), "world")
    audit = rows("hism/audit")
    check(len(meshes) == 320 and len(tables["circles"]) == 1759, "Mesh or circle coverage")
    for name, w in worlds.items():
        key = w["key"] if w["source"] == "ACR" else name
        check_world(w, tables, meshes, scans[name], grid[key], proxies[name], audit)
    check(total(stock, "live") == 6902238 and total(custom, "live") == 7404338, "Population")
    check(total(stock, "groups") == 35047 and total(stock, "unmapped") == 19410, "Stock scope")
    check(total(stock, "grass") == 5893069 and total(stock, "limited") == 5960608, "Policies")
    check(total(stock, "forced3") == 846179, "Stock proxies")
    ice = json.loads((HERE / "livigno.json").read_text(encoding="utf-8"))
    check(sum(ice["by_owner"].values()) == ice["summary"]["instances"] == 79820, "Livigno")

    models = rows("packing")
    for label, name in (("Habal", "El Habal"), ("2X control", "El Habal 2×"),
                        ("4X control planting", "El Habal 4×")):
        cases = [r for r in models if r["build"] == label]
        check(len(cases) == 5 and all(r["instances"] == worlds[name]["live"] for r in cases),
              label + " model population")
        check(all(r["slots"] == r["instances"] for r in cases if r["tile_m"] != "0"),
              label + " model padding")

    check_forest_banks()
    plan = rows("benchmark")
    check(len(plan) == 20 and all(r["status"] == "planned" for r in plan), "Test plan")
    for folder in ("hism", "geometry", "timing", "landscape", "roadside"):
        runpy.run_path(str(HERE / folder / "verify.py"), run_name="__main__")
    gains = [float(r["interval_gain_pct"]) for r in rows("timing/pairs")]
    check(len(gains) == 16 and min(gains) > 0 and round(median(gains), 2) == 9.66, "Replay gain")
    print("Verified 16 builds, 112 bands, 320 meshes, 1,759 circles and 16 paired views.")


if __name__ == "__main__":
    main()
