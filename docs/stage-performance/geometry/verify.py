"""Reconcile the public aggregates. Run with Python 3.12, no game or dependencies."""
import csv
import json
from collections import defaultdict
from math import ceil, isclose
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def rows(name):
    with (HERE / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def read(name):
    return json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))


def check(condition, where):
    if not condition:
        raise ValueError(f"Unexpected aggregate in {where}")


def test_sweep(data, filename, key, partition):
    traces = defaultdict(list)
    for row in rows(filename):
        traces[row[key]].append(row)
    check(traces.keys() == data.keys(), filename)
    for code, trace in traces.items():
        world = data[code]
        grid = world["grid"]
        summary = partition[world.get("title", code)]
        check(grid["grid_width_m"] == 350 and grid["radius_m"] == 640, code)
        check(len(trace) == ceil(world["spline_m"] / 25), code)
        near = [int(row["candidate_packages"]) for row in trace]
        new = [int(row["new_packages"]) for row in trace]
        sizes = [float(row["candidate_MB"]) for row in trace]
        check(new[0] == 0, code)
        for i, row in enumerate(trace):
            check(int(row["spline_m"]) == 25 * i, code)
            check(0 <= new[i] <= near[i] <= grid["packages_per_level"][0], code)
            if i:
                check(near[i] - near[i-1] <= new[i], code)
        check(median(near) == grid["sweep_references"]["p50"] == int(summary["Median near"]), code)
        check(max(near) == grid["sweep_references"]["max"] == int(summary["Peak near"]), code)
        check(max(new) == grid["sweep_new_refs_in_25m"]["max"] == int(summary["Peak new per 25 m"]), code)
        check(grid["base_bins"] == int(summary["Squares"]), code)
        check(grid["base_counts"]["max"] == int(summary["Peak per square"]), code)
        check(grid["packages_per_level"][0] == int(summary["Packages"]), code)
        # Station payloads have already been rounded to 0.01 MB.
        check(isclose(median(sizes), grid["sweep_payload_MB"]["p50"], abs_tol=.011), code)
        check(round(grid["sweep_payload_MB"]["p50"], 1) == float(summary["Median near MB"]), code)
        if world.get("title", "").startswith("El Habal"):
            peak = trace[new.index(max(new))]
            check(float(peak["nominal_from_start_m"]) == 3135 and peak["timed"] == "1", code)
    return sum(len(trace) for trace in traces.values())


def test_stock(stock):
    parts = rows("stock_lods")
    detail = {row["World"]: row for row in rows("stock_detail")}
    check(sum(w["generated_packages"] for w in stock.values()) == 4741, "stock headers")
    totals = {"Total": 2020, "Unresolved": 3, "One_LOD": 37, "Two_LODs": 4,
              "Three_LODs": 1976, "Unequal_buffers": 303}
    for field, expected in totals.items():
        check(sum(int(p[field]) for p in parts) == expected, field)
    for name, world in stock.items():
        subset = [p for p in parts if p["World"] == name]
        check(sorted(p["Part"] for p in subset) == ["Road", "Terrain"], name)
        check(sum(world["grid"]["packages_per_level"]) == world["generated_packages"], name)
        for part in subset:
            count = sum(int(part[k]) for k in ("Unresolved", "One_LOD", "Two_LODs", "Three_LODs"))
            check(count == int(part["Total"]) == int(detail[name][part["Part"]]), name)
        for field in ("High", "Middle", "Low", "Three_LODs"):
            check(sum(int(p[field]) for p in subset) == int(detail[name][field.replace("_", " ")]), name)
        proxies = world["proxies"]
        check(proxies["inline"]["count"] == proxies["actors"]["HLODTrack"] == int(detail[name]["Track proxies"]), name)
        check(proxies["actors"]["HLODTrees"] == int(detail[name]["Tree proxies"]), name)
        check(proxies["inline"]["triangles_high"] == int(detail[name]["Inline triangles"]), name)
        check(proxies["background_terrain"]["triangles_high"] == int(detail[name]["BG subset"]), name)


def test_contour(stock, custom):
    host = stock["WalesS4HafrenSouth"]["collision"]
    collision = read("host_collision")
    tiles = {r["World"]: r for r in rows("tile_model")}
    details = {r["Build"]: r for r in rows("contour_detail")}
    check(details.keys() == collision.keys() == custom.keys(), "Contour builds")
    for build, world in custom.items():
        detail = details[build]
        check(world["grid"]["top_has_forward"] and detail["World"] == world["title"], build)
        visual = [int(detail[key]) for key in ("Road", "Extension", "Blend", "Soil", "Surround")]
        total = sum(visual)
        check(visual == world["visual_triangles"] and total == world["visual_total"] == int(detail["Total"]), build)
        check(round(100 * visual[-1] / total, 2) == float(detail["Surround %"]), build)
        audit = collision[build]
        check(host["meshes"] == audit["matching_host_meshes"], build)
        for field in ("meshes", "triangles"):
            check(host[field] + audit["added_" + field] == world["collision"][field], build)
        check(audit["added_triangles"] - sum(visual[:-1]) == audit["contact_minus_visual_foreground"], build)
        table = tiles[world["title"]]
        model = world["model"]
        check(int(table["Tiles"]) == model["tiles"], build)
        for key, count in (("Fixed", model["fixed_route_surround_triangles"]),
                           ("Moving", model["projected_surround_triangles"]["p50"])):
            check(round(count) == int(table[key + " surround"]), build)
            saving = 100 * (visual[-1] - count) / total
            check(isclose(saving, float(table[key + " saving %"]), abs_tol=.006), build)


def main():
    stock = read("stock_geometry")
    custom = read("contour_geometry")
    partition = {r["World"]: r for r in rows("partition")}
    check(len(stock) == 10 and len(custom) == 6 and len(partition) == 16, "sample")
    test_stock(stock)
    test_contour(stock, custom)
    original = test_sweep(stock, "stock_stations", "World", partition)
    generated = test_sweep(custom, "stations", "build", partition)
    check((original, generated) == (5037, 2009), "stations")
    lighting = {r["World"]: r for r in rows("physics_lighting")}
    for key, data in {**stock, **custom}.items():
        row = lighting[data.get("title", key)]
        flag = data["lighting"]["precomputed_shadows"]
        check(row["Sun flag"] == {None: "Omitted", True: "On", False: "Off"}[flag], key)
        check(int(row["Triangles"]) == data["collision"]["triangles"], key)
        check(int(row["Collision meshes"]) == data["collision"]["meshes"], key)
    print(f"Verified 10 stock worlds, 6 Contour builds and {original + generated:,} distance samples.")


if __name__ == "__main__":
    main()
