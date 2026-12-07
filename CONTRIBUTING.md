# Contributing

Start with [the roadmap](docs/roadmap.md), [developer setup](docs/development.md) and [architecture](docs/architecture.md). Read [AGENTS.md](AGENTS.md) for safe local workflows. Contour is a tester preview, so a useful contribution explains the user problem, supported workflow and what would confirm the change works.

Report app/game versions, source/project type, reproduction steps, expected/actual behavior and the last successful save/build/install phase. For rendering/performance, include hardware, settings, route location and comparable measurements. Review logs before sharing; omit paintings, saves, credentials and game content unless a permitted, sanitized reproduction is explicitly needed.

Use focused branches and commits. Preserve manual saving, revision checks, independent project IDs, native asset validation and reviewed install plans. Use a new isolated workspace for tests, and prefer [the automation API](app/AUTOMATION.md) for repeatable inspection. Keep package verification, driver observations and frame-time measurements separate.

A pull request should state what changed, why, relevant test results, project schema compatibility, recovery effects and remaining runtime uncertainty. When changing a route source, preserve provenance, verify the catalog hash and record whether it has received a full drive. Keep new dependencies, package contents and their notices in sync. Read [licensing status](docs/licensing.md) before external contributions or redistribution.
