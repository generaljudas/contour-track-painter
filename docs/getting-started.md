# Setup and first track

Use the complete Contour Windows tester ZIP. Preview 20 includes five prepared starter tracks and an optional first-track guide. A GitHub source ZIP contains the code for building the app.

## First run and updates

1. Extract the entire ZIP to a local folder. Open **Contour.exe** inside it.
2. Confirm the Steam Assetto Corsa Rally folder. Contour supports ACR build **26756580**. Setup rejects other builds until their game files can be verified.
3. Choose a separate, writable workspace for projects, drafts and builds. Keep it outside the app and game folders. Setup requires at least 2 GiB and 10% of the drive free. Full routes can need more space to build and install.
4. Choose **Check setup & open Contour**. Setup checks your selections and saves them under `%LOCALAPPDATA%\ContourTrackPainter`. Game file changes require a separate, reviewed installation from **Build & Install**.

Contour needs Windows x64, .NET Framework 4.8 and **Microsoft Edge WebView2 Runtime**. If WebView2 is missing, Contour offers Microsoft's download page. Install the runtime and reopen Contour. The tester ZIP supplies the Python and Node runtimes and the build tools. Its first run on an independent clean PC still needs testing.

Use **Open setup.cmd** beside **Contour.exe** to change folders. To update, save your current draft and close Contour, then extract the new app into a different folder. Open it with the same workspace. Your projects and drafts live in that workspace, so keep it when replacing the app files.

The optional **First track guide** appears when the editor first opens. It walks through the short Gold Hill sample, painting, saving, building and reviewing an install. Use **Back** and **Next** at your own pace; **Turn off guide** dismisses it permanently across your workspaces. Your place is remembered if you close Contour. The guide recommends the separate Quick Drive launcher for getting into an installed track.

Hover over an asset choice, Paint, Erase or Dropper for a moment to see a short description. The descriptions remain available after the guide is turned off.

## Choose a road

| Starting point | What to do |
| --- | --- |
| Full starter track | Open **New Track**, choose one of the five **Ready-to-paint rally tracks**, and click **Open starter track**. The surveyed road is already marked and the whole route is paintable. |
| Short painting practice | Choose **New Track → Try the included sample** for about 110 m of Gold Hill Road, Colorado. The entire sample is paintable. |
| Your own LiDAR survey | Choose **New Track → Choose LiDAR terrain**, identify the road on the preview, and create either a **Quick test patch** or a **Full marked route**. |
| A teammate's shared draft | Choose **Share & Combine → Export or open one draft → Open a draft file…**, pick its `.contour.json` file, and click **Open this shared track** when offered. [Team workflow](collaboration.md) |

Opening a bundled starter or the short sample creates a separate project each time. To continue a painting, choose its **LiDAR route** in the editor, then use **Drafts** to open the named painting. **Current draft** shows which painting you are editing and whether it has unsaved changes. Installed stages are the game output, which you can select in ACR or Quick Drive after installation.

The five full starters are survey-based previews. **North Wales Forest Run** includes a short, steep section. The starter data and credits are under `sample-data/starter-roads` in the extracted package and `app/sample-data/starter-roads` in the source checkout. Look in the parent `sample-data` folder for the Gold Hill credits. See [preview test results](preview-0.2.md) for driving and validation status.

### Import your own scan

1. Select a LiDAR-derived **bare-earth ground GeoTIFF** with one elevation band, a north-up grid, projected metre coordinates and elevations in metres. Confirm the ground data and keep its source and credits. Raw LAS/LAZ point clouds must first be converted to a compatible ground GeoTIFF.
2. Give the track a name and pick its physical road width. Click the start point and mark points along the road in driving order. The scan provides the elevations. Your marked line tells Contour which road and direction to use. Use **Undo point** or **Clear** to correct the line and keep the road and verges inside the surveyed area.
3. **Quick test patch** uses the first 98.3 m of your route, including a 20-yard painting area between dashed markers and space for approach and runoff. **Full marked route** uses your whole marked road and needs at least 80 m for start and finish setup. Click **Create track & start painting** when ready.

