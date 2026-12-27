# Forest pavement rendering study

The [forest pavement writer](../app/forest_pavement.py) is a separate visual path for a fresh, unbanked Welsh Forest survey. It targets ACR Steam build 26756580. This study covers the rendered road and verge. Tyre contact, driving behaviour, guardrails and replay sight lines need their own checks.

## Reference and design

The [earlier pavement study](https://github.com/generaljudas/contour-track-painter/blob/experiment/pavement/docs/research-pavement.md) reported streaks on a trial that mapped the second texture pair across a whole repeat and held the fourth V constant. A Gates Pass test later showed visible wet polygons when adjacent triangles used separate weather settings. This experiment keeps one installed asphalt material across the lane. It never selects a wetness profile per face.

These reference measurements use the stock Munster 0201 road split. Its lane material is installed locally as `MI_MunsterAsphalt1`. The reference lane has five UV pairs. Contour's procedural mesh supports four. The following values describe input coordinates only. The cooked references do not establish which inputs the shader reads.

| Coordinate pair | Munster 0201 sample | Contour input |
| --- | --- | --- |
| First | U spans the lane, V changes by 0.256 per metre | U spans the measured lane, V changes by 0.25 per metre |
| Second | U spans 0.4937, V changes by 0.127 per metre | U spans 0.4937, V changes by 0.125 per metre |
| Third | Across and along gradients about 0.182 and 0.010 per metre | Offset from the bend-following path and distance along the survey |
| Fourth | Two transverse gradients of opposite sign, about 0.547 and 0.578 per metre | Two independent paths, with slopes of −0.54 and 0.565 across the road |
| Fifth | Approximately mirrored third pair | Unavailable on the procedural mesh |

Use original survey positions, widths and headings. Generate a smooth displacement from the 24 m heading change and stagger two wear paths. Snap their separation extrema to measured rows so a triangle cannot bridge an extremum with identical endpoint values. Keep the fourth pair unchanged when shifting origins, because both coordinates measure lateral offset.

## Shoulder and reflection trials

The first D2566 bake continued the asphalt edge material across the first 0.9 m shoulder and a further strip of verge. The Welsh soil maps select different layers in Munster's material. The in-game comparison showed a broad orange bank ending at a sharp green boundary. The asphalt was pale and the straight tyre marks were more prominent than on the Munster reference.

The current writer retains the original seven lane columns. On both sides, the first U restarts at zero and finishes the material transition within the existing shoulder. A typical 0.9 m shoulder reaches a little over half the blend by 0.5 m. The road never extends up the bank. The edge and the entire forest soil now share local control maps for the same Munster material family. Local sampling of several stock Munster texture headers showed a high blue channel on mask A and dominant green with some blue on mask B around tile 1005. The writer generates an original periodic field in those channels. It also adjusts the stage-local asphalt tint, tyre intensity and vertex-colour response. No donor terrain, route coordinates, lighting or game assets are stored in this repository.

The next dry comparison showed a continuous green bank and subtler tyre marks. It also exposed a pale stripe at the asphalt edge. In the Munster 0201 split, median alpha was about 48 next to the lane and 240 at the terrain edge. The first local implementation reduced that value across the whole shoulder when softening the tyre marks. The next iteration kept the lane value at the join, restored an outer alpha of 214–250 and reduced the external aggregate tint and specular response on a stage-local parent. The writer checks the parent references, public hashes and unchanged export bytes after relinking. The installed materials remain untouched.

After a wet run, the 818 m inspection shot revealed a transverse reflection seam across the bend. Projecting the station mesh through the recorded camera located a texture shift 863.78 m along the full survey, about 10 m ahead of that camera. The photographed diagonal tracked the projection within about eight pixels at 1920 × 1080. In the 86 m low shot, the next shift was about 36 m ahead, farther than the broad foreground reflection.

The original 16-repeat gravel period shifts the second layer by eight repeats. A fractional mask scale can expose a boundary even when the base textures agree. Munster's stored settings include a 0.04 wet mask V scale, 0.2 patch mask scale and 1.3 external trim tiling. Their exact compiled inputs remain unverified. The asphalt experiment therefore moves the origin by 100 fine repeats, 50 medium repeats and four slow repeats. Each of the three factors yields a whole number of periods for both fine and medium layers. The [gravel helper](../app/gravel_uv.py) still uses its original 16-repeat default and shifts all four V channels on gravel.

## Offline checks

Run the [synthetic tests](../app/test_forest_pavement.py) and [existing gravel tests](../app/test_continuous_ground.py) in the project's configured Python environment.

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s app -p test_forest_pavement.py
& .\.venv\Scripts\python.exe -B -m unittest discover -s app -p test_continuous_ground.py
```

The D2566 survey spans 2.046 km including the start and finish approaches. Checking the generated sections before packing gave the following results. A pair counts as collapsed when the smaller singular value of its gradient in 3D is below 0.000001 per metre. The half-precision check separately tests whether all three corners of a face acquired the same fine V.

| Surface | Triangles | Faces with any collapsed pair | Flat fine V after half conversion |
| --- | ---: | ---: | ---: |
| Lane | 30,600 | 0 | 0 |
| Shoulder and full edge fade | 10,200 | 0 | 0 |

An earlier projection left 24 lane faces with nearly collinear fourth coordinates and 12 cap faces at a single station. Snapping the extrema and keeping caps off the road material resolved those cases. The lane and shoulder agreed modulo whole repeats. All shared normal components agreed within 0.000000000001. The other 67,543 ground triangles, including the end caps, use planar forest soil. The in-memory package pass bound the three new local material instances to the asphalt drawing, edge strip and soil. It verified triangle positions, material references and unchanged nonvisual exports.

Reading the packaged D2566 painting confirmed that the five precision boundaries added 35 lane vertices and 20 shoulder vertices. No triangle was added. Simulating half-precision input produced exact repeat differences of 100, 50, 4 and 0 at all five shifts. The additional fine V coordinate error was zero at the median and 6.25 cm at worst. Nominal 80 cm steps mapped to 75–87.5 cm in that simulation. These are texture-coordinate differences. Road positions and the contact surface did not move.

## Render checks

Compare the same low, forward-facing and elevated [inspection cameras](../build/StageInspection/README.md) in clear weather at zero wetness and again with wet pavement. Check the first and last turns, both hairpins, sharp grade changes and any visible transitions between material sections. Look for streaks, discontinuities in the specular reflection, abrupt grass stripes, repeated tyre bands and cracks that stretch along the direction of travel. Confirm that painted wear follows the road in bends. Verify material response in a real drive before drawing conclusions about grip or wet-weather performance.

For D2566, use inspection marks 150, 550, 950, 1350 and 1750 m to look through the new boundaries. The route starts 40 m before timing. Compare the same 818 m view at 100% starting wetness to check the original seam.
