"""Cross-check the published CSVs and exercise tree-order logic with synthetic data.

Run with Python 3.10+ and the standard library. No game, external inputs or writes.
"""
import csv
from pathlib import Path


HERE = Path(__file__).resolve().parent


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def total(rows, key):
    return sum(int(row[key]) for row in rows)


def synthetic_order_test():
    # Unique tokens model disjoint boxes, without any real-world transforms.
    # A cyclic shift distinguishes the permutation from its inverse.
    identity = tuple(range(56))
    order = identity[14:] + identity[:14]
    inverse = tuple(order.index(i) for i in identity)
    check(tuple(inverse[i] for i in order) == identity, "inverse order")
    active = set(identity) - {2, 17, 51}  # partial group with retired slots
    mapped = tuple(order)  # tokens covered by a correctly remapped hierarchy
    raw = identity         # boxes newly constructed in storage order

    def misses(leaves, mapping, width):
        return sum(
            slot in active and slot not in leaves[base:base + width]
            for base in range(0, len(mapping), width)
            for slot in mapping[base:base + width]
        )

    for width in (1, 14):
        check(misses(mapped, order, width) == 0, "valid nonidentity order")
        check(misses(mapped, inverse, width) == len(active), "wrong direction")
        check(misses(raw, order, width) == len(active), "stale remapping")
        check(misses(raw, identity, width) == 0, "identity-only correction")
        check(misses(mapped, identity, width) == len(active), "invalid blanket correction")


def verify():
    synthetic_order_test()
    stock = read("stock_pcg.csv")
    check(len({r["level"] for r in stock}) == len(stock) == 10, "stock worlds")
    for key, expected in {
        "generated_packages": 4741, "components": 15209, "slots": 796573,
        "active": 796573, "unread_components": 0, "sorted_origin_misses": 0,
        "raw_origin_misses": 707530,
    }.items():
        check(total(stock, key) == expected, f"stock {key}")

    audit = read("audit.csv")
    elatia, = (r for r in audit if r["stage"] == "Elatia_sample")
    check(int(elatia["active"]) == 33232 and int(elatia["sorted_origin_misses"]) == 0,
          "Elatia subsample")
    custom = [r for r in audit if r["stage"] != "Elatia_sample"]
    stages = {}
    for r in custom:
        stages.setdefault(r["stage"], []).append(r)
        n = int(r["components"])
        check(int(r["active"]) <= int(r["slots"]), "slot population")
        check(int(r["identity_groups"]) + int(r["nonidentity_56_groups"]) == n, "orders")
        check(int(r["off_actor_foliage_bytes"]) == 107927 * n, "template payload")
        check(int(r["cache_variants"]) == 1, "bounds cache")
        for field in ("raw_origin_misses", "identity_only_origin_misses",
                      "identity_only_parent_misses"):
            check(int(r[field]) == 0, f"{r['stage']} {field}")
    check(len(stages) == 8, "Contour build count")
    for name, rows in stages.items():
        check(len(rows) == 2 and {r["role"] for r in rows} == {"foliage", "other"}, name)
        for field in ("content_or_build", "paint_trio_bytes"):
            check(rows[0][field] == rows[1][field], f"{name} {field}")

    standard = ["Hairpin", "Habal", "Kuri"]
    tested = [r for name in standard for r in stages[name]]
    for key, expected in {
        "components": 52174, "nonidentity_56_groups": 52174,
        "active": 2086979, "tested_active": 2086979,
        "sorted_origin_misses": 1929490, "original_parent_misses": 1002119,
    }.items():
        check(total(tested, key) == expected, f"standard {key}")
    check(total(stages["Panuco"], "identity_groups") == 18006 and
          total(stages["Panuco"], "sorted_origin_misses") == 0, "Panuco order")
    combined = tested + stages["Panuco"]
    check(total(combined, "off_actor_foliage_bytes") == 7574316860, "four-stage payload")
    check(total([r for r in combined if r["role"] == "foliage"], "paint_trio_bytes")
          == 10660094851, "count each trio once")

    control, optimized = (next(r for r in stages[key] if r["role"] == "foliage")
                          for key in ("Habal_2x_control", "Habal_2x_optimized"))
    check(int(control["active"]) == int(optimized["active"]) == 1266024, "2x active count")
    for field, expected in {
        "components": -15544, "slots": 81760, "hierarchy_nodes": 95480,
        "off_actor_foliage_bytes": -1677617288, "paint_trio_bytes": -1869255724,
    }.items():
        check(int(optimized[field]) - int(control[field]) == expected, f"2x change in {field}")
    print("Passed synthetic remapping test and aggregate checks for 10 worlds and 8 builds.")


if __name__ == "__main__":
    verify()
