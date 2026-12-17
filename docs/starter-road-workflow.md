# Working with earlier prepared roads

A starter is a road that came with the route already marked. If you saved a painting for one of these roads, continue it through **Drafts**. The beta.7 **New Track** window offers **Import LiDAR**, the showcase picker and **Testing Area**. Choose an editable showcase or **Testing Area** if you want to practise before finding a survey of your own. [First track walkthrough](getting-started.md)

The prepared surveys still support developer tests and the automation API. Each prepared-road project created through the API has its own stage identity. [Automation API](../app/AUTOMATION.md)

| Prepared road | Full road | Timed section |
| --- | ---: | ---: |
| Hafren Ridge Forest | 5.36 km | 5.22 km |
| Hafren Long Forest | 11.37 km | 11.24 km |
| North Wales Forest Run | 12.77 km | 12.64 km |
| North Wales Forest Ridge | 8.41 km | 8.28 km |

The four routes are driving-test candidates. North Wales Forest Run has a short section of about 31% grade roughly 3 km into the road. The forest names describe the survey locations. Contour’s tested scenery tools are for desert and Greece-style gravel stages. Choose **Testing Area** for a shorter painting exercise on Gold Hill Road. [Tester evidence](preview-0.2.md)

## What comes with a starter

Each starter contains the fitted road and derived ground samples needed to paint and build it. The original GeoTIFF and installed game files are separate. Contour gives the project a new stage identity so its game installation can coexist with another copy. The initial painting is empty. New projects start with **Desert Dunes Fill**. The build blends Elatia gravel into soil that continues onto the dunes. Choosing **No added background** keeps the Wales off-road treatment. [Starter data, credits and terms](../app/sample-data/starter-roads/README.md)

To work together on a saved starter, one person opens its draft and shares a `.contour.json` export before everyone begins painting. The shared file gives everyone the same project identity and starting painting. [Share & Combine](collaboration.md)

## Prepare a road from your own scan

Choose **New Track → Import LiDAR**. Open a supported ground survey, draw your guide on the map or open a GPX, and check the fitted road before painting. Keep the source survey and credits if you want to create another version. [Survey walkthrough and supported files](survey-review.md)

The starter roads were prepared from native 1 m Welsh Government LiDAR ground cells and OpenStreetMap road guides. The guides were aligned to the actual road bench visible in the survey. Missing ground, folded road geometry, steep slopes and high camber led to route adjustments or rejection. Building the final routes checked the generated road, collision, spawn and timing. A drive assesses how those sections feel in ACR.

Wider file support and further work on fitting are tracked in [Full LiDAR file support](roadmap.md#future-goal-full-lidar-file-support).

See the [Clocaenog forest autofill drive review](forest-autofill-drive-review.md) for the retired starter and the checks for future forest routes.
