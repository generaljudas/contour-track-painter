# Developing and packaging Contour

Start with [the architecture and workspace map](architecture.md), then use [the automation API](../app/AUTOMATION.md) to exercise a change. This repository owns the editor, its LiDAR cook and install workflow, and the Contour service consumed by Quick Drive.

## Installed-stage management service

`app/stage_management.py` exposes the versioned `contour-stage-management/1` process/JSON contract consumed by [Quick Drive](https://github.com/generaljudas/acr-quick-drive). `stage_management_menu.py` removes one private LiDAR registration from all four active tables and verifies every retained row. New source installs register verified receipts. `register-workspace --workspace <folder>` discovers older verified receipts. The service preserves authoring files, stock tracks and unknown installs.

| Command | Arguments and purpose |
| --- | --- |
| `list`, `copies` | List known owned stages or recovery copies |
| `register-workspace` | `--workspace <path>` to register verified existing receipts |
| `plan` | `--stage <id>` to prepare a removal review and recovery copy |
| `apply`, `recover`, `restore`, `delete-copy` | `--id <plan-id> --approval <same-id>` to apply a removal, recover an interrupted operation, restore a completed removal, or delete its copy |
| `discard` | `--id <plan-id>` to cancel a never-applied review |

Build a standalone service from a hash-verified Contour preview using Python 3.12:

```powershell
py -3.12 -B ./build/PackageStageManager.py --base '<complete preview folder>' --output '<new folder under dist>'
```

The builder copies the tested engine, runtimes and notices, overlays the service modules, and writes `SERVICE-MANIFEST.json`. Add `--register-local` to pin the artifact location and manifest in `%LOCALAPPDATA%/CreatorRallyQuickDrive/providers/contour.json` for a source launcher. The Quick Drive ZIP can bundle the service directly. Run `app/test_stage_management.py` and `app/test_new_stage_install.py` with isolated user and workspace paths. Quick Drive's **Recovery copies** window shows recovery copies stored in the configured workspace's `stage-management/` directory. Restore checks that any later menu, installation or catalog changes are safe, so multiple removals may need to be restored in reverse order. The service refuses deletion while an operation is interrupted. Independent clean-PC and in-game removal validation remain pending.

`app/` contains the C# host, web UI and Python worker. `app/engine/` vendors the required Stage Lab source closure and pinned ACR Remixer source. [Source provenance](source-provenance.md) records the original checkpoint and subsequent dependency extraction.

## Source and runtime dependencies

Four prepared starter roads are stored as compressed, hash-pinned survey and road data under `app/sample-data/starter-roads/`. The package recipe copies this directory. `stage.starters` lists the roads and `stage.create_starter` verifies and opens one as an independent full-route project with a new identity. The bundles contain derived survey and authoring data with source credits. Driver acceptance and public redistribution review remain open. [Starter survey and map credits](../app/sample-data/starter-roads/README.md)

Use Windows x64, Python 3.12 and `requirements.txt` (NumPy 2.3.5, SciPy 1.16.3, Pillow 13.0.0). The bundled engine is the default. Catalogs are read from the owner's supported ACR installation. From the repository root, a regular developer interpreter can run the source directly:

```powershell
py -3.12 -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements.txt
& ./.venv/Scripts/python.exe -B ./app/automation.py api.describe
```

Discovery and synthetic fixture checks can use the source environment. Use a complete preview for checks requiring actual game asset decoding and native builds. The preview supplies the Node decoder, pinned WASM and upstream empty Pak stub. Its isolated Python resolves package modules, so use the regular developer interpreter when running tests from source.

Set environment overrides before launching the host or importing worker modules. `CONTOUR_DATA` selects a worker workspace, `CONTOUR_GAME_ROOT` selects the supported game, and `CONTOUR_PYTHON` selects the host and command shortcut's worker executable. For legacy prepared-stage development, `ACR_STAGE_LAB` can select an explicit prepared checkout and `ACR_AJO_GREEN_SCENE` the matching Ajo scene. For standalone startup tests, clear these overrides and use an empty `LOCALAPPDATA` profile. Read [workspace state](architecture.md#workspace-and-identities) before working with a live workspace.

The host resolves its packaged worker at `runtime/python/python.exe`. User setup lives outside the application under Local AppData. Projects, logs, WebView2 profile, exports and builds use the selected workspace. Preserve manual Save and Save As, and resolve unsaved work before changing a live runtime.

## Assemble the portable ZIP

Prepare these build inputs separately:

- x64 Python 3.12 and the locked site-packages, including native library dependencies and notices.
- Node 24.22.3 with its complete official license.
- Microsoft WebView2 SDK **1.0.2903.40**.
- Clean ACR Remixer checkout at **36bb09ed3487b1b52a5954679dfe27072a34e3c9**.
- The pinned `ooz-wasm-2.0.0.tgz` archive; SHA-512 and embedded-WASM SHA-256 are checked by the packager.

From the repository root:

```powershell
python -B .\build\Package.py --python-base '<Python root>' --site-packages '<locked site-packages>' --node '<node.exe>' --node-license '<official Node LICENSE>' --webview-sdk '<SDK root>' --upstream '<pinned ACR Remixer checkout>' --decoder-archive '<ooz-wasm-2.0.0.tgz>'
```

The recipe compiles the C# host with the Windows .NET Framework compiler, assembles the engine, isolated Python runtime and user guides, checks dependency versions and bundled API startup, and writes a new folder and ZIP under ignored `dist/`. `PACKAGE-MANIFEST.json` hashes every payload file. The ZIP has a `.sha256` sidecar. The existing preview 19 was assembled with [PackageStarterPreview.py](../build/PackageStarterPreview.py), an incremental recipe which verifies the complete preview 18 input before overlaying the starter feature. Use the full recipe when building current source, including the later install and packaging fixes.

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

`build/PortableSmoke.py` launches the packaged interpreter with development environment variables removed. It creates two isolated creators from a supplied survey example, shares and combines their painting, and can cook a native stage with `--cook`. The cook reads the owner's installed stock assets but redirects **all install/restore writes to a generated fixture**, asserting the destination. It does not approve a real-game installation.

```powershell
python -B .\build\PortableSmoke.py --package '<extracted package>' --raster '<ground GeoTIFF>' --sample '<matching route sample.json>' --work '<new isolated test folder>' --cook
```

Passing package/fixture tests does not validate driving, clean-PC prerequisites or in-game performance. [Current evidence](preview-0.2.md) � [Automation API](../app/AUTOMATION.md)

## Check an update before publishing

Test the extracted release ZIP with an empty profile and with a copy of a workspace from the previous public preview. For the upgrade, keep the copied workspace at the same path between versions. Compare saved projects, named drafts and their recovery versions before and after opening the new app. Check that the previous executable can still open them. Layers reads existing placements and does not add a format migration.

Run the packaged cook and install smoke both with a standard Steam layout that has no mods folder and with `--linked-mods` for an existing junction. Verify that setup requires review of an unfamiliar redirect, remembers it across workspace changes, and asks again if its destination changes. Check the ZIP and published checksum, then include the [update instructions](getting-started.md#update-from-a-previous-preview) in the release notes. A run on a separate Windows PC is still needed to validate the download, prerequisites and in-game walkthrough.

## LiDAR 360-degree backgrounds

Contour joins wind-shaped dunes to the measured terrain rim and appends a non-colliding visual section to the Forward cell. The dune surface uses analytic normals and a single matte sand texture with mipmaps. The 360° fill also generates the Greece gravel atlas and selects the Greece pebble materials. Road, terrain and gameplay exports are protected. The shared preset IDs remain readable and rebuild with the current fill.

Run `test_horizon` and the packaged cook with `test_new_stage_cook`, `test_collaboration` and `test_new_stage_install`.

## Greece Style Fill

The autofill samples the open LiDAR route and reads the bundled, versioned [statistical profile](../app/sample-data/greece-soft-fill/README.md). It generates editable placement records using the [Hafren survey and placement method](research-greece-fill.md), including the independent 22 m shifts that soften the 25 m transitions. The editor applies the result and **Desert Dunes Fill** in one undo step. Saving, cooking and installation use the existing draft workflow.

The `greece_fill.*` API methods share one temporary job per running worker. Keep the API session open from start through paging and close. No workflow recovery file or game package is produced by this step.

## Incremental LiDAR scenery edits

The full LiDAR cook fits the ten supported grass, plant debris and pebble meshes within 10 m of the physical road edge. For tall grass it samples every extracted root vertex and lowers the upright pose by the largest positive gap plus 4 mm. A steep or uneven footprint can require deeper burial. The low patches accept a rigid tilt or small lowering when it reduces the gap and passes support, clearance and burial checks. Their tilt is limited to 42 degrees and lowering is bounded by 6 cm and a quarter of the patch height. The pass works on temporary native transforms. The native encoder recomputes culling bounds. The audit records fit counts, maximum lowering and separate full-build timing.

Normal older builds with eligible retained scenery get one full repaint on the next build. Later incremental edits fit their added or edited placements and reuse existing fitted cells. Compatible incremental builds of older custom surrounds can keep their frozen appearance. Use `test_ground_contact` with the native and installer checks. In-game frame times and the appearance of fitted patches remain separate driving checks.

For an already registered LiDAR installation, a saved painting that only deletes existing native placement IDs can reuse the installed build's frozen road, terrain, materials and unchanged scenery cells. The worker verifies the installed source, current route revision, ownership and archive hashes, clones the uncompressed painting archive, and hides the deleted IDs in their existing native cells. It checks the changed and unchanged package hashes and then prepares the ordinary reviewed install plan. A newer painting revision replaces the old painting trio; the road and unchanged scenery are not re-encoded.

For compatible installed stages, edits affecting up to 1,024 placement IDs can also add or change native scenery. The cook preserves existing group identities, hides retired slots and encodes the added or moved placements in new groups. It appends their streaming references and streams a complete replacement painting archive with byte-identical copies of untouched packages. Contour checks the installed parent again at plan preparation and application. Changed settings, terrain painting and incompatible parent builds use the ordinary cook. The recognized older Hafren Greece recipe can retain its verified ground and horizon for compatible scenery edits. Unknown custom recipes retain the existing protection against incompatible changes.

Incremental builds still copy and verify the painting archive and prepare rollback files. They retain conservative bounds for retired slots. The native binary and isolated installer checks cover slot mapping, package retention, streaming references and stale parents. Driving checks are tracked separately.

The full LiDAR cook caches mesh bounds for the duration of the worker. Larger paintings can distribute terrain sampling and placement transforms across up to four processes, based on the size of the painting, CPU count and available RAM. The worker consumes results in draft order. The build audit records the worker count and timings for placement calculation, scenery encoding, terrain and streaming work, and packaging.
