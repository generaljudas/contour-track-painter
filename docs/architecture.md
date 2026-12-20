# Contour architecture

Personal tools run inside isolated QuickJS workers. [The contract](../app/ui/feature_contract.js) checks the result in both worker and renderer. [The painting adapter](../app/ui/wizard_paint.js) resolves a reviewed proposal against local survey geometry and the selected asset. Apply checks the same document, placement array, serial, asset, station and editor availability before swapping in a new placement array and recording one undo step. No extension code enters a project or build. [The library](../app/ui/wizard_library.js) stores checked programs and revisions separately. An explicit open or assigned shortcut runs a tool. Compatibility checks never execute code.

The [Wizard conversation](../app/ui/helper.js) handles direct confirmations, persistence and tool management locally. For free-form messages the desktop checks host support for workspace v2. The [planner](../helper/workspace.mjs) receives recent turns, checked action results and a limited description of the controls. The [shared vocabulary](../app/ui/workspace_actions.js) validates the complete action list both on the host and on the device. A layout batch has one undo step. The desktop rejects delayed plans after a stage, tool or control change. Older hosts and offline sessions keep the local parser. The [layout adapter](../app/ui/wizard_layout.js) rearranges known native controls and uses the existing route slider and zoom functions. Tool activation, controls, charts and painting previews belong to the toolbar, inspector and map. Closing chat leaves them in place. A sponsor can suggest a reversible layout preview or a tool brief. Only a direct user confirmation starts generation. Model responses cannot dispatch chat commands. The earlier private WebView experiment remains isolated for compatibility checks. The conversation never loads experimental editor source or a second stage.

