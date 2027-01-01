# Project UI files

```text
System/
├── projectSettings/
│   ├── SystemSettings.jsx
│   ├── ReviewPolicy.jsx
│   ├── reviewPolicyStages.js
│   ├── ProjectActivity.jsx
│   └── ProjectTokenUsage.jsx
├── conversation/
│   ├── ConversationPanel.jsx
│   ├── ConversationHistory.jsx
│   ├── ConversationReviewNotes.jsx
│   ├── conversationBlocks.js
│   ├── projectConversation.js
│   ├── useReviewQuestions.js
│   └── useReviewRuns.js
├── Files/
│   ├── FilesPanel.jsx
│   ├── FilePreview.jsx
│   ├── DocumentContent.jsx
│   ├── ProjectFileUpload.jsx
│   └── DeleteDocument.jsx
├── Lifecycle/
└── SystemOverview.jsx
```

`projectSettings` owns project configuration, review-policy configuration,
activity history, and token-usage reporting. The new-project wizard reuses its
review-policy UI and stage definitions.

`conversation` owns chat panels, history, review-question interactions, message
formatting. The shared chat logo lives in `src/util/ChatLogo.jsx`.
Workflow API definitions and execution
streams remain in `Lifecycle/Shared/state`, where lifecycle screens also use them.

`Files` owns the file panel, preview, document rendering, uploads, and deletion.
Lifecycle stages and chat attachments import those components from this folder.

See [Lifecycle/README.md](Lifecycle/README.md) for the five lifecycle modules and
their stage files.
