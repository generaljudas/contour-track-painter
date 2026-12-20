# Showcase and recovery guide

[Get a ready-to-install stage for offline driving](https://generaljudas.github.io/contour-track-painter/). Each Windows download includes its own setup and removal tool. The guide below covers the separate Contour editor.

Start with a finished stage to try Contour. The Windows release includes two desert gravel stages and the short FENCING/CONES TEST. You can drive them offline in Assetto Corsa Rally or open a copy to add your own scenery. The two desert stages pay tribute to Sinaloa, Mexico, and follow roads surveyed in Wales. In Assetto Corsa Rally, find the stages under **Wales**.

In 0.3.2, choose **New Track → Import LiDAR** to make and test a stage from your own survey. Desert and Greece-style gravel are the tested styles. Pavement, forests and other landscape styles are still rough and planned for future development. [Make a stage from your survey](survey-review.md)

## Get on the road

1. Use Windows x64 with .NET Framework 4.8, Edge WebView2 Runtime and your own Steam installation of **Assetto Corsa Rally build 26756580**. Choose the Windows ZIP under Assets. [Releases and checksums](https://github.com/generaljudas/contour-track-painter/releases)
2. Extract the entire ZIP into a new folder. Start **Contour.exe**. Confirm the Steam game folder, any redirected mods folder and a writable workspace outside the application and game. Keep ample SSD space for builds, previous versions and recovery. The two builds together exceed 4 GB. Installation, draft snapshots and recovery copies need additional space.
3. Choose **New Track → Showcase stages**, select a stage and click **Build & Install**. A spinner shows while Contour prepares the showcase. Large stages can take several minutes. Leave Contour running. If you close the progress dialog, select the same showcase again to return to its current build.
4. Check the destination and file list, close Assetto Corsa Rally and select **Install this draft**. Choose your stage under **Wales** in Free Practice. In the optional Quick Drive launcher, choose **Local stages**, select the stage and direction, and pick a car. Keep custom stages offline. With Quick Drive 0.2.0-beta.1, choose **Game setting**, **Morning** (08:05), **Noon** (12:00), **Evening light** (15:45) or **Night** (23:00) on either full showcase. [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases)

## El Habal – La Noria

![El Habal – La Noria loading photograph](../app/sample-data/showcases/hafren.png)

The timed stage runs 6.20 km. Accelerate out of the final right for about 160 m (525 ft) to the flying finish. You have another 283 m (928 ft) to slow down and roll up to the marshal. Spectators stand behind tape before the finish. The revised layout has 1,266 spectators, eight runners, 360 tape spans and 36 replay shots. New editable copies use this finish. Reopen the official showcase to update its draft and keep the previous version in recovery. Existing editable copies retain their original road and finish. Edition 5 still runs 6.00 km. Standalone drivers can run the edition 6 installer and select **Update stage**.

## Pánuco – Copala (Forward)

![Pánuco – Copala loading photograph](../app/sample-data/showcases/north-wales.png)

The 13.35 km stage has steep sections and reaches its high point about 8.7 km in. Its approved painting includes the final hairpin foliage. The revised layout has 2,398 spectators, 14 runners, 736 tape spans and 81 replay shots. The co-driver groups the kinks at 3.525 km and 5.575 km after green and calls the Right 2 exit at 5.712 km. Look for **Pánuco – Copala (Forward)** in Quick Drive.

## FENCING/CONES TEST (Forward)

The timed section is 69 m. The test uses the Gold Hill Road survey and the 24 placements from the approved test layout. Choose it in the same showcase picker for a short offline run or open an editable copy.

## Edit a copy

Use **Open editable copy**. Each opening creates a new independent route and a starting draft. Reopen your own work through **Drafts**. The list also identifies existing official showcase drafts as protected and shows their installation status when available. Choose an official entry's **Open editable copy** to start your own version; installing that copy creates a separate stage. A spinner shows while the list loads, then Contour reports the number of saved drafts. Save edits manually. **Save As** creates a second draft on the same route, so both drafts target the same custom installation. The official stages have separate IDs. Preserve an unsaved painting before switching projects.

Use [Driver view](driver-view.md) to place, select and transform assets. Set **Stage dressing** to Automatic, Sparse, Dense or Off. Tape and extra officials are independent options when dressing is enabled. Use [Show dressing](getting-started.md#stage-dressing) to check positions. The original showcase uses authored positions. An installed copy can keep its layout through compatible small scenery edits. Obstructions or changed crowd settings can trigger a fresh plan. Timing remains tied to the survey. [Loading photos](loading-screens.md) and [shared drafts](collaboration.md) travel with the project.

## Upgrade, remove or recover

Save and close the previous preview. Keep a backup of the workspace including drafts, builds and receipts. Extract into a new folder and point setup at the existing workspace. Build the saved draft again if an earlier job is waiting for installation. Old drafts keep dressing off unless enabled. A new cook may replace the road cache or repaint the full scene. Keep earlier experimental stages and their builders separate.

If you painted one of the ready-to-paint roads in beta.6, open the saved project through **Drafts**. In beta.7, **Import LiDAR** takes the place of the prepared-road picker in **New Track**.

If a stage is missing, verify the supported game build, chosen workspace, mods destination and successful install, then reopen Quick Drive. Use **Open setup.cmd** for a changed path. A missing or damaged collection file requires extracting the complete matching ZIP again. Never mix versions by copying individual modules.

The optional **Contour Stage Manager 1.0.0-preview.7** and its checksum are available on the [beta.6 release page](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.0-beta.6). Verify the ZIP, extract it to a permanent location, and run **Register with Quick Drive.cmd**. Close ACR, open **Installed stages** in Quick Drive and review the removal. The review lists the selected stage files and the superseded Contour menus it replaces. Newer Quick Drive builds require Stage Manager 1.0.0-preview.8 for permanent removal and community background tables. Check your version before uninstalling. A permanent uninstall leaves no backup. For older removals, check the remaining stages before deleting a recovery copy. Use the manager's restore option before making further changes. If an operation is interrupted, complete its recovery before another installation. Preserve the project, generated builds and ownership receipts. [Setup and troubleshooting](getting-started.md)

If you installed the official Pánuco in beta.5, select **Pánuco – Copala** in the showcase picker and build it again. Contour keeps the previous official draft recoverable and updates the existing installation when you approve the plan. Existing independent copies stay separate. Use **Installed stages** in Quick Drive to remove any unwanted independent copy or **Copala – Pánuco (Reverse)** from an earlier beta. Rebuilding a saved reverse draft requires a previously retained compatible editor.

## Driving acceptance

Use this checklist on a new survey or full showcase. For FENCING/CONES TEST, use the checks that apply to the short run. Record the Contour version, game build, route, direction, car, settings and distance to each problem.

- [ ] Launch the named local stage. Check full-screen photo, direction and distance.
- [ ] Try Quick Start at the line and Drive to Start about 35 m back. Before moving, check that the guide is visible. Watch his feet through the gestures, countdown and restart.
- [ ] Check shoulders, distant terrain, vegetation and event props at crests and bends. Look for seams, floating objects and obstructions.
- [ ] Inspect feet through full escape animations on both sides. Check for people on drop-offs and on the outside of bends after long straights. Check sound, ribbon connections, officials and distance signs.
- [ ] In offline Free Practice, compare contact with a standing group and a runner to a stock stage. Check the penalty, immediate reset to the centreline and zero speed. Pass through a vacated lane and check for false resets. Repeat with crowd detail reduced.
- [ ] Complete every sector and the finish. Check runoff, reset, pace calls and timing.
- [ ] Watch a fresh automatic replay from approach to runoff. Check framing, target tracking, focus, cuts and sightlines through crowds.
- [ ] Record frame times, visible streaming, stalls, crashes and repeat-run stability. Try an edited copy, reinstall and restore another stage.

The editor approximates game lighting, ground transitions, and when scenery comes into view. A drive and a replay reveal how crowds, cameras and performance behave in the game on your PC. [Data and image credits](../app/sample-data/showcases/README.md) · [Licensing](licensing.md)
