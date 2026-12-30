/** A guide to the current workflow, not a record of the user's progress. */
export const gettingStarted = {
  intro: "Use this guide to take a project from your source documents through review, build and handover. Available actions depend on your role and the project's progress.",
  steps: [
    ["Create or open a project", "From Projects, open an existing project or choose New project. Enter its name, choose a project owner and assign reviewers. You can connect GitHub during setup or later in project settings."],
    ["Add your source documents", "Open Requirements → Inputs and use Add files, or open Files → Add documents. Choose a document category when needed. Upload controls are available when you have permission to edit the project."],
    ["Answer clarification questions", "Continue from Inputs to Clarification questions. Answer every required question before submitting. If you are unsure, write “Not sure”; optional answers can be left blank."],
    ["Review requirements and design", "Check Context review and Business requirements, then review Data sources, Field mapping, Data flow, ER diagram and Architecture. Use source references to check the evidence and the version selector to inspect earlier versions."],
    ["Approve or request changes", "Assigned reviewers can approve eligible sections or use Request changes. Use Change requests to read feedback in a drawer. Approvals groups requests into For you, Waiting for others and Completed; its sidebar count combines the first two."],
    ["Validate, build and hand over", "Review Test cases, the Interactive prototype and Synthetic test data, then continue through the Implementation plan, Code build and Application testing. Check project settings for repository and environment setup before work that needs those integrations."],
    ["Follow progress and notifications", "Use the project overview to check progress and open saved work. Conversation holds project discussions. The notification bell counts unread notifications across all your projects, even when its list is filtered to Current project. If work fails, read the message and use Retry when available."],
  ],
};

