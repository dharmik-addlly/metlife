# MetLife AIAE Prototype Demo Guide

## 1. Get Started

This prototype shows how a business team can work with AIAE to create a lead nurturing system, from sharing the business need to reviewing, approving, testing and monitoring it.

**Prototype URL:** https://staging.addlly.ai/metlife-lead-nurture-aiae/

**Password:** `MetLife-AIAE@07*`

Open the link in Chrome or Edge and enter the password when prompted. Click **Try Microsoft SSO (demo)** to enter the India Lead Nurturing workspace. This sign-in is simulated.

Start with the **Demo tour**. Then try filling in information and making the sample approvals yourself.

### Keep These Rules in Mind

- Use sample information and the provided sample documents.
- AIAE prepares the work; a person reviews and approves it.
- Use the approval buttons on the page. A chat message does not count as approval.
- This is a demonstration. Sign-in, builds, tests and releases show the intended experience; they do not run a live MetLife system.

## 2. Follow the Demo Tour

Click **Demo tour** at the bottom-right of the prototype, then **Start the tour**. Use **Next** to follow the guided flow. Use the chapter menu to revisit a particular stage.

| Stage | What to look at |
| --- | --- |
| Sign in and start | Enter the India workspace and see where a new system begins. |
| Create the system | Name the system, add sample documents and check the approvers. |
| Clarify the need | See how AIAE reads the inputs, asks questions and summarises its understanding. |
| Approve the context | Review the Context Package: the agreed inputs, scope and assumptions. |
| Requirements and data | Check the business requirements, lead information and rules. |
| Design and prototype | Review the proposed design and example application screens. |
| Plan and build | See how approved work becomes a build plan and a simulated build. |
| Review the code | Open the code in the editor, change a file and watch AIAE re-check it. |
| Azure Boards | Right after the Context package is approved: see where the tickets are, how each status follows the approvals, and drag cards between columns. |
| Test and user review | Review sample test results and user acceptance checks. |
| Go live and monitor | See release approval, handover, system health and suggested improvements. |

For a fast overview, use the chapter menu to focus on creating the system, understanding the inputs, approving the context, reviewing the prototype, and go-live and monitoring.

At each stage, notice what AIAE prepares, what the reviewer checks and who approves the next step.

### Review the code in the editor

On **Build · Review & approve**, the changed files are listed as a diff. **Open in editor** opens the same code in the code editor: the changed files on the left, the code in the middle and AIAE's code review on the right. The editor opens as a full-screen page of its own. Use **Back to review** at the top left (or press Esc) to return to the review screen; if you changed code that AIAE has not checked yet, it asks before discarding it.

1. **Change a file.** Type in the code pane. The panel on the right says **Not checked yet** and offers **Save changes and check the code**. Your change is marked *Changed by you*.
2. **Save.** AIAE starts the check: it re-reads the files you changed, compares them with the approved requirements and re-runs the scenario checks. The panel shows each step while it runs.
3. **AIAE asks.** If the code no longer meets an approved requirement, AIAE says so and asks what to do: *Let AIAE fix it*, *Keep my version* (with a reason) or *Show the rule* (the requirement and the scenarios behind it). Nothing changes without your decision.
4. **Everything stays in sync.** The file on the branch, the diff behind the editor and the scenario checks all show the same result. **Approve changes and build sandbox** stays unavailable while a rule is not met and no compliance override is recorded.

Use **Try a reviewer change (demo)** at the bottom of the panel to see this without editing the code yourself.

### Track the work in Azure Boards

**Azure Boards** has its own entry under the lifecycle (below Monitor). Open it and choose **Boards** or **Work items**. The demo tour introduces it once, right after the Context package is approved and the first tickets are created for the next stage. Outside the tour, the first time you open each view a short tip shows what it is for; use Help → Show tips again to see the tips once more. Every ticket is something a person has to do: when a stage opens, AIAE adds the tickets for it and assigns the right people.

1. **Tickets appear as you go.** The first ones (answer AIAE's questions, check the documents, approve the Context package) exist from the start. Each time a stage opens, its tickets appear: review the requirements, map the data, review the design, approve the plan, review the code, decide on test issues, sign off user testing, finish the handover and approve the release. AIAE's own work is not ticketed.
2. **Statuses follow the approvals.** New means the stage is open and not started; Active means in progress or waiting for a decision; Resolved means the person's work is done and the approval is still to come; Closed means the stage was approved. Nobody updates tickets by hand.
3. **The board.** **Boards** shows the tickets as New, Active, Resolved and Closed columns. Drag a card to another column to change its state, or select a card and press the left or right arrow key. A card you move shows **Moved by hand** and stays put until you open it and choose **Follow approvals again**. In the guided tour a move is shown but not saved.
4. **The list.** **Work items** shows the same tickets as a list with who each is assigned to, its state and its stage. Use the state buttons or the stage menu to narrow it down.
5. **Open a ticket.** Select a ticket to see what the person has to do, where to do it in AIAE, its history and the sample link it would have in Azure DevOps (no request is sent to Azure).
6. **Monitoring becomes a ticket too.** After go live, AIAE's suggestion from monitoring (the consultation-page hand-off) arrives as a new feature ticket for the Business Owner to decide on.

### Read people's conversations with AIAE (administrator)

On the sign-in page, click **Use another sample account** and choose **Ishaan Verma · Administrator**. You land on **Conversations**, which only administrators can open:

1. **Read what people asked.** Each conversation shows who asked, their role, the system, the stage and, where it applies, the task it was about (for example Vikram Singh asking about *Release the pilot to India*). Select one to read the full exchange with AIAE.
2. **Find a conversation.** Search by person, task or any word, or filter by person, system and stage.
3. **Live chats appear too.** Anything someone asks AIAE in the prototype is added here under their name.
4. **It is read-only.** The administrator can read but not reply, approve or change anything.

To go back to the standard walkthrough, sign out and use **Try Microsoft SSO (demo)**.

## 3. Try It Yourself

Close the tour panel when you are ready to explore manually.

1. **Create a system.** In the workspace, click **Create a lead nurturing system** or **New lead nurturing system**.
2. **Fill in the details.** Use the system name `India Lead Nurturing Demo`. For the description, enter `Follow up with interested leads and hand over ready leads to sales`. Click **Use samples** to add example documents, then **Continue**.
3. **Check the approvers.** Keep the sample people selected for this walkthrough. At the repository step, choose **Connect later** to continue without setting up a connection.
4. **Answer AIAE's questions.** Follow the analysis and clarification screens. Use sample answers such as website and campaign leads, email follow-ups, and sales handover for interested leads. Review any assumptions shown.
5. **Review and approve.** Check AIAE's understanding, then create and review the Context Package. Complete the review actions shown and click **Approve Context Package**. Follow any confirmation or reviewer prompts.
6. **Continue through the stages.** Review requirements, data, design and prototype screens. Continue to planning, build, tests, user testing, go-live and monitoring. Use the review and approval controls where available. If an action is unavailable, complete the outstanding review or approval shown on the page.

Approvals in this walkthrough are sample decisions. Try reviewing the information before approving so you can see how the process works.

### Feedback to Share

Note the page or stage, what you expected, and what felt unclear or missing. Focus on whether the flow makes sense, whether the information is useful, and whether the approval responsibilities are clear.

