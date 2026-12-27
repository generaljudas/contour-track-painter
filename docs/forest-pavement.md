# Forest pavement

In the source preview, use **Welsh Forest · Pavement** for a narrow asphalt route through the Welsh Forest ecosystem. This choice appears in the same [ecosystem chooser](getting-started.md#choose-your-ecosystem) as Welsh Forest gravel and Desert Dunes. The public 0.3.26 installer predates the forest options.

1. Import the ground survey or complete a Free Draw route. Use a full route with no installed camber edits.
2. Select **Welsh Forest · Pavement**. To add event ribbons, leave **Stage dressing → Rally tape** checked. Contour reserves room while planting.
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

Use the [offline checks](development.md) for synthetic geometry and registration tests. These checks do not measure steering feedback, braking distance or actual vehicle response to a rail strike.
