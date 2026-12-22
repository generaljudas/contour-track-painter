# ACR community stages · Windows public beta

**[Download El Habal and Pánuco](https://generaljudas.github.io/contour-track-painter/)** · [El Habal 1.0.19.7 checksums and source](https://github.com/generaljudas/contour-track-painter/releases/tag/el-habal-v1.0.19.7) · [Pánuco 1.0.16.7 checksums and source](https://github.com/generaljudas/contour-track-painter/releases/tag/stages-2026.12.21)

**[Free Draw Hairpin Test](https://github.com/generaljudas/contour-track-painter/releases/tag/free-draw-hairpin-v1)** is a separate experimental 1.31 km Forward stage with a 156 m descent, 92,406 autofill placements, 342 spectators and the 360° desert surround. It is built from the original Free Draw road. The release includes the editable project and sketch for Contour 0.3.3, plus Windows Setup and ACRLauncher Edition installers. Keep any editor-managed copy with Contour.

### Gold Hill short installer test

[Gold Hill Edition 1](https://github.com/generaljudas/contour-track-painter/releases/tag/gold-hill-v1.1) is the 69 m **FENCING/CONES TEST - Dunes (Forward)** copy with six tables on each side. Choose **Contour-Gold-Hill-Setup.exe** for direct installation or **Contour-Gold-Hill-ACRLauncher-Edition.exe** to create an ACR Launcher ZIP. Use one method only. Keep any editor-managed copy in Contour. The original 24-placement showcase is separate.

If 1.0.15.1 stopped at reconstruction with both REBUILD and TEMP-CLEANUP, close it and use the matching 1.0.16.1 download above. The new installer can reopen and remove its temporary files on Windows with the classic path limit. Leave Windows settings and existing files alone. An already working installation needs no change.

Use offline Free Practice → Change Rally Stage → Contour Stages. Check the stage name, both rows of tables, the start and the finish. If setup stops, send **Copy report** and the installer name. Keep generated files on your PC.

### ACRLauncher Edition

Use this separate Windows download for a first install with [VictorLab75’s ACR Launcher](https://github.com/VictorLab75/AssettoCorsaRally-Launcher/blob/v0.1.0/docs/README.md#install-mods). If you already installed this stage with the editor or standard Setup, keep managing it there. Installing both can create a duplicate.

1. Close ACR. Run the ACRLauncher Edition EXE and choose **Create launcher ZIP**. Allow several minutes.
2. Choose **Show ZIP**. In ACR Launcher, choose **Install mods…** and open the ZIP without extracting it. Confirm the single matching Contour mod and choose **Install**.
3. Choose **Launch**. Find **Contour Stages → your stage → Forward** in offline Free Practice. Manage or remove this copy in ACR Launcher.

The ZIP contains local game data. Keep it on this PC. You can delete it after importing. Reopen the EXE to find or rebuild it. A valid ZIP can be reused. If the EXE stops, use **Copy report**. Once imported, use the launcher’s merge report for missing stages.

For a maintainer build pass `--launcher-zip` to `driver/package_trial.py` with the approved sources for El Habal and Pánuco (Edition 7) and Castle Creek (Edition 8), using a separate output directory. Test the resulting private ZIP with ModInstaller.Plan, Install and TableMerge.Run against an isolated game. Compare all previous menu links, one new Forward route and photo, the nine file hashes and unrelated files before publishing the EXE. Keep the ZIP out of the release.

If the car revs but stays still at the start, try **Complete start** with handbrake assist off. This helped during a keyboard test on Pánuco. ACR’s Quick start setting is separate from the optional Quick Drive app. Use the same tool for installation, updates and removal. Quick Drive can start a session for a recognized stage. It cannot repair an installation.

### Standard Setup

Each standard download includes one Forward stage recipe, the corresponding loading photograph and its own build and maintenance tools. Drivers need a licensed Steam copy of ACR build 26756580, Windows x64 and .NET Framework 4.8. No editor, Python installation, Quick Drive or separate stage manager is required. This tool lives alongside Contour to share its local stage writer, file validation, Free Practice menu updates and recovery logic.

Use the public installers only. Earlier trials, binary differences, cooked game files and recovery copies must stay private. See the [recipe audit and limitations](AUDIT.md), [notice](NOTICE.md) and [component terms](../docs/licensing.md).

| Stage | Forward | Recipe | Windows EXE | Six local files |
| --- | ---: | ---: | ---: | ---: |
| El Habal – La Noria | 6.20 km | 41.2 MB | 157.6 MB | 2.57 GB |
| Pánuco – Copala | 13.35 km | 73.1 MB | 188.5 MB | 2.21 GB |

Sizes are decimal. Allow several minutes for local reconstruction. Build time depends on the processor, memory and storage. Verification, copying, menu work, caching and backups take additional time and space.

## Driver experience

### Temporary files during reconstruction

If Stage Doctor reports `UNKNOWN-6C645F1D-REVIEW` with Windows error 145 during reconstruction, Setup stopped before changing your game. Close Setup and ACR. Download the matching installer above for El Habal (1.0.19.7) or Pánuco (1.0.16.7) and try again. Both editions now handle long temporary paths on Windows and retry cleanup. Keep your files in place. If it happens again, use **Copy report**.

Setup 1.0.15 adds automatic retries for temporary folder cleanup in standard Setup and ACRLauncher Edition. Check the version in Stage Doctor. Older downloads and saved maintenance tools keep their original behavior. If you see `TEMP-CLEANUP` alongside another error, follow the first message in the report.

### Castle Creek Edition 8 in Setup 1.0.10.8

Castle Creek downloads are paused. Manage existing copies with the original installation tool. The 6.70 km timed stage now continues through the downhill bends to a gently rising finish straight. Allow 350 m after the line to brake for the marshal. Updated desert autofill covers the whole route. The stage ID and loading photo are unchanged.

Drivers who already have El Habal or Pánuco under Contour Stages can leave their Edition 7 stages installed.

### Oodle-compressed source tables in Setup 1.0.12.7

Pánuco Setup can now read supported Oodle blocks when checking a mod’s contribution to the ACR Launcher menu. If an earlier download stopped on Oodle compression, use the new download with ACR and ACR Launcher closed. If Setup still stops, select **Copy report** and leave your mods in place.

### Source table reports in Setup 1.0.11.7

If an earlier Pánuco installer stopped with `MENU-READ`, open Setup 1.0.11.7 with the game and ACR Launcher closed. If Setup still stops, choose **Copy report** and send it to the stage creator. The report distinguishes a failed source table from a failed combined menu and includes the table, priority and reason.

### Worldlaps and ACR Launcher in Setup 1.0.9.7

If Setup 1.0.8.7 reported `MENU-READ` for levels after ACR Launcher combined your stages, close the game and launcher and open the latest download. Leave the other stages installed. Stage Doctor now reads the fixed-size world references in the combined levels table. Edition 7 recipes, loading photos and installed routes are unchanged.

### Contour Stages in Setup 1.0.8.7

The menu update adds a **Contour Stages** rally card to offline Free Practice. It is a dedicated category alongside the existing game and other stage makers' rallies. Stage Doctor accepts earlier Wales entries and reports which category the game menu currently uses. Drivers with a verified edition 7 Wales entry can review **Update stage** using the newer installer, which reuses their verified world and paint files. In the ACR Launcher layout, the update replaces superseded owned menu inputs so the older Wales membership cannot be reintroduced by a merge. Other stage registrations and Quick Drive catalogs are preserved.

Update each older stage separately. Contour does not use the launcher's generated Mod Stages row, which can replace explicitly registered stage links when it discovers unlisted worlds.

### Stage Doctor in Setup 1.0.8.7

[Stage maker integration and release checks](MENU-COMPATIBILITY.md)

Open the same installer after a change to check the menu. Stage Doctor shows whether each Contour stage has the correct level, Forward entry, rally category and loading photo. It reports the likely provider of each table and any missing references. Unrelated indexed mods can stay in place. Unsupported menu writers, unreadable packages, priority conflicts and uncertain ownership stop review. Keep all files in place and use **Copy report**. See [support decisions](STAGE-DOCTOR.md#support-decisions).

The installer verifies its own changes. If ACR Launcher manages the final list, Setup reports that it is waiting. After an ordinary launcher start, close ACR and the launcher, then reopen Setup for the read-only check. Do not force a merge for an unidentified combined menu.

### ACR Launcher compatibility in Setup 1.0.8.7

If you use VictorLab75’s ACR Launcher, close the game and the launcher before opening the new installer. Setup recognizes the launcher’s layout and keeps the three Contour stages in their own group. Leave your other mods where they are. Setup now checks higher numbered combined menus generated by ACR Launcher and reads Worldlaps Forward entries. If an older download stopped on a menu warning, try again with the new one.

If Setup says **Waiting for ACR Launcher**, reopen **ACR Launcher** and choose **Launch**. Wait for the game to start, then check offline **Free Practice → Change Rally Stage → Contour Stages**. If Setup stops, leave all menus in place and choose **Copy report**. See [compatibility notes](STAGE-DOCTOR.md#acr-launcher-compatibility).

### Standard installation

Close ACR and open the named Contour stage download. Keep the Contour prefix. The game-running check treats filenames starting with ACR followed by a hyphen as game processes. Select **Review installation**. The program locates Steam, checks for conflicts, builds from local game files in a private workspace and verifies the exact output. Expand the summary to review the files. Only **Install stage** applies the approved plan. **Open ACR** starts the game through Steam. Use offline Free Practice and look under **Contour Stages**. The tool cannot enforce offline use or protect against leaderboard submissions.

Open the same download to **Verify and repair** or **Uninstall**. To upgrade, download the latest installer for each stage and choose **Update stage**. The original download only contains the edition you saved. An older download cannot downgrade an installed stage. Windows **Settings → Apps → Installed apps** lists each stage under **ACR Stage** and runs its saved maintenance tool even after the original download is deleted. Interrupted operations may require **Recover**. Removing the final managed stage can restore the stock menu when the entire inventory matches. Other removals rebuild the shared menu for the surviving stages. The editor and Quick Drive keep their existing removal defaults.

## When Setup says another installation owns the stage

Keep ACR closed. Setup identifies an existing installation even if another check prevents changes. For an editor installation, **Keep copy** closes Setup. **Review replacement** prepares the download and shows the exact changes. Only **Replace editor copy** replaces the playable version, including its local edits. Your drafts and projects stay intact. Use Setup to manage the replacement.

For a Setup installation, **Already installed** shows the installed edition. Choose **Review update** for an available update or **Verify and repair** to check the same edition and restore missing private files. Older downloads cannot downgrade a newer edition. If ACR Launcher supplies the combined menu, close it before review and choose **Launch** in ACR Launcher after installation to refresh the menu.

If Setup stops, click **Copy report** and paste it into your reply. Click **Stage Doctor** to see the report first. Nothing is sent automatically. Older downloads with **Copy support code** can still share that code.

Stage Doctor is built into Setup and the Windows maintenance tool it installs. If you already have edition 7, open the new download for checks without reinstalling. Older downloads and previously saved maintenance tools keep their original screens. See the [support guide](STAGE-DOCTOR.md) for the checks, sample reply, code reference and Windows screen previews.

## Storage and ownership

- [Setup.cs](Setup.cs) verifies the kit, maintenance executable and recipe against compiled digests. These community builds are unsigned. Windows may show an unknown publisher warning. A checksum alone cannot identify the publisher. Do not disable Windows protections.
- [worker.py](worker.py) checks files and package dependencies, writes a menu for the local installation and updates the optional Quick Drive catalog. An ambiguous Steam library, incompatible menu, redirected folder or unverifiable installation blocks installation. Missing driver files can be rebuilt. Changed files are left untouched.
- Driver state, recovery copies and per-stage maintenance kits need additional space under `%LOCALAPPDATA%\ContourDrivers`. [maintenance.py](maintenance.py) uses the current user's Windows uninstall registry. Setup budgets for actual files plus 10% of each affected volume capped at 5 GiB, with another 256 MiB of headroom. A missing-file repair builds the entire stage in temporary storage, then restores just the missing files. There is no automatic pruning of recovery copies. A running maintenance stub may remain until Windows releases it.

Setup shows the first two findings on the error screen and includes the full set of findings in the report. Each code includes the phase (`OPEN`, `REVIEW` or `APPLY`). Setup can offer to replace a verified leftover listing during review. Cancel leaves the listing in place.

## Edition 7 spectators

El Habal and Pánuco keep their stage IDs. To get the extra spectators on an earlier standalone installation, download the stage again and choose **Update stage**.

The [crowd planner](crowd_banks.py) adds standing groups after the base layout is complete. It ranks bends, crests and dips along the timed road, prefers the inside bank and tries the approach and exit if the turn itself has little safe ground. It then looks for longer gaps. Existing people, runner paths, boards, tape, painted objects and replay sightlines take priority. The stage-wide budget is 340 standing spectators per timed kilometre, including the original crowd. An unsuitable site stays empty. The default editor preview and new projects keep their original plans.

For historical Edition 7 comparisons with edition 6, preserve the previous release's audit before rebuilding. Compare the original dressing cell hashes in order. Every original package must retain its digest except the painting's level map, which links the extra cells. The additions must be complete groups with crowd audio and matching contact boxes. Check each previous replay camera, photo, gate, runner and tape run. See [the verification notes](AUDIT.md) for the driving checks that still need a person.

## Maintainer workflow

For Gold Hill, extract the embedded `kit.zip` resource from the archived [Castle Creek Setup 1.0.14.8](https://github.com/generaljudas/contour-track-painter/releases/download/stages-2026.12.19/Contour-Castle-Creek-Setup.exe) without running it. Check its [pinned hash](gold_hill_kit.py). Pass this ZIP as the first argument and the published `gold-hill.source` as the recipe. Build each variant into a new folder.

```powershell
& $python -I -B driver/package_trial.py $castleKit "$out/setup" "$out/gold-hill.source"
& $python -I -B driver/package_trial.py $castleKit "$out/launcher" "$out/gold-hill.source" --launcher-zip
```

Use `--verify` on both EXEs. For isolated worker tests extract the new kit and run its `runtime/python/python.exe -I -B unpack_runtime.py` once in the extraction directory. The embedded interpreter expands the XZ archive before either worker starts. No external Python or Node installation is required. See the [audit](AUDIT.md) for the exact source and the compact runtime.

Use the public checkout and the verified [Windows 0.3.0](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.0) extraction. Use private output folders outside Git and a disposable profile. Each source pair consists of the track's `road.json` and the frozen `project.trackpaint.json`. The exporter uses the approved saved photographs for El Habal and Pánuco. Supply the separate Castle Creek PNG as `$castlePhoto`. The exporter and packager need no access to the game. Each recipe includes exactly one checked 1920 × 1080 PNG. The packager verifies the base manifest and uses the Windows x64 .NET Framework compiler. Each stage gets a separate kit and output directory.

```powershell
$python = Join-Path $base 'runtime/python/python.exe'
& $python -I -B driver/export_source.py el-habal $habalRoad $habalDraft "$out/el-habal.source"
& $python -I -B driver/export_source.py panuco-forward $panucoRoad $panucoDraft "$out/panuco-forward.source"
& $python -I -B driver/export_source.py castle-creek $castleRoad $castleDraft "$out/castle-creek.source" --photo $castlePhoto
& $python -I -B driver/package_trial.py $base "$out/installers" "$out/el-habal.source" "$out/panuco-forward.source" "$out/castle-creek.source"
```

Use `--verify` on each EXE to unpack and check embedded resources without starting the install worker. To reproduce the package comparison, extract the corresponding `kit.zip` to an empty directory. Use its Python, set `LOCALAPPDATA` to a disposable profile and `CONTOUR_GAME_ROOT` to the supported read-only game source. Give the comparison tool the archive, reference build directory for the same edition, new private rebuild directory and new report path.

```powershell
& "$kit/runtime/python/python.exe" -I -B driver/verify_photos.py "$out/el-habal.source" "$out/panuco-forward.source" "$out/castle-creek.source"
& "$kit/runtime/python/python.exe" -I -B driver/compare_source.py "$out/el-habal.source" $habalBuild "$out/check-habal" "$out/habal.json" --cook
```

The photo check verifies every visible pixel against its recipe and all three menu entries in a temporary directory. Compare the rebuild JSON with the matching [checksums](checksums) as parsed objects. These files contain only hashes, sizes, identifiers, timing and roles. Any new edition requires a fresh provenance review, input and output pins, a new version and a separate install trial. Keep installer archives, generated game files, private output and Windows binaries outside the repository. The public page in [docs](../docs/index.html) uses the three approved frames and route outlines derived from the road data. Publish its companion materials with the versioned stage release, keeping the latest Contour editor release separate.

## Tests

Run `python -I -B driver/test_driver.py` for the driver unit tests and `python -I -B build/OfflineChecks.py` with the [development dependencies](../docs/development.md) for the offline suites.

[smoke.py](smoke.py) is for a fresh, isolated Steam fixture only. Run with an extracted kit’s Python in isolated mode and give the fixture root as its argument. Provide an empty `profile/ContourDrivers`, a disposable `steam/steamapps/appmanifest_3917090.acf` for `ACR Fixture`, and local stock indexes and all required data under `steam/steamapps/common/ACR Fixture/acr/Content/Paks`. No executable or prior mods belong there. Each `kits/<slug>/` must contain its extracted runtime, original `kit.zip`, `Maintain.exe` and matching `stage.recipe`. The fixture simulates a closed game and uses a temporary HKCU key outside Installed apps. Never use a live game or profile for this test. See [the audit](AUDIT.md) for the specific checks and limits of the latest run.
