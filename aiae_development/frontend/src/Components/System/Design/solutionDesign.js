// Solution Design content follows the prototype architecture definitions.
  function specification(view, marketCode) {
    var jp = marketCode === 'JP', rows, links;
    if (view !== 'ai') {
      rows = [
        ['Public edge & application access', [
          {id:'az-appgw', title:'Application Gateway', sub:'HTTPS ingress · web application firewall'},
          {id:'application-auth', title:'Application authentication', sub:'Email + password · session validation', icon:'lock', what:'The application authenticates users with an email address and password. Store password hashes, validate sessions and enforce application permissions.', controls:['Hashed passwords; never plaintext', 'Session expiry and sign-out', 'Permissions enforced by the API']},
          {id:'az-keyvault', title:'Key Vault', sub:'Service credentials · encryption keys'}]],
        ['Private application network · proposed Azure services', [
          {id:'az-aca', title:'Container Apps', sub:'Web application · authenticated APIs'},
          {id:'az-servicebus', title:'Service Bus', sub:'Queued work · bounded retries'},
          {id:'az-func', title:'Functions / workers', sub:'Intake jobs · scheduled follow-ups'}]],
        ['Data services · private access', [
          {id:'az-sql', title:'SQL database', sub:'Leads · consent · accounts · audit'},
          {id:'az-blob', title:'Document storage', sub:jp?'Message templates · consent evidence':'Approved inputs · generated artifacts', what:jp?'Store the approved Japan message templates, consent evidence and permitted application documents.':undefined},
          {id:'az-redis', title:'Cache & rate limits', sub:'Short-lived state · duplicate locks'}]],
        ['Operations & controlled integrations', [
          {id:'az-monitor', title:'Application monitoring', sub:'Health · latency · failure alerts'},
          {id:'az-loganalytics', title:'Centralized logs', sub:'Redacted diagnostics · audit queries'},
          {id:'integration-egress', title:'Integration egress', sub:jp?'Adobe Campaign · Salesforce':'Approved contact provider · Salesforce', icon:'link', what:'Workers use controlled outbound connections to the approved contact provider and CRM. Credentials are obtained through the secret store; failures remain queued for bounded retry.', controls:['Only permitted endpoints', 'Timeouts and bounded retries', 'Record delivery and handoff failures']}]]
      ];
      links = [['az-appgw','az-aca','HTTPS'],['application-auth','az-aca','Session checks'],['az-keyvault','az-func','Secret refs'],['az-aca','az-servicebus','Enqueue'],['az-servicebus','az-func','Consume'],['az-aca','az-sql','Read / write'],['az-func','az-blob','Artifacts'],['az-func','az-redis','Locks'],['az-sql','az-monitor','Health'],['az-blob','az-loganalytics','Audit events'],['az-func','integration-egress','Outbound requests']];
    } else if (jp) {
      rows = [
        ['Japan lead intake & contact permission', [
          {id:'ai-intake',title:'A0 · Enquiry intake',sub:'Channel · enquiry · introducing agent',icon:'users',what:'Capture the Japan enquiry and retain its channel, original source and introducing agent throughout the lead journey.',data:['Enquiry details','Source channel and introducing agent'],controls:['Keep source attribution','Reject duplicate source events']},
          {id:'lead-identity',title:'A1 · Customer identity',sub:'Match records · review uncertain duplicates',icon:'users',what:'Match incoming enquiries to the same person without losing source records. Uncertain matches wait for an identity decision.',controls:['Preserve original identifiers','Hold uncertain matches for review']},
          {id:'lead-consent',title:'C1 · Consent & preferences',sub:'Purpose · channel · withdrawal',icon:'shield-check',what:'Read the recorded contact permission and preferences before any customer communication or advisor callback.',controls:['No contact without applicable permission','Withdrawal stops queued messages']}]],
        ['Japan lead orchestration, model access & state', [
          {id:'ai-langgraph',title:'LangGraph orchestrator',sub:'Lead state · agent routing · human gates',icon:'workflow',what:'Coordinate the Japan lead-management agents for each lead. Persist the current step, pause for human decisions and resume the same lead after a decision.',controls:['Persist state before a review pause','Bound retries and timeouts','Keep each action linked to its lead']},
          {id:'ai-metiq',title:'MetIQ model gateway',sub:'Intent · Japanese content · advisor brief',icon:'sparkles',what:'Provide model calls for intent interpretation, Japanese message drafting and advisor briefing using the permitted lead fields, configured prompts and approved message templates.',data:['Permitted enquiry and engagement fields','Configured prompts and Japanese message templates'],controls:['Minimise personal data','Validate structured responses','Record model version and call outcome']},
          {id:'lead-state',title:'Lead & journey records',sub:'Enquiries · engagement · review decisions',icon:'database',what:'Store the lead, source attribution, preferences, engagement, current journey step and human decisions. Agents read and update the permitted records through application services.',controls:['Lead-scoped access','Idempotent updates','Keep decision and outcome history']}]],
        ['Classification, Japanese messaging & engagement agents', [
          {id:'agent-qualification',title:'Persona & intent',sub:'A2 classification · A3 enquiry intent',icon:'users',agents:[{label:'A2 · Persona',does:'Propose the Japan scenario and flag uncertain classifications.'},{label:'A3 · Intent',does:'Interpret enquiry notes and engagement for the next permitted action.'}],what:'Classify the enquiry and interpret intent. Uncertain or designated consultation scenarios pause at G2 before the journey continues.',controls:['Use the configured Japan scenario definitions','Record confidence and the reason','Do not invent missing customer information']},
          {id:'agent-content',title:'Content strategy & writer',sub:'A4 message strategy · A5 Japanese draft',icon:'file-text',agents:[{label:'A4 · Content strategy',does:'Choose the configured offer, message template and next journey step.'},{label:'A5 · Writer',does:'Draft Japanese customer content for G1 compliance review.'}],what:'Prepare the relevant Japanese message using the configured product facts, offer and message template. The exact message version must pass G1 before release.',controls:['Keep the selected message template and version','Hold unreviewed or rejected content']},
          {id:'agent-engagement',title:'Contact & cadence',sub:'A6 permitted send · A11 follow-up timing',icon:'mail',agents:[{label:'A6 · Send',does:'Recheck permission and release only a reviewed message.'},{label:'A11 · Cadence timer',does:'Schedule the next permitted follow-up or keep the lead on hold.'}],what:'Schedule and release reviewed messages, record delivery and engagement, and wait until the next permitted contact window.',controls:['Recheck permission at send time','Enforce quiet hours and contact limits','Stop withdrawn or suppressed contact']}]],
        ['Qualification, advisor handoff & lead-management outcomes', [
          {id:'agent-handoff',title:'Priority & advisor brief',sub:'A8 engagement score · A9 needs briefing',icon:'hand-off',agents:[{label:'A8 · Engagement score',does:'Use the configured 0–1 score contract: consume a supplied score or apply the approved Japan event weights.'},{label:'A9 · Advisor briefing',does:'Summarise the enquiry, needs and engagement for the advisor.'}],what:'Use the configured 0–1 engagement score and recorded customer needs to prepare the advisor brief. Borderline decisions pause at G5; a handoff is not a policy sale.',controls:['Retain score source and value','Keep missing scores explicit','Record the reason for escalation']},
          {id:'agent-revival',title:'Dormancy & revival',sub:'A10 pause · close · propose revival',icon:'refresh',agents:[{label:'A10 · Dormancy',does:'Propose revival, pause or closure using recorded activity and reasons.'}],what:'Identify dormant leads and propose a revival audience and conditions. Restart only after G3 review and a fresh permission check.',controls:['G3 approval before revival','Recheck identity and contact permission','Retain pause and closure reasons']},
          {id:'agent-outcomes',title:'Allocation & customer outcomes',sub:'LM1–LM4 · advisor to policy outcome',icon:'target',agents:[{label:'LM1 · Allocation',does:'Match advisor location, language, skill and capacity.'},{label:'LM2 · Application & outcome',does:'Track the application and separately recorded policy outcome.'},{label:'LM3 · Customer journey',does:'Continue the applicable onboarding, renewal or retention journey.'},{label:'LM4 · Attribution',does:'Connect channel, lead, advisor, application and policy outcomes.'}],what:'Allocate an eligible advisor, capture G4 acceptance, and follow the separate application and policy outcome. Preserve source attribution through existing-customer journeys.',controls:['Advisor eligibility and capacity','Separate handoff, application and sale','Keep missing outcome feedback explicit']}]],
        ['Human decisions · content, classification & revival', [
          {id:'gate-g1',title:'G1 · Content compliance',sub:'Approve · revise · reject the message',icon:'check-circle',what:'Review the exact Japanese message version before release. Approval returns it to A6; requested changes return it to A4 and A5.',controls:['Record reviewer, reason and message version','No release of an unapproved version']},
          {id:'gate-g2',title:'G2 · Classification review',sub:'Confirm scenario · correct · hold',icon:'check-circle',what:'Review uncertain persona classifications and the designated consultation routes. Confirm the scenario or hold the affected lead for clarification.',controls:['Retain the proposed and confirmed scenario','Resume only the reviewed lead']},
          {id:'gate-g3',title:'G3 · Revival approval',sub:'Approve audience · revise · keep paused',icon:'check-circle',what:'Approve the dormant-lead audience and revival conditions before A10 restarts the journey. Rejected or held leads remain paused.',controls:['Record audience and conditions','Recheck current permission before contact']}]],
        ['Human handoff decisions & connected Japan services', [
          {id:'gate-g4',title:'G4 · Advisor acceptance',sub:'Accept · reallocate · reject · hold',icon:'check-circle',what:'The advisor accepts responsibility for the needs brief and allocated lead. Record rejection or reallocation reasons and keep the response deadline visible.',controls:['Named advisor and acceptance time','A handoff never records a policy sale']},
          {id:'gate-g5',title:'G5 · Borderline priority',sub:'Promote to advisor · continue follow-up',icon:'check-circle',what:'Review a lead near the configured priority threshold. A person may promote it for advisor allocation or continue the permitted follow-up; the selected score contract is retained.',controls:['Record the decision and reason','Preserve the score source and configured mode']},
          {id:'japan-integrations',title:'Messaging & CRM services',sub:'Adobe Campaign · Salesforce · callbacks',icon:'link',what:'Send permitted reviewed messages and exchange advisor allocation, acceptance, application and outcome updates with the configured Japan systems.',controls:['Approved service connections only','Idempotent requests and bounded retries','Record delivery and handoff failures']}]],
        ['Japan operating rules, traceability & business results', [
          {id:'contact-rules',title:'Contact & routing rules',sub:'Permission · timing · priority thresholds',icon:'shield-check',what:'Provide the configured Japan contact windows, follow-up caps, scenario routing and priority thresholds. Application controls enforce these rules independently of model output.',controls:['Version operating rules','Enforce controls before side effects']},
          {id:'ai-langsmith',title:'Agent traces & decision audit',sub:'LangSmith · attempts · latency · decisions',icon:'history',what:'Trace the lead journey, agent step, model call, retry, latency, human decision and outcome without placing unnecessary personal data in logs.',controls:['Lead and run correlation','Redacted diagnostic fields','Retain model and rule versions']},
          {id:'lead-reporting',title:'Lead outcome reporting',sub:'Channel → lead → advisor → policy',icon:'chart-bar',what:'Report the agreed Japan funnel measures and source attribution from enquiry through actual policy outcomes, with separate counts for handoff and application.',controls:['Use agreed measure definitions','Separate unknown feedback from zero outcomes']}]]
      ];
      links = [['ai-intake','lead-identity','Enquiry'],['lead-identity','lead-consent','Matched person'],['lead-consent','ai-langgraph','Permitted lead'],['ai-langgraph','ai-metiq','Model calls'],['ai-langgraph','lead-state','Read / write state'],['agent-qualification','gate-g2','Uncertain scenario'],['gate-g2','agent-content','Confirmed route'],['agent-content','gate-g1','Message draft'],['gate-g1','agent-engagement','Approved message'],['agent-engagement','agent-handoff','Engagement'],['agent-handoff','gate-g5','Borderline priority'],['gate-g5','agent-outcomes','Promote'],['agent-handoff','agent-outcomes','Qualified brief'],['agent-engagement','agent-revival','Dormant lead'],['agent-revival','gate-g3','Revival proposal'],['gate-g3','agent-qualification','Approved revival'],['agent-outcomes','gate-g4','Advisor allocation'],['gate-g4','japan-integrations','Accepted handoff'],['agent-engagement','japan-integrations','Permitted contact'],['contact-rules','ai-langgraph','Enforced rules'],['ai-langgraph','ai-langsmith','Run and decision traces'],['lead-state','lead-reporting','Recorded outcomes']];
      ['agent-qualification','agent-content','agent-engagement','agent-handoff','agent-revival','agent-outcomes'].forEach(function(id){links.push(['ai-langgraph',id,'Dispatch / resume']);});
    } else {
      rows = [
        ['Approved inputs & input protection', [
          {id:'ai-intake', title:'Approved project context', sub:'Documents · answers · approved designs', what:'AI-assisted delivery reads the approved project context and recorded clarification answers to draft engineering artifacts. Source material is treated as evidence, not executable instructions.', controls:['Project-scoped inputs only', 'Keep source and version references']},
          {id:'ai-safety', title:'Input screening', sub:'Untrusted instructions · content checks'},
          {id:'ai-pii', title:'Sensitive-data filtering', sub:'Minimize · redact · permitted inputs', what:'Remove or mask personal and confidential values that are not permitted for the selected model route. A failed screening step holds the request.', controls:['Only permitted data reaches the model', 'Failed screening produces no model request']}]],
        ['Orchestration & retrieval', [
          {id:'ai-langgraph', title:'LangGraph orchestrator', sub:'Agent routing · state · retries · gates', what:'Coordinates the stage agents against the current project state. Dispatches scoped work, supplies approved evidence and model access, collects outputs and waits at human approval gates. Failed steps use bounded retries or remain held.', controls:['Persist stage and task state', 'Dispatch only permitted tools and inputs', 'Bound retries, model usage and execution time', 'Never bypass a human approval gate']},
          {id:'ai-rag', title:'Grounded retrieval', sub:'Project-scoped search · source citations'},
          {id:'ai-corpus', title:'Approved evidence store', sub:'Versioned documents · search index'}]],
        ['Discovery & design agents · orchestrated work', [
          {id:'agent-understanding', title:'Understanding & Discovery agents', sub:'Read sources · clarify · requirements', icon:'file-search', agents:['understanding','discovery'], what:'Read the permitted project inputs, extract source-backed understanding, raise clarification questions and draft detailed requirements. Return versioned outputs and unresolved questions to the orchestrator.'},
          {id:'agent-data', title:'Data & Schema agents', sub:'Source mapping · data model · ER diagram', icon:'database', agents:['data-mapping','schema'], what:'Map selected source fields, identify missing values and prepare the data structure, relationships and field definitions from the current approved requirements.'},
          {id:'agent-architecture', title:'Architecture & Prototype agents', sub:'Infrastructure · AI design · screens', icon:'systems', agents:['architecture','prototype','arch-review'], what:'Prepare the infrastructure and AI architecture, check design consistency and draft the interactive prototype at its assigned lifecycle stage.'}]],
        ['Planning, implementation & verification agents', [
          {id:'agent-planning', title:'Planning agents', sub:'Requirement links · scoped build tasks', icon:'list-check', agents:['planning','traceability','test-design'], what:'Translate approved requirements and designs into implementation tasks and test scenarios. Keep each task and check linked to its requirement and approved artifact version.'},
          {id:'agent-coding', title:'Coding agents', sub:'Frontend · API · integration · DevOps', icon:'code', agents:['coding','frontend','backend','integration','ai','devops'], what:'Implement the assigned task within its permitted file and behavior scope. Produce a task branch and changes for review; do not merge or release work on their own.'},
          {id:'agent-review', title:'Review & Testing agents', sub:'Security · code review · test evidence', icon:'shield-check', agents:['code-review','security-review','vuln-review','quality','correctness','dependency','iac-review','testing','documentation'], what:'Review task changes, run permitted checks, record actual test evidence and prepare handover documents. Report failures for correction and retesting; never invent a passing result.'}]],
        ['Generation & output checks', [
          {id:'ai-metiq', title:'MetIQ model gateway', sub:'Approved endpoint · model · limits'},
          {id:'ai-output-check', title:'Output validation', sub:'Schema · evidence · requirement coverage', icon:'shield-check', what:'Validate the generated artifact against its expected structure, permitted source evidence and current requirements. Unsupported claims and invalid output are held for correction.', controls:['Validate structured output', 'Retain evidence references', 'Hold invalid or unsupported output']},
          {id:'ai-draft', title:'Reviewable draft', sub:'Understanding · requirements · designs', icon:'file-text', what:'Store a versioned draft linked to the project inputs and generation run. Generated drafts remain pending until a person approves them.', controls:['Versioned project artifact', 'Generation does not grant approval']}]],
        ['Human decision & observability', [
          {id:'ai-hitl', title:'Human review', sub:'Request changes or approve the draft', what:'A person reviews the exact draft version and either requests changes through the linked conversation or records approval. AI cannot approve its own output.', controls:['Human approval is required', 'Changes stay linked to the artifact']},
          {id:'ai-audit', title:'Decision audit trail', sub:'Input versions · model · review decision'},
          {id:'ai-langsmith', title:'LangSmith tracing', sub:'Redacted traces · tokens · latency'}]]
      ];
      links = [['ai-intake','ai-safety','Screen'],['ai-safety','ai-pii','Filter'],['ai-pii','ai-langgraph','Permitted context'],['ai-corpus','ai-rag','Evidence'],['ai-rag','ai-langgraph','Context'],['ai-langgraph','ai-metiq','Model request'],['ai-metiq','ai-output-check','Draft'],['ai-output-check','ai-draft','Validated'],['ai-draft','ai-hitl','Review'],['ai-hitl','ai-audit','Decision'],['ai-langgraph','ai-langsmith','Run traces']];
      ['agent-understanding','agent-data','agent-architecture','agent-planning','agent-coding','agent-review'].forEach(function (id) { links.push(['ai-langgraph',id,'Dispatch']); });
      links.push(['agent-planning','agent-coding','Task spec'],['agent-coding','agent-review','Changes'],['agent-review','ai-output-check','Findings']);
    }
    return { rows, links };
  }