The standalone installer can select a [dedicated ACR Launcher group](../driver/STAGE-DOCTOR.md#acr-launcher-compatibility). The same validated destination is used for menus, photos, installation plans, receipts and removal. The editor retains its original destination. Launcher-owned packages are read only. ACR Launcher owns the final table merge and must refresh it after a change.

The [Windows stage installers](../driver/README.md) share the editor’s local writer and managed menu code. Each installer pairs a fixed recipe and approved loading image with a pinned runtime and six expected file digests. The child build uses a temporary workspace. The parent validates the result and the local menu before offering a specific install plan. Per-user maintenance lives in ContourDrivers. Only the stage installer opts into returning to the stock menu when the final owned set is removed. The editor keeps its existing removal behavior and project format.

See [stage generation decisions](integration.md) for the build sequence, clearance checks, official stage identity, Driver view and the rollback boundary. [Showcase inputs](../app/sample-data/showcases/README.md) describe the versioned collection.


Contour is a Windows desktop authoring app for LiDAR rally stages. The app keeps survey geometry, painting, build output and installed game state separate. [Developer setup](development.md) · [Automation API](../app/AUTOMATION.md)

## Read the code by task

| Area | Start here | Responsibilities |
| --- | --- | --- |
| Desktop and setup | [NativeHost.cs](../app/NativeHost.cs), [bootstrap.py](../app/bootstrap.py), [application.py](../app/application.py) | WinForms and WebView2 host, Steam build checks, workspace selection and portable worker configuration |
| Editor | [ui/app.js](../app/ui/app.js), [ui/index.html](../app/ui/index.html), [ui/workflow_ui.js](../app/ui/workflow_ui.js) | Route selector, New Track, painting controls, manual saves, named drafts and build/install review |
| Bridge and scripting | [bridge.py](../app/bridge.py), [automation.py](../app/automation.py) | Private stdio request bridge, versioned JSON-RPC and direct Python calls |
| Survey and road | [survey_source.py](../app/survey_source.py), [survey_review.py](../app/survey_review.py), [imported_track.py](../app/imported_track.py) | Read compatible ground tiles or point clouds, import a GPX guide or accept a traced line, fit and review geometry, assign distinct stage IDs |
| Assets and appearance | [project.py](../app/project.py), [assets.py](../app/assets.py), [ecosystem.py](../app/ecosystem.py), [road_appearance.py](../app/road_appearance.py) | Read stock assets and material previews, group the reference ecosystem, anchor placements to survey ground and extend visual gravel width |
| Draft and sharing | [project_store.py](../app/project_store.py), [drafts.py](../app/drafts.py), [collaboration.py](../app/collaboration.py) | Revision-protected saves, named versions, recoverable deletes and additive file-based blending by placement ID |
| Stage dressing | [dressing_layout.py](../app/dressing_layout.py), [course_markings.py](../app/course_markings.py), [tape_planner.py](../app/tape_planner.py) | Preview and cook share site planning, native templates and camera checks. Read verified actor and fixture positions from generated or installed cells. Keep editor guides separate from painted objects. |
| Cook | [workflow.py](../app/workflow.py), [build_modes.py](../app/build_modes.py), [new_stage_cook.py](../app/new_stage_cook.py), [wales_ground.py](../app/wales_ground.py), [horizon.py](../app/horizon.py) | Freeze a saved draft, cook native road, terrain, gameplay and visual edits, audit binary output and prepare a plan |
| Install and remove | [new_stage_menu.py](../app/new_stage_menu.py), [new_stage_install.py](../app/new_stage_install.py), [stage_management.py](../app/stage_management.py), [stage_management_menu.py](../app/stage_management_menu.py) | Register and update a stage, verify ownership and package providers, support removal and recovery through Quick Drive |
| Packaging | [Package.py](../build/Package.py), [PackageStageManager.py](../build/PackageStageManager.py) | Build the portable editor and the separately versioned stage-management service |

The WebView loads UI through the host's private `https://contour.local/` resource handler. The host forwards API requests to Python over stdio. Asset previews have a separate executor. Use the automation CLI or Python API for scripted work. [Automation API](../app/AUTOMATION.md)

## Survey review

The native host supplies selected survey and GPX paths. `survey_source.py` checks terrain coverage and projection. `survey_review.py` holds one survey and one reviewed version per worker. Opening another invalidates the previous token. The UI keeps the trim, direction, scale and accepted repairs until successful creation registers an independent track. [Survey workflow](survey-review.md)

New raster imports record `sample_axes: east-north` in the source metadata. The review uses full-resolution image pixels. The saved sample keeps projected deltas and measures positive offsets to the left. At scene creation, `lidar_scene.projected_basis` maps an approach heading (east, north) to local forward and (north, −east) to driver right. The mesh builder reverses the cross-section columns and negates their offsets to match. The inverse transform locates hills on the source grid. Unmarked prepared samples retain their original basis. Opening or rebuilding an existing track uses its stored road.

[The live guide](../app/ui/survey_curve.js) uses the same natural cubic spline, cumulative metre spacing and nominal 1.5 m sampling as `survey_review.resample`. Inserting a handle records its fractional position between two controls. Inserting or removing an untouched handle leaves the original fitter inputs identical even with terrain following enabled. Dragging a handle makes it a control. A drag applies a distance-weighted shift to nearby controls along the guide, with the weight falling to zero at the chosen radius. The spline is then refitted. The radius controls which points move, and the resulting curve can also change between those points and their neighbours.

Deleting a control removes the reference for handles on the adjoining segments. The editor turns those handles into controls at their displayed positions before refitting. Undo restores the original control and fractional handles from that span. The map uses the same visible points for drawing, highlighting and picking, so dense GPX guides require zooming in to target individual points.

The editor checks the guide and the trimmed fitted line independently. It estimates signed curvature from triples of samples and flags rapid changes, a tight inside edge relative to half the driving width and possible overlaps between distant sections. These are visual hints. The worker still validates ground coverage, road folds and the final mesh. No handle, warning or undo state is saved in a draft.

The optional `survey_hills` in the new road contains local, visual-only survey points. The painting can carry a dune variation. The renderer caches one triangulated surround and recomputes heights and normals on skyline changes. The cooker prepares its own topology and preserves seam normals. Existing defaults, ground contacts and the official layouts stay independent.

## Workspace and identities

| Location | Contents |
| --- | --- |
| `%LOCALAPPDATA%/ContourTrackPainter/setup.json` | Supported game path, selected workspace and any approved redirected mods location |
| `tracks/<stage-id>/` | `stage.json`, `road.json` and `sample.json` with route metadata, geometry and source ground samples |
| `projects/<stage-id>.trackpaint.json` | Current saved painting and optional road appearance, background, stage dressing, loading photo and pace-note edits |
| `drafts/<stage-id>/` | Named drafts. `.trash/` holds deleted drafts and earlier versions of overwritten drafts |
| `collaboration/<stage-id>/` | Shared baseline, import journal and contribution state |
| `workflows/`, `builds/` | Job status and logs, frozen snapshots, audits, install plans, cooked files and rollback copies |
| `engine-state/` | Engine caches, ownership receipt and optional legacy approved mod-directory mapping |
| `exports/`, `native-profile/`, `native-errors.log` | File exports, local WebView settings and worker log |

Except for `setup.json`, these paths are relative to the workspace. The app install folder is replaceable. The worker's `CONTOUR_DATA` setting allows isolation. [Developer setup](development.md)

- Contour uses a distinct `lidar-<12 hex>` key for each sample, starter opening or manual import. The installed level and menu variant derive from that key. Opening a shared draft preserves its stage identity so collaborators can combine edits. Route and draft names are labels.
- The project document carries the surveyed route's revision. The API's top-level revision is a content hash of the saved painting and guards writes. The draft ID stays stable on **Save**. **Save As** creates a separate ID. The browser remembers the selected draft for each route.
- The start screen requests `stage.browse` for editable route names and painting modification times. It reads the stage registry and file metadata only. A remembered route sorts first. Only a user selection or an explicit valid `?stage=` link opens a painting. The editor loads the asset catalog on demand for browsing or painting.
- The Drafts dialog requests `draft.browse` once with `include_official`. Route labels come from the registry, so browsing needs no terrain, geometry or survey fitting. The editor recognizes protected originals by their reserved catalog IDs. Editable copies have independent IDs. The retired direction stays hidden. The editor requests recovery summaries separately when expanded. Keep the compact draft metadata before the final `project` field so the reader can use the first 4 KiB. It falls back to a full JSON read for other layouts. Summaries are for display and selection only. Opening or changing a draft still requires its full painting and integrity checks.
- The UI keeps brush strokes in memory until an explicit Save, Save As or build action. File locks and revision checks reject stale writes. The build worker checks the queued draft revision and matching surveyed road before cooking.
- Starter catalog entries refer to compressed, hashed prepared road and survey payloads. Each opening verifies the payload and creates local authoring data. Manual imports sample a marked route and store derived data for future editing without the original tile. [Starter data and credits](../app/sample-data/starter-roads/README.md) · [LiDAR input contract](../app/LIDAR-ALPHA.md)

## From saved draft to ACR

1. **Build & Install** saves the selected draft where needed and starts a background workflow using its ID and revision. A completed build stores the exact project snapshot, audit and installation plan. If an installed stage belongs to another known workspace, its build output can live there while draft and workflow records stay in the authoring workspace.
2. The LiDAR build uses a Wales gameplay template and a gravel road. It reuses compatible road and physics output, produces course markings and replay cameras where applicable, and adds the painting and approved dressing. The background determines the ground treatment independently of foliage generation. Road texture width changes the visual shoulder. The automatic surround is a collision-disabled visual section outside the survey edge. Art dependencies come from the owner's game. [Geometry and build contracts](../app/LIDAR-ALPHA.md)
3. Each managed container uses a `.pak`, `.utoc` and `.ucas` trio. Registration manages Levels, Tracks, Track Variants and Track Locations. Menu builds preserve other rows and track managed and external providers. A painting update may retain compatible terrain and menu files. Preserve superseded Contour table-only trios because Quick Drive catalogs can still pin their hashes. ACR uses the highest-priority menu. The installer rechecks the exact plan against the build, destination, files and ownership, with ACR closed. A stale review needs a new plan.
4. Successful installation writes the ownership receipt, a registry entry when applicable, and a Quick Drive descriptor tied to the installed menu provider. Quick Drive reads the catalog separately. During removal the stage-management service consolidates superseded Contour menus, retargets their launcher descriptors and records the exact prior files for recovery. [Stage-management contract](development.md#installed-stage-management-service)

When a draft includes a loading photo, its normalized PNG is frozen in the snapshot. The cooker emits an uncompressed UI texture under the stage's private `/Game/Stagegen/` path in the painting archive. The shared menu includes `DT_LoadingScreen` when this stage needs its row added, changed or removed. It uses the active loading table as input and preserves other rows. Installation and rollback use the regular transaction for the painting and menu. [Loading photo guide](loading-screens.md)

`app/engine/` holds the vendored tools and reader/writer for the portable LiDAR path. The older Ajo and Switzerland workflows use explicitly selected prepared stages. Their reports describe those specific builds. [Source provenance](source-provenance.md) · [Foliage packaging](../app/FOLIAGE-PACKAGING.md) · [Performance notes](../app/PERFORMANCE.md)

## ACRLauncher Edition

The export-only Windows build starts `driver/launcher_zip.py` in place of the managed setup session. It discovers a supported Steam game and reconstructs the pinned Pánuco Edition 7 source against stock resources in temporary storage. Its menu writer uses the same stock reader with an empty overlay tree and isolated workspace. The only persistent output is a local ZIP under `%LOCALAPPDATA%\ContourDrivers\Exports`. The worker reopens it to verify the exact member list, lengths and SHA-256 digests before reuse. The menu, world and painting share a single mod folder. The worker never takes installation ownership, edits game files, registers Windows maintenance or attempts to parse other makers’ tables. ACR Launcher controls import, merging and removal. Standard Setup retains its full menu and ownership checks.
