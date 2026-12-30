"""Verify the public view, storage and grouping data without coordinates or ACR."""

import csv
import math
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def table(name):
    with (HERE / (name + ".csv")).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, subject):
    if not condition:
        raise ValueError("Inconsistent roadside data for " + subject)


def main():
    view = defaultdict(dict)
    for row in table("views"):
        key = row["key"]
        radius = int(row["radius_m"])
        require(radius not in view[key], key)
        view[key][radius] = row
        for name in row:
            if name.endswith("_p50"):
                require(0 <= float(row[name]) <= float(row[name[:-2] + "95"]), key)
        for percentile in ("p50", "p95"):
            suffix = f"_{percentile}"
            values = {
                name.removesuffix(suffix): float(value)
                for name, value in row.items()
                if name.endswith(suffix)
            }
            for category in ("tall", "short", "shadow_disabled", "groups", "no_mesh_count"):
                require(values[category] <= values["origins"] <= values["before_ends"], key)
            require(
                values["cheap_tall"] <= values["tall"] and values["tall_small_on_screen"] <= values["tall"],
                key,
            )
    require(len(view) == 10 and sum(int(r[40]["views"]) for r in view.values()) == 1762, "view coverage")
    for key, radii in view.items():
        require(set(radii) == {40, 150, 640}, key)
        for field in ("origins_p50", "before_ends_p50", "groups_p50", "tall_p50"):
            values = [float(radii[k][field]) for k in (40, 150, 640)]
            require(values == sorted(values), key)
        require(len({r["views"] for r in radii.values()}) == 1, key)
    for case in ("MonteCarloS1Bollene", "MonteCarloS2Sisteron", "Wales-forest"):
        row = view[case][640]
        require(row["tall_p50"] == row["cheap_tall_p50"] and float(row["tall_p50"]) > 0, case)

    storage = {r["key"]: r for r in table("storage")}
    trials = defaultdict(dict)
    for row in table("packing"):
        trials[row["key"]][int(row["per_package"])] = row
    expect = {"Wales-forest": (4165, 561172), "Wales-desert": (9777, 408917)}
    require(storage.keys() == trials.keys() == expect.keys(), "archive coverage")
    for key, r in storage.items():
        groups, live = expect[key]
        require((int(r["groups"]), int(r["live"])) == (groups, live), key)
        require(groups <= int(r["live"]) <= int(r["slots"]) == int(r["leaves"]) <= int(r["nodes"]), key)
        require(
            sum(int(r[n]) for n in ("active_component_bytes", "other_exports_bytes", "header_bytes"))
            == int(r["bytes"]),
            key,
        )
        for q in ("p50", "p95"):
            require(
                float(r[f"selected_{q}"]) <= groups and float(r[f"selected_bytes_{q}"]) <= int(r["bytes"]),
                key,
            )
        result = trials[key]
        require(set(result) == {1, 4, 8, 16}, key)
        for cap, value in result.items():
            require(
                value["groups"] == r["groups"]
                and value["boxes"] == r["boxes"]
                and value["views"] == r["stations"],
                key,
            )
            require(math.ceil(groups / cap) <= int(value["packages"]) <= groups, key)
        require(result[1]["p50"] == r["selected_p50"] and result[1]["p95"] == r["selected_p95"], key)
        for name in ("packages", "p50", "p95"):
            counts = [float(r[name]) for _, r in sorted(result.items())]
            require(counts == sorted(counts, reverse=True), key)
    print(
        "Verified 1,762 directional views at three radii, two complete HISM inventories and eight package scenarios."
    )


if __name__ == "__main__":
    main()
