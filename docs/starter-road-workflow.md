# Starting from a rally road

A starter is a road with the route already marked. It gives you room to try the editor before finding a survey of your own. Open **New Track**, choose a road under **Ready-to-paint rally tracks**, and click **Open starter track**. You can start painting immediately, then **Save** and use **Build & Install**. Opening a starter again creates a separate project. To continue your saved painting, choose **Drafts** and open it there. [First track walkthrough](getting-started.md)

In a build with survey review, choose **Shape route** beside the starter to trim the ends, reverse the direction, change the scale or review dips before painting. [Shape a route](survey-review.md#choose-what-to-drive)

| Included starter | Full road | Timed section |
| --- | ---: | ---: |
| Hafren Ridge Forest | 5.36 km | 5.22 km |
| Hafren Long Forest | 11.37 km | 11.24 km |
| North Wales Forest Run | 12.77 km | 12.64 km |
| North Wales Forest Ridge | 8.41 km | 8.28 km |

The four routes are driving-test candidates. North Wales Forest Run has a short section of about 31% grade roughly 3 km into the road. The forest names describe the survey locations. Contour’s tested scenery tools are for desert and Greece-style gravel stages. Choose **Testing Area** for a shorter painting exercise on Gold Hill Road. [Tester evidence](preview-0.2.md)

## What comes with a starter

Each starter contains the fitted road and derived ground samples needed to paint and build it. The original GeoTIFF and installed game files are separate. Contour gives the project a new stage identity so its game installation can coexist with another copy. The initial painting is empty. New projects start with **Desert Dunes Fill**. The build blends Elatia gravel into soil that continues onto the dunes. Choosing **No added background** keeps the Wales off-road treatment. [Starter data, credits and terms](../app/sample-data/starter-roads/README.md)

To work together, one person opens a starter and shares a `.contour.json` export before everyone begins painting. Sharing propagates the same project identity and starting painting, which the merge requires. [Share & Combine](collaboration.md)

## Prepare a road from your own scan

Use **New Track → Import LiDAR** in a build with survey review. Open a supported ground survey, draw your guide on the map or open a GPX, and check the fitted road before painting. Keep the source survey and credits if you want to create another version. [Survey walkthrough and supported files](survey-review.md)

The starter roads were prepared from native 1 m Welsh Government LiDAR ground cells and OpenStreetMap road guides. The guides were aligned to the actual road bench visible in the survey. Missing ground, folded road geometry, steep slopes and high camber led to route adjustments or rejection. Building the final routes checked the generated road, collision, spawn and timing. A drive assesses how those sections feel in ACR.

Wider file support and further work on fitting are tracked in [Full LiDAR file support](roadmap.md#future-goal-full-lidar-file-support).

See the [Clocaenog forest autofill drive review](forest-autofill-drive-review.md) for the retired starter and the checks for future forest routes.
