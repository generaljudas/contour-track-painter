# Pavement study · Monte Carlo and Alsace

## What failed on the first drive

The Moulinet trial used an original road and a local experimental worker. The driver reported longitudinal streaks over the whole road, cracks without convincing repairs or potholes, a smooth driving surface and an abrupt shoulder. The wheel and surface readback had passed. That check answered whether contact followed the visible mesh. It said nothing about texture distortion or whether the mesh had enough local relief.

Keep **Greece Style Fill and Desert Dunes Fill** for the next drives. Use the alpine stages to study pavement, transitions and barriers. The trial selected the Wales ground path and missed the [continuous ground treatment](continuous-ground.md). Preserve the shared soil inputs, welded edge normals, variable transition and rim checks. Start the gravel transition at the paved edge. The default 5.5 m visual extension on a gravel stage would push pavement too far into the landscape.

### Why a plausible road material can still streak

The trial gave the fourth UV pair a constant second component. This collapsed the pair to a line everywhere. The second pair also spanned the full 0–1 width. In the four sampled splits, that span is close to half a repeat. All four stock meshes have **five** UV pairs. Contour’s procedural road section has **four**. A material reference alone cannot establish which UVs a compiled shader actually samples. These are measured differences and possible causes. A controlled in-game comparison is still needed.

| Split on build 26756580 | Lane triangles | Second U span | Fourth pair collapsed | Inner strip p90 | Outer strip p90 |
|---|---:|---:|---:|---:|---:|
| La Bollène 0214 | 16,416 | 0.5054 | 0 | 0.406 m | 0.959 m |
| Sisteron 0102 | 12,356 | 0.4898 | 0 | 0.403 m | 1.303 m |
| Munster 0201 | 12,748 | 0.4937 | 2 | 0.402 m | 1.602 m |
| Saverne 0115 | 11,420 | 0.4674 | 3 | 0.400 m | 1.586 m |

These are individual road splits. Each contains an outer strip, an inner strip and a lane. The p90 values measure the distance of strip vertices to their nearest vertex on the next section inward. They describe a distribution, not a design width. All four inner joins matched lighting normals within the matched records. The Sisteron outer join had 251 different normals. Split vertices can have multiple candidates at the same position. Keep that difference visible in the report.

Run [PavementJoins.py](../build/PavementJoins.py) with the package and game paths described below. It measures the change in every UV pair across each triangle in 3D. A smaller singular value below 0.000001 per metre indicates that one independent direction is effectively missing. This also catches a pair where both numbers change together along one line. Positions are matched within 0.1 mm. The Alsace observations here use visual geometry only. The Munster collision container has additional fields and was excluded from the collision comparison.

```powershell
& '<package>/runtime/python/python.exe' -I -B build/PavementJoins.py '<ACR root>'
& .\.venv\Scripts\python.exe -B build/test_pavement_joins.py
```

### Width changes in the reference roads

Run the same command with `--widths` to scan the available `Road_0` splits. Of 156 candidates, 85 passed the geometry checks, with 45,387 usable edge records. The most useful comparison with the first Gates Pass drive was **how much the visible span changes over a short distance**. The asphalt could vary by almost a metre overall and still appear ruler-straight in the driver's view.

| Reference | Included splits | Median visible span | Typical change over about 10 m | 95th percentile change |
|---|---:|---:|---:|---:|
| La Bollène | 28/49 | 4.58 m | 14.7 cm | 75.4 cm |
| Sisteron | 23/47 | 3.64 m | 17.2 cm | 60.4 cm |
| Munster | 20/33 | 3.60 m | 6.4 cm | 17.4 cm |
| Saverne | 14/27 | 3.84 m | 11.9 cm | 32.9 cm |

Each value is the median of the per-split statistics, giving each split equal weight. In the lane section the reader takes vertices with U near 0 and finds the nearest opposite record with U near 1. It compares spans at same-side vertices about 10 m apart in 3D. The report lists exclusions including incomplete edges and unsupported mesh layouts. Tight bends, nearby branches, duplicated UV records and split ends can bias nearest-neighbour estimates. This measures a visible mesh section. Use separate contact probes to locate a change of grip.

