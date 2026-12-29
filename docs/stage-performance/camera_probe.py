"""Check two full, offline builds of a frozen painting before timing a planner change."""

import argparse
import hashlib
import json
from pathlib import Path


def inspect_build(folder):
    audit = json.loads((folder / "audit.json").read_bytes())
    if sorted(audit["container_roles"].values()) != ["paint", "world"]:
        raise ValueError("Choose a complete painting and world build.")
    archives = {
        p.name: p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".pak", ".utoc", ".ucas"}
    }
    names = {stem + suffix for stem in audit["container_roles"] for suffix in (".pak", ".utoc", ".ucas")}
    if set(archives) != names or set(audit["file_hashes"]) != names or len(names) != 6:
        raise ValueError("World or painting inventory changed.")
    for name, path in archives.items():
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != audit["file_hashes"][name]:
                raise ValueError("Archive differs from its audit: " + name)
    if audit.get("omitted_placement_ids") or audit.get("test_window") or not audit.get("stage_dressing"):
        raise ValueError("Use a full dressed painting without omissions.")
    return audit


def compare(before, after):
    if before.samefile(after):
        raise ValueError("Use two separate build folders.")
    a, b = map(inspect_build, (before, after))
    for key in (
        "stage",
        "revision",
        "game_build",
        "project_sha256",
        "writers",
        "ground_cache_key",
        "ground_cache_reused",
        "painted_instances",
        "sector_stations_m",
        "stage_dressing",
        "replay_cameras",
        "container_roles",
        "container_chunks",
        "file_hashes",
    ):
        if a[key] != b[key]:
            raise ValueError("Different builds: " + key)
    return {
        "matched_archives": len(a["file_hashes"]),
        "painted": a["painted_instances"],
        "spectators": a["stage_dressing"]["people"],
        "dressing_cells": len(a["stage_dressing"]["cells"]),
        "cameras": a["replay_cameras"]["cameras"],
        "plan_s": [row["build_timings"]["stage_dressing_and_camera_plan"] for row in (a, b)],
        "build_s": [row["seconds"] for row in (a, b)],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    inputs = parser.parse_args()
    print(json.dumps(compare(inputs.before, inputs.after), indent=2))
