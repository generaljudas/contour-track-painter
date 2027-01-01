# Contour automation API v1

These methods use the same route geometry, asset catalog, workspace and native cooker as the desktop app. For setup and isolated testing, see [developer setup](../docs/development.md). [Workspace and identities](../docs/architecture.md#workspace-and-identities) explains how route IDs, saved-painting revisions and draft IDs relate.

## Connect

In an extracted preview, call the bundled interpreter from the package root. The default configuration uses the workspace selected in first-run setup. For development writes, set `CONTOUR_DATA` and use an isolated profile before starting the process.

```powershell
& .\runtime\python\python.exe -B .\automation.py api.describe
& .\runtime\python\python.exe -B .\automation.py stage.starters
& .\runtime\python\python.exe -B .\automation.py stage.create_starter --params .\starter-params.json
```

For the third command, create a JSON file with `{"id":"hafren-ridge"}`. From source, use the prepared developer interpreter and `app/automation.py`. `ContourAPI.cmd` is a command shortcut when `CONTOUR_PYTHON` is set. Python callers can import `automation.dispatch(method, params)`.

For machine clients, use `--stdio` and send one JSON-RPC 2.0 request per line. The desktop host exposes `POST /api/v1/rpc` through its private request bridge. Query `api.describe` for the current method and parameter inventory. CLI failures return a nonzero exit code. RPC revision conflicts return `-32009`; reload the saved version before applying further edits.

```json
{"jsonrpc":"2.0","id":1,"method":"asset.search","params":{"query":"Boxthorn","limit":20}}
```

## Open a route and find its assets

| Method | What it does |
| --- | --- |
| `stage.starters` → `stage.create_starter` | List the four prepared roads, then pass a catalog `id` to create a fresh full-route project. Its new stage key is distinct from the catalog ID |
| `stage.create_sample` | Create the independent short Gold Hill project |
| `source.inspect` → `stage.create` | Inspect a ground GeoTIFF, then supply `path`, `name`, `route_pixels` and `lidar_confirmed: true`. Choose `mode: "full"` or `"test"` and optionally `width_m`. Route pixels use full-resolution image coordinates |
| `sketch.list` | List saved workspace drawings by modification time. |
| `wizard.memory.get` | Read `records` and `version` for a workspace `scope`. Supply `sketch` with its current `revision`, or `stage` with an optional `draft` ID. |
| `wizard.memory.save` | Pass the same `scope`, the last version as `expected` and up to 24 compact records. Start with an empty version when absent. An empty array removes this brief. The maximum file size is 48 KiB. |
| `sketch.get` | Read a saved drawing by `id` with its revision. |
| `sketch.save` | Pass `name` and `sketch` JSON text. To update, include `id` and `expected_revision`. In source, optional `style` (`forest` or `desert`) records the preview choice outside the road geometry. An optional `painting` reference stores the source stage, revision and optional draft ID. |
| `stage.archive` | Move personal track IDs in `stages` to the recoverable deleted list with `deleted: true` or restore with `false`. Does not remove data or uninstall. |
| `stage.sketch_target` | Pass `stage` to get the eligible local installation or null. To link a new local revision pass this result as `update` with the original key as `edit_source` to `stage.create_sketch`. Installation still requires a reviewed build. |
| `stage.get_sketch` | Pass `stage` to read its original Free Draw sketch, including control points, elevation, width and banking. |
| `stage.review_verges` | Pass `stage` for a saved Free Draw road and optionally `painting` with `stage`, `id` and `revision`. Compare the saved and regenerated verges without writing. Returns `changed`, `before`, `after` and optional `transfer` counts. `gap_angle` estimates the steepest join in degrees between nearby rims separated by more than 30 m along the route. |
| `stage.create_sketch` | Pass `sketch` as the saved Free Draw JSON text and `name` for a fresh authored gravel route. Preserves the source recipe and adds start and finish space. Optional `preserve_lane` takes the original stage key and requires an identical recipe, driving mesh, centre, widths and stations. A matching `painting` also transfers pace note edits. |
| `stage.browse` | List editable tracks without opening any survey or painting. Returns `id`, `name` and `modified` (painting file modification time in Unix seconds, or null if unavailable). Pass `manage: true` to include deleted tracks, personal status, draft counts and registered installations. |
| `stage.list`, `stage.geometry` | Discover local projects and read centreline, right vector, station and width. Geometry uses metres in the survey-local frame. Optional `from_m`, `to_m` and `step` limit returned samples |
| `asset.search`, `asset.ecosystem` | Search the owner's installed asset catalog or [list assets for an ecosystem](#list-assets-for-an-ecosystem). Asset IDs are exact `/Game/` paths. Search paginates with `offset`, `limit` and `next_offset` |

`stage.create_starter`, `stage.create_sample` and `stage.create` create authoring projects. An install runs separately after cooking. [Supported input and limits](LIDAR-ALPHA.md)

`stage.create_sketch` accepts `contour-sketch/1` input. Use the same project, foliage, draft and reviewed install calls as for an imported route. The source kind identifies the authored geometry. An unbuildable curve or crossing is reported before registration. To keep compatible scenery pass `painting` with `stage`, `revision` and optional saved draft `id`. The result includes the starting draft and `transfer.kept` and `transfer.skipped` counts.

If you resized a GeoTIFF uniformly before import, pass the multiplier as `survey_scale` to `stage.create`, for example `1.15`. The importer records the scale for Greece Style Fill and uses the dimensions already in the file. Shared projects carry the declaration with the terrain.

## Open and review a survey

Use one persistent session for opening, fitting and creating the route. A new survey replaces the previous session. Use `source.inspect` and `stage.create` for direct single-file GeoTIFF creation with an already marked line.

1. `survey.open` takes `paths` (one LAS/LAZ or aligned ground TIFFs) or a starter `id`. Keep its `token` for subsequent requests. File results include `preview` and `source`. Starter results include a ready `route`. A nonempty `source.view_only` blocks fitting.

   Set `assist` to JSON `true` when opening paths to request local diagnostics, including for rejected files. An unreadable source can have a null `preview`. `source.coverage` gives cell counts, missing cells and the height range on readable grids. `source.advice` describes a blocked source. If `advice.convertible` or `source.height_adjust` is true, call `survey.prepare_ground` with `token` and the input elevation `height_unit`. Codes 9001, 9002 and 9003 mean metres, international feet and US survey feet. Omit the unit only when the file supplies it. Verify any suggested `masked_value` with the provider before accepting it.

   Coordinate or height preparation returns a preview image, `source.conversion`, coverage and a one-time `revision`. To accept the reviewed result call `survey.use_ground` with the original token and that revision. Keep its **new token**. Any previous fit is invalid. A copy with `conversion.same_grid` can reuse the same guide pixel positions. Obtain the user’s ground declaration again. Neither method writes back to the original file. A newer review invalidates the previous session.

   For an open assisted LAS or LAZ with `source.cloud_grid`, call `survey.prepare_ground` with `grid_m` and/or a boolean `measured_only` instead of `height_unit`. Use `cloud_grid.minimum_m` (automatic spacing) or a larger whole number up to 4 m. This reads the same raw points, returns new `source.coverage`, measured and estimated counts in `source.cloud_grid`, an image and a `revision`. The last successfully inspected GPX snapshot is rechecked in `report`. To check an edited guide too, send current-grid `route_pixels` and optional `width_m`. Inspect `line` for any warning. A new GPX inspection invalidates the candidate. On `survey.use_ground` remap each previous cloud pixel coordinate as `(old + 0.5) * oldSpacing / newSpacing - 0.5`, keep the returned token and reconfirm the ground. A stored `conversion.same_grid` describes an earlier height conversion only.

2. Optional `survey.guide` takes the token and a GPX `path`, returning full-resolution pixel pairs. Call `survey.fit` with the token, `route_pixels`, and `lidar_confirmed: true`. Optional fields include `width_m`, `follow` and `credit`. The returned route has a `version`, a `line` of [column, row, metres, elevation, cross slope in degrees] and suggested `repairs`. Starters use local plan coordinates in place of pixels.
   `survey.inspect_guide` takes the same token and GPX path. It returns `total`, issue `counts`, `clean`, `available` and up to 20 `choices`. Each choice has a one-based `segment`, `length` in metres, pixel `points`, and either the input point range (`first`, `last`) or a trimmed `start_m` along the section. A `warning` indicates a section needing adjustment. Pass the chosen points to `survey.fit` for full validation. Inspection neither changes the file nor creates a route. Pass `width_m` to check potential overlaps at a specific driving width. An optional `swapped` marks reversed coordinate fields needing review. A `simplified` choice records the original point count, retained count and maximum deviation in metres at the recorded fixes. `before_gap` and `after_gap` distinguish breaks in coverage from length limits. Optional `missing_fix` gives the first in-bounds point lacking a height. `gap` and `overlap` report the first coverage issue and possible self-intersection. `survey.inspect_line` takes `token`, current `route_pixels` and optional `width_m` to check edited controls without fitting. The result includes length, any warning and the issue location in map pixels. Treat all these checks as preliminary and review `survey.fit` separately.
3. `survey.create` needs the token, reviewed version and name. Optional `first` and `last` are inclusive source line indices. Set `reverse`, `scale` (1.0 to 1.5) and `repairs` (an array of accepted suggestion indices). Here scale changes actual geometry. Successful creation consumes the session. `survey.close` with the token discards an unused preview.
4. For a new skyline, set `far_away` to `{"preset":"elatia_360","variation":3}`. Values 0–7 select the original and seven alternatives. Omitting variation keeps the original. Old editors require the original setting without a variation field.

### Browse large surveys and suggest roads

[Desktop walkthrough](../docs/survey-review.md#explore-a-large-survey). The ordinary full-grid methods above keep their existing limits. The desktop adds `"browse": "auto"` and `"assist": true` to `survey.open`. Use `"browse": true` for an explicit overview of a compatible projected survey. Choose 1–32 aligned GeoTIFFs or 1–32 compatible classified LAS/LAZ tiles. Keep the token on every call.

1. When opening returns `progress: {points, total}`, call `survey.overview` with the token until the overview is ready. Use `survey.close` to cancel. If `source.overview` is absent, proceed with the original review flow. Otherwise `width` and `height` describe the survey at its original spacing, or a virtual 1 m grid for point clouds. Draw the downsampled `preview` over this extent. `source.focus` suggests a starting location.
2. For area requests send integer `bounds: [[left, top], [right, bottom]]` in that original grid, with right and bottom excluded. `survey.map_detail` provides a sharper navigation image without selecting any terrain. A costly cloud read can return `deferred: true`. Other area operations allow at most `source.area_limit` cells per box, currently 16 million. A 2,100 m square is a useful starting size at 1 m spacing.
3. `survey.search_area` takes a box and optional `width_m` and returns possible roads in **box-local pixels**. Add the box origin to draw the points on the main map. No ground in the box gives `empty: true` with an empty list. The active guide and fit remain available.
4. `survey.preview_area` takes the same box and returns an image, detailed `source` and one-time `revision`. To generate a new suggestion, set `trace: true` and optionally send local `route_pixels`, `snap_m` and `width_m`. A missed trace has no revision. A new ground or area preview supersedes the previous offer. Accept only the reviewed revision through `survey.use_ground` and keep its replacement token. To switch immediately for manual drawing, `survey.open_area` takes the box or, when `source.full_grid` is true, `whole: true`. It replaces the old work area and token on success. Reconfirm heights before fitting. Use `survey.overview` to recall the map with the active token.
5. On loaded ground, `survey.suggest_road` accepts an optional visible rectangle in grid pixels, optional `route_pixels` in driving order (1–10,000 marks), `width_m` from 2 to 12 and `snap_m` from 14 to 40. With no marks it searches the view. One point chooses a start. Two or more guide a route. Detection needs spacing of 2 m or finer. The result includes `message` and up to three `choices`. Each has editable `points`, plan `length`, signed endpoint `rise`, spline `elevation_m` samples and an optional maximum mark `offset` in metres. These are suggestions. Use `survey.inspect_line` to check for gaps, overlaps and steep spots (`steep.at_m`, `steep.label`, `pixel`). Use `survey.fit` with `follow: false` to review the accepted guide without a further lateral search.
6. On a classified cloud, `survey.prepare_ground` can repeat the previous search on a proposed grid of 2 m or finer. Pass `trace: true`, the original search `bounds` and any marks in **current** grid pixels. Compare `search.choices` before switching grids. These new points refer to the **proposed** grid. Check `source.area`, `inputs` and `hash_scope` when recording provenance. A selected area’s checksum covers the ground grid used for the section.

## Paint and save

1. Call `project.get` with the stage ID and keep its top-level `revision` as `expected_revision`. It identifies the saved painting. The revision inside the project identifies its underlying route.
2. Call `project.paint` with the stage, asset, points and expected revision. `commit: false` produces a preview project. Optionally set `commit: true` to write to the working painting without creating a named draft. This brush is deterministic for the same saved revision, inputs and seed. Its distribution can differ from the desktop brush.
3. Use `draft.create` with `project`, `expected_revision` and `name` for **Save As** or a first named save. Use `draft.replace` with the existing `id` and `expected_draft_revision` to implement **Save** for the active draft. The previous version is recoverable and can be found via `draft.trashed`. A save conflicts if either saved state has changed.
4. Use `draft.browse` without parameters to list up to 200 saved drafts per editable route. Pass `include_official: true` to also show protected showcase drafts with their showcase ID and installation status when known. Each summary includes the route name in `route`. Use `draft.list` for one stage and `draft.trashed` for its recovery copies. These lists read summaries. Use `draft.get` to read and validate a full painting.
5. Use `draft.rename` to change a label, `draft.trash` and `draft.untrash` for recoverable deletion, and `draft.restore` with the current `expected_revision` to reopen a draft. Opening archives the prior saved painting in a recovery draft. `draft.delete_trashed` permanently removes a recovery draft by stage and ID. This cannot be undone.

Example brush inputs. Substitute the stage and revision from `project.get`, and use a point on the paintable survey verge.

```json
{
  "stage": "lidar-0123456789ab",
  "expected_revision": "COPY_FROM_PROJECT_GET",
  "asset": "/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03",
  "points": [[120, 30], [150, 35], [180, 28]],
  "radius": 9,
  "density": 6,
  "randomness": 0.65,
  "scale": 1,
  "seed": 731905,
  "commit": false
}
```

Positions and radius use metres. Randomness ranges from 0 to 1. Density is objects per 100 m², fence segments per 10 m, or percentage coverage for terrain. The brush samples ground and excludes placements within protected road clearance and outside the paintable area.

`project.patch` requires `stage` and `expected_revision`. It can add complete placement records, remove baseline placement IDs, and delete previously added IDs. Each placement has `id`, `asset`, `x`, `y`, `angle` in radians, `scale` and `radius`. New LiDAR routes start with `road_texture_width_m` set to 5.5 m of extra visible gravel per side. Set it to any value from 0 to 12, or use `null` to turn off the custom extension. `project.validate` validates without saving. `project.summary` reports edit counts and station coverage. `scene.export` returns a build scene.

The first Desert Gravel v2 fill on a blank Free Draw project adjusts a standard 5.5 m extension to 1.2 m. To match it in an API client, set `road_texture_width_m` to `1.2` on that new sketch before submitting landmarks and saving the resulting painting. The job supplies the matching landscape. The caller saves it with the placements.

Use `far_away.presets` for background IDs. New LiDAR projects use `far_away: {"preset":"elatia_360"}` for Desert Dunes Fill. On supported LiDAR surrounds, set `variation` to pick a skyline as described above. Older `wales_360`, `loutraki_360` and `continuous_dunes` IDs still load. Ordinary builds with these presets use continuous dirt. The width targets the center of the gravel transition. Zero or absent width starts the transition at the road. Set `far_away: null` to leave the surround off and keep Wales ground. Historical single-mountain controls apply to prepared stages.

For Imperial Dunes set `far_away` to `{"preset":"imperial_360"}` without a variation and save the draft explicitly. Driver preview and cook automatically obtain and verify the fixed 390 MB USGS tile if needed. Opening a draft alone does not fetch it. To cache the tile in advance, `far_away.prepare_imperial` with `{}` returns `ready` and `downloaded`. The full cook derives the foliage fade from saved Greece Style Fill. See [Imperial Dunes](../docs/continuous-ground.md#imperial-dunes).

On full LiDAR routes with standard timing, `project.patch` accepts `stage_dressing: {"density":"auto","tape":true,"officials":true}`. This is the new-route default. Use `auto`, `sparse` or `dense` and include both booleans. Set the entire field to `null` to turn dressing off. Older drafts without this field stay off. The build job returns a `stage_dressing` summary. The audit also lists the generated cells.

Call `dressing.preview` with the complete `project` object and dressing enabled. It accepts unsaved edits. `source` is `installed` or `planned`. The `people`, `runners`, `marshals` and `signs` arrays contain `[x, y, z, yaw_degrees]` poses in survey metres. Each `tape` entry contains two XYZ endpoints. `course` lists planned or installed course markings, including placement, position and orientation. On a standard full route the course markings build independently of the crowd settings. `extra_marshals` excludes timing officials, and `skipped` counts sites by reason. Preview uses local game templates and leaves the saved draft and install alone. A later build rechecks the saved snapshot and installation.

Call `loading_photo.import` with a local `path` to a PNG, JPEG or WebP. Save the response as the LiDAR project's `loading_photo` field using `draft.create` or `draft.replace`. That field carries the filename and a base64 PNG of the fitted 1920×1080 photo. Set it to `null` to clear the installed photo on the next build and install. Omission leaves an earlier standalone overlay available. The install plan reports any photo action under `loading_photo`.

An editable full LiDAR draft can carry `pace_note_edits`. Each edit supplies `station_m` from the generated pace-note table, its `expected` list of original turn tokens, and a `cue` of `KinksStartingLeft`, `KinksStartingRight` or `null` to remove the matched call. Use the table's survey station, which includes the approach, and retain the stored precision. Save the list on the project with `draft.create` or `draft.replace`. Contour checks the original calls before applying edits. Deleting the field restores automatic calls on a full rebuild. The desktop preserves this field when saving.

## List assets for an ecosystem

Check `api.describe` first. The Windows gravel beta reports `forest_pavement_available: false`. It supports `forest_gravel` and `desert_gravel`. In the developer preview, call `asset.ecosystem` with `{"style":"forest_pavement"}` for Munster planting, roadside fixtures and French props. Use `forest_gravel` for Welsh forest assets or `desert_gravel` for Greece planting and props with either desert background. Each style uses the installed catalog and its autofill palette. No draft or stage ID is required.

The result contains `assets` (available `/Game/` paths) and `basis` (a description). Omitting `style` preserves the original Wales stage reference scan and tested palette. Listing a fixture does not generate its gameplay collision. Use the pavement build for fitted guardrails.

## Apply an ecosystem on a full LiDAR or Free Draw route

Contour applies the foreground and 360° landscape in one undoable edit. A persistent automation session can read the matching `far_away` from `greece_fill.start` or `greece_fill.status`, including after a landmark remix. Commit it to the document with the complete set of returned placements. An existing Elatia skyline variation is compatible with the same Elatia preset. Save explicitly. A build with mixed generated layers or the wrong landscape stops before packaging. Old drafts can still be opened and repaired.

| Preset | Fill flags | Returned landscape |
| --- | --- | --- |
| Desert Gravel v2 | Omit both flags | `elatia_360` |
| Forest Gravel | `forest: true` | `forest_360` |
| Imperial Dunes | `imperial: true` after `far_away.prepare_imperial` | `imperial_360` |

### Welsh Forest

Pass `forest: true` with `stage`, `revision` and optional `manual` to `greece_fill.start`. Follow the same polling and paging protocol as Greece Style Fill. Replace placements beginning with `welsh-forest-` or `greece-soft-fill-`, retaining manual objects. Set `far_away` to `{"preset":"forest_360"}` and save explicitly. Match the UI by changing the standard `road_texture_width_m` from 5.5 to 1.2 for forest. Leaving forest restores 5.5 if the width is 1.2. Preserve other widths, including null. The surrounding trees are generated during the build and stay outside the editable painting. Do not open a forest draft with older editors.

### Forest Pavement

Requires `api.describe` to report `forest_pavement_available: true`. The public gravel beta rejects paved projects before changing them.

For a full unbanked route, call `greece_fill.start` as for forest with both `forest` and `pavement` true. Pass the painting's `stage_dressing` settings to reserve space for rally tape. Use the same paging and close sequence. Keep manual placements and replace the existing generated fill. In the document save `"pavement": true`, `"far_away": {"preset": "forest_360"}` and `"road_texture_width_m": 0` together. Omit the pavement field entirely on gravel. A changed fill still needs an explicit save. See the [pavement guide](../docs/forest-pavement.md).

## Generate Greece Style Fill

For the source-only Wildshift trial on Forest or Desert Gravel, pass a whole `wildshift_seed` from 0 to 2147483647 to `greece_fill.start`. Omitting the seed preserves legacy behavior. Pass up to 20 earlier `summary.wildshift.sequence` strings from the same preset in `wildshift_history`. The caller manages this history. The ready summary includes `wildshift` with `seed`, `sequence`, `compared`, `repeats_m` and `cues_m`. Review stations are survey metres. Keep them away from blind drivers. Remix retains the profile and checks the resulting planting again.

Use one persistent Python or JSON-RPC `--stdio` session. Call `greece_fill.start` with `stage` and the surveyed `revision` from the painting document. Pass `imperial: true` when applying to Imperial Dunes. Supply `manual` as an optional array of hand-painted [x, y] pairs in survey metres for spacing. The default applies an inward fade. The result includes `summary.screen` with directional review windows and endpoint counts excluding the projected caps. Poll `greece_fill.status` with the returned `id` until the job is `ready` or `error`. Fetch `greece_fill.page` with that `id` and `offset: 0`, then continue using each `next_offset` until it is null. Each page contains `placements`. Call `greece_fill.close` with the ID when finished or to discard the run. Apply the landscape from the job. Follow the [Free Draw shoulder rules](../docs/desert-autofill.md#free-draw-shoulders) when preparing an initial fill.

### Optional survey landmarks

In a persistent session, start from a current full-route survey. Keep the ordinary style flags and paging protocol above. Omit `landmarks` for an unchanged fill. For example, the extra start parameters for a desert painting with no manual additions can be

```json
{
  "landmarks": {"mode":"varied","seed":42,"families":["field","farm","solar"]},
  "manual_items": [],
  "road_texture_width_m": 5.5
}
```

- A `landmarks` object defaults to `quiet`, seed zero and the original families for that style. Use `quiet`, `varied` or `fields` and a whole seed from 0 through 4294967295. `fields` allows only `field`. An explicit `families` list must be nonempty and distinct. Both styles offer `field`, `hay` and `house`. Desert adds `farm` and `solar`. Forest adds `cabin` and `timber`.
- Check `api.describe.optional_landmark_families` for `power` before requesting connected lines. Add `power` to the explicit family list in `quiet` or `varied` mode for either ecosystem, or pass `"families":["power"]` to study only this family. Keep the original group IDs and adjacent ordinals. A missing pole breaks the run. A new ID leaves a separate pole. Use a matching builder for these drafts.
- A line site includes `power.spans`, `conductors` per span, horizontal `length_m`, minimum vertical `gap_m`, `road_gap_m` over the buffered road and `lane_gap_m` directly over the driving surface. Both road distances can be null. `near_centre` is a proximity flag. A separate [geometry study](../docs/stage-performance/landscape/networks.md#testing-generated-lines) tests actual spline intersections. Inspect hand-edited poles in Driver view before saving and building.
- Send every hand-painted addition with `asset`, `x`, `y`, `scale` and `radius` in `manual_items` instead of the XY-only `manual`. Pass the intended final road texture extension per side in metres. Defaults for site clearance are 5.5 in desert, 1.2 in forest and 0 on preview pavement. Keep the painting's own width rules.
- At `ready`, inspect `summary.landmarks`. It includes settings, candidates, attempts, missing assets, unavailable families, added and cleared counts and the accepted `sites`. Each site has a `group` prefix, kind, station in metres, side (positive right), centre, area, radius of the group in `reach_m`, piece and plant counts and pin state. Zero sites is a valid result.
- Before paging, optionally call `greece_fill.remix` with the ready `id`, a new `landmarks` object and optional `keep` array of exact group strings from the current proposal. Pins require the same mode and inclusion of their families. Resend all wanted pins every time. On success use the new job ID immediately. The previous ID expires. Reusing the original planting prevents compounding clearings. The source survey revision must still match.
- Page only the chosen job. Close it in a cleanup step, including after cancellation. Preserve IDs, replace the original generated fill once and follow the usual explicit save and revision checks. The API does not save, build or install. Filters and pins are session choices. Keep your draft to preserve the exact layout.

For larger comparisons, the [offline survey tool](../docs/landmarks.md#compare-layouts-before-planting) can give your script proposals for many seeds without generating the underlying vegetation. On an empty full route with matching settings, compare its `placement_digest` against `summary.landmarks.placement_digest` before applying the fill. This digest covers only the proposed site rows.

## Share and combine

The API and desktop editor use the same additive blend. The target keeps its placements, their order, baseline scenery removals and settings, including road texture width, background, stage dressing, loading photo and saved pace-note edits. Source placements whose IDs are absent from the target are appended in source order. For shared IDs the target version is retained, including when the source changed its position or scale.

`collaboration.preview` reports `summary.added`, `matching`, `different` and `combined` as placement counts. `kept_settings` lists setting keys with different values, and `ignored_removals` counts source-only original-scenery removals. `conflicts` is an empty array for compatibility. Previously accepted sources return `already_imported` with the current combined count. Older bundles still undergo the same track and checkpoint validation.

Use `collaboration.export` with a project to create a portable authoring bundle. `collaboration.inspect` validates it and `collaboration.open` opens its shared track. To work from an existing draft, `collaboration.target` opens the selected target with a recovery checkpoint and an expected revision when replacing a saved painting. Review changes using `collaboration.preview` with the incoming bundle and target project. `collaboration.apply` takes the bundle and expected saved revision. Omit `choices`. An empty choices map from an older client is accepted. Contributors should branch from the same shared starting file, since independently opening the same starter creates distinct stage IDs. [User sharing guide](../docs/collaboration.md)

## Verify an installed import

Call `stage.version` with the exact `stage` ID. It reads the registry, owner, approved plan, audit,
installation receipt and all six live world and painting files. When Quick Drive has a catalog
entry it also checks the world and menu provider. A missing entry gives a null `menu_provider`.
Recheck the result after installing. This can take several seconds.

Use `version.content` to compare the route and package contents independently of container
priority. Use `version.files` for the exact private filenames and bytes and `plan_id` for the
approved operation. `version.recipe` tracks recorded build inputs, including the ordered edit
digest. A null profile means the edits are unknown. The IDs are fingerprints, not a sequence
number or proof of visual quality. Keep a reviewed pin for any event.

### Locally protected drives

When a workspace has opted into [drive protection](../docs/development.md), `stage.browse`
marks each active tracked editor route with `drive.id`, `drive.revision` and `drive.baseline`
(the original content prefix). `draft.browse` marks the same draft with `drive_baseline`
and `baseline_edits`. Use `draft.copy_original` with `stage`, `id` and `expected_revision` to open a separate editable route. To maintain the original, use the tracked draft for `workflow.start`. The installed route may have a
different ID. Use the returned `target_stage` for version checks and the route indicated by
`camber.list` for camber work. Do not substitute a showcase or infer identity from a title.

Protected plans have a `protected_parent` object. Check the stage, current content, profile
and proposed version with the driver before replacing an installation. In addition to the
plan approval, `workflow.install` and `install.apply` require `replace_content` with the
current 12-character content prefix. The installer rechecks the active parent and the
original baseline chain. A successful install creates a new linked plan. The initial test
pins stay frozen. The workspace rules block ordinary rollback across that drive baseline.

## Camber on an installed road

For an editable full Forward gravel project, pass its `stage` and project baseline `revision` to `camber.preview`. Rows are in survey metres and stations are relative to the timing start. Save the edits described below as `project.draft_camber` through `draft.create` or `draft.replace`. Build the named draft normally. An empty list clears the banks. Omitting the field keeps the older painting behavior.

For installed editing, call `camber.list`, then `camber.open` with the selected installed `stage`. Optionally give `camber.list` the open draft’s `stage`. Prefer an exact stage ID. If an editable showcase copy has no installation, a matching installed Forward original can carry `matches_draft: true` after the catalog and original lane geometry are checked. The match does not change draft ownership. For a just-completed camber installation, pass its receipt’s `plan_id` as `verify_plan` to `camber.open` to check both installed meshes and tyre collision against that plan. Returned `stations` are metres from the start. Each `rows` entry contains nineteen XYZ samples in world metres, with the lane in columns 6–12 and the centre at 9 (zero-based). The preview uses the original surface. Apply `edits` to see the saved version or `installed` for the current game version.

Pass `stage`, `parent`, `revision` and the complete `edits` list to `camber.save`. A fixed-length edit has numeric `at` (centre in metres from the start), `length` (40–500 m including ramps) and `degrees` (positive lowers the right side). A mouse pass has numeric `at`, `length` and a `samples` array of added angles in degrees. Samples are equally spaced across the pass at up to 2 m intervals, with zero at both ends. Pass angles add to the fixed-length profile up to ±16°. Both forms accept optional `smoothing`, an integer from 0 (off) to 100 metres each way, defaulting to 40. Preserve this per-edit brush setting when updating a segment. Builds use the previewed widths directly. Both forms accept a numeric `width` of 6–18 m across. For variable width, replace `width` with `widths`, an array of 3–50,001 evenly spaced samples spanning the section, at most 2 m apart. The array is independent of the angle samples. When present, `source_widths` holds the painted samples for reversible live smoothing, with the same length and bounds as `widths`. Preserve this array when changing angles. Omit it when replacing the width profile or changing its length. Values of 6–18 are metres across, zero retains the original shoulder and intermediate values below 6 blend that shoulder into the painted span. The preview and build interpolate linearly and weight overlapping widths by absolute angle. Omit both fields for the original narrow profile. Use an empty list to restore the original. Pass the returned revision with the same stage and parent to `camber.build`. Use the existing workflow status and exact-plan installation calls. Reopen after installing to get the new parent. Installed camber saves remain separate from painting drafts.

## Build and install a named draft

1. Call `workflow.start` with `stage` and `draft_id`. This queues a build from the selected draft revision.
2. Poll `workflow.status` with the returned 32-character workflow ID. `workflow.list` shows recent jobs. A ready build includes its folder and exact plan. `workflow.reveal` can open the built files in Explorer.
3. Review the plan's game build, destinations and file actions. Close ACR normally. For an authorized install or update, call `workflow.install` with the workflow `id` and `approval` equal to that job's exact `plan_id`. The desktop confirmation supplies the same value. Review a new plan if the files or providers change. In source, `merged_menu_files` records the read-only combined list inputs. A populated `daily_refresh` includes the standard ACR Daily executable and hash. Approving this workflow also requests Daily’s own list refresh after the stage transaction commits. Read `receipt.daily_notice` for the result or manual steps. An empty `daily_refresh` requires a manual refresh. Direct `install.apply` does not launch Daily.
4. Poll for `installed` or a `ready` result with `install_error`. In the latter case the build and draft remain available. Use the job's error and audit to diagnose the issue. Editing and manual saves can continue while a workflow runs. The installed version follows the frozen build snapshot.

A blocked scenery placement appears as `placement_issue` in the failed job, with its ID, map coordinates and route distance. When `can_omit` is true, pass the failed workflow ID as `omit_from` to `workflow.start` for the same saved revision. This retry excludes unplaceable scenery from the build and records the exclusions in the audit and plan. The saved draft keeps the placements.

`install.plan`, `install.apply` and `install.restore` provide the lower-level reviewed build-folder and plan-file path. Run `install.restore` with the install-plan file and its original approval ID. A first-install rollback removes its stage registration and launcher entry. Restoring an update requires the earlier records and backup packages. After active-only cleanup the worker refuses rollback before changing any files. If preview 23 already reverted the files, run the same command in preview 24 with the original workspace, plan and build receipts to reconcile the listings. Use an isolated destination for install and rollback tests. Managed stage removal and recovery use a separate process/JSON contract consumed by Quick Drive. [Installation safeguards](../AGENTS.md) · [Stage-management service](../docs/development.md#installed-stage-management-service)

**Windows 0.3.30** includes the following cleanup behavior and release operations. Check [release status](../docs/status.md) and inspect the running API before using them.

After a successful editor update the returned receipt can include `cleanup` with `builds`, `bytes` and an optional `skipped` count. Only the active editor build is retained. The installer clears temporary rollback packages after successful registration. Protected plans remain available for verification. A `cleanup_error` reports incomplete housekeeping after the stage was installed. Do not repeat an installation to retry cleanup.

`releases.open` opens the fixed public GitHub Releases page. On explicit request, `releases.download` accepts `key` (`habal`, `panuco`, or `hairpin`) and returns the verified ZIP's `path` and `sha256`. No caller-provided URL or destination is used. The package stays in Downloads until removed by the user. Neither operation installs files. Use saved drafts for unpublished edits.

### Automatic replay review in the source preview

For a ready full build, read `replay_cameras.coverage` from the build’s `audit.json`. With coverage version 1, `before.timed` and `after.timed` summarize the competitive section. `shots` follows cut order. Each shot has five `keys_m` and `lens_mm` entries, survey-local `eye_m` and a signed `offset_m`. Distances follow the cooked centre spline from the start of the approach. `review_m` lists up to eight problem ranges. Keep individual samples with equal endpoints. [Field meanings, limits and verification](../docs/stage-performance/camera-coverage.md#review-a-shot)

An absent report means this path did not measure the view. With `retained: true` an incremental or camber build kept its parent’s cameras. Only positions and lens settings carry forward in the report. Use a new full build to get fresh scores. These estimates give no verdict on playback or driving.

## Diagnostics and legacy tools

`performance.inspect` reports placement and baseline counts, available source triangle counts and the intended native or baked build path. Audit and package readback verify content. Record driving behavior and measured frame times separately.

`build.start`, `build.status`, `build.wait` and `build.list` support older scripted workflows. These builds use separate 12-character job IDs under `jobs/`. `build.wait` waits up to 60 seconds at a time. Use `representation: "auto"` for imported LiDAR stages. Prepared Ajo and Switzerland experiments have their own source and native-instancing rules. [Foliage packaging](FOLIAGE-PACKAGING.md)

## Showcases

`showcase.list` returns the direction, timed length, title and ID of each included stage. Pass the ID and a boolean `editable` to `showcase.open`. False prepares or reuses an immutable driver project. True creates a new surveyed project with an independent named draft. Use the returned stage and draft ID with the existing workflow methods. Installation still requires reviewing the generated plan. Request `stage.list` with `editor` true to hide official driver projects.