### Gates Pass drive and second trial

The driver liked the first asphalt texture. The screenshot still showed a sharp line separating gravel from pavement. The wheel felt smooth and the wear marks were difficult to see. Matching edge normals did not hide an abrupt switch between materials. The first local build also clamped the nominal 2 m blend to a fixed start at zero extension. That setting left no lateral variation in the join itself.

The revised local test keeps the same road alignment, timing and desert fill. Each edge retreats independently inside the original envelope. The road and first gravel strip now share vertices, UVs, shading and one continuous surface treatment at their physical boundary. A broken gravel pattern can cross that boundary. The separate soil transition starts farther out. The outer material join still needs inspection in direct and grazing light.

| Timed route measurement | First build | Second trial |
|---|---:|---:|
| Physical asphalt width, 5th to 95th percentile | 5.62–6.39 m | 4.81–6.04 m |
| Median absolute width change over 10 m | 1.15 cm | 16.57 cm |
| Median absolute wheel departure from a 2 m chord | 1.00 mm | 3.93 mm |
| 95th percentile absolute difference between left and right departures | 3.84 mm | 15.94 mm |

The local comparison uses half-metre stations and the two authored wheel paths. Width uses corresponding cross-sections along the route. For the roughness comparison, exclude the gate areas and 3 m around each marked depression. The second trial deliberately exaggerates short relief relative to the stock survey to test what reaches the steering wheel. Neither a geometric change nor a large peak proves a force-feedback response. Compare the same car, tyres, speed, line and wheel settings before tuning. Check paired rubber marks under braking, dust across the edge, and repetition on consecutive curves separately.

### Checks to keep

The separate Gates Pass experiment uses original, metre-scaled pavement sections, with colour, normal and roughness variation, worn wheel paths, tar repairs, branching cracks and an irregular dusty edge. Keep the following checks together for the next cook.

1. Read the winning painted map. Compare the full driving triangle set to the immutable road, including winding. Check the two independent UV rates on every mapped face, particularly where a texture repeats. Inspect repeats at low sun and at speed.
2. Check the 2 m transition, road-to-shoulder normals, terrain masks and dune boundary. Check appearance, physical gravel contact and actual braking response independently.
3. Label synthetic imperfections separately from LiDAR measurements. Align each mark and depression by station **and wheel side**. The projected sampler measures positive left and the local road measures positive right. One early pass had them mirrored. Check both wheel paths at every marked centre and a metre before and after.
4. Fit metal rail spans to the exposed side of the road. Read back oriented collision boxes and their always-active group. Test joins, terminal pieces, tangential contact and resets in offline Free Practice. Record any visual or driving failures before promoting this experiment into the editor.

## Monte Carlo contact survey

On both Monte Carlo roads, the main asphalt material references cracks, patches and tyre marks. Most of the dirt and debris projectors we sampled sit above smooth tarmac collision. Giving every dark mark a grip penalty would bake an assumption into the driving surface. Test what the driver sees and what the tyres touch independently.

