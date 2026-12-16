/* Shared screen references, with short, ordered itineraries for each audience. */
(function () {
  'use strict';
  var A=window.AIAE,ALL=['business','technical','qa'],BT=['business','technical'],TQ=['technical','qa'],BQ=['business','qa'],steps=[];
  A.tourTracks=[{key:'full',label:'Full demo tour',description:'The complete delivery lifecycle, with an interactive prototype you can explore.'},{key:'business',label:'Business tour',description:'Scope, requirements, lead workflows, decisions and delivery outcomes.'},{key:'technical',label:'Technical tour',description:'Data, architecture, agents, implementation, code and delivery artifacts.'},{key:'qa',label:'QA tour',description:'Acceptance criteria, application scenarios, test data, results and UAT.'}];
  function params(view,at,extra){return Object.assign({sys:'jp-newsletter',view:view,at:at},extra||{});}
  function add(id,chapter,page,p,highlight,title,narration,tracks,extra){steps.push(Object.assign({id:id,chapter:chapter,page:page,params:p,highlight:highlight,title:title,narration:narration,track:['full'].concat(tracks||[]),oldScreens:[],notes:[],feedback:[]},extra||{}));}
  add('T00I','Welcome','index',{view:'sign-in',firstrun:'1'},'index-page-intro','Explore the complete lead management experience','Choose Full demo, Business, Technical or QA. This walkthrough uses isolated sample states and leaves your saved project decisions unchanged.',ALL,{intro:true});
  add('T01','Welcome','index',{view:'sign-in',firstrun:'1'},'login-form','Sign in with email and password','The platform starts with email and password access. The tour previews the login form; it does not sign in to MetLife or connect an external identity provider.',ALL,{oldScreens:[1]});
  add('T03I','Projects','systems',{ws:'ws-jp-digital-sales',u:'1'},'systems-page-intro','Start or continue a project','Project cards show the current lifecycle stage and the next action. The selected project and market stay with you throughout this tour.',ALL,{intro:true,oldScreens:[2]});
  add('T03','Projects','systems',{ws:'ws-jp-digital-sales',u:'1'},'how-it-works','Follow the delivery lifecycle','Move from Context and Requirements through Data Design, Solution Design, Test Cases, Synthetic Data, Interactive preview, Build Plan, Code build, Application testing and Handover.',ALL);
  add('T07I','Create Project','new-system',{step:'start',ws:'ws-jp-digital-sales'},'setup-page-intro','Define the application and upload requirements','Give the project a clear name and bring the documents describing its goals, workflows, data and constraints. Partial inputs lead to clarification questions rather than invented facts.',ALL,{intro:true,oldScreens:[3]});
  add('T10I','Create Project','new-system',{step:'people',ws:'ws-jp-digital-sales'},'approvers','Choose flexible stage reviewers','Use one person for every stage, reuse a reviewer across stages, or assign different reviewers. Signed-in users can approve this prototype; the assignments describe the intended review responsibilities.',BT,{intro:true});
  add('T11I','Create Project','new-system',{step:'repository',ws:'ws-jp-digital-sales'},'repo-card','Configure the repository with a PAT','Review the GitHub repository and branch settings. The connection uses a Personal Access Token, with a local demo connection here. Repository baseline review is optional in this prototype.', ['technical'],{intro:true,oldScreens:[4]});
  add('T77I','Context','context',params('conversation','setup.created'),'context-page-intro','Clarify the intended application','Select Use sample answers to fill the demo questionnaire, or answer the questions marked with an asterisk yourself.',ALL,{intro:true,oldScreens:[6]});
  add('T77','Context','context',params('conversation','setup.created'),'clarification-form','Answer and save clarifications','Select Check answers. AIAE asks follow-up questions about missing or unclear details. Once all required answers are clear, the project moves to Review.',ALL);
  add('T12','Context','context',params('analysis','context.analysing'),'analysis-timeline','Process the requirements and answers','AIAE combines the supplied documents with the confirmed answers to prepare the detailed Review.',ALL,{intro:true});
  add('T12I','Context','context',params('analysis','context.documents'),'context-page-intro','Review what will be developed','Review explains the business goal, people, scope, application behaviour, data and operating rules. Use its table of contents to review the complete context.',ALL,{intro:true,oldScreens:[7]});
  add('T13','Context','context',params('analysis','context.documents'),'context-package','Confirm the project context','Review the project scope, workflows, rules, sources and documented assumptions in Context Review.',ALL);
  add('T20','Context','context',params('package','context.documents'),'context-page-intro','Review the Context Package','The package brings together the recorded answers and source documents as the starting basis for Business requirements. Open questions belong in Clarification questions.',ALL,{intro:true,oldScreens:[8]});
  add('T21','Context','context',params('package','context.documents'),'context-contents','Navigate the context document','Use the contents to inspect the application scope, source register, lead journey and recorded assumptions. The package describes the agreed context rather than a second questionnaire.',BT);
  add('T22','Context','context',params('package','context.documents'),'context-gate','Approve context or request changes','The single review footer offers Request changes and Approve. Change requests open the conversation with this artifact linked; successful approval proceeds to Requirements.',ALL);
  add('T25I','Project Overview','system',params('overview','context.approved'),'system-page-intro','See progress and the next action','The project overview gives a shared view of progress, stage decisions and the next action. Business, technical and QA tours all refer to this same project.',ALL,{intro:true,oldScreens:[5]});
  add('T28I','Requirements','requirements',params('review','requirements.review'),'requirements-page-intro','Agree the requirements and acceptance criteria','Review capability-based requirements such as authentication, lead capture, consent and advisor handoff. Each requirement describes the intended behaviour and how it will be accepted.',ALL,{intro:true,oldScreens:[9]});
  add('T28','Requirements','requirements',params('review','requirements.review'),'requirements-list','Inspect a detailed requirement','Select View details for a requirement to review its description, business rules and acceptance criteria. Implementation tasks are defined later in Build Plan.',ALL,{explore:'[data-action="req-select"]'});
  add('T30','Requirements','requirements',params('review','requirements.review'),'decision-bar','Approve the requirement set','Request changes against the current requirement version or approve it to continue to Data Design. The tour never records a real approval for you.',ALL);
  add('T31I','Data Design','data',params('mapping','data.mapping'),'field-mapping-summary','Review the mapping inputs','Field mapping connects project sources to the application data model.',TQ,{intro:true,oldScreens:[10]});
  add('T31','Data Design','data',params('mapping','data.mapping'),'field-mapping-table','Review the mapping inputs','Read across each row to see the source field, its transformation and the destination in the application.',TQ);
  add('T32I','Data Design','data',params('mapping','data.mapping'),'field-mapping-summary','Connect source fields to the application model','Use the table to compare how source fields are converted and stored. The status column shows which mappings still need review.',TQ,{intro:true});
  add('T32','Data Design','data',params('mapping','data.mapping'),'field-mapping-table','Inspect a field mapping','Select View details to see the source file, field references and any rules or examples for that mapping.',TQ,{explore:'[data-action="data-mapping-detail-view"]'});
  add('T33G','Data Design','data',params('mapping','data.mapping'),'decision-bar','Review the field mapping version','Request changes to the mapping in the linked conversation or approve the current version to open the ER Diagram.',TQ);
  add('T34I','Data Design','data',params('flow','data.mapping'),'data-page-intro','Follow the complete application data flow','Read the connected flow from email/password login through lead capture, permission checks, processing, advisor handoff, outcomes and sign-out.',ALL,{intro:true});
  add('T34','Data Design','data',params('flow','data.mapping'),'lead-flow','Understand decisions and return paths','Follow the arrows and decision branches. Consent holds, human reviews, follow-up and failure paths explain how work pauses or returns without losing the lead context.',ALL);
  add('T35I','Data Design','data',params('model','data.model'),'erd','Review the ER diagram','Inspect the tables, keys and relationships that support the application. The same model determines the structure of synthetic data.',TQ,{intro:true});
  add('T35G','Data Design','data',params('model','data.model'),'decision-bar','Approve the data model','Use Request changes for corrections to tables or relationships. Approve the ER version to open Business flow.',TQ);
  add('T38II','Solution Design','design',params('architecture','design.done',{kind:'infra'}),'arch-canvas','Inspect infrastructure architecture','Follow the hosting, application services, storage, networking and observability connections. Use the diagram controls to inspect the deployment structure.', ['technical'],{intro:true,oldScreens:[11,12]});
  add('T43BI','Solution Design','design',params('architecture','design.done',{kind:'ai'}),'arch-canvas','Inspect AI architecture and orchestration','Follow the lead management agents, LangGraph orchestrator, MetIQ model calls and G1–G5 human reviews. Inspect contact permission, follow-up timing, advisor allocation and recorded outcomes.',TQ,{intro:true});
  add('T43AR','Solution Design','design',params('architecture','design.done',{kind:'ai'}),'design-gate','Review the architecture decision','Approve the architecture version or request changes through its linked conversation. Infrastructure and AI share one clear review footer.', ['technical']);
  add('T30I','Test Cases','cases',params('cases','data.approved'),'cases-page-intro','Review the proposed test coverage','Test Cases translates the requirements into scenarios, preconditions, test steps, inputs and expected results. Proposed cases are not executed test evidence.',ALL,{intro:true});
  add('T30A','Test Cases','cases',params('cases','data.approved'),'cases-list','Inspect a case and its expected result','Search or filter the cases, then select View details to read the requirement, preconditions, inputs, steps and expected result in the sidebar.',TQ,{explore:'[data-action="cases-detail-open"]'});
  add('T30B','Test Cases','cases',params('cases','data.approved'),'cases-decision','Approve the case set','Approve the test case version or request changes to its coverage and expected results. Synthetic Data comes next.',ALL);
  add('T40I','Interactive preview','interactive-prototype',params('prototype','synthetic.approved'),'prototype-workspace','Explore the proposed application','Choose Lead Gen form or Admin Portal, then select the image to launch it in a new tab. Use Request changes to send feedback to AIAE.',ALL,{intro:true,oldScreens:[13]});
  function product(id,screen,title,narration,tracks,extra){add(id,'Japan Application','prototype',params('app','design.done',{experience:'japan',jpScreen:screen,id:'JP-1001',v:'1'}),'prototype-app',title,narration,tracks,Object.assign({intro:true,markets:['JP']},extra||{}));}
  product('JP-LOGIN','login','Japan application: email/password access','Start the actual Japan application experience. Email/password sign-in, account creation and password visibility controls are interactive local demo behaviours.',ALL);
  product('JP-SIGNUP','signup','Create a Japan application account','Review the account registration form and its validation. The prototype uses sample accounts; this walkthrough does not create an account in a production system.',BQ);
  product('JP-DASHBOARD','dashboard','Read the Japan operations dashboard','See lead volumes, journey stages, pending human reviews and handoff activity. Use the navigation to explore each operating area with the same sample lead.',ALL);
  product('JP-SCOPE','scope','Understand the complete lead management scope','Review the Japan S1–S7 journeys, the retained Japan agents and the lead management additions. Scores use the configured 0–1 contract; supplied values stay unchanged unless POC event scoring is selected. Advisor handoff is separate from a policy sale.',ALL);
  product('JP-CAPTURE','capture','Capture an enquiry and retain its source','Inspect how a quote, consultation or referred enquiry records contact details, purpose and acquisition source. Source attribution continues through allocation and outcome reporting.',ALL);
  product('JP-LEADS','leads','Find and prioritize leads','Search the lead list and review each lead’s scenario, 0–1 engagement score, permission and current stage. Open a lead to inspect the full operating context.',ALL);
  product('JP-LEAD','lead','Review the complete lead detail','Inspect the lead profile, needs, recorded consent, engagement and journey history. The next action explains the human decision or agent step that is waiting.',ALL);
  product('JP-IDENTITY','identity','Resolve identity and possible duplicates','Review duplicate candidates and the evidence linking source records to one person. An uncertain match holds the affected lead instead of silently merging identities.',ALL);
  product('JP-CONSENT','consent','Check consent and contact preferences','Review purpose, channel, evidence, withdrawal and suppression. A queued message must still satisfy current consent and contact restrictions when dispatch is attempted.',ALL);
  product('JP-CAMPAIGNS','campaigns','Review campaigns and communication','Inspect campaign journeys and drafted content. Sending remains subject to content review, current permission, quiet hours and contact limits.',ALL);
  product('JP-AGENTS','agents','Follow agents and the LangGraph orchestrator','Follow the connected agent graph, the selected lead’s state and the human gates. The local sandbox demonstrates routing and review; it does not call MetIQ or external delivery services.',ALL);
  [
    ['G1','Content compliance before sending','G1 reviews every outgoing email. Approval returns it to dispatch checks; edits or rejection return it to content strategy and writing without bypassing permission.'],
    ['G2','Persona and scenario review','G2 resolves uncertain classification and the S6/S7 consultation routes. Confirm the scenario or hold the lead; the approved decision determines the next agent path.'],
    ['G3','Approve dormant lead revival','G3 reviews the audience and conditions before an S4 revival restarts. A held or rejected campaign leaves the lead dormant without releasing a revival email.'],
    ['G4','Accept an advisor handoff','G4 records advisor acceptance with eligibility, capacity and a response deadline. Rejection or hold returns the lead for follow-up or reallocation; handoff is not a sale.'],
    ['G5','Review borderline priority','G5 chooses handoff or continued follow-up for a borderline 0–1 score. The decision changes the route and records the reason; it never recalculates the supplied score.']
  ].forEach(function(g){product('JP-'+g[0],'scope',g[0]+' · '+g[1],g[2],ALL,{intro:false,highlight:'jp-gate-'+g[0]});});
  product('JP-REVIEWS','reviews','Work through the human review queue','See the pending review decisions and the lead context behind each one. Approve, request changes, hold or reject within the local sample experience.',ALL);
  product('JP-HANDOFF','handoff','Allocate an eligible advisor','Inspect region, language, skill and capacity when assigning an advisor. Track acceptance and follow-up responsibility without treating assignment as an application or sale.',ALL);
  product('JP-APPLICATIONS','applications','Track applications and actual outcomes','Review the application, identity checks, underwriting and recorded policy evidence. A confirmed sale requires a separate outcome record.',ALL);
  product('JP-REVIVAL','revival','Manage follow-up and dormant leads','Record why a lead did not convert, then choose follow-up, pause, revival or closure. Revival returns through G3 and the permitted lead management loop.',ALL);
  product('JP-CUSTOMERS','customers','Continue the customer relationship','Review onboarding, renewal, retention and additional-needs journeys after an actual sale. Servicing ownership and permitted purposes still govern contact.',BQ);
  product('JP-ANALYTICS','analytics','Reconcile lead and business outcomes','Follow acquisition source through lead, advisor handoff, application and sale. Counts describe the isolated sample and do not represent live MetLife performance.',ALL);
  product('JP-ACTIVITY','activity','Inspect agent and human decision history','Review the recorded sequence of actions, decisions and reasons for the sample lead. History explains what happened and which agent or person made the decision.',ALL);
  product('JP-SETTINGS','settings','Review regional operating controls','Inspect Japan time, quiet hours, contact caps, priority thresholds and response deadlines. Changed rules must be rechecked before queued work proceeds.',TQ);
  product('JP-SIGNOUT','settings','Review account controls and sign-out','Review the sample account and sign-out action. Sign-out ends the application session; the tour remains an independent presentation of the project.',BQ,{highlight:'jp-account'});
  [
    ['signup','Customer registration','Review customer sign-up, source attribution and contact permissions. This is the India sample application; Japan uses its separate agent and gate experience.'],
    ['preferences','Customer preferences','Inspect channel consent, opt-out choices and the purpose of contact. Withdrawal must affect future and queued communication.'],
    ['advisor-signin','Advisor access','Review the advisor entry point and its sample credentials. This tour never authenticates against external MetLife systems.'],
    ['lead-queue','Advisor lead queue','Find a lead and review its priority, current journey and next action before opening its full detail.'],
    ['lead-profile','Advisor lead details','Inspect the contact profile, needs, engagement, supplied score and handoff context for one sample lead.'],
    ['nurture-timeline','Lead management timeline','Follow the recorded contacts, rules and journey decisions. The timeline explains how the next action was reached.'],
    ['handoff','Advisor handoff queue','Review ready leads and the advisor handoff summary. A handoff remains distinct from an actual application and sale.'],
    ['campaign-dashboard','Campaign reporting','Review sample campaign activity and outcomes. These are prototype metrics, not connected production reporting.']
  ].forEach(function(s,i){add('IN-APP-'+i,'India Application','prototype',params('app','design.done',{screen:s[0],v:'1'}),'prototype-app',s[1],s[2],ALL,{intro:true,markets:['IN']});});
  add('T43E','Interactive preview','interactive-prototype',params('prototype','synthetic.approved'),'prototype-decision','Approve the application experience','Review the shared Lead Management screens and workflows. Select Next to record your approval and continue to the Build Plan.',ALL,{oldScreens:[14]});
  add('T52BI','Synthetic Data','synthetic-data',params('data','synthetic.review'),'synthetic-preview','Preview generated ER-based records','AIAE generates records for the approved ER tables. Inspect keys, relationships and every row; business tables generally have more records than small authentication or reference tables.',ALL,{intro:true});
  add('T52B','Synthetic Data','synthetic-data',params('data','synthetic.review'),'synthetic-preview','Review the generated dataset','Preview the records AIAE generated for the project. Check the tables and validation results before approval.',TQ,{intro:true});
  add('T45I','Build Plan','plan',params('plan','plan.review'),'plan-page-intro','Turn the approved scope into implementation tasks','The plan organizes requirements into detailed tasks, phases, estimates and dependencies. Test cases remain in their dedicated stage.',ALL,{intro:true,oldScreens:[15,16,17]});
  add('T45','Build Plan','plan',params('plan','plan.review'),'requirement-plan','Inspect what to develop and how','Open a task to review its scope, implementation steps, libraries, interfaces, code areas, deliverables and acceptance criteria. Dependencies determine which tasks can run together.',TQ,{explore:'[data-action="plan-task-open"]'});
  add('T47A','Build Plan','plan',params('plan','plan.review'),'plan-review-preview','Review the Build Plan decision','Use the single Request changes and Approve footer. Approval starts Build with the agreed tasks and inputs; the demo does not record that approval.',BT);
  add('T48','Build','build',params('build','build.running',{delivery:'building'}),'build-page-intro','Build independent tasks in parallel','Independent tasks can run together; tasks with dependencies wait for prerequisites. The sample illustrates Not started, In progress and Completed states without executing a production build.',ALL,{intro:true,oldScreens:[18,19,20]});
  add('T48T','Build','build',params('build','build.review',{delivery:'built'}),'task-timeline','Complete a task only after its checks pass','Inspect each task’s mapped local checks. A failure keeps the task In progress and blocks dependent work; the completed sample shows the successful local-check state.',TQ);
  add('T51','Build','build',params('build','build.review',{delivery:'built'}),'build-code-browser','Browse prototype and Japan reference code','Open Monaco on the current prototype and executed runtime checks. Select Japan reference to inspect the earlier frontend/backend application separately. Maximize the editor to read a file.', ['technical'],{explore:'[data-action="build-code-open"]',oldScreens:[21]});
  add('T53I','Application Testing','test',params('final','test.running',{delivery:'running'}),'final-testing','Run the final regression automatically','Once every Build task passes, final regression starts automatically. This read-only sample shows the running state; live execution records actual source-bound local assertions.',ALL,{intro:true,oldScreens:[22]});
  add('T55','Application Testing','test',params('evidence','test.fixed',{delivery:'failed'}),'evidence-toc','Inspect a failed test and its reason','This deliberately failed sample demonstrates the failure path. Filter Failed results, open Details and inspect the failure message. It is never presented as passed evidence.',TQ,{intro:true,explore:'[data-action="delivery-result-detail"]',oldScreens:[23]});
  add('T56I','Application Testing','test',params('final','test.fixed',{delivery:'passed'}),'final-testing','Retest and review the successful state','After a fix, rerun the affected checks and final regression. This sample shows the successful state; unexecuted business cases and production CI remain explicitly Not run.',ALL,{intro:true,oldScreens:[24]});
  add('T56EI','Application Testing','test',params('evidence','test.evidence',{delivery:'evidence'}),'test-page-intro','Review clear passed, failed and not-run evidence','Read result totals and separate final regression, Build task checks and approved business cases. Evidence retains the source, plan and dataset references.',ALL,{intro:true,oldScreens:[25]});
  add('T56D','Application Testing','test',params('evidence','test.evidence',{delivery:'evidence'}),'evidence-toc','Find and inspect individual results','Use suite selection, search, status filtering and pagination to inspect every result. Duration and failure details describe local prototype execution; business UAT still requires real testing.',TQ,{explore:'[data-action="delivery-result-detail"]'});
  add('T56HP','Handover','test',params('handover','test.evidence',{delivery:'handover'}),'handover-package','Review the Business UAT sheet','Download the generated sheet, test each case and upload your results. Other handover files are available below.',ALL,{intro:true});
  [['code','Source code','Inspect the current prototype and runtime checks, then choose the separately identified Japan reference frontend/backend source. The ZIP keeps reference-application/ separate from the current prototype.', ['technical']],['documents','Project documents','Preview the exact context, requirements, architecture, ER model, Build Plan and approval records included in the pack.',BT],['data','Test dataset','Preview the exact sample records by ER table, including pagination and the stored column values.',TQ],['evidence','Execution evidence','Preview individual results and source references in the handover pack. Sample demonstrations do not attest to production execution.',TQ],['prototype','Interactive application','Open the maximizable application preview directly from handover, or explore it in a new tab.',ALL],['uat','Business UAT sheet','Inspect requirement-linked cases, inputs and expected outcomes. Actual results, tester and sign-off stay blank until business testing is performed.',BQ]].forEach(function(item){add('HANDOVER-'+item[0],'Handover','test',params('handover','test.evidence',{delivery:'handover'}),'handover-'+item[0],'Preview '+item[1].toLowerCase(),item[2]+' Close the preview to return to the tour.',item[3],{explore:'[data-action="delivery-artifact-preview"][data-kind="'+item[0]+'"]'});});
  add('T56H','Handover','test',params('handover','test.evidence',{delivery:'handover'}),'handover-decision','Complete business sign-off','In saved work, review the uploaded results and confirm business sign-off. Use follow-ups to request fixes. Finish closes this read-only tour.',ALL);
  // Each itinerary is a deliberate story. Optional screen references above are not additional tour stops.
  var itineraries = {
    full: ['T00I','T03I','T07I','T10I','T11I','T77I','T22','T28','T32','T35I','T38II','T43BI','T34','T30A','T52BI','T40I',
      'T43E','T45','T48','T51','T53I','T55','T56EI','T56H'],
    business: ['T00I','T07I','T77I','T22','T28','T40I','T43E','T56H'],
    technical: ['T00I','T11I','T22','T28','T32','T35I','T38II','T43BI','T34','T52BI','T45','T48','T51','T53I','T56EI','T56H'],
    qa: ['T00I','T77I','T28','T35I','T34','T30A','T52BI','T40I','T48T','T55','T56EI','T56H']
  };
  // Handoffs stay on an owned screen and explain the work between audience-specific stops.
  function handoff(track, id, before, anchor, title, narration, work) {
    var source = steps.find(function (s) { return s.id === anchor; });
    var step = {id:id, chapter:'Team handoff: '+work[0].label, page:source.page, params:Object.assign({},source.params,{handoff:id}),
      highlight:'team-handoff', title:title, narration:narration, work:work, handoff:true, track:[track], oldScreens:[], notes:[], feedback:[]};
    steps.splice(steps.findIndex(function (s) { return s.id === before; }),0,step);
    itineraries[track].splice(itineraries[track].indexOf(before),0,id);
  }
  handoff('business','TEAM-BUSINESS-SETUP','T77I','T07I','The Technical team is preparing the repository',
    'The Technical team is working with AIAE to prepare the project repository and connection details. You will continue with the business clarification questions next.',
    [{label:'Repository setup',team:'Technical team'}]);
  handoff('business','TEAM-BUSINESS-DESIGN','T40I','T28','Technical and QA teams are preparing the design',
    'Requirements are approved. The Technical team and AIAE are preparing data design and solution architecture. QA and AIAE are preparing test cases and synthetic data. Next, review the interactive prototype.',
    [{label:'Data Design',team:'Technical team'},{label:'Solution Architecture',team:'Technical team'},{label:'Test Cases',team:'QA team'},{label:'Synthetic Data',team:'QA team'}]);
  handoff('business','TEAM-BUSINESS-DELIVERY','T56H','T40I','Technical and QA teams are preparing delivery',
    'The Technical and QA teams are working with AIAE to review the Build Plan, build the application, and review its test evidence. Next, you will review the handover and business UAT materials.',
    [{label:'Build Plan',team:'Technical team'},{label:'Build',team:'Technical team'},{label:'Application Testing',team:'QA team'}]);
  handoff('technical','TEAM-TECHNICAL-CONTEXT','T22','T11I','The Business team is clarifying the scope',
    'The Business team is working with AIAE to clarify the market process, channels and expected outcomes. You will review the resulting Understanding next.',
    [{label:'Business clarification',team:'Business team'}]);
  handoff('technical','TEAM-TECHNICAL-REVIEW','T52BI','T34','The QA team is reviewing test cases',
    'The QA team works with AIAE on requirement-linked test cases. Once the cases are approved, AIAE generates synthetic data for review.',
    [{label:'Test Cases',team:'QA team'}]);
  handoff('qa','TEAM-QA-SETUP','T77I','T00I','Business and Technical teams are setting up the project',
    'The Business team is bringing the requirements and source documents, and the Technical team is preparing the repository with AIAE. Next, you will inspect the clarification questions.',
    [{label:'Project inputs and scope',team:'Business team'},{label:'Repository setup',team:'Technical team'}]);
  handoff('qa','TEAM-QA-DESIGN','T34','T35I','The Technical team is preparing the architecture',
    'The Technical team is working with AIAE on infrastructure, AI architecture and controlled orchestration. Next, you will inspect the business flow.',
    [{label:'Solution Architecture',team:'Technical team'}]);
  handoff('qa','TEAM-QA-BUILD','T48T','T40I','The Technical team is implementing the application',
    'The Technical team is working with AIAE to prepare the Build Plan, build the tasks and run their checks. Next, you will inspect the completed task checks before application testing.',
    [{label:'Build Plan',team:'Technical team'},{label:'Build',team:'Technical team'}]);
  // Setup/clarification handoffs precede review; all downstream work requires its owner's signoff.
  [
    ['TEAM-BUSINESS-DESIGN','requirements','signoff-approve','requirements.approved','T28','decision-bar'],
    ['TEAM-BUSINESS-DELIVERY','preview','wf-prototype-approve','prototype.approved','T43E','prototype-decision'],
    ['TEAM-TECHNICAL-REVIEW','data','data-approve-flow','data.approved','T34','decision-bar'],
    ['TEAM-QA-DESIGN','data','data-approve-model','data.approved','T35I','decision-bar'],
    ['TEAM-QA-BUILD','preview','wf-prototype-approve','prototype.approved','T40I','prototype-decision']
  ].forEach(function (entry) {
    var handoff = steps.find(function (s) { return s.id === entry[0]; });
    handoff.afterApproval = entry[1];
    handoff.approvalAction = entry[2];
    handoff.approvalStep = entry[4];
    handoff.params.at = entry[3];
    var review = steps.find(function (s) { return s.id === handoff.approvalStep; });
    review.highlightByTrack = review.highlightByTrack || {};
    review.highlightByTrack[handoff.track[0]] = entry[5];
  });
  A.tourItineraries = itineraries;
  A.tourStepsFor = function (track, market) {
    track = A.tourTracks.some(function (t) { return t.key === track; }) ? track : 'full';
    return itineraries[track].map(function (id) { return steps.find(function (s) { return s.id === id; }); })
      .filter(function (s) { return s && (!s.markets || s.markets.indexOf(market) !== -1); });
  };
  steps.forEach(function (s) {
    s.audiences = s.track.slice(); // Keep ownership for optional references outside the itinerary.
    s.track = Object.keys(itineraries).filter(function (track) { return ['JP','IN'].some(function (market) { return A.tourStepsFor(track, market).indexOf(s) !== -1; }); });
    s.referenceOnly = !s.track.length;
  });
  function explain(id, title, narration, extra) {
    var s = steps.find(function (step) { return step.id === id; });
    Object.assign(s, { title:title, narration:narration }, extra || {});
  }
  explain('T00I','Start a focused lead management tour','Sign-in protects the workspace. Your selected demo follows the project from its inputs to delivery, showing the screens assigned to your audience. Sample states leave saved project decisions unchanged.');
  explain('T07I','Create the project and attach its inputs','Name the application and upload requirements, journeys, data rules or other documents. Missing information becomes a clarification or assumption. One reviewer can cover every stage, or stages can have different reviewers.');
  explain('T77I','Clarify the current market process','Clarify your lead sources, contact rules and advisor handoffs. Select Use sample answers to fill the demo questionnaire, then select Check answers.');
  explain('T13','Review the project context','Review scope, people, end-to-end behaviour, data and controls using the contents. The reviewed package provides the basis for Business requirements.',{intro:true});
  explain('T22','Review and approve the application context','Review scope, sources and documented assumptions in the context package. Request changes opens the linked conversation. Approval opens Business requirements.',{intro:true});
  explain('T28','Review a requirement and its acceptance criteria','Select View details for a requirement to inspect its description, rules and measurable acceptance criteria. Close the detail to request changes or approve the requirement set. Implementation tasks are defined later.',{intro:true});
  explain('T32','Inspect field origins and transformations','Read across the table from the source field through any conversion to the target field. Select View details to see the source file, rules and examples for a mapping.',{intro:true});
  explain('T34','Follow the business flow','Trace sign-in, capture, identity, permission, processing, advisor handoff, policy outcomes and sign-out. Decision branches show holds, human reviews, retries and return paths without losing lead context.',{intro:true});
  explain('T35I','Review the ER model and its constraints','Inspect entities, primary and foreign keys, types and relationships. This model defines the synthetic test dataset. Approve the diagram to continue to Architecture.');
  explain('T43BI','Inspect AI architecture and controlled orchestration','Trace the lead from intake, identity and consent through classification, Japanese content, engagement, advisor handoff and outcomes. Inspect LangGraph orchestration, MetIQ model access, G1–G5 reviews and audit history.');
  explain('T30A','Inspect requirement-linked test coverage','Open a case for its preconditions, inputs, steps and expected result. Check happy paths, invalid inputs, permissions, boundaries, duplicate events and failure handling. Close the detail to request changes or approve the proposed case set.',{intro:true});
  explain('T40I','Explore the proposed application experience','Choose Lead Gen form or Admin Portal, then select the image to launch it in a new tab. Use Request changes to send feedback to AIAE.');
  explain('JP-LOGIN','Review application access and account controls','The delivered application has its own sign-in, registration and account controls. Explore the sample forms and sign-out behaviour; the walkthrough does not authenticate against production systems.');
  explain('JP-LEAD','Inspect a lead and its operating context','Review identity, needs, purpose/channel permission, supplied score, engagement and decision history. The next action explains the pending agent or human step. Advisor handoff and policy sale remain distinct.');
  explain('JP-AGENTS','Trace orchestration, agents and decision history','Follow the connected LangGraph flow and the selected lead state. Inspect agent inputs, outputs, retries and human-return paths; use Activity for the decision history. These local samples do not call external model or delivery services.');
  explain('JP-SCOPE','Review S1–S7 and all five human gates','Inspect the journeys and G1 content review, G2 uncertain routing, G3 dormant revival, G4 advisor acceptance and G5 borderline priority. Holds and rejection return work for correction. Open individual reviews when more detail is needed.');
  explain('JP-CONSENT','Check permission, withdrawal and suppression','Inspect permission by purpose and channel. Withdrawal must affect queued and future contact; missing or conflicting permission cannot authorise sending. Check the contact-window and frequency cases before release.');
  explain('JP-APPLICATIONS','Separate advisor handoff from application and sale','Follow application, identity checks, underwriting and authoritative policy outcomes. Retried events must not duplicate sales. After an actual sale, permitted onboarding, renewal and retention journeys continue in Customers.');
  explain('T52BI','Review synthetic data','AIAE generates records from the ER diagram based on your project inputs. Preview the tables and check types, keys and relationships. Approve the dataset to open the Interactive preview.');
  explain('T45','Inspect implementation scope, libraries and dependencies','Select View details to review what to develop, implementation steps, libraries, interfaces, code locations and acceptance checks. Dependencies distinguish parallel work from sequential work. Review and approve the plan on this page.',{intro:true});
  explain('T48','Build tasks automatically with dependency and test gates','Independent tasks run in parallel; dependent tasks wait. Inspect Not started, In progress and Completed. A task completes only after its checks pass; failures stay visible for fixing and retesting. The tour shows sample states.');
  explain('T53I','Run final application regression after Build','Final regression starts after the task checks pass. It tests the integrated application, not just individual tasks. This read-only sample shows progress; saved execution records the tested source, plan and dataset.');
  explain('T56EI','Inspect passed, failed and unexecuted evidence','Check suite totals and open an individual result for expected versus actual behaviour, duration and evidence. Separate final regression, task checks and business cases that were not run. A demonstration is not production execution.',{explore:'[data-action="delivery-result-detail"]'});
  explain('T56H','Review artifacts, business UAT and handover','Preview source code, documents, ER-aligned data, evidence and the application; download the complete ZIP. Business UAT keeps actual results, tester and sign-off blank until users test. Explore the UAT sheet, then finish this read-only tour.',{intro:true,explore:'[data-action="delivery-artifact-preview"][data-kind="uat"]'});
  steps.find(function(s){return s.id==='T56H';}).narrationByTrack = {
    business:'Review the working application, agreed scope, final evidence and Business UAT sheet. Preview the artifacts or download the ZIP. Actual UAT results and sign-off stay blank until business users perform the checks.',
    technical:'Review frontend/backend source, manifests, setup instructions, documents, data, prototype and exact-version evidence. Preview the artifacts and download the ZIP. External deployment and business UAT remain separate responsibilities.',
    qa:'Trace cases to final results and evidence, then preview the Business UAT sheet. Confirm its expected outcomes and inputs; actual results, tester and sign-off remain blank until users execute the checks. The handover ZIP retains all available artifacts.'
  };
  A.defineTourSteps(steps);
})();
