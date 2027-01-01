# Review an installed stage in replay

Experimental Windows developer tool. Tested in offline Free Practice on ACR build 26756580. This source tool is separate from the packaged editor.

## Choose a route

The read-only corridor reader accepts Forest Pavement as well as continuous gravel. The close road camera keeps the historical name `gravel` on both surfaces. The camera uses the verified original road inside the installed world, including its timing offset. This does not enable camber editing on pavement.

Use the [Contour development environment](../../docs/development.md), your managed installation workspace, Pillow 11.2.1 or later and a configured Quick Drive 0.2.3 installation with its matching UE4SS adapter. Run from the repository root.

```powershell
$review = 'build/StageInspection/inspect_stage.py'
python -B $review
python -B $review --choose
```

The first command lists compatible managed Forward roads. The second saves a camera plan to a new folder in Downloads. Planning reads the installed build and checks the road packages against their receipts. It uses the centre lane with the same three-dimensional distance measurement as the camber editor. The start and finish refer to the timing gates. The camera sits a few metres behind each mark. Spacing determines how much you will skip between samples. For a short test stage try 10 m.

The run summary, contact sheet and matched comparison identify the installed plan. Forest reviews also show the terrain revision and forest writer when recorded in the build audit. Match these values to the [hills study](../../docs/stage-performance/forest-hills.md) before using a gallery as the control. Old galleries may show only a plan ID.

## Capture a review

Close ACR first. Select this option only when you want the temporary helper installed and a game session launched. Quick Drive starts one local Free Practice session with a Škoda Fabia RS Rally2 at clear noon, zero wetness and zero snow by default. Add `--wet` for 100% starting wetness in the same clear weather. For a road comparison, keep the stage, camera marks, lighting and angles unchanged. Choose a fresh output folder for the second pass. The tool verifies wetness in the Quick Drive preview and refuses to resume a run under the other condition. This uses ACR's renderer and can take focus. Normal session saves and logs apply. Keep the game in front and unobstructed. The tool reads the visible pixels inside the game window. Screen overlays can appear in photos. The local forest preview checks the red selection on a 16:9 service park screen, moves left to Start Session if needed and sends Enter once. If it cannot verify the selection, start manually. When a separate launcher merges menus, check Quick Drive MenuStatus after installing a new stage and use MergeMenu if needed. If the game stays there, choose Start Session. Leave the car at the grid.

```powershell
python -B $review --choose --capture --quick-drive $quickDriveExe
```

Set `$quickDriveExe` to the path of Quick Drive.exe. For repeatable batches use a listed stage ID instead of `--choose`. For example, after setting `$stage` to that ID, use the following to include extra shots around a bend.

```powershell
python -B $review $stage --step 250 --extra 480 490 500 --views wide gravel --settle 1.5 --capture --quick-drive $quickDriveExe
```

For colour and lighting comparisons, add `--lighting` and use up to 24 views in one batch, including endpoints. The tool records 18 seconds for two views, 52 seconds for ten or 113 seconds for 24. The camera and streaming source settle before automatic exposure gets 3.6 seconds at normal playback speed. A streaming interruption restarts the interval. The game returns to slow motion for capture. Use the same option when resuming. Ordinary reviews keep the seven-second recording and slow playback.

Use `--views driver ridge` to pair a 1.35 m forward view with a 4.5 m view over the same bank. Both use an 82° horizontal field of view. The inspector hides the current player's in-game HUD during the offline replay and restores the previous visibility on exit. This leaves saved HUD preferences alone. Check the first image for overlays if the game UI has changed.

## Check installed gravel and cliffs

Run this optional read-only check after installing a new Desert Gravel build. It reads the recorded plan and installed scenery without opening ACR. Use the installed ID from `--choose`.

```powershell
python -B build/StageInspection/desert_check.py $stage
```

The JSON report counts generated stone patches, including those on the lane. Builds with the verge pass also report small limestone and litter. For flat twigs and leaves the probes include the edges of a support plane 1.25 mm below the local pivot as well as real low vertices. It flags contact samples more than 4 mm above the visible surface, anchors more than 0.1 mm off the surface, missing ground and exposed edges of fitted limestone faces. It samples those perimeters every 2.5 cm in mesh space. `rock_lane_samples` includes all face vertices and rim samples. `rock_lane_contacts` must be zero against the final driving triangles, including any buried overlap. A failed check returns a nonzero exit status. The check skips manually placed stones and unused instance slots. It cannot detect a material seam or tell whether the road looks natural from the car.

The check also verifies the material and saved station of each gravel decal. For raised gravel it reports maximum height, minimum rim depth and any missing or exposed rim samples. It also checks every deposit vertex and rim midpoint against the final lane triangles. A nonzero `lane_contacts` count fails the check. These measurements use the final installed shoulder, including changes in banking.

For a fitted rock surface the `cliff_surface` check repeats the lane and perimeter tests. It rounds the texture coordinates to half precision and checks that each triangle still has area in texture space. Any collapsed triangle fails the review. This catches stretched streaks on long cuts, even if the full precision coordinates on disk look correct.

## Check the Desert Gravel preset

Run the first command on a managed Desert Gravel installation. Repeat the second on the same stage after installing a revision. Choose new output folders for each review. Add `--capture --quick-drive $launcher` to each command to start offline Free Practice and collect the photos. Without those arguments the commands only write the camera plans.

```powershell
python -B $review $stage --desert --lighting --out .local/first
python -B $review $stage --repeat .local/first/route.json --out .local/second
```