This is a read-only study of Steam build **26756580**. Contour still builds gravel stages. No stage, texture, mesh, spline or collision package ships with this study. The [official Monte Carlo overview](https://assettocorsa.gg/assetto-corsa-rally-ea-0-3-out-now/) describes the two laser-scanned stages and how conditions affect grip. All numbers below come from local measurements.

## Road shape under the tyres

The survey follows each complete centre spline once from the lower endpoint, including approach and runoff. The [Greece survey](research-greece-fill.md) used a similar approach to avoid counting the same road again through cuts and reverse variants. These lengths differ from timed distances.

| Measured quantity | La Bollène / Turini | Sisteron |
| --- | ---: | ---: |
| Centre spline | 18,676.72 m | 13,920.45 m |
| Stations at 0.5 m steps | 37,354 | 27,841 |
| Stations with smooth tarmac at both wheel positions | 37,265 | 27,835 |
| Absolute crossfall, median / p95 | 1.66° / 4.62° | 1.33° / 3.89° |
| Centre above mean wheel height, median | 5.15 mm | 4.65 mm |
| Absolute wheel height departure from a 2 m chord, median / p99 | 0.84 / 5.41 mm | 0.97 / 5.66 mm |
| Individual wheel samples over 20 mm below that chord | 6 of 74,523 | 1 of 55,650 |
| Tight bend stations, banked inward / outward by more than 1° | 4,164 / 0 of 4,207 | 1,485 / 10 of 1,530 |

For each station, take heights 0.8 m each side of the centre on a horizontal road normal. Crossfall is the angle across that 1.6 m span. Crown uses the centre hit as well. A bend here needs at least 20° between the incoming and outgoing 10 m chords. Inward means the inside wheel is lower. The remaining bend samples lie within ±1°. These are overlapping samples, weighted by length. Gentler bends, individual driving lines and the road outside the wheel pair can bank differently. Preserve the signed survey profile through the entry, apex and exit. Randomly reversing camber on hairpins would poorly match this sample.

For short irregularities, compare each wheel with the mean of its heights 1 m ahead and behind by centreline distance. Require smooth tarmac at all five consecutive samples on that side. At approximately 14.368 km on Turini the left line dips **33 mm** and the other line about **0.1 mm**. Near 15.505 km the pair reads about **32 mm** and **1.5 mm**. These are candidates for closer inspection. Grade changes, interpolation and mesh joins can produce similar readings. A 0.5 m step can miss a small hole. No pothole identification or suspension response is established.

## Paint, loose material and grip

Both main asphalt instances import a cracked macro mask, separate crack textures, tyre marks and `PM_SurfaceTarmacSmooth`. Both contain a `Patches_Enabled` parameter name. Whether a particular patch renders depends on material settings, masks, vertex data and shading. A parameter name alone gives no value or location.

For each selected decal type, cast one vertical probe through each decoded root projector origin. Each entry below lists **tarmac / fine gravel / grass / unresolved** hits.

| Projector material | Turini | Sisteron |
| --- | ---: | ---: |
| Dirt on asphalt | 33 / 28 / 0 / 0 | 178 / 0 / 27 / 0 |
| Dirt and debris | 337 / 48 / 0 / 1 | 0 / 0 / 0 / 0 |
| Gravel | 17 / 6 / 0 / 0 | 0 / 0 / 0 / 0 |
| Light rubber | 129 / 0 / 0 / 0 | 80 / 0 / 0 / 2 |

On Turini the median debris origin is 2.60 m from the centre. Dirt-on-asphalt medians are 2.87 m on Turini and 1.94 m on Sisteron. The survey covered 541 and 596 generated cell headers respectively. No selected-cell decal components failed the root and material checks. Counts refer to serialized projectors. A projector can span multiple surfaces, have an offset pivot, overlap another projector or belong to a different visibility layer. The study does not measure painted area, loose objects, runtime grip modifiers or the number visible during a drive.

At 3 m either side, Turini has **36,387 fine-gravel hits** out of 74,708 probes, with 16,133 missing or ambiguous. Sisteron has **47,524 grass hits** out of 55,682, with 4,606 missing or ambiguous. Those offsets can already be beyond the drivable road. Treat the shoulder as its own surface and measure width locally. Contour’s visual gravel extension is unsuitable as a physical shoulder width.

On the centre spline there was no station with one wheel clearly on tarmac and the other on fine gravel. Turini’s two wheels sampled gravel together for the first 41 m. A separate check projected the decoded start sequence roots onto the centre spline. The earliest was around 169 m. This gravel lies in the approach.

The stock **ideal spline** is an independent line through corners. Of 73,702 wheel probes on Turini, 165 hit fine gravel, all in the initial 41.5 m, 73,460 hit tarmac and 77 were unresolved. On Sisteron, 55,080 hit tarmac, 65 grass, one gravel and six were unresolved. A local check at that single gravel sample, 850.5 m along the ideal spline, put the right wheel 2.97 m from the nearest centre station at about 863 m. At the previous half-metre it hit tarmac, then gravel, then grass. **Try a wheel dropping onto a loose edge first.** A mid-lane rubble patch is a separate design experiment.

## Guardrails

The stock collision reader found simple boxes with the following physical materials. Distances are horizontal from box centre to the nearest sampled road centre, restricted to 10 m horizontally and 3 m vertically. All listed boxes met those limits.

| Material | Turini boxes · median distance | Sisteron boxes · median distance |
| --- | ---: | ---: |
| `PM_GuardrailMetalHF` | 2,364 · 3.51 m | 1,462 · 3.21 m |
| `PM_GuardrailWoodHF` | 2,495 · 3.85 m | 0 |
| `PM_WallMetalGuardrail` | 2 · 7.30 m | 0 |

The boxes count collision primitives. They cannot tell us rail length, visible post spacing, effective face clearance or impact response. A box may belong to a different route arm at a hairpin. The next pass should match spline-deformed rail pieces and end caps to oriented boxes, reject ambiguous arms, then measure gaps along the traffic face. Drive tangential scrapes, end impacts and reverse approaches separately.

## Reproduce the study

From a source checkout on Windows, use the complete extracted [Contour 0.3.0 package](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.0) for its isolated interpreter, bundled reader, Node and pinned decoder. The argument is the Steam installation folder. Run the synthetic tests with the [source environment](development.md#run-from-source-and-check-a-change).

```powershell
& '<package>/runtime/python/python.exe' -I -B build/PavementStudy.py '<ACR root>'
& .\.venv\Scripts\python.exe -B build/test_pavement_study.py
```

[The study](../build/PavementStudy.py) prints JSON and uses a temporary profile. It checks both spline directions have matching endpoints, selects the ascending direction and samples the full centre and ideal splines independently. Distances on those lines are distinct. Run intervals use an exclusive upper bound. The menu readback uses each FullForward row independently of the measured direction.

The survey casts vertical rays at 0, ±0.8, ±1.5, ±2 and ±3 m on the centre profiles. It also probes ±0.8 m on the ideal line and the selected projector origins. It checks indexed, always-active `PM_Surface*` triangles within 1 m vertically of each query. It rejects conflicting materials and height disagreements over 2 mm. A miss can reflect the height window, a different collision type or an edge. The median absolute centre spline gap to tarmac was 8.14 mm and 7.69 mm respectively. Keep raw observations local and repeat after a reader or game update.

## First Contour experiments

1. **Plain tarmac control.** Use a short original ground GeoTIFF route with a straight braking zone, a cambered bend and a drop. Keep vegetation independent. The [existing native writer](../app/engine/tools/lidar_native.py) already binds smooth tarmac and a Munster visual material for asphalt. The [editor cook](../app/new_stage_cook.py) explicitly requires fine gravel. The [live menu writer](../app/new_stage_menu.py) clones a Welsh variant. An earlier paved prototype inherited gravel-only tyres. Both stock FullForward rows here read `Tarmac` and `TarmacSnow`. Verify every surface and tyre handle after packing, following the [older multi-course check](../app/engine/tools/lidar_stages.py). Preserve old draft defaults, manual saving and recovery. Include the surface recipe in the immutable world key.
2. **Loose edge and grip.** Use the same geometry for clean tarmac, dirt artwork alone, a fine-gravel contact strip alone and both together. Group adjacent faces by physical material, with shared seam positions and no overlapping contact sheets. Read back the material on each side of each seam. In offline Free Practice repeat each pass at the same speed, braking marker, car, tyres, setup, temperature and starting wetness. Alternate order, restart between runs and compare stopping distance and yaw against repeat variability. Check a clean line and a one-wheel cut. Repeat wet separately. A braking difference between the two identical-looking runs would support a contact effect.
3. **Wear and depressions.** Compare the plain road with masked cracks, wheel wear and repairs under low sun and rain. For physical dips, first resample the candidate sites more finely. Then vary the depth of one original tapered depression on a locally refined mesh. Compare a painted mark with identical artwork over the depression. Verify visible and physical heights, triangle winding and clearance before testing steering and suspension. Avoid uniform random bumps or deriving centimetre detail from metre-scale LiDAR.
4. **Barriers and scenery.** Follow the surveyed edge and terrain drop, protect clearances for both wheels, marshals, escape routes, resets and cameras. Check spline joins and collision in isolation before adding foliage or loose props. Record frame times separately.

These are proposed experiments. The current study changes no editor behavior. Archive evidence, offline driving, driver acceptance and release remain separate checks.

## Gates Pass, third drive candidate and wheel feedback study

The R2 drive confirmed much improved asphalt and transitions. The far boundary still stood out, the guardrails faced away from the road and the driver could not feel the bumps through the wheel. Freeze the physical surface for R3.

### Collision comparison on ACR build 26756580

Survey both Monte Carlo and both Alsace worlds. Read the active ungrouped tarmac triangles in BakedData. The Munster container has two extra top-level fields. Read its mesh list and coverage table without rewriting it or assuming the tail layout. Check the Full Forward menu rows. All four roads and Gates Pass use PM_SurfaceTarmacSmooth, Tarmac and TarmacSnow as the tyre-set family. This establishes a common material and menu selection. It does not establish identical tyre setups, weather, steering response or runtime contacts.

Use the centre spline at 0.125 m intervals in 3D chainage. Probe in the horizontal normal direction at ±0.8 m for the nominal wheel pair, also at the centre and ±1.5 m for context. Apply the vertical ray and ambiguity filters in PavementStudy. Over 99.7% of paired stations had a valid tarmac sample on each road. For each span, subtract the mean of the two endpoint heights from the midpoint on each track. Report median absolute residual across the two tracks, plus the p90 absolute difference between their signed residuals. These are point samples in millimetres. The metric includes grade changes, camber changes and triangulation.

| Road | 0.5 m span | 2 m span | Left/right difference p90 at 2 m | Median transverse triangle span |
| --- | ---: | ---: | ---: | ---: |
| Bollène | 0.207 | 0.842 | 2.889 | 0.383 m |
| Sisteron | 0.166 | 0.971 | 3.151 | 0.305 m |
| Munster | 0.066 | 0.836 | 2.516 | 0.300 m |
| Saverne | 0.273 | 1.051 | 4.166 | 0.338 m |
| Gates Pass R2 | 0.500 | 3.554 | 11.457 | 0.900 m |

For triangle size, measure the projected extent of each active tarmac triangle with centroid within 1.65 m of the centreline horizontally and 1 m vertically. Median longitudinal span is about 0.33 m on all five roads. The stock triangles are considerably narrower across the wheel paths. Increasing amplitude again is poorly supported. First measure suspension and steering on matched passes. If a contact issue is confirmed, test lateral refinement and actual cross-wheel variation at fixed heights and materials on one short area. Subdivision alone preserves the same planes.

The [developer notes for update 0.7](https://store.steampowered.com/news/app/3917090/view/692025835039753454) describe car-dependent steering, per-car gain in Car Setup → Tyres, and separate slip haptics. Keep car, tyre, wheelbase profile, gain, conditions and speed fixed. Compare one stock run to runs over and beside a known depression. Inspect time-aligned suspension travel, load, acceleration and the reported final_ff channel if populated. Check for gaps, flat channels and saturation. This telemetry cannot measure torque delivered to hardware. An archive comparison cannot confirm which collisions the running car uses.

The R3 appearance trial retains the existing pavement sheets. It varies the outer mask independently on each side over several distance scales. Previously the lower bound on blend width erased all the intended drift when width was unset. Reverse each barrier around its centreline with the post setback accounted for, exchange the start and end caps, and verify the cooked transforms against the original metal boxes. The stage-specific pavement and rail writers remain local research. See [Greece fill](research-greece-fill.md) for the optional editor change.

## R4 transverse refinement experiment

The driver confirmed feeling bumps on R3 and found it more engaging. Keep it as the comparison. Two remaining observations were automatic ribbon alongside a guardrail and an apparently dry road in a storm at 100% wetness.

### Holding the existing bumps fixed

Use `refine_cross_sections` in [PavementStudy.py](../build/PavementStudy.py) on the seven-point rows in survey metres. Retain every third vertex exactly. At the two intermediate lateral positions use shape-preserving cubic slopes, capped to 3 mm from linear, with no new elevation extrema. Keep the existing stations, shoulder vertices, wheel lines, timing, textures and contact materials. Rebuild both meshes from the result. The private prototype and study function produced identical coordinates for all 430,806 road vertices. No extra random relief is added.

| Cooked measurement | R3 | R4 |
| --- | ---: | ---: |
| Points per asphalt row | 7 | 19 |
| Asphalt triangles | 272,076 | 816,228 |
| Median transverse span | 0.900 m | 0.284 m |
| Median longitudinal span | 0.333 m | 0.333 m |
| Median absolute midpoint residual at 0.5 m | 0.500 mm | 0.503 mm |
| Median absolute midpoint residual at 2 m | 3.554 mm | 3.579 mm |

The new transverse median falls slightly below the measured 0.300–0.383 m range. Equal thirds keep both wheel lines in place. On the same ±0.8 m traces the median absolute change in height was 0.095 mm and the largest was 0.936 mm. All previous collision vertices survived exactly in the cooked world. The 17 authored depressions retained their individual depths. A difference in steering response remains a driving question. Check performance and chatter as well as bump feedback.

### Tape and rain

The R3 survey found 49 out of 300 automatic spans sharing a bank interval with a guardrail or touching its terminal buffer. An ordinary prop clearance can allow a parallel ribbon behind the rail. Dressing version 12 reserves the projected rail bounds plus 3 m at either end for the whole five-pole run. A new or moved guardrail requires a new plan. Keep the opposite bank eligible. A first trial found that a local runner-clearance index could shadow the guardrail predicate. A regression test now calls the automatic five-pole fit after runner setup. Check the decoded spans as well as the planned intervals.

Both reference environments use dedicated weather controls in asphalt materials. The Gates Pass texture layout uses a simpler material. Preserve the custom maps and their UVs at the original vertices. The local R4 experiment changes the material's rain response, with a second setting on low spots selected by local elevation residual and grade. They cover about 2.16% of the asphalt area. It adds no standing water simulation, extra grip penalty or always-visible puddle artwork. Test with matched illumination at 0% and 100% wetness and watch for overly sharp boundaries. Material parameter readback cannot confirm a visible wet effect.

The editor change applies to automatic dressing. The R7 weather experiment below runs separately. The stage-specific cook and authored artwork stay local.

## Rain and first-pass snow

### What the driver saw on Gates Pass

| Trial | Method | Result |
| --- | --- | --- |
| R5 | Five wet responses assigned to existing triangles | Hard-edged blocks in a storm |
| R6 | One lane response across six texture sheets | No visible pools |
| R7 | Local contours with 24 steps from the lane to the strongest response | Convincing wet sheen, still no distinct pools. Uniform white snow until the driver left tyre marks. |

Keep R7 as the wet appearance reference. The drive does not establish whether the extra geometry helped the sheen. Before spending more triangles on it, compare to a uniform lane with the same weather, light, exposure, reflection settings and elapsed time. Check frame times separately.

### How the R7 experiment works

[PavementRain.py](../build/PavementRain.py) contains the geometry and weather parameter code for this trial. It is a research module outside the editor. It neither builds nor installs a complete stage.

1. Call `sites` with the 21-column road profiles, station and transverse coordinates, strip indices and authored holes. All lengths are metres except the vertex positions in centimetres. Positive hole offsets are left of centre. Seed 71236 controls the variation. R7 used 17 holes, 19 low points below the lowest spill path and 23 additional dips below a smoothed road profile. The three selection measures do not imply simulated water depth.
2. Use `refine` on each original sheet. Each 32 m block selects an 8 m strip of a 32 m square atlas. Pass one block index per triangle so repeated artwork does not repeat puddles. Keep a constant vertex colour. Subdivide around the sites, split adjoining edges consistently and cut the triangles along contours of a continuous field. Each level returns faces and their original parent IDs. Skip empty levels. The renderer still gets discrete material values.
3. The lab used `tune` on the author's original, unmodified asphalt template for each level. Only wet porosity, wet roughness response and wet specular response vary. The lane uses 0.72, 1.12 and 0.94. The core uses 0.12, 2.00 and 1.30. Keep the original material, texture inputs and mapping for dry conditions. Never write back into the game installation during a survey.
4. Check each child against its parent with `coverage`. Sum the oriented fractions per original face and require one. Verify interpolated UVs, normals and tangents, exact shoulder joins and one step at most across a shared edge. Leave driving contact and physical materials unchanged.

The local replay of this code matched the archived R7 road section digest and all 150 material payloads. The R7 archive had 1,587,026 road and shoulder render triangles versus 906,920 in R6. The masks covered 84.82 m², including 20.93 m² at the strongest response. All 18 dry textures matched R6 byte for byte. The visual experiment retained the 816,228 asphalt contact triangles. These figures describe the build, not rendered water or grip.

### Stock material survey

Run the [read-only survey](../build/PavementWeather.py) with the [development dependencies](development.md#run-from-source-and-check-a-change), Node on PATH and the Steam folder for ACR build 26756580. The survey uses a temporary Contour profile. It prints selected master defaults and instance overrides for six named road materials. Missing overrides mean inheritance. A false override explicitly disables a switch.

```powershell
& .\.venv\Scripts\python.exe -B .\build\PavementWeather.py $env:CONTOUR_GAME_ROOT
```

The broader lab survey resolved the applied road materials across 338 meshes in La Bollène, Sisteron, Munster and Saverne. It included 793 advanced asphalt material sections. The six-instance command above checks the representative materials independently of that inventory.

- **Water.** All 6,311 centreline samples on Turini to Peira Cava (Forward) hit `MI_BolleneAsphalt1`. It binds a packed macro/puddle mask, tyre marks and grooves. Wetness is enabled and the separate standing-water switch is off across all 53 applied advanced asphalt instances in the four worlds. None of 681 La Bollène projectors used either of the dedicated puddle materials checked. The eleven asphalt puddle decal centres found in Alsace were kilometres from the stage tarmac. A local wet-only decal remains an experiment. Its dry invisibility needs verification.
- **Snow.** The stock asphalt survey found driving-line snow masking on 788 sections and the trajectory normal map on 782. All four principal asphalt instances and both Greek gravel instances enable driving-line masking, trajectory normals, world noise and transition adjustment. They bind the same snow transition texture. Gates Pass uses `M_Simple` with the snow layer enabled but those controls off by default. All 150 R7 road instances had no snow or trajectory overrides. Static switch metadata alone cannot enable a shader variant or identify which texture samples contributed to a rendered frame.
- **Uncertainty.** Initial snow cover, tyre impressions after a pass and reflective wet patches need separate observations. These findings do not prove that water and snow share a mask. Snow quality on generated gravel remains unconfirmed.

### Next comparison

On Gates Pass, inspect the left wheel path at 227 m and 436 m from the timing line and the right at 650 m and 1.088 km. Compare clear at 0% and 100% starting wetness, then a storm at 100%. If testing another material, isolate one patch and require an unchanged dry image beside the control.

For snow, compare untouched pavement before moving with the same area after a pass. The original Turini stage and the experimental Moulinet road use the same asphalt instance on different geometry. Compare Elatia and the Carno test road for gravel. If a common material produces different initial marks, examine trajectory inputs, UV sets and vertex colours before changing the dry artwork. Keep setup, weather and observation time comparable. These are local test stages, outside the editor catalog.
