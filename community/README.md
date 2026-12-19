# Contour Workshop pilot

People who paint can try a change inside Contour, compare it with the original, then propose that exact version. Drivers can point to the place where they noticed something in ACR without installing the editor. Both paths leave the final decision with a maintainer.

## Try the app helper

Open a track in this branch and choose **Project → Community workshop…**. In **Try an app change**, choose a button or enter “larger tools and finer zoom”. Scroll in Plan, compare with **See original**, and return to the preview. Close the panel to keep working. **Reset** or restarting restores the editor defaults. No draft save is involved.

The local parser supports toolbar size, asset tile density, label size, selection contrast and Plan wheel zoom. It can recognize only part of a request. Read the changes before accepting. **Send description to AI** is optional and only appears when enabled. Only that button sends the description to the host and OpenAI. Neither the prompt nor model output is executed as code.

**Submit public draft PR** appears only on a publishing host. The confirmation lists the settings. The service validates them again, reads public main, checks that its defaults still match, creates a new feature branch, changes only [the defaults](../app/ui/community_defaults.js), then opens a draft pull request into public main. The proposal lists the settings without a name, prompt, painting or screenshot. Once merged, those defaults affect all users of a future build. Review for regressions and accessibility first. A release is separate. If publishing fails, check GitHub for a partial branch or PR before retrying.

## Try a stage change

1. In an isolated editor workspace, open **New Track → Showcase stages → El Habal → Open editable copy**. Use the current 6.20 km edition. Existing official driver projects and older surveys are excluded.
2. In **Project → Community workshop… → Stage pins**, type `EH1 3042 R tree` and choose **Go to pin**. The pin is 3,042 metres after the timing line, on the driver's right. The editor ruler includes the 40 m approach.
3. **Add to painting** places an olive tree 8 metres beyond the road edge on the surveyed ground if the editor permits it. Try Undo and Redo, then inspect Driver view. `EH1 1297 L stones` suggests rocks. `EH1 6150 R finish`, `turn` and `spectators` are review markers. They cannot alter a timing gate, road or crowd.
4. Only save a change you want. Check visibility, terrain, spacing, tape, crowd escapes and replay clearance before preparing an offline test build. The marker shows a proposal. Final placement and appearance require build validation and an ACR drive. No automatic install, merge or release.

When connected, a driver can use **/stage** with metres, side, idea and an optional note. Discord shows a private preview. **Share pin** posts the proposal to the designated channel with the driver's identity. The creator chooses **Load Discord pins** for the latest 30 shared codes or pastes one code. Notes stay in Discord. No Discord input can specify a mesh path, project file, script or install command.

## Operator setup

The client works offline. The optional Node 24 service uses built-in modules only. Keep its deployment and credentials private. There is no need to fork the product into a private repository. Run the service under a separate low-privilege account without access to the game, user drafts or a desktop profile.

- Run `node community/server.mjs` from a trusted checkout of the pilot. It listens on 127.0.0.1 port 4179. Use one process and persistent private storage at `.local/workshop/pilot.sqlite`. Never deploy the whole checkout as public static files. Terminate HTTPS, restrict request sizes, rate-limit both POST routes, and disable body, authorization and signature logging at the proxy. Keep only the two API paths reachable.
- Generate a separate random invitation for each participant. For example, run the following locally on a private operator terminal. Send the first value privately to one participant. Keep only the second value in the server invitation list. Rotate a leaked invitation by replacing its digest and restarting. Invitations are bearer credentials. Do not distribute one in an installer.

```sh
node -e "const c=require('node:crypto'),s=c.randomBytes(32).toString('base64url'); console.log(s,c.createHash('sha256').update(s).digest('hex'))"
```

