# Make a stage from your survey

Choose a road you’d like to drive in Assetto Corsa Rally. Bring a LiDAR ground file, which is a map of the ground’s height, and either trace the road on that map or follow a GPX route. Then review the road, dress it with scenery and build a timed stage in Contour.

Choose **New Track → Import LiDAR**. To try the editor before finding a survey, open an editable showcase or choose **Testing Area**. [Walkthrough for a first stage](getting-started.md)

New surveys start on gravel. [Contour 0.3.27](getting-started.md#choose-your-ecosystem) offers **Forest Gravel** and **Desert Gravel**. Forest Pavement remains a developer preview.

## Pick a road

1. In **New Track**, choose **Import LiDAR**. Open a ground GeoTIFF, matching neighbouring tiles together, or one LAS or LAZ point cloud file. Scroll to zoom and drag to pan across the shaded map. Empty areas have no usable height samples.
2. Click along a road in driving order. Drag points to refine them. If you have a GPX file for the road, click **Use a GPX track** and open it. Contour takes the route line from the GPX and height from the survey.
3. Check the box confirming the file shows LiDAR ground with elevations in metres. Adjust the 4.2 m starting width if needed. Under **Road fitting**, add credits or turn off **Follow flatter ground nearby**. Give Contour about 16 m of surveyed ground on each side of the road.
4. Choose **Review road**. The solid line shows the fitted road and the dashed line shows the original guide. Fitting can shift the road onto nearby flatter terrain. Zoom in at junctions, banks and hairpins to check the result. Choose **Adjust guide** to make changes.

### Refine a bend

The curved guide previews the road before terrain fitting. Zoom in to see the driving width and separate closely spaced points.

**Source preview after 0.3.27** · Choose **Contour Wizard → Choose GPX** to check a recording. A clean guide loads directly onto an empty map. If a guide already exists or the file needs attention, the Wizard offers a review first.

- Check the report for invalid coordinates, repeated points, separate recordings, missing heights or points beyond your survey. If the file contains only waypoints or cannot be read, export the original as a GPX track or route.
- Pick a section to see it in gold. Trimmed options use stretches where the initial guide has ground for 16 m on both sides. Separate segments stay separate. Choose **Apply** to use the preview or **Discard** to keep the guide. **Undo GPX** restores the previous guide. The source file stays untouched.
- Keep at least 80 m for a stage. Check **Review road** even if the initial guide looks clear. Fitting the road to the ground can shift it. If there’s a gap, adjust the guide or load neighbouring tiles.

The inspector can check up to 100,000 input points within 8 MB and show up to 20 alternatives. Each applied section still needs to meet the guide limits below.

**In 0.3.1 and later**, choose a tool above the map or use its shortcut. The tool stays active for repeated clicks. These tools work on both traced roads and GPX guides during **Choose a road**. From the review screen, choose **Adjust guide** to edit the points again.

| Tool | Shortcut | What to do |
| --- | --- | --- |
| Create | **1** or **Esc** | Click to extend the end of the road. |
| Insert | **2** | Click the curve between points. Drag the new point to reshape the bend. Inserting alone keeps the curve unchanged. |
| Delete | **3** | Hover over a point until it turns red, then click it. The curve updates immediately. Drag to pan safely. |
| Undo | **Ctrl+Z** or **Backspace** | Restore a deleted point and the previous curve, undo a move or remove the last added point. |

In **0.3.0**, choose **Insert point** for each insertion. The next click extends the route. You can undo the last edit, but deleting an arbitrary point requires the newer tools.

- **Drag radius** sets how far along the guide a move pulls nearby points. Start at 30 m. Reduce it to refine a tight bend or increase it to spread a change across more points. The two ends stay fixed unless you drag them directly.
- **Inspect bends** zooms to flagged sections. Green marks steady sections, yellow marks abrupt changes in curvature, and red marks possible kinks, tight inside edges or overlaps. Click again to inspect the next area. Check both the guide and the fitted road. A smooth hairpin can stay green. These estimates help you spot problems before a drive.

### Check the direction of turns

Contour rotates the road so the starting straight points right in Plan. A right turn on the survey should still be a right turn when you follow the arrows. Version 0.3.0 corrects a reflection that swapped left and right on imported roads. Existing drafts keep their saved geometry and scenery. To correct an affected road, import the original survey again and save the new route separately. **Drive the other way** swaps the start and finish.

Thanks to Mxwaxx for reporting the mirrored road and suggesting point insertion, deletion and keyboard shortcuts.

## Choose what to drive

- **Trim the ends.** Drag **A** or **B** on the map or drag either end of the elevation profile. Enter exact distances from the original survey in **From** and **To** if you prefer. The selected stretch includes space to approach the start and slow down at the finish.
- **Choose a direction and scale.** Check **Drive the other way** to swap the ends. Scale changes the road width, length and elevation differences together. At **115%**, the default 4.2 m width becomes 4.83 m. You can change the visible gravel shoulders later.
- **Check the elevation profile.** Open a **Sharp dip** suggestion to compare the measured orange line with the proposed green line. Enable **Smooth this dip** if you want the suggested repair. Trimming away part of a repair removes it. Use the profile to review other steep spots and drive the resulting stage to see how it feels.
- In the source preview, choose **Stage style** and **Autofill & preview** to review the route in 3D or choose **Manual setup** to place assets yourself. In 0.3.27, choose **Open in Contour** to start painting. Finish any changes to the road during this step. Trimming or reshaping it later means creating a new route from the original survey or starter.

## Dress the road

1. **Choose the landscape.** In Contour 0.3.27, **Choose your ecosystem** opens after **Open in Contour**. Pick **Forest Gravel** or **Desert Gravel**, then **Keep painting** to review the result. Press **Ctrl+S** to save a named draft.
2. **Inspect the road.** Move or erase generated plants and add your own in **Plan** or **Driver view**. For Desert Dunes Fill, use **360° background → Skyline** to compare eight views from the same position. Available survey heights help shape nearby hills. The distant landscape is visual only.
3. **Check rally dressing.** Leave **Stage dressing** on **Automatic** or pick a density. Turn on **Show dressing** and move the **Driver view** slider to the approach and flying finish. Contour places an arch or a pair of boards when an arch cannot fit. Look for cones and warning or stop signs where there is room. On hillsides, check that spectators have suitable footing and a view of the road. With **Rally tape** enabled, Contour looks for room to separate crowds from the road and mark exposed edges and bends. An uphill crowd can have its own tape.
4. **Drive it.** Name and save your draft, then choose **Build & Install**. Review the file changes, close Assetto Corsa Rally, and install. Check the whole route offline for pace notes, timing, shoulders, seams, and replay views. Rebuild an earlier draft to pick up the new automatic layout. [Driving checks](beta.md#driving-acceptance)

## What opens

| Source | Current limits |
| --- | --- |
| Ground GeoTIFF | North-up, one elevation band, projected metres, spacing up to 10 m. Choose up to 32 aligned tiles on one grid. The combined bounding rectangle must fit 64 million samples. Missing cells stay empty. |
| LAS or LAZ | The map shows a shaded height grid. Stage creation uses non-withheld class 2 returns in a known metre projection with a GeoTIFF-compatible EPSG code. Grid spacing starts at 1 m and grows to fit the survey. Above 4 m, unknown or incompatible coordinates, or no ground classification, only an overview is offered. Without class 2, the overview uses the lowest returns. |
| GPX | One segment or route, 2 to 10,000 points, up to 8 MB, within the loaded projected survey. The guide must be continuous. |
| Marked road | 40 m to 29 km before fitting, at least 80 m after scaling and trimming. Sharp folds, crossings or missing ground can prevent creation. Both public ecosystems use gravel. |

Contour processes the survey on your PC. A shared draft carries the terrain it uses, file names, file checksums, credits and the route guide. Keep your own copy of the survey and its credits. Check permission to share the data and location before sending a draft. [Sharing projects](collaboration.md)

## Castle Creek, Arizona

The Castle Creek trial started with a 2 m USGS ground-elevation export and a GPX guide along Castle Hot Springs Road. The creator fitted and trimmed the road in Contour, widened it by scaling to 115%, applied Greece Style Fill and chose a desert skyline. The result is a 6.36 km timed stage with a 4.83 m driving width. A driver tested and accepted it in Assetto Corsa Rally. Castle Creek is a test example. The showcase picker offers El Habal, Pánuco and FENCING/CONES TEST. [USGS elevation data](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [OpenStreetMap credits](https://www.openstreetmap.org/copyright)

## Kuri Bush, New Zealand

The [Kuri Bush desert study](kuri-bush-desert.md) follows a 15.05 km gravel route across two LiDAR sheets. It shows how to crop the survey to fit the import limit, check a GPX guide at junctions and allow for timing and runoff.

## Report a problem

Note the Contour version, survey file type, game build, and what you clicked before the problem appeared. For an issue on the road, include the driving direction and the distance into the stage. A screenshot of the guide, elevation profile or replay can help. Share survey files only if their terms allow it. [Report an issue](https://github.com/generaljudas/contour-track-painter/issues/new/choose)
