# Stage recipe audit

**Private trial 3, Steam build 26756580.** The three reviewed recipes contain source geometry and placement instructions. The old binary difference encoder and the installer's literal decoder have been removed. The experiment reproduced 39,867 named packages from the owner's local game and the authoring inputs. The two custom loading photos were deliberately omitted. This establishes a technical result for these inputs only. Permission for the workflow remains open.

## Why the old trials were unsafe to share

[inspect_literals.py](inspect_literals.py) counts the old copy instructions and literal ranges against each package in the approved build. It accounts for every output byte, including the container index, padding and header. Each column below counts uncompressed bytes stored as literals. Those bytes mix original stage work and data from game templates. They cannot be treated as a measure of copyrighted content.

| Literal region | El Habal | Pánuco Forward | Castle Creek |
| --- | ---: | ---: | ---: |
| Scenery groups | 299,982,872 | 435,936,728 | 239,671,269 |
| World, physics, notes and cells | 86,411,725 | 111,064,199 | 87,583,909 |
| Map, road overlay and replay | 46,764,858 | 75,088,157 | 48,743,418 |
| Event dressing and course | 2,895,555 | 6,215,723 | 2,971,449 |
| Ground artwork | 655,018 | 655,018 | 655,018 |
| Loading image | 66,355,737 | 66,355,737 | 0 |
| Container structures and padding | 3,210,604 | 2,479,334 | 2,584,343 |
| **Total** | **506,276,369** | **697,794,896** | **382,209,406** |

Matching more byte ranges would still leave unclassified data. Keep all prior trial downloads, deltas and reconstructed files private. The inspection tool reads old trials only. It is excluded from the Windows kit.

## What crosses the distribution boundary

1. [export_source.py](export_source.py) checks exact SHA-256 hashes of a survey road document and its saved painting. The three archives were written with the game and engine paths unavailable. The exporter never opens a cooked container or reads its contents into a patch.
2. The entire ZIP has two entries. `road.json` describes the surveyed route, widths, generated terrain and driving geometry, and applicable timing or height data. `painting.json` carries ordered placement IDs, asset references, XY coordinates, scale, angle, radius, environment and event choices, and eight pace-note edits on Pánuco. The geometry is the custom road and terrain. The recipe contains no ACR object models, texture pixels, audio, game packages, menu tables, images, executables or opaque patch stream. Each original photo field is dropped before serialization.
3. [source_recipe.py](source_recipe.py) pins the entire archive, including ZIP metadata and trailing bytes. The ZIP entries are bounded and read by name. The reviewed pairs and archive hashes are part of the application code. A renamed arbitrary ZIP, modified member, hidden extra field or old delta cannot select a new edition.
4. [package_trial.py](package_trial.py) includes the verified Windows runtime, notices, source code, one output checksum table and the showcase catalog. El Habal additionally needs its layout. Pánuco needs its approved Forward layout and derived hillside heights. Castle Creek needs neither. Inspection of the compressed layout documents found numeric placements, camera plans, event settings, identifiers and template references. All three kits exclude the showcase images. The sole `.pak` is the 347-byte zero-entry mount stub from the [pinned open-source writer](https://github.com/vale981/acr-remixer/tree/36bb09ed3487b1b52a5954679dfe27072a34e3c9). The kit also contains software for reading and writing the supported formats. File names and reference IDs still identify game content.
5. The driver's machine supplies the actual game packages. A separate process builds the world, fits props to terrain, reads native templates and creates the scenery, ground, event and replay packages. It checks a fixed internal build priority against six output digests, then assigns the edition's installation priority. The worker verifies imports and generates a separate menu against the other installed stages. Generated game files, backups and the menu stay local.

## Reconstruction evidence

[compare_source.py](compare_source.py) checks the frozen original's per-package digest inventory and hashes the six files on disk after a fresh rebuild. It requires the same identity, revision, writer versions, placement and cell counts, and timing gates. Each original and rebuilt world contained 167 named packages. All counts include the world and painting together. The mutable local menu is checked separately.

| Stage | Authored placements | Asset references, distinct | Matched named packages | Intentional exclusions |
| --- | ---: | ---: | ---: | --- |
| El Habal | 698,386 | 47 | 15,566 | One loading photo |
| Pánuco Forward | 1,338,083 | 38 | 11,847 | One loading photo |
| Castle Creek | 574,482 | 31 | 12,454 | None |

Castle Creek matched all six original file hashes. On the other stages only the painting index and data container changed, as expected when the image package was removed. Each new file set matched the [six private build checksums per stage](checksums). All three EXEs passed `--verify`. See [reproduction steps and measured times](README.md).

### Windows checks

The Castle Creek kit also rebuilt all six files from its own extracted runtime in a separate workspace. The isolated three-stage menu and ownership test reused the fresh, fully rebuilt local files at the child-process boundary. It rechecked file hashes, applied reviewed plans to a disposable Steam fixture, verified all three Forward links and no custom loading images, and repaired one deliberately removed private file. The menu grew from 60 to 63 entries. The fixture simulated a closed game and used a temporary HKCU test key outside Installed apps. It did not repeat the complete multi-minute cook on every repair. Upgrade and interrupted-update results from the earlier binary trial do not establish that the new source edition can upgrade on a driver's machine.

## Release questions

- **Game permission.** [ACR's EULA](https://store.steampowered.com//eula/3917090_eula_0) sections 5 and 6 address artwork, modification, adaptation and extraction, including exceptions. The [published modding guidance](https://assettocorsa.gg/assetto-corsa-rally-ea-06-out-now/) describes liveries. We have not established authorization for this stage workflow. Resolve whether a third-party installer may distribute these recipes and tools and locally read, adapt and install game packages. Obtain specific written confirmation or a qualified review covering the intended method before public distribution.
- **Sources and notices.** Preserve [Welsh survey and map credits](../app/sample-data/showcases/README.md) and verify corresponding data access under the [OpenStreetMap terms](https://www.openstreetmap.org/copyright). Check the USGS 3DEP origin, BRouter road guide, edits and attribution for Castle Creek. Check [runtime licenses and corresponding source](../docs/licensing.md) against the exact package. Keep the photos out unless permission for these standalone installers is clear.
- **Acceptance.** Independently test signed builds, Windows maintenance, updates, recovery and removal, then load and drive each stage in offline Free Practice, including timing, pacenotes, replays and performance. No live install, driving acceptance, signing or release is implied by the comparisons.
