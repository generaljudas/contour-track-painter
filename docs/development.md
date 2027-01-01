# Developer guide

For installing Contour and making your first track, start with the [user guide](getting-started.md). This page covers developing the editor, testing a change and assembling the Windows package.

Use the public repository's `main` as your base. [Contribution workflow](../CONTRIBUTING.md)

| Start here | What to use |
| --- | --- |
| Locate a workflow, dependencies, checks and research | [Engineering index](engineering.md) |
| Compare a download with a local build | [Release status](status.md) |
| Update guides and run the link and version checks | [Maintain the documentation](#maintain-the-documentation) |
| Find the code and understand how projects are stored | [Architecture and workspaces](architecture.md) |
| Build and test the Windows stage installers | [Community stage installers](../driver/README.md) |
| Exercise a change from scripts or a development worker | [Automation API](../app/AUTOMATION.md) |
| Understand geometry, build reuse and recovery | [Stage generation decisions](integration.md) |
| Investigate foliage, terrain, streaming or frame times | [Stage performance study](stage-performance/README.md) and [offline verification](stage-performance/METHODS.md#verify-the-published-results) |
| Review evidence and what remains to test | [Showcase guide](beta.md) and [roadmap](roadmap.md) |

## Run from source and check a change

Use Python 3.12, Node.js 24 on PATH and the full `requirements.txt` lock. Run these commands from the repository root in PowerShell on Windows.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -B .\app\automation.py api.describe
& .\.venv\Scripts\python.exe -B .\build\OfflineChecks.py
```

On macOS, run the same checks with the local Python interpreter.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B build/OfflineChecks.py
```

The offline suite runs the editor tests and selected Python checks for survey input, road review, scenery, replays, install validation and recovery. It creates a disposable workspace and profile. Add `--survey north-wales-run` to measure replay planning on a prepared survey, or use `--ui-only` to run just the editor suites.

## Maintain the documentation

Use [the engineering index](engineering.md) to find the workflow. Keep one detailed explanation per topic and link to it from other guides. Put a feature in the guide for the people who use it, even if the change started in the build worker.

| What changed | Where the explanation belongs |
|---|---|
| A player can do something new | Update the relevant step in [Getting started](getting-started.md), [survey import](survey-review.md) or [showcases](beta.md). Mark a source-only step and give the current download’s alternative. |
| Files, interfaces or regression tests moved | Change the matching task in the [engineering index](engineering.md). Link the entry point, its dependency, the targeted test and the relevant evidence. Record changed boundaries in [architecture](architecture.md), [generation decisions](integration.md) or the [API contract](../app/AUTOMATION.md). |
| A trial succeeded or failed | Preserve the original build, conditions, limitations and driver verdict. Link the dated results from the [roadmap](roadmap.md). Keep the [performance study](stage-performance/README.md) as a baseline. |
| Code merged or a download shipped | Update [release status](status.md). Before publication keep the existing download links and note the behavior on main separately. At publication reconcile the [README](../README.md), user guide, [changelog](../CHANGELOG.md) and relevant stage or editor links. |

### Check the guides

Run these commands at the repository root with Git and Python 3.12. Stage new files first so the checker can see them in Git’s index. It reads the current working files and needs no game, profile, network or third-party Python libraries.

```sh
python -B build/CheckDocs.py
python -B -m unittest discover -s build -p "test_doc*.py"
python -B docs/stage-performance/verify.py
```

The [documentation job](../.github/workflows/offline.yml) runs the same checks on pull requests. It follows links from the README, checks paths, heading anchors and source line ranges, and checks the guide layout produced by [the Windows packager](../build/Package.py). A new guide needs an incoming link from the appropriate topic. Use repository-relative paths and meaningful heading links. For evidence tied to one revision, use a commit permalink.

The editor and stage downloads can change independently. The checks compare the published links in [status](status.md) with the README, player guide, stage download page and recovery catalog. Run `python -B build/CheckDocs.py --published` when reviewing a release to check the public GitHub metadata as well. This optional step reads release records only. Verify downloaded hashes and test the actual extracted package separately.

## Check the installed stage before a drive

Run `python -B build/StageStatus.py` with the same profile and environment as Contour.
Pass one or more exact stage IDs to limit the check or `--json` to see full fingerprints.
The [automation contract](../app/AUTOMATION.md#verify-an-installed-import) explains each field.
For a reviewed drive, `--expect pins.json` reads a map keyed by stage ID. Each entry needs
`plan_id`, `menu_provider`, `content`, `files` and `camber`. The last three are from the
`version` object. Any missing or mismatched pinned stage returns a nonzero exit code.
Unpinned stages have no approved comparison. Keep private receipts and pins out of Git.

An installed banked Forward stage can refresh its scenery from an intact matching snapshot.
Build & Install freezes the selected parent, restores original road and collision chunks in a
temporary folder and reapplies the installed edits once. Each survey row must match after
one translation. The rebuild keeps timing, notes, photo, width and horizon selection fixed.
For stages built before verge fitting, the refresh also fits the slopes beside the lane.
The two edge sections must match a separate camber repair of the original paint byte for
byte. Their horizontal footprint, triangles, colors and UVs must match the installed stage.
It rejects placeholders, missing placements and changes to the generated ID set.
Reconcile those cases from the original authoring data first. Pending plans from earlier
writers must be rebuilt. Restore still uses the original approved plan.

### Optional local drive protection

For a reviewed drive, keep an independent copy of the verified version and its complete
authoring snapshot. An opt-in workspace file `stage-protection.json` has format
`contour-stage-protection/1` and a `stages` object keyed by installed route ID. Each entry
extends the pin above with `recipe`, `edit_count`, `editor_stage`, `draft_id` and `baseline`
(the original working draft revision). Use only a verified editable source with the same
resolved road and complete placement snapshot. Keep official definitions immutable.
Choose **Maintain original** in Drafts to open that named draft. Ordinary Edit creates a separate route. Save preserves its previous revision. Save As
creates a separate experiment that cannot replace the protected drive.

Store drive pins only in the workspace. For a reviewed set, save the lowercase SHA-256
of the approved file in the adjacent `stage-protection.json.sha256`. Its presence makes
a missing or changed file an error. Keep independent backups of both files. Never
include them in app packages. Startup checks for new desktop releases as usual. If a
downloaded update lacks the drive protection module, Contour warns before restarting
and lets the user defer the update. Workspaces without pins need no extra steps.
The [automation guide](../app/AUTOMATION.md#locally-protected-drives) describes the
additional replacement check. The original test evidence stays frozen across intentional
installs. Inspect each new build before creating new drive evidence. Ordinary restore
and deletion of the working draft are blocked for tracked stages. Keep the original
managed rollback and an independent recovery worker. Test with ACR closed.

The editor checks sampled grass roots across the visible terrain, including the sand
outside the survey. For the supported grass families, a patch with more than 25 mm of
exposure or a deeply buried pivot is fitted to a local plane. A patch still above the
29 mm limit can shrink individually around its fixed horizontal pivot. The report counts
resized patches by step. An unresolved fit blocks the build. The original source poses
remain in the saved painting. Test both sides of each bank, slope appearance, density,
streaming, other species and frame rates separately before release.

On Windows the full suite also exercises the stage installer and maintenance screens with simulated failures. Follow the [Stage Doctor support guide](../driver/STAGE-DOCTOR.md) to keep the previews for visual review. Every new installer failure needs an actionable message, a support decision and an isolated reproduction test. Include combined failures so one problem cannot hide another.

For changes to personal editor experiments, run `node app/test_editor_lab.mjs` and `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File build/TestEditorExperiment.ps1 -App <output>` against a fresh Windows build. The latter opens a hidden practice window using the compiled editor, with generated test changes and a synthetic road. It does not start setup or the game. See [host and review setup](../helper/README.md#personal-editor-experiments-037).

Windows CI runs the offline suite and `build/TestDesktopUpdate.ps1`. Use Windows and an extracted package for stock-asset decoding, native cooks, installer fixtures and in-game checks. Record the results separately from offline tests.

### Personal tool validation

Build the [Wizard runtime](../helper/README.md#build-and-try-locally) first. Run the normal offline suite, then use the development Python environment for the two-survey check. Build a fresh host with the Wizard option and point both window checks at its output.

```powershell
node helper/runtime/test.mjs
python -B build/PersonalToolSmoke.py
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File build/TestPersonalTools.ps1 -App '<fresh host output>'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File build/TestEditorExperiment.ps1 -App '<fresh host output>'
```

The first window test opens the regular editor and bundled QuickJS worker with synthetic HTTP data in a temporary WebView2 profile. It replays the button reorganization conversation against a simulated planner, loads the actual Free Draw frame and checks that both controls occupy the same clickable rectangle in all four corners. It checks the single composer, native route and toolbar changes, stale previews, discard, apply, undo, redo, keep, settings, cleanup and shortcut launch after page reload. A simulated provider returns a chart through the desktop request path. The test closes chat and checks that the inspector still shows the chart. The survey check uses the bundled Hafren Ridge and North Wales Run with a synthetic catalog, writes disposable named drafts and fits exported placements. Neither uses the installed game. The second window test covers practice isolation. Before deployment verify a matching sponsor, prior client behavior, user profile migration, actual provider calls and a packaged upgrade. A new editor source fingerprint requires a matching practice host.

### Offline foliage studies

To study the Greece placement algorithm, measure catalog availability and tree
radii on the supported Windows build once. In a source checkout run the following
with a complete package's Python and decoder. Use a fresh JSON destination
outside the game. Re-measure after a game, statistical profile or decoding change.

```powershell
& '<package>/runtime/python/python.exe' -I -B build/FoliageStudy.py measure '<ACR root>' '<new measurements.json>'
```

The small private file contains the build, the statistical profile hash, missing
asset indices and tree radii in metres. It carries no geometry or instance
coordinates. Keep it outside Git. On either development machine, run the
following command with the prepared Python interpreter.

```sh
.venv/bin/python -B build/FoliageStudy.py study /path/to/measurements.json --starter hafren-ridge
```

This creates a temporary survey, runs the same seeded generation as the editor,
and reports counts, rejection reasons and signatures. It never saves a painting.
The exact signature covers the ordered IDs, asset names, positions, angles,
scales and radii. The rounded signature compares positions and radii at
millimetre precision and angles and scales to six decimal places. Compare
the road hash and counts first. Differences require inspection before relying
on a new machine's results. This experiment does not verify rendered grass,
materials, in-game performance, collision or an installed custom route.

## Guided LiDAR import and road review

Choose **New Track → Import LiDAR** for guided import. Saved starter drafts continue to open through **Drafts**. The prepared starter catalog and its automation endpoints remain available for offline and packaged fixtures. [Public releases](https://github.com/generaljudas/contour-track-painter/releases)

The importer uses laspy and lazrs for classified point clouds and pyproj for projection and GPX alignment. The package script copies the pinned distributions, native libraries, projection data and notices. The desktop worker preloads scientific and projection modules before its Windows stdin loop blocks. Exercise the desktop WebView with that pipe open as part of package validation.

The offline suite includes `test_survey_review`, `test_horizon`, `test_survey_curve.mjs` and `test_survey_ui.mjs`. Compare the preview with the Python spline before terrain following. Insert a handle on a bend and check that the fit receives identical control points. Drag near a neighbour, inspect the flagged bends, undo the move and check the fit again. Test a smooth hairpin separately from a crossing.

On a trace and a GPX guide, use **2** to insert twice, then **3** to highlight and remove a point between the handles. Check the surviving points and undo the deletion. Drag to pan in Delete and verify the guide stays fixed. Check **1** and **Esc** return to Create, and that typing credits leaves the tool unchanged. After **Review road → Adjust guide**, try **Ctrl+Z** before clicking the map.

In Plan and Driver view, test **1–4** for Paint, Dropper, Erase and Pan. Check **Ctrl+wheel** adjusts brush radius and **Alt+wheel** adjusts density without moving the camera. With a selected object, verify **Ctrl+wheel** still scales it. Check WASD, Q/E, field input, undo and redo.

Add `--review` to the portable smoke command below to fit the sample centre points, trim one sample per end, scale to 115%, share the draft, cook View 4 and check installation and recovery. Use a sample long enough for trimming and a continuous survey corridor. Add `--fill` to replace the two test placements with Greece Style Fill. [User workflow and input limits](survey-review.md)

## Installed-stage management service

`app/stage_management.py` exposes the versioned `contour-stage-management/1` process/JSON contract consumed by [Quick Drive](https://github.com/generaljudas/acr-quick-drive). `stage_management_menu.py` removes one private LiDAR registration from all four active tables and verifies every retained row. Removal replaces superseded Contour menu trios, including old loading-table copies, and points surviving Quick Drive descriptors to the rebuilt menu. Recovery restores the previous menus and descriptor bytes. New source installs register verified receipts. `register-workspace --workspace <folder>` discovers older verified receipts. The service preserves authoring files, stock tracks and unknown installs.

| Command | Arguments and purpose |
| --- | --- |
| `list`, `copies` | List known owned stages or recovery copies |
| `register-workspace` | `--workspace <path>` to register verified existing receipts |
| `plan` | `--stage <id> --permanent` for Quick Drive removal without a backup. Omit `--permanent` for the original recoverable workflow. |
| `apply`, `recover`, `restore`, `delete-copy` | `--id <plan-id> --approval <same-id>` to apply a removal, recover an interrupted operation, restore a completed removal, or delete its copy |
| `discard` | `--id <plan-id>` to cancel a never-applied review |

Build a standalone service from a hash-verified Contour preview using Python 3.12:

```powershell
py -3.12 -B ./build/PackageStageManager.py --base '<complete preview folder>' --output '<new folder under dist>'
```

Stage Manager 1.0.0-preview.8 advertises `permanent_uninstall` and recognizes community background tables in Contour menus. For permanent plans, approval covers the removal mode. The service renames verified files in place while it replaces the menu and receipts. Before the commit, recovery rolls back interrupted changes. After the commit, recovery finishes deleting the renamed files. No stage backup remains. Older clients and standalone installers keep their original behavior.

The builder copies the tested engine, runtimes and notices, overlays the service modules, and writes `SERVICE-MANIFEST.json`. The ZIP includes **Register with Quick Drive.cmd**. Maintainers may also add `--register-local` to verify the artifact and pin its location and manifest in `%LOCALAPPDATA%/CreatorRallyQuickDrive/providers/contour.json` for a source launcher. The Quick Drive ZIP can bundle the service directly. Run `app/test_stage_management.py` and `app/test_new_stage_install.py` with isolated user and workspace paths. Quick Drive's **Recovery copies** window shows recovery copies stored in the configured workspace's `stage-management/` directory. Restore checks that any later menu, installation or catalog changes are safe, so multiple removals may need to be restored in reverse order. The service refuses deletion while an operation is interrupted. Independent clean-PC and in-game removal validation remain pending.

`app/` contains the C# host, web UI and Python worker. `app/engine/` vendors the required Stage Lab source closure and pinned ACR Remixer source. [Source provenance](source-provenance.md) records the original checkpoint and subsequent dependency extraction.

## Source and runtime dependencies

Four prepared starter roads are stored as compressed, hash-pinned survey and road data under `app/sample-data/starter-roads/`. The package recipe copies this directory. `stage.starters` lists the roads and `stage.create_starter` verifies and opens one as an independent full-route project with a new identity. The bundles contain derived survey and authoring data with source credits. Driver acceptance and public redistribution review remain open. [Starter survey and map credits](../app/sample-data/starter-roads/README.md)

Windows development uses the bundled engine by default and reads stock catalogs from the owner's supported ACR installation. Discovery and synthetic fixtures use the regular source interpreter. Use a complete package for stock decoding and native builds. It supplies the Node decoder, pinned WASM and upstream empty Pak stub. Its isolated Python resolves the package modules.

Set environment overrides before launching the host or importing worker modules. `CONTOUR_DATA` selects a worker workspace, `CONTOUR_GAME_ROOT` selects the supported game, and `CONTOUR_PYTHON` selects the host and command shortcut's worker executable. For legacy prepared-stage development, `ACR_STAGE_LAB` can select an explicit prepared checkout and `ACR_AJO_GREEN_SCENE` the matching Ajo scene. For standalone startup tests, clear these overrides and use an empty `LOCALAPPDATA` profile. Read [workspace state](architecture.md#workspace-and-identities) before working with a live workspace.

The host resolves its packaged worker at `runtime/python/python.exe`. User setup lives outside the application under Local AppData. Projects, logs, WebView2 profile, exports and builds use the selected workspace. Preserve manual Save and Save As, and resolve unsaved work before changing a live runtime.

### Check the stock reader

For source previews, point `CONTOUR_GAME_ROOT` at a supported local installation. From a checkout, use the Python environment for the matching package or source tree. Supply the folder containing `project.py`, the bundled engine and the runtime. The tool creates temporary editor state, reads only the stock catalog and prints aggregate results.

```powershell
python -B build/CheckStockReader.py --app '<prepared app>'
```

[CheckStockReader.py](../build/CheckStockReader.py) compares lengths and SHA-256 digests for a stable sample of featured assets, other catalog items, bulk files and prefixes. It exercises the one-shot reader and repeats with the shared process using one and four callers. Add `--catalog` to render every available thumbnail in memory and count the result types. No previews are written. A short or wrong reply, timeout or worker failure invalidates the active transfer. [Synthetic tests](../app/test_stock_reader.py) exercise limits, overlapping calls, recovery and Setup isolation without game data.

A local run on 29 December 2026 matched all 137 reads (136,745,815 bytes). Wall times were 10.46 s for the one-shot reader, 0.62 s for the shared reader and 0.41 s with four callers. In the [first 36 asset test](editor-workflows.md#asset-previews), adding reuse brought empty-cache times to 1.25 s for Desert Gravel and 0.91 s for Forest Gravel on this machine. The OS cache and other work affect the timings. Measure the editor separately from in-game performance.

## Contour logo

The Windows stage installer and its maintenance window draw the same mark in [Setup.cs](../driver/Setup.cs). Check both when changing the header. The [packager](../driver/package_trial.py) reads each stage outline from the download page's checked-in SVG at build time. Keep the 136 × 74 view box and single absolute polyline path, or update the parser and driver tests together.

The editor header in [app/ui/index.html](../app/ui/index.html) uses the gold mountain from the [stage download page](index.html). Keep their SVG paths and the green header backgrounds in sync. The Windows host embeds [Contour.ico](../app/Contour.ico) for the executable, shortcut and windows.

After changing the mark, install the optional SVG renderer in your development environment with `python -m pip install resvg-py==0.5.0` and run `python -B build/CreateIcon.py`. Check the nine sizes from 16 to 256 pixels and commit the regenerated icon. Normal builds use the checked-in icon.

## Assemble the portable ZIP

Before packaging, follow the [Wizard runtime instructions](../helper/README.md#build-and-try-locally) through the runtime tests in a fresh checkout. The standard package includes the worker, gallery and license notice. Use `--no-wizard` only for a layout-only build. Configure sponsored access separately on the operator PC.

Prepare these build inputs separately:

- x64 Python 3.12 and the locked site-packages, including native library dependencies and notices.
- Node 24.22.3 with its complete official license.
- Microsoft WebView2 SDK **1.0.2903.40**.
- Clean ACR Remixer checkout at **36bb09ed3487b1b52a5954679dfe27072a34e3c9**.
- The pinned `ooz-wasm-2.0.0.tgz` archive; SHA-512 and embedded-WASM SHA-256 are checked by the packager.

From the repository root, choose a fresh name under the ignored `dist/` folder for the local build.

```powershell
& .\.venv\Scripts\python.exe -B .\build\Package.py `
    --python-base '<Python root>' --site-packages '<locked site-packages>' `
    --node '<node.exe>' --node-license '<official Node LICENSE>' `
    --webview-sdk '<SDK root>' --upstream '<pinned ACR Remixer checkout>' `
    --decoder-archive '<ooz-wasm-2.0.0.tgz>' --output '.\dist\Contour-Local'
```

The recipe compiles the C# host with the Windows .NET Framework compiler, assembles the engine, isolated Python runtime and user guides, and checks dependency versions and bundled API startup. `PACKAGE-MANIFEST.json` hashes every payload file. The ZIP has a `.sha256` sidecar. Verify both on the extracted package.

The standalone package needs WebView2 Runtime on the user's PC. The host offers Microsoft's official page if absent. No SDK/compiler is required at runtime. The public preview documents [component licensing](licensing.md). Independent Windows setup and full-route driving checks remain open.

For a host-only development output, use `build/BuildHost.ps1` with `-WebView2Sdk` and a new `-OutputDirectory`. This alone does not assemble the runtime.

## Regression and portable checks

Use a disposable PowerShell session and the regular source interpreter. From `app/`, run the applicable fixture modules with an isolated profile and no developer engine overrides.

```powershell
$env:LOCALAPPDATA = Join-Path ([IO.Path]::GetTempPath()) ('contour-test-' + [Guid]::NewGuid())
$env:CONTOUR_DATA = Join-Path $env:LOCALAPPDATA 'workspace'
$python = (Resolve-Path ../.venv/Scripts/python.exe).Path
foreach ($suite in @('test_lidar_import', 'test_imported_track', 'test_new_stage_cook', 'test_new_stage_install', 'test_native_grass_material', 'test_grass_alignment', 'test_scenery_policy', 'test_bootstrap', 'test_collaboration', 'test_application', 'test_guide_preference', 'test_horizon', 'test_stage_management')) {
    & $python -B -m unittest $suite
    if ($LASTEXITCODE -ne 0) { throw "$suite failed" }
}
& $python -B -m unittest test_driver_preview
node test_driver_math.mjs
node test_driver_controls.mjs
node test_placement.mjs
node test_workflow_ui.mjs
node test_collaboration_ui.mjs
node test_guide_ui.mjs
node test_asset_loading.mjs
node test_asset_advisory.mjs
node test_asset_testing.mjs
node test_asset_size.mjs
node test_route_direction.mjs
```

Tests cover input constraints, all four starter routes, native build and install guards, setup, sharing and recovery. `test_workflow` also exercises prepared legacy stage data. Run it separately with `ACR_STAGE_LAB` pointing at a matching prepared engine and `CONTOUR_BUNDLED_ENGINE` unset. The bundled-startup fixture explicitly removes development configuration.

For [Driver view](driver-view.md), also send a catalog request followed by the first mesh request through the packaged `bridge.py` process with stdin kept open. This checks native module startup on Windows. Test the road, colour textures and fitted poses using a copied workspace. Compare the returned heights and axes with `project.scene_export` followed by `ground_contact.apply_ground_contact`. In the viewport, check a blocked placement, place and move one visible object, remove it, undo in Plan and return to the same camera. A browser test alone does not exercise the desktop worker's stdin loop.

`build/PortableSmoke.py` launches the packaged interpreter with development environment variables removed. It creates two isolated creators from a supplied survey example, shares and combines their painting, and can cook a native stage with `--cook`. The cook reads the owner's installed stock assets but redirects **all install/restore writes to a generated fixture**, asserting the destination. It does not approve a real-game installation.

```powershell
python -B .\build\PortableSmoke.py --package '<extracted package>' --raster '<ground GeoTIFF>' --sample '<matching route sample.json>' --work '<new isolated test folder>' --cook
```

Use the [beta checklist](beta.md) for clean-PC setup, driving and performance checks. [Automation API](../app/AUTOMATION.md)

## Automatic stage dressing

World writer 5 and dressing writer 10 require a fresh world and painting. The immutable key includes the edition’s finish runoff. Keep approved installer recipes pinned to their release sources. The editor’s updated cooks have different checksums.

The viewing mask uses heading change as a speed proxy. After 60 m within a 14° heading range, a change of at least 24° over 35 m excludes the outside bank from 12 m before turn-in through 65 m beyond it. A measured drop of at least 1.15 m also excludes a bank. Inspect both turn directions and check the final actor positions after slot retries.

For a runner, sample the lane and bank every 40 cm or less across a strip 84 cm wide, allowing for the five-degree yaw. Cover at least 5 m of travel and at least 3.6 m past the road edge. Reject missing ground, slopes over 28% or elevation changes over 20 cm relative to the start. The strip estimates the path of the native animation. Inspect actual root travel in replay.

[spectator_contact.py](../app/spectator_contact.py) attaches a native respawn box to each baked member in group-local centimetres. Check the actor component list, dependencies, class, default object, box extents, world centres and active child triggers in the paint archive. Verify the counts with dressing enabled and the absence of active spectators with dressing off. Follow the [offline driving checks](beta.md#driving-acceptance) before release.

[course_markings.py](../app/course_markings.py) fits visible markers to the first and last timing stations of a full import independently of spectator density. The timing triggers alone have no visible mesh. Fit both feet to measured ground, check clearance over the lane and require an arch or a pair of boards at each end. Courses with authored event poses retain their layout. Generated fixtures have their own native cell inventory separate from the saved painting. Preview and cook use the same poses. A change that moves these fixtures requires a full repaint.

Automatic crowd placement samples the ground from the road edge to 0.6 m beyond each spot. It rejects outward drops steeper than 38% grade, blocked views and feet more than 1.1 m below the lane or shoulder. This leaves 0.5 m of eye height above the road for a 1.6 m eye level. Check candidate groups and tape against the actual replay spline before committing a site, then verify the completed layout again.

[Stage dressing](getting-started.md#stage-dressing) is a saved project setting. A missing or null value leaves additions off. New full LiDAR routes with standard timing get `stage_dressing.defaults()`. The editor, automation and Share & Combine use the same three fields. Only the settings travel in a shared painting. Keep the target's selection on merge.

- [stage_dressing.py](../app/stage_dressing.py) schedules candidate banks every 155, 84 or 49 m for Sparse, Automatic and Dense, with additional sites near bends and timing gates. The builder plans replay cameras once and uses the same positions to protect viewpoints and write the replay.
- [dressing_cells.py](../app/dressing_cells.py) fits complete groups and checks ground, spacing, slope and obstacles. Each reaction keeps its upstream trigger. A sign set needs all three pairs. Each tape run retains five supports and four connected ribbons. Authored showcase runs retain their saved positions.
- [tape_planner.py](../app/tape_planner.py) compares heights 2, 4 and 6 m beyond each road edge with the local lane height. A median along the road filters isolated peaks. Place barriers for actual groups, then rank exposed banks and bends along the whole route. An uphill crowd does not cover the drop across the road. Vary pole spacing with curvature and group size. Keep posts off the lane and within sight, clear of tripods, scenery, escape paths and spectators. Test the actual height of the tape against the sampled replay path, then verify every final cut.
- [sequence_scenery.py](../app/sequence_scenery.py) clears the donor gantries and background marshals from the active actor lists in both timing cells. Suppress donor crowd and audio actors too when a fitted group is unavailable or dressing is off. The actor exports keep their indices. Verify the active lists, timing officials and trigger links in the resulting painting archive, including when reusing an old world.
- [dressing_native.py](../app/dressing_native.py) reads the required fields from the supported Wales templates in the local world for ACR build 26756580. Unexpected layouts fail the build. The packaged app needs neither a Stage Lab checkout nor a private property map. The cook checks native links, actor identities, poses, tape lengths, the crowd manager, Forward streaming and archive readback. The audit records settings, counts, skipped sites and hashes.
- [dressing_layout.py](../app/dressing_layout.py) shares the planner and final replay checks between full builds and the read-only preview. A fresh preview fits the Forward spline and timing cells in memory without baking the terrain. The editor reads actor poses and ribbons from the generated cells or the compatible installed archive. Preview checks the frozen source. Building also verifies the installed files. Keep older experimental builds with their original builders.
- Compare a fresh preview with a full build from the same painting. Install in an isolated workspace. Check that a clear tree addition retains the same camera and dressing cells, then place a tree across a ribbon and verify that the reuse check rejects it. Repeating an identical dressed painting can reuse all chunks only with matching snapshot and parent hashes. Test refresh during editing, switching drafts, turning dressing off and undoing a settings change in both views.

Run `test_stage_dressing`, `test_imported_track`, `test_incremental_paint` and the editor suites. Add `--starter hafren-ridge --linked-mods` to the portable cook above to exercise the complete dressing set with a disposable install and rollback. Use fresh work folders for `--no-dressing` and `--no-background`. The short GeoTIFF may only have space for a small group.

On the archived 115% survey with its 698,386 placements and 66 replay cameras, a local generation check produced 1,306 spectators and 200 tape spans on Automatic, or 2,327 and 300 on Dense. Two Sparse runs without tape or extra officials on the unscaled starter produced identical cells. Reversing that survey kept all 22 reaction triggers upstream. A deletion-only fixture retained the dressing cell byte for byte. The new layouts still need driving, audio, replay and performance checks.

## Historical Hafren Crowd Lab reproduction

This optional archival study predates the [bundled collection](integration.md). It is separate from the application, package and showcase tests.

[HafrenCrowdLab.py](../build/HafrenCrowdLab.py) checks the specific 115% Forward stage accepted by its driver. It reads local inputs, rebuilds the native crowd cells and compares the resulting streamed world, ground, replay cameras and scenery against the frozen paint archive. It never prepares an install plan. Run on the prepared Windows machine with build 26756580 and the regular development interpreter. Use the pinned Python dependencies and matching engine from a complete Contour package.

| Argument | Local input |
| --- | --- |
| `--source` | Original Greece Soft Fill 115% build with 66 replay cameras, frozen painting, audit and native scenery |
| `--accepted` | Crowd and Dirt Lab build with audit and paint trio |
| `--track` | Accepted route directory with the original road, sample, metadata and verified native world cache |
| `--lab` | Prepared Stage Lab at `bb999bc` or compatible, with its pinned reader and matching local property map |
| `--package` | Complete worker folder providing the reader, decoder and Node runtime |
| `--work` | A new empty location outside the game, input folders and repositories. The command creates this directory. |

```powershell
& $python -B build/HafrenCrowdLab.py --source $originalBuild --accepted $drivenBuild --track $route --lab $stageLab --package $worker --work $newCheck
```

The stage-specific worker runs in a child process so the editor can remain independent of private reflection data. Input hashes deliberately reject a different survey or painting. The check expects 15,401 paint chunks comprising 15,078 scenery cells, 313 crowd and tape cells, the main world, the Forward override and eight ground assets or bulk data chunks. It writes a local `verified.json` only after matching every chunk. Keep the work directory, surveys, package data and private maps out of Git. The [driver report](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab) covers appearance separately.

**14 December 2026 result.** On Windows with ACR build 26756580 and Stage Lab `bb999bc`, all 15,401 generated chunks matched the driven archive byte for byte. The merged sources passed 118 Windows tests and 12 editor suites. The portable worker with updated source modules cooked the continuous preset and replay cameras and completed nine-file fixture installation and rollback with both a normal mods folder and a junction. The fixtures made no live game writes. A release ZIP and clean-PC upgrade still need separate validation.

## Check an update before publishing

The desktop updater reads the public GitHub release list and checks the ZIP against its SHA-256 sidecar. Keep the tag, package version, Windows ZIP name and update inventory aligned. Beta installs can receive later betas or stable releases. Stable installs check for stable releases. Treat the source merge and release publication as separate steps.

Test the extracted release ZIP with an empty profile and a copy of a workspace from the previous public release. Keep the copied workspace at the same path between versions. Compare saved projects, named drafts and recovery entries before and after opening the new app. Exercise earlier-editor compatibility with existing drafts and test an alternate skyline separately because it adds a saved setting.

Run the packaged cook and install smoke both with a standard Steam layout that has no mods folder and with `--linked-mods` for an existing junction. Verify that setup reviews an unfamiliar redirect, remembers it across workspace changes, and asks again if its destination changes. Check the ZIP and published checksum, then link to the [update instructions](getting-started.md#update-contour) in the release notes. Use a separate Windows PC to validate the download, prerequisites and in-game walkthrough.

## LiDAR 360-degree backgrounds

Compare Forest Gravel against a released editor on two kinds of ground. Use a gently rolling control to verify the road, planting and foreground hashes. On a road with a steep cut and an opposing drop, compare the saved survey, visible bank repairs, anchor shifts and tyre surfaces. Test a full rebuild separately from generating a fresh planting. Check the writer and relief versions separately and compare identical camera poses. The [hills study](stage-performance/forest-hills.md) covers the installed Welsh materials, group readback, seam checks and timing limits. Run `python -B build/OfflineChecks.py` for the synthetic checks. Only an offline game capture can show the final material projection and silhouettes.

**Desert Dunes Fill** uses the [continuous dirt treatment](continuous-ground.md) on every ordinary LiDAR build. The road and verge share blend inputs. The soil material, world coordinates and normals continue onto the non-colliding dunes. The [Hafren Ridge showcase](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab) records the source settings and feedback.

Resolve background IDs with `horizon.uses_dunes` in both full and incremental builds. A saved ID alone cannot tell which ground was installed. Before reusing the Forward cell, verify the continuous style and shared material in the parent audit. Earlier standard dune builds require one full repaint. The base road cache remains reusable. A future landscape can choose its own ground and pebble materials independently of any foliage tool.

Run `test_continuous_ground` and the default portable smoke cook. It checks the standard background, matching materials, the protected driving section, approval, installation and restore. Use `--continuous-ground` to check the old experimental ID or `--no-background` to check Wales ground. Always use a fresh smoke workspace.

[Loading photographs](loading-screens.md) travel with the saved painting. The installer merges the stage’s loading row into the shared menu.

Run `test_horizon` and the packaged cook with `test_new_stage_cook`, `test_collaboration` and `test_new_stage_install`.

## Greece Style Fill

An existing custom Imperial edge layout can live in the authoring workspace under `foliage-layouts/<stage>/`. The editor reads a local `profile.json` containing the survey hash (`survey`), the Greece fill count and digest (`source`), and the `count` and `sha256` for the adjacent `edge.json` placement list. Reuse requires identical surveyed geometry and ordered Greece fill records. Manual detailing leaves that selection intact. New or changed fills use the standard generator. Driver builds use their own pinned recipes. Back up this folder with the workspace.

The [continuous generator](../app/habitat.py) turns the existing [statistical profile](../app/sample-data/greece-soft-fill/README.md) into smooth intensity estimates in terrain coordinates. The former 22 m shift and discrete offset sampling are historical. See the [method and checks](research-greece-fill.md#continuous-fill-v2). Regeneration changes only generated rows in one undo step. Width, background and manual save remain independent. Test both the Imperial and inward edge modes and confirm that changing background alone leaves the draft placements intact.

**Desert Gravel** applies Greece Style Fill with **Desert Dunes Fill**. Regenerate the automatic rows to update grass heights, scrub density and the loose shoulder. Saving remains manual. Build the saved draft to add the [Elatia surface, limestone and distant landscape](desert-autofill.md). Merely changing the background preserves the existing plants. Imperial Dunes keeps its own measured surface. Existing installations and standalone driver recipes stay in place until explicitly replaced.

Check both banks from driver height and across hairpins. Confirm that grass leaves the next turn readable, stone patches touch the final bank and the horizon closes on all sides. Inspect clear and wet runs separately. Compare rendering cost and streaming with the same car, weather and camera poses.

The `greece_fill.*` API methods share one temporary job per running worker. Keep the API session open from start through paging and close. No workflow recovery file or game package is produced by this step.

### Check survey landmarks

See the [landmark guide and evidence](landmarks.md) for the optional installed-mesh study. The normal offline check runs [geometry and worker tests](../app/test_landmarks.py) and the [editor review tests](../app/test_landmarks_ui.mjs) without ACR. Preserve placement IDs and check fitting, preview and cook together when adding a rigid prop.

Run [LandmarkStudy](landmarks.md#compare-layouts-before-planting) to verify the same seed in several ecosystems. Keep the measured profile out of source control and run [probe tests](../app/test_landmark_probe.py) alongside the worker tests. Survey comparison should work without access to game files after measurement.

## Automatic replay cameras

The supported Wales template stores the active replay actor and its 37 TV components in the Forward gameplay cell. The 38 cameras in the separate Reverse layer stay inactive for Contour stages, including reversed roads built on Forward. The post-race camera belongs to the finish sequence.

On a full painting build, `replay_cameras.py` chooses roadside positions in survey metres. It checks rays to the car at intervals of at most 6 m against road and terrain triangle edges. It estimates some scenery footprints from placement types and scales. These checks cannot guarantee visibility between samples or through actual meshes. `replay_native.py` verifies the cooked centre spline, applies the world origin and writes camera changes to the painting's Forward override. It converts shot and zoom distances to centimetres along the cooked spline, retains the native focus target and checks the other export payloads. The `replay_cameras` section of `audit.json` reports camera count, coverage and possible obstructions.

ACR changes cameras at spline distances, so faster driving shortens each view. The planner allows up to 240 m on an open road and budgets less for tight bends and grade changes. It tries alternate roadside positions before shortening an obstructed shot and planning the next one from the new cut. The usual minimum is 110 m, with 90 m allowed for visibility and timing adjustments. Short introductory routes retain two views. When space permits, the planner holds one view across the start and another across the finish. Check shot lengths and final crowd and tape clearance against the cooked spline.

The immutable ground cache can be reused. Older standard paintings get one full repaint to replace their Forward override. Later incremental scenery edits retain the camera layout. For dressed stages the builder checks new footprints against installed replay views and replans if necessary. Frozen experimental surrounds retain their existing incremental rules and require the original full cooker for camera changes.

Run `test_replay_cameras`, `test_incremental_paint` and the packaged cook. For long routes verify the new camera references past the template count and review a fresh offline automatic replay beyond the original 5.58 km. Check cut direction, framing, tracking, focus, hills, foliage and the finish runoff. Binary readback alone does not establish runtime behavior.

## Draft camber

In the source preview, `camber.preview` returns the seven driving columns and two six-column verges in local survey metres. The Driver renderer uses the active painting and the camber camera. Store `draft_camber` through manual named saves. An absent profile retains legacy behavior. An empty list explicitly clears the banks.

[Build selection](../app/build_modes.py) bypasses incremental paint for an explicit profile. Cook in a temporary folder, compare the lane and gates, then fit once using [the shared archive writer](../app/camber.py). The complete stage includes menu registration. Bind its bank audit to the frozen painting hash and verify the saved edits and recovery files before installation. Check a first build, replacement, undo, save conflicts and both gravel presets.

## Installed road camber

[Camber](../app/camber.py) reads the installed road through the ownership receipt, build plan and archive hashes. Keep the original three road payloads and the archive of affected scenery cells with each camber build. Changes are evaluated from that baseline so repeated adjustments never accumulate extra tilt. Each installation gets its own revision and separate camber saves. The installer checks that only the six previous private world and paint files will be replaced. Menu and Quick Drive descriptors stay in place.

[Verge fitting](../app/camber_verge.py) runs automatically on full 19-column camber builds. Where banking alone adds over 35% grade, solve for a smoother offset on the actual verge triangles. Keep the lane locked and release the outer seam only under 1.5 m of available verge. Smooth the final surface across the pinched triangles and preserve the measured grade elsewhere. Follow moved edges through the subdivided Imperial mesh. Add tyre contact only across a visible, shallow triangular notch with two open edges and no extra surveyed exterior. The interactive preview estimates the narrow shoulder blend. Check the baked tyre triangles for final slopes.

[Geometry checks](../app/camber_geometry.py) recover the driven lane, shoulder and full verge from the Forward mesh. Project each point onto the cross-section's local right axis and add a height offset proportional to the tangent of the eased angle. No elevation filtering is applied. Recheck the lane heights after subtracting the tilt, verify all coincident seam vertices and check native float32 tyre mesh readback. Fit affected native scenery to the change in height at its original triangle. Preserve the relative offsets of spectators, posts, contact boxes and tape particles. Unrelated packages retain their original hashes.

The editor first opens the installation with the current route ID. For an uninstalled editable showcase copy, compare the catalog identity, original lane samples and station distances before opening its installed Forward original. Never infer a match from a title, distance or survey filename. Keep the installed name and direction in the camber controls and review. The road tilt preview compares the original and edited gradients across the seven lane columns. After installation, verify the receipt and re-read the installed world, paint and tyre surface chunks before showing confirmation.

On a new camber build, check wet reflections across both gravel shoulders. The lane and shoulder previously recalculated their shading from different triangles. The [camber writer](../app/camber_geometry.py) now continues the banked lane normal and tangent onto matching gravel vertices, including the direct join to the outer fade on narrow surveys. The right mask restarts at zero and the longitudinal textures can differ by whole repeats. Preserve hard edges, separate soil coordinates and the approved lane bytes. A scenery-only refresh of a previously banked road still preserves its approved edges. Use **Camber in 3D → Build & Install** to recalculate them from the original surface.

Variable bank widths use the same distance origin as the angle profile. Compare the editor interpolation against the built verge at entry, apex and exit, including a partial reverse stroke, legacy shoulders and overlaps. Verify that the centre, seven lane samples and angle sequence still agree. [Camber data](../app/AUTOMATION.md#camber-on-an-installed-road)

Run the camber editor and Python tests through OfflineChecks. For local acceptance, use separate copies of the game overlays, ownership and registry under a disposable profile. Check several positive and negative edits, a split collision strip, an install and reopen, removing every edit, exact package restoration and rollback. Check verge contact, steering, bumps and timing in an offline drive before release.

## Incremental LiDAR scenery edits

The full LiDAR cook fits the ten supported grass, plant debris and pebble meshes within 10 m of the physical road edge. For tall grass it samples every extracted root vertex and lowers the upright pose by the largest positive gap plus 4 mm. A steep or uneven footprint can require deeper burial. The low patches accept a rigid tilt or small lowering when it reduces the gap and passes support, clearance and burial checks. Their tilt is limited to 42 degrees and lowering is bounded by 6 cm and a quarter of the patch height. The pass works on temporary native transforms. The native encoder recomputes culling bounds. The audit records fit counts, maximum lowering and separate full-build timing.

Normal older builds with eligible retained scenery get one full repaint on the next build. Later incremental edits fit their added or edited placements and reuse existing fitted cells. Compatible incremental builds of older custom surrounds can keep their frozen appearance. Use `test_ground_contact` with the native and installer checks. In-game frame times and the appearance of fitted patches remain separate driving checks.

For an already registered LiDAR installation, a saved painting that only deletes existing native placement IDs can reuse the installed build's frozen road, terrain, materials and unchanged scenery cells. The worker verifies the installed source, current route revision, ownership and archive hashes, clones the uncompressed painting archive, and hides the deleted IDs in their existing native cells. It checks the changed and unchanged package hashes and then prepares the ordinary reviewed install plan. A newer painting revision replaces the old painting trio; the road and unchanged scenery are not re-encoded.

For compatible installed stages, edits affecting up to 1,024 placement IDs can also add or change native scenery. Dressed stages must pass the [clearance checks](integration.md) first. The cook preserves existing group identities, hides retired slots and encodes the added or moved placements in new groups. It appends their streaming references and streams a complete replacement painting archive with byte-identical copies of untouched packages. Contour checks the installed parent again at plan preparation and application. Changed settings, terrain painting, removal or movement of existing static structures and incompatible parent builds use the ordinary cook. The recognized older Hafren Greece recipe can retain its verified ground and horizon for compatible scenery edits. Unknown custom recipes retain the existing protection against incompatible changes.

Incremental builds still copy and verify the painting archive and prepare temporary rollback files. On `main`, successful registration triggers [build cleanup](architecture.md#workspace-and-identities). Keep named drafts for unpublished edits. Retired slots have conservative bounds. The native binary and isolated installer checks cover slot mapping, package retention, streaming references and stale parents. Driving checks are tracked separately.

The [group writer and archive check](stage-performance/hism/writer-check.md) cover the two instance index maps, partial groups, component boxes, deletion and camber. Keep the writer signature on normal full builds. A camber-only change inherits the parent signature. The compatibility switch is reserved for the pinned driver trial.

The full LiDAR cook caches mesh bounds for the duration of the worker. Larger paintings can distribute terrain sampling and placement transforms across up to four processes, based on the size of the painting, CPU count and available RAM. The worker consumes results in draft order. The build audit records the worker count and timings for placement calculation, scenery encoding, terrain and streaming work, and packaging.

## Collection checks

Read the [generation decisions](integration.md) before changing a writer or recipe. Run the offline suite in a clean environment, then run all Windows tests with an isolated profile. Use an extracted Windows ZIP for the checks below. The ordinary machine needs no source checkout. These commands are for contributors with the supported game and legal access to the input survey.

- Run `PortableSmoke.py` as above with `--updates` on the short route for a deletion-only update, same-name photo replacement, removal and ordered rollback. Repeat with `--linked-mods`. Keep each test root separate.
- Use `build/ShowcaseSmoke.py` with the package's Python in isolated mode. Set `CONTOUR_GAME_ROOT` to a supported stock game. Set `LOCALAPPDATA` and `CONTOUR_DATA` to independent `profile` and `workspace` children of a new disposable SSD folder. Put the package's `runtime/node` first on PATH. Pass the SSD folder and one of `hafren`, `north-wales` or `fencing-cones`. Start from an empty profile. Use the same fixture for sequential installs. Never use an active workspace or redirected destination.
- Compare identity, order, native instance counts, timing, visibility, loading textures and catalog rows. Exercise removal and recovery before discarding a test environment. An isolated machine and in-game inspection remain separate acceptance steps.

The collection checks can take several minutes per direction and several gigabytes per stage. Preserve the 10% free-space reserve. Compare archived and rebuilt counts with the [collection manifest](../app/sample-data/showcases/catalog.json). A full regroup can omit retired slots without changing the painted objects.

For cumulative recovery tests use the extracted Python with `-I -B` to run `build/ShowcaseRecovery.py <fixture>` from the completed three-stage sandbox with the same environment. It removes each stage in turn, verifies the unaffected stages and restores the exact inventory. Never point it at an active profile. Confirm that the matching public Quick Drive catalog shows all three labels and lengths before and after.

The North Wales visual surround must retain the additional LiDAR hillside. Compare 114,129 vertices, 212,505 triangles and 15,497 joined survey edges, with zero open edges. The normal contact pass can adjust the heights of older Hafren roadside vegetation. Preserve the original draft positions and verify the result in ACR. [Collection format](../app/sample-data/showcases/README.md)

## Inspect a stage in replay

The [experimental photo review](../build/StageInspection/README.md) plans distance-based road, wide and gravel views on installed Forward roads. Its optional Windows capture path uses a temporary offline replay helper and a separate World Partition streaming source at the camera. Review the live validation and recovery steps before use.
