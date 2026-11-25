# MetLife AIAE Prototype Demo Guide

## 1. Get Started

This prototype shows how a business team can work with AIAE to create a lead management system, from sharing the business need to reviewing, approving, testing and monitoring it.

**Prototype URL:** https://staging.addlly.ai/metlife-lead-nurture-aiae/

**Password:** `MetLife-AIAE@07*`

Open the link in Chrome or Edge and enter the password when prompted. Enter **aiko.tanaka@example.com** and password **Demo123!**, then click **Sign in** to enter the Japan sample workspace. These public demo credentials are checked locally.

Start with the **Demo tour**. Then try filling in information and making the sample approvals yourself.

### Keep These Rules in Mind

- Use sample information and the provided sample documents.
- AIAE prepares the work; a person reviews and approves it. The one exception is code: each task's PR and CI checks pass or fail by themselves, and nobody approves code.
- Only a person closes a ticket.
- Use the approval buttons on the page. A chat message does not count as approval.
- This is a demonstration. Sign-in, builds, tests and releases show the intended experience; they do not run a live MetLife system.

## 2. Follow the Demo Tour

Click **Demo tour** at the bottom-right of the prototype, then **Start the tour**. Use **Next** to follow the guided flow. Use the chapter menu to revisit a particular stage.

| Stage | What to look at |
| --- | --- |
| Sign in and start | Enter the India workspace and see where a new system begins. |
| Create the system | Name the system, add sample documents and check the approvers. |
| Clarify the need | See how AIAE reads the inputs, confirms the version, owner and permitted use of each file, asks questions and summarises its understanding. |
| Approve the context | Review the Context Package: the agreed inputs, scope, assumptions, dependencies and exclusions. |
| Requirements and data | Check the business requirements (each shows its test scenarios and a draft UAT case). Approve the field mapping, the data-flow diagram and the ER diagram one by one. |
| Design and prototype | Approve the prototype, the system and infrastructure architecture, and the AI architecture one by one. |
| Plan | See how approved work becomes tasks, test scenarios and one Azure Boards ticket per task. |
| Time and budget | See the typical and cautious time, the dev-container hours and each cost line AIAE priced from the plan, with an estimated total range. Nobody types a rate in; the Business Owner and Budget Owner approve or request changes. |
| Build | Watch every task go through its own branch, PR checks, automatic merge and CI image. No person approves the code. |
| Azure Boards | Right after the Context package is approved: see where the tickets are, how each status follows the work, and drag cards between columns. |
| Test | Each task is tested on sample leads, then the whole system is tested together before the final evidence is approved. |
| Handover | The Deployment Owner and the QA and UAT lead accept the handover package for MetLife. |
| MetLife delivery | After AIAE handover, MetLife runs its own PR checks, CI, SIT and UAT deployment. AIAE has no access to those environments. |
| User testing | MetLife runs the generated cases in its own environments and keeps the results. If a POC fix is required, MetLife returns the failed cases and evidence to AIAE. |
| Acceptance | MetLife decides whether to accept, defer or reject the POC outside AIAE. |
| Future scope | Outcome monitoring and any later version need separate approval; they are outside the current POC handover. |

For a fast overview, use the chapter menu to focus on creating the system, approving the context, the build pipeline, the handover and the MetLife-owned follow-up reference screens.

At each stage, notice what AIAE prepares, what the reviewer checks and who approves the next step.

### Check the code in the build

**Build** has five views. **Coding** shows the agent working. **Task pipeline** lists every coding task with its branch, PR checks (secret and dependency scans, tests, build, SonarQube, Veracode), automatic merge, CI image, dev environment, task tests and Azure Boards state. A task that fails is blocked, the tasks after it wait, and the fix goes on the same branch before the checks run again. **What changed** is a plain view of the code, and **Dev environment** and **Sample data** prepare the environment for testing.

To see a failing check, open the code in the editor from **What changed**. The changed files are on the left, the code in the middle and AIAE's code review on the right. The editor opens as a full-screen page of its own. Use **Back to review** (or press Esc) to return.

1. **Change a file.** Type in the code pane. The panel says **Not checked yet** and offers **Save changes and check the code**.
2. **Save.** AIAE re-reads the files you changed, compares them with the approved requirements and re-runs the scenario checks.
3. **AIAE asks.** If the code no longer meets an approved requirement, choose *Let AIAE fix it* or *Show the rule* (the requirement and the scenarios behind it).
4. **The checks decide.** While a rule is not met, the task's PR checks fail and nothing merges. When the fix is in, the pipeline runs again by itself. There is no code approval and no compliance override.

