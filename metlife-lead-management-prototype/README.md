# Japan Lead Management — standalone Prototype V2

The Japan generated-product preview from `metlife-lead-nurture-aiae`, copied into an independent folder. The original AIAE workspace is unchanged. This presents the application AIAE would generate, without its engineering stages or prototype approval screens. The standalone experience is Japan-only.

## Open

Double-click **index.html** in Chrome or Edge. No installation, build, server, or network connection is needed. Copy or share this entire folder; all runtime assets are included locally.

Use the floating **Demo Tour** button to start the guided walkthrough. Sign in and use the application's own navigation to explore independently.

- Japan opens at sign-in. Expand **Demo accounts** for sample Admin, Manager, Reviewer, and Viewer sign-ins. All use the sample password `Demo123!`.
- Aiko Tanaka (`advisor@example.test`) is the assigned reviewer for the sample decisions. The other Reviewer, Manager, Admin, and Viewer accounts can inspect the queue. Self-created demo accounts get Viewer access. The assigned reviewer also has sample operation and settings permissions for the end-to-end walkthrough.
- The signed-out Demo Tour shows read-only sample screens. The prototype checks access in the browser and records the signed-in actor with decisions. A connected candidate requires server-side session and permission enforcement.
- Changes are saved in this browser, independently of the AIAE engineering workspace. Use **Settings → Reset sample workspace** to restore the bundled records, or **Export workspace** to download your edited state for testing.

## Reusable data

The application includes all 4,410 intake records from the four supplied synthetic workbooks, 26 generated end-to-end workflow scenarios, seven applications and two post-sale journeys. All 30,100 analytics events are retained in the reusable data pack; uniquely matched events appear on their leads. Lists and operational queues are paginated and searchable.

The standalone workspace uses English for testing. Imported contacts have numbered display aliases, and their enquiry notes and prefectures are shown in English. Source workbook values remain available in the raw record data.

See [data/README.md](data/README.md) for the canonical JSON, CSV tables, source workbooks, data dictionary, source-quality cases, evidence rules and reproducible generator. Source-derived records and generated scenario evidence are distinguished, with workbook/row traceability. Source scores and permissions are never silently invented.

## Guided demo

**Demo Tour** offers two walkthroughs.

- **Demo Tour** is the 24-step workspace overview.
- **S1 Young Professional** starts with Maya Sato’s sample quote form. Follow the highlighted workspace controls and select Next in the floating guide to move the sample lead through intake, consent, G2 persona review, G1 content and revisions, two email sends, engagement, cadence, supplied-score thresholds, and G4 acceptance and first contact. The workspace shows the agent activity and lead status after each action. Alternate cases return to the main path afterward. The tour uses mock external events and scores and leaves the workspace data intact.

- **Back / Next** moves between screens with a spotlight and progress indicator. Workspace edits stay intact as you move through the guide and reload the app.
- The **chapter selector** jumps to a topic. **Tour options** offers restart and spotlight controls.
- **Hide** closes the panel for free exploration. The floating **Demo Tour** button resumes it. **Tour options → Restart from the first step** restarts the walkthrough. **Finish** ends the guide.
- **Page Down / Right arrow** advances; **Page Up / Left arrow** goes back; **Home** restarts; **Esc** hides the guide; **Alt+Shift+T** toggles it. Navigation shortcuts do not interfere with typing in fields.
- Tour links retain their step in the URL, so a specific step can be shared or reopened locally.

The records come from the supplied synthetic workbooks and generated workflow fixtures. Messages, model calls, service integrations, authentication, and policy outcomes are demonstrations, not connected production operations.

## Optional local hosting

From this folder run `python -m http.server 5176 --bind 127.0.0.1`, then visit `http://127.0.0.1:5176/`. Any static host can serve this folder as its document root.

## Verification

With Node.js 22+ and Chrome or Edge installed:

```sh
node --test --test-concurrency=1 dev/*.test.js
```

The checks open the independent copy over `file://`, cover desktop and mobile layouts, walk both tours through Finish, and exercise the Japan lead journey through reviews, consent, handoff, and a simulated sale. They also check that old India URLs open only the Japan product. The copied runtime retains shared sample models needed by the preview; the loader includes only the Japan preview page and its dependencies.