The first plan approaches a group of tyre marks, a long gravel bank, a fitted limestone face and a patch of exposed rock. It adds four directions from a high point before a descent. The base set contains ten views. On stages with fitted rock banks, it adds a driver view and an oblique view on the longest bank. A high wall behind the verge adds a second pair. The gallery labels any fallback station as a road sample. A repeat uses the original distances, views, starting wetness and lighting mode. It computes camera positions from the newly installed road. Check the result with the comparison tool, which rejects shifted positions or angles.

## Recheck a few bends

A repeat accepts up to 24 photos of the same stage and timed length. Use `--views driver cut-right` to look toward the rising bank on the right or `driver cut-left` for the left. The high camera sits 4.5 m above the road, 6 m back, and looks 39° to the side and 10° down with a 74° field of view. `valley-left` and `valley-right` turn 51° off the route, 7.5° down with a 77° field of view. The pitch of all four side cameras stays fixed on grades.

```powershell
python -B $review $stage --only 100 310 540 --views driver cut-right valley-left --lighting --out .local/banks
```

To check the full horizon, use `--views ahead right behind left`. All four views share a point 4.5 m above the road and a constant pitch. Each spans 96° so the edges overlap. The car remains stationary at the grid. People and vegetation can move between frames.

Use `--only 100 310 540` to skip the grid, finish and equally spaced views. The distances are metres from the timing start. For a short lighting review, start with two stations and two angles per station.

```powershell
python -B $review $stage --views driver gravel --only 100 310 540 --lighting --capture --quick-drive $quickDriveExe --out Before
# Repeat with --out After once the revised stage is installed.
python -B build/StageInspection/compare.py Before After comparison.html
```

Open the new HTML file beside the two original folders. Drag across a photo to reveal the other pass. The report links the original JPEGs and needs no server. Keep both folders in place.

For a crop starting 500 m into the original, review 600, 810 and 1040 m on the full stage and 100, 310 and 540 m on the crop. Add `--offset 500` to the comparison. Include two or more stations. The tool checks for matching stations, angles, field of view, lighting option, starting wetness and planned camera positions within 2 cm after one origin translation. Incomplete streaming and unpaired photos are omitted. Compare only matching weather and game settings. The check uses the planned poses, so inspect the photos for actual alignment.

## What the camera checks

The external camera stops at each station. An invisible camera actor carries one additional World Partition streaming source. The car remains at the start. Pausing the replay stalled streaming on the test build. Playback runs at normal speed through the opening fade and then continues at 0.5% speed. The helper checks for local offline playback, the source position, camera position and streaming completion, then allows extra time for texture detail. The existing grid streaming source can remain active. No global draw distance changes or stage edits are needed.

Open `index.html` to browse the saved JPEGs. Select an angle to filter the gallery. Open a photo and use arrow keys, a swipe or the slider to move through the route. Select **Original** for the full image. The gallery updates on disk after each photo. Refresh to see a partial run. The helper checks for visible hierarchical instanced components with instances overlapping a 25 m sphere. **No nearby instances** can mean an empty location or missing scenery. **Check unavailable** means the engine query failed. **Streaming incomplete** marks a view where the source still reported outstanding work after the 40 second wait plus settling. Treat that photo as inconclusive. A hit can be a prop. Inspect the actual photo for texture quality, foliage density and framing. A streaming completion signal alone cannot confirm these.

## Recovery

The helper uses only its new `ue4ss/Mods/ContourStageInspection` folder beside ACR's executable. It refuses an existing folder. After a run it requests camera restoration and a normal window close for the verified ACR session. If interrupted, close ACR normally before removing that temporary folder. Leave all other mods intact. The route and partial photos remain in the output folder. If a review stops early, rerun the same stage, views, spacing and extra marks with `--capture --resume --out <original-folder>` and the same launcher path. The tool checks the installed build, all planned camera poses and the earlier photo filenames before skipping completed shots. Keep the original files in place. If the stage or camera plan has changed, start a new review. Each session expires after one hour. Use a wider interval if a very dense review runs out of replay time.

## Verification

Run `python -B -m unittest discover -s build/StageInspection`. The optional Lua mock uses Lupa with Lua 5.4. Test against a disposable installation before live use. Compare fixed views at the start, a dense distant area and the final bend against the same lighting and known scenery. Check the camera when returning to a previously visited area. Verify that the game closes and the temporary folder is gone. Reject blank or repeated images and investigate missing instanced scenery before using pictures for approval.

## Offline replay results

On 24 December 2026 the same dry noon camera pose near the old 13.28 km mark on Pánuco Forward showed shrubs, grass and shadows on previously bare verges. The comparison uses the previous camera coordinates, which used horizontal distance. The new route plan uses three-dimensional distance. Another matched view near 7.37 km already showed foliage. The new source does not imply that every earlier image was missing scenery.

The 13.347 km test produced 55 road and 55 gravel views at 1920 by 1080 with 250 m spacing plus the flying finish. One interruption after shot 37 exercised resume. The median interval between saved photos was 1.4 seconds. The two capture spans totalled about 4.5 minutes excluding the interruption, startup and a targeted retake. The first frame after resume exceeded the old 15 second streaming window, so the current tool allows 40 seconds on slower jumps. ACR closed through its window and the temporary helper was removed. This is still-photo evidence on one local installation. Time, focus and visibility can vary with hardware and scenery.
