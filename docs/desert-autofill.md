# Desert Gravel in the source preview

Choose **Desert Gravel** with **Desert Dunes Fill**. Clear the Imperial option to use the generated foothills. This works on a Free Draw road and an ordinary imported LiDAR survey. The game must supply the referenced materials and meshes from ACR build 26756580.

## Free Draw shoulders

A blank project starts with 5.5 m of extra gravel per side. The first **Desert Gravel** fill on a blank Free Draw route sets that standard extension to 1.2 m for **Desert Dunes Fill**. The narrower transition brings soil and loose gravel up to the driving surface. **Road texture width** still controls the visible extension. Change it after the first fill to keep a different width on later refills. Choosing a background alone leaves the painting alone. The driving width, timing and grip stay the same.

The 1.2 m choice also applies when switching from the default Forest Gravel width on a sketch. Imported survey defaults and the Imperial option retain their own settings.

## Try it on an existing route

1. Save an editable copy if you want to keep the old appearance. Run the fill again to replace the generated rows. Hand painting stays in the draft. Inspect sightlines and the gravel width.
2. Save the draft manually. Build it, review the stage and file list, then install with ACR closed. Use a full draft build for a new surface. A paint refresh on an installed banked road preserves its approved gravel mapping.
3. Check the result in offline Free Practice. The driver preview is useful for placement. The native materials, dynamic sky and post processing have to be judged in ACR.

A background choice on its own preserves a manual painting. Existing plants do not resize until you regenerate them. The original Imperial Dunes survey is still available. To preserve an exact earlier result, keep that installation or its original source and recipe. The current generator can change vegetation when run again.

## What is automatic

| Part | Inputs and decisions |
| --- | --- |
| Gravel | The editor samples heading change before, within and after each bend. Unwrapped metres keep the wear continuous across section boundaries. The shader mask fades to the edges. Groups of tyre marks follow the local grade. Signed curvature bends each mark along the road. Groups taper at both ends. Stronger grooves require sustained heading change. Closely spaced marks overlap through tighter turns, then thin out at the exit. These effects leave grip and collision unchanged. |
| Road edge | The shoulder and soil share a world projection. Loose pebbles continue onto the lane with less scatter along the wheel paths. Short gravel deposits have a steeper inner face and irregular crests. They taper below the shoulder and follow later camber changes. Both edges and the chord between samples must clear every nearby section of road. The fill checks the spread of dark pebbles, small twigs and short tufts against measured Elatia distances. It can bring existing patches closer to the verge on a stretched survey. The placement check keeps each moved patch clear of the road, manual props and nearby turns. Scattered patches of exposed rock need a rising, relatively even verge clear of the lane. The builder checks contacts for loose stones, limestone and litter. Manual stones keep their authored placement. |
| Visibility | Tall grass recedes from each arm of a bend. The low strip starts at an 18 cm height limit and rises to about 29 cm before transitioning to full-height grass. The fill compares short clump counts 1–5 m and 5–15 m from the lane. It moves part of an outer surplus into uneven patches on the verge. It rechecks the terrain, nearby bends, manual placements and height limit at the new position. The broadest low shrubs grow to fit their available space. Groups keep a full crown plus at least 1.2 m clear of the road and recede from inside bends. |
| Banks | The builder samples a cross section on both sides of the road. It seats the low end of a face on a rising cut and fits the rest to the slope. It checks both visible rock and buried edges against nearby road arms, manual placements, officials, spectators and tape. It chooses from four roadside formations. Successive sites need 34 m of driving distance. Repeating a formation needs 145 m of driving distance and 60 m of separation across a hairpin. It skips outcrops that would sit more than a metre above the lane at their foot. Unsuitable banks remain bare. Banking can lower a fitted face further if it would expose a rim. |
| Distance | The high-detail survey joins a 54 m edge band. Trees in the outer band compete for space with the hillside shrubs. The spacing opens gradually and larger, low-detail boxthorn and oriented treelines take over farther away. Coverage varies with the terrain and tapers by 1,500 m. A sustained fall across the road opens onto a lower plain. Low foothills start to rise beyond 2.3 km to screen gaps between the far mountain sections. On level ground, the rolling hills remain. The backdrop uses the installed valley material and four groups of distant mountains. |
| Sky | The generated stage uses the installed Greece weather controller, summer sun path, dynamic haze and the mesh blend pass. Time and weather still follow the session. |
| Rally details | Stage dressing, gates, course boards and replay cameras follow their own settings. Spectators gather at bends with quieter stretches between them. The generator reserves each tree’s crown plus 29 cm and checks replay sightlines. A narrow verge can reduce the crowd below the selected density. A service area, a specific junction, a vehicle attending an incident or a village needs local context and a separate placement decision. |

