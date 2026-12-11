# Greece Soft Fill statistical profile

This data is a compact export of Contour's foliage study of the full Elatia route in Assetto Corsa Rally build 26756580. It provides counts and distance distributions for independently generated LiDAR stages such as Hafren Ridge. The game asset names identify local catalog entries. The profile carries no game geometry, textures, serialized game data, source coordinates, station numbers or route layout.

The study considered 488 blocks. Of those, 483 had matching census data and are usable as sample compositions, with 387 gentle, 88 bend and eight tight compositions. The profile retains 37 candidate mesh references and 5,594 accepted measurements of ground distance. The original census contained 1,567,315 serialized slots, of which 1,409,414 fell on valid profiles and 157,901 fell outside or lacked a usable profile. Mesh association, visibility and duplication in those counts remain uncertain. Tight turns have comparatively little source coverage. See `docs/research-greece-fill.md` in Contour for the study method and Hafren results.

## File format

`profile.json.gz` is UTF-8 JSON compressed with gzip. The format identifier is `contour-greece-soft-fill/1`.

- `assets` maps a local game asset name to scale p10, median and p90, median same-mesh spacing in metres, and a list of samples. Each sample carries only side, heading class and scalar ground distance.
- `blocks` contains anonymous compositions. Each has a heading class, turn sign and count entries for asset, side and `band_bounds` distance band. The sign follows the source survey's cross-product convention. A null upper bound denotes the open-ended band.
- `source` records survey counts and hashes of the original local research reports.

The generator's seeded draws use composition order, count-entry order and distance-sample order. Keep those arrays in order when regenerating the profile. The order reproduces the selection pools, which contain no original placement positions.

## Regenerate

With the original local research reports available, run this command from the repository root and select a new output path.

```powershell
python -B .\build\MakeGreeceSoftFillProfile.py '<Elatia research directory>' '<source-composition-templates.json>' '<new profile.json.gz>'
```

The extractor consumes the near and wide ground-distance reports, full ground census, instance statistics and the composition templates. It strips source locations and retains the fields required by the seeded algorithm. Compare the input hashes under `source.inputs_sha256` with your reports. The shipped gzip SHA-256 is `2163d7e9a28137459c25e1ccee682ab3cadcde2d4b456e1370b6f60de28b2cf2`. The uncompressed JSON SHA-256 is `544a4198cc6bf85660b62bc6f652d3536e7fa37cf54e6f7592aa9acfdfff2712`. The uncompressed hash is useful when gzip output differs between compressor versions.