/** Shared terminology; project identifiers do not determine a user's region. */
export function glossaryFor() {
  return [
    {
      title: "Workspace and access",
      terms: [
        ["AIAE", "The workspace for turning project documents into reviewed requirements, designs, tests and implementation work with help from AI agents."],
        ["Workspace", "The area that groups your projects and workspace members. Your workspace role and project assignments determine which actions you can take."],
        ["Project", "A piece of work with its own source documents, reviewers, conversation, generated deliverables and lifecycle progress."],
        ["Workspace Admin", "The workspace role that can open Workspace settings and manage people and access."],
        ["Project owner", "The person selected to own a project. A workspace can have several eligible project owners; you can choose the appropriate person during project setup."],
        ["Reviewer", "A person assigned to review a project section. Review actions depend on the assignment, permissions and the section's current state."],
        ["Project settings", "Settings for an individual project, including its repository and environment configuration. These are separate from Workspace settings."],
      ],
    },
    {
      title: "Requirements and evidence",
      terms: [
        ["Inputs", "The source documents you upload to explain what the project should do."],
        ["Clarification questions", "Questions about missing or unclear information. Required questions need an answer before you submit."],
        ["Context review", "A review of AIAE's understanding of your source material before business requirements are finalized."],
        ["Business requirements", "The expected behavior and rules that guide the design, implementation and tests."],
        ["Source reference", "A link or reference to the document supporting a statement or generated item."],
        ["Evidence or coverage gap", "A check found missing support or incomplete coverage in generated work. The displayed message describes the failure; it does not by itself mean your uploaded document must be replaced."],
        ["Version", "A saved revision of a deliverable. Use the version selector to inspect revisions; feedback and approvals relate to the revision being reviewed."],
      ],
    },
    {
      title: "Design",
      terms: [
        ["Data source", "A file, API, database or other place where the application gets or stores information."],
        ["Field mapping", "How a source field feeds a destination field, including conversions and what happens when data is missing. A source filename is shown where an uploaded file applies."],
        ["Data flow", "The steps and decisions that show how information moves through the application."],
        ["ER diagram", "An entity relationship diagram showing data entities, their fields and how they relate to each other."],
        ["Architecture", "The application's components, infrastructure and AI services, and the connections between them."],
        ["Proposed", "An item presented for consideration that still needs confirmation. Check its evidence and any open questions before relying on it."],
      ],
    },
    {
      title: "Validation, build and handover",
      terms: [
        ["Test case", "A scenario with preconditions, steps and an expected result for checking application behavior."],
        ["Interactive prototype", "A preview of proposed screens and interactions for review before the final application is delivered."],
        ["Synthetic test data", "Artificial sample records prepared for testing and reviewing behavior."],
        ["Implementation plan", "The planned tasks for turning the reviewed requirements and design into working code."],
        ["Code build", "The stage where implementation tasks and checks produce and verify application code."],
        ["Worker", "A process that carries out queued implementation work. It needs the required repository and environment configuration to perform that work."],
        ["Application testing", "Checks of the built application before handover. Review the available results and any failures."],
        ["Handover", "The lifecycle stage for reviewing the tested application and the material needed by the receiving team."],
      ],
    },
    {
      title: "Reviews and progress",
      terms: [
        ["Approval", "A review decision made by an eligible assigned reviewer for a particular section and revision."],
        ["For you", "Pending reviews assigned to you in Approvals."],
        ["Waiting for others", "Pending reviews awaiting another reviewer in projects you can access."],
        ["Completed", "Review decisions already recorded in Approvals. These are excluded from the sidebar's pending count."],
        ["Request changes", "An action for sending feedback about work that needs revision."],
        ["Change requests", "Feedback associated with a section or version, available from its Change requests button in a drawer."],
        ["Needs redo", "Earlier work changed and a later section needs another check or revision before continuing."],
        ["Project progress", "A summary of lifecycle completion. An unfinished project is not necessarily running a task."],
        ["Agent run", "An attempt by an AI agent to generate or revise work. It can be queued, running, waiting for input, completed or stopped with a failure."],
        ["Retry", "An action to attempt a failed step again. If the same failure returns, keep the error details for support or your project team."],
      ],
    },
    {
      title: "Notifications and conversation",
      terms: [
        ["Notification bell", "Shows the unread notification count across all your projects. Choosing Current project filters the list, not the bell count."],
        ["Current project", "A notification filter that shows items for the project you currently have open."],
        ["All my projects", "A notification filter that shows your notifications across projects."],
        ["Mark all as read", "Marks notifications as read within the selected notification scope. With Current project selected, unread notifications in other projects remain unread."],
        ["Conversation", "The project's discussion panel for messages and workflow context."],
        ["Files", "The drawer for browsing a project's input documents and adding documents when permitted."],
      ],
    },
  ];
}

/** Only shortcuts implemented by the current interface. Context is in the label. */
export const keyboardShortcuts = [
  { label: "Open or close the Help menu (outside text fields)", keys: ["?"] },
  { label: "Close a menu, drawer, dialog or full-screen review", keys: ["Esc"] },
  { label: "Move to the next control", keys: ["Tab"] },
  { label: "Move to the previous control", keys: ["Shift", "+", "Tab"] },
  { label: "Move through an open menu or project search results", keys: ["↑", "or", "↓"] },
  { label: "Choose a focused menu item or project search result", keys: ["Enter"] },
  { label: "Send a message in Conversation", keys: ["Enter"] },
  { label: "Add a new line in Conversation", keys: ["Shift", "+", "Enter"] },
  { label: "Focus file search in the code viewer", keys: ["Ctrl / Cmd", "+", "P"] },
  { label: "Increase code text size in the code viewer", keys: ["Ctrl / Cmd", "+", "Plus"] },
  { label: "Decrease code text size in the code viewer", keys: ["Ctrl / Cmd", "+", "Minus"] },
  { label: "Reset code text size in the code viewer", keys: ["Ctrl / Cmd", "+", "0"] },
];

export const shortcutsNote =
  "Use Ctrl on Windows or Linux and Cmd on macOS. Menu and search keys work when those controls have focus; Conversation and code-viewer shortcuts apply only in those views. To search documents and sections, first open a project and use the search field in the top bar.";
