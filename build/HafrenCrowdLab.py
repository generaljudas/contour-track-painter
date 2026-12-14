"""Rebuild and compare every paint chunk of the accepted Hafren 115% test.

Requires the owner's two frozen local builds, route with native cache, a
matching packaged Contour worker, and the prepared Stage Lab checkout.
No launch, installation, registry writes or changes to existing projects.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

SOURCE_PAINTING = "a35b2493bbe8223f644c8a6e9c1f9bf3cf5bd62af1405f144d081c8eda04d8ba"
ACCEPTED_PAINTING = "30fb66691f24b7b34207306d095ca70cc17d4064be9bc6ced979950a1922c7a1"
ACCEPTED_CROWD = "9425fc6d154bae2ff7a9808fc9030b0d4a847fb894fea2b8ed1ce883c0e53f50"


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def obstacles(placements, cameras):
    """Measured recipe. Keep clear of trees, bushes, obstacles and replay eyes."""
    positions = []
    for item in placements:
        asset = item["asset"]
        name = asset.split("/")[-1]
        if any(word in name for word in ("Boxthorn", "Pine", "Smoketree", "Limestone")):
            radius = 0.65 if "Limestone" in name else 0.9 if "Boxthorn" in name else 1.6
            radius = radius * item["scale"] + 0.34
        elif "/Props/" in asset and "Pebbles" not in name:
            radius = 2.6 if ("Tent" in name or "Gantry" in name) else 1.24
        elif "HighGrass" in name:
            radius = 0.47 * item["scale"]
        else:
            continue
        positions.append([item["x"], item["y"], min(4, radius)])
    positions.extend([*shot.eye[:2], 1.55] for shot in cameras)
    return np.asarray(positions, dtype=float)


def paint(folder, audit):
    from stagegen.extract.iostore import Container

    (stem,) = [name for name, role in audit["container_roles"].items() if role == "paint"]
    require(Path(stem).name == stem, "Invalid painting archive name.")
    return Container(str(folder / (stem + ".utoc"))), audit["container_chunks"][stem]


def reproduce(args):
    work = args.work.resolve()
    inputs = (args.package, args.track, args.lab, args.source, args.accepted)
    for path in inputs:
        require(
            path.resolve().is_dir() and not work.is_relative_to(path.resolve()),
            "Keep the new check folder separate from all input directories.",
        )
    require("paks" not in work.as_posix().lower().split("/"), "Use a scratch folder outside the game.")
    work.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ACR_", "CONTOUR_", "PYTHON"))}
    os.environ.update(
        LOCALAPPDATA=str(work / "profile"),
        CONTOUR_DATA=str(work / "workspace"),
        ACR_STAGE_LAB=str(args.package / "engine"),
        CONTOUR_BUNDLED_ENGINE="1",
    )
    # The portable decoder and reader live in the package. Use the checked-out
    # app sources for the actual survey, material, camera and streaming logic.
    sys.path.insert(0, str(args.package))
    import application

    require(Path(application.__file__).parent.resolve() == args.package, "Wrong decoder runtime.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    import project
    import new_stage_cook
    import continuous_ground
    import horizon
    import replay_native
    from host import FORWARD
    from stagegen.build.rename import level_renamer, rename_package
    from stagegen.extract.iostore import Container

    original = read(args.source / "audit.json")
    accepted = read(args.accepted / "audit.json")
    doc = read(args.source / "project.trackpaint.json")
    require(
        project.fingerprint(doc) == original["project_sha256"] == SOURCE_PAINTING, "Wrong source painting."
    )
    key = accepted["stage"]
    require(
        args.track.name == key and read(args.track / "stage.json")["key"] == key,
        "Use the accepted track with its original cache.",
    )
    target = work / "workspace" / "tracks" / key
    target.mkdir(parents=True)
    for name in ("road.json", "stage.json", "sample.json"):
        shutil.copyfile(args.track / name, target / name)
    import imported_track

    imported_track.refresh(project.STAGES)
    track = project.track(key)
    doc.update(
        stage=key, revision=track.revision, far_away={"preset": "continuous_dunes"}, road_texture_width_m=5.5
    )
    require(
        project.fingerprint(doc) == accepted["project_sha256"] == ACCEPTED_PAINTING, "Wrong target painting."
    )
    cache = args.track / "native-cache" / accepted["ground_cache_key"]
    metadata = read(cache / "contour-ground.json")
    world = cache / (metadata["stem"] + ".utoc")
    game = project.game()
    require(
        game.build == accepted["game_build"] == original["game_build"] == "26756580", "Unsupported ACR build."
    )
    require(metadata["native_world"]["level"] == track.level == accepted["level"], "Unexpected world.")
    require(
        original["native_world"]["origin_ue_m"]
        == metadata["native_world"]["origin_ue_m"]
        == track.fit["origin_ue_m"],
        "Track origin changed.",
    )
    placements = doc["added"]
    shots = replay_native.plan(track, iter(placements))
    np.save(work / "obstacles.npy", obstacles(placements, shots))
    # A separate process contains the private reflection map. Do not ship it
    # in the game-independent editor, its catalog, or any shareable project.
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(args.lab / "tools" / "hafren_spectators.py"),
            "--world",
            str(world),
            "--road",
            str(target / "road.json"),
            "--obstacles",
            str(work / "obstacles.npy"),
            "--output",
            str(work / "crowds"),
        ],
        check=True,
        env=env,
    )
    manifest = work / "crowds" / "manifest.json"
    require(
        hashlib.sha256(manifest.read_bytes()).hexdigest()
        == accepted["crowd_manifest_sha256"]
        == ACCEPTED_CROWD,
        "Crowd layout, links or package bytes changed.",
    )
    crowds = read(manifest)
    source, prior = paint(args.source, original)
    reference, expected = paint(args.accepted, accepted)
    checked = set()

    def verify(path, raw):
        require(
            path not in checked
            and hashlib.sha256(raw).hexdigest() == expected[path]
            and raw == reference.read(path),
            "Changed or duplicate chunk " + path,
        )
        checked.add(path)

    main = "acr/Content/Levels/" + track.level + ".umap"
    prefix = main[:-5] + "/_Generated_/"
    base = Container(str(world))
    extra = []
    for r in crowds["rows"]:
        filename = r["copy_id"] + ".umap"
        require((prefix + filename in base.files) == r["override"], "Wrong replacement scope.")
        verify(prefix + filename, (work / "crowds" / "extras" / filename).read_bytes())
        if not r["override"]:
            extra.append(r)
    forward_path = prefix + FORWARD + ".umap"
    raw, art, ground = continuous_ground.apply(
        base.read(forward_path), game, track, print, doc["road_texture_width_m"]
    )
    raw, sky = horizon.apply(
        raw, track, doc["far_away"], print, ground_material=ground["material"], ground_art=art
    )
    raw, replay = replay_native.apply(raw, track, iter(placements), game.build, print)
    verify(forward_path, raw)
    for path, (_, blob) in art.items():
        verify(path, blob)
    require(sky["open_survey_edges"] == 0 and replay["cameras"] == 66, "Rim or camera regression.")
    print("Checking spatial streaming and retained fitted scenery.", flush=True)
    verify(main, new_stage_cook.stream_cells(base.read(main), original["records"] + extra, track))
    rename = level_renamer(original["level"], track.level)
    for record in original["records"]:
        path = prefix + record["copy_id"] + ".umap"
        old = path.replace(track.level, original["level"])
        raw = source.read(old)
        require(hashlib.sha256(raw).hexdigest() == prior[old], "Changed source scenery.")
        verify(path, rename_package(raw, rename))
    require(checked == set(reference.files) == set(expected), "Incomplete paint coverage.")
    report = dict(
        paint_chunks=len(checked),
        crowd_cells=len(crowds["rows"]),
        crowd=crowds["summary"],
        fitted_instances=len(placements),
        cameras=len(shots),
        transition=ground["transition"],
        open_survey_edges=sky["open_survey_edges"],
        installation=False,
    )
    (work / "verified.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"All {len(checked):,} paint chunks matched the driven stage.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("package", "track", "lab", "source", "accepted", "work"):
        cli.add_argument("--" + key, type=lambda value: Path(value).resolve(), required=True)
    reproduce(cli.parse_args())
