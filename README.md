# Contour Track Painter

| What you want to do | Start here |
| --- | --- |
| Drive a finished stage | [Stage ZIPs](https://generaljudas.github.io/contour-track-painter/) · [El Habal and Pánuco checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2) · [Switchback School R3](https://github.com/generaljudas/contour-track-painter/releases/tag/switchback-school-r3) |
| Make or edit a gravel stage | [Contour 0.3.30 for Windows](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.30) · [Setup and first track](docs/getting-started.md) |
| Check what has shipped | [Release status and changes on main](docs/status.md) |
| Work on Contour | [Engineering guide](docs/engineering.md) · [Roadmap](docs/roadmap.md) |

Both the editor and playable stages require **Assetto Corsa Rally Steam build 26756580** on Windows. Use offline Free Practice for custom stages.

## Drive a downloaded stage

Choose **El Habal, Pánuco or Switchback School** on the [stage download page](https://generaljudas.github.io/contour-track-painter/). Switchback School is a 1.31 km gravel practice stage with a banked hairpin. You can drive them without installing the editor.

1. Download the stage ZIP. Check the complete ZIP against [Switchback School R3](https://github.com/generaljudas/contour-track-painter/releases/tag/switchback-school-r3) or the [El Habal and Pánuco R2 checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2).
2. Close ACR. Check for an earlier copy of the same route, including disabled mods and event packs. Use its original manager to remove it before installing the new ZIP. Keep your projects and receipts.
3. In **ACR Launcher**, choose **Install mods**, select one unopened ZIP and confirm **Install**. Repeat for each stage, then choose **Launch** to combine the menus. For one stage on a clean game, [manual installation](https://generaljudas.github.io/contour-track-painter/#install) is also available.
4. Choose **Free Practice → Change Rally Stage → Contour Stages → your stage → Forward**. [Troubleshooting and removal](https://generaljudas.github.io/contour-track-painter/#help) · [Older Setup installations](driver/README.md)

## Make and edit stages

Contour is a Windows app for making rally stages you can drive in **Assetto Corsa Rally**. A stage is a timed drive from one place to another. Open a finished stage, sketch your own corners in Free Draw, or trace a real road on a LiDAR survey. You can make and install the stage in Contour without programming or 3D modeling.

**Already using Contour?** Save your current draft, back up your workspace and reopen the editor. Choose **Update available** beside the logo. [Update instructions](docs/getting-started.md#update-contour)

**[Contour 0.3.30 for Windows](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.30)** lets you [search a LiDAR survey](docs/survey-review.md#explore-a-large-survey) for possible roads or pick a start and finish. In Free Draw, [describe the drive to the Wizard](docs/getting-started.md#contour-wizard), adjust a single bend and return to that draft’s preferences after restarting Contour.

Contour automatically [rounds sharp roadside folds](docs/desert-autofill.md#automatic-cliff-repair) when you rebuild a Desert Gravel v2 stage. One **Autofill** choice fits roadside plants, worn gravel, limestone banks, lighting and a 360° mountain landscape. **Forest Gravel** pairs Welsh woodland and forested hills. **Imperial Dunes** pairs desert planting with a surveyed sand landscape.

[Forest Pavement](docs/forest-pavement.md) remains a developer preview. Use its original editor to open pavement drafts.

[Try a showcase](#try-your-first-stage) · [Draw a stage](#draw-a-stage-in-free-draw) · [Import a survey](#make-a-stage-from-your-own-road) · [Paint in 3D](#paint-in-3d)

![Contour welcome screen with New Track, Drafts, Browse assets and Switchback School under Your tracks](docs/images/contour-welcome.png)

**Camber in 3D** above the map opens the same bank and width controls on supported installed Forward stages from Free Draw and LiDAR. The angle and width sliders follow your position. Drag **Width smoothing** to see the selected turn or pass change live in 3D. Drag the angle or width slider as you cruise. Choose **Paint width** to widen a bank at the apex and narrow it again at the exit. Save manually and review the build before installing. [Camber guide](docs/getting-started.md#add-camber-to-an-installed-road)

**Contour Wizard** can rearrange controls in your editor. On a Free Draw stage, ask “Put Edit sketch and Return to original in the same place”. Follow up with “Move them to the bottom right”. Select a tree in Plan and ask “Place trees every 15 m on both sides”. Check the preview on the open road. Apply or discard it in the inspector and save the draft manually. Say “keep it” to add the tool to your map toolbar for future stages. [Wizard guide](docs/getting-started.md#contour-wizard) · [Update instructions](docs/getting-started.md#update-contour)

## Try your first stage

The editor includes three showcase projects. If you already have a playable download of the same stage, choose **Open editable copy** for an independent project before installing your edits.

1. Download the **0.3.30** Windows ZIP, extract the whole folder, and open **Contour.exe**. Follow the prompts to find your game and choose a folder for your projects. [Editor download and checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.30)
2. Open **New Track → Showcase stages**, choose **El Habal – La Noria**, and click **Build & Install**. Contour prepares a 6.20 km gravel stage from your game files. Review the file list, close Assetto Corsa Rally, and click **Install this draft**.
3. Choose **Free Practice → Wales** for an editor-built stage or **Local stages** in the optional Quick Drive launcher. [Setup and driving guide](docs/getting-started.md)

Try **Pánuco – Copala** for a longer run or **FENCING/CONES TEST** for a quick test. To edit a showcase, choose **Open editable copy**. Choose **Testing Area** to practise placing scenery on a short stretch of gravel. [Showcases and recovery](docs/beta.md)

## Draw a stage in Free Draw

Choose **New Track → Free Draw → Open Free Draw** to draw directly in Contour. Click to place points or drag to draw a line. Choose **Example** to try the **Switchback School** layout below. Drag a white point to reshape a bend or move the gold handle to tighten the 24 m hairpin.

**On main and in Pen-enabled previews** open **Free Draw tutorial** below the road measurements. Press **P** and drag as you place a point to shape a curve. To add a point to an existing road, press **2** and click between dots. [Practice a bend and fix tight edges](docs/getting-started.md#edit-a-free-draw-road). The v0.3.30 download pictured below predates these tools and still shows the illustrated cross-section and bank and width tabs.

![Free Draw route plan with a 24 m right hairpin, a road cross section and a downhill elevation profile](docs/images/free-draw-plan.png)

Use the **Move along the road** slider to find the hairpin. Choose **Bank in 3D** and drag either end of the yellow line to tilt the road. Here the road leans 4.6° to the right on a 12% descent.

![Banking handles across the road at the right-hand bend, with the same position marked on the route map](docs/images/free-draw-banking.png)

Enter a stage name, pick **Stage style** and select **Autofill & preview**. Inspect the result, then save your draft. **Save sketch** keeps a drawing in the workspace. Use **Export JSON** for a portable file.

[Free Draw controls](experiments/free-draw/README.md) · [Edit an imported road](docs/getting-started.md#edit-a-free-draw-road)

## Paint in 3D

Choose **Autofill → Desert Gravel v2** for gravel, scrub and distant mountains or **Forest Gravel** for Welsh woodland and forested hills. Choose **Advanced** to fine-tune the result. In **Driver view**, click **+6 m** to look down on a bend. Pick a plant in the **Asset Library**, press **1** for **Paint** and drag along the verge. The yellow circle shows where the 3 m brush will plant low boxthorn.

![Switchback School in Driver view with low boxthorn selected, a yellow brush circle on the inside verge and radius and density controls on the right](docs/images/contour-editor.png)

Click **Road level** and drag the **Route position** slider to check the view from the car. Turn on **Show dressing** to preview the start gantry, signs, tape and spectators. The blue figures mark planned spectator positions. [Driver view controls](docs/driver-view.md)

![Road-level preview of the Switchback School start gantry, cones and blue spectator markers with Show dressing enabled](docs/images/driver-view-start.png)

## Save, build and drive

Press **Ctrl+S** or click **Save** and name your draft. Saving is manual, so save again after further edits. **Build & Install** uses the saved draft to prepare the road, timing, pace notes, scenery and replay cameras. Review the file list, close the game and choose **Install this draft**.

Drive the route in offline **Free Practice** to check the corners and sightlines. [Driving checks](docs/survey-review.md)

![A blue rally car rounding a gravel bend past spectators in Assetto Corsa Rally](docs/images/acr-gravel.jpg)

## Make a stage from your own road

For a real road, choose **New Track → LiDAR survey → Import LiDAR** and load a supported ground survey. Review a suggested line, draw on the map or use a GPX guide. Contour can fit the line to nearby flatter ground. Mark the section to drive, pick a direction, adjust the scale and check the height profile for steep spots or dips. [Files you can use](docs/survey-review.md#what-opens) · [Survey walkthrough](docs/survey-review.md)

**Castle Creek, Arizona** is an example of building a stage from a new survey. The creator used a 2 m USGS ground elevation export and a GPX guide to make a 6.36 km gravel stage entirely through the Survey Lab editor. A driver tested and accepted that original route in Assetto Corsa Rally. [What the Castle Creek test covered](docs/survey-review.md#castle-creek-arizona)

## Keep working on your stage

- Open **Drafts** to go back to a saved painting. Use **Save As** to experiment on a separate copy of the same route.
- **Share & Combine** lets friends paint the same road on their own PCs and combine their changes. [Team painting](docs/collaboration.md)
- **Loading photo** lets you choose a picture for your stage’s loading screen. [Loading photos](docs/loading-screens.md)
- **Quick Drive** can launch stages you’ve already installed. The optional Contour Stage Manager adds uninstall and recovery to Quick Drive. [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) · [Stage Manager setup](docs/beta.md#upgrade-remove-or-recover)

## For developers

The [engineering guide](docs/engineering.md) maps tasks to code, tests and research. Check [release status](docs/status.md) before relying on a feature from `main`. Automatic cleanup of older builds and **Project → Recover published stage** are in 0.3.30. Keep named drafts for unpublished changes.

Contour has a C# Windows host, a JavaScript editor in WebView2, and a Python worker. The worker fits the road from the survey, prepares scenery and timing, and packs the stage with resources from the user’s game. The build uses a saved copy of the draft. The installer applies the file changes the user reviewed and records them for recovery.

- [Set up the development environment, run tests, and build a Windows package](docs/development.md)
- [Compare original ACR and Contour stage performance, review evidence and plan a benchmark](docs/stage-performance/README.md)
- [Architecture and source map](docs/architecture.md) · [Automation API](app/AUTOMATION.md) · [Roadmap](docs/roadmap.md)
- [Contribute a change](CONTRIBUTING.md) · [Report a problem](https://github.com/generaljudas/contour-track-painter/issues/new/choose)

Contour is an independent community project. Its original code and documentation use the MIT License. Survey data, game assets, and third-party components have their own terms. [License](LICENSE) · [Licensing and credits](docs/licensing.md)
