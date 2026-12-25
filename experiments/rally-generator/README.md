# Rally Lab

Open [index.html](index.html) locally in a modern browser. The first five roads are a repeatable example. Set the number of stages, length per stage, style and elevation. **Make me a rally** draws a fresh set. No server, account, survey, game or Contour installation is needed for this review.

- Choose any stage. Click the map or scrub the elevation chart. Zoom to inspect a sequence or play through **Road view** at 1× (80 km/h) to 10×. This is a constant-speed illustration. The desert skyline and map contours are decorative.
- **Reroll** changes only that road. **Tune** lets you change its settings first. **Undo** restores one prior itinerary. The top settings apply when generating a whole rally.
- **Save rally** downloads all sketches and the current reference statistics. **Open rally** restores them. Nothing saves automatically. Confirm the download before leaving the page.
- **Free Draw** downloads just the selected road as a standard sketch. Open the file in [Free Draw](../free-draw/README.md) to edit geometry. Contour's normal Import sketch, manual save, build and installation review are separate later steps. Rally Lab itself has no connection to the game, launcher, drafts or installation service.

## What a reference changes

The hypothesis is that the rhythm of good roads can survive without copying recognizable sequences. The generator has no access to any ordered reference corners. Cutting up real roads would preserve that order within each piece. Instead [measure.js](measure.js) samples fitted centrelines at 10 m intervals. It groups changes in direction above about 1/300 m inverse radius, dropping bends below 10 degrees. It retains only summary statistics for spacing, direction changes, deflection, radius by angle band and absolute grade.

**Welsh references** lets you replace the reference set for future rolls. Select a batch of Contour sample JSON files with local metre XYZ centre points (`center` or `road.centre`) or Free Draw sketches. Pick roads you like. Terrain alone cannot tell this tool where the road is or whether you enjoyed driving it. First use Contour's normal survey workflow to trace or fit a road. File selection stays local. The preview limits batches to 250 MB and 1,000 km. Use the Welsh reset to return to the standard summary.

[generate.js](generate.js) interpolates quantiles with fresh random draws. Related bends share a temporary preference for tight or open turns. The style biases deflection, spacing, radius and alternation. Curvature ramps in and out with varying asymmetry. Candidates backtrack near prior legs, reserving extra space for the timing extensions. The terrain choice and reference median grade shape several overlapping scales of smooth grade changes. Banking, width and verge slope are procedural design choices. The sketch is evaluated with the same JS geometry as Free Draw and scaled to the requested 3D distance before approach and runoff.

[charts.js](charts.js) groups the resulting turns for visual review. A hairpin here means at least 140 degrees. An orange bend reaches an estimated radius under 55 m. The road view's hints are independent of in-game calls. Neither a unique driving experience nor safe sightlines, terrain clearance, good pace notes or driver enjoyment can be inferred from statistics. Dense sketch points are best edited with zoom. There is no multi-stage build or event runner here.

## Reference data and checks

The default summary uses the complete public Hafren extended and North Wales showcase centrelines including untimed road. Together these contain 20.45 km in plan and 142 measured bends. The Welsh Government National LiDAR Survey 2020–2023 contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Road guides © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Derived road data are available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). [Source data, credits and modifications](../../app/sample-data/showcases/README.md).

From the repository root, use Node 24 and the normal Contour development environment.

```sh
node experiments/rally-generator/calibrate.cjs
node --test experiments/rally-generator/test.cjs
python -B experiments/free-draw/check.py path/to/exported-sketch.json
python -B build/OfflineChecks.py
```

The first command verifies pinned file hashes and compares the summary. Add `--write` to intentionally regenerate it. The tests cover seed replay, reference changes, style separation, distance and extension clearance. For a manual check export each of the five initial stages and run the geometry probe above. Each measured 5,000 m in 3D with 360-degree surround coverage and no open survey edges in the development check. The probe checks the sketch before the importer adds timing space. It does not verify the packaged build or a drive.
