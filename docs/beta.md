# Showcase and recovery guide

This guide covers the three **editor showcases** in [Contour 0.3.27 for Windows](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.27). Editor installations appear under **Wales**. El Habal and Pánuco pay tribute to Sinaloa, Mexico, and follow roads surveyed in Wales. The short FENCING/CONES TEST uses Gold Hill Road.

**Looking for downloadable stages?** The [stage download page](https://generaljudas.github.io/contour-track-painter/) offers playable ZIPs for El Habal, Pánuco and Switchback School. Check the SHA-256 digest for [Switchback School R3](https://github.com/generaljudas/contour-track-painter/releases/tag/switchback-school-r3) or [El Habal and Pánuco R2](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2). Remove any previous copy of the same stage through its original manager before changing installation methods. For an older Setup installation, reopen its installer for maintenance.

Use **New Track → Import LiDAR** to make a stage from your own survey. In Contour 0.3.27, [choose Forest Gravel or Desert Gravel](getting-started.md#choose-your-ecosystem) to fill the route. The three showcase layouts stay unchanged. [Survey guide](survey-review.md) · [Release status](https://github.com/generaljudas/contour-track-painter/blob/main/docs/status.md)

## Get on the road

1. Use Windows x64 with .NET Framework 4.8, Edge WebView2 Runtime and your own Steam installation of **Assetto Corsa Rally build 26756580**. Download the [0.3.27 editor ZIP and checksum](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.27).
2. Extract the entire ZIP into a new folder. Start **Contour.exe**. Confirm the Steam game folder, any redirected mods folder and a writable workspace outside the application and game. Keep ample SSD space for builds, previous versions and recovery. The two builds together exceed 4 GB. Installation, draft snapshots and recovery copies need additional space.
3. Choose **New Track → Showcase stages**, select a stage and click **Build & Install**. A spinner shows while Contour prepares the showcase. Large stages can take several minutes. Leave Contour running. If you close the progress dialog, select the same showcase again to return to its current build.
4. Check the destination and file list, close Assetto Corsa Rally and select **Install this draft**. Choose your stage under **Wales** in offline Free Practice. In the optional [Quick Drive launcher](https://github.com/generaljudas/acr-quick-drive/releases), choose **Local stages**, select the stage and direction, then pick your car and conditions.

## El Habal – La Noria

![El Habal – La Noria loading photograph](../app/sample-data/showcases/hafren.png)

The timed stage runs 6.20 km. Accelerate out of the final right for about 160 m (525 ft) to the flying finish. You have another 283 m (928 ft) to slow down and roll up to the marshal. Spectators stand behind tape before the finish. The revised layout has 1,266 spectators, eight runners, 360 tape spans and 36 replay shots. New editable copies use this finish. Reopen the official showcase to update its draft and keep the previous version in recovery. Existing editable copies retain their original road and finish, including earlier 6.00 km versions.

## Pánuco – Copala (Forward)

![Pánuco – Copala loading photograph](../app/sample-data/showcases/north-wales.png)

The 13.35 km stage has steep sections and reaches its high point about 8.7 km in. Its approved painting includes the final hairpin foliage. The revised layout has 2,398 spectators, 14 runners, 736 tape spans and 81 replay shots. The co-driver groups the kinks at 3.525 km and 5.575 km after green and calls the Right 2 exit at 5.712 km. Look for **Pánuco – Copala (Forward)** in Quick Drive.

## FENCING/CONES TEST (Forward)

The timed section is 69 m. The test uses the Gold Hill Road survey and the 24 placements from the approved test layout. Choose it in the same showcase picker for a short offline run or open an editable copy.

## Edit a copy

In the source preview, **Edit** in Drafts opens your copy directly. In Windows 0.3.27, use **Open editable copy**. Each opening creates a new independent route and a starting draft. Reopen your own work through **Drafts**. The list also identifies existing official showcase drafts as protected and shows their installation status when available. Choose an official entry's **Open editable copy** to start your own version; installing that copy creates a separate stage. A spinner shows while the list loads, then Contour reports the number of saved drafts. Save edits manually. **Save As** creates a second draft on the same route, so both drafts target the same custom installation. The official stages have separate IDs. Preserve an unsaved painting before switching projects.

Use [Driver view](driver-view.md) to place, select and transform assets. Set **Stage dressing** to Automatic, Sparse, Dense or Off. Tape and extra officials are independent options when dressing is enabled. Use [Show dressing](getting-started.md#stage-dressing) to check positions. The original showcase uses authored positions. An installed copy can keep its layout through compatible small scenery edits. Obstructions or changed crowd settings can trigger a fresh plan. Timing remains tied to the survey. [Loading photos](loading-screens.md) and [shared drafts](collaboration.md) travel with the project.

## Upgrade, remove or recover

Save your draft manually and back up your workspace, including drafts, builds and receipts. Choose **Update available**, then **Restart to update**. For a manual update, close Contour, extract the complete ZIP into a new folder and select the existing workspace. Rebuild any older pending job before installation.

Open older prepared-road paintings through **Drafts**. The current **New Track** menu uses **Import LiDAR** for new survey projects.

If a stage is missing, verify the supported game build, chosen workspace, mods destination and successful install, then reopen Quick Drive. Use **Open setup.cmd** for a changed path. A missing or damaged collection file requires extracting the complete matching ZIP again. Never mix versions by copying individual modules.

### Editor installations and Quick Drive

Quick Drive can launch a recognized custom stage without a separate service. For removal and recovery, use a compatible **Contour Stage Manager**. Verify the service ZIP against its checksum, extract it to a permanent location and run **Register with Quick Drive.cmd**. The [older beta.6 service download](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.0-beta.6) is preview.7. Permanent removal and community background tables require preview.8. Check the version required by your launcher before continuing.

- Close ACR and open **Installed stages…** in Quick Drive. Review the exact stage files, shared menus and recovery options. A permanent uninstall leaves no backup.
- **Recovery copies…** can restore an eligible removal or finish an interrupted change. Complete interrupted recovery before another installation. Keep the project and ownership receipts.
- After a successful LiDAR or Free Draw update, Contour removes verified obsolete builds for that stage. Keep named drafts for your own work. To recover a published Christmas Rally R2 stage, use **Project → Recover published stage**. [Build history and recovery](getting-started.md#how-much-build-history-does-contour-keep)

### Earlier Pánuco installations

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
