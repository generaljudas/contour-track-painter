# Contour Wizard

## Sponsored access from a Windows PC

The dedicated launcher serves the editor only. Nobody needs a GitHub account, an invitation, a personal API key or a local Codex installation. Public generation and GitHub publishing are separate. The sponsored launcher leaves publishing off.

1. Install the pinned runtime dependencies below, then run `helper/PrepareSponsor.ps1 -NodeRuntime <folder>` with a Node 24 folder containing node.exe and LICENSE.txt. It stages the service in `%LOCALAPPDATA%\ContourWizardHost`. Stop the service before updating it. Keep this directory private and backed up. The database under `.local/helper` contains the cumulative spending ledger. Removing it loses the accounting history.
2. Run **Start Wizard Local.cmd** and supply a dedicated project API key at the hidden prompt. For a local desktop test set `CONTOUR_HELPER_URL=http://127.0.0.1:4181` in the process launching Contour. Never forward the local test port.
3. For public service, create a dedicated Windows OpenSSH Ed25519 key called `wizard_ed25519` in the host directory. Register only its .pub text on [ngrok SSH Public Keys](https://dashboard.ngrok.com/ssh-keys). Save the assigned hostname without a scheme or path as plain text in `domain.txt` alongside the key. Stop local mode. **Start Wizard Public.cmd** uses the [SSH reverse tunnel](https://ngrok.com/docs/gateway/agent/ssh-reverse-tunnel-agent) with the verified US gateway key and the explicit hostname. Keep the window open. Closing the service or tunnel stops access. The SSH child receives only Windows system, ProgramData and profile paths.
4. Verify the assigned HTTPS domain using a test request. Set the public [Wizard directory](../docs/wizard-host.json) origin to that exact HTTPS origin without a trailing slash via reviewed change to main. Only a single ngrok-free.app or ngrok-free.dev hostname is accepted. Keep control of that domain. Set the origin to null before retiring it and allow for cache expiry. Clients discover the endpoint on Wizard open. Existing explicit environment settings override discovery.

### Remember the sponsor key on Windows

Add `-RememberKey` to `PrepareSponsor.ps1` to let the staged Local and Public launchers remember the project key after one masked entry. Without this option, a new installation prompts per session. A previous session-only key cannot be imported automatically. Once saved, the same Windows account can reuse it across launches and host updates. A process-provided key takes precedence and is never copied into the cache.

The launcher uses [Windows data protection](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/convertfrom-securestring?view=powershell-5.1) to encrypt `%LOCALAPPDATA%\ContourWizardHost\.local\openai.dpapi`. Programs running as this Windows user could still decrypt it. Keep the host directory private. The key is never included in a Contour package or sent to testers. The private publisher and GitHub token do not use this cache.

Run **Forget Wizard Key.cmd** to clear the saved copy, then restart the host to replace the key. This leaves the usage ledger intact. Removing a saved copy does not revoke the key with the provider. Test with `powershell.exe -NoProfile -NonInteractive -File build/TestWizardKey.ps1` using a synthetic key.

The launchers default to 10,000 cents of cumulative estimated reservations with no automatic refill. Lower it with `-BudgetCents` when calling StartHost.ps1. Check actual project billing and set alerts separately. The installation ID is resettable. Assume direct API callers can imitate the client. Public mode requires the final HTTPS and client IP values [appended by ngrok](https://ngrok.com/docs/gateway/endpoints/http). The shared ledger, network thresholds, moderation and concurrent-job limits still apply. Trust is granted manually, never from a client flag.

The development build keeps personal versions and numeric preferences in local WebView storage. The API version is independent of the application release. Legacy v1 tools are imported on first change and their original shelf remains available to the older app. The new shelf is authoritative for this build. Edits made by downgraded clients are not synchronized. Session history and publication tickets remain separate.

A sponsor with `personalTools: 1` accepts `createTool` for new builds, gallery refinements and individual repairs. The explicit repair action sends only the brief and previously kept title and source. The host checks their structure, screens the request, reserves normal generation quota and tests the generated candidate. Clients never provide the artifact used for publication. The older `create` path keeps the original compiler instructions. Stage matched client and host sources together. [Current limitations](../docs/wizard-roadmap.md)

When you open your first painting after updating from a version before 0.3.7, a short note appears in the first-track guide or above the bottom-right **Contour Wizard** button. In 0.3.8 choose **Open chat** and type your idea. The note appears once per local profile, including for people who turned off the guide. You can always reopen the Wizard from the footer. Use **••• → Quick tweaks** for local layouts, even while offline.

## Personal editor experiments (0.3.7)

The Wizard embeds a separate private WebView alongside chat in the main window. Try the Halfway example from **•••** offline, or discuss an idea and reply **yes** to preview it on a generated practice road. The desktop keeps up to 21 versions on this profile. Undo and redo switch copies. Building from an earlier version replaces the redo path. Choose **Back to painting** to leave the preview. No patch is applied to the installed editor.

The sponsored launcher enables experiments. For a private server, also set `HELPER_EDITOR=enabled` alongside normal coding and chat settings. Stage the matching UI sources with PrepareSponsor. A build uses one daily attempt and reserves 45 estimated cents plus screening. Chat and checking have separate reservations. Reservations are estimates, not provider invoices. The host sends only the requested change and current public editor source with prior edits to Codex. Versions are keyed by the installation and expire after seven days. Cleanup runs on editor requests. Locally stored previews can still open against a matching editor. Keep private content out of requests.

**Suggest for everyone** opens an editable message for the team. The agreed plan stays with each local revision as the starting draft. **Send request** stores the message (up to 1,000 characters) and test confirmation with the exact host-generated version in the persistent private inbox. The host accepts no replacement source, project, chat history or GitHub credentials from this request. The message stays out of the GitHub draft. The limit is three requests per installation and 30 total per rolling day. Requests survive experiment expiry.

Upgrade the host and review tool before distributing the desktop update. At startup the host adds a nullable request_text column to the existing inbox and advertises editorRequests in its status. Older clients can still submit a benefit category. New clients keep previewing on an older host but explain that sending needs a host update.

From the host root use `bin/node.exe helper/review-editor.mjs list` and `bin/node.exe helper/review-editor.mjs inspect ID`. Inspect every edit as untrusted source before publishing, including possible execution by CI. Only after approval, run `bin/node.exe helper/review-editor.mjs publish ID REVIEWED_DIGEST` in a separate owner process with a repository-scoped HELPER_GITHUB_TOKEN (contents and pull requests write). The tool checks the source on public main and creates one branch, commit and draft pull request. Check GitHub before retrying a failed publication. No publisher credentials are needed by the sponsored process. Never enable automatic execution of submitted code on the sponsor machine.

## New feature

Sponsored chat can discuss changes to the editor itself, including work beyond preview tools. When a creator describes friction, clarify their goal and help them turn it into a testable change request. A change request in the reply is text the creator can copy. It does not submit anything. Building a tool remains a separate, independently checked action. Keep the product facts in [scope.mjs](scope.mjs) aligned with the [guide](../docs/getting-started.md) and [roadmap](../docs/roadmap.md).

Open a painting and choose **Contour Wizard → ••• → Personal tools & analysis** in a Wizard build. Pick an opportunity, describe a problem or write an original idea. Suggestions change locally for route planning, Driver view and scenery editing. **Send** discusses one idea and can propose a brief. **Build my idea** independently checks up to 480 characters and starts generation if feasible. Try “Find three separate 200 m climbs, mark their summits, and let me check each one off.” After generation and a sample road test the feature runs in your open editor. Ask for another change to revise its code. **Undo change** and **Redo** switch versions without generation, retaining up to 20 prior steps for this session. A new successful revision replaces the redo path. **Start over** clears the local history. It does not refund or stop a generation already in progress.

**Send for review** opens a second screen. Inspect the proposed title and source, which can include details you typed. Choose the benefit and confirm that you tested the current version. Only a fixed benefit category and self-reported test confirmation accompany the feature or layout in its public GitHub draft pull request. This does not prove a drive or successful cook. It does not publish the track or a separate prompt transcript. This button needs an enabled publisher. Send a version you like before closing or reloading the app, or before its one-hour review window ends.

The feature is a new JavaScript program. It can implement its own logic, interface, state, plots, navigation and Plan markers. Its [interface](codex.mjs) provides a sampled road, station and limited placement geometry. A button may request a bounded scenery preview in API v1. Only the trusted editor can apply the reviewed result to an unsaved painting. The program cannot write files, access the native bridge or save a draft. New native integration points still require a maintainer. [Corner Scout](features/corner-scout.json) was written by Codex through the same interface and can be tried without a provider.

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

Use the separate server below with `HELPER_CODE=enabled`, an API key and a positive shared budget. No CLI or personal login is used on this path. Install the pinned runtime dependencies on this host too. The [Codex model](https://developers.openai.com/api/docs/models/gpt-5.3-codex) receives the idea, the feature interface and the prior generated code when revising. It never gets the local road or placement samples. Generation uses the Responses API with no tools, storage disabled and a 5,200-token output ceiling. Each accepted code request reserves 15 cents plus one cent if it used the separate scope model. Model access and actual charges need separate verification.

### Development brief and contributor access

Maintain the [development brief](../app/ui/wizard_brief.js) with the runtime contract. Deploy the client and service together. Older clients cannot handle guidance replies or the required review confirmation. A feature can analyze samples, display its own controls or mark positions. It cannot change a physical surface, write a file or cook a stage. A slope chart cannot verify individual bumps. Existing controls and Corner Scout should be tried before generating duplicates.

The host can defer an unsupported system, suggest a smaller task, or ask for clarification. Suggestions only fill the editor. The participant must submit again before any alternative is built. Relevant deferrals never cause a strike. A classifier can still make mistakes. The isolated runtime limits actual capabilities independently of the classifier.

After reviewing evidence of experience, the operator can run `node helper/admin.mjs trust DIGEST` to admit integrated multi-step analysis and `node helper/admin.mjs untrust DIGEST` to revoke it. Inspect with `node helper/admin.mjs list`. Only the host assigns trust. It never unlocks native changes, bypasses moderation or raises quotas. No automatic promotions based on client activity.

### Request limits and suspensions

Both online creation paths run on the operator's service. Narrow checks for obvious physical changes, off-topic use and instruction overrides run before any model call. A short [scope classification](https://developers.openai.com/api/docs/models/gpt-6.1-terra) screens other requests with a fixed decision list and a 120-token output limit. It sees the request, mode and prior feature title, if applicable. It has no tools. A provider error stops the request without a strike. The generation instructions also reject unrelated tasks.

- Planning accepts 3,000 characters and 32,000 characters of context. The complete thread stays in editor memory until reset or exit. The structured planner has no tools, returns plain text and a proposed brief, and reserves five estimated cents per model call. Planning allows 12 messages per minute and 120 per rolling day per member, with separate network limits of 60 and 500. Planning remains available at the build cap.
- Each invitation allows four checks per minute and up to its daily generation limit plus 20 checks per rolling day, including refusals. The default generation limit is 20 per rolling day. Only reserved layout and feature calls count against it, including failed generations. Checks may still consume shared budget. Existing ledgers use the same reservations to calculate remaining attempts.
- Each identified IP allows 30 attempts per minute and 100 per rolling day. Three admitted requests can run simultaneously across the entire service, with one per invitation.
- Three explicit off-topic or abuse decisions in 24 hours suspend the invitation for 24 hours. Repeating this within 30 days of an earlier automatic suspension causes a seven-day suspension. Ordinary failed builds and requests for clarification carry no strikes.
- Suspended invitations cannot generate new features or send contributions. The existing preview can still be viewed. The SQLite ledger retains suspension decisions across restarts.
- The operator can use `node helper/admin.mjs list` to inspect invitation digests and suspensions, `node helper/admin.mjs ban DIGEST` to suspend an invitation indefinitely, or `node helper/admin.mjs unban DIGEST` to restore it and clear strikes. These commands use the private host database. There is no browser administration endpoint.

### Additional attempts for active contributors

The Wizard shows remaining daily attempts for the connected invitation. At the limit, **Request more attempts** allows the painter to enter a nickname, describe their progress and optionally include a link to a screenshot or contribution. Their request is placed in the private host queue. It includes the service's number of successful previews in the last 24 hours and the latest verified feature title at the time of the request. Nicknames and evidence links are self-reported. The participant can share their request reference with the maintainer in Discord and use **Refresh** in the Wizard to check for approval.

On the operator host, use:

```
node helper/admin.mjs requests
node helper/admin.mjs approve REFERENCE 40 7
node helper/admin.mjs decline REFERENCE
node helper/admin.mjs reset-limit INVITATION_DIGEST
```

The example grants 40 attempts per rolling day for seven days. Approval accepts a cap from 21 to 100 and a duration from one to 30 days (one day by default). It must exceed both current usage and the current limit. The daily allowance automatically returns to 20 at expiry. The owner may reset it early. All invitation suspensions, minute and IP limits, and shared budget checks continue to apply. Requests consume no generation credits. An invitation can have a single pending request and can request again at its new limit after approval. Declined requests have a 24-hour cooldown.

Behind an HTTPS reverse proxy, set `HELPER_TRUST_PROXY=1` only when the local proxy **replaces** the `X-Contour-Client-IP` header with the actual connecting address and prevents external access to the loopback service. For example, with a directly internet-facing Nginx proxy use `proxy_set_header X-Contour-Client-IP $remote_addr;`. Any additional proxy in front needs its own verified real-IP configuration. The default uses the socket address and ignores forwarded addresses. If the service is proxied without this setting, participants share the proxy's IP limit. Rate limits use a keyed digest of the address. Shared networks and changing addresses are common, so automatic suspension is by invitation. Remove an invitation from the configuration if it was leaked. Keep the database private.

The server holds each version in process memory for one hour. Use a single process. A separate child with an empty environment and restricted file reads tests a synthetic road and the first available button in QuickJS. The browser runs each interaction in a fresh QuickJS WebAssembly worker, with 8 MiB guest heap, a 150 ms interruption target and a three-second outer timeout. The editor reconstructs validated elements without executing the source in its own JavaScript environment. These checks do not establish that the feature is correct or safe for production. Review generated code and isolation before wider deployment.

The publisher checks the invitation, job ID and content hash before adding a single inert JSON file under `helper/features/`. It accepts no source or path from the submission request. A merged feature appears in the examples after the next wizard build. Review and release are independent.

## Quick tweaks

Open a painting and choose **Contour Wizard** in the bottom right. Try “Give me jump buttons every 50 m and show elevation”. Use the new buttons or click the chart to navigate, then type “Make that 75 m”. The chart shows the whole survey from the same origin as the route slider. The height and grade readout follows the slider, including approach and runoff. The profile uses 301 samples and grade uses up to 10 m on each side.

**Try it** matches common phrases locally. It can change jump spacing (1–1000 whole metres), the elevation profile, toolbar size, selection contrast, asset names, thumbnails and Plan wheel zoom. Check the list after each request because the parser may understand only part of a sentence. Try an example if the wording is ambiguous. Quick tweaks cannot run arbitrary programs, change scenery, save a draft or start a build.

- **See original** compares with the last kept layout. **Undo** steps back through this preview. **Discard** cancels it. These actions leave your map position and painting history alone.
- **Keep for me** stores only these settings in local browser storage for this Contour profile. Restore defaults to remove the customization. Closing the helper minimizes it. Unkept changes disappear when the app restarts.
- **Copy layout** copies a short line of settings. Paste that line in another helper and choose **Try it** to preview the complete layout. No credentials, painting, route or request text are included.

## Optional pilot host

The helper works without a server. For online actions, run `node helper/server.mjs` with Node 24 from a reviewed public checkout. The server listens on 127.0.0.1 port 4181. Forward only POST requests for `/api/helper` through HTTPS. Disable logging of request bodies and authorization headers. Use one process and a durable private `.local/helper/pilot.sqlite` database.

### Entering the API key

Create a dedicated OpenAI project key for the Wizard, with only the required Responses API permissions. On a Windows operator host, configure the invitation digests, budget and feature flags first, then run `powershell.exe -NoProfile -File .\helper\StartHost.ps1`. The script asks for the API key using masked input, and for the GitHub publisher token only if publishing is enabled. It supplies the key to the service process, does not write it to disk, and clears secrets it entered from the launcher environment when the service exits. Existing process environment secrets can also be used.

On a hosted service, use its protected environment secret settings to supply `OPENAI_API_KEY` and, if enabled, `HELPER_GITHUB_TOKEN`. Restrict access to the operator account. Rotate credentials on the host. Contributors receive individual Wizard invitations, never the provider credential. The personal loopback rehearsal uses your local Codex login instead and should stay on your own PC. See [API key safety](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety).

Issue each tester a different random 32-byte token encoded as hex. Give only its SHA-256 digest of the hex string to the server via `HELPER_INVITES`, comma separated. The tester sets `CONTOUR_HELPER_URL` to the HTTPS origin and `CONTOUR_HELPER_INVITE` to the original token before launching the app. The bridge also allows HTTP on 127.0.0.1 for local checks. Remove a digest and restart the server to revoke access. Never commit credentials or package the hosting environment.

**Ask AI** requires a server-only `OPENAI_API_KEY` and positive `HELPER_BUDGET_CENTS`. The model receives up to 240 characters of request text and the current layout, with no tools. Only validated fields affect the app. The shared SQLite ledger reserves two cents per layout generation, 15 per feature generation and one per model scope check, even on failure. An obvious request rejected locally costs zero. The total allowance defaults to zero, tops out at 10,000 cents and never resets automatically. These are internal accounting units. Verify actual API credit availability, model access, prices and billing separately. Losing the database loses the count.

**Send for review** requires `HELPER_PUBLISH=drafts` and a server-only `HELPER_GITHUB_TOKEN` restricted to Contents and Pull requests write access in this public repository. Protect main and require review. Enable only after the baseline [preset list](../app/ui/helper_presets.js) exists on main. For quick tweaks a second explicit action publishes the checked options as a new optional preset in a draft PR. The publisher checks that file against public main, creates a feature branch, updates only that file and opens a review. Personal prompts and track data stay out of the PR. The ledger limits proposals to two per invitation and six total per rolling day, blocks duplicate layouts and counts failed attempts. Check GitHub for partial submissions before retrying. Merging and releasing are separate decisions.

The ledger stores invitation digests, action names, timestamps, proposal fingerprints, keyed network digests and suspension records. Additional-attempt requests retain their nickname, progress note, review status and allowance, together with recent successful preview titles. It contains no API keys or prompt transcripts. Do not put production tokens on a contributor machine. Use a separate test host before a pilot. Run `node app/test_helper.mjs` and `node app/test_wizard_guardrails.mjs` to exercise the local parser, layout exchange, mock providers, request scope, rate limits and suspension offline. Real API billing, live publication and a packaged Windows walkthrough need separate verification.
