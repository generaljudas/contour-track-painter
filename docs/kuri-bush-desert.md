# Kuri Bush · Desert

This survey study follows the full **15.05 km** Kuri Bush stage in the [2026 Otago Rally map, page 17](https://otagorally.com/wp-content/uploads/2026/01/2026-Otago-Rally-stage-maps.pdf#page=17). It tests whether the [guided import](survey-review.md) can preserve the direction and crests of a long road at 100% scale with a desert landscape. The road runs inland from the coast on Otokia–Kuri Bush Road East, then follows Big Stone Road towards Brighton. The timing lines are estimates based on the map and published length. Use this example for virtual stage design only.

## Prepare the ground

Use the [New Zealand LiDAR 1m DEM](https://data.linz.govt.nz/layer/121859-new-zealand-lidar-1m-dem/) from Toitū Te Whenua Land Information New Zealand ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The [open elevation collection](https://github.com/linz/elevation) provides cloud-optimized GeoTIFFs. The [CE16](https://nz-elevation.s3.ap-southeast-2.amazonaws.com/new-zealand/new-zealand/dem_1m/2193/CE16.json) and [CF16](https://nz-elevation.s3.ap-southeast-2.amazonaws.com/new-zealand/new-zealand/dem_1m/2193/CF16.json) records link to the two tiles. Each full sheet exceeds Contour’s import limit.

In a GIS, read the required windows from the two tiles, mosaic them and export a north-up, single-band Float32 GeoTIFF in NZTM2000 (EPSG:2193). Preserve the 1 m grid, metre elevations and NoData. The trial kept these rectangles, in projected metres, and left unused space empty.

| Sheet | West | South | East | North |
| --- | ---: | ---: | ---: | ---: |
| CF16 | 1382820 | 4898480 | 1385400 | 4902000 |
| CE16 | 1382820 | 4902000 | 1385400 | 4907440 |
| CE16 | 1385400 | 4904300 | 1389940 | 4907440 |

The combined rectangle is 7,120 × 8,960 pixels, or 63,795,200 samples. Contour counts the entire rectangle, including empty cells, towards the 64 million limit.

## Trace and check the road

The starting guide used the following ways from [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). Way IDs and directions can change. Check the joins on the survey.

1. Follow [237051996](https://www.openstreetmap.org/way/237051996) inland. Continue past Christies Gully on [813859413](https://www.openstreetmap.org/way/813859413) in reverse node order.
2. Take [237060695](https://www.openstreetmap.org/way/237060695) east along Big Stone Road. Stay on Big Stone past McLaren Gully on [557609242](https://www.openstreetmap.org/way/557609242).
3. Fit the guide to the road crown and inspect the shaded terrain. A first pass following flatter ground wandered into a field beside the start and cut across a bank near the Big Stone junction. Check both wheel paths. Look for a continuous strip bounded by the same banks or ditches on either side.
4. For the trial, the complete guide ran from approximately (1383873, 4898866) to (1389609, 4907110). It used a single GPX segment with 3,043 points at about 5 m intervals. The corrected guide already followed the road, so **Follow flatter ground nearby** was off during final import. Use 5.0 m driving width, forward direction and 100% scale.
5. Review the isolated dip at survey station 4,643.5 m. The trial accepted one suggested repair, lifting the low point by 0.60 m and reducing the local peak grade from 28.5% to 7.9%. Recheck the profile before applying a repair to another trace.
6. Choose Desert Dunes Fill with 5.5 m of visual gravel per side. The study thinned Greece Style Fill to favour dry grass, pebbles and boxthorn, kept larger shrubs and limestone away from the timing areas, and used Automatic stage dressing. Save a named draft manually.

## Check the result

The fitted road measured 15,209.87 m. The standard start at 40 m and 120 m finish runoff leave **15,049.87 m timed**. Check the following landmarks from the timing line. Differences of a few metres are expected with another guide.

| Distance | Check |
| ---: | --- |
| 2.75 km | Tight bend before Dicksons Road |
| 3.34 km | Pass Dicksons Road |
| 4.60 km | Repaired dip |
| 7.01 km | Turn at Christies Gully |
| 7.88 km | Enter Big Stone Road |
| 9.72 km | High point near 181 m |
| 11.37 km | Pass McLaren Gully |

The portable draft reopened in an isolated workspace. All 270,913 placement centres sampled valid ground and cleared the driving strip by at least 0.70 m. The projected guide and local road agreed on turn direction. The stock-based planner produced 195 pace-note rows including 61 crest calls. A full build and drive are still needed to assess call timing, sight lines, surface feel and performance.

This is an authoring example. The survey, guide, draft and local build inputs stay outside the repository. No new showcase or installer is included.
