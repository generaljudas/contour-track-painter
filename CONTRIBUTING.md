# Contributing

Start with [the roadmap](docs/roadmap.md), [developer setup](docs/development.md) and [architecture](docs/architecture.md). Read [AGENTS.md](AGENTS.md) for safe local workflows. Contour is a tester preview, so a useful contribution explains the user problem, supported workflow and what would confirm the change works.

Report app/game versions, source/project type, reproduction steps, expected/actual behavior and the last successful save/build/install phase. For rendering/performance, include hardware, settings, route location and comparable measurements. Review logs before sharing; omit paintings, saves, credentials and game content unless a permitted, sanitized reproduction is explicitly needed.

Use focused branches and commits. Preserve manual saving, revision checks, independent project IDs, native asset validation and reviewed install plans. Use a new isolated workspace for tests, and prefer [the automation API](app/AUTOMATION.md) for repeatable inspection. Keep package verification, driver observations and frame-time measurements separate.

A pull request should state what changed, why, relevant test results, project schema compatibility, recovery effects and remaining runtime uncertainty. When changing a route source, preserve provenance, verify the catalog hash and record whether it has received a full drive. Keep new dependencies, package contents and their notices in sync. Read [licensing status](docs/licensing.md) before external contributions or redistribution.

## Change workflow

1. Verify the development base and remote. Create a clean worktree for each change using `feature/topic`, `fix/topic`, `experiment/topic` or `integration/topic`. Keep experiments reproducible with a short note on the hypothesis, rejected approaches, survey and evidence. Preserve successful branch tips.
2. Commit one concern at a time with an imperative subject. Keep exceptions scoped to verified inputs. Update the user guide, architectural decisions, acceptance checks and notices with the code.
3. Run `python -B build/OfflineChecks.py` from a clean checkout with the [development prerequisites](docs/development.md). Record the separate Windows and stock-dependent checks relevant to the change. Open a pull request with the template. Review the whole diff from the intended base, including generated inputs, before merging.
4. Track implementation, automated checks, packaged execution, installed archive, in-game behavior, driver acceptance and publication separately. Cite a command or observation for each completed step. Mark inapplicable or outstanding steps explicitly. A change is ready to integrate when the scoped checks pass, the diff has been reviewed, recovery is understood and remaining risks are accepted by the maintainer.

## Distribution

After approval of the integration, freeze the source revision. Review its file-level changes against the latest public tag. Prepare a clean export on a branch based on the public tree so private history never travels with the export. Exclude private notes, credentials, local paths, generated assets, receipts and raw game files. Inspect compressed data too. Build from a fresh export, extract the ZIP and compare every manifest hash. Verify notices, corresponding source, clean setup, an upgrade, driver acceptance and recovery. Record source revisions and SHA-256 digests. Require separate release approval before pushing a public branch, signing off a tag or uploading anything. Preserve previous tags and assets. Verify the anonymous download and source tree after publication.
