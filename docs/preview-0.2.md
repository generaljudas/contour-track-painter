# Contour 0.2 tester preview

**Historical notes for preview 35.** For current downloads and instructions see [Windows releases](https://github.com/generaljudas/contour-track-painter/releases) and the [beta guide](beta.md). The inspector's **Autofill** menu offers **Greece Style Fill** for full LiDAR tracks. It paints the surveyed roadside, blends transitions between sections and selects **Desert Dunes Fill**. You can review, edit or undo the result before saving. [Greece fill research](research-greece-fill.md) � [Setup and recovery](getting-started.md)

Clocaenog Mountain Road was removed from the starter catalog and the Windows package after the driving review. [Drive review](forest-autofill-drive-review.md)

## Preview 31

Contour builds the Greece research ground, pebble materials and distant landscape from its shared painting. Greece is the only offered 360° landscape. Older background selections are accepted and rebuilt as Greece. The latest distant-terrain treatment and independently built shared stage still need driving checks.

## Preview 30

The earlier fixed placement and sharing-file caps are removed; resource limits still apply. Eligible deletion-only updates can reuse an installed LiDAR painting, an experimental path not yet independently driven.

## Preview 29

Seven grass assets use material alternatives that passed a driver's in-game color test. Three geometrically identical wide grass variants align to the local slope on rebuild; Wild Grass 01 Wide was driven successfully on both sides of a test road. The asset library can filter tested appearance and measured fine details. These results do not establish appearance or grounding in every environment, and a few unnamed bushes still did not sit well on uneven ground. Independent Windows setup and full-route driving checks remain open.

## Preview 28

Plan and Driver views correct the mirrored road sides from earlier previews, and Plan shows forward arrows and route ends. Existing placements are not moved; review older drafts before rebuilding. Automated coordinate and editor checks passed; in-game confirmation of this display correction remains open.

## Preview 24

Rolling back a first installation clears its installed-stage and Quick Drive entries. Rolling back an update restores the previous build's entries and files. Preview 24 can also finish a compatible preview 23 rollback using the original plan and build receipts.

## Preview 22

Share & Combine now adds missing placements and keeps the target version of every shared ID automatically. One review shows additions, matches, differences and the final placement count. The target keeps its road texture width, background and original-scenery removals. [Team workflow](collaboration.md)

## Preview 21

New LiDAR routes start with **Road texture width** enabled at **5.5 m of extra gravel per side**. The slider controls the visible verge. Existing paintings retain their saved appearance. This candidate builds gravel stages only. Full desktop support for bringing your own LiDAR track is a future release commitment.

## Preview 20

- New Track offers five ready-to-paint routes and the short Gold Hill Practice Area. The desktop UI no longer exposes experimental LiDAR import or click-to-mark road creation. Previously imported routes still open in the editor.
- This preview adds an optional first-track guide, activity indicators for build and asset previews, and a Windows app icon. New Quick Drive descriptors include timed distance when the build provides valid timing gates.
- Preview 20 was originally distributed to private testers. Independent PC and full-route driving checks are still open.

## Preview 19

- The packaged starter selector showed all five prepared roads on the development PC. An isolated packaged check opened and saved all five as independent projects, saved a 32-placement test painting and cooked Hafren Ridge Forest to a reviewed installation plan with the Wales off-road ground. The test stopped at the plan. The package ZIP and its 1,678 payload hashes were verified.
- Five separately cooked starter candidates were installed from preview 16 builds, and their files and Quick Drive selections were verified. The app now creates new editable projects from those same road and survey data. Preview 19 applies the current background setting on rebuild. The five roads still need full driver assessment. [Starter tracks](starter-road-workflow.md)
- **LiDAR route** and **Current draft** identify the road and painting separately. **Save** updates the current named draft and **Save As** creates another. The packaged preview 18 workflow was checked for naming, recovery and preserving existing drafts, and carries forward into preview 19.
- Preview 16 added the automatic Wales treatment outside the driving road across the full imported route. Preview 17 added the three selectable 360° backgrounds, with Wales hills on new LiDAR projects. The tester accepted the Wales hills visually on the short Gold Hill sample. Other presets, long-route visual transitions and measured frame times still need in-game checks.
- Quick Drive's managed stage uninstall, restore and recovery were checked using isolated fixture files and copies of native packages. Treat that separately from Contour's build validation and from live in-game behavior. [Service development notes](development.md#installed-stage-management-service)

## Implemented

- Portable Python 3.12, NumPy 2.3.5, SciPy 1.16.3, Pillow 13.0.0, Node 24.22.3, pinned native reader/writer and checksum-verified WASM decoder.
- Native first-run Steam/game-build and workspace validation; preferences and projects outside replaceable app files.
- Manual saving and target/source draft blending.
- An included Gold Hill Road survey excerpt, ready to open as an independent painting project without importing a file. [Source credits](../app/sample-data/README.md)
- Shared project/terrain identity checks, aggregate blend review, idempotent acceptance, stale-save rejection and recovery checkpoints/transaction journal.
- No runtime Git, external source checkout, developer catalog cache or private USMAP requirement.

## Validation scope

The source documentation sweep verified the bundled and legacy paths with 70 Python tests and both Node editor test scripts. The installer now retains older table-only menus so a new starter installation keeps existing Quick Drive descriptors valid. Two consecutive installations were checked in an isolated fixture. The previously packaged preview 19 predates this installer fix.

Earlier preview regressions covered setup, bundled startup, import/build/install guards, steep cross-slope reporting, draft conflicts and renaming, numeric JSON roundtrips, independent contributions, baseline rejection, repeated imports and interrupted combine recovery.

The portable smoke workflow uses the real IGN ground-raster example as user input, with development environment variables removed and only bundled Python/Node on the tool path. It imports a route, exchanges painting between two isolated workspaces and combines shrubs plus grass. The native cook produces nine files totaling about 307 MB and verifies managed installation/restore **in a generated Steam fixture**. Installed stock resources are read only. This does not authorize or perform a new installation in the real game.

Desktop testing on the development PC covered first-run setup, a short LiDAR route, separate boxthorn and grass draft files, target/source selection and a saved 139-placement blend (94 + 45). A recovery checkpoint preserved the prior target, and the original active painting was untouched. The packaged worker then built the 20-yard patch and prepared a 9-file, 307 MB installation plan while preserving an older Contour menu trio as a hashed external input. That build/preparation step changed no game files. Package assembly runs bundled dependency/version and API-startup checks. Each ZIP includes payload hashes and a SHA-256 sidecar.

Two initially installed LiDAR worlds stalled on Loading. A controlled version retaining the original donor collision reached the service park; a subsequent version cleared the one overlapping donor mesh and also loaded. The tester reported the car was on the road and grass appeared, but the severe camber prevented driving down it. The road data reaches about 49 degrees of cross slope between wheel positions. Shrub visibility, a complete drive and other runtime behavior remain unconfirmed. A fresh isolated source cook reproduced the successful collision payload byte for byte; it has not itself been driven. The short painting window still brings a roughly 273 MB donor world.

The included Gold Hill Road sample was built from the packaged worker with two test plants and installed after review. Quick Drive confirmed the correct service park. The tester reported that the sample looked good and loaded quickly on this PC; no instrumented load-time measurement or independent PC test was performed. The included sample opens blank for new projects.

The earlier short-route fresh-ground pilot used a visual atlas from four installed WalesShared textures. Binary checks verified unchanged road geometry, collision and timing. The tester described the result as **"Better starting ground."** This feedback led to the current full-route Wales ground treatment. Timing a complete drive and measuring performance remain separate checks.

## Release gates still open

- An independent clean Windows PC: .NET/WebView2 prerequisite handling, spaces/non-ASCII paths, import, sharing, build, install, update and restore through normal app controls.
- A real multi-file team pilot, including overlapping contributions and recovery.
- Drive a suitable marked route and check contact, both blended asset types, timing/reset/finish, lighting, streaming and FPS.
- Review redistribution terms for the combined package and geographic data. First-party code and documentation carry the MIT License. Windows builds are unsigned.
- Broader scenery assets and authoring assignments.

Ajo 91_P's earlier accepted driving result remains separate evidence. It does not replace the imported-world drive or establish a frame-time budget.
