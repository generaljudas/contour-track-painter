# Stage recipe audit

## Imperial Dunes on Steam 26756580

The regular and ACRLauncher installers for each route use the same pinned source and reconstruction code. Edition 8 for El Habal, Edition 9 for Pánuco Forward and Edition 2 for Hairpin retain the original stage identities, loading images and timing. Both long stages reuse the authored replay paths and spectator layouts after removing only steep foliage. The editor’s official painting check stays in effect. The driver separately accepts the exact cleaned scene hashes with stock-only reconstruction and the crowd supplement.

| Route | Original plants and props | Steep anchors removed | Saved placements | Extra plants on sand |
| --- | ---: | ---: | ---: | ---: |
| El Habal | 729,483 | 4,409 | 725,074 | 8,023 |
| Pánuco Forward | 1,338,083 | 22,127 | 1,315,956 | 147,249 |
| Hairpin | 92,406 | 0 | 92,406 | 10,488 |

The 54 m outer strip uses separate placements and checks the final triangle slopes. The Hairpin strip omits 2,436 steep positions from the previous experiment. The driver applies 36 authored bank edits for Pánuco and 11 for Hairpin to fresh road, collision and scenery files in its temporary workspace.

Pánuco Edition 9 fits the inside verge through the last hairpin at 13.162 and 13.165 km from the green light. The recipe checks for new tyre contact at the cutouts, then verifies all six output file hashes. Compare the actual inside line and the spectator side under dry and snow conditions during the driving check.

