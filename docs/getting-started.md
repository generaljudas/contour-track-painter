# Setup and first track

**Drive a finished stage.** [Download a stage ZIP](https://generaljudas.github.io/contour-track-painter/) for El Habal, Pánuco or Switchback School. Verify the complete ZIP against [Switchback School R3](https://github.com/generaljudas/contour-track-painter/releases/tag/switchback-school-r3) or the [El Habal and Pánuco R2 checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2). Close the game and remove any previous copy of that route through its original manager. In ACR Launcher choose **Install mods**, select the unopened ZIP, choose **Install**, then **Launch**. Look under **Contour Stages** in offline Free Practice.

**Already have Contour?** Save your draft with **Ctrl+S** and back up the workspace, including builds and receipts. Use [Update available](#update-contour) to upgrade. For a manual update, close Contour, extract the complete ZIP into a new folder and open **Contour.exe** with your existing workspace.

**Make or edit a stage using the stable editor.** [Download the complete Contour 0.3.30 Windows ZIP](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.30). It includes El Habal – La Noria, Pánuco – Copala, FENCING/CONES TEST, a short practice area and experimental Free Draw. Choose **New Track → Open Free Draw** to design a road or **Import LiDAR** to load a ground survey.

[Showcase guide](beta.md) · [Create a stage from a survey](survey-review.md) · [What’s released and what’s on main](https://github.com/generaljudas/contour-track-painter/blob/main/docs/status.md)

## First run and updates

1. Extract the entire ZIP to a local folder. Open **Contour.exe** inside it.
2. Confirm the Steam Assetto Corsa Rally folder. Contour supports ACR build **26756580**. Setup rejects other builds until their game files can be verified.
3. Choose a separate, writable workspace for projects, drafts and builds. Keep it outside the app and game folders. Setup requires at least 2 GiB and 10% of the drive free. Full routes can need more space to build and install.
4. Choose **Check setup & open Contour**. If ACR already redirects its mods folder, check the destination Contour shows and confirm it. Contour remembers that destination for this game across workspace changes. With a standard Steam layout, Contour creates the mods folder when you approve your first stage install. Setup saves your choices under `%LOCALAPPDATA%\ContourTrackPainter`.

Contour needs Windows x64, .NET Framework 4.8 and **Microsoft Edge WebView2 Runtime**. If WebView2 is missing, Contour offers Microsoft's download page. Install the runtime and reopen Contour. The tester ZIP supplies the Python and Node runtimes and the build tools. Its first run on an independent clean PC still needs testing.

Use **Open setup.cmd** beside **Contour.exe** to change folders or review a redirected mods destination that has changed. If the destination is unavailable, reconnect its drive and check setup again.

### Start without a track

In builds with the welcome screen, Contour opens with **No track open**. Choose **Browse assets** to search the scenery library and rotate a preview. Close the library to return. Browsing leaves your paintings and game untouched.

**Your tracks** lists the editable roads in this workspace. In the source preview choose **Manage** to see the installation title and draft count. Click the count to see only that track’s drafts. Select personal tracks and choose **Delete selected**, or delete one row. **Deleted tracks → Restore** brings back the track and its drafts. This keeps the files on disk. Use Quick Drive for game uninstallation. Protected originals stay in the library.

The welcome screen shows your recent work. The last one you opened appears first. Select a track to open its current painting, or choose **Drafts** for a specific saved version. Choose **New Track** to see the showcase, practice and survey options.

### Editor header

The draft status appears beside the Contour logo. Open **Project** to start a new track, browse drafts, save, use **Share & Combine**, or import and export files. **Ctrl+S** saves the current draft and **Ctrl+Shift+S** opens Save As. Saving is manual.

**Camber in 3D** opens the installed road editor. Free Draw stages also offer **Edit sketch** for changing the original drawing. Both appear in the top row beside **Build & Install**.

### Update Contour

Save your draft and finish any active build or installation. When **Update available** appears beside the Contour logo, click it to download the verified Windows package and restart at the same shortcut. With unsaved edits you can choose **Save & update**, **Discard & update** or **Cancel**. The first save asks for a draft name. If the editor was already open when the update came out, reopen it to check again.

The updater replaces released files in the extracted app folder. Keep that folder writable. Keep your existing workspace to retain projects, drafts, saved camber, foliage layouts and recovery records. Updating the editor leaves installed stages in place.

[Choose your ecosystem](#choose-your-ecosystem) to apply worn Elatia gravel with Desert Gravel v2 or Hafren gravel with Welsh woodland. The install review shows the profile and build ID. A full painting build updates ordinary unbanked roads. Repainting a banked road preserves its installed surface and camber. To test different planting, use **Save As**, select the desired ecosystem and save the new version. Both drafts still target the same installation. Use **Open editable copy** on a showcase for a separate stage.

[Ground and scenery options](#ground-road-width-and-distant-scenery) · [Wizard tools](#contour-wizard) · [Correct a mirrored road by importing a new route](survey-review.md#check-the-direction-of-turns)

### Move from a preview without the update button

1. Save your current draft and close Contour. If you want a backup, copy your entire workspace to a separate location while Contour is closed. This also keeps recovery drafts, builds and installation records.
2. Extract the entire new ZIP into a new app folder. Open the new **Contour.exe**. Contour reuses your saved workspace settings. If setup opens, select your existing workspace.
3. Open your route and check **Drafts**. **Layers** reads the placements in the current painting, including previous drafts. There is no conversion step. Keep the workspace in its original location for normal use so installed stages and recovery records can still find it.
4. Point any desktop shortcut at the new executable once you've checked your drafts. Keep the previous app folder until you've verified the update.

The optional **First track guide** appears when the editor first opens. It walks through the short Gold Hill sample, painting, saving, building and reviewing an install. Use **Back** and **Next** at your own pace; **Turn off guide** dismisses it permanently across your workspaces. Your place is remembered if you close Contour. The guide recommends the separate Quick Drive launcher for getting into an installed track.

Hover over an asset choice, Paint, Erase or Dropper for a moment to see a short description. The descriptions remain available after the guide is turned off.

## Drive a finished stage

1. Open **New Track → Showcase stages**. Choose **El Habal – La Noria** for a 6.20 km gravel stage, **Pánuco – Copala** for 13.35 km or **FENCING/CONES TEST** for a 69 m test. Check for an existing ZIP or older Setup copy before installing the same stage from the editor.
2. Choose **Build & Install**. Once Contour finishes, open **Installation details** to review the files and destination. Close Assetto Corsa Rally and click **Install this draft**.
3. Reopen the game and find the stage under **Wales** in Free Practice. If you use the optional Quick Drive launcher, choose it under **Local stages**. [Showcase directions, testing and recovery](beta.md)

Choose **Open editable copy** to paint your own version of a showcase. It opens as a separate stage.

## Choose a road

| Starting point | What to do |
| --- | --- |
| Your own elevation map | Choose **New Track → LiDAR survey → Import LiDAR**. Open a supported ground survey, then find a road, draw a line or load a GPX guide. Review the fit, trim the ends and choose a direction and scale before painting. [Survey walkthrough](survey-review.md) |
| A showcase to edit | Choose one of the three stages in **New Track → Showcase stages** and click **Open editable copy**. [Showcase guide](beta.md) |
| Short painting practice | Choose **New Track → Testing Area** for about 110 m of Gold Hill Road, Colorado. The entire sample is paintable. |
| A teammate's shared draft | Choose **Share & Combine → Export or open one draft → Open a draft file…**, pick its `.contour.json` file, and click **Open this shared track** when offered. [Team workflow](collaboration.md) |
| A road you painted earlier | Open **Drafts** and choose a saved painting. This includes prepared roads that you opened and saved in an earlier build. |

An editable showcase copy, a new survey route or a new Testing Area creates a separate project. **Current draft** shows the painting you’re editing and whether it has unsaved changes. To drive a draft, build and install it first. You can then select the stage in Assetto Corsa Rally or Quick Drive.

## Move around and paint

### Workspace controls

Use **Simple** for route setup and **Advanced** for detailed painting.

Full routes open in **Simple** mode. Drag in **Plan** to pan or drag in **Driver view** to look around. Toggle **Stage assets** to check the shape of the bare road. Choose **Advanced** to see the asset library, brushes and stage settings. You can switch back to Simple without losing your view or changing the draft. A painting shortcut such as **B** opens Advanced.

| Goal | Where to go |
| --- | --- |
| Find a seldom-used button | Press **Ctrl+K** or **?**. Search **Tools & keys** for a name or shortcut. Arrow down and press Enter to navigate. Save, export and build commands take you to the existing control for review. |
| Arrange your workspace | Drag either map divider. With the divider focused, use the arrow keys, or hold Shift for one pixel at a time. Double-click a divider or press **Home** to restore both defaults. **F** expands and restores the map in Plan or Driver view. |
| Select an asset | Press **Ctrl+F** and type words in any order. Select **List** to see full names and folders. Press Down, then use the arrow keys. Enter selects an asset in the editor. |
| Keep a shortlist | Press **Shift+Enter** on a result or use the star in **Brush** or the **Favourite** button in a preview. Choose **Favourites** in the collection list. If a result is missing, check **Filters** and try **All sizes**. **Reset** clears the search, category, source folder, size and testing filters while keeping the collection. |
| Paint or edit an object | **Brush** shows the selected asset, placement controls, erase scope and map layers. In Driver view, rotation and scale sit above the inspector. Expand the view to move these controls onto the map. |
| Change the whole stage | **Stage** holds dressing, loading photo, custom autofill, road texture width and background where supported. Use **Autofill** beside **Build & Install** to change style in one step. |
| Name or update a draft | Choose **Save** in the header or press **Ctrl+S**. The first save asks for a name. Use **Ctrl+Shift+S** for a separate draft. A build still uses a frozen revision. |
| Read a missed warning | Select the message at the bottom left. This window remembers up to 24 recent messages. Closing it clears the list. |

The grid or list choice, panel widths and favourites stay in this editor profile. Sharing a painting leaves them on this computer. On a narrow screen, Wizard chat temporarily takes the library's place. Close chat or press **Ctrl+F** to return to the library.

### Plan and Driver view

Use **Plan** to paint. Scroll to zoom, hold Space and drag to pan, or pan with WASD. Adjust the **WASD speed** slider to change keyboard movement. Arrows on the road point in the forward driving direction. **Start side** and **Finish side** mark the ends of the surveyed route and the buttons jump to them; the actual ACR timing gates sit inside those ends. The **Route position** slider increases toward the finish, and **Fit whole stage** shows the whole route.

**[Driver view](driver-view.md)** opens a 3D preview on LiDAR routes. Right-drag to look, fly with WASD, descend with Q and climb with E. Choose **Place** to preview an object or **Select** to highlight one in amber. **Shift-click** adds or removes objects from the selection. Drag a selected object to move the group. Before placement, or on an existing selection, **Shift-drag** horizontally to rotate or **Ctrl-drag** vertically to resize. Use **Auto** for adaptive scenery distance. In this view **X** erases. Check final lighting, materials and driving in ACR.

The plan and driver views use the same left and right as the car in ACR. Earlier Contour previews displayed these sides mirrored. Opening an existing draft keeps its saved placement coordinates; the corrected map shows those placements on their actual sides.

On dense paintings, Plan keeps nearby map tiles in memory as you move. Zoom in to inspect individual placements. Changing the zoom, visible layers or painting can take a moment to draw the new view.

Search or filter the asset library by category. **Field kit** is a short list for getting started, **This ecosystem** shows plants and props for the selected environment, and **All installed** opens the wider ACR catalog. Click the inspector image to enlarge an asset and rotate a model. The editor uses simplified lighting. Check additional assets in game, especially materials and meshes whose collision or animation matters.

Try `Wales embankment 0103` in **All installed**. Add `mesh` or `material` to narrow the results. **Filters → Source folder** separates props and buildings, environments, foliage, crowds, vehicle parts and other folders. That setting works within the current collection. The list shows where two assets with the same name came from.

Right-click a result or focus it and press **Space** to preview without changing the brush. **Previous** and **Next** keep the same viewing angle. Left and right arrows do the same outside the rotation and view controls. The path above the image identifies the exact asset. **Use in Brush** selects it in the editor. **Escape** returns to the results. The start-screen browser is for inspection and favourites only.

Use **From above** to look into an enclosure or check a roof. Use **Top down** to see how a patch, building or road section would sit on the map. **Side view** shows the profile. Rotate the model or change the view if a flat face disappears edge-on.

**Shape** shows the mesh in grey when its colour is unavailable. **Partial** marks a mix of textured and grey parts. A material tile can sample one texture from a blend. **No swatch** and **No mesh** identify resources without a usable preview. **Preview only** means the inspector recovered a view of a model that failed a native mesh check. Use that view for reference. The build still checks which models it can use.

The first time you view an asset or a new angle, Contour renders its thumbnail from your installed game. It keeps successful previews in the workspace under `engine-state/asset-previews` for later launches. Updated game archives or a new preview renderer can require a fresh render.

The **In-game check** filter offers **All assets**, **Tested assets**, and **Untested assets**. Tested assets have had their appearance checked on a test stage; conditions such as lighting, slopes, collision and performance may still differ. Untested means the appearance has not yet been confirmed, not that the asset is broken. Selecting Tested or Untested normally switches to All installed. Favourites stays selected. Category and search filters still apply. Asset-specific notices appear in the inspector when relevant.

The **Asset size** filter hides measured **Fine details** by default. These meshes have a longest dimension of 50 cm or less at their original scale. Choose **Fine details only** to browse them, or **All sizes** to include them alongside other assets. Detail cards and the inspector show the classification; the inspector also shows approximate original size. Assets whose geometry could not be measured remain available in the normal view. Your brush scale can make any placement larger or smaller.

In 0.3.1 and later, use **1–4** above WASD to switch tools while keeping your mouse over the road. The 0.3.0 letter shortcuts still work.

| Control | How to use it |
| --- | --- |
| **Paint** (1 or B) | Select an asset and drag over measured ground beside the road. Radius, density or coverage, randomness, scale and seed adjust placement. Scale is for objects. Fences follow a drawn line and terrain materials use strokes. Brush settings carry over when you switch assets. |
| **Brush settings** | Over the canvas, use **Ctrl+wheel** for Paint or Erase radius and **Alt+wheel** for Paint density or coverage. These shortcuts adjust the available sliders between strokes. |
| **Single placement** | Set **Radius** and **Density** or **Coverage** to 1, then click for one item. Shift-click also places one item at other brush settings. |
| **Dropper** (2 or I) | Click visible scenery to select its asset and return to your previous painting or erasing tool. |
| **Erase** (3 or E in Plan, 3 or X in Driver view) | Choose **Selected asset**, **All painted items** or **All scenery** under **Erase scope**, then drag over the placements to remove. |
| **Pan** (4 or H) | Use the pan tool or hold Space and drag. |
| **Undo** and **Redo** | Use Ctrl+Z to undo and Ctrl+Shift+Z or Ctrl+Y to redo. |
| **Visibility** | turn **Stage assets** off to see the road and painted ground in Plan and Driver. Turn it back on to edit foliage, props and other scenery. |

Painting needs measured ground beside the road. The editor keeps placements clear of the driving surface and constrains painting on existing **Quick test patch** projects to the marked test area. Painted meshes are visual instances. An asset's collision and animation need separate in-game checks.

### Choose your ecosystem

**Wildshift trial (source only).** Forest Gravel and Desert Gravel start with Wildshift checked. Leave Seed empty for a fresh layout or enter the number from the previous fill to reproduce it with the same survey, manual planting, catalog and editor version. Landmark shuffles keep the planting seed. The trial changes surveyed foliage only. The distant landscape, road and hand-painted objects stay under their existing rules.

To compare, save a copy first. Open Autofill, uncheck **Wildshift trial** and regenerate the same gravel preset for the original planting rules. The editor remembers the switch locally when storage is available. Use Undo for the previous layout. Save manually to keep changes. A finished fill shows the seed and review counts. Record the seed before closing the editor. The draft stores placements, not the trial settings.

The editor compares the last 20 applied trial fills per ecosystem in local browser storage, including unsaved experiments. These are coarse sequences of left and right vegetation density. A repeated view or possible cue deserves a look in Driver view. Neither proves that a driver can predict a bend. [Trial checks](architecture.md#wildshift-trial)

Pick **Stage style** beside the stage name in Free Draw or after **Review road** on a LiDAR survey. Choose **Autofill & preview** to pair the gravel, foliage and 360° landscape. Contour opens **Driver view** for inspection. Choose **Manual setup** for the selected surface and landscape with the asset tools open. Imported sketch files still offer a choice after import.

On an existing route, click **Autofill** in the header to change styles. Confirming a new fill replaces the generated scenery. Use **Undo** to restore the previous fill or **Save** to keep your changes. Only **Build & Install** starts the build review.

### One choice for the whole landscape

| Choose | What you get |
| --- | --- |
| [Desert Gravel v2](desert-autofill.md) | Faded tyre tracks, gravel shoulders, low verge plants, scrub and limestone cuts. Planted ridges, distant treelines, mountains and the Greece sky complete the view. |
| **Forest Gravel** | Worn Hafren gravel, mossy banks, Welsh woodland, forested 360° hills and local lighting. |
| **Imperial Dunes** | Desert plants with a fade into measured dunes. The first use downloads and verifies a 390 MB survey. |

Both **Simple** and **Advanced** use the same preset chooser. Open **Autofill** in the header or **Choose Autofill preset** in the Stage panel. A preset replaces the generated rows, including edits to those rows. One **Undo** restores the previous fill, landscape and shoulder width together. Save manually when satisfied.

**Forest Gravel in source after 0.3.30.** A full build of a saved Forest Gravel draft picks up the [new hills and bank shaping](stage-performance/forest-hills.md) while preserving the saved planting. It rounds isolated sharp folds in steep soil and tapers the visual gravel where the slope rises or drops away. To try the new mix of low plants, stones and trees on the banks, save a copy first and run Forest Gravel Autofill on the copy. Reapplying Autofill replaces generated rows, including edits to them. Driver view shows the terrain and nearby stands. Check the far treelines and the Welsh hillside material in offline Free Practice. Published stages keep their existing scenery until rebuilt and installed.

**Moving an older draft to v2.** Choose **Save As** first to retain the old painting. Select **Autofill → Desert Gravel v2**, inspect Driver view, save and run **Build & Install**. Merely opening a draft leaves its plants in place. A mismatch in an older or shared painting stops the build until you apply a complete preset. A deliberate manual painting without generated rows can still be built as is.

**Already banked or approved?** Try a new import or an independent editable showcase copy. A banked scenery refresh preserves the installed surface and cannot switch the background or gravel extension. Protected layouts also restrict replacement of existing planting. **Save As** keeps the same stage and installation.

### Ground, road width and distant scenery

New imports start on gravel. **Road texture width** controls the visible extension from 0 to 12 m per side. Zero or disabled starts the blend at the road edge. The physical driving width stays fixed. On a blank Free Draw sketch the first Desert Gravel v2 fill changes the default 5.5 m extension to 1.2 m. LiDAR retains its default 5.5 m. On tight turns the gravel can meet across the inside of the hairpin. [Shoulder details](desert-autofill.md#free-draw-shoulders)

With **Desert Gravel v2**, use **Preset landscape → Skyline** in Advanced to compare eight ridge profiles in Driver view. Save the profile you prefer. This changes the view within the same preset. **Imperial Dunes** uses the measured landscape and **Forest Gravel** uses woodland. Standalone background controls remain available for short paint tests and older single-mountain projects.

## Save camber with a draft

Open a full Forward gravel draft and choose **Camber in 3D**. You can start before your first build. The road comes from the draft survey. The scenery uses Driver view with the current landscape preset and painted items. The bank highlight and shoulder blend are editing guides. Final scenery contact and tyre geometry are calculated during the build.

1. Set the ecosystem in the painting editor. Reopen Camber after switching between Desert Gravel and Forest Gravel.
2. Choose a turn on the map, adjust **Added camber**, **Section length** and **Bank width**, then choose **Add turn**. The cruise and brush controls below also work here.
3. Choose **Save draft** or press **Ctrl+S**. This saves the painting and turns together. For a new draft, edit the draft name in the top bar first. Closing without saving lets you discard the bank changes.
4. Return to the painting editor and use **Build & Install** when ready. Review the edit count before replacing an older stage. The draft profile replaces its installed banks, including when you deliberately remove every turn.

Old installed-only saves stay separate. Select **Installed stages…** in the Camber source list to work on the installed version. Complete an outstanding separate camber installation before replacing it with a draft build. Protected drives continue to use installed camber.

## Add camber to an installed road

In 0.3.30, **Build & Install** can also be available for an older banked Elatia Blend or Welsh Forest road with no new edits. Use it inside **Camber in 3D** to refresh the gravel shading without changing your turns. Check the selected road and edit count before installing. A scenery-only rebuild preserves the previously approved edges.

1. Open a Free Draw or LiDAR draft and choose **Camber in 3D** above the map. In the download this opens the installed Forward stage for that road, including its saved turns and passes. If the road is missing, use **Build & Install** on the painting with a full Forward stage and continuous dirt.
2. Click the route map or type metres from the start. Press **W** to speed up and **S** to slow down or reverse. Release to cruise. Hold **Shift** for 5× speed, even while moving. Press **Space** to stop. Shift-click **±10 m** to jump 100 m. Scroll to zoom. The installed preview shows road geometry with a schematic background. The dashed white cross-section shows the original surface.
3. As you cruise, **Added camber** and **Bank width** follow your position, including where banks overlap. Grab either slider to adjust just the stretch you travel. The other slider keeps following the road. Release to keep cruising. You can also hold the left mouse button on the road preview and drag sideways to change the angle. **Esc** cancels a gesture. **Undo** reverses the entire gesture, even when changing direction takes more than one 16° pass.
4. For a fixed-length adjustment, stop and drag a yellow handle or use **Added camber**. Right lowers the right edge as you look along the route. Set **Section length** and **Bank width**, then choose **Add turn**. Starting to cruise with a valid pending turn adds it to the unsaved list at that spot. Repeat for other turns. The angle eases in over the first third and out over the last third. The original bumps, crown and centre heights remain. The shoulders blend back into the existing ground.
5. Stop on an existing bank to select it. Where banks overlap, Contour selects the nearest centre. Choose a specific turn or pass in the list to override that selection. Adjust **Bank width** and click **Update turn** or **Update width**. The centre and recorded angles stay in place. Use **+ New turn** to add a separate adjustment at the same spot. Use **Save** or **Ctrl+S** to keep this camber draft. **Build & Install** saves pending adjustments and prepares a review. Close ACR and choose **Install this revision**. Only the selected stage's world and painting archives are replaced. Allow space for the build and a recovery copy.
6. To remove added camber, use **Camber in 3D** to remove every turn, then build and install the change. A scenery refresh can preserve the installed camber. Check the build ID, gravel profile and camber count in the review.

### Paint width while cruising

Choose **Paint width** in the road preview and set **Bank width**. Press **W** or **S** to cruise. Hold the left mouse button over the road. For example, enter a turn at 8 m, drag right to reach 14 m near the apex and drag left to narrow to 9 m at the exit. Contour remembers the width along the turn in either direction of travel. The yellow line shows the blended width while you paint. The target readout shows your slider setting. Release to keep cruising without changing more banks. Click **Paint width** again to return to angle painting.

You can also hold and drag **Bank width** while moving. Set **Width smoothing** separately for each turn or pass. The default of **40 m each way** blends the change over up to 40 m behind you and 40 m ahead. Choose a shorter distance for tight corners, a longer one for gradual changes, or **Off** for direct painting. The knob follows the segment under the camera. When banks overlap, select one from the list to set its distance. A drag stays on the segment where you started it, even as you cruise into another. **Save** remembers each distance with the road.

For a **variable width** turn or pass, drag **Width smoothing** and watch the 3D road change immediately. Release to keep the preview in your working draft. **Undo** reverses one drag. **Off** restores the painted profile, even after saving and reopening. Each distance uses the same starting widths so you can compare settings without repeatedly smoothing the road.

A constant-width segment has no width changes to soften. The knob sets the distance for your next width stroke. Older segments without a saved distance start at 40 m each way and keep their existing shape until edited.

One stroke can cross multiple turns and passes. Connected banks with the same distance share a blend. A gap or a different distance starts a separate blend. Hold your target through the apex because smoothing rounds off brief peaks. Contour records the result about every 2 m. The yellow highlight tapers into the lane at bank ends.

Painting the width again or changing the turn length establishes a new starting profile. On older segments, **Off** can recover the widths saved before your first live adjustment. Earlier smoothing already baked into those samples stays in place. **Save** keeps the result and **Build & Install** applies changed road geometry in the game.

With painting off, the slider adjusts the entire bank if its width is constant. On a variable bank it adjusts the area at the current position. For a uniform width, hold the same setting from before the bank starts until after it ends. Use Contour 0.3.17 or later to reopen and build variable widths.

Press **Esc** during a stroke to cancel it or **Undo** after releasing to reverse the entire stroke. Use **Save** to keep your changes.

**Bank width** measures the full strip across the road. Choose 6–18 m before painting or select a saved pass and choose **Update width**. A wider setting carries the slope onto the measured shoulders and verges. Each side tapers independently where the terrain narrows. Older edits show **Original** until you change their width. To fix floating scenery on a stage built with the earlier test editor, open the installed road and choose **Build & Install**. Keep the build folder with its road and scenery backups for later edits.

This tool requires a managed full Forward installation with continuous dirt, the original build records and a supported seven-column road in this workspace. Each fixed-length edit covers 40–500 m, at least 5 m inside the timing lines. Overlapping adjustments add together up to 16° in either direction. The limit applies to the added tilt. The survey may already slope in either direction. Start small and check the result in offline Free Practice.

## Start a road

Open **New Track → Free Draw** to draw inside Contour. Use **Import sketch** for an existing JSON drawing.

In the preview, choose how to start in **New Track**. Only the selected option shows its next steps.

| Choose | Next step |
|---|---|
| **Free Draw** | Choose **Open Free Draw** to draw inside Contour or **Import sketch** to turn a saved JSON file directly into a stage. |
| **LiDAR survey** | Choose **Import LiDAR** to trace a road on measured terrain. |
| **Showcase stages** | Pick a stage and choose **Build & Install** to review a build, or **Open editable copy** to work on a separate draft. |
| **Practice Area** | Choose **Open Testing Area** for a short painting exercise on Gold Hill Road. |

In Free Draw, click to place points or drag to draw. Try **Example** to explore a hairpin. Choose **Bank in 3D** to tilt the sketch. You can save an unfinished drawing. Draw at least 80 m and enter a stage name. choose **Stage style** and **Autofill & preview**. Then **Save** a named draft.

**Save sketch** (Ctrl+S) keeps the drawing in this workspace. Ctrl+Shift+S saves another named sketch. Reopen one through **New Track → Free Draw → Saved sketches → Resume sketch**. **Export JSON** requests a file in the workspace’s `exports` folder. Export leaves unsaved edits marked. To repair a sketch file before importing, use **Open…** inside Free Draw.

| Action | Shortcut |
|---|---|
| Pan the drawing or painting map | Space + drag or middle drag. Shift + drag also works in Free Draw. |
| Zoom or fit the route | Wheel at the pointer or Ctrl+0 to fit |
| Undo or redo in place | Ctrl+Z, then Ctrl+Shift+Z or Ctrl+Y |
| Toggle Pen in Free Draw (source preview) | P |
| Insert a point in Free Draw (source preview) | 2, then click on the road |
| Cancel the current drawing gesture | Esc |
| Remove a road point | Click the point and press Delete, or right-click it |
| Adjust brush or eraser radius in Plan | [ and ] |

In the 3D road preview, Space stops travel. Driver object rotation still uses the bracket keys.

## Edit a Free Draw road

### Practice a bend with Pen

The following exercise needs a Pen-enabled build from main. The Windows v0.3.30 ZIP predates Pen, Add point and the repair banner. Older editors ignore saved handles and can change the road shape. In **New Track → Free Draw → Open Free Draw**, expand **Free Draw tutorial** below the road measurements to follow along in the editor.

1. Start on an empty map. Choose **Pen** or press **P**. Click near the left edge to place the start.
2. Place the next point higher up, near the middle. Hold the mouse down and drag to the right before releasing. Click lower down on the right for the finish. The road should arc over the middle point.
3. Click the middle point. Drag a blue handle to adjust the curve. Drag the point itself to move the bend. **Alt-drag a handle** to change just one side. **Alt-drag the point** to draw a linked pair again.
4. Start dragging a handle, then hold **Shift** to snap to 45° increments. Holding Shift before you start the drag pans the map. **Ctrl-click the point** to restore automatic smoothing. **Esc** cancels an active drag or exits Pen.
5. Choose **Add point** or press **2** and click the road between two dots. The line stays put until you move the new point or change its handles. Press **P** and select it to adjust the handles. For a fixed hairpin, drag the gold point to change the radius.
6. Press **Ctrl+S** to save the sketch. Use **Ctrl+Shift+S** for a separate sketch. After **Autofill & preview**, save the painting draft separately.

The plan graph now edits elevation only. The road measurements still show bank and width values. Use **Sketch tilt** or **Bank in 3D** for sketch camber. For a supported painting draft, [Camber in 3D](#add-camber-to-an-installed-road) also provides width controls.

### Clear a blocked sketch

**Stage creation blocked** means the road needs an edit before you can build or install it. Choose **Show on map** to find a tight inside edge or overlap. Spread the nearby points or ease the bend. For a tight edge, select **Fix tight edges with Wizard** or ask “Fix all tight inside edges”. The Wizard checks the whole sketch, including the road behind the arrow. It tries small point moves without narrowing the lane. Compare gold with blue and check for remaining warnings. **Apply** keeps the repairs as one undoable edit. Save manually. Overlaps need a separate edit. The banner updates as you edit. You can still save a sketch. A road also needs at least 80 m.


Save your painting. Choose **Edit sketch** above the map to reopen the original Free Draw points and elevation profile. Drag a point, click beyond the finish to extend the route, or choose **Edit elevation · 2D + 3D**. In the source preview, use the Wizard for width and **Sketch tilt** for camber. In 0.3.30, use **Width** and **Sketch tilt** to shape the base road for a new stage. **Return to original** takes you back to the original painting. If you have edits, choose whether to continue to painting, keep editing or leave.

To change the installed road instead, choose **Camber in 3D** beside **Return to original**. This opens the same angle, bank width and smoothing controls as the map button. Close camber to resume your sketch. Changes to the sketch stay separate from the installed road.

In the source preview, **Installation** offers **Update** when you edit a personal Free Draw stage installed from this workspace. This creates a new editable road revision. Building it targets the same game entry. Choose **Install as a separate stage** to keep both in the game. The install review names the destination. Protected originals, changed ownership and incompatible camber cannot be replaced through this shortcut. Keep using the updated editor with linked revisions. Older editors do not recognize local installation links.

Name your version and choose **Open revision** or **Open stage** to keep scenery. Contour checks the drawing before opening a separate road. **Keep compatible scenery** transfers the saved painting’s placements where they still have ground and clear the revised lane. Review the number skipped and check the new section before saving. Uncheck it to choose a new stage style and fill the revised road. Installed camber edits and pace notes stay with the old route. If the source painting changes after you save a sketch, reopen the latest painting or clear the transfer option.

**Editing an original** · Choose **Edit** in Drafts or open a maintained stage on Home. Contour creates a separate route and starting draft. Reopen your own draft to continue working on that copy. In an author workspace, **Drafts → Maintain original** opens the working draft used to update an existing installation. Save manually and review the installation separately. Changing a protected route in Free Draw creates a separate stage. Publication uses the existing release process.

## Contour Wizard

**Find a road in a survey** · Open a large survey to [browse possible roads](survey-review.md#explore-a-large-survey). Search the visible area or mark a start and finish. On a smaller map, [draw or find a line](survey-review.md#draw-or-find-a-line) with a few clicks or a loose stroke. Check the gold preview before choosing it.

**Get help with files** · In **New Track → LiDAR survey**, choose **Ask about files** before importing, or open a ground file and use **Contour Wizard**. Try “Why is the map blank?”, “Show me where my GPX hits a gap” and “Check my current line”. Review any conversion or guide change first. The survey chat stays local. For supported file formats, see [survey file help](survey-review.md#get-help-with-gpx-and-terrain).

**Describe the drive in Free Draw**

Try “Draw a 3 km stage with a gentle opening, a nervous middle and room to breathe at the finish. No hairpins.” Three named parts use approximate thirds. After applying, try “Make the middle a little more nervous”, then “Give me a breather at the finish”. “Back to the middle, dial that back a bit” eases the earlier change. The percentage in the preview measures the change in root mean square curvature. Higher values mean sharper bending overall. These edits can slightly change the total length.

After applying an individual turn adjustment, say “Keep that corner” to hold its line during local section edits. “Unlock that corner” releases it. This protects one bend during these edits. Manual changes, other tools and custom planner edits can still move it. Check the preview before applying.

**Remember this road across restarts**

Say “Remember that I’m practicing in a low-powered car” to save a preference. Saving a new preference keeps your earlier notes. Try “Turn 4 needs hard braking, neutral camber and a clear view of the bridge.” Then say “Just a lift there instead.” The Wizard updates the braking preference while keeping the camber and sightline. Use the turn number again after changing drafts or starting a new chat. If two preferences could match, specify the entry or exit, or choose the note directly. Ask “Show my brief” and use “Replace note 3 with …” to change a specific note. Replacements appear at the end. Saving a preference leaves the road unchanged. To see how a driving request translates to geometry, ask for a preview on that turn. Check the measured radius, width, camber or height and choose **Apply** to keep it. A measured change cannot establish how a car will feel.

For a geometry preview, try “Tighten Turn 4 by 8%”, then “Make that 10% instead”. Numbered bends count from the start of the current road. “The next right” counts from your position. Adding or removing bends can change the numbering. When you return to a draft, look for a reminder in the Wizard. Ask “Where did we leave off?” to see the saved brief. On an unnamed drawing, save the sketch first to keep its brief. On a saved sketch, stage or named painting draft, an explicit note saves immediately. Apply and save road edits normally to keep those changes in the sketch brief. When editing a stage copy, save a sketch or create the new stage to keep its new geometry.

Say “Show my brief” to review the current road locally. “New chat” resets the conversation and keeps the brief. “Forget this road” clears the active brief without changing the road. Copies made earlier keep their own notes.

Save As and new stages start with a copy of the current brief. After that, each saved sketch, stage and painting draft has its own workspace file in `wizard-memory`. Open the specific draft to return to its notes. No full chat, images, pending proposals or executable actions are stored. Online requests share the relevant brief and recent chat with the planner.

Start on a blank sketch and try “Draw a 4 km stage, fast at first then technical, climb then descent, no hairpins.” The change of pace and the crest are near halfway. Try “Make it 7 m wide” to keep that preview’s line. “Looks good” brings back the same preview. Use **Apply** to edit the sketch or **Shuffle** for another layout.

After applying, try “Tighten the second right a little”. Turns count forward from your position. Compare the measured radii, including nearby bends, and try “Make that 10% instead” before applying. “A little” aims for 8%. Other unspecified changes to a selected bend aim for 15%. A smaller radius is tighter. You can ask for the next two or three bends together. If a fit would change nearby bends too much, try one turn or edit the points manually. Fixed semicircles need manual editing.

**Design a section in Free Draw**

Pause on the road, open Wizard and describe what should change and what should stay fixed. Try these requests on a sketch.

- “Find the tightest bends ahead and tell me where they are.”
- “Add a shallow left-right chicane to this straight. Keep both ends fixed.”
- “Move the hill 20 metres down the road between 300 and 700 m.”
- “Narrow the lane slightly on the straights and widen it near the apexes over the next 500 m.”

The updated Wizard host can invent formulas using sampled road measurements. The editor tests up to six variations locally. Expand **Compare trials** to see the scores and rejected attempts. Lower scores win for that request. Gold shows the original and blue shows the proposed road. Height, width and camber changes include separate charts. Refine the proposal in chat, choose **Discard**, or **Apply** once and use **Undo** if needed. Save manually.

Custom requests share sampled measurements including distances, curvature, heights, grades, width and camber with the Wizard host and OpenAI. The editor keeps plan coordinates on the device. The example “Try two gentle rollers over the next 200 m” runs locally, including offline.

A section needs at least 20 m. Moving the driving line needs a two-point straight or five or more sketch points within the range. Choose a range that avoids fixed semicircles. Edits ease in and out. Profile interpolation and changes in total length can shift profile values at other stations. A valid preview checks sketch geometry. Review the joins and drive the result before judging the handling.

In the source preview, ask “Widen the next turn” to preview a bend and advance the arrow on Apply. “Widen all remaining turns” stretches the road from the next point through the finish, including the straights. This moves the finish. The default target is 40% larger. The preview reports a smaller fit if needed. Width values stay the same. Profile positions and grade can change with length.

In Free Draw, position the viewer before a series of turns and ask “Open the next 4 bends by 30%”. Compare the original line in gold with the proposed line in blue. Try “Make it 1.2 instead” before applying. **Apply** makes one undoable edit. Save manually to keep it.

The multiplier targets bend radius. Fixed joins limit the change, so spacing and radii may differ from an exact enlargement. The edit starts at the next available control span and stops before a fixed hairpin or the finish. Width, banking and hill profiles keep their relative positions along the road. Their positions in metres can shift as the road length changes. **Replace whole sketch** is a separate action for a new stage.

From a painting, say “Open Free Draw” to start a blank sketch. On a saved Free Draw painting, “Open Edit sketch” reopens the drawing and “Open Bank in 3D” opens its tilt controls. “Open Camber in 3D” opens the installed road editor for a Free Draw or LiDAR draft. Open **Contour Wizard** inside either editor to change the road. Type your request or expand **Examples**. Review the proposed numbers, then choose **Apply** or **Discard**. Use the editor’s **Undo** to reverse a change. If you move or switch roads, ask again at the new position.

**Repair a tight turn** · Contour automatically smooths steep banks when you reopen an older Free Draw painting. It keeps the lane and placement coordinates. To also review a change to verge width, try “Fix the kinks” or “Smooth out the ridges”. The Wizard checks both verges, compares the driving lane and estimates how many placements will still fit. Choose **Create smoothed copy** to keep the original and open a separate project. Review the banks and scenery in Driver before saving further edits. New Free Draw stages already taper the inside verge, carry gravel around the apex and spread the height difference between nearby turns. Close roads at different elevations can still require steep banks.

**Edit this road** · Try “Bank the turns and raise it 2 m over 100 m”. Choose **Preview road edits** to open the sketch at your route position. The Wizard can combine up to six compatible changes in one proposal. Ask a follow-up before you apply, or use **Undo** to reverse the group. Banking follows the bends. Raising or lowering the road adds a local crest or dip. Creating a new project from the sketch remains a separate step.

**Draw a complete stage** · In Free Draw, try “Surprise me with a wild stage” or “Draw a fast 3 km downhill stage.” Pick a length from 0.5 to 10 km. The Wizard draws linked bends, sets the banking and shapes the elevation. Choose **Shuffle** for another layout. You can also ask for a flowing route, flatter terrain, an uphill run or a road width from 3 to 12 m. Review the proposed dimensions before accepting. A whole stage replaces the sketch and its profiles in one undoable step.

**Drive it blind** · Check **Start in 3D with the map hidden** before you apply. Surprise requests check it for you. Hold **W** to move in the 3D editor and use **Space** to stop. Choose **Map** to see the route. To keep editing, return to **Plan**. Name the road and choose **Continue to painting** when ready. You still need to build and install to drive it in ACR.

| Inside | Try asking | What changes |
|---|---|---|
| Free Draw | “Add a 200 m straight” then “Add a 24 m right hairpin” | Appends a straight and a semicircle with a 24 m radius, one change at a time. |
| Free Draw | “Make the road 6 m wide” or “Set grade to -5%” | Replaces the whole width or elevation profile. |
| Bank in 3D in a sketch | “Bank right 4 degrees over 80 m” | Tilts the sketch around your position, easing into the surrounding road. |
| Camber in 3D | “Bank left 3 degrees” or “Set bank width to 10 m” | Changes the selected turn. With no selection, an angle adds a turn at your position. An angle cannot replace a recorded pass. Setting a fixed width replaces the selected width profile. |
| Camber in 3D | “Smooth width by 40 m” | Smooths the selected painted width profile using samples up to 40 m each way. |
| [Choose a road](survey-review.md) | “Check my GPX” | Explains the import and offers sections to preview on the map. |

The quick examples and GPX checks run locally. If the host is unavailable, Free Draw can still interpret common whole-stage requests. Other requests use a Wizard host with road editing support. They send your message, recent chat and a summary of the current editor settings or GPX issues to the host and OpenAI. The editor attaches no GPX files, paths or coordinates. Leave private details out of your messages. Close the panel or type “new chat” to clear the conversation. You still choose when to create a stage, save, build or install.

Open a painting and choose **Contour Wizard** in the footer. Write what you want to change. Press **Enter** to send or **Shift+Enter** for a new line. Closing the conversation leaves the tool, map and controls available. Say “new chat” to clear the conversation.

### Change the editor

Try “Add a halfway button”, “Move eraser before paint”, “Make thumbnails larger” or “Give me jump buttons every 50 m and show elevation”. Look beside the route slider, in the toolbar or in the asset library. Say “undo” to go back a step, “discard” to restore the saved layout or “keep it” to use these settings after a restart.

On a Free Draw stage, try “Edit sketch is on one side and the way back is on the other. Can you put them together?” Try both buttons without moving your mouse. Follow up with “Put them at the bottom right instead” or “Undo”. Say “Keep it” to remember the change on this device. This changes your editor layout. The road and scenery stay as they were. Survey roads have no Free Draw sketch to reopen.

“Where do I save?” points to the control. “Add a workflow bar” puts shortcuts in the editor. Try “Move Save before Paint”, “Move it to the bottom” and “Keep it”.

### Personal tools

1. In **Plan**, open an editable painting, show painted objects and choose a tree from the asset library. Ask “Place trees every 15 m on both sides”. **Roadside Rows** uses the selected asset, starting at the route slider. Check the asset name and green marks on the map.
2. Say “Set spacing to 20 m” or change it in the inspector and choose **Preview rows**. Moving the slider or changing the painting cancels an outdated preview.
3. Say “apply” or choose **Apply** in the inspector to change the painting. **Discard** clears the preview. Each application is one undo step. **Save the draft manually** to keep painting changes.
4. Say “keep it” to save the tool on this device. Reopen it from the map toolbar on another road, even with chat closed. Say “remember these settings” to store supported numeric values or “assign Alt+3” to give the open saved tool a shortcut. Tools never run automatically on startup.
5. Try “Find the sharpest bends”, “Show slope changes”, “Open Hillside Groves” or “Open Nearby Cleanup” offline. The last option marks matching recent scenery for removal. Check the red crosses before applying.

Ask for something new, such as “Find the longest straight sections and let me jump to each midpoint”. Online chat can ask a follow-up question or suggest a tool. Expand **Tool details** to read the brief. Choose **Build tool** or **Cancel**. You can also reply “yes” or “no”. A working tool appears on the map toolbar with controls or charts in the inspector. Ask for a refinement, try it and say “keep it” if you want to replace the earlier version. Close the active tool before requesting an unrelated one.

Say “list my tools” to see saved tools. Use a name in requests like “disable Roadside Rows”, “enable Roadside Rows” and “repair Roadside Rows”. With a saved tool open, try “revert this tool”, “remove this tool” or “export this tool”. To try a file from another creator say “import a tool”. Only open files from people you trust. Check the result in Contour before applying changes.

### Screenshots and experiments (next editor and matching host)

Use **Attach**, paste a screenshot, or choose **Share view** for a snapshot of Plan or Driver. Check the thumbnails and click one to remove it. Send up to two pictures together to compare results. The Wizard sees only the images you send. It cannot watch your screen or see ACR. Choose **New chat** to clear the conversation and pictures.

Ask “Which part of Autofill decides how far plants are from the road?” The Wizard can look up the public documentation and source, explain what it found and suggest a test. Ask for a code example if you work on your own copy of Contour. Always compare the referenced source revision with your checkout.

### Compare changes without programming

1. Open an editable painting and centre Plan or Driver on the area you want to test. Open **Contour Wizard → Experiments**, choose a change and click **Try**. These controls work offline. You can also type “Soften Autofill rows”, “Thin Autofill” or “Try 3 metres of extra gravel on each side”.
2. Compare **Before** and **After**. Adjust the slider or type “stronger” or “less”. For plants, change the radius around the starting view or use **Shuffle** to try another pattern. Each test starts from the same painting.
3. **Revert** drops the preview. Closing chat also drops it. Choose **After → Apply** to make one unsaved edit. The preview alone stays out of saves and builds.
4. To go back, click **Revert last Wizard edit** or type “revert” while it’s still your latest edit. You can also use the editor’s Undo button. **Save As** keeps a separate draft.

Softening moves nearby generated desert plants by up to the selected distance. Thinning removes roughly the selected percentage. Both fade near the boundary and leave hand-painted scenery alone. Check the result for overlaps. Regenerating Autofill replaces the generated plants, including your changes.

Extra gravel affects the visual verge along the entire route. The driving texture stays the same. Driver view is an approximation. Compare finished materials in ACR after a reviewed build and installation.

### Limits and privacy

Tools can use up to 500 road samples, the current route position and the last 500 painted objects. They can mark the map, navigate, plot results and preview up to 128 changes to the selected scenery asset. Review the spacing and terrain. A preview cannot check every possible overlap. The Wizard can change supported controls. New engine features, arbitrary rewrites of the editor, paved driving surfaces, cooking and installation require other work. A conversation cannot perform those changes.

When connected to the updated sponsor, the Wizard sends free-form requests to the host and OpenAI, including requests to rearrange controls. It uses a local identifier. It includes recent conversation, the first request, editor mode, control settings, available tool controls and brief action results so you can refer back to earlier changes. Clear this conversation with “new chat”. Direct commands like undo and keep work locally. Without a sponsor, you can still use saved tools, built-in examples and simple layout requests. Building a revision or requesting repair also sends the previous tool. Road samples and painting files stay on your device. Images you send may show your work or other private information. They go to the host and OpenAI with that message. Later messages can include the discussion of a picture. Reattach the image to have the Wizard inspect it again.

The updated service has no personal daily cap on chat or tool generation. Shared funding, short-term rate limits and service availability can still affect online requests.

## Stage dressing

On imported routes with standard timing, Contour automatically marks the timed start and flying finish. Check the approach to both in **Driver view** with **Show dressing** on. Look for an arch or a pair of roadside boards where the arch cannot fit. These markers stay in the build even with spectators turned off. A rebuild picks up marker changes on older drafts.

Rebuild a saved stage to pick up the new start guide and crowd placements. Contour keeps spectators away from steep drops and the outside of sharp bends after straights. Runners need a nearly level escape route. Some banks will have fewer people. Check the result with **Show dressing** and drive the stage offline to verify the animations and contact penalties.

On a new full LiDAR route with standard timing, leave **Stage dressing** on **Automatic**. Contour fits spectators and sound to the roadside and adds reactions, rally tape, extra marshals and distance signs where they fit.

1. In the Inspector, turn on **Show dressing**. You can keep painting while Contour checks the layout. The preview includes unsaved edits and leaves the draft and installation alone.
2. Zoom in on **Plan** or switch to **Driver view**. Blue marks spectators, purple marks reactions, orange marks marshals, yellow marks signs and red lines show tape. Tape can separate crowds from the road and mark exposed verges and bends. The preview shows positions. Check clothing, motion and sound in the game.
3. **Installed layout** means the last build can supply the positions for this preview. **Planned layout** shows a fresh calculation. Click **Refresh** when the layout is marked as earlier. Changing density or options turns the preview off until you request it again.
4. Save your draft, then use **Build & Install**. Check the counts, skipped sites and any scenery reuse in the review. The build checks the saved painting and installed files again.

When you next build a normal route painted in an older version, Contour may rebuild all its scenery once to [correct the boxes used to group visible objects](stage-performance/hism/writer-check.md). Your placements stay in place. Opening a draft leaves your installed stage alone. Version 0.3.30 keeps the earlier writer.

The first build of an independent copy prepares its own road and scenery. On later builds of that same installation, small additions and moves can reuse unchanged scenery, dressing and replay cameras. A tree across the tape or in a replay sightline can trigger a fresh plan for the whole stage. A change to terrain paint, dressing settings or an existing building can also require a full repaint. Even a small update still writes and verifies a complete replacement archive for rollback.

- **Existing drafts** open with dressing **Off** if they predate this feature. Choose **Automatic** once and save to include it on future builds. Painted spectator meshes stay in the painting.
- Use **Sparse** for quieter roads or **Dense** for the spacing from [Crowd and Dirt Lab](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab). Density sets how often Contour looks for a site. A steep bank, a tree or a replay camera can leave a gap.
- On an editable showcase, keep **Dense**, tape and extra officials enabled to retain the original layout where possible. When a tree or prop overlaps a spectator, Contour tries to move that person along the same bank. Blocking a ribbon, escape path, sign or marshal, or leaving too little room for people, can generate a new layout. Check the counts before installing. Rebuild an affected draft with the updated editor to recover missing tape and reactions.
- Under **Options**, you can turn off **Rally tape** or **Extra marshals and distance signs** independently. **Off** disables the entire addition. The standard start and finish still work.
- **Stage dressing** works independently of your foliage and background choices.

The control is hidden for short test windows and custom timing. The original Crowd and Dirt Lab showcase has its own archived layout. Start a new route to try this builder alongside it.

Under **Loading photo**, click **Choose photo…** and select a PNG, JPEG or WebP. The file picker opens in Documents. Preview the picture, save the draft and use **Build & Install**. Contour keeps a copy with the draft. [Loading photo and removal instructions](loading-screens.md)

## Autofill

On a full LiDAR or Free Draw route, choose **Autofill** and a complete preset. Desert Gravel v2 fits vegetation to the grade, keeping tall plants clear of the running edge. Longer tracks and wider surveys can take more time to generate and build.

New fills mix plants across bends and use irregular patches on both banks and around the route ends. If Contour suggests an area to review, check it from above and from the car. A concentration on a narrow hillside can be natural. To compare an existing draft, use **Save As** first. Applying a fill replaces generated rows, including any edits to those rows, and preserves separate hand-placed objects.

Review the result in **Plan** or **Driver** view. **Undo** restores the previous foliage. Save the draft and use **Build & Install** when you're ready to drive. If you run the button again, Contour asks before replacing the earlier generated placements and keeps your hand-painted additions. To try it on an already dense route, start from a fresh copy of the starter or open a matching empty shared track.

### Landmarks

To break up the drive with an open field, a small yard or a line of solar panels, open **Autofill** in Advanced mode on a full route.

1. Under **Landmarks**, choose **Occasional landmarks**, **Varied landmarks** or **Fields and glades only**. The default is **Off**. Expand **Choose features** to narrow the mix. A farm or solar row needs Desert Gravel. A cabin or timber landing needs forest. Both can have hay fields and houses. Turn on **Power lines (preview)** for connected poles. [See how to inspect and edit a line](landmarks.md#follow-a-power-line).
2. Pick the preset. Look through the proposed sites by distance and side. A large building needs a broad, gentle shelf. On steep or narrow ground you may see only small clearings, or no sites at all.
3. Select a favourite and tick **Keep this site when shuffling**. Repeat for any others. **Try another layout** keeps those sites and reuses the original vegetation. Cancel leaves the painting untouched.
4. Choose a site and click **Apply and visit**. Use the arrows on the map to move between sites. **Driver view** turns the camera towards the group. **Visit landmarks** also works after reopening your draft. **Select group** lets you adjust or remove the pieces together.
5. **Save** to keep the result. Use **Save As** for a separate version. One **Undo** reverses the fill. Removing a group later leaves its clearing in place. Run Autofill again to regrow it.

Pins last for the current review. The saved painting holds the actual placements. A seed alone cannot reproduce a mix of pinned layouts or later edits. Replacing a fill replaces generated groups along with generated plants. Separate hand-placed items stay in your painting. Inspect slopes, doorways, colours, sight lines and collisions in ACR before deciding a route is ready. [How Contour chooses sites](landmarks.md)

## Track painted assets with Layers

Open **Layers** beside **Asset Library** to see each asset used in the current painting and its placement count. Select a row to load that asset into the brush and highlight its painted placements in blue in **Plan** view. Switch back to **Asset Library** to clear the highlight. While Layers is open, **Erase** affects only painted placements of the selected asset. **Remove all placements** clears that asset from the painting in one step. Use **Undo** or Ctrl+Z to restore it.

Before building a texture test, use **Copy asset list** to capture the current painting's asset names, placement counts and exact asset paths. Paste the list into your test notes or a spreadsheet.

## Save and manage drafts

- **Save** or Ctrl+S updates the **Current draft** shown above the route. The button reads **Saving…** while the update is in progress. Your first save asks for a name. Save before closing or switching if you want to keep your edits.
- **Save As.** or Ctrl+Shift+S creates a named copy of the painting on screen and makes it current. Use it before trying a new variation you want to keep separately.
- **Drafts** lists painting summaries across editable routes. Showcases appear with their installation status when available. Choose **Edit** to create a separate stage. **Open draft** loads and checks the full painting. **Rename** changes its label, and **Overwrite** replaces a draft on the current route with the painting on screen.
- **Search drafts** matches words in the draft name and route name. Choose **Current route** to narrow the list. **Ctrl+F** returns to search, and **Down Arrow** moves to the first result. Choose **Show more drafts** to continue through a long list.
- **Delete** moves the saved file to **Deleted drafts** without changing your current painting or installed stage. You can delete and restore an older draft even if its background settings prevent it from opening.
- Expand **Deleted drafts for current route** to load recovery copies. These include the painting saved before you opened another draft, earlier versions of updated drafts and drafts moved with **Delete**. Click **Restore** to return a draft to the saved list, then open it there. Use **Delete permanently** only to discard a recovery copy you no longer need. This cannot be undone.

Use **Share & Combine** to share your route and painting. Blending is additive. Choose a target to keep its existing placements and track settings, then add missing placements from the source in one action. The review counts different versions and keeps the target's version automatically. Make final removals after blending and save the result. The **Project** menu's **Export painting file** and **Import painting file** work with painting data for a route already available on the machine. **Export builder scene** saves a scene description for the build tools. [Team files and blending](collaboration.md)

## Build, install and drive

**Using ACR Daily.** Leave Daily installed. Contour builds its own list below the combined list. If you see **Install & refresh ACR Daily**, keep the game closed while Daily refreshes its lists. Contour checks for the stage afterwards. You can then choose your track under **Local stages** in Quick Drive. Refreshing the local game list does not publish your stage or enter it in a Daily event.

If a refresh warning appears, your stage files are already installed. Open Daily to update its list. An older ACR Launcher list with higher priority can still hide the new entry. Give Daily priority or refresh that list before driving. You do not need to rebuild the road.

An unsupported or custom Daily installation may need a manual refresh. If a list changes while you review a plan, build again against the latest files. Keep the other app’s files intact.

Contour generates pace notes and places replay cameras beside the surveyed road. Cameras hold longer views on open sections and switch sooner on tight bends or where the view is blocked. The car’s speed determines how long each view lasts. To pick up new camera placement on an existing stage, rebuild the saved draft and install that new build. The first update from an older editor can take a full build.

A full build with automatic cameras also checks the view through the painted meshes. It can shift a tripod or a cut to keep the car in view. It leaves your trees, buildings and spectators in place. The build log gives counts for the timed section. A single leaf can affect a sample. Use the [camera review distances](stage-performance/camera-coverage.md#review-a-shot) to decide where to look in a replay.

After a local Free Practice run, start a fresh automatic replay. Check the start, bends, crests and finish. If a view loses the car, note the stage, direction and replay time. The build checks sampled views against the terrain and estimates clearance around scenery. Camera switching, tracking and focus still need an in-game check.

On LiDAR stages, Build automatically fits supported roadside grass and pebble patches to the ground. Tall grass stays upright and is lowered to close gaps beneath the roots. Steep slopes can bury more of an upright patch. The fit is saved in the built stage and uses the existing scenery meshes while you drive.

1. Open **Build & Install** and click **Build current draft**. If you have edits, **Save & build current draft** updates that draft first. **Name draft & build** asks you to name a new draft. Contour builds from a saved snapshot, so you can continue painting while it runs. You can also build a road before adding scenery.
2. Check the **Built draft** name and summary. An earlier built draft can differ from the painting now on screen. Build again if you want the newer edits. Expand **Installation details** to review the destination, files and sizes. **Open built files** opens the output folder for that build.
3. Close ACR and click **Install this draft**. For another painting of the same route, build the desired draft and choose **Update installed stage** when shown. Check the build ID, gravel profile and camber count before replacing an installed version. If installed content has changed since review, build again and review the new plan.
4. In offline Free Practice, choose the stage under **Wales**. Check the full road, start and finish, reset, collision, scenery, lighting and performance. The optional **ACR Quick Drive** launcher lists recognized stages under **Local stages**. Reopen it after installation to refresh the catalog. [Quick Drive setup](https://github.com/generaljudas/acr-quick-drive/blob/main/docs/getting-started.md)

For editor-managed stages, [Stage Manager setup and removal](beta.md#upgrade-remove-or-recover) explains the optional Quick Drive integration. Keep ACR closed during changes. Recovering an interrupted removal and rolling back an editor update are separate operations.

### How much build history does Contour keep?

Before updating an installed stage, save the painting as a named draft. To return to it, reopen the draft, rebuild and review the installation plan.

**Contour 0.3.30** keeps temporary rollback files through installation. After a successful LiDAR or Free Draw update, automatic cleanup keeps the active build and removes verified older builds of that stage. It preserves required protected plans, local drafts, surveys, current camber inputs, pending builds, other stages and Stage Manager recovery copies. It skips files it cannot verify. A cleanup warning does not mean the installation failed. Avoid reinstalling just to retry cleanup.

Once cleanup removes earlier packages, the old plan cannot roll back that update. Keep a separate workspace backup if you need the exact old build.

### Recover a published stage

For Switchback School R3, use the [stage download page](https://generaljudas.github.io/contour-track-painter/). In Contour 0.3.30, choose **Project → Recover published stage**. Pick a Christmas Rally R2 Forward stage and click **Download ZIP**. Contour downloads from [GitHub Releases](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2) and verifies the complete ZIP against the published SHA-256 digest. The ZIP goes into Downloads. An existing matching ZIP is reused. A different file with the same name stays untouched. **All GitHub releases** opens the other releases.

A download leaves your game and drafts unchanged. Follow that release’s instructions with ACR closed. Remove any previous copy with its original manager before installing. Keep the local workspace for editable projects and unpublished changes. The downloaded ZIP contains the published playable stage only.

## Troubleshooting

- **Unsupported game build.** Check the Steam ACR build against the supported build above. Run **Open setup.cmd** if you selected the wrong installation.
- **Contour won't open.** Extract the complete ZIP again and start **Contour.exe** from the extracted folder. If setup asks for WebView2, install it from the link Contour provides.
- **I don’t see Import LiDAR.** Choose **New Track → LiDAR survey → Import LiDAR**. Check the editor version if the option is missing. [Update Contour](#update-contour) · [Survey walkthrough](survey-review.md)
- **Contour opens my survey but can’t build a road.** Check for missing ground on either side, a guide that leaves the survey, or a point cloud with no usable ground classification. [Supported inputs](survey-review.md#what-opens)
- **Build or installation stops.** Keep the error message, the workspace's `native-errors.log` if present, the build report and the reviewed plan. Check available space and whether ACR is closed. Directory-linked game mods require ownership and location checks. Use the managed recovery tools for Contour builds and the original installer for other mods.
- **A stage is missing in Quick Drive.** Confirm the build says **Installed** in Contour, then reopen Quick Drive with the same supported game installation. Its picker uses verified installed catalog entries. Contour's **Drafts** list includes paintings that have not been installed.
- **Where did my painting go after an app update?** Check the workspace in setup, select the route, then open the named draft. Use **Deleted drafts** for overwritten or deleted versions. Portable sharing files are independent of the workspace and can be reopened through **Share & Combine**.
