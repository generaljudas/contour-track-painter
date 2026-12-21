# Surveyed sand and the outer foliage band

## Accepted appearance

Use the Gold Hill 69 m test and the 1.31 km Free Draw Hairpin as visual references for Imperial Dunes. The Hairpin driver liked the curved ripples around the turn. Keep those arcs, the enlarged survey, the gradual gravel and sand transition, the grass clusters and the gradual falloff into open sand. The remaining report concerned dark marks on distant crests and at the foot of the steep return.

* The terrain and material code at `4d7c59c` uses the verified Imperial survey at 3.2× in all axes, a 90 m terrain join, an 11 m bank continuation and a single sand material. Soil blends to gold over 42 m. Grain and wind ripples fade with distance, reaching smooth sand by 265 m. Keep the survey normals at the rim. The separate pale transition material left a visible ring in low light.
* The Hairpin trial retained 92,406 saved placements, then added 12,924 generated instances in 484 separate cells. Starting at the editable edge, successive 9 m strips contained 6,881, 3,631, 2,055, 303, 47 and 7 additions. The road and painted ground sections were byte-identical to the preceding Hairpin installation. This is a local visual study on ACR build 26756580. The counts describe this route only.
* Compare the same camera poses in clear morning (08:05), noon (12:00) and evening (15:45) light. Inspect the start, both sides of the apex, the distant ridge on the right of the descent and the hollow behind the finish arch. The car stayed at the start for these camera checks. Verify streaming at speed, performance and wet weather separately.

## Reproduce the foliage in a build study

[The reference worker functions](../build/DuneFoliageStudy.py) preserve the Hairpin recipe for integration. The public editor does not yet call this helper. Run `python -B build/test_dune_foliage.py` to check the selection rule. For a local comparison in a Greece Soft Fill project with Imperial Dunes selected, use the following sequence.

1. Fit the Imperial terrain once with the final rim normals. Pass those local vertices and triangles into `encode(track, vertices, faces, fit, index_start, progress)` after the course markings. Set `index_start` to the next free cell index. Reuse the same terrain when writing the visual surface.
2. The helper extends a temporary ground sampler, runs Contour's seeded Greece Soft Fill and excludes existing editable ground. For trial parity it uses the closest of ten nearby edge segments and a 5–72.75 m centreline window. Retention follows one minus smoothstep over 54 m with seed 7471. Keep asset IDs and transforms from the generator and fit ground contact against the new mesh.
3. Append the returned records to generated streaming records and the cells to the package inputs. Keep the separate `dune-edge-` inventory out of the saved painting. Verify cell IDs and counts on readback. Reuse those cells for lighting changes. Refit on any change to the surface or autofill inputs.
4. Before exposing this in the editor, respect the author's fill choice, test exact segment distances on long edges, and review tight switchbacks. The Hairpin start is 156 m higher than the finish just 100 m away in plan. The study retained 2,111 additions on slopes over 60°. Review slope limits separately from the lighting tests.
