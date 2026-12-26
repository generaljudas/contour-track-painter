"""Recheck the public El Habal aggregates without a game installation."""

import csv
import json
from math import isclose
from pathlib import Path
from statistics import linear_regression, median


HERE = Path(__file__).resolve().parent


def read(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def near(value, expected, tolerance=0.00005):
    # CSV values are rounded to five decimal places before recomputation.
    if not isclose(float(value), float(expected), abs_tol=tolerance):
        raise ValueError(f"Expected {expected}, got {value}")


def key(row):
    return int(row["m"]), row["view"]


def index(rows):
    results = {}
    for row in rows:
        session = row["session"].removesuffix("-retake")
        views = results.setdefault(session, {})
        check(key(row) not in views, f"Duplicate {session} view {key(row)}")
        views[key(row)] = row
    return results


def middle(rows, field):
    return median(float(r[field]) for r in rows)


def check_timing(windows, pairs, summary):
    standard = windows["2X-standard"]
    optimized = windows["2X-optimized"]
    matched = set(standard)
    check(len(matched) == 16 and matched == set(optimized) == set(windows["4X-unbanked"]),
          "Expected 16 matched views for every unbanked build")
    check(len(pairs) == 16 and {key(p) for p in pairs} == matched, "Incomplete pairs")
    groups = {
        "2X_standard_including_retakes": standard,
        "2X_optimized": optimized,
        "4X_unbanked": windows["4X-unbanked"],
        "4X_finished_same_16": {k: windows["4X-finished"][k] for k in matched},
        "4X_finished": windows["4X-finished"],
        "4X_long_repeats": windows["4X-repeat"],
    }
    for label, data in groups.items():
        rows = data.values()
        expected = summary[label]
        check(len(rows) == expected["windows"], label)
        for field, value in expected.items():
            if field.startswith("median_"):
                near(middle(rows, field.removeprefix("median_")), value)
        near(sum(float(r["fixed_fps"]) >= 74.5 for r in rows), expected["near_75"])
        near(max(float(r["frame_max_ms"]) for r in rows), expected["worst_frame_ms"])
        near(sum(int(r["frames_ge100_ms"]) > 0 for r in rows), expected["windows_ge100_ms"])
        print(f"{label} ({len(rows)} views), fixed FPS {middle(rows, 'fixed_fps'):.2f}, "
              f"p95 frame time {middle(rows, 'frame_p95_ms'):.2f} ms")
    for pair in pairs:
        a, b = standard[key(pair)], optimized[key(pair)]
        check((pair["standard_retake"] == "True") == a["session"].endswith("-retake"),
              "Retake label differs from its source window")
        for field in ["interval_fps", "fixed_fps", "gpu_mean_ms", "frame_p95_ms", "display_gt20_pct"]:
            before, after = float(a[field]), float(b[field])
            near(before, pair["standard_" + field])
            near(after, pair["optimized_" + field])
            near(after - before, pair["delta_" + field])
        before, after = float(a["interval_fps"]), float(b["interval_fps"])
        near(100 * (after / before - 1), pair["interval_gain_pct"])
        near(1000 / before - 1000 / after, pair["mean_frame_ms_saved"])
        # Dividing rounded times and converting to percent magnifies that error.
        near(100 * (1 - float(b["gpu_mean_ms"]) / float(a["gpu_mean_ms"])),
             pair["gpu_reduction_pct"], tolerance=0.0001)
    for subset, rows in [
        ("all", pairs),
        ("no_retakes", [p for p in pairs if p["standard_retake"] == "False"]),
        ("road", [p for p in pairs if p["view"] == "road"]),
        ("wide", [p for p in pairs if p["view"] == "wide"]),
    ]:
        expected = summary["paired_2X_" + subset]
        check(len(rows) == expected["views"], subset)
        for field, values in expected.items():
            if field == "views":
                continue
            data = [float(r[field]) for r in rows]
            sign = -1 if field in {"delta_gpu_mean_ms", "delta_frame_p95_ms", "delta_display_gt20_pct"} else 1
            near(sum(x * sign > 0 for x in data), values["improved"])
            for statistic, calculate in [("median", median), ("min", min), ("max", max)]:
                near(calculate(data), values[statistic])
        print(f"2X {subset} ({len(rows)} views), median paired gain {middle(rows, 'interval_gain_pct'):.2f}%")


def check_geometry(poses, windows):
    for session, data in poses.items():
        check(set(data) == set(windows[session]), f"Pose mismatch for {session}")
        for station, row in data.items():
            near(row["gpu_mean_ms"], windows[session][station]["gpu_mean_ms"])
            for radius in ("25", "50", "100", "200", "360", "500", "1000", "max_ends"):
                count = int(row["all_" + radius])
                check(count == sum(int(row[k + radius]) for k in ("grass_", "debris_", "woody_")),
                      f"Category count mismatch at {station}")
                check(int(row["groups_" + radius]) <= count, f"Too many groups at {station}")
            if session == "2X-standard":
                other = poses["2X-optimized"][station]
                check(all(other[k] == v for k, v in row.items() if k.startswith(
                    ("all_", "grass_", "debris_", "woody_")
                )), f"2X planting mismatch at {station}")
        for radius in ("100", "360"):
            print(f"{session} within {radius} m, median origins {middle(data.values(), 'all_' + radius):,}"
                  f", groups {middle(data.values(), 'groups_' + radius):,}")
    row = poses["4X-unbanked"][3125, "road"]
    print(f"MAX at 3.125 km, {row['all_360']} origins within 360 m, {row['all_max_ends']} after end distances")


def check_stalls(events, windows, summary):
    for session in ["4X-finished", "4X-repeat"]:
        overlaps = {r["overlap"] for r in events if r["session"] == session and r["overlap"]}
        expected = {f"{m}-{view}" for (m, view), row in windows[session].items()
                    if float(row["frame_max_ms"]) >= 100}
        check(overlaps == expected, "Stall events do not match the trimmed windows")
    first = [r for r in events if r["session"] == "4X-finished"]
    check(len(first) == 19 and len(events) == 20, "Expected 19 first-pass events and one repeat")
    longest = max(first, key=lambda r: float(r["frame_ms"]))
    starts = [float(r["start_s"]) for r in first if float(r["frame_ms"]) >= 500
              and float(r["start_s"]) > float(longest["start_s"])]
    # This grid was identified retrospectively. Missing ticks are allowed.
    ticks = [round((t - starts[0]) / 15) for t in starts]
    period, offset = linear_regression(ticks, starts)
    residual = max(abs(1000 * (offset + period * tick - t)) for tick, t in zip(ticks, starts))
    expected = summary["4X_periodicity"]
    check(ticks == expected["occupied_ticks"], "Unexpected occupancy on the 15 s grid")
    near(period, expected["period_s"])
    near(offset, expected["first_s"])
    # Public event start times are rounded to 0.01 ms before refitting.
    check(abs(residual - expected["max_abs_residual_ms"]) < 0.02, "Unexpected residual")
    print(f"{len(starts)} events after the longest stall, fitted spacing {period:.5f} s, "
          f"maximum residual {residual:.3f} ms")


def main():
    summary = json.loads((HERE / "timing.json").read_text(encoding="utf-8"))
    windows = index(read("windows.csv"))
    check_timing(windows, read("pairs.csv"), summary)
    check_geometry(index(read("pose-budget.csv")), windows)
    check_stalls(read("max-stalls.csv"), windows, summary)
    print("El Habal timing checks passed")


if __name__ == "__main__":
    main()
