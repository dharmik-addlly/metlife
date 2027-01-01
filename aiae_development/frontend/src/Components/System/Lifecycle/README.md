# Lifecycle code

Each module folder matches the sidebar. Stage component filenames use PascalCase
without spaces, such as `ImplementationPlan.jsx`. Sidebar labels retain their
readable display names.

```text
Lifecycle/
├── Requirements/
│   ├── Inputs.jsx
│   ├── ClarificationQuestions.jsx
│   ├── ContextReview.jsx
│   └── BusinessRequirements.jsx
├── Design/
│   ├── DataSources.jsx
│   ├── FieldMapping.jsx
│   ├── DataFlow.jsx
│   ├── ERDiagram.jsx
│   └── Architecture.jsx
├── Validation/
│   ├── TestCases.jsx
│   ├── InteractivePrototype.jsx
│   └── SyntheticTestData.jsx
├── Build/
│   ├── ImplementationPlan.jsx
│   ├── CodeBuild.jsx
│   └── CodeEditor/
├── Handover/
│   ├── ApplicationTesting.jsx
│   └── Handover.jsx
├── Shared/
│   ├── LifecycleStage.jsx
│   ├── ReviewDocument.jsx
│   ├── stages.js
│   └── state/
└── navigation.js
```

Stage-specific editors, diagrams, and helpers live beside their stage.
All application stylesheets live in `src/assets/css`; stage files import their
stylesheets from that folder.
`Shared` contains the common lifecycle controller, document/table rendering,
approvals, review notes, history, and progress utilities. `Shared/state` owns the
existing API endpoint definitions, commands, polling, streaming, and workflow hooks.

`navigation.js` defines the five sidebar sections and their existing route paths.
`Shared/stages.js` maps those paths to the existing artifact kinds, backend stage
identifiers, commands, and approval actions. Folder and filename changes do not
change the URL paths or API contracts.

The project layout renders Inputs and Clarification questions directly. Saved
artifact stages use `Shared/LifecycleStage.jsx` to coordinate versions, loading,
permissions, approvals, and retries before rendering their stage files. The
requirements and test-case stages share a review table while keeping their draft
and coverage interfaces in their own files.

Project settings live in `../projectSettings`, chat UI and chat-specific helpers
in `../conversation`, and file panels, previews, and upload/delete controls in
`../Files`. These folders reuse the lifecycle API and review behavior when needed.
