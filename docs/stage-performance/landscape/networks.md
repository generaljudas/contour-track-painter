# Following overhead wires from socket to socket

**29 December 2026 · Steam build 26756580 · Ten stock worlds · Read-only study**

Plan the supports as a chain before placing any single pole. Give the chain a purpose and a start and end. Good examples include supplying a small farm, following a village street and carrying power over a ridge to another visible property. A chain can change models along the way. Use a common socket arrangement and let the terrain and intended connection determine the span.

[Compare two stages](README.md#compare-two-roads-locally) · [All ten measurements](networks.csv) · [Installed game probe](network_probe.py) · [Geometry and graph calculations](networks.py)

## What the packages show

Of 2,023 baked wires, 1,698 start at a named socket. For each of those, follow the parent transform, socket transform and wire offset. Locate the other end independently by geometry. A search within 1 mm of that end finds exactly one socket for **1,696 wires**. In Bollène two ends each have two candidates. Exclude them both. The 325 wires without a named start have a different attachment arrangement and contribute only to the counts and radius distribution.

- **714 supports form 88 chains with 626 distinct pairs.** No support has more than two neighbours in this sample. One pair can carry several wires. The counts are 86 single, 21 double, 512 triple and seven with four or more. Treat each pair once when measuring typical spacing.
- **175 pairs change model.** All 1,696 unique matches keep the socket label after removing a final `in` or `out`. Check geometry first. A repeated socket name on hundreds of meshes cannot tell us which one is connected.
- **Both supports of each matched wire share a package.** A wire can start at a pylon, a narrow wooden beam or even a street lamp. The match uses world coordinates across all the surveyed cells. Cell membership was checked after matching.
- **194 of 679 nearest-pole guesses lack a measured link.** Count each connected pylon with a unique nearest surveyed pylon in XY. Omit five ties or coincident locations at the 1 mm threshold. An unconfirmed link could involve an unmeasured cable. This test shows why independently scattering poles and joining by distance is unreliable.
- **All 2,023 sections have 55 vertices and 80 triangles.** Each of eleven rings has four distinct vertices and one repeated texture seam. The section is visible and its collision flag is explicitly false. Local radius varies from 0.75 to 5 cm. One named start has a nontrivial local offset. Section flags alone say nothing about support collision or runtime visibility.

## Spacing and clearance

| World | Pairs | Three-wire pairs | 10th to 90th percentile span | Median span | Median sag | Crossings | Median gap |
|---|---:|---:|---:|---:|---:|---:|---:|
| Elatia | 56 | 51 | 42.34–90.75 m | 75.92 m | 2.17 m | 16 | 8.02 m |
| Loutraki | 15 | 0 | 27.77–50.12 m | 41.11 m | 1.46 m | 2 | 5.17 m |
| Bollène | 151 | 112 | 20.25–59.45 m | 30.16 m | 1.20 m | 25 | 8.50 m |
| Sisteron | 376 | 340 | 21.50–51.20 m | 36.46 m | 1.08 m | 22 | 6.27 m |

For each pair take the median horizontal endpoint distance and median maximum drop from the endpoint chord. Exclude two short links under 5 m from these span and sag statistics, leaving 624 pairs. The interactive sketches show a parabola at the two selected percentiles. They illustrate scale and do not trace a particular installed cable.

Test each segment of each wire against segments of the denser centre spline, sampled at approximately 1 m. Interpolate both elevations at the XY intersection. Keep the smallest vertical difference for each crossing pair. Seventy pairs cross the route in this sample. A centre spline cannot establish clearance over the whole carriageway, high shoulders, raised ground or a vehicle. Check survey coverage and sample the complete span across the full corridor before accepting a new placement.

**Design implications.** Keep the support footprint, its wires and the opening in the trees together. Select among compatible pole variants per support. Preserve low cover underneath. Reject a weak site, a missing socket or a wire that cuts through terrain or trees. Avoid copying a run of poles from one road to another. For a first implementation, put the complete run in one managed group, and test deletion, undo, loading and both directions of approach. A three-wire span at the measured detail is 240 triangles before the poles. Its actual cost also depends on sections, materials, bounds, shadow and streaming policy. This study measures no frame times.

## Correcting the earlier landmark table

The first edition of [the spatial survey](README.md) counted a scene component as a root when the field five places before `RelativeLocation` was absent. That field is `PhysicsVolume` on this build. `AttachParent` is four places before location. In particular, `StaticMeshComponent` uses 159 and 163 respectively. An actor can have its root attached to a different actor. Treating its local origin as an absolute position moved some objects kilometres away.

We re-read every selected component from the ten worlds. Of 20,017 single-mesh pivots, **8,684** have a parent, mostly course tape. A further attached component had no unique mesh and never entered the tables. Every parent in this sample was one level deep. Transform local position by parent scale and rotation and then add the parent translation. Preserve mirrored scale and compose orientation before measuring angles. Two reflected, nonuniform snow layers on Swedish barns have positions but no trusted world angles. Neither belongs to a measured family. The script rejects a missing angle in an included family.

Twelve of 58 family rows changed, affecting nine pylon rows, one lighting row and two electrical cabinet rows. Elatia now has 54 of 72 pylons within 40 m, up from the erroneous eight. Sisteron has 369 of 400, and 259 of 389 eligible neighbour triplets form an angle of at least 150°. The first edition reported 105 of 371. All population totals stand. No instance root used by the foliage sample had this attachment. The distance bands, fields, inventory and view tables reproduced without a changed value. No earlier stage build was rewritten.

### Editor reader check

Both the exact layout reader and the inferred layout reader now use `AttachParent` in the source preview. A zero-masked parent has no reference. The tape-hiding option in the vendored World Partition path still selects attached tape poles. They stay out of the ordinary world-space move list.

The reader audit decoded 38,084 components in the ten levels and their generated cells. Of those with locations, 29,384 kept their root classification. Exactly 7,800 tape poles and 885 static actors changed from standalone to attached. The 439 components decoded in the Hafren South host level, forward cell and two marshal cells retained their classifications, including the eight race roles. Run `build/OfflineChecks.py` to exercise the header fixtures without a game install.

## Repeat the checks

The [table verifier](verify.py) uses standard Python. The synthetic tests also use NumPy and SciPy. Run the probe only in a [configured checkout](../../development.md) with the supported game, packaged decoder and a disposable authoring workspace. Use a new destination. The probe reads stock packages through the editor's normal reader and writes only aggregate CSV.

```powershell
python -B docs/stage-performance/verify.py
python -B docs/stage-performance/landscape/test_networks.py
python -B docs/stage-performance/landscape/network_probe.py "$env:TEMP/ContourOverheadLines.csv"
```

Use `--world GreeceS3Elatia MonteCarloS2Sisteron` for a smaller sample. The probe checks actor counts, component populations and each strip's topology. Its support candidates cover the surveyed pylon, wooden beam and street lamp families. It rejects unknown layouts. The [spatial measurements](measure.py) require an updated local census marked `world-v2`. Recompute the positions before setting this field. The marker alone cannot fix old input.
