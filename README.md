# Contour Track Painter

**[Download El Habal, Pánuco and Castle Creek for Windows](https://generaljudas.github.io/contour-track-painter/)**

Choose one download per stage. Keep existing copies with the tool that installed them.

- **Contour Setup** installs directly. Close the game and any launcher, review the changes and choose **Install stage**. Reopen Setup to update, repair or uninstall. Quick Drive is optional for recognized local stages.
- **ACRLauncher Edition** is for drivers who use VictorLab75’s ACR Launcher. Close the game, run the download, choose **Create launcher ZIP**, then **Show ZIP**. Select the packed ZIP in **Install mods…**, choose **Install**, then **Launch**. Keep the ZIP private. Manage this copy in ACR Launcher.

Find your stage in **offline Free Practice → Change Rally Stage → Contour Stages → Forward**. Both downloads include Stage Doctor and require Steam build **26756580**. These are unsigned community betas. [Installation and troubleshooting](https://generaljudas.github.io/contour-track-painter/#install) · [Source and checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/stages-2026.12.19)

## Make and edit stages

Contour is a Windows app for making rally stages you can drive in **Assetto Corsa Rally**. A stage is a timed drive from one place to another. Open a finished stage, decorate a copy, or bring an elevation map of a real place and choose your own road. You can make and install the stage in Contour without programming or 3D modeling.

**Desert and Greece-style gravel are the styles we’ve tested.** Pavement, forests and other landscape styles are still rough and planned for future development. Custom stages are for offline driving.

![Contour Track Painter showing a gravel road in the editor](docs/images/contour-editor.png)

**Updating to 0.3.7?** Save your draft, reopen Contour and click **Update available** next to the logo. Open a painting and choose **Contour Wizard**. In 0.3.7 select **My version**. In the development build chat opens directly, with the free Halfway example under **•••**. Describe an editor change, test it on a practice road and propose it for everyone without a GitHub account. Your workspace and shortcuts stay in place. [Update instructions](docs/getting-started.md#update-contour)

## Try your first stage

You’ll need a Windows PC and a Steam copy of Assetto Corsa Rally on build **26756580**.

1. Download the **0.3.7** Windows ZIP, extract the whole folder, and open **Contour.exe**. Follow the prompts to find your game and choose a folder for your projects. [Editor download and checksums](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.7)
2. Open **New Track → Showcase stages**, choose **El Habal – La Noria**, and click **Build & Install**. Contour prepares a 6.20 km gravel stage from your game files. Review the file list, close Assetto Corsa Rally, and click **Install this draft**.
3. For new stages installed from the editor, look under **Wales** in Free Practice. Downloaded stages use **Contour Stages**. If you use the optional Quick Drive launcher, choose **Local stages** there. [Setup and driving guide](docs/getting-started.md)

Try **Pánuco – Copala** for a longer run or **FENCING/CONES TEST** for a quick test. To edit a showcase, choose **Open editable copy**. Choose **Testing Area** to practise placing scenery on a short stretch of gravel. [Showcases and recovery](docs/beta.md)

## Make a stage from your own road

To create an imaginary gravel route, choose **New Track → Open Free Draw**, draw the plan, elevation and banking, and save the sketch. Back in Contour, choose **New Track → Import sketch**, open the JSON and give the new stage a name. Apply **Greece Style Fill** for vegetation and keep **Desert Dunes Fill** for the skyline. Save a named draft, then build and review the installation. The experimental editor keeps the authored cross sections and adds start and finish space. [Free Draw controls](experiments/free-draw/README.md)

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
