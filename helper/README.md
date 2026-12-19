# Contour Wizard

When you open your first painting after installing the version that introduces Contour Wizard, a short note appears in the first-track guide or above the bottom-right **Contour Wizard** button. Choose **Open Wizard** to type your idea. The note appears once per local profile, including for people who turned off the guide. You can always reopen the Wizard from the footer. Without a connected Codex host, the Wizard starts on **Quick tweaks** for local previews.

## New feature

Open a painting and choose **Contour Wizard → New feature** in a wizard build. Describe what the new tool should do. **Build my idea** sends up to 480 characters to Codex. Try “Make a hill climbing game. Find three separate 200 m climbs, mark their summits, and award points for each one I check off.” After generation and a sample road test the feature runs in your open editor. Ask for another change to revise its code. **Previous version** switches between the two latest versions. **Start over** clears the local preview. It does not refund or stop a generation already in progress.

**Send for review** opens a second screen. Inspect the proposed title and source, which can include details you typed. Confirming publishes the exact generated feature as a public GitHub draft pull request on its own branch. It does not publish the track or a separate prompt transcript. This button needs an enabled publisher. Previews are temporary. Send a version you like before closing or reloading the app, or before its one-hour review window ends.

The feature is a new JavaScript program. It can implement its own logic, interface, state, plots, navigation and Plan markers. Its [interface](codex.mjs) provides a sampled road, station and limited placement geometry. It cannot rewrite arbitrary application files, access the native bridge or edit a draft. New native integration points still require a maintainer. [Corner Scout](features/corner-scout.json) was written by Codex through the same interface and can be tried without a provider.

### Build and try locally

Run these commands from the repository root on Node 24 with a current Codex CLI on your PATH.

```powershell
npm ci --prefix helper/runtime --ignore-scripts --no-audit
node helper/runtime/build.mjs
node helper/runtime/test.mjs
node helper/build-preview.cjs
node helper/preview.mjs
```

On a trusted personal machine, open [the personal preview](http://127.0.0.1:4185/). It uses the [public El Habal survey](../app/sample-data/showcases/README.md), illustrated assets and an in-memory painting. No game installation is needed. It uses the local [Codex CLI](https://developers.openai.com/codex/noninteractive/) login for generation. It runs ephemeral read-only requests from a temporary directory with shell tools, apps, plugins and subagents disabled. Each generation can consume account usage. Sharing is simulated. Close the process when done. Do not forward or share this personal server. It trusts the local machine. The standalone HTML file alone supports the included example.

For the actual desktop editor build a fresh host using `build/BuildHost.ps1` with its normal SDK and output parameters plus `-Wizard`. This copies the generated engine and QuickJS license text into that build. The ordinary host build omits the optional engine.

### Shared host

Use the separate server below with `HELPER_CODE=enabled`, an API key and a positive shared budget. No CLI or personal login is used on this path. Install the pinned runtime dependencies on this host too. The [Codex model](https://developers.openai.com/api/docs/models/gpt-5.3-codex) receives the idea, the feature interface and the prior generated code when revising. It never gets the local road or placement samples. Generation uses the Responses API with no tools, storage disabled and a 5,200-token output ceiling. Each code request reserves 15 cents against the same ledger as layout requests. The two paths share a 20-attempt daily limit per invitation. Model access and actual charges need separate verification.

The server holds each version in process memory for one hour. Use a single process. A separate child with an empty environment and restricted file reads tests a synthetic road and the first available button in QuickJS. The browser runs each interaction in a fresh QuickJS WebAssembly worker, with 8 MiB guest heap, a 150 ms interruption target and a three-second outer timeout. The editor reconstructs validated elements without executing the source in its own JavaScript environment. These checks do not establish that the feature is correct or safe for production. Review generated code and isolation before wider deployment.

The publisher checks the invitation, job ID and content hash before adding a single inert JSON file under `helper/features/`. It accepts no source or path from the submission request. A merged feature appears in the examples after the next wizard build. Review and release are independent.

## Quick tweaks

Open a painting and choose **Contour Wizard** in the bottom right. Try “Give me jump buttons every 50 m and show elevation”. Use the new buttons or click the chart to navigate, then type “Make that 75 m”. The chart shows the whole survey from the same origin as the route slider. The height and grade readout follows the slider, including approach and runoff. The profile uses 301 samples and grade uses up to 10 m on each side.

**Try it** matches common phrases locally. It can change jump spacing (1–1000 whole metres), the elevation profile, toolbar size, selection contrast, asset names, thumbnails and Plan wheel zoom. Check the list after each request because the parser may understand only part of a sentence. Try an example if the wording is ambiguous. Quick tweaks cannot run arbitrary programs, change scenery, save a draft or start a build.

- **See original** compares with the last kept layout. **Undo** steps back through this preview. **Discard** cancels it. These actions leave your map position and painting history alone.
- **Keep for me** stores only these settings in local browser storage for this Contour profile. Restore defaults to remove the customization. Closing the helper minimizes it. Unkept changes disappear when the app restarts.
- **Copy layout** copies a short line of settings. Paste that line in another helper and choose **Try it** to preview the complete layout. No credentials, painting, route or request text are included.

## Optional pilot host

The helper works without a server. For the two optional online actions, run `node helper/server.mjs` with Node 24 from a reviewed public checkout. The server listens on 127.0.0.1 port 4181. Forward only POST requests for `/api/helper` through HTTPS. Disable logging of request bodies and authorization headers. Use one process and a durable private `.local/helper/pilot.sqlite` database.

Issue each tester a different random 32-byte token encoded as hex. Give only its SHA-256 digest of the hex string to the server via `HELPER_INVITES`, comma separated. The tester sets `CONTOUR_HELPER_URL` to the HTTPS origin and `CONTOUR_HELPER_INVITE` to the original token before launching the app. The bridge also allows HTTP on 127.0.0.1 for local checks. Remove a digest and restart the server to revoke access. Never commit credentials or package the hosting environment.

**Ask AI** requires a server-only `OPENAI_API_KEY` and positive `HELPER_BUDGET_CENTS`. The model receives up to 240 characters of request text and the current layout, with no tools. Only validated fields affect the app. The SQLite ledger reserves two cents per attempt, even on failure, up to 20 attempts per invitation in 24 hours. The total allowance defaults to zero, tops out at 10,000 cents and never resets automatically. These are internal accounting units. Verify actual API credit availability, model access, prices and billing separately. Losing the database loses the count.

**Send for review** requires `HELPER_PUBLISH=drafts` and a server-only `HELPER_GITHUB_TOKEN` restricted to Contents and Pull requests write access in this public repository. Protect main and require review. Enable only after the baseline [preset list](../app/ui/helper_presets.js) exists on main. For quick tweaks a second explicit action publishes the checked options as a new optional preset in a draft PR. The publisher checks that file against public main, creates a feature branch, updates only that file and opens a review. Personal prompts and track data stay out of the PR. The ledger limits proposals to two per invitation and six total per rolling day, blocks duplicate layouts and counts failed attempts. Check GitHub for partial submissions before retrying. Merging and releasing are separate decisions.

The ledger stores invitation digests, action names, timestamps and proposal fingerprints. Do not put production tokens on a contributor machine. Use a separate test host before a pilot. Run `node app/test_helper.mjs` to exercise the local parser, layout exchange, mock providers and invitation limits offline. Real API billing, live publication and a packaged Windows walkthrough need separate verification.