Use **Try a reviewer change (demo)** at the bottom of the panel to see this without editing the code yourself.

### Track the work in Azure Boards

**Azure Boards** has its own entry under the lifecycle (below Monitor). Open it and choose **Boards** or **Work items**. The demo tour introduces it once, right after the Context package is approved and the first tickets are created for the next stage. Outside the tour, the first time you open each view a short tip shows what it is for; use Help → Show tips again to see the tips once more. Every ticket is something a person has to do: when a stage opens, AIAE adds the tickets for it and assigns the right people.

1. **Tickets appear as you go.** The first ones (answer AIAE's questions, check the documents, approve the Context package) exist from the start. Each time a stage opens, its tickets appear: review the requirements, map the data, review the design, approve the plan, review the time and budget, decide on test issues, finish the handover, run MetLife's checks, sign off user testing and accept the POC. When the plan is approved there is also one ticket per coding task. AIAE moves the task tickets as the work moves; only a person closes them.
2. **Statuses follow the approvals.** To Do means the stage or task is open and not started; In Progress means it is being worked on or waiting for a decision; Review means the work is done and a person still has to close it; Closed means a person approved the stage or accepted the POC. Nobody updates tickets by hand.
3. **The board.** **Boards** shows the tickets as To Do, In Progress, Review and Closed columns. Drag a card to another column to change its state, or select a card and press the left or right arrow key. A card you move shows **Moved by hand** and stays put until you open it and choose **Follow approvals again**. In the guided tour a move is shown but not saved.
4. **The list.** **Work items** shows the same tickets as a list with who each is assigned to, its state and its stage. Use the state buttons or the stage menu to narrow it down.
5. **Open a ticket.** Select a ticket to see what the person has to do, where to do it in AIAE, its history and the sample link it would have in Azure DevOps (no request is sent to Azure).
6. **Monitoring becomes a ticket too.** After acceptance, AIAE's suggestion from monitoring (the consultation-page hand-off) arrives as a new feature ticket for the Business Owner to decide on.

### Read people's conversations with AIAE (administrator)

On the sign-in page, enter **ishaan.verma@example.com** and password **Demo123!**, then click **Sign in**. You land on **Conversations**, which only administrators can open:

1. **Read what people asked.** Each conversation shows who asked, their role, the system, the stage and, where it applies, the task it was about (for example Vikram Singh asking about *Accept the handover for India*). Select one to read the full exchange with AIAE.
2. **Find a conversation.** Search by person, task or any word, or filter by person, system and stage.
3. **Live chats appear too.** Anything someone asks AIAE in the prototype is added here under their name.
4. **It is read-only.** The administrator can read but not reply, approve or change anything.

To go back to the standard walkthrough, sign out and sign in with **aiko.tanaka@example.com** and password **Demo123!**.

## 3. Try It Yourself

Close the tour panel when you are ready to explore manually.

1. **Create a system.** In the workspace, click **Create a lead management system** or **New lead management system**.
2. **Fill in the details.** Use the system name `India Lead Management Demo`. For the description, enter `Follow up with interested leads and hand over ready leads to sales`. Click **Use samples** to add example documents, then **Continue**.
3. **Choose the approvers.** Assign by stage or select one approver for all stages; the same person can cover several stages. At the repository step, use the demo GitHub PAT (`demo-github-pat`) or choose **Connect later**. The connection is simulated, and token values are never saved.
4. **Answer AIAE's questions.** Follow the analysis and clarification screens. Use sample answers such as website and campaign leads, email follow-ups, and sales handover for interested leads. Review any assumptions shown.
5. **Review and approve.** Check AIAE's understanding, then create and review the Context Package. Complete the review actions shown and click **Approve Context Package**. Follow any confirmation or reviewer prompts.
6. **Continue through the stages.** Review requirements, data, design and prototype screens. Continue to planning, time and budget, build, tests, the handover, MetLife delivery, user testing, acceptance and monitoring. Use the review and approval controls where available. If an action is unavailable, complete the outstanding review or approval shown on the page.

Approvals in this walkthrough are sample decisions. Try reviewing the information before approving so you can see how the process works.

### Feedback to Share

Note the page or stage, what you expected, and what felt unclear or missing. Focus on whether the flow makes sense, whether the information is useful, and whether the approval responsibilities are clear.

