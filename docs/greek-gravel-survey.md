# Gravel across Elatia and Loutraki

**Finding.** The same three base colours occur in both Greek lane materials. The lateral coordinates normally reserve the middle half of a repeat for the driving lane. Continuing a full repeat across a custom lane and extrapolating onto the verge can bring the middle back onto the roadside. This is a candidate explanation for parallel ruts outside the driving area. Material sampling still needs a controlled drive.

## Reproduce locally

Use the development environment with a compatible stock installation and the local decoder configured as for [the ground audit](../build/AuditGround.py). Choose a new report path in an existing directory outside the game.

```powershell
python -B build/test_survey_greek_gravel.py
python -B build/SurveyGreekGravel.py .local/greek-gravel.json
```

The [scanner](../build/SurveyGreekGravel.py) reads stock packages. Keep the JSON local. It records mesh names, material references, switches, placements, counts and quantiles, with no bulk asset data. It refuses an existing report path, ambiguous placements and unsupported material overrides. The placement layout is specific to the measured build. Recheck it when the game updates.

## Scope and results

ACR build `26756580`. The scan reads both persistent maps and their streaming cells, resolves placement overrides by material slot, then reads LOD0 from every matching generated Road and Terrain split. It excludes the service park, cliffs, rock faces and lower mesh detail levels. All 324 splits resolved to one placement each. The inventory includes sections on Terrain splits assigned a gravel lane material (61 Elatia, 11 Loutraki). The lane and join statistics below use **Road splits only**.

| Measurement | Elatia | Loutraki |
|---|---:|---:|
| Maps including streaming cells | 523 | 444 |
| Road / Terrain splits | 54 / 122 | 82 / 66 |
| Road sections whose placed material differs from the default | 57 | 82 |
| Gravel lane sections | 43 | 82 |
| Lane vertices fitting the paired UV1 relationship | 230,470 / 231,754 | 637,755 / 657,935 |
| Shoulder vertices fitting the outer quarters | 312,724 / 315,831 | 380,857 / 389,235 |
| Coincident join vertices with identical packed normals | 46,165 / 46,165 | 64,198 / 64,774 |
| Typical distance to nearest lane vertex at outer edge | 1.98 m | 1.99 m |
| Typical longitudinal UV0 repeat in mesh space | 4.05 m | 8.38 m |
| Median distinct packed colours per lane section | 79 | 162.5 |
| Roadside instances with matching terrain inputs | 38 / 38 | 35 / 35 |
| Maps importing packages containing `Tiremarks` | 18 | 28 |

Counting mesh defaults alone misidentifies some gravel materials. After placement, every gravel lane section on a Road split uses its own environment's `MI_ElatiaGravel1` or `MI_LoutrakiGravel1`. Both reference `M_RoadSurface_Layered` and the base colours `T_DirtGround_01_BC`, `T_PebblesSoilGrit_BC` and `T_SoilAndGravel_01_BC`. The third is also the first colour of each roadside parent. Across 185 inspected materials, all 73 distinct gravel roadside instances share both mask references and the normal reference with at least one terrain instance in the same environment. This test compares inputs, without assuming spatial adjacency.

Both lane instances enable `IdealTrajectory_UseNewTrajectoryData`, `IdealTrajectory_UseTextureMask`, `MacroFeatures_UsesTrajectoryUV` and `RoadHeight_UseTrajectoryUV`. Both roadside parents enable external blending and its noise mask. Names and switches suggest an interaction between wear, height and trajectory. They cannot tell us how the runtime samples a particular coordinate. A decal import does not establish a visible tyre mark.

## Interpretation of the measurements

UV0 is the first pair of texture coordinates. U runs across the road and V runs along it. In the dominant stock pattern, lane U0 goes approximately from zero to one. The next pair follows these relationships up to whole repeats.

```text
                 shoulder     lane       shoulder
U1                 0 → ¼     ¼ → ¾        ¾ → 1
lane U1          ≈ 0.25 + 0.5 × U0
lane V1          ≈ 0.50 + 0.5 × V0
shoulder U0      ≈ 0 at the inner edge, 1 at the outside
abs(U1-round(U1)) ≈ 0.25 × (1 − shoulder U0)
```

The tolerance is 0.002 of a repeat. Count unique indices within each section, including duplicated seam vertices. Percentages measure vertex records, with no weighting by kilometres. Joins use the nearest lane vertex within 0.01 cm. Distances use the median of per-mesh median distances at shoulder U0 within 0.01 of 1. Longitudinal repeats use the median of section medians of triangle lengths for one V0 unit at constant U0, excluding singular UV triangles. The measured lengths describe local geometry. Shader tiling can change the visible scale. Preserve authored road widths.

All 136 Road splits store five pairs of 32-bit floats. V2 and V4 are strongly anticorrelated in all 125 gravel lane sections (correlation at most −0.99958). Contour's procedural section supplies four pairs. Copying the first four stock pairs assumes the missing input has no effect. Verify this independently. The `lost16` field counts previously varying triangles that would go flat if V0 alone were rounded to half precision. It is a diagnostic simulation. Keep the [bounded longitudinal coordinates](continuous-ground.md#gravel-precision-on-long-roads) for long procedural routes.

## Proposed validation sequence

1. Freeze one short test build as a control. Capture matched camera positions at the marshal area, arch, mid-stage bend and finish. Compare a rolling pass and a stationary view at fixed time and weather. Repeat under a low sun. Look for the line at each join and for tracks beyond the lane.
2. Change only U1. Use 0.25 + 0.5 × s for a normalized cross-lane fraction s, independent of raw custom U0. Continue monotonically to 0 and 1 at the existing fade limits. Keep both sides of every join identical. Hold all masks, geometry, visual width, camber, materials, colour and longitudinal precision fixed. A repeat in the coordinates only predicts another visible rut if the layer wraps and remains visible.
3. If the straight line persists, test consistent lengthwise origins and rounding on both sides of each join. Check UV deltas before and after simulated rounding. Then isolate the half-repeat V1 offset, trajectory inputs, vertex colours and material boundary in separate comparisons. A persistent change with viewing angle merits a lighting and height test.
4. Once demonstrated, share a single mapping from station, cross-lane fraction and distance outside the lane between Free Draw and LiDAR. Preserve masks through tile splits and whole-repeat shifts per triangle. Version the writer and record the chosen mapping in build evidence. Require stable joins, no collapsed detail, unchanged collision, width, camber and timing on synthetic 3.6, 7.2, 14.4 and 21.6 km routes with turns and varying width. Confirm the result on a driven long route before rollout.

This study changes no stage writer, editor defaults, drafts, installation or release.