## Inspect a build

- The [surface writer](../app/gravel_surface.py) records `elatia-wear-v3` for this combination. The earlier `elatia-wear-v2` mask remains available when reproducing an installed banked road. Ordinary dirt retains `elatia-blend-v1`. Forest Gravel, Forest Pavement and the standalone driver have separate recipes. Check the frozen profile and road digest before carrying a banked installation forward.
- The [ground material pair](../app/ground_masks.py) inherits the installed Elatia roadside and terrain instances. The 1,850 m scalar controls the broad mask. It leaves the gravel grain at native pitch. [The distant projection](../app/desert_relief.py) uses a single set of valley coordinates on triangles wholly beyond 960 m. Its colour and normal inputs remain in the game.
- [The surround](../app/dune_surround.py) spends vertices on the first crests. The outer grid steps out to at least 88 m and the skirt encloses the survey with a 4.7 km margin. Dense vegetation ends earlier. The [skyline](../app/desert_skyline.py) uses route-visible tree proxies and treelines without casting shadows.
- Generated trees keep shadows within 32 m of any road edge. The conservative distance estimate includes a half-sample margin. The change excludes hand-placed trees. Fine pebble groups fade between 48 m and 82 m, with separate ranges for larger limestone, grass and litter.
- [Streaming cells](../app/desert_cells.py) can share an actor for up to 24 compatible nearby components in the same 350 m grid cell. Editable IDs, active slots, transforms, mesh references and per-component culling remain separate. Check a second erase and a later camber edit on a mixed cell.
- The audit records `road_stones`, `tyre_marks_m`, `gravel_banks_m`, `exposed_rocks_m`, `rock_faces_m`, `valley_material`, `mountain_sites`, foliage counts and streaming counts under `horizon`. Feature stations use survey metres. Subtract the first timing gate for a distance from the start. For a banked draft, read the final contact counts under `camber.scenery`.

## Repeat the visual test

Use the [inspection guide](../build/StageInspection/README.md) for matched driver, gravel and ridge views. For a short check use `--desert --lighting` on the first build and `--repeat <first-review>/route.json` on the next. Include a downhill bend, a long straight, the shoulder below a steep cut, a hairpin and an open ridge. Sweep ahead, right, behind and left. For a shortened route use the measured source distance of the new start as the comparison offset. The comparison tool rejects mismatched angles and relative camera positions.

Test a second, independently drawn road with only the preset. Record the chosen stations before inspecting it. Check both the approach to a braking zone and the exit. Inspect the skyline between adjacent mountain sections and the points where foliage fades away. For performance, keep resolution and settings fixed, record multiple views and follow a moving camera. A shortened route changes streaming load. Compare the full source route with the full replacement as well.

Run `test_desert_relief`, `test_desert_stands`, `test_desert_audience`, `test_gravel_banks`, `test_desert_cells`, `test_continuous_ground`, `test_greece_soft_fill`, `test_camber`, `test_incremental_paint` and the inspection tests before release. The unit fixtures exercise the geometry, lighting layout, cluster order and checks without shipping game content.
