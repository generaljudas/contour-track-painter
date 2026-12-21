# Contour Track Painter

**[Download El Habal, Pánuco and Castle Creek for Windows](https://generaljudas.github.io/contour-track-painter/)**

Choose one download per stage. Keep existing copies with the tool that installed them.

- **Contour Setup** installs directly. Close the game and any launcher, review the changes and choose **Install stage**. Reopen Setup to update, repair or uninstall. Quick Drive is optional for recognized local stages.
- **ACRLauncher Edition** is for drivers who use VictorLab75’s ACR Launcher. Close the game, run the download, choose **Create launcher ZIP**, then **Show ZIP**. Select the packed ZIP in **Install mods…**, choose **Install**, then **Launch**. Keep the ZIP private. Manage this copy in ACR Launcher.

Find your stage in **offline Free Practice → Change Rally Stage → Contour Stages → Forward**. Both downloads include Stage Doctor and require Steam build **26756580**. These are unsigned community betas. [Installation and troubleshooting](https://generaljudas.github.io/contour-track-painter/#install) · [Source and checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/stages-2026.12.19)

## Make and edit stages

Contour is a Windows app for making rally stages you can drive in **Assetto Corsa Rally**. A stage is a timed drive from one place to another. Open a finished stage, sketch your own corners in Free Draw, or trace a real road on a LiDAR survey. You can make and install the stage in Contour without programming or 3D modeling.

**Desert and Greece-style gravel are the styles we’ve tested.** Pavement, forests and other landscape styles are still rough and planned for future development. Custom stages are for offline driving.

[Try a showcase](#try-your-first-stage) · [Draw a stage](#draw-a-stage-in-free-draw) · [Import a survey](#make-a-stage-from-your-own-road) · [Paint in 3D](#paint-in-3d)

![Contour welcome screen with New Track, Drafts, Browse assets and Free Draw Hairpin Test under Your tracks](docs/images/contour-welcome.png)

**Camber in 3D** lets you bank individual turns on supported installed Forward stages. Adjust length and width, or hold the mouse while cruising to follow a corner. Save manually and review the build before installing. [Camber guide](docs/getting-started.md#add-camber-to-an-installed-road)

**Contour Wizard** can rearrange controls in your editor. On a Free Draw stage, ask “Put Edit road and Back to painting in the same place”. Follow up with “Move them to the bottom right”. Select a tree in Plan and ask “Place trees every 15 m on both sides”. Check the preview on the open road. Apply or discard it in the inspector and save the draft manually. Say “keep it” to add the tool to your map toolbar for future stages. [Wizard guide](docs/getting-started.md#contour-wizard) · [Update instructions](docs/getting-started.md#update-contour)

## Try your first stage

You’ll need a Windows PC and a Steam copy of Assetto Corsa Rally on build **26756580**.

1. Download the **0.3.15** Windows ZIP, extract the whole folder, and open **Contour.exe**. Follow the prompts to find your game and choose a folder for your projects. [Editor download and checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.15)
2. Open **New Track → Showcase stages**, choose **El Habal – La Noria**, and click **Build & Install**. Contour prepares a 6.20 km gravel stage from your game files. Review the file list, close Assetto Corsa Rally, and click **Install this draft**.
3. For new stages installed from the editor, look under **Wales** in Free Practice. Downloaded stages use **Contour Stages**. If you use the optional Quick Drive launcher, choose **Local stages** there. [Setup and driving guide](docs/getting-started.md)

Try **Pánuco – Copala** for a longer run or **FENCING/CONES TEST** for a quick test. To edit a showcase, choose **Open editable copy**. Choose **Testing Area** to practise placing scenery on a short stretch of gravel. [Showcases and recovery](docs/beta.md)

## Draw a stage in Free Draw

Choose **New Track → Open Free Draw** to open the experimental sketch editor in your browser. Try the **Free Draw Hairpin Test** example below. Drag a white point to reshape a bend or move the gold handle to tighten the 24 m hairpin. For a new route, choose **New sketch** and click to place points.

![Free Draw route plan with a 24 m right hairpin, a road cross section and a downhill elevation profile](docs/images/free-draw-plan.png)

Use the **Move along the road** slider to find the hairpin. Choose **Bank in 3D** and drag either end of the yellow line to tilt the road. Here the road leans 4.6° to the right on a 12% descent.

![Banking handles across the road at the right-hand bend, with the same position marked on the route map](docs/images/free-draw-banking.png)

Choose **Save sketch** to download the JSON file. Back in Contour, open **New Track**, enter a stage name and choose **Import sketch**. Contour keeps the road shape and adds space before the start and beyond the finish. [Free Draw controls](experiments/free-draw/README.md) · [Edit an imported road](docs/getting-started.md#edit-a-free-draw-road)

## Paint in 3D

Apply **Greece Style Fill** to add editable vegetation and choose **Desert Dunes Fill** for the skyline. In **Driver view**, click **+6 m** to look down on a bend. Pick a plant in the **Asset Library**, press **1** for **Paint** and drag along the verge. The yellow circle shows where the 3 m brush will plant low boxthorn.

![Hairpin Test in Driver view with low boxthorn selected, a yellow brush circle on the inside verge and radius and density controls on the right](docs/images/contour-editor.png)

Click **Road level** and drag the **Route position** slider to check the view from the car. Turn on **Show dressing** to preview the start gantry, signs, tape and spectators. The blue figures mark planned spectator positions. [Driver view controls](docs/driver-view.md)

![Road-level preview of the Hairpin Test start gantry, cones and blue spectator markers with Show dressing enabled](docs/images/driver-view-start.png)

## Save, build and drive

Press **Ctrl+S** or click **Save** and name your draft. Saving is manual, so save again after further edits. **Build & Install** uses the saved draft to prepare the road, timing, pace notes, scenery and replay cameras. Review the file list, close the game and choose **Install this draft**.

On a compatible installed LiDAR stage, Contour automatically reuses the road and scenery for a lighting change, a skyline change or replacement of an existing loading photo. The build summary shows what changed. The installer still verifies a complete replacement archive and keeps a rollback copy.

Under **360° background**, choose **Lighting in ACR**. **Standard** keeps the original lighting. **Dynamic sun** disables precomputed sun shadows across the stage. **Dynamic sun + soft dunes** also reduces shading on distant slopes while keeping the foreground texture continuous. Check the lighting in ACR. Trees can still cast shadows.

Long imported routes now reserve up to 350 m of surveyed road after the flying finish. A first rebuild may move the finish earlier and shorten the timed distance. Check saved pace note edits near the new finish. Authored finishes and showcase layouts keep their own timing.

Drive the route in offline **Free Practice** to check the corners and sightlines. [Driving checks](docs/survey-review.md)

![A blue rally car rounding a gravel bend past spectators in Assetto Corsa Rally](docs/images/acr-gravel.jpg)

## Make a stage from your own road

For a real road, choose **New Track → Import LiDAR** and load a supported ground survey. Trace the road on the map or use a GPX file as a guide. Contour can fit the line to nearby flatter ground. Mark the section to drive, pick a direction, adjust the scale and check the height profile for steep spots or dips. [Files you can use](docs/survey-review.md#what-opens) · [Survey walkthrough](docs/survey-review.md)

**Castle Creek, Arizona** is an example of building a stage from a new survey. The creator used a 2 m USGS ground elevation export and a GPX guide to make a 6.36 km gravel stage entirely through the Survey Lab editor. A driver tested and accepted that original route in Assetto Corsa Rally. [What the Castle Creek test covered](docs/survey-review.md#castle-creek-arizona)

## Keep working on your stage

- Open **Drafts** to go back to a saved painting. Use **Save As** to experiment on a separate copy of the same route.
- **Share & Combine** lets friends paint the same road on their own PCs and combine their changes. [Team painting](docs/collaboration.md)
- **Loading photo** lets you choose a picture for your stage’s loading screen. [Loading photos](docs/loading-screens.md)
- **Quick Drive** can launch stages you’ve already installed. The optional Contour Stage Manager adds uninstall and recovery to Quick Drive. [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) · [Stage Manager setup](docs/beta.md#upgrade-remove-or-recover)

## For developers

Contour has a C# Windows host, a JavaScript editor in WebView2, and a Python worker. The worker fits the road from the survey, prepares scenery and timing, and packs the stage with resources from the user’s game. The build uses a saved copy of the draft. The installer applies the file changes the user reviewed and records them for recovery.

- [Set up the development environment, run tests, and build a Windows package](docs/development.md)
- [Architecture and source map](docs/architecture.md) · [Automation API](app/AUTOMATION.md) · [Roadmap](docs/roadmap.md)
- [Contribute a change](CONTRIBUTING.md) · [Report a problem](https://github.com/generaljudas/contour-track-painter/issues/new/choose)

Contour is an independent community project. Its original code and documentation use the MIT License. Survey data, game assets, and third-party components have their own terms. [License](LICENSE) · [Licensing and credits](docs/licensing.md)
