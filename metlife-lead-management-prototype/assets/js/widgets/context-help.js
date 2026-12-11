/* Explanations are read-only. Shared render hooks cover pages, dialogs and the application preview. */
(function () {
  'use strict';
  var A=window.AIAE, h=A.util.html, details=new WeakMap();
  function guide(what,action,next){return {what:what,action:action,next:next};}
  var pages={
    index:guide('Access your AIAE workspace.','Sign in with your email and password, or create an account.','After signing in, open or create a project.'),
    systems:guide('Your projects and their current delivery stages.','Open a project to continue its work, or create a new one. Search and filters narrow this list.','The project opens at its current stage.'),
    'new-system.start':guide('The starting information for the application you want to build.','Enter its name and purpose, then add the documents you have. The upload categories describe what belongs in each.','Continue to choose stage reviewers. Missing business details can be clarified during Context.'),
    'new-system.people':guide('The people who review the work at each delivery stage.','Assign reviewers by stage, reuse a person, or choose one approver for all stages.','Continue to repository setup. Selecting a reviewer does not record an approval.'),
    'new-system.repository':guide('The GitHub location for application code.','Enter the owner, repository and starting branch. Use the demo PAT connection in this prototype, or connect later.','Continue to the project’s clarification questions.'),
    'context.conversation':guide('Questions that resolve missing or unclear application details.','Choose Answer and type your response, or Skip when you cannot confirm it. Save your responses together.','Saved responses feed Understanding and remain available for review or editing.'),
    'context.analysis':guide('The overall understanding of the application’s purpose, scope, workflows and rules.','Read the document using its contents list. Check confirmed details and assumptions, then request changes or approve.','The approved understanding becomes the basis of the context package.'),
    'context.package':guide('The consolidated context used to generate requirements.','Review the scope, workflows, source evidence and agreed decisions. Request changes if the package misrepresents the intended application.','Approval records this version as the basis for Requirements.'),
    context:guide('The starting scope and shared understanding of the application.','Resolve clarification questions and review Understanding and the context package.','Approved context feeds Requirements.'),
    requirements:guide('The capabilities the application must provide, described as individual requirements.','Open each requirement to review its description, business rules and acceptance criteria. Request changes or approve the current set.','Approved requirements feed Data Design and the later implementation plan.'),
    'data.sources':guide('The data sources selected for the application.','Review the available sources and select the ones the application should use.','Source approval allows you to review how their fields map into the application.'),
    'data.mapping':guide('How source fields become application fields.','Follow the connected fields and conversion steps. Check identifiers, required values, formats and conflicts.','Approve the mapping to continue reviewing the data flow.'),
    'data.flow':guide('The path data follows through the application from entry to its final outcome.','Follow the connected steps, decisions, handoffs and alternative paths. Check that the complete workflow is represented.','After reviewing the flow, review the ER diagram.'),
    'data.model':guide('The application’s tables, fields, keys and relationships.','Review each entity and how it connects to others. Check that the design supports the approved workflows.','The approved ER model guides test data generation and implementation.'),
    data:guide('The sources, mappings, data flow and database model for the application.','Review each data-design view in sequence and request changes where the design is incorrect.','Approved Data Design feeds Solution Design.'),
    design:guide('The infrastructure and AI architecture for the approved application.','Review hosting, integrations and security, then orchestration, agent responsibilities and human decision points.','Approve the architecture before preparing the subsequent test and prototype work.'),
    cases:guide('The checks that will demonstrate whether each requirement works.','Open a case to review its preconditions, inputs, test steps and expected result. Use requirement and type filters to focus the list.','Approve the case set for the later build and testing stages.'),
    'interactive-prototype':guide('An interactive preview of the intended application before implementation.','Try the screens, navigation, forms and business workflows. Expand the preview when you need more space.','Request changes or approve the experience before continuing.'),
    'synthetic-data':guide('Test records that follow the approved ER diagram.','Generate records, upload Excel, CSV or JSON, or select an existing dataset. Preview tables and inspect validation results.','Approve the chosen dataset for implementation and testing.'),
    plan:guide('The tasks and dependencies needed to implement the approved requirements.','Open tasks to review what to build, implementation steps, libraries, deliverables and acceptance checks.','Once the plan is approved, independent tasks can build in parallel while dependent tasks wait.'),
    build:guide('Task-wise implementation and the application source.','Track Not started, In progress and Completed tasks. Inspect task checks and browse frontend and backend files.','Tasks complete after their mapped checks pass. Once all tasks pass, final application testing can run.'),
    'test.final':guide('Regression checks for the complete integrated application.','Review execution progress and the passed, failed and not-run results. Inspect failures before retrying tests.','The results and execution records form the test evidence.'),
    'test.evidence':guide('Recorded results showing which checks ran and what happened.','Filter results by status and open details to inspect the expected outcome, actual result and failure reason.','Review the evidence before approving it and continuing to handover.'),
    'test.handover':guide('The application source and delivery artifacts ready for review and transfer.','Preview the code, documents, data, evidence, prototype and Business UAT sheet. Download the required files or complete ZIP.','Approve handover after checking the available deliverables.'),
    test:guide('Final application testing, evidence review and delivery handover.','Review test results, resolve failures and inspect the handover artifacts.','Business UAT records business acceptance separately from automated test results.'),
    prototype:guide('The interactive lead-management application using sample data.','Explore its screens and business workflows. Use the step selector to move to another part of the experience.','Return to Interactive Prototype to request changes or approve the reviewed experience.'),
    system:guide('The selected application’s progress, inputs and configuration.','Use the lifecycle navigation to continue work. Project settings contain its name, people and repository details.','Changes to reviewed inputs may require affected work to be reviewed again.'),
    workspace:guide('The shared settings and access for this workspace.','Review workspace details, people, review defaults and repository defaults before saving changes.','Workspace defaults apply when new projects are created; existing projects retain their own configuration.'),
    approvals:guide('Deliverables awaiting review and decisions already recorded.','Open the relevant item and review its current version before making a decision.','The decision is attached to that deliverable and version.'),
    uat:guide('Business checks used to confirm that the application meets the intended need.','Review the scenario, expected outcome and evidence, then record the actual business result.','These results support business acceptance and identify remaining issues.'),
    acceptance:guide('The acceptance record for the delivered application.','Review the available test and business evidence before recording acceptance.','Acceptance records the decision for this delivery version.'),
    operations:guide('The application’s operating results and suggested improvements.','Review current measures and investigate exceptions before acting on a suggestion.','Changes to rules or behaviour require the appropriate review.'),
    change:guide('A proposed change to an existing application.','Describe the requested behaviour and review its impact on requirements, design, data and tests.','Approved changes proceed through the affected delivery stages.'),
    admin:guide('Workspace administration and access settings.','Review the selected setting and its scope before saving an update.','Access and configuration changes apply to the selected workspace.'),
    enterprise:guide('Enterprise-level review information and dependencies.','Inspect the available decisions, access requests and supporting evidence.','Record outcomes against the relevant application version.'),
    budget:guide('The delivery estimates and resource limits for the application.','Check the assumptions behind the displayed estimates before reviewing the budget.','Use the reviewed limits when planning and operating the application.')
  };
  var fields={
    'full name':guide('The name shown for this account.','Enter the name you want colleagues to recognise.'),
    'project name':guide('The name used to identify this application.','Choose a clear, recognisable name.','It appears in the project list and application workspace.'),
    'system name':guide('The application’s displayed name.','Use a name that makes the application easy to recognise.'),
    'project owner':guide('The person coordinating the application and its business decisions.','Choose a workspace person or enter the coordinator’s name.','Stage reviewers are assigned separately.'),
    description:guide('A short explanation of the item’s purpose and intended behaviour.','Describe who it is for, what it should do and the outcome you expect.'),
    'short name':guide('A compact label for the application.','Use a recognisable abbreviation when the full name is too long.'),
    'main goal':guide('The business outcome this application is intended to achieve.','Describe the outcome and how you will recognise success.'),
    'your answer':guide('Your response to this clarification question.','Provide the details you can confirm, or choose Skip when you cannot answer.','Save the form to attach the response to the project.'),
    'personal access token (pat)':guide('A GitHub credential used to grant repository access.','Use the demo token in this prototype. Do not paste a real credential into the demo.','The demo connection does not make a GitHub request.'),
    'github owner or organisation':guide('The GitHub account that owns the repository.','From github.com/owner/repository, enter only the owner part.'),
    repository:guide('The repository where the application code belongs.','Enter the repository name, without the full URL.'),
    'default branch':guide('The starting branch in the repository.','Use the existing default branch, commonly main.','Application changes are prepared on a working branch for review.'),
    'main branch':guide('The repository’s primary branch.','Use the branch name recorded in the repository settings.'),
    'approver for all stages':guide('One reviewer reused throughout the delivery lifecycle.','Select the person who should review each stage.','Each approval is still recorded separately for its own deliverable.'),
    'email address':guide('The email used for this account or contact.','Enter a complete email address.'),
    password:guide('The password for the account you are signing in to.','Enter your account password. Use Show password if you need to check what you typed.'),
    'new password':guide('The replacement password for this account.','Enter a password that meets the displayed requirements.'),
    'confirm password':guide('A second entry of the password to check for typing errors.','Enter exactly the same password again.'),
    'review comment':guide('Feedback about the displayed deliverable.','Describe the problem, expected change and the affected area.','The comment becomes part of the review conversation.'),
    'failure policy':guide('What the application should do after a call fails and retries are exhausted.','Choose the fallback or escalation behaviour that has been agreed for this workflow.'),
    'tokens per day':guide('The daily allowance for model input and output tokens across agents.','Enter the reviewed daily limit.'),
    'cost ceiling per day':guide('The maximum daily model spending allowance.','Review the displayed currency and enter the agreed limit.'),
    'timeout per call':guide('How long a model or tool call may run before it is stopped.','Enter the agreed time limit in seconds.'),
    'retries per call':guide('How many extra attempts are allowed after a failed call.','Choose a retry limit before the failure policy takes over.')
  };
  Object.assign(fields,{
    name:guide('The person’s name for this enquiry.','Enter the name supplied by the person.'),
    phone:guide('The phone number associated with this person or enquiry.','Enter the supplied contact number, including the country code where needed.'),
    location:guide('The person’s location used when matching an available advisor.','Choose the location recorded for this enquiry.'),
    'preferred language':guide('The language the person prefers for contact.','Select the recorded preference so messages and advisor allocation can respect it.'),
    'product interest':guide('The product area the person has expressed interest in.','Record the stated interest; this field is not a suitability or advice decision.'),
    'source channel':guide('Where this enquiry originated.','Select the original channel so attribution and the enquiry history remain traceable.'),
    'introducing agent':guide('The agent linked to the original referral or shared form.','Retain the recorded agent reference for relationship ownership and attribution.'),
    'enquiry type':guide('The kind of enquiry submitted by the person.','Choose the submitted type so the appropriate quote or consultation path can be used.'),
    age:guide('The age supplied for this enquiry.','Enter the recorded age. It is one input to the sample journey rules.'),
    'decision stage · ans3':guide('The person’s recorded insurance decision stage.','Select the submitted survey answer; do not infer it from unrelated information.'),
    'life event · ans4':guide('The recorded life-event response used by the sample journey routing.','Choose the answer supplied by the person.'),
    'needs / enquiry details':guide('The person’s enquiry and stated needs.','Keep their request and useful context in their own terms.','This context supports the advisor’s review and follow-up.'),
    'email permission':guide('Whether permission for the selected email purpose has been evidenced.','Record the permission and its evidence. Unknown or withdrawn permission must not be treated as granted.'),
    'evidence / form reference':guide('The reference showing how the permission was obtained.','Enter the form or other permission record so the decision can be traced.'),
    'quiet hours start':guide('The start of the period when customer contact is held.','Use the agreed contact window, in the displayed time zone.'),
    'quiet hours end':guide('The time when the quiet period ends and contact may be reconsidered.','Use the agreed contact window. Permission and frequency checks still apply.'),
    'maximum follow-ups':guide('The allowed number of follow-up contacts for the sample workflow.','Enter the reviewed limit; do not confuse this with a daily contact allowance.'),
    'priority threshold (supplied score)':guide('The supplied-score level used to identify a possible advisor handoff.','Set the agreed routing threshold. This does not recalculate the supplied score.'),
    'advisor response sla · hours':guide('The number of hours allowed for an advisor response after allocation.','Enter the agreed response target in hours.','The sample workflow records a deadline against the handoff.'),
    'simulated contact clock · jst':guide('The sample clock used to demonstrate contact-time checks.','Choose a time to inspect how quiet hours affect eligible messages.'),
    'simulated delivery result':guide('The delivery outcome to demonstrate in this preview.','Choose success or failure to inspect the sample workflow’s response.','This does not send a real customer message.'),
    region:guide('The region whose operating controls are being reviewed.','Use the Lead Management workspace for the current sample application.'),
    'time zone':guide('The time zone used to interpret contact windows and deadlines.','Check that it matches the region before reviewing scheduled work.'),
    'campaign name':guide('The name used to identify this campaign.','Choose a name that makes its audience and purpose recognisable.'),
    'audience source':guide('The lead group or source intended for this campaign.','Choose the agreed audience; contact permission is checked separately.'),
    objective:guide('The outcome this campaign is intended to achieve.','Describe the intended result before preparing content.'),
    product:guide('The product area referenced by this workflow.','Use the person’s recorded interest and approved product information.'),
    'approved product facts and disclosures':guide('The reviewed facts and disclosures permitted for this communication.','Use the approved wording and include the disclosures needed for this message.'),
    'reviewed message':guide('The message being reviewed before contact.','Check its wording, claims, context and disclosures.','The recorded review determines whether it can proceed to the contact checks.'),
    decision:guide('The decision to record for this review item.','Inspect the evidence and choose the action that matches your review.'),
    'g4 decision':guide('The advisor’s decision on the proposed handoff.','Review the lead context and proposed allocation before accepting, holding or rejecting it.'),
    'eligible advisor':guide('An advisor who meets the recorded allocation conditions.','Review location, language, relevant skills and available capacity before choosing.'),
    'confirmed scenario':guide('The reviewed journey classification for this enquiry.','Use the submitted details and evidence to confirm the appropriate scenario, or hold an unclear case.'),
    'advisor decision / next action':guide('The advisor’s recorded decision and planned follow-up.','Describe the agreed next step using the lead’s current context.'),
    'needs / agreed next action':guide('The person’s stated needs and the next action agreed with the advisor.','Keep the needs, responsible action and relevant context clear.'),
    'next action':guide('The proposed next step for this lead or workflow.','Choose the step supported by its current state, permission and review history.'),
    'next action / outcome reason':guide('Why the recorded action or outcome is appropriate.','Explain the decision and the expected follow-up or closure.'),
    'reason and restart conditions':guide('Why the lead is paused, recycled or closed and what would permit it to restart.','Record the reason and any agreed condition for future review.'),
    'follow-up date':guide('The proposed date for the next follow-up.','Use the agreed date. Contact permission and operating controls still apply.'),
    relationship:guide('Whether the person is a prospect or an existing customer.','Use the verified relationship so the correct customer journey can be reviewed.'),
    'customer journey':guide('The intended post-sale or existing-customer workflow.','Choose the relevant onboarding, renewal, retention or additional-needs journey.'),
    'identity checks':guide('The recorded state of application identity checks.','Use the evidenced status from the responsible process; the preview does not perform real KYC.'),
    underwriting:guide('The recorded underwriting state for the application.','Use the responsible system’s or authorised reviewer’s result; AI does not make this decision.'),
    outcome:guide('The application or workflow result being recorded.','Record the actual outcome and its supporting reference.','Creating an application alone must not be treated as a completed sale.'),
    'test policy / outcome reference':guide('A sample reference supporting the recorded outcome.','Use a test reference in this preview; do not enter a real customer policy.'),
    'expected response':guide('The response or result anticipated for this workflow step.','Describe the expected behaviour clearly enough to compare with the recorded outcome.'),
    'review note':guide('Supporting feedback for the current review.','Explain the evidence, issue or change needed so the decision is understandable.'),
    'review reason':guide('The reason for the review decision.','Describe why the item should progress, change or remain on hold.'),
    'decision reason':guide('The explanation attached to this decision.','Record the evidence and reasoning behind the selected action.'),
    'reviewer decision note':guide('The explanation retained with the reviewer’s decision.','State what was checked, why the decision was made and any required follow-up.')
  });
  var product={
    login:guide('Access the sample Lead Management workspace.','Use the demo account to explore the application screens.','The preview uses isolated sample records rather than a production account.'),
    signup:guide('Sign in with your workspace account.','Contact your workspace admin if you need access.'),
    users:guide('Manage access to this workspace.','Create a user, assign a role, reset a password or change account access.'),
    dashboard:guide('A summary of the sample lead pipeline and work requiring attention.','Open a lead or follow the pending review and handoff items to continue its workflow.'),
    capture:guide('Create a new enquiry while retaining its origin and permissions.','Enter the submitted contact details, enquiry type, source and consent evidence.','The enquiry can proceed through identity, permission and journey review.'),
    leads:guide('The current lead records and their next actions.','Search or filter the list, then open a lead to review its history and pending work.'),
    lead:guide('The selected person’s enquiries, permissions, engagement and progression.','Review the record and its pending actions before progressing contact or handoff.'),
    identity:guide('Possible duplicate or ambiguous identity matches.','Inspect the evidence and confirm the correct match, or hold an uncertain case.','Uncertain identities must not be silently merged.'),
    consent:guide('Contact permission by channel and purpose, with its evidence.','Review the current record, record an evidenced preference or withdraw permission.','Future contact checks the latest permission state.'),
    campaigns:guide('Campaigns saved in this workspace, including drafts and approved campaigns.','Choose New campaign to save a brief. Open a saved campaign to check the eligible audience and its review status.'),
    reviews:guide('Customer-impacting work waiting for human review.','Open a pending item, inspect its evidence and record the appropriate decision.','The decision determines whether that workflow progresses, revises or stays on hold.'),
    agents:guide('How the orchestrator, specialist agents and human gates connect.','Follow the connected route and inspect each agent’s responsibility and pause conditions.'),
    handoff:guide('Advisor allocation and the information passed with a lead.','Review the candidate advisor, capacity, lead context and acceptance state.','An accepted handoff records the responsible advisor and follow-up.'),
    applications:guide('Application progress and separately recorded sales outcomes.','Review the application’s current checks, pending steps and recorded outcome.','An application is not treated as a completed sale merely because it was created.'),
    revival:guide('Follow-up for inactive or non-converted leads.','Review the reason, current permission and the proposed next contact or closure.'),
    customers:guide('Post-sale and existing-customer journeys.','Review onboarding, renewal, retention and additional-needs work with its purpose and servicing context.'),
    analytics:guide('The sample funnel, source attribution and outcome measures.','Compare stages and outcomes while checking how each displayed measure is defined.'),
    activity:guide('The recorded actions and decisions in the sample application.','Use the history to trace what happened and which lead or workflow was affected.'),
    settings:guide('The regional contact and workflow controls for the sample application.','Review time, contact limits and routing settings before saving a change.','Queued work must use the current agreed controls when it is processed.')
  };
  var topics={
    documents:'The input files used to establish the application’s scope and rules. Add what is available; you do not need a file in every category.',
    sources:'The systems or files supplying application data. Select and review the sources required for the approved workflows.',
    'field mapping':'Connections from source fields to application fields, including conversions. Check identifiers, formats and required values.',
    'data flow':'The connected path through which data enters, changes and leaves the application, including decisions and exceptions.',
    'er diagram':'The database entities, fields, keys and relationships that support the application. Review the connections and constraints before approval.',
    'validation results':'Checks comparing the selected dataset with the approved ER model. Inspect missing fields, invalid values and relationship errors.',
    'infrastructure architecture':'Where the application is hosted and how its components, networks, data stores and integrations connect.',
    'ai architecture':'How lead-management agents, model calls and human gates handle enquiries, customer contact and advisor handoff.',
    description:'The detailed behaviour this requirement describes. Review its scope, users and intended outcome before checking its acceptance criteria.',
    scope:'What is included in the current delivery. Check the boundaries against the approved context and recorded decisions.',
    'out of scope':'Behaviour deliberately excluded from this delivery. Check that the exclusions are explicit and agreed.',
    'confirmed details':'Decisions or clarifications already recorded for this requirement. Check their source and continued relevance.',
    'approved source documents':'The reviewed input documents used as evidence for this version. Open a reference to inspect its content.',
    'acceptance criteria':'Observable conditions that prove a requirement or task has been completed correctly. Review what must happen for both valid and invalid inputs.',
    'business rules':'Conditions and decisions that govern how the application behaves. Check the trigger, permitted action and exceptions.',
    'user story':'The user, the capability they need and the reason they need it. Check that it describes the intended business need.',
    preconditions:'The state that must exist before a test can begin, such as an account, permission or prepared record.',
    inputs:'The values or records supplied to this step or test. Check required fields, formats and representative examples.',
    'test steps':'The actions to perform in order. They should be specific enough for another person or an automated test to repeat.',
    'expected result':'The observable outcome that makes this test pass. Compare the actual result with this expectation.',
    'actual result':'What happened when the check ran. A difference from the expected result needs investigation.',
    dependencies:'Work or inputs that must be ready first. Dependent tasks wait for these prerequisites.',
    estimate:'The planned effort for this task. It is an estimate, not measured execution time.',
    'what to develop':'The specific behaviour and delivery scope for this implementation task.',
    'how to implement':'The proposed implementation sequence. Review the steps against the approved requirement and design.',
    'libraries and tools':'The libraries or development tools proposed for the task and the purpose of each.',
    'proposed code areas':'The frontend and backend files or modules expected to change for this task.',
    'expected deliverables':'The code, configuration, documents or other outputs that the task should produce.',
    'integration contracts':'The data and behaviour agreed between components or external systems, including requests, responses and failure handling.',
    'approved data inputs':'The reviewed data sources and dataset references this task may use.',
    'data preview':'A table view of the selected test dataset. Inspect fields, values and relationships before approving it.',
    'build progress':'Progress across implementation tasks. A task counts as completed only after its configured checks pass.',
    'implementation tasks':'The work items that implement the approved requirements. Open a task to inspect its scope, dependencies and completion criteria.',
    'reference sources':'Documents or recorded answers supporting this deliverable. Open a source to inspect the evidence.',
    'reference files':'Inputs used to prepare this work. Their contents support the questions and draft understanding.',
    assumptions:'Working interpretations used where inputs are missing or unclear. Check them before treating them as confirmed requirements.',
    'consent':'Permission to contact a person through a particular channel and purpose. Missing or withdrawn permission must not be treated as consent.',
    'primary key':'A field or set of fields that uniquely identifies a record in a table.',
    'foreign key':'A field that refers to a record in another table and establishes a relationship.',
    status:'The current state of this item. For tests, Passed, Failed and Not run represent different outcomes.',
    version:'The numbered revision being viewed. A review or approval applies to a particular revision.',
    'field':'A named value in a source or table. Review its meaning, format and mapping destination.',
    type:'The kind of value or item in this column. Review it together with the field name and constraints.',
    required:'Whether a value must be present for this field or step to be valid.',
    source:'Where this information comes from. Check the referenced document, record or system.',
    confidence:'The stated certainty of a proposed interpretation. It does not replace a reviewer’s confirmation.',
    transformation:'The conversion applied between a source value and its application field, such as normalising a date or code.',
    'not run':'This check has no recorded execution result. It must not be counted as passed.',
    passed:'The executed check met its recorded expectation. Review its evidence and the source version that was tested.',
    failed:'The executed check did not meet its expectation or could not complete successfully. Inspect the failure detail before retesting.'
  };
  function key(text){return String(text||'').replace(/\(optional\)/ig,'').replace(/\s*\*$/,'').replace(/^\d+[.)]\s*/,'').replace(/\s+/g,' ').trim().toLowerCase();}
  function pageInfo(ctx){return ctx.pageKey==='prototype'&&product[ctx.params.jpScreen||'login']||pages[ctx.pageKey+'.'+ctx.view]||pages[ctx.pageKey];}
  function titleText(el){return (el.textContent||'').trim();}
  function knownTopic(text){var k=key(text);return topics[k]||(A.registry.glossary||[]).find(function(g){return key(g.term)===k;})?.plain;}
  function create(title,info){
    var button=document.createElement('button');button.type='button';button.className='c-context-help';
    button.dataset.action='context-help-open';button.setAttribute('aria-label','About '+title);button.setAttribute('title','About '+title);
    button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-expanded','false');button.innerHTML=String(A.ui.icon('info',{size:16}));
    details.set(button,{title:title,info:typeof info==='string'?guide(info):info});
    button.addEventListener('click',function(event){event.preventDefault();event.stopPropagation();open(button);});
    return button;
  }
  function open(button){
    var entry=details.get(button);if(!entry)return;
    var info=entry.info;
    A.ui.popover(button,h`<div class="c-context-help-panel"><header><h2>${entry.title}</h2><button type="button" class="c-context-help" data-action="close-overlay" aria-label="Close explanation">${A.ui.icon('x',{size:16})}</button></header><p>${info.what}</p>${info.action?h`<h3>What to do</h3><p>${info.action}</p>`:''}${info.next?h`<h3>What happens next</h3><p>${info.next}</p>`:''}</div>`,{label:'About '+entry.title,placement:'bottom-end',className:'c-popover--context-help',topLayer:true});
  }
  function safeTarget(el){return !el.closest('a,button,summary,[role="button"],svg,.c-context-help-panel,.monaco-editor,[data-context-help="off"]');}
  function attach(el,title,info){
    if(!el||!info||!safeTarget(el)||el.querySelector(':scope > .c-context-help'))return;
    el.classList.add('c-context-help-heading');el.appendChild(create(title,info));
  }
  function enhance(root,ctx){
    if(!root)return;ctx=ctx||A.ctx();
    // Upgrade existing hover-only document hints to the same touch and keyboard interaction.
    root.querySelectorAll('.p-new-system-docsection__info').forEach(function(el){
      var description=el.getAttribute('aria-label')||el.title,label=el.parentElement.textContent.trim();
      el.replaceWith(create(label,description));
    });
    root.querySelectorAll('label[for],legend.c-label').forEach(function(label){
      if(label.classList.contains('sr-only')||!safeTarget(label)||label.closest('.c-context-help-label')||label.querySelector('.c-context-help'))return;
      var title=titleText(label),k=key(title),control=label.control;
      var info=fields[k];
      if(!info&&/ approver$/.test(k))info=guide('The reviewer assigned to this delivery stage.','Choose the person who should review this stage’s deliverable.','The decision is recorded when the deliverable is reviewed.');
      var help=control&&control.getAttribute('aria-describedby');
      if(!info&&help){var node=document.getElementById(help.split(' ').find(function(id){return !/-err$/.test(id);})||'');if(node)info=guide(node.textContent.trim());}
      if(!info)return;
      if(label.tagName==='LEGEND'){attach(label,title,info);return;}
      var wrap=document.createElement('div');wrap.className='c-context-help-label';label.before(wrap);wrap.appendChild(label);wrap.appendChild(create(title,info));
    });
    var primary=Array.from(root.querySelectorAll('#s-page-title,h1,.s-subhead__stage,.c-overlay__title')).find(function(el){return !el.classList.contains('sr-only')&&el.getBoundingClientRect().height>0&&safeTarget(el);});
    if(!primary)primary=root.querySelector('.c-empty__title');
    if(primary)attach(primary,titleText(primary),pageInfo(ctx));
    root.querySelectorAll('h2,h3,h4,thead th,.s-subhead__stage').forEach(function(el){
      if(el===primary||el.classList.contains('sr-only'))return;
      var title=titleText(el);attach(el,title,knownTopic(title));
    });
    root.querySelectorAll('.p-new-system-stage-approvers li').forEach(function(row){var title=row.querySelector('strong'),text=row.querySelector('p');if(title&&text)attach(title,title.textContent,guide(text.textContent,'Choose the reviewer for this stage.','The selected person can review the deliverable when it is ready.'));});
    root.querySelectorAll('[data-action]').forEach(function(button){
      if(!button.matches('button,a')||button.classList.contains('c-context-help')||!safeTarget(button.parentElement))return;
      var title=titleText(button),k=key(title),info;
      if(k==='request changes')info=guide('Feedback linked to the deliverable you are reviewing.','Describe what must change and the expected behaviour.','The linked conversation records the request for this deliverable.');
      else if(k==='approve'||k==='approve handover')info=guide('A review decision for the displayed deliverable and version.','Check the content before approving it.','Once the required review is complete, the workflow can continue to the next step.');
      else if(k==='browse all code')info=guide('The application’s source files, organised into frontend and backend folders.','Open a file in the read-only editor. Maximise the viewer when you need more space.');
      else if(k==='download complete zip')info=guide('A ZIP containing the available delivery source and artifacts.','Preview the handover items before downloading the complete pack.');
      else if(k==='save and continue')info=guide('Records the responses entered in this form.','Review your answers and any skipped items before saving.','The saved responses are used by the next workflow step.');
      if(!info)return;
      var parent=button.parentElement;
      // A single explanation covers an approval action pair without adding repeated controls.
      if(parent.querySelector(':scope > .c-context-help[data-action-help]'))return;
      var labels=Array.from(parent.children).filter(function(el){return el.matches('button,a');}).map(function(el){return key(titleText(el));});
      var pair=labels.includes('request changes')&&labels.some(function(label){return label==='approve'||label==='approve handover';});
      if(pair)info=guide('Review decisions for this deliverable.','Use Request changes to send linked feedback, or Approve after checking the current version.','The request or approval is recorded against the reviewed deliverable.');
      var trigger=create(pair?'Review actions':title,info);
      trigger.dataset.actionHelp='true';parent.appendChild(trigger);
    });
  }
  A.actions['context-help-open']=function(ctx,el){open(el);};
  A.contextHelp={enhance:enhance};
})();