- Set **WORKSHOP_INVITES** on the server to a comma-separated list of SHA-256 digests. Set **CONTOUR_WORKSHOP_URL** to the HTTPS origin and **CONTOUR_WORKSHOP_INVITE** to an individual invite in the environment of the pilot desktop process. The Python bridge accepts loopback HTTP only at 127.0.0.1. It never follows redirects. The desktop needs no provider keys.
- For Discord, register [stage.json](stage.json) as a guild command. Configure the Discord application’s interaction endpoint as `/discord` on the HTTPS host. On the server set **DISCORD_PUBLIC_KEY**, **DISCORD_GUILD** and **DISCORD_CHANNEL** to the app verification key and the designated server and channel IDs. Discord verifies the endpoint with PING. Signed interactions must be fresh. Participants can create 12 pins per rolling hour. The service stores the Discord user ID, pin, random ID and timestamps for ownership, throttling and display. Unshared pins expire after ten minutes. Shared codes expire after 30 days. Cleanup runs on new channel interactions. Channel messages have their own lifetime. Disclose this before inviting players.
- For AI, supply a dedicated restricted **OPENAI_API_KEY** and enable **WORKSHOP_BUDGET_CENTS** only on the server. The default is zero. Use 500 for a first $5 trial. The server reserves two cents per attempt against a cumulative ceiling of 10,000 cents, including errors, with at most 20 attempts per invitation in 24 hours. The allowance never resets automatically. At $100 that permits at most 5,000 small attempts across the group. This is an internal request allowance, not provider-enforced billing or a guarantee of free usage. Losing the database loses the count. Keep it when redeploying. Reconcile actual usage and available credits before raising the ceiling. The fixed [GPT-4.1 mini snapshot](https://developers.openai.com/api/docs/models/gpt-4.1-mini) receives at most 240 input characters plus the fixed instructions and schema, no tools, and a 128-token output limit. Review prices and limits before changing the model. Set the budget to zero and restart to disable spending.
- Only after the pilot is merged and reviewed, use a repository-scoped credential in **WORKSHOP_GITHUB_TOKEN** with Contents and Pull requests write permission for this repository. Prefer a short-lived GitHub App installation token with external rotation. Protect main, deny bypass and require review. Set **WORKSHOP_PUBLISH** to **drafts** to enable submissions. Remove that flag to stop. The host permits two submissions per invitation and six total per rolling day. Identical settings are suppressed for a day. Failed attempts count. The SQLite ledger retains invitation hashes, action names, timestamps and change fingerprints for limits. Protect and back up this ledger. It contains no prompts or raw invitations.
- [OpenAI subscription credit eligibility and activation](https://developers.openai.com/api/docs/guides/chatgpt-api-credits) · [API key handling](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety) · [Discord interactions](https://docs.discord.com/developers/interactions/overview) · [GitHub pull requests](https://docs.github.com/en/rest/pulls/pulls)

## Rollout plan

**First, observe five people.** Invite two active painters and three quiet drivers. Ask a painter to make zoom less sensitive. Give drivers a ten-second clip with a distance marker and ask which side needs attention. Allow private previews and never require voice. Measure completion, time to first visible change, repeat participation and how many proposals survive review. Keep a manual tally with consent. Avoid judging success by PR count.

**Then close the loop.** Return a matching before/after Contour view to the original thread and, after a reviewed build, a clip from ACR. Add a map showing accepted edits with opt-in credits, anchored to the stage revision. Prioritize this visible feedback before expanding beyond one route. Add Discord sign-in and invite redemption before recruiting the whole group. Keep a non-public path for tentative suggestions.

**Then experiment with larger features.** If people repeatedly ask for tools outside the five settings, queue one narrowly scoped editor task at a time in a disposable worker. Use a clean public main checkout, synthetic fixtures, no operator secrets, no game or draft access, constrained network and compute, and separate review of the diff. Show an isolated interactive preview before explicit submission. A separate publisher can create a draft PR after path checks and tests. Never run model-authored scripts inside the editor or the credential-bearing service. This worker and live shared cursors are future work.

## Verification

Run `node app/test_community.mjs` for the signed Discord interaction, settings, malicious input rejection, concurrent allowance and GitHub request rehearsals. Run `python -B build/OfflineChecks.py` with the normal development dependencies. Both are offline. Before a public pilot, verify real Discord permissions and message delivery in a test guild, one metered model request, staging and production invitation separation, a real signed-in publisher trial, recovery from partial GitHub responses, and a packaged Windows walkthrough. Use a fresh copy for the first game test.
