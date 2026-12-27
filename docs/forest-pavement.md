# Forest pavement

In the source preview, use **Welsh Forest · Pavement** for a narrow asphalt route through the Welsh Forest ecosystem. This choice appears in the same [ecosystem chooser](getting-started.md#choose-your-ecosystem) as Welsh Forest gravel and Desert Dunes. The public 0.3.26 installer predates the forest options.

1. Import the ground survey or complete a Free Draw route. Use a full route with no installed camber edits.
2. Select **Welsh Forest · Pavement**. To add event ribbons, leave **Stage dressing → Rally tape** checked. Contour reserves room while planting.
3. Save a named draft. Review the course in Driver and choose **Build & Install**. Close ACR and check the stage name and files in the plan before installing.
4. Use offline Free Practice to review the actual surface. To make changes later, reopen the named draft, edit, save and rebuild. Older editors cannot reproduce this draft.

## What is automatic?

The road follows the survey. The editor preserves the measured width, heights, turns and cross slopes. The [rendering study](forest-pavement-render.md) describes how Contour maps the installed Munster asphalt and the corresponding shoulder materials onto new geometry. The gravel extension stays at zero. The measured lane uses smooth tarmac contact and the stage menu offers the tarmac and snow tyre set.

[Guardrails](../app/forest_rails.py) follow exposed banks. The builder checks the beam against the road, grade, adjacent bends and ground under the feet. It declines short segments and places where the rail would hang above the shoulder or sink below the pavement. A steep bank at a timing line can leave room for just one board. The trigger remains at the measured station.

The [tape planner](../app/tape_planner.py) leaves a buffer at rail ends. Each ribbon needs room for its posts, clearance from spectators and a place to anchor it. Changing the survey, vegetation or stage dressing changes which runs fit. Leave generated fixtures out of your hand-painted objects. If a manual prop overlaps a barrier, move it before rebuilding.

Foreground plants remain editable. The horizon, rails and event fittings are generated at build time. Driver uses a simplified surface preview. Check reflections, transitions, late appearances and vehicle contact in ACR. The Camber editor requires the continuous gravel layout. The pavement build uses a different shoulder layout and fitted physical barriers.

## Validation on an original climb

Moulinet – Forest Ascent uses a section of the D2566 on the Moulinet approach, separate from the original ACR course. The 2,046.43 m survey includes approach and runoff. Timing runs from 40.00 to 2,021.43 m. Ground data came from [IGN LiDAR HD](https://www.data.gouv.fr/datasets/mnt-lidar-hd) under Licence Ouverte 2.0. The alignment uses [way 355771193](https://www.openstreetmap.org/way/355771193) © OpenStreetMap contributors under the [ODbL](https://www.openstreetmap.org/copyright). The repository includes no game assets, survey download or cooked stage.

The initial installed build on ACR 26756580 had 66,298 editable plants, 5,453 background placements, 18 rail runs with 142 modules covering 567.58 m, 119 spectators, 16 tape spans covering 71.77 m, three additional marshals and 16 replay cameras. The readback checked the stage-specific surface, tyre set, geometry, lighting isolation and all five menu sections. The steep right bank at the start left room for a board on the left.

Use the [offline checks](development.md) for synthetic geometry and registration tests. These checks do not measure steering feedback, braking distance or actual vehicle response to a rail strike.
