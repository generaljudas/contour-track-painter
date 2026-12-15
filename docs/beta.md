# Contour 0.3.0-beta.6

Drive two desert gravel stages and the short FENCING/CONES TEST offline in Assetto Corsa Rally, or open a copy to paint in Plan or 3D. The two desert stages pay tribute to Sinaloa, Mexico, and follow roads surveyed in Wales. In ACR, find the stages under Wales.

## Get on the road

1. Use Windows x64 with .NET Framework 4.8, Edge WebView2 Runtime and your own Steam installation of **Assetto Corsa Rally build 26756580**. Open [Releases](https://github.com/generaljudas/contour-track-painter/releases) and download **Contour-0.3.0-beta.6-windows.zip**. Compare its SHA-256 with the accompanying checksum. The source download requires a separate build.
2. Extract the entire ZIP into a new folder. Start **Contour.exe**. Confirm the Steam game folder, any redirected mods folder and a writable workspace outside the application and game. Keep ample SSD space for builds, previous versions and recovery. The two builds together exceed 4 GB. Installation, draft snapshots and recovery copies need additional space.
3. Choose **New Track → Showcase stages**, select a stage and click **Build & Install**. A spinner shows while Contour prepares the showcase. Large stages can take several minutes. Leave Contour running. If you close the progress dialog, select the same showcase again to return to its current build.
4. Check the destination and file list, close ACR and select **Install this draft**. Open [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) and choose **Local stages**, the exact direction and a car for local practice. You can also use the Wales menu in ACR. Keep custom stages offline. With Quick Drive 0.2.0-beta.1, choose **Game setting**, **Morning** (08:05), **Noon** (12:00), **Evening light** (15:45) or **Night** (23:00) on either showcase.

## El Habal – La Noria

![El Habal – La Noria loading photograph](../app/sample-data/showcases/hafren.png)

The finish sits about 169 m above the start. The 6.00 km climb crests just over 5 km into the stage before dropping toward the finish. Its authored layout has 2,212 spectators, 40 escape reactions, 352 tape spans and 34 replay shots. Try this one first.

## Pánuco – Copala (Forward)

![Pánuco – Copala loading photograph](../app/sample-data/showcases/north-wales.png)

The 13.35 km stage has steep sections and reaches its high point about 8.7 km in. Its approved painting includes the final hairpin foliage. It has 4,843 spectators, 84 reactions, 736 tape spans and 81 replay shots. The co-driver groups the kinks at 3.525 km and 5.575 km after green and calls the Right 2 exit at 5.712 km. Look for **Pánuco – Copala (Forward)** in Quick Drive.

## FENCING/CONES TEST (Forward)

The timed section is 69 m. The test uses the Gold Hill Road survey and the 24 placements from the approved test layout. Choose it in the same showcase picker for a short offline run or open an editable copy.

## Edit a copy

Use **Open editable copy**. Each opening creates a new independent route and a starting draft. Reopen your own work through **Drafts**. The list also identifies existing official showcase drafts as protected and shows their installation status when available. Choose an official entry's **Open editable copy** to start your own version; installing that copy creates a separate stage. A spinner shows while the list loads, then Contour reports the number of saved drafts. Save edits manually. **Save As** creates a second draft on the same route, so both drafts target the same custom installation. The official stages have separate IDs. Preserve an unsaved painting before switching projects.

Use [Driver view](driver-view.md) to place, select and transform assets. Set **Stage dressing** to Automatic, Sparse, Dense or Off. Tape and extra officials are independent options when dressing is enabled. Use [Show dressing](getting-started.md#stage-dressing) to check positions. The original showcase uses authored positions. An installed copy can keep its layout through compatible small scenery edits. Obstructions or changed crowd settings can trigger a fresh plan. Timing remains tied to the survey. [Loading photos](loading-screens.md) and [shared drafts](collaboration.md) travel with the project.

## Upgrade, remove or recover

Save and close the previous preview. Keep a backup of the workspace including drafts, builds and receipts. Extract into a new folder and point setup at the existing workspace. Build the saved draft again if an earlier job is waiting for installation. Old drafts keep dressing off unless enabled. A new cook may replace the road cache or repaint the full scene. Keep earlier experimental stages and their builders separate.

If a stage is missing, verify the supported game build, chosen workspace, mods destination and successful install, then reopen Quick Drive. Use **Open setup.cmd** for a changed path. A missing or damaged collection file requires extracting the complete matching ZIP again. Never mix versions by copying individual modules.

Download and verify the optional **Contour-Stage-Manager-1.0.0-preview.7-windows.zip** from the same release. Extract it to a permanent location and run **Register with Quick Drive.cmd**. Close ACR, open **Installed stages** in Quick Drive and review the removal. The review lists the selected stage files and the superseded Contour menus it replaces. Check the remaining stages before deleting the recovery copy. Use the manager's restore option before making further changes. If an operation is interrupted, complete its recovery before another installation. Preserve the project, generated builds and ownership receipts. [Setup and troubleshooting](getting-started.md)

If you installed the official Pánuco in beta.5, select **Pánuco – Copala** in the showcase picker and build it again. Contour keeps the previous official draft recoverable and updates the existing installation when you approve the plan. Existing independent copies stay separate. Use **Installed stages** in Quick Drive to remove any unwanted independent copy or **Copala – Pánuco (Reverse)** from an earlier beta. Rebuilding a saved reverse draft requires a previously retained compatible editor.

## Driving acceptance

Use this checklist for the full stages and its applicable checks for FENCING/CONES TEST. Record the Contour version, ACR build, route, direction, car, settings and any problem's distance.

- [ ] Launch the named local stage. Check full-screen photo, direction and distance.
- [ ] Try Quick Start at the line and Drive to Start about 35 m back. Check contact, approach, marshal, countdown and timing.
- [ ] Check shoulders, distant terrain, vegetation and event props at crests and bends. Look for seams, floating objects and obstructions.
- [ ] Inspect varied animated spectators, reactions, sound, ribbon connections, officials and distance signs.
- [ ] Complete every sector and the finish. Check runoff, reset, pace calls and timing.
- [ ] Watch a fresh automatic replay from approach to runoff. Check framing, target tracking, focus, cuts and sightlines through crowds.
- [ ] Record frame times, visible streaming, stalls, crashes and repeat-run stability. Try an edited copy, reinstall and restore another stage.

The editor approximates game lighting, ground transitions, texture masks and draw distances. It does not simulate generated crowds or replay behavior. Archive checks cannot establish driving quality, FPS or compatibility with a different PC. [Data and image credits](../app/sample-data/showcases/README.md) · [Licensing](licensing.md)
