# Contour Track Painter

**Just want to drive? [Download Pánuco – Copala Forward for Windows](https://generaljudas.github.io/contour-track-painter/)**

**Find your stage in offline Free Practice → Change Rally Stage → Contour Stages.** If you already drive it under Wales, open the new download and choose **Update stage**. No need to uninstall first.

**First install with ACR Launcher?** [Download Pánuco ACRLauncher Edition 1.0.13.7](https://github.com/generaljudas/contour-track-painter/releases/download/stages-2026.12.16/Contour-Panuco-Forward-ACRLauncher-Edition.exe). Close the game, select **Create launcher ZIP** and then **Show ZIP**. Drag the selected ZIP into ACR Launcher, install the single mod and choose **Launch**. Manage and remove it in the launcher. Keep the generated ZIP private. Install only one edition.

[Download Standard Setup for Pánuco – Copala Forward](https://github.com/generaljudas/contour-track-painter/releases/download/stages-2026.12.15/Contour-Panuco-Forward-Setup.exe). El Habal and Castle Creek downloads are paused while we test installer compatibility.

Pánuco Setup 1.0.12.7 reads supported Oodle-compressed stage menu tables. Setup supports Steam build **26756580**. Close ACR and ACR Launcher, then run one installer at a time. These unsigned community betas include Stage Doctor. No editor or GitHub account required. [Install, repair and uninstall](https://generaljudas.github.io/contour-track-painter/#install)

**Already installed through Standard Setup with VictorLab75’s ACR Launcher?** Leave other mods in place. After Setup finishes, reopen the launcher and choose **Launch** to update the stage list. If a stage is missing, close both apps, reopen the installer and select **Stage Doctor → Copy report**. [Launcher help](https://generaljudas.github.io/contour-track-painter/#launcher)

## Make and edit stages

Contour is a Windows app for making rally stages you can drive in **Assetto Corsa Rally**. A stage is a timed drive from one place to another. Open a finished stage, decorate a copy, or bring an elevation map of a real place and choose your own road. You can make and install the stage in Contour without programming or 3D modeling.

**Desert and Greece-style gravel are the styles we’ve tested.** Pavement, forests and other landscape styles are still rough and planned for future development. Custom stages are for offline driving.

![Contour Track Painter showing a gravel road in the editor](docs/images/contour-editor.png)

**Updating from 0.3.1, 0.3.0 or beta.7?** Save your draft, reopen Contour and click **Update available** next to the logo. Version 0.3.2 brings the gold mountain from the stage download page to the editor and Windows icon. Your workspace and shortcuts stay in place. [Update instructions](docs/getting-started.md#update-contour)

## Try your first stage

You’ll need a Windows PC and a Steam copy of Assetto Corsa Rally on build **26756580**.

1. Download the **0.3.2** Windows ZIP, extract the whole folder, and open **Contour.exe**. Follow the prompts to find your game and choose a folder for your projects. [Editor download and checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.2)
2. Open **New Track → Showcase stages**, choose **El Habal – La Noria**, and click **Build & Install**. Contour prepares a 6.20 km gravel stage from your game files. Review the file list, close Assetto Corsa Rally, and click **Install this draft**.
3. For new stages installed from the editor, look under **Wales** in Free Practice. Downloaded stages use **Contour Stages**. If you use the optional Quick Drive launcher, choose **Local stages** there. [Setup and driving guide](docs/getting-started.md)

Try **Pánuco – Copala** for a longer run or **FENCING/CONES TEST** for a quick test. To edit a showcase, choose **Open editable copy**. Choose **Testing Area** to practise placing scenery on a short stretch of gravel. [Showcases and recovery](docs/beta.md)

## Make a stage from your own road

1. **Pick a road.** Open **New Track → Import LiDAR** and load a supported ground survey. It gives Contour the heights that shape the terrain. Trace the road on the map or use an optional GPX file as a guide. Contour can fit the line to nearby flatter ground. [Files you can use](docs/survey-review.md#what-opens)
2. **Shape the drive.** Mark the part you want to drive, pick a direction, and adjust its scale. Check the height profile for steep spots or dips.
3. **Make it look like a stage.** Use **Greece Style Fill** to add editable plants and **Desert Dunes Fill** to choose a skyline. Inspect the road in **Driver view**, paint details if you like, and turn on **Show dressing** to see where Contour plans to put event signs, tape, and people.
4. **Save, build, and drive.** Name your draft and save it. **Build & Install** prepares the road, timing, pace notes, scenery, and replay cameras. Review the installation, close the game, and install. Use your first drive to check the whole route. [Survey walkthrough and driving checks](docs/survey-review.md)

**Castle Creek, Arizona** is an example of building a stage from a new survey. The creator used a 2 m USGS ground elevation export and a GPX guide to make a 6.36 km gravel stage entirely through the Survey Lab editor. A driver tested and accepted that original route in Assetto Corsa Rally. [What the Castle Creek test covered](docs/survey-review.md#castle-creek-arizona)

## Keep working on your stage

- **Save** updates your draft. **Save As** keeps a separate painting of the same route. Open **Drafts** to go back to a saved painting.
- **Share & Combine** lets friends paint the same road on their own PCs and combine their changes. [Team painting](docs/collaboration.md)
- **Loading photo** lets you choose a picture for your stage’s loading screen. [Loading photos](docs/loading-screens.md)
- **Quick Drive** can launch stages you’ve already installed. The optional Contour Stage Manager adds uninstall and recovery to Quick Drive. [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) · [Stage Manager setup](docs/beta.md#upgrade-remove-or-recover)

## For developers

Contour has a C# Windows host, a JavaScript editor in WebView2, and a Python worker. The worker fits the road from the survey, prepares scenery and timing, and packs the stage with resources from the user’s game. The build uses a saved copy of the draft. The installer applies the file changes the user reviewed and records them for recovery.

- [Set up the development environment, run tests, and build a Windows package](docs/development.md)
- [Architecture and source map](docs/architecture.md) · [Automation API](app/AUTOMATION.md) · [Roadmap](docs/roadmap.md)
- [Contribute a change](CONTRIBUTING.md) · [Report a problem](https://github.com/generaljudas/contour-track-painter/issues/new/choose)

Contour is an independent community project. Its original code and documentation use the MIT License. Survey data, game assets, and third-party components have their own terms. [License](LICENSE) · [Licensing and credits](docs/licensing.md)
