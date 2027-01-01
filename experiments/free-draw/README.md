# Free Draw

Can someone invent a sequence of corners, change how it feels on a descent and get a continuous desert stage without finding a real road? Free Draw is a drawing experiment with an offline geometry check and a Contour editor import.

## Try it

Open [index.html](index.html) in a desktop browser from a local checkout. Keep the CSS and JavaScript files beside it. No server, game or survey is required.

In the [Contour source preview](../../docs/getting-started.md#start-a-road), **New Track → Free Draw → Open Free Draw** starts blank inside the app. Choose **Example** for the steps below. Name the stage, choose **Forest Gravel** or **Desert Gravel** and select **Autofill & preview**. Use **Manual setup** for hand placement. Ctrl+S saves a workspace sketch, Ctrl+Shift+S saves a copy and **Export JSON** downloads a file. The standalone page and Windows 0.3.27 use **Save sketch** and **Import sketch**. The import adds 40 m of approach and 25 m of braking road for short stages or 120 m for longer stages.

1. Start with the example. Drag the gold dot at the hairpin exit toward the entry. The radius shrinks and the slope stays at −12%. Undo restores the bend.
2. Choose **New sketch**. Click points for a smooth series of bends or draw a stroke. Choose **Add point** or press **2**, then click between points on the road. Press Esc to cancel. Inserting keeps the line unchanged until you reshape it. Drag white points to move them. Right-click a point to remove it. Zoom with the wheel, pan with Space + drag, Shift + drag or middle drag, or use **Fit** (Ctrl+0). Undo and redo keep the same map view.
   Choose **Pen** or press **P**. Click for a corner or drag as you place a point to set the curve. Drag a point to move it. Drag a blue handle to adjust the curve, or Alt-drag the handle to adjust one side independently. Alt-drag the point to draw a fresh pair of linked handles. Hold Shift while dragging a handle to snap to 45° increments. Ctrl-click the point for automatic smoothing. Esc cancels a drag or exits Pen. Save manually and reopen with a Pen-enabled version. Older builds ignore the handles.
3. After at least two points, set a radius and append a **Left** or **Right** hairpin. It turns 180° from the incoming direction. Continue from the exit by clicking the next point. Leave room for both lanes, shoulders and the run out of the corner.
4. In **Elevation**, type the **Start** and **Finish** heights in metres and choose **Set heights**. Click to add a crest or draw over part of the line. Drag a dot to change it. Right-click an interior dot to remove it.
5. Choose **Bank in 3D** above the map to lean the driving surface itself.
6. Move the slider along the route. The arrow, profile cursor and numeric readouts show the same location. Red on the map suggests an overlap or a tight inside edge. The actual terrain generator can shorten the inside verge.
7. On the standalone page, **Save sketch** or Ctrl+S requests a JSON download. Check that it finished before closing. **Open** reads that file locally. Undo and redo include changing sketches during this session. No autosave, Contour draft, installation or game assets are involved.

## Choose start and finish heights

Draw at least two points. In **Elevation** on the plan or **Edit elevation · 2D + 3D**, enter one or both heights in metres. You can use decimals and negative values. The difference and average grade update as you type. Choose **Set heights** or press **Enter**. **Esc** cancels the numbers you are typing. **Undo** restores both heights together. **Save sketch** includes a valid pending height edit.

On a road from 500 m to 400 m, a hill 12 m above the halfway baseline sits at 462 m. Set the finish to 450 m and that same hill sits at 487 m, still 12 m above the line. Each existing elevation point retains its rise or dip relative to the new line. Check the peak grade after a large change.

Reshaping or extending the plan now keeps those heights. You can still change them with the profile and 3D tools. **Set full slope** replaces the hills with a steady grade from the starting height and keeps that grade when the length changes. **Reset layer** on Elevation returns the road to zero height. These are sketch heights. The terrain check uses heights relative to the start.

## Draw elevation while looking down the road

Choose **Edit elevation · 2D + 3D** beside the grade controls. **Draw line** opens with the full stage in view. Hold the mouse down anywhere on the graph and draw from left to right. Go up for a climb and down for a descent. The forward view follows just behind the pen so you can see the stretch you just drew. The gold dot, distance and height track your pen. The dashed line shows the previous profile.

- Draw back over a section to correct it. Fast strokes fill in the gaps. The editor softens small mouse movements and blends the two ends into the surrounding road. Drawing over the start or finish changes that height. Use **Set heights** afterwards to fit the hills to exact endpoints.
- Release for one undoable change. **Esc** during a stroke restores the road and camera. Click without dragging to jump to a bend. Scroll up over either elevation graph to zoom around the pointer, or select a distance in **View**. At **2 m** you can inspect a short bump. The vertical axis fits the visible road heights. Scroll down or choose **Full stage** to zoom out.
- Choose **Sculpt** to hold the camera still. Pull the green line up or down to make a local crest or dip. **Brush width** sets the length of the gold band. Outside that band the road stays at its original height. Drag in empty space to move the camera.

## Draw slope or banking while moving

Choose **Bank in 3D** above the map or enter the split view. Release the mouse and press **E** or **B** to switch tools at your current speed.

- **Elevation (E)** also lets you draw the slope by dragging in the upper 3D view. Drag up to climb or down to descend. A 48-pixel upward drag takes the example from 12% downhill to level. Hold the mouse at the new position to continue the slope. Ease the mouse back through level to draw a crest. Use the live side view to check the result. The target range is 50% downhill to 50% uphill.
- **Banking (B)** tilts the road across its width. Drag either end of the gold bar up or down, or drag horizontally anywhere in the view to lean toward the mouse. The dashed line stays level. The limit is 45° each way. Long sideways drags increase sensitivity.
- **Level here** flattens the selected slope or bank around the camera. Both 3D tools blend into the surrounding road. Drawing a climb in 3D raises the rest of the route by the height gained. Descents lower it. These passes keep the start height fixed even in reverse.

Tap **W** to go faster or hold it to accelerate. Release to cruise. **S** slows you down and continues into reverse. Hold **Shift** to travel five times faster in either direction. **Space** stops instantly. The slider lets you jump to a bend. The camera keeps looking toward the finish when you reverse.

Keep the mouse down while moving to draw continuously. Release to finish one undoable pass. **Esc** during a drag cancels that pass and stops travel. **Plan** returns to the map. Use **Save sketch** to keep your changes.

The camera follows part of the road pitch and keeps a level roll. The angle describes the road surface. There is no suspension or car physics simulation. Shoulder shapes, wheel tracks, markers and sky are illustrative. Speed uses horizontal distance. Extreme banking and slope transitions need driving tests.

Both tools sample at most 2 m apart with a blend of roughly 18 m on each side. Elevation passes integrate the change in grade with distance. The optional third number on an elevation point stores the derivative with respect to route fraction, preserving the existing curves at a split. Earlier sketches open unchanged. Use this version to reopen new passes, stronger banks and sketches up to 2 MB.

## How the experiment works

The source is a local metre drawing with no geographic claim. A fabricated GeoTIFF would require a false survey declaration and introduce another terrain fit that could change the drawn line. Instead, the probe meets the existing builder at [build_scene](../../app/engine/tools/lidar_scene.py). It accepts centre points, physical widths and ordered lateral heights. The guided LiDAR workflow and its validation remain unchanged.

- Plan coordinates increase right and down. Ordinary segments use cubic Hermite interpolation with a shared tangent direction. A hairpin stores its side and radius. Its samples lie on a semicircle with tangent entry and exit. The mesh connects these with short chords.
- Layers use fractions of cumulative plan distance. Elevation keys use metres per kilometre. By default a constant grade survives changes in route length. **Set heights** records the reference length in `heightLength` so the sketch can rescale the keys and their tangents when the plan changes. **Set full slope** after this sets `keepGrade` and anchors only the starting height. Older sketches retain their original behavior. Reopen height-adjusted sketches with this version. Width is in metres. Camber is percentage rise toward driver right. The two roadside slopes rise outward independently after a nominal 0.9 m shoulder. Profile curves flatten at extrema.
- This choice stretches every profile when extending the route. A widening can move off its intended corner. Try pinning local keys to a bend in a later experiment while keeping a full-route grade independent. Another useful layer would control shoulder width and the distance to the bank, allowing a narrow ledge or a broad escape area with the same driving width.
- The geometry check samples across ±16 m every 25 cm. The engine uses seven road columns and limits each verge near other bends. [Desert Dunes Fill](../../app/dune_surround.py) triangulates the exterior from that boundary. The browser illustration is schematic. The real 360° mesh is generated by the Python check.

## Reproduce the checks

Use [the development dependencies](../../docs/development.md) from the repository root. Omit the file argument to run the included example.

```sh
node --test experiments/free-draw/test.mjs
python -B experiments/free-draw/check.py
python -B experiments/free-draw/check.py path/to/Contour-sketch.json
python -B build/OfflineChecks.py
```

The probe uses a temporary workspace with no game. It compares lane widths, centre heights and wheel camber to the drawing, and checks coverage, seams and normals. The browser flags some problem areas early. The checker requires at least 80 m and can reject a sketch, including intersecting or folded roads. Neither check proves driveability. The 30% peak grade hint is advisory. Very short transitions can still be severe. No bridges or stacked roads.

The example produced 913 sections, 1,299.14 m in plan, 1,308.46 m in 3D and 155.90 m of descent. The 24 m right hairpin widens from 5.5 m to 8 m. The driving mesh had 10,944 faces. The non-colliding surround joined 1,860 edges with zero open seams. A second sketch drawn and reopened in the browser produced 492.53 m in 3D, 58.68 m of descent and 728 joined edges with zero open seams.

## Further work

An imported sketch has its own identity and saved source recipe, and follows the existing Contour manual save and reviewed installation workflow. A local native build of the example verified physical road geometry, timing, replay cameras, pace notes, desert seams and managed installation. Test the driving experience offline, especially at the tightest inside verge and under braking over a crest. Anchoring painted objects across later road edits remains future work.
