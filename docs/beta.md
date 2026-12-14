# Contour 0.3.0-beta.1

Build local gravel stages in Assetto Corsa Rally, paint in Plan or 3D and drive offline. This candidate is awaiting driving assessment. The two images below are the supplied loading photographs.

## Get on the road

1. Use Windows x64 with .NET Framework 4.8, Edge WebView2 Runtime and your own Steam installation of **Assetto Corsa Rally build 26756580**. Open [Releases](https://github.com/generaljudas/contour-track-painter/releases) and choose the matching **Windows ZIP** when available. Compare its SHA-256 with the accompanying checksum. The source download requires a separate build.
2. Extract the entire ZIP into a new folder. Start **Contour.exe**. Confirm the Steam game folder, any redirected mods folder and a writable workspace outside the application and game. Keep ample SSD space for builds, previous versions and recovery. The three builds together exceed 6 GB. Installation, draft snapshots and recovery copies need additional space.
3. Choose **New Track → Showcase stages**, select a direction and click **Build & Install**. No blank track or survey import is needed. Large stages can take several minutes. Leave Contour running. If you close the progress dialog, select the same showcase again to return to its current build.
4. Check the destination and file list, close ACR and select **Install this draft**. Open [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) and choose **Local stages**, the exact direction and a car for local practice. You can also use the Wales menu in ACR. Keep custom stages offline.

## Hafren Ridge 115% – Crowd and Dirt Lab

![Hafren loading photograph](../app/sample-data/showcases/hafren.png)

The 6.0017 km Forward run combines continuous dirt, widened shoulders and dense roadside groups. Its authored layout has 2,212 spectators, 40 escape reactions, 352 tape spans and 34 replay shots. Try this one first.

## North Wales Forest Run – Ridge 125%

![North Wales loading photograph](../app/sample-data/showcases/north-wales.png)

Both directions time 13.3473 km and share the forest. Forward has 4,843 spectators, 84 reactions, 736 tape spans and 81 shots. Reverse has 5,014 spectators, 84 reactions, 760 tape spans and 79 shots. The course has steep sections. Look for both names in the picker if you install both.

## Edit a copy

Use **Open editable copy**. Each opening creates a new independent route and a starting draft. Reopen your own work through **Drafts**. Save edits manually. **Save As** creates a second draft on the same route, so both drafts target the same custom installation. The official stages have separate IDs. Preserve an unsaved painting before switching projects.

Use [Driver view](driver-view.md) to place, select and transform assets. Set **Stage dressing** to Automatic, Sparse, Dense or Off. Tape and extra officials are independent options when dressing is enabled. The original showcase uses authored positions. Changing scenery or crowd settings can regenerate the arrangement to maintain clearance. A compatible deletion-only update can retain the earlier positions. Timing remains tied to the survey. [Loading photos](loading-screens.md) and [shared drafts](collaboration.md) travel with the project.

## Upgrade, remove or recover

Save and close the previous preview. Keep a backup of the workspace including drafts, builds and receipts. Extract into a new folder and point setup at the existing workspace. Build the saved draft again if an earlier job is waiting for installation. Old drafts keep dressing off unless enabled. A new cook may replace the road cache or repaint the full scene. Keep earlier experimental stages and their builders separate.

If a stage is missing, verify the supported game build, chosen workspace, mods destination and successful install, then reopen Quick Drive. Use **Open setup.cmd** for a changed path. A missing or damaged collection file requires extracting the complete matching ZIP again. Never mix versions by copying individual modules.

Close ACR before making changes. In Quick Drive open **Installed stages**, review the selected track and uninstall it. Keep the recovery copy until you have checked the remaining stages. Use the manager's restore option before making further changes. If an operation is interrupted, complete its recovery before another installation. Preserve the project, generated builds and ownership receipts. [Setup and troubleshooting](getting-started.md)

## Driving acceptance

Repeat this checklist for all three stages. Record the Contour version, ACR build, route, direction, car, settings and any problem's distance.

- [ ] Launch the named local stage. Check full-screen photo, direction and distance.
- [ ] Try Quick Start at the line and Drive to Start about 35 m back. Check contact, approach, marshal, countdown and timing.
- [ ] Check shoulders, distant terrain, vegetation and event props at crests and bends. Look for seams, floating objects and obstructions.
- [ ] Inspect varied animated spectators, reactions, sound, ribbon connections, officials and distance signs.
- [ ] Complete every sector and the finish. Check runoff, reset, pace calls and timing.
- [ ] Watch a fresh automatic replay from approach to runoff. Check framing, target tracking, focus, cuts and sightlines through crowds.
- [ ] Record frame times, visible streaming, stalls, crashes and repeat-run stability. Try an edited copy, reinstall and restore another stage.

The editor approximates game lighting, ground transitions, texture masks and draw distances. It does not simulate generated crowds or replay behavior. Archive checks cannot establish driving quality, FPS or compatibility with a different PC. [Data and image credits](../app/sample-data/showcases/README.md) · [Licensing](licensing.md)
