# Playable stages and older Windows installers

[Release status](../docs/status.md) · [Editor showcases](../docs/beta.md) · [Engineering guide](../docs/engineering.md)

## Christmas Rally R2

[Download El Habal, Pánuco, Free Draw Hairpin Test or Kuri Bush](https://generaljudas.github.io/contour-track-painter/). The R2 release supplies playable stage files for **Assetto Corsa Rally Steam build 26756580** on Windows. No installer EXE or editor is required.

1. **Get one complete ZIP per stage.** For Kuri Bush, [download and join both parts](https://generaljudas.github.io/contour-track-painter/#join-kuri) on the same device. Allow 11 GB for the parts, joined ZIP and installed stage. Keep the resulting `Kuri-Bush-R2.zip` for installation. The in-game label **Kuri Bush – Desert R1** is unchanged.
2. **Verify the complete ZIP.** Compare its hash with the exact filename in the [R2 release notes and SHA-256 list](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2). For example, open PowerShell in the download folder and run `Get-FileHash -Algorithm SHA256 -LiteralPath '.\Kuri-Bush-R2.zip'`. If the values differ, stop and check the download.
3. **Check ownership.** Close ACR. Look for copies of the same stage, including disabled mods, editor installations and event packs. Use the original tool to remove the previous copy before switching. Keep projects and receipts.
4. **Install and drive.** In ACR Launcher, choose **Install mods**, select the unopened ZIP, confirm the stage and choose **Install**. Repeat for each stage. Choose **Launch** to merge the menus, then **offline Free Practice → Change Rally Stage → Contour Stages → your stage → Forward**. For a single stage on a clean game, use the [manual installation guide](https://generaljudas.github.io/contour-track-painter/#install).

To remove a launcher import, close ACR, remove the mod in ACR Launcher and refresh the menu. For a manual installation, compare against the ZIP and remove only the unchanged files you added. [Troubleshooting and removal](https://generaljudas.github.io/contour-track-painter/#help)

## Older Windows installers

The rest of this guide covers earlier **Contour Setup** and **ACRLauncher Edition** executables. Use it to maintain existing installations and reproduce historical builds. The R2 ZIPs work directly in ACR Launcher. Setup’s **Update stage**, **Verify and repair** and **Stage Doctor** belong to the older tools.

[Archived Pánuco 1.0.20.9](https://github.com/generaljudas/contour-track-painter/releases/tag/panuco-forward-v1.0.20.9) · [Archived El Habal 1.0.20.8 and Hairpin 1.0.20.2](https://github.com/generaljudas/contour-track-painter/releases/tag/stages-2026.12.22) · [Original Hairpin sketch and project](https://github.com/generaljudas/contour-track-painter/releases/tag/free-draw-hairpin-v1)

### Gold Hill short installer test

[Gold Hill Edition 1](https://github.com/generaljudas/contour-track-painter/releases/tag/gold-hill-v1.1) is the 69 m **FENCING/CONES TEST - Dunes (Forward)** copy with six tables on each side. Choose **Contour-Gold-Hill-Setup.exe** for direct installation or **Contour-Gold-Hill-ACRLauncher-Edition.exe** to create an ACR Launcher ZIP. Use one method only. Keep any editor-managed copy in Contour. The original 24-placement showcase is separate.

If 1.0.15.1 stopped at reconstruction with both REBUILD and TEMP-CLEANUP, close it and use the matching 1.0.16.1 download above. The new installer can reopen and remove its temporary files on Windows with the classic path limit. Leave Windows settings and existing files alone. An already working installation needs no change.

Use offline Free Practice → Change Rally Stage → Contour Stages. Check the stage name, both rows of tables, the start and the finish. If setup stops, send **Copy report** and the installer name. Keep generated files on your PC.

### ACRLauncher Edition

This earlier EXE builds a ZIP locally for [VictorLab75’s ACR Launcher](https://github.com/VictorLab75/AssettoCorsaRally-Launcher/blob/v0.1.0/docs/README.md#install-mods). Keep managing any editor or standard Setup installation with its original tool. Installing both can create a duplicate.

1. Close ACR. Run the ACRLauncher Edition EXE and choose **Create launcher ZIP**. Allow several minutes.
2. Choose **Show ZIP**. In ACR Launcher, choose **Install mods…** and open the ZIP without extracting it. Confirm the single matching Contour mod and choose **Install**.
3. Choose **Launch**. Find **Contour Stages → your stage → Forward** in offline Free Practice. Manage or remove this copy in ACR Launcher.

The ZIP contains local game data. Keep it on this PC. You can delete it after importing. Reopen the EXE to find or rebuild it. A valid ZIP can be reused. If the EXE stops, use **Copy report**. Once imported, use the launcher’s merge report for missing stages.

For a maintainer build, follow the [Imperial package instructions](#imperial-stage-installers). Test the generated ZIP with ModInstaller.Plan, Install and TableMerge.Run against an isolated game. Compare all previous menu links, one new Forward route and photo, the nine file hashes and unrelated files before publishing the EXE.

If the car revs but stays still at the start, try **Complete start** with handbrake assist off. This helped during a keyboard test on Pánuco. ACR’s Quick start setting is separate from the optional Quick Drive app. Use the same tool for installation, updates and removal. Quick Drive can start a session for a recognized stage. It cannot repair an installation.

### Standard Setup

Each standard download includes one Forward stage recipe, the corresponding loading photograph and its own build and maintenance tools. Drivers need a licensed Steam copy of ACR build 26756580, Windows x64 and .NET Framework 4.8. No editor, Python installation, Quick Drive or separate stage manager is required. This tool lives alongside Contour to share its local stage writer, file validation, Free Practice menu updates and recovery logic.

Use the public installers only. Earlier trials, binary differences, cooked game files and recovery copies must stay private. See the [recipe audit and limitations](AUDIT.md), [notice](NOTICE.md) and [component terms](../docs/licensing.md).

| Stage | Forward | Recipe | Windows EXE | Six local files |
| --- | ---: | ---: | ---: | ---: |
| El Habal – La Noria | 6.20 km | 80.1 MB | 196.6 MB | 2.79 GB |
| Pánuco – Copala | 13.35 km | 118.2 MB | 233.6 MB | 2.92 GB |
| Free Draw Hairpin Test | 1.31 km | 44.6 MB | 159.6 MB | 0.86 GB |

Sizes are decimal. Allow several minutes for local reconstruction. Build time depends on the processor, memory and storage. Verification, copying, menu work, caching and backups take additional time and space.

### Older Setup repairs and menu checks

| Installed tool or symptom | What to check |
| --- | --- |
| `TEMP-CLEANUP` or Windows error 145 during reconstruction | Setup 1.0.15 added retries. If a second error appears, follow the first message. Keep files in place and use **Copy report** if the issue persists. |
| Pánuco `MENU-READ` | 1.0.11.7 improved source-table reports. 1.0.12.7 added support for Oodle-compressed menu contributions. Close ACR and the launcher before review. |
| ACR Launcher supplies the combined menu | Stage Doctor, introduced in 1.0.8.7, checks the stage, Forward entry, category and loading photo. If Setup is waiting on the launcher, make an ordinary launch, close ACR and ACR Launcher, then reopen Setup to check the menu. Leave unrelated mods in place. |
| Earlier Contour stages under Wales | Setup 1.0.8.7 introduced the **Contour Stages** category. Check each installation’s edition and ownership before reviewing a menu update. Editor installations still use **Wales**. |
| Castle Creek Edition 8 | This 6.70 km legacy stage is outside R2. Manage it with its original installer. The earlier 6.36 km [survey example](../docs/survey-review.md#castle-creek-arizona) describes a different revision. |

[Version-by-version installer notes](https://github.com/generaljudas/contour-track-painter/blob/v0.3.26/driver/README.md#driver-experience) · [Menu integration](MENU-COMPATIBILITY.md) · [Support decisions](STAGE-DOCTOR.md#support-decisions)

If Setup says **Waiting for ACR Launcher**, reopen **ACR Launcher** and choose **Launch**. Wait for the game to start, then check offline **Free Practice → Change Rally Stage → Contour Stages**. If Setup stops, leave all menus in place and choose **Copy report**. See [compatibility notes](STAGE-DOCTOR.md#acr-launcher-compatibility).

### Standard installation

Close ACR and open the original Setup EXE. Keep its Contour filename prefix so the game-running check can distinguish it from ACR processes. **Review installation** locates Steam, checks for conflicts, reconstructs the stage locally and verifies output. Expand the summary to review the files. **Install stage** applies the plan. **Open ACR** starts the game through Steam. Choose offline Free Practice. Setup cannot enforce offline use or prevent leaderboard submissions.

Reopen the same Setup EXE for **Verify and repair** or **Uninstall**. Windows **Settings → Apps → Installed apps** also lists each stage under **ACR Stage** and runs its saved maintenance tool. **Update stage** requires a newer compatible Setup EXE. Older editions cannot downgrade a stage. Interrupted operations may require **Recover**. Removing the final managed stage can restore the stock menu when the entire inventory matches. Other removals rebuild the menu for the surviving stages.

## When Setup says another installation owns the stage

Keep ACR closed. Setup identifies an existing installation even if another check prevents changes. For an editor installation, **Keep copy** closes Setup. **Review replacement** prepares the download and shows the exact changes. Only **Replace editor copy** replaces the playable version, including its local edits. Your drafts and projects stay intact. Use Setup to manage the replacement.

For a Setup installation, **Already installed** shows the installed edition. Choose **Review update** for an available update or **Verify and repair** to check the same edition and restore missing private files. Older downloads cannot downgrade a newer edition. If ACR Launcher supplies the combined menu, close it before review and choose **Launch** in ACR Launcher after installation to refresh the menu.

If Setup stops, preview the **Stage Doctor** report and choose **Copy report**. Review it before sharing. Nothing is sent automatically. Older downloads with **Copy support code** can still share that code.

Stage Doctor is built into Setup and the Windows maintenance tool it installs. Open the matching Setup EXE to check without reinstalling. The [support guide](STAGE-DOCTOR.md) explains the checks and codes.

## Storage and ownership

- [Setup.cs](Setup.cs) verifies the kit, maintenance executable and recipe against compiled digests. These community builds are unsigned. Windows may show an unknown publisher warning. A checksum alone cannot identify the publisher. Do not disable Windows protections.
- [worker.py](worker.py) checks files and package dependencies, writes a menu for the local installation and updates the optional Quick Drive catalog. An ambiguous Steam library, incompatible menu, redirected folder or unverifiable installation blocks installation. Missing driver files can be rebuilt. Changed files are left untouched.
- Driver state, recovery copies and per-stage maintenance kits need additional space under `%LOCALAPPDATA%\ContourDrivers`. [maintenance.py](maintenance.py) uses the current user's Windows uninstall registry. Setup budgets for actual files plus 10% of each affected volume capped at 5 GiB, with another 256 MiB of headroom. A missing-file repair builds the entire stage in temporary storage, then restores just the missing files. There is no automatic pruning of recovery copies. A running maintenance stub may remain until Windows releases it.

Setup shows the first two findings on the error screen and includes the full set of findings in the report. Each code includes the phase (`OPEN`, `REVIEW` or `APPLY`). Setup can offer to replace a verified leftover listing during review. Cancel leaves the listing in place.

## Edition 7 spectators

The historical Edition 7 update added spectators while preserving the El Habal and Pánuco stage IDs.

The [crowd planner](crowd_banks.py) adds standing groups after the base layout is complete. It ranks bends, crests and dips along the timed road, prefers the inside bank and tries the approach and exit if the turn itself has little safe ground. It then looks for longer gaps. Existing people, runner paths, boards, tape, painted objects and replay sightlines take priority. The stage-wide budget is 340 standing spectators per timed kilometre, including the original crowd. An unsuitable site stays empty. The default editor preview and new projects keep their original plans.

For historical Edition 7 comparisons with edition 6, preserve the previous release's audit before rebuilding. Compare the original dressing cell hashes in order. Every original package must retain its digest except the painting's level map, which links the extra cells. The additions must be complete groups with crowd audio and matching contact boxes. Check each previous replay camera, photo, gate, runner and tape run. See [the verification notes](AUDIT.md) for the driving checks that still need a person.

## Maintainer workflow

For Gold Hill, extract the embedded `kit.zip` resource from the archived [Castle Creek Setup 1.0.14.8](https://github.com/generaljudas/contour-track-painter/releases/download/stages-2026.12.19/Contour-Castle-Creek-Setup.exe) without running it. Check its [pinned hash](gold_hill_kit.py). Pass this ZIP as the first argument and the published `gold-hill.source` as the recipe. Build each variant into a new folder.

```powershell
& $python -I -B driver/package_trial.py $castleKit "$out/setup" "$out/gold-hill.source"
& $python -I -B driver/package_trial.py $castleKit "$out/launcher" "$out/gold-hill.source" --launcher-zip
```

Use `--verify` on both EXEs. For isolated worker tests extract the new kit and run its `runtime/python/python.exe -I -B unpack_runtime.py` once in the extraction directory. The embedded interpreter expands the XZ archive before either worker starts. No external Python or Node installation is required. See the [audit](AUDIT.md) for the exact source and the compact runtime.

### Imperial stage installers

Use the public checkout and the verified Windows [0.3.23 runtime](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.23). Supply the three reviewed `stage.recipe` resources as `el-habal.source`, `panuco-forward.source` and `free-draw-hairpin.source`. Each is a standard ZIP embedded in its matching EXE. Confirm the full SHA-256 against [the source pins](source_recipe.py). The recipe contains a road, painting, loading image, survey crop, edge foliage and camber instructions. The historical three-file export tool only produces earlier inputs.

```powershell
$python = Join-Path $base 'runtime/python/python.exe'
$recipes = @("$out/el-habal.source", "$out/panuco-forward.source", "$out/free-draw-hairpin.source")
& $python -I -B driver/package_trial.py $base "$out/setup" @recipes
& $python -I -B driver/package_trial.py $base "$out/launcher" @recipes --launcher-zip
```

Use `--verify` on each EXE. Compare the shared runtime files, six rebuilt output sizes and hashes, and each launcher's independent menu. Keep the nine-file ZIP generated for ACR Launcher on the test PC. Verify its menu merge and the standard installer’s installation and removal against isolated fixtures.

## Tests

Run `python -I -B driver/test_driver.py` for the driver unit tests and `python -I -B build/OfflineChecks.py` with the [development dependencies](../docs/development.md) for the offline suites.

[smoke.py](smoke.py) is for a fresh, isolated Steam fixture only. Run with an extracted kit’s Python in isolated mode and give the fixture root as its argument. Provide an empty `profile/ContourDrivers`, a disposable `steam/steamapps/appmanifest_3917090.acf` for `ACR Fixture`, and local stock indexes and all required data under `steam/steamapps/common/ACR Fixture/acr/Content/Paks`. No executable or prior mods belong there. Each `kits/<slug>/` must contain its extracted runtime, original `kit.zip`, `Maintain.exe` and matching `stage.recipe`. The fixture simulates a closed game and uses a temporary HKCU key outside Installed apps. Never use a live game or profile for this test. See [the audit](AUDIT.md) for the specific checks and limits of the latest run.
