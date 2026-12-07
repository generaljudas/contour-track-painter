# Contour: prepared-stage development notes

For the portable 0.2 tester preview, begin with the repository README and `docs/getting-started.md`. The notes below describe the older prepared Ajo/Elatia environment. Those scenes are not shipped starter content. Imported tracks can use the installed mesh and ground-material catalog; additional assets require in-game checks. Use **Share & Combine** to exchange work from a common shared track; see `docs/collaboration.md`.

**New Track** now starts an independent LiDAR project, including a short painting test mode. See [LiDAR alpha workflow and limits](LIDAR-ALPHA.md).

For the project rules and evidence on scenery package size, shared-mesh instancing, and in-game validation, read [Foliage packaging and performance](FOLIAGE-PACKAGING.md) before building repeated vegetation or props.

Run **Contour.exe** on the Windows PC with the existing rally authoring tools. Keep the executable and its adjacent files together. Contour is a Windows Forms application with embedded WebView2 and a local Python worker over private pipes. Saving is manual; closing prompts before discarding unsaved painting. Saved drafts and background build/install jobs survive reopening.

Contour uses one window per Windows session. Opening it again brings the existing window forward. The window title shows the selected stage. If an older version is already open, close it after preserving any unsaved painting to activate the updated window behavior.

If the final save fails while closing, Contour offers to keep the window open or close anyway. Closing anyway discards changes that were not saved from that window; previously saved drafts remain available. Use **Project → Export painting file** first if you need a recovery copy.

## Paint a stage

Choose **Switzerland Trail · Elatia Study** or **Ajo Mountain Drive · Elatia Style**. The shaded terrain comes from the surveyed road project. Green symbols show baseline scenery. The route slider takes you to a distance in survey metres, including the approach to the timing start.

Choose a brush in **Field kit** or search **All installed**. The kit contains 16 starting assets. The larger catalog indexes installed static meshes and candidate ground materials by name. The asset tiles render source mesh geometry using native UVs, colour textures and alpha masks. Click the large inspector preview to open the enlarged view and rotate the asset. These previews use simplified lighting. Supported material previews show one referenced colour texture. The map uses symbols and simplified shading.

- **B** paints a stroke. **Shift-click** places a single item at the pointer. Object brushes control density per 100 square metres, randomness, radius and scale. A zero randomness setting gives regular spacing. The seed controls repeatable variation.
- Fence brushes follow the stroke direction. Their density is measured in segments per 10 metres. Terrain brushes control coverage and randomness. The native material pass assigns a material to existing off-road triangles whose centres lie under the paint, so very narrow marks can miss coarse triangles.
- **E** erases the selected asset by default. Change the erase scope to thin a whole area. **Ctrl+Z** undoes a stroke and **Ctrl+Y** redoes it.
- Scroll to zoom at the pointer. Hold **Space** and drag to pan. Use **Driver view** and the route slider for a schematic driver-height sightline check.

## Save and build

**Save Draft** in the top bar, or **Ctrl+S**, keeps an immutable version of your painting without cooking or installing. **Drafts** lists saved versions and lets you save a custom name. Opening a draft first saves the current painting as a recovery draft. Painting saves are manual. Edits show Unsaved changes until Save Draft or Ctrl+S. Closing, switching stages or opening another draft prompts before discarding unsaved edits. Importing a painting also waits for an explicit save.

**Build & Install** opens one workflow. Click **Save draft & build** (or **Build a new draft**) to freeze a draft and build it in the background. **Keep painting** returns to the canvas. The footer shows progress and reopens the build window. After verification, review the exact destination, replacement/install filenames, sizes and plan ID, then click **Install this draft** with ACR closed. That button approves the displayed plan and uses the managed installer directly inside Contour. The previous completed build is kept for rollback. Newer edits are not changed or silently included in an older build. Installed track files remain on C: through the existing game-folder junction.


Ajo's normal build now converts both the original authored scenery and supported painted foliage to shared native meshes, with compact grouping. Every original placement is accounted for and its old baked geometry removed. All scenery sections and retained host streaming cells are audited. Unsupported painted foliage stops the build instead of silently expanding it into baked geometry. Terrain paint, horizon changes and unsupported non-foliage props can still use procedural sections, which are recorded separately. Switzerland retains its earlier native Low boxthorn and hybrid build policy.

