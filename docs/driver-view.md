# Driver view

Centre **Plan** on a bend and switch to **Driver view**. The camera starts 1.55 m above the nearest point on the road. Try **+6 m** to look over a hedge, then fly down to check the sightline. Switch back to Plan for a larger brush. Returning to Driver view without moving the map restores the camera.

Both views edit the same draft and share undo. **Save As** creates a separate draft for experiments. **Save** or **Ctrl+S** updates the current named draft. Flying around and changing tools do not save, build, install or launch ACR.

Use [**Show dressing**](getting-started.md#stage-dressing) to check clearance around spectators, marshals, tape and signs. The colored figures show positions at a reference height. You can still select and paint scenery through the guides. Click **Refresh** after editing to check whether the layout can stay in place.

**Source preview.** After **Autofill & preview**, the full-width **Simple** workspace shows the selected gravel and its 360° landscape. Forest Gravel uses Hafren gravel, mossy verges and distant spruce stands fitted to the same hills as the build. Those distant trees are read-only. The Free Draw camera and installed camber editor use simplified terrain and colours so you can see the editing guides. Driver view uses local meshes and textures with lightweight lighting. Check the finished lighting in ACR.

Choose **Advanced** to edit scenery. With the side panels visible, the object controls sit in the right inspector. **F** or **Expand** brings them onto the map. Choose **Stage** to find **Show dressing**. Use **Tools & keys** to see the current shortcuts. The [editor guide](getting-started.md#source-preview-controls) covers the workspace changes since 0.3.27.

In the current source preview, Driver view and the inspector share a mesh reader. The reader can recover the full shape of some landscape pieces with incomplete first triangle lists. Open the asset in the inspector for **Top down** or **From above** and check for a **Preview only** warning. This recovery does not change which meshes pass the native build checks.

## Controls

Since 0.3.1, Contour puts the same four tools above WASD in Plan and Driver view. Use **1** to paint, **2** to sample, **3** to erase and **4** to pan. In 0.3.0 use **B**, **I**, **X** and **H** in Driver view. Plan uses **E** for Erase. These older shortcuts still work.

| Action | Control |
| --- | --- |
| Look around | Hold the right mouse button and drag. With Pan (**4**), drag with the left button. |
| Fly | **W/S** forward and back, **A/D** sideways, **Q/E** down and up. Hold **Shift** for speed. The mouse wheel moves along the view direction. |
| Return to the road | **R** or **Road level** resets at the nearest station. Drag **Route position** to jump to another bend. |
| Hide or restore both side panels | **F** or **Expand** |
| Place an object | Choose a library asset and **Place** (**C** or **P**). Point at surveyed ground. Adjust rotation and size before clicking. Mint means ready and red means blocked. Click to place and select. Check **Keep placing** to repeat with the same settings. |
| Select | Use **Select** (**V**) and click a visible painted object. Hold **Shift** and click other objects to add them. **Shift-click** a selected object to remove it from the selection. The amber outline follows every selected object. Click empty ground or press **Esc** to clear the selection. A blocked edit turns red. |
| Move | Drag the object, or press **G** or **M** and click the new spot. You can rotate and resize before clicking. Arrow keys move a selection 10 cm relative to the camera, or 1 cm with **Shift**. |
| Rotate | **Shift** + left-drag horizontally on an already selected object, **Shift** + wheel, or **[** and **]**. A Shift-click without dragging toggles selection. |
| Resize | **Ctrl** + left-drag vertically, **Ctrl** + wheel, or **−** and **+**. Drag up to enlarge. Uniform scale runs from 5% to 1,000%. |
| Fine tune | Use the sliders or enter degrees and percentages directly, then press **Enter**. Keys, buttons and wheel steps change 5° or 5 percentage points. Hold **Shift** with the keys or buttons, or add **Alt** to a wheel gesture, for steps of 1. **Reset** restores 0° and 100%. |
| Duplicate | **Ctrl+D** copies the selected rotation and scale. Click to place the copy. |
| Cancel | **Esc** cancels an active drag, typed value, move or placement. With an idle selection it deselects. |
| Remove just that instance | **Remove** or **Delete** |
| Adjust the brush | Point at the canvas. **Ctrl+wheel** changes the Paint or Erase radius. **Alt+wheel** changes Paint density or coverage when available. |
| Undo or redo | **Ctrl+Z** to undo. **Ctrl+Shift+Z** or **Ctrl+Y** to redo. |

In the source preview, **Stage assets** shows foliage, props, power lines and any enabled stage dressing. Turn it off to inspect the road and painted ground, then turn it back on to edit scenery. The switch affects Plan and Driver and leaves saved placements unchanged. Multiple selections share the same move, rotate, scale, duplicate and remove controls. Rotation and scale act around the centre of the group, preserving its arrangement and the members' relative sizes and angles. Group rotation starts at 0° and scale at 100% when membership changes. A completed group edit takes one undo and undo restores the selection. If any member is blocked, the entire edit is cancelled. Groups containing a fixed event object have disabled transform controls until that member is deselected. Terrain materials use the ground brush. The original schematic remains available as a fallback on legacy routes or if WebGL 2 cannot start.

## Scenery distance

Start with **Auto**. It begins at full range, reduces distant detail during sustained slow frames and restores range as performance recovers. **Max** holds the longest range and keeps more small grass. **Near** uses the original distance limits. The view remembers your choice on this computer. These settings have no effect on the draft or the stage build.

| Scenery | Near | Maximum |
| --- | ---: | ---: |
| Structures | 195 m | 3 km |
| Trees | 155 m | 1.8 km |
| Bushes | 88 m | 1.1 km |
| Fences | 125 m | 750 m |
| Props | 130 m | 600 m |
| Spectators | 130 m | 420 m |
| Rocks | 48 m | 210 m |
| Grass | 38 m | 170 m |

These are upper limits. The renderer prioritises nearby objects, skips tiny details and limits the number of distant objects in dense scenes. It draws many distant models using small views of their meshes captured from several angles. The active object keeps its full preview mesh. Fly closer for accurate ground contact and placement.

## How to judge the preview

- Use this view to check spacing, scale, road clearance and whether one object hides another. It uses the LiDAR ground, the driving mesh, and readable mesh sections and colour textures from your installed catalog. The road texture width changes the verge treatment only.
- Nearby content loads in batches. Wait for **Loading** and **Fitting ground** to clear before judging contact. The placement ghost starts upright. After placement, supported roadside vegetation uses the build's slope and ground fitting. Hover over the status for warnings about unreadable models or textures.
- In the source preview, soft fixed lighting on roads and terrain makes slopes visible. Scenery retains its material colours. The preview casts no shadows. Haze starts beyond 100 m. This does not change lighting in ACR. Clouds, colour, foliage masks, ground blending and viewing distances are approximations. Some objects may show only their geometry or be missing. The preview shows the standard surround, including on routes with custom post-build scenery.
- ACR remains the reference for final appearance and for physics, collisions, streaming and driving. Generated spectators, crowd reactions, linked tape, gameplay marshals, the loading screen and replay playback require a built stage. Driver view edits the local draft.

## What would establish a match with ACR?

The missing piece is an ACR-side interface that can apply an unsaved change to a loaded offline world. A camera alone can only inspect the world already loaded. The smallest useful experiment would load one base stage, hold camera pose, field of view, weather and time constant, and add, move and remove a single marker by its draft ID. Compare each frame against the same saved revision built normally and viewed from that camera. Repeat with a slope-fitted plant, an alpha-masked tree and a road edge. A successful marker test would establish live transforms only. Terrain regeneration and streaming would need separate checks.
