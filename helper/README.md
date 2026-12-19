# Ask Contour

Open a painting and choose **Ask Contour** in the bottom right. Try “Give me jump buttons every 50 m and show elevation”. Use the new buttons or click the chart to navigate, then type “Make that 75 m”. The chart shows the whole survey from the same origin as the route slider. The height and grade readout follows the slider, including approach and runoff. The profile uses 301 samples and grade uses up to 10 m on each side.

**Try it** matches common phrases locally. It can change jump spacing (1–1000 whole metres), the elevation profile, toolbar size, selection contrast, asset names, thumbnails and Plan wheel zoom. Check the list after each request because the parser may understand only part of a sentence. Try an example if the wording is ambiguous. The helper cannot run arbitrary programs, change scenery, save a draft or start a build.

- **See original** compares with the last kept layout. **Undo** steps back through this preview. **Discard** cancels it. These actions leave your map position and painting history alone.
- **Keep for me** stores only these settings in local browser storage for this Contour profile. Restore defaults to remove the customization. Closing the helper minimizes it. Unkept changes disappear when the app restarts.
- **Copy layout** copies a short line of settings. Paste that line in another helper and choose **Try it** to preview the complete layout. No credentials, painting, route or request text are included.

## Optional pilot host

The helper works without a server. For the two optional online actions, run `node helper/server.mjs` with Node 24 from a reviewed public checkout. The server listens on 127.0.0.1 port 4181. Forward only POST requests for `/api/helper` through HTTPS. Disable logging of request bodies and authorization headers. Use one process and a durable private `.local/helper/pilot.sqlite` database.

Issue each tester a different random 32-byte token encoded as hex. Give only its SHA-256 digest of the hex string to the server via `HELPER_INVITES`, comma separated. The tester sets `CONTOUR_HELPER_URL` to the HTTPS origin and `CONTOUR_HELPER_INVITE` to the original token before launching the app. The bridge also allows HTTP on 127.0.0.1 for local checks. Remove a digest and restart the server to revoke access. Never commit credentials or package the hosting environment.

**Ask AI** requires a server-only `OPENAI_API_KEY` and positive `HELPER_BUDGET_CENTS`. The model receives up to 240 characters of request text and the current layout, with no tools. Only validated fields affect the app. The SQLite ledger reserves two cents per attempt, even on failure, up to 20 attempts per invitation in 24 hours. The total allowance defaults to zero, tops out at 10,000 cents and never resets automatically. These are internal accounting units. Verify actual API credit availability, model access, prices and billing separately. Losing the database loses the count.

**Suggest to the team** requires `HELPER_PUBLISH=drafts` and a server-only `HELPER_GITHUB_TOKEN` restricted to Contents and Pull requests write access in this public repository. Protect main and require review. Enable only after the baseline [preset list](../app/ui/helper_presets.js) exists on main. A second explicit action publishes the checked options as a new optional preset in a draft PR. The publisher checks that file against public main, creates a feature branch, updates only that file and opens a review. Personal prompts and track data stay out of the PR. The ledger limits proposals to two per invitation and six total per rolling day, blocks duplicate layouts and counts failed attempts. Check GitHub for partial submissions before retrying. Merging and releasing are separate decisions.

The ledger stores invitation digests, action names, timestamps and proposal fingerprints. Do not put production tokens on a contributor machine. Use a separate test host before a pilot. Run `node app/test_helper.mjs` to exercise the local parser, layout exchange, mock providers and invitation limits offline. Real API billing, live publication and a packaged Windows walkthrough need separate verification.