If Contour flags missing ground, a fold or steep cross-slope, check that the line follows the road on the terrain and stays within the scan. The importer needs enough measured ground on both sides to build the verge. Read the [LiDAR input guide](https://github.com/generaljudas/contour-track-painter/blob/main/app/LIDAR-ALPHA.md) for format limits and the [starter-road workflow](https://github.com/generaljudas/contour-track-painter/blob/main/docs/starter-road-workflow.md) for how the prepared routes were made.

## Move around and paint

Use **Plan** to paint. Scroll to zoom, hold Space and drag to pan, or pan with WASD. Adjust the **WASD speed** slider to change keyboard movement. Use the **Route position** slider to jump along the road and **Fit whole stage** to see the whole route. **Driver view** is a schematic from road level. Scrub it with the route slider, scroll, or move forward and back with W and S. Use ACR to evaluate the cooked scene and driving.

Search or filter the asset library by category. **Field kit** is a short list for getting started, **This ecosystem** shows assets referenced by the Wales stage plus the two previously tested plants, and **All installed** opens the wider ACR catalog. Click the image in the inspector to open a textured asset preview and rotate it. The editor uses simplified lighting. Check additional assets in game, especially materials and meshes whose collision or animation matters.

| Control | How to use it |
| --- | --- |
| **Paint** (B) | Select an asset and drag over measured ground beside the road. Radius, density or coverage, randomness, scale and seed adjust placement. Scale is for objects. Fences follow a drawn line and terrain materials use strokes. Brush settings carry over when you switch assets. |
| **Single placement** | Set **Radius** and **Density** or **Coverage** to 1, then click for one item. Shift-click also places one item at other brush settings. |
| **Erase** (E) | Choose **Selected asset**, **All painted items** or **All scenery** under **Erase scope**, then drag over the placements to remove. |
| **Dropper** (I) | Click visible scenery in Plan view to select its asset and return to your previous painting or erasing tool. |
| **Pan** (H or Space) | Use the pan tool or hold Space and drag. |
| **Undo** and **Redo** | Use the toolbar or Ctrl+Z and Ctrl+Y. |
| **Map layers** | Toggle existing scenery, painted edits or elevation contours to see the terrain and your changes more clearly. |

Painting needs measured ground beside the road. The editor keeps placements clear of the driving surface and constrains **Quick test patch** painting to its marked test area. Imported routes start with an empty painting. Painted meshes are visual instances. An asset's collision and animation need separate in-game checks.

### Ground, road width and distant scenery

Contour builds LiDAR routes on the Wales gameplay template with Elatia gravel on the road and blended Wales ground outside it. In the inspector, **Road texture width → Custom width** extends the visible gravel by up to 12 m per side. Physical road width comes from the road you opened or marked.

Choose **360° background** in the inspector. The preset fits a distant surround to the surveyed terrain, using materials and terrain relief from your ACR installation. New LiDAR projects start with **Wales · rolling hills**. You can choose **Elatia · dry mountains**, **Loutraki · rugged mountains**, or **No added background**. Saved drafts keep their selection. Save and build to see the surround in ACR. It is visual scenery without collision and appears only in the cooked stage. Its appearance on longer routes and its performance still need driving tests.

## Save and manage drafts

- **Save** or Ctrl+S updates the **Current draft** shown above the route. Your first save asks for a name. Save before closing or switching if you want to keep your edits.
- **Save As…** or Ctrl+Shift+S creates a named copy of the painting on screen and makes it current. Use it before trying a new variation you want to keep separately.
- **Drafts** lists paintings for the current route. **Open draft** restores a saved painting, **Rename** changes its label, and **Overwrite** replaces a chosen draft with the painting on screen. Opening a draft keeps the prior saved painting as a recovery draft. Earlier versions of overwritten or updated drafts and drafts moved with **Delete** are under **Deleted drafts**. Click **Restore** there to make a draft available again, then open it from the list.

Use **Share & Combine** when someone else needs your route and painting together. The **Project** menu's **Export painting file** and **Import painting file** work with painting data for a route already available on the machine. **Export builder scene** saves a scene description for the build tools. [Team files and blending](collaboration.md)

## Build, install and drive

1. Open **Build & Install** and click **Build current draft**. If you have edits, **Save & build current draft** updates that draft first. **Name draft & build** asks you to name a new draft. Contour builds from a saved snapshot, so you can continue painting while it runs. A starter can also be built before you paint it.
2. Check the **Built draft** name and summary. An earlier built draft can differ from the painting now on screen. Build again if you want the newer edits. Expand **Installation details** to review the destination, files and sizes. **Open built files** opens the output folder for that build.
3. Close ACR and click **Install this draft**. To replace your previous installed painting for the same route, build the desired draft and choose **Update installed stage** when shown. The install applies the reviewed plan and keeps the previous build's recovery files. If a plan becomes stale because installed content changed, rebuild and review the new plan.
4. Test in ACR's local Free Practice under the **Wales** menu. Use the installed draft's stage name and check the full road, start and finish, reset, collision, scenery, lighting and performance. Or use **ACR Quick Drive** to select the installed stage, car and **Hot Lap** or **Free Roam**. If Quick Drive was already open when you installed, reopen it to refresh its catalog. [Quick Drive setup and driving](https://github.com/generaljudas/acr-quick-drive/blob/main/docs/getting-started.md)

For managed Contour LiDAR stages, **Installed stages...** in Quick Drive can uninstall the track while keeping your Contour drafts. **Recovery copies...** can restore an eligible uninstalled stage or recover an interrupted Quick Drive change. Leave ACR closed for these operations. A Contour build update uses its own reviewed plan and rollback files. For a previous painting, you can also reopen the earlier draft in Contour, build it and review the update. See [Quick Drive removal and recovery](https://github.com/generaljudas/acr-quick-drive/blob/main/docs/getting-started.md#uninstalling-tracks) and the [Contour automation reference](https://github.com/generaljudas/contour-track-painter/blob/main/app/AUTOMATION.md) for the managed restore API.

## Troubleshooting

- **Unsupported game build.** Check the Steam ACR build against the supported build above. Run **Open setup.cmd** if you selected the wrong installation.
- **The worker will not open.** Extract the complete ZIP, including `runtime`, `engine`, `ui` and the DLLs, and start the extracted executable. Check the WebView2 prerequisite.
- **Build or installation stops.** Keep the error message, the workspace's `native-errors.log` if present, the build report and the reviewed plan. Check available space and whether ACR is closed. Directory-linked game mods require ownership and location checks. Use the managed recovery tools for Contour builds and the original installer for other mods.
- **A stage is missing in Quick Drive.** Confirm the build says **Installed** in Contour, then reopen Quick Drive with the same supported game installation. Its picker uses verified installed catalog entries. The editor's **LiDAR route** list shows authoring projects, including ones waiting to be built.
- **Where did my painting go after an app update?** Check the workspace in setup, select the route, then open the named draft. Use **Deleted drafts** for overwritten or deleted versions. Portable sharing files are independent of the workspace and can be reopened through **Share & Combine**.