The driver accepted the full Ajo 91_P conversion after reporting excellent performance. A successful audit checks packaged content and streaming registrations; other routes, asset combinations and densities still need their own in-game validation.

The desktop window reads stage inputs from the local Stage Lab and meshes and materials from the installed game. Its native writer preserves the driving geometry and gameplay exports. Spectators, fences and props are visual scenery. The full installed catalog includes layouts that the native reader may reject during a build. Existing bush erasure requires matching the authored instance to its installed geometry. Any mismatch is reported with the project still available for editing.

## Keyboard navigation

Hold WASD to pan the plan view while the brush is selected. Holding the painting button while navigating continues the current stroke under the cursor. Diagonal movement is normalized. The WASD speed slider beside the stage selector adjusts movement from 0.25x to 4x and remembers the preference on this computer. Driver view uses W/S to move along the route. Typing in fields, opening dialogs, switching stage/view, releasing keys or leaving the app stops keyboard navigation. Camera movement does not save or change the painting.

## Road texture width

The inspector's Road texture width control sets an extra 0-12 m of road gravel per side, in 0.5 m steps. Custom width off preserves the existing appearance, including its previous edge treatment. Custom width zero confines the gravel shader to the driving road. This is a visual material extension, not an editor for road alignment or driving width.

The value is stored with manual saves, named drafts, undo/redo and painting-file exports. The plan preview shows the wider band immediately. Build the saved draft to apply it in ACR. The cooker clips existing terrain triangles at the boundary and extends source road texture coordinates and edge colours. It verifies terrain surface area, the exact driving section, protected horizon sections and other gameplay exports. Terrain section flags are preserved. Binary checks passed at 0, 2 and 8 m on Ajo; final in-game appearance remains to be tested. The outer boundary has no additional feathered blend.

Automation can set road_texture_width_m through project.patch with expected_revision. Null restores the existing appearance. Older painting files without the field retain their previous behavior.

## Far away renders

The right-hand inspector contains an experimental **Far away renders** area. Select an actual Elatia mountain mesh and adjust its side, distance, size, route position and height. The thumbnail uses the real source mesh and textures with simplified lighting; the map and driver schematic do not render the mountain. The selection is saved with the painting and included in the next build. **Current background** keeps the existing stage background.

This first version places one non-colliding visual mesh. It adds the mountain to the gameplay streaming cell while preserving existing road and gameplay export payloads; streaming bounds are expanded only when they fit the configured loading radius. Ajo's existing synthetic horizon remains beneath it. The setup passed local package readback for both mountain choices with a small sample of native bushes; real appearance, seams, streaming, visibility and FPS are unverified in ACR. It is not an automatic recreation of Greece's entire far landscape, and it does not derive additional terrain from LiDAR.

## Local dependencies

This edition uses the Stage Workshop Python environment, NumPy, SciPy and Pillow, the existing Stage Lab tools and pinned local ACR reader, and the bundled Node decoder and Microsoft WebView2 runtime on this PC. The desktop distribution contains the editor code, executable and WebView2 SDK assemblies. The SDK is Microsoft.Web.WebView2 1.0.2903.40 from NuGet. Game models, textures, stage recordings and cooked containers are read locally.

`ACR_STAGE_LAB` selects the Stage Lab directory, `ACR_AJO_GREEN_SCENE` selects the Ajo green-wall authoring scene, `CONTOUR_PYTHON` sets the Python executable, and `CONTOUR_DATA` relocates projects, build outputs and the dedicated window profile. Existing defaults match the installed authoring environment.

Survey geometry credits follow the parent stage recipes, including US Geological Survey elevation data and © OpenStreetMap contributors for road alignment.


## Automation

ContourAPI.cmd exposes the versioned API from the command line. Run it with api.describe to discover its methods, or use --stdio for JSON-RPC. Read AUTOMATION.md for revision-protected editing, deterministic brush previews, persistent build jobs and installation plans.

## Development storage

Configure the external toolchain and an isolated data/work folder as described in [developer setup](../docs/development.md). Existing local profiles, mod-folder mappings and rollback state are workstation data and are not part of this repository. Source setup does not move installed mods.
