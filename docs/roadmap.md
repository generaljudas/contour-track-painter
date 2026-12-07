# Contour roadmap

The immediate milestone is a supported LiDAR scan-to-drive workflow that a rally fan can use without coding or chat assistance. Start from the implemented alpha and preserve its manual saving and tested native vegetation path.

## First community preview

- [ ] Give new LiDAR stages a Wales-style bare-ground default. Compare a short unpainted sample in ACR against original Wales ground, then use compatible stock ground textures with masks or blending generated for the new terrain. Do not reuse masks tied to stock Wales terrain tiles. Keep the chosen ground recipe with the stage and shared drafts, and verify appearance, material dependencies, collision and load time before making it the default.
- [ ] Time the included Gold Hill Road sample on a fresh installation and reduce its donor-world cost. A local tester reported it looked good and loaded quickly; no timing was recorded.
- [ ] Validate the collision fix on another imported track and drive a suitable route; check both blended asset types, timing/finish/reset, lighting, streaming and FPS. The first test loaded but its marked ground was too steep to drive along.
- [ ] Reduce the fixed donor-world cost so a 20-yard painting test can be built and loaded as a genuinely small stage.
- [x] Vendor and pin the native reader/writer; read catalogs from the owner's game without development caches or a private reflection map.
- [x] Assemble a portable worker/runtime ZIP and guided setup, tested with isolated profiles and a relocated package.
- [x] Keep user workspaces separate from the app; add folder selection and minimum free-space checks.
- [ ] Validate prerequisites on an independent Windows PC; expand build-space estimates and update/recovery testing.
- [ ] Add visible progress and an unmistakable verified-install completion message naming the installed draft.
- [ ] Retain the simpler install screen, with technical file details expandable and exact-plan approval intact.
- [ ] Resolve the reported Ajo lighting/hue transition and verify visual road texture width in ACR.
- [ ] Measure editor/build/storage costs and repeatable in-game frame times; define release budgets from observations.
- [ ] Complete license/provenance review, contributor bootstrap, CI and release checksums/compatibility notes.
- [ ] Watch a fresh-machine tester import a scan, mark a route, paint, save, build, install, drive, restore and update using app controls alone.

## Small-group authoring

- [x] Add a versioned shared-project file with stable IDs and track/terrain/road/baseline hashes.
- [x] Export the common base and proposed painting without game assets or local paths.
- [x] Combine independent work; require conflict choices and reject mismatches, stale revisions and duplicate imports.
- [x] Save pre-combine recovery drafts, recover interrupted transactions and record accepted contributors.
- [ ] Add visual conflict previews, section/layer assignments, richer contributor history and baseline migrations.
- [x] Test target/source blending of two distinct draft files in the packaged app with recovery checkpoints.
- [ ] Pilot repeated blends and conflicts with community creators before considering live hosted editing. [Collaboration design](collaboration.md)

## Broader creation and community events

Expand input formats, environment presets, supported assets and performance controls through measured tests. General-purpose 3D modelling is outside the first alpha. Integrate verified track descriptors with [Quick Drive](https://github.com/generaljudas/acr-quick-drive) rather than importing its source checkout.

Supported multiplayer/event integration, reproducible event manifests and result validation are later work. The alpha uses offline Free Practice and creates no eligible ranked runs.
