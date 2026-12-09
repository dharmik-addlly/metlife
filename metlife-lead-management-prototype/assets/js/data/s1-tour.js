/* S1 sample inputs and workflow actions. Checkpoints stay isolated from workspace records. */
(function () {
  'use strict';
  var A = window.AIAE;
  var leadId = 'DEMO-S1-001';
  var firstDay = '2026-12-01';
  var secondDay = '2026-12-02';
  var reviewer = { name:'Aiko Tanaka', role:'Reviewer', email:'advisor@example.test' };
  var entries = {};

  function record(workspace, agent, text, time, actor) {
    var item = { lead:leadId, agent:agent, text:text, at:time };
    if (actor) item.actor = actor;
    workspace.events.unshift(item);
    workspace.leads[0].history.unshift(item);
  }
  function supplyScore(lead, workspace, value, version, at) {
    lead.score = value;
    lead.scoreSource = 'Mock supplied score · ' + version;
    lead.scoreDate = at;
    record(workspace, 'A8', 'The upstream test fixture supplied ' + value.toFixed(2) + ' in ' + version + '.', at);
  }
  var intake = 'Enquiry and qualification';
  var review = 'Draft and content review';
  var delivery = 'Delivery and engagement';
  var cadence = 'Cadence and score boundaries';
  var handoff = 'Advisor handoff';
  var thirdDay = '2026-12-03';

  var enquiry = {
    type:'quote', name:'Maya Sato', email:'maya.sato@example.test', phone:'090-0000-0028',
    location:'Tokyo', product:'Life', source:'Quote form', referral:'AG-JP-002',
    age:28, ans3:'C', ans4:'No', needs:'Compare affordable life insurance options after starting her first full-time job.'
  };

  var cases = [
    { id:'origin', chapter:intake, screen:'capture', title:'Start at the Japan quote form',
      narration:'Maya is exploring life insurance. Submit her sample quote enquiry to create the lead and see where the system holds it.',
      evidence:[['Origin','Japan website · Quote form'],['Customer input','Age 28 · Exploring · No life event'],['Email permission','Pending evidence']] },
    { id:'capture', chapter:intake, screen:'lead', title:'Follow the new quote lead',
      narration:'A0 creates Maya’s lead and retains the quote source and introducing agent. The survey proposes S1. Email permission is still missing, so nurturing cannot begin.',
      evidence:[['Entry inputs','Age 28 · ANS3 C · ANS4 No'],['Source and owner','Quote form · AG-JP-002'],['Age boundary','34 stays S1 · 35 routes to S3 with the same answers']] },
    { id:'identity', chapter:intake, screen:'identity', title:'Hold an uncertain identity match', branch:true,
      narration:'This alternate intake has a possible duplicate. The lead waits for an identity decision before consent-based contact can proceed.',
      evidence:[['Trigger','A second sample record uses the same email'],['Expected action','Review identity before contact'],['Outcome','Identity review']] },
    { id:'consent-hold', chapter:intake, screen:'consent', title:'Block contact while consent is unknown',
      narration:'C1 checks the enquiry and pauses contact because there is no evidenced email permission. Record permission before the score feed can move the lead forward.',
      evidence:[['Permission','Unknown'],['Expected action','Wait for permission evidence'],['Outgoing messages','0']] },
    { id:'score-missing', chapter:intake, screen:'lead', title:'Record consent and wait for the supplied score',
      narration:'Marketing email consent is recorded with evidence. The workflow still waits because the upstream score is missing. A missing score has no numeric value.',
      evidence:[['Permission evidence','QUOTE-CONSENT-S1-01'],['Supplied score','Missing'],['Expected state','Awaiting score']] },
    { id:'persona', chapter:intake, screen:'reviews', title:'Supply a mock score and review the S1 persona',
      narration:'A8 receives 0.45 from the upstream feed. A2 proposes S1 at 55% confidence and pauses at G2 for the assigned reviewer.',
      evidence:[['Mock supplied score','0.45 · S1-SCORE-v1'],['Persona confidence','55% · G2 review'],['Assigned reviewer','Aiko Tanaka']] },
    { id:'draft', chapter:review, screen:'reviews', title:'Review the first English email draft',
      narration:'G2 confirms S1 and the first email is drafted. Check the proposed content and disclosure at G1 before the message can be scheduled.',
      evidence:[['Persona decision','S1 confirmed at G2'],['Message','Email 1 · revision 1'],['Release','G1 approval pending']] },
    { id:'changes', chapter:review, screen:'reviews', title:'Request changes without releasing the email',
      narration:'Aiko asks for plainer language and a clearer next step. Email 1 remains a draft, and the request is retained in the activity history.',
      evidence:[['Decision','Request changes'],['Review note','Explain options plainly and use a clear consultation invitation'],['Release','Blocked until G1 approves the revision']] },
    { id:'rejected', chapter:review, screen:'reviews', title:'Reject an unsupported product claim', branch:true,
      narration:'In this alternative a draft includes an unsupported guarantee. G1 rejects it and records the reason. The original message number stays in review for redrafting.',
      evidence:[['G1 decision','Reject and redraft'],['Reason','Unsupported coverage guarantee'],['Release','Blocked']] },
    { id:'revision', chapter:review, screen:'reviews', title:'Return the revised email to G1',
      narration:'The rewritten message is still email 1. Compare the revised wording, confirm the disclaimer, and see the same message awaiting a fresh decision.',
      evidence:[['Message','Email 1 · revision 2'],['Review state','Pending reapproval'],['Sent count','0 of 3']],
      apply:function (lead, workspace) {
        lead.messages[0].text = 'Hello Maya, we can help you compare protection options within your budget. Would you like a short consultation to discuss your needs?';
        record(workspace,'A5','Revised email 1 resubmitted to G1.',firstDay+'T09:30:00+09:00');
      }},
    { id:'approval', chapter:review, screen:'lead', title:'Approve the revision and queue email 1',
      narration:'Aiko approves revision 2. A11 schedules the reviewed email at the simulated time. The delivery checks run again at release.',
      evidence:[['G1 decision','Revision 2 approved by Aiko Tanaka'],['Next release check','Quiet-hours boundary at 21:00 JST'],['Sent count','0 of 3']] },
    { id:'withdrawal', chapter:delivery, screen:'consent', title:'Stop the queued email after withdrawal', branch:true,
      narration:'This alternative shows permission withdrawn after approval. The pending email stops. The walkthrough then returns to the branch with consent still in force.',
      evidence:[['Trigger','Marketing consent withdrawn'],['Queued email','Stopped'],['Next action','Wait for current permission and review']] },
    { id:'quiet', chapter:delivery, screen:'lead', title:'Hold delivery at the quiet-hours boundary',
      narration:'The clock reaches 21:00 JST, when quiet hours begin. Email 1 stays held through 07:59 and can be retried at 08:00 after permission is checked.',
      evidence:[['Quiet hours start','21:00 JST · hold'],['Last held minute','07:59 JST'],['Earliest eligible retry','08:00 JST']] },
    { id:'failure', chapter:delivery, screen:'lead', title:'Show a failed delivery without counting a send',
      narration:'At 08:00 the timing check clears. The simulated delivery fails. The approved email is available for retry and the sent count stays at zero.',
      evidence:[['Simulated clock','08:00 JST · eligible to retry'],['Delivery result','Failed'],['Sent count','0 of 3']] },
    { id:'send', chapter:delivery, screen:'lead', title:'Retry successfully and record email 1',
      narration:'The retry rechecks permission, approval and timing, then records one simulated send. The supplied 0.45 score keeps Maya on the follow-up path.',
      evidence:[['Delivery result','Sent on retry'],['Supplied score','0.45 · below 0.80'],['Sent count','1 of 3']] },
    { id:'open', chapter:delivery, screen:'lead', title:'Simulate an email open',
      narration:'The open is recorded as an engagement event. The supplied score remains 0.45.',
      evidence:[['Event','Email opened'],['Recorded at','2 Dec, 08:20 JST'],['Supplied score','0.45 unchanged']] },
    { id:'click', chapter:delivery, screen:'lead', title:'Simulate a click and retain the supplied score',
      narration:'The click appears alongside the open in the activity history. Maya continues in S1 at the same supplied score.',
      evidence:[['Event','Email clicked'],['Recorded at','2 Dec, 08:25 JST'],['Supplied score','0.45 unchanged']] },
    { id:'bounce', chapter:delivery, screen:'lead', title:'Suppress contact after a hard bounce', branch:true,
      narration:'This alternate delivery outcome records a hard bounce. Further email is held until the contact details are resolved. The prior simulated send stays in history.',
      evidence:[['Event','Hard bounce'],['Contact permission','Delivery suppressed'],['Next email','Blocked']] },
    { id:'cadence-wait', chapter:cadence, screen:'lead', title:'Check the cadence before the follow-up is due',
      narration:'The replay’s next contact is due at 08:05 JST the following day. The 08:04 boundary keeps email 2 from entering the review queue early.',
      evidence:[['Demo interval','24 hours after email 1'],['Before due','3 Dec, 08:04 JST'],['Expected state','Contacted · email 2 pending cadence']],
      apply:function (lead, workspace) {
        workspace.rules.now = '08:04';
        record(workspace,'A11','Cadence boundary check: one minute before due. No follow-up drafted.', '2026-12-03T08:04:00+09:00');
      }},
    { id:'cadence-due', chapter:cadence, screen:'reviews', title:'Draft email 2 when the cadence is due',
      narration:'At the due time, cadence creates a separate follow-up draft. Email 2 goes through G1 with its own wording and approval.',
      evidence:[['Due time','3 Dec, 08:05 JST'],['Message','Email 2 · draft'],['Release','G1 approval pending']] },
    { id:'email2-approved', chapter:cadence, screen:'lead', title:'Approve email 2 at G1',
      narration:'Aiko verifies the follow-up copy, product facts and disclosure. A11 schedules email 2. It still has to clear the release checks.',
      evidence:[['G1 decision','Email 2 approved'],['Agent','A11 cadence and scheduling'],['Sent count','1 of 3']] },
    { id:'email2-sent', chapter:cadence, screen:'lead', title:'Release the second reviewed email',
      narration:'A6 rechecks consent, the time window and the contact cap, then simulates the second send. The previous supplied score still applies.',
      evidence:[['Delivery result','Email 2 sent'],['Sent count','2 of 3'],['Score','0.45 until the upstream feed updates it']] },
    { id:'below', chapter:cadence, screen:'lead', title:'Receive a score just below the handoff threshold',
      narration:'The mock feed supplies 0.79 after two reviewed contacts. A8 compares it with 0.80 and keeps Maya in nurturing.',
      evidence:[['G1 decision','Email 2 approved and sent'],['Score boundary','0.79 < 0.80'],['Expected state','Contacted · 2 of 3 sent']] },
    { id:'cap', chapter:cadence, screen:'lead', title:'Stop nurturing at the contact cap', branch:true,
      narration:'In this alternative Maya remains below threshold after a third reviewed send. Reaching the configured cap routes her to dormancy. A fourth email is blocked.',
      evidence:[['Supplied score','0.79 · below threshold'],['Contact cap','3 of 3 sent'],['Expected state','Dormant']] },
    { id:'threshold', chapter:handoff, screen:'handoff', title:'Send the exact-threshold score to G4 review',
      narration:'Back on the main path, the mock upstream feed supplies 0.80. Equality qualifies for G4 review. An above-threshold score would reach the same gate.',
      evidence:[['Below threshold','0.79 → follow-up'],['At threshold','0.80 → G4 review'],['Above threshold','0.81 → G4 review']] },
    { id:'above', chapter:handoff, screen:'lead', title:'Check the above-threshold score', branch:true,
      narration:'In this alternative the feed supplies 0.81. It reaches the same G4 decision as 0.80. The main path then continues with the exact-threshold score.',
      evidence:[['Alternate supplied score','0.81 > 0.80'],['Expected state','Handoff review'],['Assigned advisor','Pending G4']] },
    { id:'allocation-hold', chapter:handoff, screen:'handoff', title:'Hold G4 while advisor details are checked',
      narration:'The reviewer records a hold and checks the structured brief, location, language, product skills and capacity. The lead stays unassigned during the hold.',
      evidence:[['G4 decision','Hold for eligibility confirmation'],['Required match','Tokyo · English · Life'],['Assigned advisor','Pending']] },
    { id:'handoff-declined', chapter:handoff, screen:'lead', title:'Record a declined handoff without assigning an advisor', branch:true,
      narration:'In this alternative G4 declines the handoff because no suitable advisor is available. The lead is recorded as dormant with a reason and no assignment.',
      evidence:[['G4 decision','Declined'],['Reason','No eligible advisor with capacity'],['Expected state','Dormant']] },
    { id:'assigned', chapter:handoff, screen:'handoff', title:'Accept the G4 handoff and assign an advisor',
      narration:'Aiko accepts the brief and takes ownership of the advisor response. The sharing owner stays Japan Digital Sales and the 24-hour response clock starts.',
      evidence:[['G4 decision','Accepted · Aiko Tanaka'],['Response due','4 Dec, 08:30 JST'],['First contact','Awaiting advisor action']] },
    { id:'accepted', chapter:handoff, screen:'handoff', title:'Record first contact and complete the handoff',
      narration:'Aiko accepts the reviewed G4 handoff. The advisor workspace shows assignment, due time and first contact. Maya’s 0.80 supplied score is retained.',
      evidence:[['G4 outcome','Accepted · Aiko Tanaka'],['Response deadline','4 Dec, 08:30 JST'],['First contact','3 Dec, 09:00 JST']] },
  ];

  function run(command, time, extra = {}) {
    return function (lead, workspace, simulate) {
      if (extra.clock) Object.assign(workspace.rules, extra.clock);
      simulate(workspace, { command:command, event:extra.event, at:time, leadId:leadId, actor:extra.actor });
    };
  }
  function submit(form, time, values, actor) {
    return function (lead, workspace, simulate) {
      var data = typeof values === 'function' ? values(lead) : values;
      simulate(workspace, { form:form, values:Object.assign({lead:lead&&lead.id},data),
        at:time, leadId:leadId, actor:actor });
    };
  }
  function reviewEmail(lead) {
    return { decision:'approve', facts:true, message:lead.messages.at(-1).text, note:'Product facts and disclosure checked.' };
  }
  function score(value, version, time, reason) {
    return function (lead, workspace, simulate) {
      supplyScore(lead, workspace, value, version, time);
      run('run',time)(lead,workspace,simulate);
      if (lead.stage === 'Handoff review') record(workspace,'A9',reason,time);
    };
  }

  // Each entry names the user or system control that produces the next checkpoint.
  var motion = {
    capture:['Create lead','Customer → A0 enquiry intake',submit('capture',firstDay+'T09:00:00+09:00',enquiry)],
    identity:['Test a duplicate submission','A0 intake → A1 identity review',function (lead,workspace,simulate) {
      var sample = A.util.clone(lead);
      Object.assign(sample,{id:'DEMO-S1-MATCH',name:'Maya Sato (possible match)'});
      workspace.leads = [sample];
      submit('capture',firstDay+'T09:01:00+09:00',Object.assign({},enquiry,entries.origin))(null,workspace,simulate);
      record(workspace,'A1','Possible duplicate held for human review.',firstDay+'T09:01:00+09:00');
    }],
    'consent-hold':['Run / resume','A1 identity → C1 consent check',run('run',firstDay+'T09:05:00+09:00')],
    'score-missing':['Save preference','C1 consent → A8 waits for score',submit('consent',firstDay+'T09:10:00+09:00',
      {permission:'granted',marketing:true,evidence:'QUOTE-CONSENT-S1-01'})],
    persona:['Supply score 0.45','Upstream feed → A8 → A2 persona → G2',function (lead,workspace,simulate) {
      var time = firstDay+'T09:15:00+09:00';
      supplyScore(lead,workspace,.45,'S1-SCORE-v1',time);
      run('run',time)(lead,workspace,simulate);
    }],
    draft:['Approve S1 at G2','Aiko Tanaka → A4 campaign brief → A5 draft → G1',
      submit('review',firstDay+'T09:20:00+09:00',{decision:'approve',scenario:'S1',note:'The survey supports Young Professional.'},reviewer)],
    changes:['Request changes','Aiko Tanaka → G1 content review',submit('review',firstDay+'T09:25:00+09:00',
      {decision:'changes',note:'Explain options plainly and use a clear consultation invitation.'},reviewer)],
    rejected:['Reject draft in alternate case','Aiko Tanaka → G1 content review',submit('review',firstDay+'T09:26:00+09:00',
      {decision:'reject',message:'Hello Maya, this policy guarantees acceptance.',note:'Remove the unsupported coverage guarantee.'},reviewer)],
    revision:['Generate and submit revision','A5 content generation → G1 review'],
    approval:['Approve revised email','Aiko Tanaka → G1 → A11 scheduling',submit('review',firstDay+'T09:35:00+09:00',reviewEmail,reviewer)],
    withdrawal:['Withdraw consent in alternate case','Customer → C1 consent',run('withdraw',firstDay+'T20:55:00+09:00')],
    quiet:['Release permitted contact at 21:00','A6 delivery check → A11 quiet-hours hold',run('send',firstDay+'T21:00:00+09:00',{clock:{now:'21:00'}})],
    failure:['Simulate delivery failure at 08:00','A11 time window → A6 delivery',run('send',secondDay+'T08:00:00+09:00',{clock:{now:'08:00',delivery:'failure'}})],
    send:['Retry permitted contact','A6 delivery → A8 uses supplied score',run('send',secondDay+'T08:05:00+09:00',{clock:{now:'08:05',delivery:'success'}})],
    open:['Demo mode → Email opened','Customer → A3 engagement',run('simulate-event',secondDay+'T08:20:00+09:00',{event:'email_opened'})],
    click:['Demo mode → Email clicked','Customer → A3 engagement',run('simulate-event',secondDay+'T08:25:00+09:00',{event:'email_clicked'})],
    bounce:['Demo mode → Delivery bounced','Delivery service → A3 engagement and suppression',run('simulate-event',secondDay+'T08:26:00+09:00',{event:'bounce'})],
    'cadence-wait':['Check cadence at 08:04','A11 cadence clock'],
    'cadence-due':['Simulate next cadence at 08:05','A11 cadence → A5 follow-up draft → G1',run('cadence',thirdDay+'T08:05:00+09:00',{clock:{now:'08:05'}})],
    'email2-approved':['Approve email 2','Aiko Tanaka → G1 → A11 scheduling',submit('review',thirdDay+'T08:08:00+09:00',reviewEmail,reviewer)],
    'email2-sent':['Release permitted contact','A6 delivery → A8 uses supplied score',run('send',thirdDay+'T08:10:00+09:00')],
    below:['Supply score 0.79','Upstream feed → A8 threshold check',score(.79,'S1-SCORE-v2',thirdDay+'T08:12:00+09:00')],
    cap:['Test contact cap in alternate case','A11 → G1 review → A6 → A10 dormancy',function (lead,workspace,simulate) {
      run('cadence','2026-12-04T08:10:00+09:00')(lead,workspace,simulate);
      submit('review','2026-12-04T08:12:00+09:00',reviewEmail,reviewer)(lead,workspace,simulate);
      run('send','2026-12-04T08:15:00+09:00')(lead,workspace,simulate);
      record(workspace,'A10','Contact cap reached. A fourth email is blocked.','2026-12-04T08:15:00+09:00');
    }],
    threshold:['Supply score 0.80','Upstream feed → A8 → A9 advisor brief → G4',
      score(.80,'S1-SCORE-v3',thirdDay+'T08:20:00+09:00','Brief ready. Waiting for G4 advisor acceptance.')],
    above:['Supply 0.81 in alternate case','Upstream feed → A8 → A9 → G4',
      score(.81,'S1-SCORE-ABOVE',thirdDay+'T08:21:00+09:00','Above threshold. Brief is ready for G4.')],
    'allocation-hold':['Hold / escalate','Aiko Tanaka → G4 allocation',submit('allocate',thirdDay+'T08:22:00+09:00',
      {decision:'hold',note:'Confirm Tokyo advisor capacity and skills.'},reviewer)],
    'handoff-declined':['Reject handoff in alternate case','Aiko Tanaka → G4 allocation',submit('allocate',thirdDay+'T08:24:00+09:00',
      {decision:'reject',note:'No eligible advisor had capacity.'},reviewer)],
    assigned:['Accept handoff & assign','Aiko Tanaka → G4 → LM1 advisor assignment',submit('allocate',thirdDay+'T08:30:00+09:00',
      {decision:'accept',advisor:'advisor-tokyo',note:'Tokyo · English · Life match confirmed.'},reviewer)],
    accepted:['Record first contact','Aiko Tanaka → Advisor workspace',run('first-contact',thirdDay+'T09:00:00+09:00',{actor:reviewer})]
  };
  var checkpoints = [], stakeholderCheckpoints = [];

  function workspaceAt(index, simulate, snapshots, practiceEntries) {
    if (snapshots[index]) return snapshots[index];
    var sample = window.AIAE_JAPAN_DATASET;
    var base = index ? workspaceAt(index-1,simulate,snapshots,practiceEntries).main : {
      signedIn:false, account:null, leads:[], campaigns:[], applications:[], journeys:[], events:[],
      rules:Object.assign({},sample.rules,{now:'09:00',threshold:.8,limit:3,sla:24}),
      ui:{q:'',filter:'All',lead:leadId,theme:'light',pages:{}}, metadata:sample.metadata, visited:[]
    };
    var example = cases[index], following = cases[index+1], alternate = following?.branch ? following : null;
    var next = alternate ? cases[index+2] : following;
    var workspace = A.util.clone(base);
    var start = workspace.events.length;
    var effect = motion[example.id]?.[2] || example.apply;
    if (effect) effect(workspace.leads[0],workspace,function(target,payload){
      // Alternate outcomes keep their own decisions; edits belong to the main action.
      if(payload.form && !example.branch) payload.values=Object.assign({},payload.values,practiceEntries[base.s1Replay?.id]);
      simulate(target,payload);
    });
    workspace.s1Replay = {
      id:example.id, branch:!!example.branch, evidence:example.evidence, chapter:example.chapter,
      title:example.title, narration:example.narration, position:index+1, total:cases.length,
      nextId:next?.id, alternateId:alternate?.id,
      alternateLabel:alternate && motion[alternate.id][0], nextAction:next && motion[next.id]?.[0],
      nextAgent:next && motion[next.id]?.[1], activity:workspace.events.slice(0,workspace.events.length-start)
    };
    return snapshots[index] = {view:workspace,main:example.branch?base:workspace};
  }
  // Spotlight the workspace evidence produced by the action that just ran.
  var screenTarget = {
    capture:'[name=source]', identity:'.jp-compare', consent:'.jp-dl',
    reviews:'.jp-draft-subject', lead:'.jp-status-copy', handoff:'.jp-dl'
  };
  var stepTarget = {
    changes:'.jp-review-note', rejected:'.jp-review-note', capture:'.jp-detail-heading', persona:'.jp-card-head',
    quiet:'[data-command=send]', failure:'[data-command=send]',
    send:'.jp-communication', open:'.jp-timeline li:first-child', click:'.jp-timeline li:first-child',
    'cadence-wait':'[data-command=cadence]', 'email2-sent':'.jp-communication',
    assigned:'[data-command=first-contact]', accepted:'[data-screen=applications][data-id]'
  };
  // Each checkpoint teaches where to go, what to enter, then what the action does.
  var practice = {
    origin:{form:'capture', route:'leads', label:'Leads', screen:'dashboard', groups:[
      ['Contact details', ['name','email','phone','location','language'], 'Enter Maya Sato, maya.sato@example.test and 090-0000-0028. Choose Tokyo and English.'],
      ['Source and needs', ['product','source','referral','needs'], 'Describe Maya’s need to compare affordable life insurance. Choose Life and Quote form. Enter AG-JP-002 as the introducing agent.'],
      ['Qualification answers', ['age','ans3','ans4'], 'Enter age 28, choose Exploring and select No for a recent life event. These answers propose the S1 journey.'],
      ['Permission at intake', ['consent'], 'Leave email consent unchecked: this enquiry has no permission evidence yet. The next stages show how contact is held.']
    ]},
    'consent-hold':{form:'consent', route:'leads', label:'Leads', groups:[
      ['Permission and evidence', ['permission','evidence','marketing','servicing'], 'Select Granted, enter QUOTE-CONSENT-S1-01 and check Enquiry and marketing. Leave Policy servicing unchecked. Permission must match its purpose.']
    ]},
    persona:{form:'review',route:'reviews',label:'Reviews',groups:[
      ['Persona decision', ['scenario','decision','note'], 'Confirm S1, select Approve and explain why the survey supports this persona. This records the assigned reviewer’s G2 decision.']
    ]},
    draft:{form:'review',groups:[
      ['Request a revision', ['message','decision','note'], 'Read the draft, select Request changes and enter: Explain options plainly and use a clear consultation invitation. The email stays unreleased.']
    ]},
    revision:{form:'review',groups:[
      ['Approve the revised content', ['message','facts','decision','note'], 'Read the revised email and disclosure. Confirm product facts, select Approve and enter your review note.']
    ]},
    'cadence-due':{form:'review',route:'reviews',label:'Reviews',groups:[
      ['Review the second email', ['message','facts','decision','note'], 'Review email 2 separately. Confirm product facts, choose Approve and record a note before scheduling it.']
    ]},
    threshold:{form:'allocate',route:'handoff',label:'Advisor workspace',groups:[
      ['Check advisor eligibility', ['advisor','decision','note'], 'Inspect the eligible advisor, choose Hold / escalate and note that Tokyo capacity and skills must be confirmed. A hold does not assign ownership.']
    ]},
    'allocation-hold':{form:'allocate',groups:[
      ['Accept responsibility', ['advisor','decision','note'], 'Select Aiko Tanaka, choose Accept handoff and record that Tokyo, English and Life eligibility are confirmed.']
    ]}
  };
  function stages(example) {
    var p = practice[example.id], stages = [];
    if (p?.route) {
      stages.push({kind:'navigate',screen:p.screen||'lead',selector:p.route==='handoff'?'main [data-screen="handoff"]':'.jp-sidebar [data-screen="'+p.route+'"]',
        title:'Open '+p.label,text:'Select '+p.label+' to continue the journey.',targetScreen:p.route});
      if (example.id==='origin') stages.push({kind:'navigate',screen:'leads',selector:'.jp-page-head [data-screen=capture]',
        title:'Start a new enquiry',text:'Select New enquiry above the lead register to open the capture form.',targetScreen:'capture'});
      if (example.id==='consent-hold') {
        stages.push({kind:'navigate',screen:'leads',selector:'.jp-lead-card',title:'Open Maya’s lead record',text:'Select Maya Sato in the lead register. The record keeps her source, qualification and permission together.',targetScreen:'lead'});
        stages.push({kind:'navigate',screen:'lead',selector:'[data-screen=consent]',title:'Open consent and preferences',text:'Select the consent control on Maya’s record to record permission and its evidence.',targetScreen:'consent'});
      }
    }
    stages.push({kind:'inspect',title:example.title,text:example.narration,selector:stepTarget[example.id]||screenTarget[example.screen]});
    if (p) {
      p.groups.forEach(function(group){stages.push({kind:'fill',title:group[0],text:group[2],fields:group[1],form:p.form});});
      stages.push({kind:'action',title:'Save the '+(p.form==='capture'?'enquiry':p.form==='consent'?'preference':'decision'),
        text:'Check your entries, then select the highlighted action to record them and inspect the result. Next performs the same demo action.',form:p.form,selector:'[data-s1-form] .jp-form-foot button'});
    }
    return stages.map(function(stage,index){return Object.assign(stage,{position:index+1,total:stages.length,last:index===stages.length-1});});
  }
  A.japanS1Tour = {
    enquiry:enquiry,
    entries:entries,
    remember:function(id,values){entries[id]=Object.assign(entries[id]||{},values);},
    resumeFrom:function (id) {
      if(id==='origin') Object.keys(entries).forEach(function(key){delete entries[key];});
      var index = cases.findIndex(function (example) { return example.id===id; });
      if (index!==-1) checkpoints.length=Math.min(checkpoints.length,index);
    },
    steps:cases.flatMap(function (example) {
      return stages(example).map(function(stage,index){return {
        id:'JP-S1-'+example.id+(index?'-stage-'+(index+1):''), chapter:example.chapter, page:'prototype', track:['s1'],
        params:{sys:'jp-newsletter',view:'app',at:'design.done',experience:'japan',
          jpScreen:stage.screen||example.screen,id:example.id==='origin'?null:leadId,v:'2',s1Step:example.id},
        practice:stage, branch:!!example.branch,title:stage.title,narration:stage.text,highlight:'s1-'+example.id+'-'+index, selector:stage.selector
      };});
    }),
    workspace:function (id, simulate, stakeholder) {
      var index = cases.findIndex(function (example) { return example.id===id; });
      return index===-1?null:workspaceAt(index,simulate,stakeholder?stakeholderCheckpoints:checkpoints,stakeholder?{}:entries).view;
    }
  };
})();
