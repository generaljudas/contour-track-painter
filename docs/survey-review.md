# Make a stage from your survey

Choose a road you’d like to drive in Assetto Corsa Rally. Bring a LiDAR ground file, which is a map of the ground’s height, and find a possible road, draw one on the map or follow a GPX route. Then review the road, dress it with scenery and build a timed stage in Contour.

Choose **New Track → LiDAR survey → Import LiDAR**. To try the editor before finding a survey, open an editable showcase or choose **Testing Area**. [Walkthrough for a first stage](getting-started.md)

New surveys start on gravel. [Choose a landscape](getting-started.md#choose-your-ecosystem) for your route. Forest Pavement remains a developer preview.

## Pick a road

If you have a whole valley to choose from, [explore the survey](#explore-a-large-survey). If you already know the road, [draw a guide or mark its ends](#draw-or-find-a-line).

1. In **New Track → LiDAR survey**, choose **Import LiDAR**. Open a ground GeoTIFF or a LAS or LAZ point cloud. You can select compatible neighbouring tiles together. Scroll to zoom and drag to pan across the shaded map. Empty areas have no usable height samples.
2. Click along a road in driving order. Drag points to refine them. If you have a GPX file for the road, click **Use a GPX track** and open it. Contour takes the route line from the GPX and height from the survey.
3. Check the box confirming the file shows LiDAR ground with elevations in metres. Adjust the 4.2 m starting width if needed. Under **Road fitting**, add credits or turn off **Follow flatter ground nearby**. Give Contour about 16 m of surveyed ground on each side of the road.
4. Choose **Review road**. The solid line shows the fitted road and the dashed line shows the original guide. Fitting can shift the road onto nearby flatter terrain. Zoom in at junctions, banks and hairpins to check the result. Choose **Adjust guide** to make changes.

## Explore a large survey

Choose **New Track → LiDAR survey → Import LiDAR**. Open a bare-earth map of the forest, or select neighbouring survey tiles together in the picker. A large survey opens on **Explore the survey**. A smaller one goes straight to [Choose a road](#draw-or-find-a-line).

- **I don’t know where to start.** Choose **Find roads in view** (**F**). Contour checks up to six areas in one pass. Open a numbered gold line as soon as it appears. Stop searching to keep the results so far. Search again for more, or zoom and pan to another valley. Click off the lines to focus on the outlined box. Clear the selection to search across the view again.
- **I see a road I want.** Scroll to zoom. The scale shows ground distance. Choose **Pick start and finish** (**P**). Click the start, then the finish, and choose **Follow road from A to B**. You can also trace from A alone. Drag either mark to correct it. Marking two places on one suggested line keeps the stretch between them in click order.
- **I want a downhill run.** Ask **Contour Wizard** “Which road drops the most?” or “Show me the first one backwards.” The comparison uses the difference between the ends. Check for climbs along the way in **Review road**.
- **I want to draw or bring a GPX.** Select a spot and choose **Open area to draw**. With marks in place, **Open area with marks** starts the guide there. For a longer GPX, use **Open full grid for drawing or GPX** if offered.
- **I changed my mind.** Use **Whole survey** to explore again. The current guide is green. **Back to survey** cancels a suggestion. **Return to my line** brings back your work. Replacing the guide with a different area discards that area’s edit history. Close the survey only when you are finished. Results and uncommitted guides last for this session.

### How much ground fits?

There is no single cut-off in megabytes. A compressed file can describe a much larger map than its file size suggests. Use the [provider’s ground models or classified points](https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-deliverables). Choose **one** of the following groups.

| Input | What the local browser can use |
| --- | --- |
| One to 32 ground GeoTIFFs | One north-up elevation band on aligned projected metre grids. Use the same spacing, coordinate system and height reference. Standard uncompressed, LZW, Deflate and PackBits layouts are supported. Separate masks, unsupported encodings or very large compressed strips may need re-export as tiled ground with NoData values. |
| One to 32 LAS or LAZ files | Compatible projected metre coordinates with non-withheld class 2 ground points. Choose adjacent tiles without overlapping scans. The initial scan reads the points in batches and can take time. Widely scattered points may require repeated reads. |

The overview normally appears above 16 km² of bounding area, above 64 million grid cells or with several point clouds. A map thumbnail and zoomed patches are for navigation. Missing terrain stays blank. Scattered cloud points can delay detail until you open an area. The original measurements supply the road.

One detailed box holds up to **16 million native cells**. A 1 m grid can fit a square about 4 km on a side. The usual search box is about 2.1 km on a side and includes room for bends. The search may need a smaller box if the marks are far apart. Zoom in or move the ends closer. The existing limits on direct imports and conversions still apply.

## Draw or find a line

On **Choose a road**, leave the map empty to **Find a road** in the current view, click a start to **Trace from here**, or click two ends to **Follow road between points**. With more points, **Follow my line** looks near your guide. Press **F** for the current search. Add a point at a fork to indicate which branch to use.

Contour looks for a continuous, relatively smooth strip set into the surrounding terrain on grids of 2 m or finer. Flat fields can have too little contrast. Ditches and trails can look like roads. Check the suggested shape, especially at forks and the ends. Contour can miss a real road or follow the wrong one. If there is no match, try a closer view, adjust the marks, or draw the road. For sparse classified points, **Preview 2 m ground** can compare results for the same area before you change grids.

Drag **A** or **B** along a gold preview to shorten it. Keep at least 80 m. Check the new length and elevation change. **Restore both ends** undoes the cut. **Next road** compares another option if available. Choose **Use this line** to edit, or **Cancel** to keep the earlier guide. For a road already in the same editing area, **Undo trace** restores the previous guide.

| Action | How to do it |
| --- | --- |
| Draw (**1**) | Click a few points, or hold the left button and sketch loosely. Release to smooth the stroke. Start at the orange end to continue. |
| Adjust (**2**) | Drag any part of the line or a point. Click to add a handle without changing the curve. Auto spreads larger corrections farther along the road. Use a small **Drag radius** for a local correction. |
| Delete (**3**) | Click the point you want to remove. |
| Pan (**4**) | Drag to move the map. You can also right-drag or hold Space on the map. Scroll to zoom. |
| Undo or redo | **Ctrl+Z** undoes a whole stroke, trace or correction. **Ctrl+Y** or **Ctrl+Shift+Z** restores it. **Esc** cancels the current drag or preview. |

Click a missing-ground, overlap or slope warning to see where it occurs. Confirm the terrain and metre heights, then choose **Review road**. **Follow flatter ground nearby** starts off in this preview so the fit keeps your chosen line. You can enable it under **Road fitting**. **Adjust guide** returns to the map.

## Get help with GPX and terrain

In **New Track → LiDAR survey**, choose **Ask about files** if you’re unsure what to open. You can also go straight to **Import LiDAR**. Contour Wizard opens automatically if the ground needs attention.

The survey Wizard runs on this PC. It checks the files you select in the picker. A conversion makes a temporary copy for this review. Closing the review drops it. If you create a stage, the stage keeps its sampled terrain and source details. The original files stay untouched. Keep your own copies and check the provider’s usage terms before sharing.

### When the ground looks wrong

| Try asking | What to check |
| --- | --- |
| “I only have a GPX. What else do I need?” | Get a LiDAR bare-earth terrain model covering the road and its surroundings. Look for a DTM or bare-earth DEM. A surface model (DSM) can include roofs or trees. Extract ZIP downloads first. |
| “Why is my map blank?” | A geographic grid uses angles. A rotated grid or one measured in feet also needs preparation. With a recognised projection, the Wizard can preview a north-up metre grid. Check the target EPSG code, spacing, height range and empty cells. |
| “The road is about three times too steep.” | Check the provider’s **vertical** units, which can differ from the map units. For unlabelled heights, say “Heights in international feet”, “US survey feet” or “Heights in metres”. If already on the right map grid, a height correction keeps the guide in place. |
| “Why is there a huge cliff?” | A missing-data marker such as −9999 can be mistaken for elevation. If the Wizard spots a suspect extreme, check it against the provider’s NoData value before choosing **Leave empty**. Real negative terrain heights are possible. |
| “Why are there holes in this LAZ?” | Check the number of usable ground returns. Contour excludes withheld points and uses class 2 for bare earth. A sparse cloud can leave holes even when a processed DTM covers the area. Without usable class 2 points the overview cannot establish a ground surface. |
| “My tiles don’t join.” | Use one survey delivery with the same projection, grid spacing, alignment, height units and vertical reference. Where measured heights overlap, they must agree within 1 cm. An uncovered strip stays empty. |
| “Why does the road dip at a bridge?” | A bare-earth survey may omit the bridge deck. The GPX gives the line and cannot supply missing road surfaces. Inspect the fitted profile and choose a different stretch if needed. |

For sparse LAS or LAZ coverage, try **“Preview a 2 m grid”**, then **“Measured points only”**. The Wizard groups the original class 2 points into cells again. Larger cells can reduce tiny gaps and also smooth out ditches, ridges and banks. The preview compares the longest covered GPX section with the current grid and checks your edited line separately. The road still needs a final fit.

- The normal grid uses the mean of measured ground points in each cell. It estimates a missing cell only if at least three of its four immediate neighbours contain measured ground.
- **Measured points only** leaves every cell without a ground return empty. The road still samples between grid heights. This setting changes how Contour builds the grid.
- Choose the original spacing or a larger whole number up to 4 m. Ask to **“Restore the default grid”** for the original spacing and estimation setting. The guide and its undo history stay at the same map locations. If a point would fall off the new grid, keep the finer spacing.

Choose **Use this ground** only after reviewing the preview. **Discard** or **Choose another ground file** leaves the proposed copy unused. Confirm the source really is LiDAR ground with elevations in metres before reviewing a road. The Wizard cannot establish the origin of a raster, guess an unknown projection, reconcile different height datums or classify unlabelled returns.

Single-raster conversions accept up to 8 million cells at both input and output. Conversions can read labelled scale, offset and height units, rotate a supported 2D grid or project a supported geographic or feet-based source onto a local metre grid. For an unlabelled height correction on a loaded source, use a single known grid up to 8 million cells. The normal 64 million cell limit still applies to aligned native tiles. Multiple tiles needing conversion should be exported on one common metre grid first.

### Check a GPX against the map

1. Choose **Use a GPX track** or **Contour Wizard → Choose GPX**. A clean track loads onto an empty map. An existing guide stays in place until you apply a replacement. Contour reads tracks and routes. Export a track if the file contains only individual waypoints.
2. Ask **“Show me where the gap is”**. The red pin marks the first problem on the gold preview. Distances follow that section in recording order. The 16 m either side of the centreline includes terrain around the road, even on a narrow stage. A possible overlap means two stretches approach within one driving width. Check for return legs, loops and crossings.
3. Try **“Keep the bit before the hole”**, **“What about the other side?”** or **“Show the longest covered section”**. Use a section number for the numbered list or a recording number for the original GPX order. The checker keeps gaps and separate recordings apart. Previews are checked again after trimming.
4. Choose **Apply** or **Discard**. **Undo GPX** restores the previous line. For a known horizontal offset, try **“Move the GPX 4 m east”**, then **“Actually 2.5 m”** or **“The other way”**. This moves the entire active guide on the map grid. For one bend, drag its points instead.
5. After editing, ask **“Check my current line”**. Then choose **Review road**. Following nearby flatter ground may move a covered guide onto a gap or onto the wrong road. Try **Adjust guide → Road fitting** and turn off **Follow flatter ground nearby** to compare the original line. Leave at least 80 m for the stage.

The inspector accepts up to 100,000 points within 8 MB and lists up to 20 choices. Each applied guide still needs 2 to 10,000 points. It removes consecutive repeats within 5 cm. If a recording is too dense, a reduced preview must keep both ends and stay within 25 cm at the recorded fixes. Otherwise the Wizard splits the guide. It offers reversed latitude and longitude fields only when no original fix lies inside, at least 80% of reversed fixes land on measured ground and a section reaches 80 m. Check that preview carefully.

The checks follow the [GPX track and segment definitions](https://www.topografix.com/gpx/1/1/), [USGS point classes](https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-tables), [GeoTIFF coordinate conventions](https://docs.ogc.org/is/19-008r4/19-008r4.html), [GDAL’s NoData metadata](https://gdal.org/en/stable/drivers/raster/gtiff.html) and [NIST linear units](https://www.nist.gov/pml/us-surveyfoot/revised-unit-conversion-factors). The size, clearance and preview thresholds above are Contour’s own limits.

### Refine a bend

The curved guide previews the road before terrain fitting. Zoom in to see the driving width and separate closely spaced points.

Choose a tool above the map or use its shortcut. The tool stays active for repeated clicks. These tools work on both traced roads and GPX guides during **Choose a road**. From the review screen, choose **Adjust guide** to edit the points again.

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
- Choose **Stage style** and **Autofill & preview** to review the route in 3D or choose **Manual setup** to place assets yourself. Finish any changes to the road during this step. Trimming or reshaping it later means creating a new route from the original survey or starter.

## Dress the road

1. **Choose the landscape.** Use [Autofill](getting-started.md#choose-your-ecosystem) to pick a preset and inspect the result. Press **Ctrl+S** to save a named draft.
2. **Inspect the road.** Move or erase generated plants and add your own in **Plan** or **Driver view**. For Desert Dunes Fill, use **360° background → Skyline** to compare eight views from the same position. Available survey heights help shape nearby hills. The distant landscape is visual only.
3. **Check rally dressing.** Leave **Stage dressing** on **Automatic** or pick a density. Turn on **Show dressing** and move the **Driver view** slider to the approach and flying finish. Contour places an arch or a pair of boards when an arch cannot fit. Look for cones and warning or stop signs where there is room. On hillsides, check that spectators have suitable footing and a view of the road. With **Rally tape** enabled, Contour looks for room to separate crowds from the road and mark exposed edges and bends. An uphill crowd can have its own tape.
4. **Drive it.** Name and save your draft, then choose **Build & Install**. Review the file changes, close Assetto Corsa Rally, and install. Check the whole route offline for pace notes, timing, shoulders, seams, and replay views. Rebuild an earlier draft to pick up the new automatic layout. [Driving checks](beta.md#driving-acceptance)

## What opens

These limits apply when opening a full grid or using a single guide. For larger surveys, see [how much ground fits](#how-much-ground-fits). For a GPX with multiple recordings, [choose a continuous section](#check-a-gpx-against-the-map).

| Source | Full import limits |
| --- | --- |
| Ground GeoTIFF | North-up, one elevation band, projected metres, spacing up to 10 m. Choose up to 32 aligned tiles on one grid. The combined bounding rectangle must fit 64 million samples. Missing cells stay empty. |
| LAS or LAZ | The map shows a shaded height grid. Stage creation uses non-withheld class 2 returns in a known metre projection with a GeoTIFF-compatible EPSG code. Grid spacing starts at 1 m and grows to fit the survey. Above 4 m, unknown or incompatible coordinates, or no ground classification, only an overview is offered. Without class 2, the overview uses the lowest returns. |
| GPX | One segment or route, 2 to 10,000 points, up to 8 MB, within the loaded projected survey. The guide must be continuous. |
| Marked road | 40 m to 29 km before fitting, at least 80 m after scaling and trimming. Sharp folds, crossings or missing ground can prevent creation. Both public ecosystems use gravel. |

Contour processes the survey on your PC. A shared draft carries the terrain it uses, file names, checksums, credits and the route guide. A selected area records a checksum of the chosen ground grid and the input file names. Keep your own copy of the survey and its credits. Check permission to share the data and location before sending a draft. [Sharing projects](collaboration.md)

## Castle Creek, Arizona

The Castle Creek trial started with a 2 m USGS ground-elevation export and a GPX guide along Castle Hot Springs Road. The creator fitted and trimmed the road in Contour, widened it by scaling to 115%, applied Greece Style Fill and chose a desert skyline. The result is a 6.36 km timed stage with a 4.83 m driving width. A driver tested and accepted it in Assetto Corsa Rally. Castle Creek is a test example. The showcase picker offers El Habal, Pánuco and FENCING/CONES TEST. [USGS elevation data](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services) · [OpenStreetMap credits](https://www.openstreetmap.org/copyright)

## Report a problem

Note the Contour version, survey file type, game build, and what you clicked before the problem appeared. For an issue on the road, include the driving direction and the distance into the stage. A screenshot of the guide, elevation profile or replay can help. Share survey files only if their terms allow it. [Report an issue](https://github.com/generaljudas/contour-track-painter/issues/new/choose)
