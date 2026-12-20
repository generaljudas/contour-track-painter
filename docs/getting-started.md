# Setup and first track

To drive El Habal, Pánuco Forward or Castle Creek without the editor, [pick a Windows stage installer](https://generaljudas.github.io/contour-track-painter/). If you already installed that stage in Contour, keep managing it in Contour.

Contour lets you make or decorate a rally stage and drive it offline in Assetto Corsa Rally. Try a finished stage first to see what Contour builds. Then open a copy to decorate or bring your own elevation map. You build the stage in Contour and drive it in Assetto Corsa Rally.

Download the complete **0.3.8 Windows** ZIP. It comes with El Habal – La Noria, Pánuco – Copala, FENCING/CONES TEST, a short practice area and experimental Free Draw. Choose **New Track → Open Free Draw** to design a road or **Import LiDAR** to load a ground survey. [Windows downloads](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.8) · [Showcase guide](beta.md) · [Create a stage from a survey](survey-review.md)

## First run and updates

1. Extract the entire ZIP to a local folder. Open **Contour.exe** inside it.
2. Confirm the Steam Assetto Corsa Rally folder. Contour supports ACR build **26756580**. Setup rejects other builds until their game files can be verified.
3. Choose a separate, writable workspace for projects, drafts and builds. Keep it outside the app and game folders. Setup requires at least 2 GiB and 10% of the drive free. Full routes can need more space to build and install.
4. Choose **Check setup & open Contour**. If ACR already redirects its mods folder, check the destination Contour shows and confirm it. Contour remembers that destination for this game across workspace changes. With a standard Steam layout, Contour creates the mods folder when you approve your first stage install. Setup saves your choices under `%LOCALAPPDATA%\ContourTrackPainter`.

Contour needs Windows x64, .NET Framework 4.8 and **Microsoft Edge WebView2 Runtime**. If WebView2 is missing, Contour offers Microsoft's download page. Install the runtime and reopen Contour. The tester ZIP supplies the Python and Node runtimes and the build tools. Its first run on an independent clean PC still needs testing.

Use **Open setup.cmd** beside **Contour.exe** to change folders or review a redirected mods destination that has changed. If the destination is unavailable, reconnect its drive and check setup again.

### Start without a track

In builds with the welcome screen, Contour opens with **No track open**. Choose **Browse assets** to search the scenery library and rotate a preview. Close the library to return. Browsing leaves your paintings and game untouched.

**Your tracks** lists the editable roads in this workspace. The last one you opened appears first. Select a track to open its current painting, or choose **Drafts** for a specific saved version. Choose **New Track** to see the showcase, practice and survey options.

### Update Contour

Save your draft and click **Update available** to install 0.3.8. This update adds [chat and previews](#chat-and-preview) in the same Contour window. If Contour was already running when the update came out, reopen it to check again. Existing drafts keep their geometry. To correct a mirrored road, [import the survey as a separate route](survey-review.md#check-the-direction-of-turns).

Contour checks for releases in the background. When **Update available** appears next to the Contour logo and name at the top left, click it to download the verified Windows package and restart at the same shortcut. If your draft has unsaved edits, choose **Save & update**, **Discard & update**, or **Cancel**. The first save asks for a draft name. Finish any active stage build or installation before restarting.

The updater replaces released app files in the extracted folder. It keeps your workspace, drafts, builds, installed stages and files you added to the folder. Use a writable local folder for the app.

### Move from a preview without the update button

1. Save your current draft and close Contour. If you want a backup, copy your entire workspace to a separate location while Contour is closed. This also keeps recovery drafts, builds and installation records.
2. Extract the entire new ZIP into a new app folder. Open the new **Contour.exe**. Contour reuses your saved workspace settings. If setup opens, select your existing workspace.
3. Open your route and check **Drafts**. **Layers** reads the placements in the current painting, including previous drafts. There is no conversion step. Keep the workspace in its original location for normal use so installed stages and recovery records can still find it.
4. Point any desktop shortcut at the new executable once you've checked your drafts. Keep the previous app folder until you've verified the update.

The optional **First track guide** appears when the editor first opens. It walks through the short Gold Hill sample, painting, saving, building and reviewing an install. Use **Back** and **Next** at your own pace; **Turn off guide** dismisses it permanently across your workspaces. Your place is remembered if you close Contour. The guide recommends the separate Quick Drive launcher for getting into an installed track.

Hover over an asset choice, Paint, Erase or Dropper for a moment to see a short description. The descriptions remain available after the guide is turned off.

## Drive a finished stage

1. Open **New Track → Showcase stages**. Choose **El Habal – La Noria** for a 6 km gravel stage, **Pánuco – Copala** for a longer drive, or **FENCING/CONES TEST** for a 69 m test.
2. Choose **Build & Install**. Once Contour finishes, open **Installation details** to review the files and destination. Close Assetto Corsa Rally and click **Install this draft**.
3. Reopen the game and find the stage under **Wales** in Free Practice. If you use the optional Quick Drive launcher, choose it under **Local stages**. [Showcase directions, testing and recovery](beta.md)

Choose **Open editable copy** to paint your own version of a showcase. It opens as a separate stage.

## Choose a road

| Starting point | What to do |
| --- | --- |
| Your own elevation map | Choose **New Track → Import LiDAR**. Open a supported ground survey, then trace the road or use an optional GPX guide. Review the fit, trim the ends and choose a direction and scale before painting. [Survey walkthrough](survey-review.md) |
| A showcase to edit | Choose one of the three stages in **New Track → Showcase stages** and click **Open editable copy**. [Showcase guide](beta.md) |
| Short painting practice | Choose **New Track → Testing Area** for about 110 m of Gold Hill Road, Colorado. The entire sample is paintable. |
| A teammate's shared draft | Choose **Share & Combine → Export or open one draft → Open a draft file…**, pick its `.contour.json` file, and click **Open this shared track** when offered. [Team workflow](collaboration.md) |
| A road you painted earlier | Open **Drafts** and choose a saved painting. This includes prepared roads that you opened and saved in an earlier build. |

An editable showcase copy, a new survey route or a new Testing Area creates a separate project. **Current draft** shows the painting you’re editing and whether it has unsaved changes. To drive a draft, build and install it first. You can then select the stage in Assetto Corsa Rally or Quick Drive.

## Move around and paint

Use **Plan** to paint. Scroll to zoom, hold Space and drag to pan, or pan with WASD. Adjust the **WASD speed** slider to change keyboard movement. Arrows on the road point in the forward driving direction. **Start side** and **Finish side** mark the ends of the surveyed route and the buttons jump to them; the actual ACR timing gates sit inside those ends. The **Route position** slider increases toward the finish, and **Fit whole stage** shows the whole route.

**[Driver view](driver-view.md)** opens a 3D preview on LiDAR routes. Right-drag to look, fly with WASD, descend with Q and climb with E. Choose **Place** to preview an object or **Select** to highlight one in amber. **Shift-click** adds or removes objects from the selection. Drag a selected object to move the group. Before placement, or on an existing selection, **Shift-drag** horizontally to rotate or **Ctrl-drag** vertically to resize. Use **Auto** for adaptive scenery distance. In this view **X** erases. Check final lighting, materials and driving in ACR.

The plan and driver views use the same left and right as the car in ACR. Earlier Contour previews displayed these sides mirrored. Opening an existing draft keeps its saved placement coordinates; the corrected map shows those placements on their actual sides.

On dense paintings, Plan keeps nearby map tiles in memory as you move. Zoom in to inspect individual placements. Changing the zoom, visible layers or painting can take a moment to draw the new view.

Search or filter the asset library by category. **Field kit** is a short list for getting started, **This ecosystem** shows assets referenced by the Wales stage plus the two previously tested plants, and **All installed** opens the wider ACR catalog. Click the image in the inspector to open a textured asset preview and rotate it. The editor uses simplified lighting. Check additional assets in game, especially materials and meshes whose collision or animation matters.

The first time you view an asset or a new angle, Contour renders its thumbnail from your installed game. It keeps successful previews in the workspace under `engine-state/asset-previews` for later launches. Updated game archives or a new preview renderer can require a fresh render.

The **In-game check** filter offers **All assets**, **Tested assets**, and **Untested assets**. Tested assets have had their appearance checked on a test stage; conditions such as lighting, slopes, collision and performance may still differ. Untested means the appearance has not yet been confirmed, not that the asset is broken. Selecting Tested or Untested switches the collection to All installed so the full matching catalog is available; category and search filters still apply. Asset-specific notices appear in the inspector when relevant.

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
| **Map layers** | Toggle existing scenery, painted edits or elevation contours to see the terrain and your changes more clearly. |

Painting needs measured ground beside the road. The editor keeps placements clear of the driving surface and constrains painting on existing **Quick test patch** projects to the marked test area. Painted meshes are visual instances. An asset's collision and animation need separate in-game checks.

### Ground, road width and distant scenery

Contour builds a gravel driving surface, including on roads that are paved in real life. Desert and Greece-style gravel are the tested styles. Pavement, forests and other landscape styles are still rough and planned for future development.

New routes start with **360° background → Desert Dunes Fill**. Save the draft and use **Build & Install**. Contour blends the gravel into the roadside soil and continues that soil onto the dunes, even without foliage. The distant landscape has no collision. **No added background** keeps the Wales ground and leaves the surround off.

Use **Skyline** on an imported survey to compare the original view and seven alternatives from the same spot in **Driver view**. Save the one you want to see in the game.

**Road texture width → Custom width** places the center of the transition about **5.5 m beyond each road edge** on a new dune stage. Adjust it from 0 to 12 m per side. Zero or disabled starts the blend at the road edge. The survey sets the physical driving width. Terrain brush strokes still replace entire faces and can introduce sharp edges.

**Updating an older dune stage** takes one rebuild. Open its saved draft and use **Build & Install**. You can keep your existing foliage and saved width. For the [Hafren Ridge showcase settings](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab), choose 5.5 m per side. The former continuous dirt test option now appears as **Desert Dunes Fill**.

## Edit a Free Draw road

Save your painting. Choose **Edit road** above the map to reopen the original Free Draw points and elevation profile. Drag a point, click beyond the finish to extend the route, or choose **Edit elevation · 2D + 3D**. You can also adjust width and banking. **Back to painting** lets you cancel.

Give the revised road another name and choose **Create new stage**. Contour validates the drawing and opens a separate road. Add scenery and save a draft. The previous painting, installed stage and its scenery stay on the original. This needs the original sketch. Survey roads have no Free Draw control points.

## Contour Wizard

### Chat and preview

Open a painting and choose **Contour Wizard**. Type a question or describe a change. Press **Enter** to send and **Shift+Enter** for a new line. For an offline example, choose **••• → Try the Halfway example**.

1. Discuss one change at a time. Expand **Suggested change** to inspect or edit the plan. Reply **yes** or choose **Try it** to use a sponsored build after screening.
2. Test the result beside the conversation. The preview uses the Juniper Bend practice road. Each revision starts fresh. Avoid entering private details. You can try changes to editor controls, painting, navigation, shortcuts, layers and workflow screens. Game assets, real drafts, cooking and installation are unavailable in the preview.
3. Type a refinement, **undo** or **redo**. The arrow buttons also switch versions. **••• → Compare with original** shows the unchanged practice editor. Revising an earlier version replaces later versions.
4. **Back to painting** restores your real editor. **View changes** reopens the preview. Closing the chat also returns to the painting. **••• → Start over** clears the local experiment history. Sent requests stay with the team.
5. After trying a change, choose **Suggest for everyone** or type “send this to the team” in chat. Edit the message in your own words. For example, “Please put Edit road and Back to painting in the same spot so I can switch between them easily.” Check **I’ve tried this change** and choose **Send request**. You can cancel and keep experimenting. You do not need a GitHub account.

The host sends your request and editor source including prior changes to OpenAI. Avoid private details. The app remembers up to 21 versions and their agreed plans on the device. Host versions expire after seven days. You can try a saved version offline with the matching app, but refining and proposing require a current host copy. The team receives your message privately with the version you tried and your test confirmation. The request leaves out the rest of the chat and your stage. The team can share the change publicly after review.

### Personal tools (development branch)

The 0.3.8 download has analysis tools and a practice editor. The following steps require the new development build. Open an editable painting, switch to **Plan** and make sure painted objects are visible. Select a tree or another scenery asset, then choose **Contour Wizard → Personal tools on this painting** or **••• → Personal tools & analysis**.

1. Try **Roadside Rows**. Set the start with the route slider. Adjust the spacing, distance from the local road edge, pair count and slope limit. **Hillside Groves** offers seeded clusters. **Nearby Cleanup** looks for the selected asset near a marked sample among the last 500 painted objects. All three run offline.
2. Choose the tool’s preview button. Review green plus signs for additions or red crosses for removals in Plan. Zoom out to see distant proposals. Check the asset, count and skipped spots. A proposal contains at most 128 items. Fixed event objects, baseline removals and terrain painting are excluded. Slope and setback estimates cannot guarantee collision clearance.
3. Choose **Discard** or **Apply**. Changing the painting, asset or station invalidates the preview. A committed change takes one ordinary painting undo step. Save the painting manually. The saved objects travel with your draft and do not require the tool.
4. **Keep for me** stores the tool separately on this device. Use **My tools → Manage** to disable, remove, revert, or set an **Alt + 1** through **Alt + 9** shortcut. Close the Wizard before using the shortcut. **Remember these settings** saves supported numeric controls. For sharing, review the source under **Show code to share** and copy it. The recipient can paste it under **Try a shared tool**. Review shared code before trying it.
5. With an updated sponsor, ask for a tool such as “Preview groups of three of my selected asset every 25 m, starting at the slider.” For an existing tool, choose **Refine or repair**. Inspect the saved source and edit the proposed brief before building. The host and OpenAI receive the brief and prior tool code. Do not enter personal details. A build uses a sponsored attempt. Try the result, then choose **Replace saved version** to keep it. You can revert through five prior revisions.

Compatibility refers to the tool API. Test the behavior yourself. No personal tool runs on startup. Changes to the editor source in the main chat still run on the practice road.

### Tools and layouts

Try asking **Why are Edit road and Back to painting so far apart?** in **••• → Saved tools & analysis**. Choose **Show me where** to highlight the real buttons. Open Edit road on a Free Draw stage to see the return button. Use **Done** to end the guide. For broader feedback choose **Discuss the full idea** when sponsored chat is online.

**Redesign my layout** previews a workflow bar. On Free Draw stages, Edit road and Back to painting share the same corner. Choose top or bottom, add shortcuts, use the arrows or type **Move Save before Paint** in the workflow conversation. **Undo** steps back and **Discard** cancels the preview. **Keep for me** remembers it on this device. To remove a saved bar, use **Quick tweaks → Customize workflow bar → Try original layout → Keep for me**. The guide and layout preview use no builds. You still save, build and approve installation yourself.

Open a painting and choose **Contour Wizard → ••• → Quick tweaks**. Try **Jump 50 m at a time** or **Show elevation & slope**. Compare the preview, undo it or keep the layout on this device. Your painting stays unchanged.

Choose **••• → Saved tools & analysis**. Try Corner Scout offline. With sponsored access, type an idea and press **Enter** to send it. **Shift+Enter** inserts a line break. Ask a follow-up, decide what to keep and edit the build brief. Choose **Build my idea** to spend a build attempt if approved. Try the preview, describe a refinement and choose **Update my idea**. **Undo change** and **Redo** let you compare versions. **Keep for me** stores the tool in **My tools** for offline use on any road. On 0.3.8, refine it before closing this session.

The conversation stays in memory until **Start over** or app exit. Chat sends your message, the original goal, the current brief and recent discussion (up to 32,000 characters of context) to the host and OpenAI. Chat has a separate limit from the default 20 builds per rolling day. Older hosts offer local planning until upgraded. Asking to extend a Free Draw road opens a local shortcut without a model call.

Opening the Wizard checks the public project directory and contacts the sponsor service using a random local identifier. The tunnel provider and host process network requests. Generation sends your description and any prior feature code to the host and OpenAI. Keep personal information out of prompts. The host limits usage by installation and network. Your painting and road samples stay on your device.

If review is enabled, check the code for personal information, choose what improved and confirm that you tested the version before sharing publicly. Your road data stays local. At the daily generation limit you can request more attempts from the team.

## Stage dressing

On imported routes with standard timing, Contour automatically marks the timed start and flying finish. Check the approach to both in **Driver view** with **Show dressing** on. Look for an arch or a pair of roadside boards where the arch cannot fit. These markers stay in the build even with spectators turned off. A rebuild picks up marker changes on older drafts.

Rebuild a saved stage to pick up the new start guide and crowd placements. Contour keeps spectators away from steep drops and the outside of sharp bends after straights. Runners need a nearly level escape route. Some banks will have fewer people. Check the result with **Show dressing** and drive the stage offline to verify the animations and contact penalties.

On a new full LiDAR route with standard timing, leave **Stage dressing** on **Automatic**. Contour fits spectators and sound to the roadside and adds reactions, rally tape, extra marshals and distance signs where they fit.

1. In the Inspector, turn on **Show dressing**. You can keep painting while Contour checks the layout. The preview includes unsaved edits and leaves the draft and installation alone.
2. Zoom in on **Plan** or switch to **Driver view**. Blue marks spectators, purple marks reactions, orange marks marshals, yellow marks signs and red lines show tape. Tape can separate crowds from the road and mark exposed verges and bends. The preview shows positions. Check clothing, motion and sound in the game.
3. **Installed layout** means the last build can supply the positions for this preview. **Planned layout** shows a fresh calculation. Click **Refresh** when the layout is marked as earlier. Changing density or options turns the preview off until you request it again.
4. Save your draft, then use **Build & Install**. Check the counts, skipped sites and any scenery reuse in the review. The build checks the saved painting and installed files again.

The first build of an independent copy prepares its own road and scenery. On later builds of that same installation, small additions and moves can reuse unchanged scenery, dressing and replay cameras. A tree across the tape or in a replay sightline can trigger a fresh plan for the whole stage. A change to terrain paint, dressing settings or an existing building can also require a full repaint. Even a small update still writes and verifies a complete replacement archive for rollback.

- **Existing drafts** open with dressing **Off** if they predate this feature. Choose **Automatic** once and save to include it on future builds. Painted spectator meshes stay in the painting.
- Use **Sparse** for quieter roads or **Dense** for the spacing from [Crowd and Dirt Lab](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab). Density sets how often Contour looks for a site. A steep bank, a tree or a replay camera can leave a gap.
- On an editable showcase, keep **Dense**, tape and extra officials enabled to retain the original layout where possible. When a tree or prop overlaps a spectator, Contour tries to move that person along the same bank. Blocking a ribbon, escape path, sign or marshal, or leaving too little room for people, can generate a new layout. Check the counts before installing. Rebuild an affected draft with the updated editor to recover missing tape and reactions.
- Under **Options**, you can turn off **Rally tape** or **Extra marshals and distance signs** independently. **Off** disables the entire addition. The standard start and finish still work.
- Use any foliage and either background. Greece Style Fill only changes foliage. Desert Dunes Fill controls the soil blend and distant terrain.

The control is hidden for short test windows and custom timing. The original Crowd and Dirt Lab showcase has its own archived layout. Start a new route to try this builder alongside it.

Under **Loading photo**, click **Choose photo…** and select a PNG, JPEG or WebP. The file picker opens in Documents. Preview the picture, save the draft and use **Build & Install**. Contour keeps a copy with the draft. [Loading photo and removal instructions](loading-screens.md)

## Autofill

Open a full LiDAR route, choose **Greece Style Fill** under **Autofill**, and click **Apply fill**. Contour paints foliage across the survey and softens changes in vegetation between sections. It keeps your background and road width. Longer tracks and wider surveys can take more time to generate and build.

Review the result in **Plan** or **Driver** view. **Undo** restores the previous foliage. Save the draft and use **Build & Install** when you're ready to drive. If you run the button again, Contour asks before replacing the earlier generated placements and keeps your hand-painted additions. To try it on an already dense route, start from a fresh copy of the starter or open a matching empty shared track.

## Track painted assets with Layers

Open **Layers** beside **Asset Library** to see each asset used in the current painting and its placement count. Select a row to load that asset into the brush and highlight its painted placements in blue in **Plan** view. Switch back to **Asset Library** to clear the highlight. While Layers is open, **Erase** affects only painted placements of the selected asset. **Remove all placements** clears that asset from the painting in one step. Use **Undo** or Ctrl+Z to restore it.

Before building a texture test, use **Copy asset list** to capture the current painting's asset names, placement counts and exact asset paths. Paste the list into your test notes or a spreadsheet.

## Save and manage drafts

- **Save** or Ctrl+S updates the **Current draft** shown above the route. The button reads **Saving…** while the update is in progress. Your first save asks for a name. Save before closing or switching if you want to keep your edits.
- **Save As.** or Ctrl+Shift+S creates a named copy of the painting on screen and makes it current. Use it before trying a new variation you want to keep separately.
- **Drafts** lists painting summaries across editable routes. Protected showcases appear first with their installation status when available. Choose **Open editable copy** to create a separate stage. **Open draft** loads and checks the full painting. **Rename** changes its label, and **Overwrite** replaces a draft on the current route with the painting on screen.
- Expand **Deleted drafts for current route** to load recovery copies. These include the painting saved before you opened another draft, earlier versions of updated drafts and drafts moved with **Delete**. Click **Restore** to return a draft to the saved list, then open it there. Use **Delete permanently** only to discard a recovery copy you no longer need. This cannot be undone.

Use **Share & Combine** to share your route and painting. Blending is additive. Choose a target to keep its existing placements and track settings, then add missing placements from the source in one action. The review counts different versions and keeps the target's version automatically. Make final removals after blending and save the result. The **Project** menu's **Export painting file** and **Import painting file** work with painting data for a route already available on the machine. **Export builder scene** saves a scene description for the build tools. [Team files and blending](collaboration.md)

## Build, install and drive

Contour generates pace notes and places replay cameras beside the surveyed road. Cameras hold longer views on open sections and switch sooner on tight bends or where the view is blocked. The car’s speed determines how long each view lasts. To pick up new camera placement on an existing stage, rebuild the saved draft and install that new build. The first update from an older editor can take a full build.

After a local Free Practice run, start a fresh automatic replay. Check the start, bends, crests and finish. If a view loses the car, note the stage, direction and replay time. The build checks sampled views against the terrain and estimates clearance around scenery. Camera switching, tracking and focus still need an in-game check.

On LiDAR stages, Build automatically fits supported roadside grass and pebble patches to the ground. Tall grass stays upright and is lowered to close gaps beneath the roots. Steep slopes can bury more of an upright patch. The fit is saved in the built stage and uses the existing scenery meshes while you drive.

1. Open **Build & Install** and click **Build current draft**. If you have edits, **Save & build current draft** updates that draft first. **Name draft & build** asks you to name a new draft. Contour builds from a saved snapshot, so you can continue painting while it runs. You can also build a road before adding scenery.
2. Check the **Built draft** name and summary. An earlier built draft can differ from the painting now on screen. Build again if you want the newer edits. Expand **Installation details** to review the destination, files and sizes. **Open built files** opens the output folder for that build.
3. Close ACR and click **Install this draft**. To replace your previous installed painting for the same route, build the desired draft and choose **Update installed stage** when shown. The install applies the reviewed plan and keeps the previous build's recovery files. If a plan becomes stale because installed content changed, rebuild and review the new plan.
4. Test in ACR's local Free Practice under the **Wales** menu. Use the installed draft's stage name and check the full road, start and finish, reset, collision, scenery, lighting and performance. Or use **ACR Quick Drive** to select the installed stage, car and **Hot Lap** or **Free Roam**. If Quick Drive was already open when you installed, reopen it to refresh its catalog. [Quick Drive setup and driving](https://github.com/generaljudas/acr-quick-drive/blob/main/docs/getting-started.md)

With a separately registered Contour stage-management service, **Installed stages...** in Quick Drive can uninstall the track while keeping your Contour drafts. **Recovery copies...** can restore an eligible uninstalled stage or recover an interrupted Quick Drive change. Leave ACR closed for these operations. The Contour build rollback API restores the installed files and their stage and launcher listings together. To return to a previous painting, reopen that draft in Contour, rebuild it and review the update. See [Quick Drive removal and recovery](https://github.com/generaljudas/acr-quick-drive/blob/main/docs/getting-started.md#uninstalling-tracks) and the [Contour automation reference](https://github.com/generaljudas/contour-track-painter/blob/main/app/AUTOMATION.md) for the managed restore API.

## Troubleshooting

- **Unsupported game build.** Check the Steam ACR build against the supported build above. Run **Open setup.cmd** if you selected the wrong installation.
- **Contour won't open.** Extract the complete ZIP again and start **Contour.exe** from the extracted folder. If setup asks for WebView2, install it from the link Contour provides.
- **I don’t see Import LiDAR.** Check the app version. The guided importer is available under **New Track** in 0.3.2. [Update Contour](#update-contour) · [Survey walkthrough](survey-review.md)
- **Contour opens my survey but can’t build a road.** Check for missing ground on either side, a guide that leaves the survey, or a point cloud with no usable ground classification. [Supported inputs](survey-review.md#what-opens)
- **Build or installation stops.** Keep the error message, the workspace's `native-errors.log` if present, the build report and the reviewed plan. Check available space and whether ACR is closed. Directory-linked game mods require ownership and location checks. Use the managed recovery tools for Contour builds and the original installer for other mods.
- **A stage is missing in Quick Drive.** Confirm the build says **Installed** in Contour, then reopen Quick Drive with the same supported game installation. Its picker uses verified installed catalog entries. Contour's **Drafts** list includes paintings that have not been installed.
- **Where did my painting go after an app update?** Check the workspace in setup, select the route, then open the named draft. Use **Deleted drafts** for overwritten or deleted versions. Portable sharing files are independent of the workspace and can be reopened through **Share & Combine**.