The [USGS elevation tile](../docs/continuous-ground.md#imperial-dunes) supplies pixels [4771, 8191) × [2946, 6366) as little-endian float32 values in row order. The matching editor crop and driver data use the same filtering and fitting functions. The driver verifies the crop and never downloads terrain. The ZIP order is road.json, painting.json, loading.png, imperial.f32, edge.json and camber.json. The source, elevation, approved loading image, stage files and launcher menu all have separate verification checks. No cooked routes or game files are release artifacts.

The stage checks cover file integrity, timing, lighting settings, terrain continuity and installation. Driving acceptance, frame times and performance on an independent PC are separate checks.


## Gold Hill Edition 1

The 110.155 m Gold Hill Road survey includes 16 m before the start, 69.155 m timed and 25 m after the finish. This Dunes copy retains its stage ID, all twelve outdoor table transforms, 5.5 m road texture width and dune variation zero. The exporter checks the exact source pair before dropping the experimental soft lighting field for the public writer. A loading diagram uses the survey and table positions. No crowd supplement or automatic stage dressing runs. The [six output pins](checksums/gold-hill.json) cover 419,990,725 bytes. The launcher menu uses a separate verified nine-file set.

The compact kit uses the published Castle Creek 1.0.14.8 runtime and writers with the current driver scripts and the checked Gold Hill layout. It excludes other stage pins, survey import libraries, unused scientific modules, GUI toolkit and optional codecs. The verified outer ZIP includes the Python bootstrap. It expands the remaining libraries and Node decoder from one XZ archive using exclusive file creation inside the temporary runtime directory.

An isolated Windows test reproduced all six files from build 26756580, recovered from Windows error 145 during cleanup, rejected a wrong plan ID, verified the installed hashes and Forward menu, and removed the stage. Driving and independent tester acceptance remain open.

## Free Draw Hairpin Test Edition 1

The original Free Draw example is a 1,308.46 m authored road with 155.90 m of descent and a 24 m hairpin. The native stage adds a 40 m approach and 25 m runoff. The recipe contains the road geometry, 92,406 placed scenery records and an original loading card traced from the road. Its authoring source is identified as `contour-sketch/1`. Build code retains the ordinary automatic crowd layout and verifies 342 spectators, 14 pace notes, 11 replay cameras and a complete desert surround with 1,990 joined edges. The isolated driver reconstruction pins the six world and painting files and its independent Forward menu. A local editor-managed install was verified. Full driving acceptance remains open.

**Public beta, Castle Creek Edition 8, El Habal and Pánuco Edition 7, Steam build 26756580.** Each stage carries its own approved loading photograph alongside the source geometry and placement instructions. The earlier binary difference encoder and literal decoder are gone. The user confirmed distribution of the two existing images with their respective stages and supplied the third image for Castle Creek. This records the intended use of the photographs. The separate game-processing and distribution questions remain open.

## Castle Creek Edition 8

The same 2 m USGS 3DEP elevation survey and BRouter guide continue through sample 4389 at 115% scale. The road uses a rigid −15° rotation in its XY coordinates to keep native ground rounding within 0.2 mm. Undoing that transform reproduces the full previous centreline. A 6 m grid adds surveyed terrain out to 72 m for the [updated desert autofill](https://github.com/generaljudas/contour-track-painter/blob/2caf459edfff576645a5cec31306fa7bf804908e/docs/research-greece-fill.md). All 493,847 placements were generated for the extended route, including 10,379 extra slope placements. The loading photo, gravel width and skyline preset are unchanged.

Timing starts at 40 m and ends at 6,740 m. The last 140 m gain 1.28 m with about 6° of heading variation over 10 m samples. The end sequence trigger sits at 7,090.15 m, roughly 3 m before the stop marshal. Check the 350 m braking distance in wet and dry Free Practice. Driver acceptance of the original route does not cover the extension.

The native build checked 84 pace notes, 40 replay cameras, 2,277 spectators and 492 tape spans. Run the [recipe comparison](README.md#maintainer-workflow) with two independent builds to check the sector gates, stop distance, approach link, chunk hashes and six file digests. Castle Creek uses paint priority 89. The other two stages retain priority 88.

## Setup 1.0.1.6 test build for edition 6

The old “belongs to another installation” message covers several different checks. A Pánuco fixture reproduced it with an empty mods folder and a leftover editor entry in the shared stage registry. A different game location and a real editor claim produced the same message. The screenshot alone cannot identify which check failed on the reporting PC.

The new worker offers a replacement only for a matching stage, level, Steam build and game location. It checks the recorded workspace, build, ownership receipts, pending changes, menu catalog, Windows entry and on-disk files. A missing custom workspace stays blocked. Review identifies the replacement. The worker rechecks before applying, and the existing installation plan records the previous listing for rollback. An isolated Windows test forced registration to fail after the swap and verified restoration of the original listing and empty mods folder. This test used small stand-in containers and simulated Windows registration.

All three test executables contain the same recipe bytes as their respective public edition 6 downloads. The five shared source and catalog files that changed in Pánuco and Castle Creek match the public extended El Habal kit. The remaining kit change is the installer worker. The front end and maintenance host use the editor mark, current icon and the website's route coordinates. These checks do not establish a full game installation or acceptance on an independent PC.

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

1. [export_source.py](export_source.py) checks exact SHA-256 hashes of a survey road document, its saved painting and the corresponding loading image. The three archives were written with the game and engine paths unavailable. The exporter never opens a cooked container or reads its contents into a patch.
2. Each ZIP has exactly three entries. `road.json` describes the surveyed route, widths, generated terrain and driving geometry, and applicable timing or height data. `painting.json` carries ordered placement IDs, asset references, XY coordinates, scale, angle, radius, environment and event choices, and eight pace-note edits on Pánuco. The geometry is the custom road and terrain. `loading.png` is the only image. It holds the validated 1920 × 1080 RGB frame from the original El Habal or Pánuco project or the owner-supplied Castle Creek screenshot. The painting document omits the redundant base64 version. No extracted object models, texture packages, audio, menu tables, executables or binary patch stream are included in the recipe.
3. [source_recipe.py](source_recipe.py) pins the entire archive, including ZIP metadata and trailing bytes. The ZIP entries are bounded and read by name. The reviewed pairs and archive hashes are part of the application code. A renamed arbitrary ZIP, modified member, hidden extra field or old delta cannot select a new edition.
4. [package_trial.py](package_trial.py) includes the verified Windows runtime, notices, source code, one output checksum table and the showcase catalog. El Habal additionally needs its layout. Pánuco needs its approved Forward layout and derived hillside heights. Castle Creek needs neither. Inspection of the compressed layout documents found numeric placements, camera plans, event settings, identifiers and template references. The runtime excludes the general photo collection. Each installer embeds only the PNG for its own stage through the recipe. The sole `.pak` is the 347-byte zero-entry mount stub from the [pinned open-source writer](https://github.com/vale981/acr-remixer/tree/36bb09ed3487b1b52a5954679dfe27072a34e3c9). The kit also contains software for reading and writing the supported formats. File names and reference IDs still identify game content.
5. The driver's machine supplies the actual game packages. A separate process builds the world, fits props to terrain, reads native templates and creates the scenery, ground, event and replay packages. It checks a fixed internal build priority against six output digests, then assigns the edition's installation priority. The worker verifies imports and generates a separate menu against the other installed stages. Generated game files, backups and the menu stay local.

## Photograph verification

[verify_photos.py](verify_photos.py) builds the local texture from each approved PNG and the supported stock template. It compares the visible pixels with the input, verifies the resulting package digest, then builds an isolated menu and checks that each stage points to its own image after every addition. The installer also checks the project, photo and texture digests before applying a plan.

The two original showcase recipes reconstituted their complete approved drafts, including both photographs. Their generated loading textures matched the original packages byte for byte. Castle Creek gained the supplied Subaru image. Its fresh rebuild matched all 12,454 packages from the original snapshot with exactly one addition, the new loading image. The source PNG and private project remain unchanged.

All three edition 4 executables passed the embedded file check. The loading table preserved each earlier reference as the stages were added. The visible 1920 × 1080 pixels matched all three approved frames. Independent in-game presentation remains unverified.

## Edition 7 spectator and installer checks

Setup 1.0.1.7 can update a verified playable editor copy in its original workspace after an explicit review. It checks the original stage and installation records, game identity, file sizes, hashes and private package paths before allowing the change. Windows maintenance and the recovery journal stay in the driver profile. Isolated tests use stand-in containers and simulated Windows registration. Real game checks of the upgrade on a driver's PC remain open.

An empty `AcrLauncher Merged Tables` folder or one containing only ordinary text, log or JSON files does not supply a mounted game package. Setup leaves it in place. Packages, redirected folders and unrecognized contents block installation with a support code. The folder name alone cannot identify the application responsible.

Edition 6 can leave a whole viewing group out when part of it would stand in a run-out. Edition 7 keeps those exclusions and looks for room nearby after placing all original groups. Each of the three unchanged source archives was rebuilt with the installer runtime and Steam build 26756580 in a separate workspace. Edition 7 uses paint priority 88. It leaves the editor defaults and the public edition 6 downloads unchanged.

| Stage | Standing spectators | Sharp bends | Spectators near those bends | Longest gap | Crowd audio sources |
| --- | ---: | ---: | ---: | ---: | ---: |
| El Habal | 1,266 → 1,896 | 12 | 302 → 435 | 390 → 132 m | 283 → 424 |
| Pánuco Forward | 2,398 → 3,824 | 28 | 649 → 1,043 | 468 → 424 m | 546 → 872 |
| Castle Creek | 1,378 → 2,159 | 15 | 334 → 666 | 118 → 107 m | 311 → 489 |

These are positions read from the finished files. Project standing spectators onto the road centreline and measure along the route. Sample heading over a 6 m chord every metre from the green light. Rank absolute heading changes of at least 35° over 44 m and keep peaks more than 70 m apart. Count people within 35 m on either side of each peak along the route. Seven of the 55 bends had no spectators in that interval. Three remain clear at 2.129 and 3.390 km on El Habal and 4.711 km on Pánuco. The banks and run-outs also limit placement along Pánuco from 10.468 to 10.892 km.

All 18 file hashes and the native package dependencies passed verification. The original dressing cells retained their digests in order. The only changed existing package in each stage was the level map linking the new cells. The world, timing, original people, 26 runners, tape, signs and 154 replay cameras were retained. Every standing spectator has a matching contact box. The three photo pixel and menu checks passed. Static checks matched each installer's embedded runtime, maintenance tool and recipe against their build hashes.

Before release, test a driver-owned update and recovery in isolation. Drive the three courses in offline Free Practice. Check crowd visibility, sound, replay views, contact and escape behavior, and compare frame times around the busiest bends. The file checks cannot establish those results.

## Edition 6 stage details

El Habal keeps its photo and adds 368 m of gravel across the original elevation survey. The layout includes nine moved fixtures, 31,097 additional scenery placements, a relocated finish crowd and two more replay cameras. The flying finish at station 6,240 m leaves 283 m to stop control. Pánuco and Castle Creek reuse their approved edition 5 recipes byte for byte. All three use the Windows 0.3.0 runtime with the world 5 and dressing 10 changes listed in [package_trial.py](package_trial.py). The installer verifies six fresh file digests per stage and assigns paint priority 87. The stage IDs stay the same for updates. Installer filenames start with Contour so the running setup application does not match the ACR process check.

All three EXEs passed the embedded resource check while the game-running guard remained active. Each extracted installer reconstructed its six files independently from Steam build 26756580. All 18 digests matched. The photo checks verified all three frames and the separate menu entries. El Habal had 1,266 standing spectators, eight runners and 12 distance boards. Pánuco had 2,398, 14 and 24. Castle Creek had 1,378, four and 12.

Confirm guide visibility, the full escape animation, contact penalties and stopped resets, braking room on El Habal and performance in offline Free Practice. See the [driving checklist](../docs/beta.md#driving-acceptance).

## December public beta

Edition 5 retains the three reviewed source archives, loading photographs, local build digests and menu identities. It gives the distributed stage overlays a new priority (86) and the installers public names. Run the executables with `--verify` to check the embedded resources. All three passed. The three packaged runtimes rebuilt all 18 expected files independently against the supported Steam installation in isolated workspaces. The photo and menu check passed for one, two and three stages. These checks establish the contents of the builds. Driving, presentation and hardware performance still require separate testing.

## Reconstruction evidence from edition 3

The previous photo-free experiment isolated the game-package data from the original stage instructions. Its results below describe that earlier edition. The current [checksums](checksums) include the photos.

[compare_source.py](compare_source.py) checks the frozen original's per-package digest inventory and hashes the six files on disk after a fresh rebuild. It requires the same identity, revision, writer versions, placement and cell counts, and timing gates. Each original and rebuilt world contained 167 named packages. All counts include the world and painting together. The mutable local menu is checked separately.

| Stage | Authored placements | Asset references, distinct | Matched named packages | Intentional exclusions |
| --- | ---: | ---: | ---: | --- |
| El Habal | 698,386 | 47 | 15,566 | One loading photo |
| Pánuco Forward | 1,338,083 | 38 | 11,847 | One loading photo |
| Castle Creek | 574,482 | 31 | 12,454 | None |

Castle Creek matched all six original file hashes. On the other stages only the painting index and data container changed, as expected when the image package was removed. Each file set matched its six corresponding checksums at the time. All three EXEs passed `--verify`. See [reproduction steps and measured times](README.md).

### Edition 3 Windows checks

The Castle Creek kit also rebuilt all six files from its own extracted runtime in a separate workspace. The isolated three-stage menu and ownership test reused the fresh, fully rebuilt local files at the child-process boundary. It rechecked file hashes, applied reviewed plans to a disposable Steam fixture, verified all three Forward links and no custom loading images, and repaired one deliberately removed private file. The menu grew from 60 to 63 entries. The fixture simulated a closed game and used a temporary HKCU test key outside Installed apps. It did not repeat the complete multi-minute cook on every repair. Upgrade and interrupted-update results from the earlier binary trial do not establish that the new source edition can upgrade on a driver's machine.

## Release questions

- **Game permission.** [ACR's EULA](https://store.steampowered.com//eula/3917090_eula_0) sections 5 and 6 address artwork, modification, adaptation and extraction, including exceptions. The [published modding guidance](https://assettocorsa.gg/assetto-corsa-rally-ea-06-out-now/) describes liveries. We have not established authorization for this stage workflow. The absence of extracted assets in a recipe does not establish permission to modify the local game. This independent beta carries no publisher approval. A review of the local processing workflow remains open.
- **Sources and notices.** The [stage release](https://github.com/generaljudas/contour-track-painter/releases/tag/stages-2026.12.1) includes the three road databases, the North Wales hillside data, [Welsh survey and map credits](../app/sample-data/showcases/README.md), USGS 3DEP and BRouter credits, the shipped kit sources and matching decoder source. Preserve the [OpenStreetMap terms](https://www.openstreetmap.org/copyright) and [runtime notices](../docs/licensing.md). Stage photos carry no separate license for independent reuse.
- **Acceptance.** The Windows beta is unsigned. Independently test setup, Installed apps, updates, recovery and removal on another PC, then load and drive each stage in offline Free Practice, including timing, pacenotes, replays and performance. No live install or driving acceptance is implied by the comparisons.