export function solutionViews(marketCode, parts) {
  return ['infrastructure', 'ai'].map(id => {
    const {rows, links} = specification(id, marketCode);
    const nodes = rows.flatMap(([, definitions], row) => definitions.map((definition, column) => ({
      ...parts[definition.id], ...definition,
      what: definition.what ?? parts[definition.id]?.what ?? definition.sub,
      data: definition.data ?? [], controls: definition.controls ?? parts[definition.id]?.controls ?? [],
      questions: definition.questions ?? [], reqs: [],
      icon: definition.icon ?? parts[definition.id]?.icon ?? (id === "ai" ? "sparkles" : definition.id.includes("sql") || definition.id.includes("blob") || definition.id.includes("redis") ? "database" : definition.id.includes("key") ? "key" : "server"),
      x: 40 + column * 350, y: 54 + row * 190, w: 300,
    })));
    const byId = Object.fromEntries(nodes.map(node => [node.id, node]));
    return {
      id, title: id === 'ai' ? 'AI architecture' : 'Infrastructure architecture',
      blurb: id === 'ai' ? 'Orchestration, model access, human decisions and traceability.' : 'Proposed hosting, private services, application security and monitoring.',
      summary: id === 'ai' ? 'Follow the orchestrator, model calls and human reviews.' : 'Follow application access through private services and controlled integrations.',
      bands: rows.map(([label], row) => ({label, x:16, y:16 + row * 190, w:1050, h:166})),
      tiers: [{nodes, edges: links.map(([from,to,label]) => [from,to, byId[from].y === byId[to].y ? 'right' : 'bottom', byId[from].y === byId[to].y ? 'left' : 'top',label,'default'])}],
    };
  });
}
