# Forest pavement

Forest Pavement remains a developer preview. The stable Windows release of Contour 0.3.27 offers Forest Gravel and Desert Gravel. In a compatible source build, choose **Forest Pavement** in the [ecosystem chooser](getting-started.md#choose-your-ecosystem) for a narrow asphalt route through mixed woodland in the style of Munster. Use a compatible preview build to reopen pavement drafts.

1. Import the ground survey or complete a Free Draw route. Use a full route with no installed camber edits.
2. Select **Forest Pavement**. To add event ribbons, leave **Stage dressing → Rally tape** checked. Contour reserves room while planting.
3. Save a named draft. Review the course in Driver and choose **Build & Install**. Close ACR and check the stage name and files in the plan before installing.
4. Use offline Free Practice to review the actual surface. To make changes later, reopen the named draft, edit, save and rebuild. Older editors cannot reproduce this draft.

## What is automatic?

The editor keeps your survey, turns, width and cross slopes. On Build & Install, the visible asphalt narrows gradually to leave a dirt margin on both sides, including beside steep banks. Tyres encounter smooth tarmac on the dark centre, fine gravel across the margin and remaining shoulder, and grass beyond the shoulder or up the bank. The [rendering study](forest-pavement-render.md) explains the transition. The stage menu offers the tarmac and snow tyre set.

Rebuilding a Forest Pavement draft also adds small changes in wheel height, shallow hollows, corner wear, and pockets of leaves and gravel. The saved road stays editable in its original form. Contour varies the tree crowns and low plants in the automatic groups during the build. Rebuilding keeps the number and positions of the planted trees. To get the new spacing and open patches of long grass on an older route, save a separate copy and apply Forest Pavement again. This also clears automatic growth from the most worn parts of suitable inside verges. The exact species, sizes and position of loose debris can differ from the simplified editor view. Hand-placed items retain their selected species.

On the rebuilt stage, some automatically generated leaves drift onto the earth strip. Their saved positions stay on the verge, so the final leaf positions can differ slightly from the editor view. Tall grass and willow grow shorter in patches on steep slopes. These adjustments apply to the generated cover at build time. Hand-placed objects stay at their saved coordinates.

[Guardrails](../app/forest_rails.py) follow exposed banks. The builder looks for a sustained drop on the outside of a turn or a deeper fall on a straight. It trims uphill ends, avoids wrapping the barrier around the inside of the next bend and keeps nearby ends at least 24 m apart on the same side. The builder checks the beam against the road, grade, adjacent bends and ground under the feet. It declines short segments and places where the rail would hang above the shoulder or sink below the pavement. A steep bank at a timing line can leave room for just one board. The trigger remains at the measured station.

Forest Pavement favours groups on relatively level viewing areas. A smaller group can fit where the larger one cannot. When rally tape is on, the group needs room for a complete spectator net. Empty stretches are intentional where neither group fits.

The [tape planner](../app/tape_planner.py) leaves a buffer at rail ends. Each ribbon needs room for its posts, clearance from spectators and a place to anchor it. On a paved route, automatic tape posts need a footing between 0.70 m below and 0.80 m above the local lane. A spectator ribbon can pass over small generated pebbles and fallen twigs. Pole feet must still clear them. Trees, hand-placed objects, barriers and replay sight lines keep their normal clearance. Changing the survey, vegetation or stage dressing changes which runs fit. Leave generated fixtures out of your hand-painted objects. If a manual prop overlaps a barrier, move it before rebuilding.

The builder also looks for room for [white bollards and curve markers](../app/forest_posts.py) on the outside of bends. It skips timing zones and avoids conflicts with rails. A stage can have no suitable sites. These markers are visual aids. Only the fitted metal barriers get guardrail contact.

Foreground plants remain editable. The horizon, rails and event fittings are generated at build time. Driver uses a simplified surface preview. Check reflections, transitions, late appearances and vehicle contact in ACR. The Camber editor requires the continuous gravel layout. The pavement build uses a different shoulder layout and fitted physical barriers.

## How the tyre surface follows the road

The previous build made the whole survey width smooth tarmac. On the 5.33 km US 129 test this left about 63 cm of tarmac outside the visible lane on each side. The new pavement writer uses the same fitted edge for rendering and tyre contact. It interpolates every crossing of a triangle edge, including diagonals. The dirt margin and flat shoulder use fine gravel, and the rising bank uses grass. A material change defines the response at the edge. Decorative leaves and grit have no separate collider.

Contour adds the [wheel-track profile](../app/pavement_relief.py) to a copy of the seven driving columns before it builds visual and physical surfaces. The middle column, outer seams, end caps and horizontal positions stay fixed. The two tyre paths share longer undulations but have independent shorter ripples. The loaded path changes with the sign of a turn. A seeded distance grid selects occasional shallow hollows, with a nominal 11–18 mm peak depression before amplification and sampling. Forest Pavement multiplies the combined ripples, undulations and hollows by 1.30. This is a change to the added vertical displacement. It cannot predict a percentage change in steering force. The wear mask comes from those same hollows. The code makes no changes to the vehicle, controls, steering wheel settings or game-wide surface definitions.

Rebuild the same draft to reproduce the same result. Check the cambered surface against the original survey, confirm that the fitted shoulders and banks have distinct contact materials, then drive across the edge on both a straight and a bend. A replay can check the location of visual cues but cannot validate force feedback.

## Earlier validation on an original climb

Moulinet – Forest Ascent uses a section of the D2566 on the Moulinet approach, separate from the original ACR course. The 2,046.43 m survey includes approach and runoff. Timing runs from 40.00 to 2,021.43 m. Ground data came from [IGN LiDAR HD](https://www.data.gouv.fr/datasets/mnt-lidar-hd) under Licence Ouverte 2.0. The alignment uses [way 355771193](https://www.openstreetmap.org/way/355771193) © OpenStreetMap contributors under the [ODbL](https://www.openstreetmap.org/copyright). The repository includes no game assets, survey download or cooked stage.

The initial installed build on ACR 26756580 had 66,298 editable plants, 5,453 background placements, 18 rail runs with 142 modules covering 567.58 m, 119 spectators, 16 tape spans covering 71.77 m, three additional marshals and 16 replay cameras. The readback checked the stage-specific surface, tyre set, geometry, lighting isolation and all five menu sections. The steep right bank at the start left room for a board on the left.

### Refining the climb

The first in-game pass showed a bare strip on broad banks. Automatic planting had stopped 22 m from the centre while the exterior trees started beyond the survey. Carry the tree groups to the actual survey rim and fit the roots to the faces. The wide gravel test added 6,798 trees in this gap. The narrower Kuri Bush sprint kept all 115,715 exterior placement IDs. The paved recipe adds clumps on steep cuts, extends mature trees across the valley and uses the forest [distant shadow policy](welsh-forest.md). Reapply the preset to get new editable planting on an older test draft.

The second comparison exposed ribbons several metres up a cut above the spectators. The planner had treated small generated ground litter as upright obstacles. After checking the footprints of the poles separately, it found room in front of the two groups at 325–341 m and 677–699 m along the survey. On the left at 677–699 m, the line of posts sits 4.07 m from the centre of the lane. All 97 spectators retained their positions during this adjustment.

### Matching Munster

The **Forest Pavement** choice now uses [mixed woodland](../app/munster_forest.py) in place of the early Welsh spruce trial. Use this preset again on early experimental drafts to replace the generated foliage. Rebuilding alone preserves the saved foreground planting. The measured road remains available as a gravel source if you later switch ecosystems.

In the eighth build of the climb, the new fill saved 73,013 editable objects. Of 2,547 mature trees, about 65% are maple or birch. The build added 23,543 exterior placements. The recipe uses maple saplings, willow, green grasses, ribwort, sorrel and leaf litter low on the slopes. It aligns ground cover to the surveyed faces. It places clusters of the three forest boulder types observed on Munster on exposed uphill cuts. The climb has 473 of these rocks. They provide visual relief and keep the existing noncolliding scenery profile. The fitted metal guardrails have separate physical contact.

The [bank projection](../app/munster_banks.py) rotates each ground edge toward its local tangent plane and solves for texture coordinates across the mesh. Vertices at the shoulder and the survey rim stay fixed. The code checks orientation and stretch before writing the new mapping. On the 2,012 ground triangles steeper than two metres of rise per metre of run, the median ratio of texture area to surface area rose from 0.397 to 0.697. The perfect flat-ground ratio is 1.0. No triangle changed winding. This measures texture coverage, not rendered sharpness.

The [Munster event planner](../app/dressing_munster.py) uses the installed stage's red stakes with narrow ribbon and its full safety nets. In a sample close to the Munster road, 57 of 70 spans near spectator groups were nets. Away from the groups, 154 of 201 were narrow ribbons. Use netting by spectators, with orange and blue grouped by bend. Fit short sections of ribbon at suitable technical gaps. The two stake meshes have different anchor heights. Each run is checked against the verge, obstacles, rails, spectators and replay cameras.

Use the [offline checks](development.md) for synthetic geometry and registration tests. These checks do not measure steering feedback, braking distance or actual vehicle response to a rail strike.

## Final offline checks

### Original planting and replay sample

The tenth build keeps the two shoulder strips and the 73,013 editable objects. Near the road, the planter checks the width of a mature tree at vehicle height. If low branches would reach the lane, it substitutes a young birch. On steep cuts the builder sinks each rock according to its size and the local slope. These checks reduce overhangs and exposed rock bases. Very steep cuts can still look more uniform than the gentler banks on Munster.

The installed route has 104 spectators, three additional marshals, 19 replay cameras, six white bollards and 18 metal rail runs covering 567.58 m. The cooked barrier cells contain ten runs of narrow ribbon, four orange nets and two blue nets. Their 48 spans use 64 posts and cover 232.43 m. Readback checked the pole components, both anchors on the same side, clearance from the rails and lengths within 1 mm of the recorded spans.

In offline Free Practice, ten dry views and ten at 100% starting wetness covered the road, shoulders and banks in clear weather at noon with no snow. The 187 m views show both shoulders around a bend beside a guardrail. The 818 m view no longer showed the earlier diagonal reflection line or abrupt orange strip against the bank. Checks through the five texture boundaries found no comparable break. Other weather, viewpoints and road widths can expose different issues.

### Frame times

Three moving replay cameras followed 320 m each at 20 m/s, in dry daylight at 1920 × 1080 and 75 Hz. Starting marks were 455, 1,410 and 2,760 m on stock Munster and 85, 804 and 1,468 m from the timing line on Moulinet. PresentMon recorded the primary swap chain. The calculation excludes 120 ms at each end of each traversal and pools the remaining frame intervals.

| Course | Intervals | Mean FPS | 95th percentile | 99th percentile |
| --- | ---: | ---: | ---: | ---: |
| ACR Munster | 3,555 | 74.97 | 13.40 ms | 13.46 ms |
| Moulinet, 65 m | 3,067 | 64.86 | 21.71 ms | 22.65 ms |
| Moulinet, 32 m | 3,435 | 72.59 | 15.54 ms | 16.02 ms |

The slowest part of the climb was the opening 320 m sample. In the eleventh build, only the automatically generated exterior trees on pavement switched to a 32 m shadow range. This distance is measured from the nearest road edge along the whole route, including the return legs of bends. The 65 m rule still protects foreground and manually placed trees, and both gravel recipes keep their earlier settings. The exterior trees remain visible beyond the cutoff. At low sun, distant slopes may cast less shade.

The two cooked builds matched all 96,711 placement IDs and mesh references, including roadside fittings. The road, rail layout, timing, cameras and lighting settings matched. The number of trees eligible to cast shadows dropped from 8,945 to 4,769. These counts exclude small maple saplings treated as ground cover.

The three sections averaged 55.30, 64.70, 74.58 FPS before the change and 69.90, 72.88, 74.97 FPS after it. These are short replay samples on different routes. The 75 Hz ceiling limits what they can tell us about available GPU capacity. Check cockpit frame times, pop-in, braking on wet pavement and guardrail contact in a full drive.

### Shoulder and ground cover on steep roads

On a full Forest Pavement route, rebuild a saved draft to update the asphalt edge and extend the soil to the base of steep banks. The [bank study](forest-pavement-render.md#let-the-pavement-narrow-before-the-bank) explains how the fade starts inside the road and ends on the shoulder. Small patches of low plants break up the steepest faces. Their orientation follows the local slope. The asphalt surface and the physics still follow the measured road. The boundary is visible in dry weather too.

For the new planting, choose **Save As** to keep a copy, apply **Forest Pavement** again and save manually. This replaces generated plants, including edits to them. It retains hand-placed items. A rebuild alone preserves the existing plants. Two drafts of a route still share one installation.

A survey of the wooded part of Munster (0.30–6.18 km) measured the distance from plant and litter origins to the road edge. The sample included positions from 20 cm inside the edge to 8 m outside. These are typical offsets, not continuous rows or limits on the size of each object.

| Layer | Approximate median in Munster | New Moulinet fill |
| --- | ---: | ---: |
| Fallen leaves | 0.20 m | 0.22 m |
| Pebble clusters | 0.43 m | 0.43 m |
| Ribwort | 1.87 m | 1.89 m |
| Sorrel | 1.86 m | 1.89 m |

Local variation matters. Some wooded windows in Munster had no pebbles. The new recipe mixes three pebble packs and two kinds of leaves. It adds small grass tufts at the foot of a cut and ferns farther uphill. The builder uses the installed catalog and falls back to the original leaf and stone variants if the others are unavailable. The existing tape planner keeps the footing of each pole clear of small stones.

On Moulinet, the new preset placed 71,563 editable objects after rail and tape clearances, including 352 ferns and 3,347 small tufts along cut banks. All 2,546 canopy and 10,795 scrub placements stayed the same in the draft comparison. A total of 1,006 new ground cover placements reached slopes steeper than 2.35 metres of rise per horizontal metre, where the old recipe left bare soil. The two roads have different widths, grades and sight lines. The samples do not establish equal density or lighting in every corner.

## Munster woodland and road wear

The pavement forest and Welsh gravel forest use separate recipes. The [positioned component census](stage-performance/census.csv) has 34 distinct meshes from the tree folder within 40 m of Munster and 22 on Hafren South, counting meshes with a positive sum over the first three bands. The corresponding other foliage counts are 11 and 7. The largest tree-folder group in Munster is a small maple used as groundcover. Hafren South uses Welsh spruces, bare beech and wild and dry grasses. In the installed Munster sample, long grass grows in tall patches with breaks, young maple sits behind lower foreground leaves, and birches have several shapes. In a survey of the first 5.6 km of the wooded route, long grass occurred in about 55% of ten-metre windows on each side, compared with almost every window in the first US 129 build. The estimated median height of a tuft within eight metres of the visible edge was 72 cm on Munster and 25 cm on the earlier custom stage. These figures come from recovered transforms and mesh bounds. A small share of stock instances could not be resolved. Route shape, visibility and grade differ.

The automatic woodland now mixes three silver birch crowns and groups of spruce and larch. On gentler ground, the builder varies the size of grass and willow in colonies, with low herbs between them. Broad meadow clumps need both a gentle slope and room for the entire mesh. Small flower and fern colonies use available catalog entries. The roadside retains a separate layer of short tufts for steep banks. The previous dark patches came from a Welsh intensity of 1.15 on ribwort. The pavement version of that local material keeps the installed 3.5 setting and original colour modulation. The Welsh gravel setting remains 1.15.

On 72 sampled Munster asphalt sections, median centre alpha rose from about 32 on straights to 188–203 in tight bends. The first custom surface peaked at 18. The new curve follows a braking approach, a line near the inside of a bend and a wider exit. The two tyre coordinates stay linked. The builder also moves a subset of existing loose leaves and small pebbles into patches around apexes, sampling their height and slope from the finished lane triangles. These changes never add debris collision.

### Tree spacing and inside verges

New fills scatter [mature trees](../app/munster_canopy.py) in world coordinates. Neighbouring trees compete for space across tile boundaries. Small crowns can approach the road and larger crowns sit farther back. Each site still needs clearance from every nearby stretch of road, including the return leg of a hairpin. [Low plants](../app/munster_understory.py) share openings across the toe and face of a bank. Shorter herbs and young trees break up long stretches of grass.

The builder also breaks up the first band of trees outside the editable forest, 22–65 m from the road. Their spacing and heights vary by grove. A separate random sequence keeps the more distant trees in place when tuning this band.

On the 6.24 km timed US 129 test, the median distance from a mature tree to its nearest mature neighbour was 6.79 m. The sample included 2,066 foreground trees within 22 m of the road centre, compared with 3,363 on the installed Munster sample at 6.73 m. Both samples had a median of two other trees within ten metres. The middle half of the distances spanned 5.20–8.57 m on US 129 and 5.43–7.87 m on Munster. Tall grass occurred in 58.5% of ten-metre roadside windows on the new draft. The two routes still differ in species, terrain and lighting.

On a suitable inside bend the racing line approaches a strip of churned soil and the road builder fades the wear back out on exit. This is permanent visual wear. Driving over the corner does not change it. Automatic clearance leaves the existing tyre contact materials in place. Manually placed plants can still cover a wear mark. See the [surface checks](forest-pavement-render.md#inside-wheel-paths).
