# Forest pavement

In the source preview, use **Forest Pavement** for a narrow asphalt route through mixed woodland in the style of Munster. This choice appears in the same [ecosystem chooser](getting-started.md#choose-your-ecosystem) as Forest Gravel and Desert Gravel. The public 0.3.26 installer predates the forest options.

1. Import the ground survey or complete a Free Draw route. Use a full route with no installed camber edits.
2. Select **Forest Pavement**. To add event ribbons, leave **Stage dressing → Rally tape** checked. Contour reserves room while planting.
3. Save a named draft. Review the course in Driver and choose **Build & Install**. Close ACR and check the stage name and files in the plan before installing.
4. Use offline Free Practice to review the actual surface. To make changes later, reopen the named draft, edit, save and rebuild. Older editors cannot reproduce this draft.

## What is automatic?

The road follows the survey. The editor preserves the measured width, heights, turns and cross slopes. The [rendering study](forest-pavement-render.md) describes how Contour maps the installed Munster asphalt and the corresponding shoulder materials onto new geometry. The gravel extension stays at zero. The measured lane uses smooth tarmac contact and the stage menu offers the tarmac and snow tyre set.

[Guardrails](../app/forest_rails.py) follow exposed banks. The builder checks the beam against the road, grade, adjacent bends and ground under the feet. It declines short segments and places where the rail would hang above the shoulder or sink below the pavement. A steep bank at a timing line can leave room for just one board. The trigger remains at the measured station.

The [tape planner](../app/tape_planner.py) leaves a buffer at rail ends. Each ribbon needs room for its posts, clearance from spectators and a place to anchor it. On a paved route, automatic tape posts need a footing between 0.70 m below and 0.80 m above the local lane. A spectator ribbon can pass over small generated pebbles and fallen twigs. Pole feet must still clear them. Trees, hand-placed objects, barriers and replay sight lines keep their normal clearance. Changing the survey, vegetation or stage dressing changes which runs fit. Leave generated fixtures out of your hand-painted objects. If a manual prop overlaps a barrier, move it before rebuilding.

The builder also looks for room for [white bollards and curve markers](../app/forest_posts.py) on the outside of bends. It skips timing zones and avoids conflicts with rails. A stage can have no suitable sites. These markers are visual aids. Only the fitted metal barriers get guardrail contact.

Foreground plants remain editable. The horizon, rails and event fittings are generated at build time. Driver uses a simplified surface preview. Check reflections, transitions, late appearances and vehicle contact in ACR. The Camber editor requires the continuous gravel layout. The pavement build uses a different shoulder layout and fitted physical barriers.

## Validation on an original climb

Moulinet – Forest Ascent uses a section of the D2566 on the Moulinet approach, separate from the original ACR course. The 2,046.43 m survey includes approach and runoff. Timing runs from 40.00 to 2,021.43 m. Ground data came from [IGN LiDAR HD](https://www.data.gouv.fr/datasets/mnt-lidar-hd) under Licence Ouverte 2.0. The alignment uses [way 355771193](https://www.openstreetmap.org/way/355771193) © OpenStreetMap contributors under the [ODbL](https://www.openstreetmap.org/copyright). The repository includes no game assets, survey download or cooked stage.

The initial installed build on ACR 26756580 had 66,298 editable plants, 5,453 background placements, 18 rail runs with 142 modules covering 567.58 m, 119 spectators, 16 tape spans covering 71.77 m, three additional marshals and 16 replay cameras. The readback checked the stage-specific surface, tyre set, geometry, lighting isolation and all five menu sections. The steep right bank at the start left room for a board on the left.

### Refining the climb

The first in-game pass showed a bare strip on broad banks. Automatic planting had stopped 22 m from the centre while the exterior trees started beyond the survey. Carry the tree groups to the actual survey rim and fit the roots to the faces. The wide gravel test added 6,798 trees in this gap. The narrower Kuri Bush sprint kept all 115,715 exterior placement IDs. The paved recipe adds clumps on steep cuts, extends mature trees across the valley and uses the forest [distant shadow policy](welsh-forest.md). Reapply the preset to get new editable planting on an older test draft.

The second comparison exposed ribbons several metres up a cut above the spectators. The planner had treated small generated ground litter as upright obstacles. After checking the footprints of the poles separately, it found room in front of the two groups at 325–341 m and 677–699 m along the survey. On the left at 677–699 m, the line of posts sits 4.07 m from the centre of the lane. All 97 spectators retained their positions during this adjustment.

### Matching Munster

The **Forest Pavement** choice now uses [mixed woodland](../app/munster_forest.py) in place of the early Welsh spruce trial. Use this preset again on early experimental drafts to replace the generated foliage. Rebuilding alone preserves the saved foreground planting. The measured road remains available as a gravel source if you later switch ecosystems.

On the same climb, the new fill saved 73,013 editable objects. Of 2,547 mature trees, about 65% are maple or birch. The build added 23,543 exterior placements. The recipe uses maple saplings, willow, green grasses, ribwort, sorrel and leaf litter low on the slopes. It aligns ground cover to the surveyed faces. It places clusters of the three forest boulder types observed on Munster on exposed uphill cuts. The climb has 473 of these rocks. They provide visual relief and keep the existing noncolliding scenery profile. The fitted metal guardrails have separate physical contact.

The [bank projection](../app/munster_banks.py) rotates each ground edge toward its local tangent plane and solves for texture coordinates across the mesh. Vertices at the shoulder and the survey rim stay fixed. The code checks orientation and stretch before writing the new mapping. On the 2,012 ground triangles steeper than two metres of rise per metre of run, the median ratio of texture area to surface area rose from 0.397 to 0.697. The perfect flat-ground ratio is 1.0. No triangle changed winding. This measures texture coverage, not rendered sharpness.

The [Munster event planner](../app/dressing_munster.py) uses the installed stage's red stakes with narrow ribbon and its full safety nets. In a sample close to the Munster road, 57 of 70 spans near spectator groups were nets. Away from the groups, 154 of 201 were narrow ribbons. Use netting by spectators, with orange and blue grouped by bend. Fit short sections of ribbon at suitable technical gaps. The two stake meshes have different anchor heights. Each run is checked against the verge, obstacles, rails, spectators and replay cameras.

Use the [offline checks](development.md) for synthetic geometry and registration tests. These checks do not measure steering feedback, braking distance or actual vehicle response to a rail strike.
