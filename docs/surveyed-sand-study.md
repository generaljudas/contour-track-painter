# Surveyed sand and the outer foliage band

## Accepted appearance

Use the Gold Hill 69 m test and the 1.31 km Free Draw Hairpin as visual references for Imperial Dunes. The Hairpin driver liked the curved ripples around the turn. Keep those arcs, the enlarged survey, the gradual gravel and sand transition, the grass clusters and the gradual falloff into open sand. The remaining report concerned dark marks on distant crests and at the foot of the steep return.

* The terrain and material code at `4d7c59c` uses the verified Imperial survey at 3.2× in all axes, a 90 m terrain join, an 11 m bank continuation and a single sand material. Soil blends to gold over 42 m. Grain and wind ripples fade with distance, reaching smooth sand by 265 m. Keep the survey normals at the rim. The separate pale transition material left a visible ring in low light.
* The Hairpin trial retained 92,406 saved placements, then added 12,924 generated instances in 484 separate cells. Starting at the editable edge, successive 9 m strips contained 6,881, 3,631, 2,055, 303, 47 and 7 additions. The road and painted ground sections were byte-identical to the preceding Hairpin installation. This is a local visual study on ACR build 26756580. The counts describe this route only.
* Compare the same camera poses in clear morning (08:05), noon (12:00) and evening (15:45) light. Inspect the start, both sides of the apex, the distant ridge on the right of the descent and the hollow behind the finish arch. The car stayed at the start for these camera checks. Verify streaming at speed, performance and wet weather separately.

## Reproduce the foliage in a build study

[The reference worker functions](../build/DuneFoliageStudy.py) preserve the original Hairpin experiment. The [automatic fade](continuous-ground.md#imperial-dunes) derives its layout from saved Greece foliage, so counts differ from this study. Run `python -B build/test_dune_foliage.py` to check the selection rule. For a local comparison in a Greece Soft Fill project with Imperial Dunes selected, use the following sequence.

1. Fit the Imperial terrain once with the final rim normals. Pass those local vertices and triangles into `encode(track, vertices, faces, fit, index_start, progress)` after the course markings. Set `index_start` to the next free cell index. Reuse the same terrain when writing the visual surface.
2. The helper extends a temporary ground sampler, runs Contour's seeded Greece Soft Fill and excludes existing editable ground. For trial parity it uses the closest of ten nearby edge segments and a 5–72.75 m centreline window. Retention follows one minus smoothstep over 54 m with seed 7471. Keep asset IDs and transforms from the generator and fit ground contact against the new mesh.
3. Append the returned records to generated streaming records and the cells to the package inputs. Keep the separate `dune-edge-` inventory out of the saved painting. Verify cell IDs and counts on readback. Reuse those cells for lighting changes. Refit on any change to the surface or autofill inputs.
4. Before exposing the outer band in the editor, respect the author's fill choice, test exact segment distances on long edges, and review tight switchbacks. The Hairpin start is 156 m higher than the finish just 100 m away in plan.

## Cliff exclusion

Greece Style Fill checks the first ground triangle beneath each final anchor, after dry grass replacement and section softening. Reject any face with a rise of at least one metre per horizontal metre (45°). Use the actual geometry because the lighting normals on steep sand deliberately soften the slope. For the outer band, run the seeded distance selection before this check to keep the remaining plants in place.

On the revision 92 Hairpin geometry the filter kept all 92,406 editable placements. It excluded 2,436 of the 12,924 outer placements, including all 2,111 above 60°. Regenerating from the original fitted survey reproduced the 10,488 surviving outer records exactly. The steepest remaining anchor measured 44.88°. The lighting comparisons below used the original foliage.

## Hairpin lighting comparisons on build 26756580

Revision 86 was the visual baseline. With clear weather and a fixed view of the descent at 15:45, the same mottled marks persisted after reducing the horizontal component of every sand normal to 6% (87), switching off ground shadow casting (88), removing baked sun references (89) and lowering the sky grid box (90). Moving the grid sideways by 10 km cleared the streaks (91), but made the grass too bright. The hollow still had its own dark patch.

Revision 92 keeps the baseline sun, ground shadows, survey geometry and vegetation. It changes two things for Imperial Dunes.

* In both Wales sky lights, shift the column height atlas bounds down 10 km to keep the borrowed level's baked sky occlusion off the desert. Leave the grid dimensions, texture references and light settings intact. Check the donor build, export classes, grid layout, texture paths and original bounds before writing. Verify all exports on readback. Repeating this operation must leave the package unchanged.
* Soften steep lighting normals locally with a smooth grade limit of 0.105. The effect starts at zero at the shared rim, reaches full strength at 10 m and fades from 42 to 105 m. Keep the original ripple coordinates. The shaded fold at the foot of the hill should remain visible.

The incremental study reused 2,582 packages and changed two. The production functions reproduced the installed main package and all 368,221 sand normals. Of those, 158,384 changed from the baseline. All other sand vertex fields stayed identical. The audit now requires `sand_lighting=2` for Imperial scenery reuse, so older projects refresh on the next cook.

The distant streaks were absent in the clear morning, noon and evening descent views. The concentrated black patch behind the finish arch softened to a crease. The slope still casts broad shade, and the vegetation keeps its shadows. These observations apply to the fixed Hairpin camera views above. Recheck other templates and game builds before extending the adjustment.
