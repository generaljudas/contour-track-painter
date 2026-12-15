# ACR stage installer · private trial

This is the driver tool for the Contour repository. The source lives here so that the editor and the installer can use the same container validation, menu writer, ownership records and recovery logic. A Windows driver receives one executable per stage. Contour, Quick Drive, a separately installed Python and a local editor project are unnecessary. There is no change to the normal editor package or Quick Drive startup.

**Do not distribute these trial executables or recipes.** They contain unclassified literal bytes from local cooked output. A compressed difference can still contain game data. Neither template matching nor an identical reconstructed hash establishes permission. See [the trial notice](NOTICE.md), [component terms](../docs/licensing.md) and [investigation](https://github.com/generaljudas/contour-track-painter/pull/11). No game files, private recipes, stage artwork or executables belong in this directory.

## Driver experience

On a supported Windows x64 PC with .NET Framework 4.8 and Steam ACR build 26756580, close ACR, open the named download, choose **Review installation**, then **Install stage**. The installer finds the Steam library, checks for conflicts and reconstructs the files outside the mods directory. Expand the review to see exact changes. The confirmation is bound to that plan. **Open ACR** starts the game through Steam. Use offline Free Practice and select the stage under Wales. Check the exact in-game labels and drive each candidate before public release.

| Trial | Forward distance | Recipe | Single Windows file |
| --- | ---: | ---: | ---: |
| El Habal – La Noria | 6.00 km | 160.2 MB | ~267 MB |
| Pánuco – Copala | 13.35 km | 279.6 MB | ~386 MB |
| Castle Creek, Arizona | 6.36 km | 136.9 MB | ~244 MB |

Sizes are decimal. These are private measurements. All three target Forward. The Castle Creek build uses the installed custom survey identity and has no custom photo. Its source project remains outside this repository. No reverse or test route is included.

Open the same download for **Verify and repair** or **Uninstall**. A newer release of the same stage offers **Update stage**. Older versions cannot downgrade an installed stage. Search for **ACR Stage** in **Settings → Apps → Installed apps** to manage a stage after deleting the download. The per-user entry runs a locally saved maintenance tool. This first implementation keeps a separate verified runtime and recipe for each stage so that removing one cannot strand another. It leaves the previous content in recovery storage. A running maintenance stub may remain until Windows releases it.

## Boundaries and storage

- [Setup.cs](Setup.cs) verifies the embedded kit, maintenance executable and data recipe against compiled digests. A checksum protects against corruption. These private binaries are unsigned. Do not run untrusted installers, import arbitrary archives or disable Windows protections.
- [export_trial.py](export_trial.py) reads one complete approved local build and omits the creator's menu, profile and project. It freezes six files as explicit ranges from known local game packages plus compressed literal bytes. It checks the input digests and allocates an increasing paint priority per release. The stage ID and release number must be stable. Never publish different payloads under one release number.
- [recipe.py](recipe.py) bounds the data instructions and verifies the templates and exact reconstructed hashes. [worker.py](worker.py) checks private paths and declared imports, regenerates the local menu and uses the existing reviewed swap and removal transactions. It also refreshes the optional Quick Drive catalog. This is local assembly of a finished layout. No terrain generation, painting, vegetation search or replay planning runs on the driver PC.
- Driver state and cached packages live under `%LOCALAPPDATA%\ContourDrivers`. Contour's shared ownership registry, catalog and recovery service also maintain their existing per-user state. [maintenance.py](maintenance.py) registers one value set under the current user's Windows Uninstall key per stage. The driver refuses an editor-owned stage, an ambiguous library, redirected installation or unknown overlay. Existing third-party mods are outside this trial. Repair restores missing private files. It stops on files changed by another tool.
- Allow space for the download, a temporary expanded kit, the maintenance cache, staging, installed bytes and rollback copies. The planner reserves 10% free space on affected volumes. Three installed stages used about 6.69 GB before cache and recovery. There is no automatic backup pruning. The final removal can return to the stock menu only if the full remaining inventory agrees with the driver receipt. Other removals rebuild a shared menu for survivors. Ordinary editor and Quick Drive removals retain their existing defaults.
- Interrupted changes are journaled. Reopen the relevant download for **Recover**. Recovery refuses conflicting ownership and unexpected hashes. A simulated interruption covers a particular journal state, not every possible power loss. The launcher does not guarantee offline enforcement or protection against time submissions.

## Maintainer workflow

Use a clean public checkout, the extracted [Windows beta.6](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.0-beta.6) and the x64 .NET Framework compiler. The kit builder pins that package manifest and checks the files it uses. It substitutes this revision's stage-management module for the opt-in final removal path. Use new empty output directories outside the repo. Set `LOCALAPPDATA` and `CONTOUR_DATA` to disposable directories and `CONTOUR_GAME_ROOT` to the supported read-only game input **before** invoking any exporter. Do not point tests at the user's active installation.

```powershell
$python = Join-Path $base 'runtime/python/python.exe'
& $python -I -B driver/export_trial.py el-habal $habalBuild "$out/el-habal.recipe"
& $python -I -B driver/export_trial.py panuco-forward $panucoBuild "$out/panuco-forward.recipe"
& $python -I -B driver/export_trial.py castle-creek $castleBuild "$out/castle-creek.recipe"
& $python -I -B driver/package_trial.py $base "$out/trial" "$out/el-habal.recipe" "$out/panuco-forward.recipe" "$out/castle-creek.recipe"
```

The packager writes one self-contained EXE per input along with intermediate build files. Run the stage EXE with `--verify` to check embedded digests and unpack the kit without launching the worker. Use `--version 2` on a separate export to exercise an upgrade. Every candidate needs a fresh revision and package review before release.

## Verification

Run `python -I -B driver/test_driver.py` for the offline checks, also included in `build/OfflineChecks.py`. Run the installer and stage-management suites against an isolated profile as described in [development](../docs/development.md). For real file checks use [smoke.py](smoke.py) with the extracted kit's Python in isolated mode, assertions enabled, and a fresh fixture path as its argument.

The fixture must have a disposable `profile/ContourDrivers`, `steam/steamapps/appmanifest_3917090.acf` for `ACR Fixture`, and `steam/steamapps/common/ACR Fixture/acr/Content/Paks` containing the required local stock indexes and data. The test used copies of the indexes and stock payloads 0, 1, 20 and 23. No executable or existing mods belong in the fixture. Put each matching `kit.zip`, `Maintain.exe` and `stage.recipe` under `kits/<slug>/`. A separate run with `--update` uses `kits/el-habal/` and `kits/next/`. The harness simulates a closed game only after checking its fixture paths. It exercises a temporary HKCU key outside Installed apps. Never run the harness against a live profile.

The local Windows trial verified six exact private file hashes per stage, menu counts of 60 → 61 → 62 → 63 and back to 60, all Forward links and the two photos, a missing-file repair and Quick Drive catalog resolution. A separate same-content El Habal release exercised a higher overlay priority. A simulated interrupted update restored version 1. The final removal originally left a redundant three-file overlay. The opt-in removal path returned the isolated mods folder to empty, restored that removal and removed the stage again. File-level tests do not establish that a car spawns or finishes a stage.

**Public release remains blocked.** Resolve the remaining literal payloads, game permissions, photos, source data terms and notices. Confirm the Castle Creek survey and road-guide attribution. Review signing and distribution, test each real signed file and Windows maintenance entry on an independent gaming PC, and complete the offline driving, replay and performance checklist for each release. Keep game files and trial artifacts off GitHub.
