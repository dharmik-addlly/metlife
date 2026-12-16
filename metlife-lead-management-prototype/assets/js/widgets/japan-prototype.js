/* Lead Management product sandbox. Japan S1–S7 journeys use a distinct workspace design.
 * All actions use isolated sample records, never the project decisions or a production API. */
(function(){
  'use strict';
  var A=window.AIAE,h=A.util.html,cache={},schema=3,fieldSerial=0;
  var screens=[['login','Sign in','lock'],['profile','Profile','users'],['dashboard','Dashboard','grid'],['capture','Capture enquiry','user-plus'],['leads','Leads','users'],['identity','Identity review','copy'],['consent','Consent & preferences','shield-check'],['campaigns','Campaigns','workflow'],['reviews','Human reviews','clipboard-check'],['agents','Agents & human gates','bot'],['handoff','Advisor allocation','hand-off'],['applications','Applications & outcomes','file-text'],['revival','Follow-up & revival','refresh-cw'],['customers','Customer servicing','heart'],['email-library','Email templates','mail'],['analytics','Analytics','chart-bar'],['activity','Activity','history'],['settings','Settings','settings']];
  var scenarios=[['S1','Young professional','Exploring cover, under 35, with no recent life change.'],['S2','Life event','A recent life change prompted the enquiry.'],['S3','Senior','Exploring cover, age 35 or over, with no recent life change.'],['S4','Dormant revival','A previous enquiry is ready for a follow-up review.'],['S5','Active buyer','Comparing products or ready to discuss a purchase.'],['S6','Face-to-face consultation','The customer asked to meet an advisor.'],['S7','Web-to-call / seminar','The customer requested a callback online or after a seminar.']];
  var agents=[['A0','Intake','Retain enquiry, channel and introducing agent.'],['A1','Identity','Match a person; hold uncertain duplicates for review.'],['C1','Consent','Verify purpose, channel, evidence and withdrawal.'],['A2','Persona','Apply the Japan S1–S7 rules; ask for human review at G2.'],['A3','Intent','Interpret enquiry and engagement with grounded evidence.'],['A4','Content strategy','Select the agreed offer, product facts and journey.'],['A5','Writer','Draft the email in the selected language and await G1 review.'],['A6','Send','Recheck permission, quiet hours and contact limits.'],['A8','Engagement score','Update the persona score after each engagement and route borderline scores to G5.'],['A9','Advisor briefing','Build the needs brief and await acceptance at G4.'],['A10','Dormancy','Choose revival, pause or closure using the recorded reason.'],['A11','Cadence timer','Hold until the next permitted contact time.'],['LM1','Allocation','Match location, language, skill and available capacity.'],['LM2','Application & outcome','Track checks, underwriting and a separate recorded sale.'],['LM3','Customer journey','Route onboarding, renewal, retention and additional needs.'],['LM4','Attribution','Reconcile lead sources, advisor handoffs, applications and recorded sales.']];
  var gateTours={G1:'jp-gate-G1',G2:'jp-gate-G2',G3:'jp-gate-G3',G4:'jp-gate-G4',G5:'jp-gate-G5'};
  var gates=[
    {id:'G1',title:'Content compliance',agent:'A4 → A5',when:'Before every outgoing email.',choices:'Approve, edit, request changes or reject with feedback.',yes:'A6 Send → current consent, quiet hours and contact-limit checks.',no:'A4 / A5 → revise the same email and return to G1.'},
    {id:'G2',title:'Persona / scenario review',agent:'A2 Persona',when:'Low-confidence classification; always for S6 and S7 consultation routes.',choices:'Confirm the proposed persona or select another S1–S7 scenario; hold if unclear.',yes:'S6 / S7 → A3 intent from enquiry notes. Other scenarios → A4 content strategy.',no:'Pause the affected lead until the classification is resolved.'},
    {id:'G3',title:'Revival campaign approval',agent:'A10 Dormancy',when:'Before an S4 dormant-revival journey restarts.',choices:'Approve the revival audience and conditions, request changes, or hold.',yes:'A1 identity → A2 persona → the permitted nurturing loop.',no:'Remain dormant or paused; no revival email is released.'},
    {id:'G5',title:'Borderline score review',agent:'A8 Engagement score',when:'After contact, the score is within 0.10 below the scenario threshold.',choices:'Promote to handoff or continue nurturing with a reason.',yes:'A9 prepares the advisor brief for G4.',no:'Resume cadence or enter dormancy at the contact limit.'},
    {id:'G4',title:'Advisor handoff acceptance',agent:'A9 Briefing + LM1 Allocation',when:'After the advisor briefing, before the advisor accepts responsibility.',choices:'Accept with an eligible advisor, reject with a reason, or hold / escalate.',yes:'Assigned advisor + response deadline → first contact → a separate application.',no:'Record the reason → follow-up, pause, reallocation or close. No sale is recorded.'}
  ];
  var scope=[
    ['01','Traffic & acquisition campaigns','Choose audience, objective, product, expected response and approved claims. Preview eligible and excluded leads before review.','campaigns','A4 / A5 · campaign review'],
    ['02','Enquiry capture','Quote and consultation forms change their questions, validate required answers, and retain enquiry context.','capture','A0 · intake'],
    ['03','Channel & introducing-agent attribution','Keep the original channel, enquiry and introducing agent through nurturing, assignment and outcome reporting.','leads','A0 / LM4'],
    ['04','Identity & duplicates','Review uncertain matches, merge confirmed duplicates without losing history, and record the customer relationship.','identity','A1 · human identity review'],
    ['05','Consent & contact preferences','Retain purpose, channel, evidence and time. Unknown consent holds contact; withdrawal stops queued messages.','consent','C1 / A6'],
    ['06','Qualification & engagement score','Record the scenario baseline, engagement signal and score change. Route eligible leads for handoff and continue permitted follow-up below the threshold.','agents','A2 / A3 / A8 · G2'],
    ['07','Advisor allocation & response SLA','Match location, language, skills and capacity. Preserve ownership, show first contact and escalate overdue responses.','handoff','LM1 / A9 · G4'],
    ['08','Engagement & delivery','Draft and review English email, enforce quiet hours and cadence, simulate delivery, retry failures and record engagement.','agents','A4 / A5 / A6 / A11 · G1'],
    ['09','Advisor support & needs discovery','Show needs, enquiry, source, consent, engagement and talking points; retain the advisor decision and next action.','handoff','A9 / LM1 · G4'],
    ['10','Applications & policy outcomes','Track identity checks, underwriting and actual test outcomes. Handoff acceptance is never counted as a policy sale.','applications','LM2'],
    ['11','Non-converted leads & revival','Record why the lead did not convert; choose nurturing, pause or closure with restart conditions.','revival','A10 / A11 · G3'],
    ['12','Existing customers & post-sale','Support onboarding, renewal, retention, referral and additional needs with servicing ownership and purpose permission.','customers','LM3 / C1'],
    ['13','Attribution, reporting & reconciliation','Report source → lead → handoff → application → sale, with contact timing, pending outcomes and nurturing status.','analytics','LM4'],
    ['14','Regional journeys & controls','Configure Japan time, quiet hours, contact limits, priority and response deadlines. Recheck queued work when rules change.','settings','LangGraph / A11 / C1']
  ];
  
  function gateCards(){return h`<div class="jp-gates">${gates.map(function(g){return h`<article class="jp-gate" data-jp-gate="${g.id}" data-tour="${gateTours[g.id]}"><header><span>${g.id}</span><div><h3>${g.title}</h3><small>${g.agent}</small></div></header><dl><div><dt>When it pauses</dt><dd>${g.when}</dd></div><div><dt>Human decision</dt><dd>${g.choices}</dd></div><div class="jp-gate-yes"><dt>Approved / promoted →</dt><dd>${g.yes}</dd></div><div class="jp-gate-no"><dt>Changes / hold →</dt><dd>${g.no}</dd></div></dl></article>`;})}</div>`;}
  var mainRoute=['A0','A1','C1','A2','G2','A4','A5','G1','A6','A3','A8','A9','LM1','G4','LM2','LM3','LM4'];
  var flowEdges=mainRoute.slice(0,-1).map(function(id,i){return {from:id,to:mainRoute[i+1],label:id==='LM2'?'Sale':null};}).concat([
    {from:'A8',to:'G5',label:'Borderline',branch:true},{from:'G5',to:'A9',label:'Promote',branch:true},{from:'G5',to:'A11',label:'Continue',branch:true},{from:'A2',to:'A4',label:'High confidence',branch:true},{from:'G1',to:'A4',label:'Revise',branch:true},{from:'A8',to:'A11',label:'Below review band',branch:true},{from:'A11',to:'A4',label:'Next cadence',branch:true},{from:'LM2',to:'A10',label:'No sale',branch:true},{from:'A10',to:'G3',label:'Eligible S4',branch:true},{from:'G3',to:'A1',label:'Approved revival',branch:true}
  ]);
  function nodeLabel(id){var gate=gates.find(function(g){return g.id===id;}),agent=agents.find(function(a){return a[0]===id;});return gate?gate.title:agent?agent[1]:id;}
  function graphNode(id,index,branch){var row=Math.floor(index/5),col=row%2?5-index%5:index%5+1;return h`<button type="button" class="jp-route-node${id[0]==='G'?' is-gate':''}" data-flow-node="${id}" data-action="jp-action" data-command="${id[0]==='G'?'gate-detail':'agent-detail'}" data-id="${id}"${!branch?h` style="--flow-c:${col};--flow-r:${row+1}"`:''}><span>${id} · ${id[0]==='G'?'Human gate':/^LM|A0|C1/.test(id)?'Lead management':'Japan agent'}</span><strong>${nodeLabel(id)}</strong></button>`;}
  function connectedGraph(){return h`<div class="jp-route-legend"><span>Prototype agents</span><span>G1–G5 · human decision</span><span>LM · lead management scope</span></div><div class="jp-route-graph" data-jp-graph><div class="jp-route-edges" data-jp-edges aria-hidden="true"></div><div class="jp-route-main">${mainRoute.map(function(id,i){return graphNode(id,i,false);})}</div><div class="jp-route-returns"><h3>Return paths · dormant revival & follow-up</h3><div>${['A10','G3','A11','G5'].map(function(id,i){return graphNode(id,i,true);})}</div></div><div class="sr-only"><h3>Connected workflow</h3><ul>${flowEdges.map(function(e){return h`<li>${e.from} ${nodeLabel(e.from)} → ${e.to} ${nodeLabel(e.to)}${e.label?' · '+e.label:''}</li>`;})}</ul></div></div><p class="jp-muted">G2 applies when persona review is required. G1 pauses every email; G3 pauses S4 revival; G4 pauses advisor acceptance. G5 reviews scores just below the scenario threshold. Identity or consent holds stop the affected contact.</p>`;}
  var graphObserver=null,runtimeTimer=null;
  function checkRuntime(){
    var ctx=A.ctx();
    if(document.hidden||!document.querySelector('.jp-app')||ctx.params.tourId||ctx.params.surface==='lead-gen')return;
    var s=state(ctx);if(!currentAccount(s)||!may(s,'operate'))return;
    var changed=false,now=Date.now(),task=Object.assign({},ctx,{runtime:true});
    if(may(s,'settings')&&s.rules.scan?.enabled&&now-(Date.parse(s.rules.scan.lastAt)||0)>=s.rules.scan.seconds*1000){
      scanDormant(task,s,now);changed=true;
    }
    if(s.rules.timers!==false){
      var demoLead=document.querySelector('.jp-demo-body:not([hidden])')?.dataset.demoLead;
      for(var l of active(s)){
        if(l.id===demoLead)continue;
        var due=cadenceDue(s,l),m=l.messages.at(-1);
        if(due!==null&&Date.parse(workflowTime(ctx,l))>=due){
          action(task,{dataset:{command:'cadence',id:l.id}});changed=true;
        }else if(m?.approved&&['Scheduled','Held'].includes(m.status)&&!quiet(s.rules)&&!pendingGate(l)&&!l.advisor){
          action(task,{dataset:{command:'send',id:l.id}});changed=true;
        }
      }
    }
    if(changed){save(ctx);if(!document.querySelector('dialog[open], .jp-demo-body:not([hidden])')&&!document.activeElement?.closest('form'))ctx.rerender();}
  }
  function mount(ctx){A.a11y.prepareScrollRegions(document);
    if(ctx.params.surface==='lead-gen')mountLeadGen(ctx);
    if(runtimeTimer===null){runtimeTimer=window.setInterval(checkRuntime,60000);document.addEventListener('visibilitychange',checkRuntime);}
    if (ctx.params.s1Step && A.tour.isGuidedStep(ctx)) {
      var step = A.japanS1Tour.steps.find(function (item) { return item.id === ctx.params.tourId; });
      if (step) mountS1Controls(ctx,step);
    }
    if(ctx.params.walkthrough==='stakeholder' && A.tour.isGuidedStep(ctx)){
      var stop=A.tourStepsFor('stakeholder').find(function(item){return item.id===ctx.params.tourId;});
      var target=stop?.selector && document.querySelector('main')?.querySelector(stop.selector);
      if(target)target.dataset.tour=stop.highlight;
    }
    if(graphObserver){graphObserver.disconnect();graphObserver=null;}
    var root=document.querySelector('[data-jp-graph]');if(!root)return;
    var D=A.widgets.diagram;
    function draw(){if(!root.isConnected)return;var origin=root.getBoundingClientRect(),lines=[],marker='jp-route-arrow';
      function box(id){var el=root.querySelector('[data-flow-node="'+id+'"]');if(!el)return null;var r=el.getBoundingClientRect();return {left:r.left-origin.left,right:r.right-origin.left,top:r.top-origin.top,bottom:r.bottom-origin.top,x:(r.left+r.right)/2-origin.left,y:(r.top+r.bottom)/2-origin.top};}
      flowEdges.forEach(function(e,index){var a=box(e.from),b=box(e.to);if(!a||!b)return;var points,at;
        if(e.branch){var lane=e.to==='A1'||e.to==='A4'?6+index%3*4:origin.width-6-index%3*4;if(Math.abs(a.y-b.y)<20){var above=Math.min(a.top,b.top)-22;points=[{x:a.x,y:a.top},{x:a.x,y:above},{x:b.x,y:above},{x:b.x,y:b.top}];at={x:(a.x+b.x)/2,y:above};}else{var exit=a.bottom+17,entry=b.top-17;points=[{x:a.x,y:a.bottom},{x:a.x,y:exit},{x:lane,y:exit},{x:lane,y:entry},{x:b.x,y:entry},{x:b.x,y:b.top}];at={x:(a.x+lane)/2,y:exit};}}
        else if(Math.abs(a.y-b.y)<20){var right=b.x>a.x;points=[{x:right?a.right:a.left,y:a.y},{x:right?b.left:b.right,y:b.y}];at={x:(points[0].x+points[1].x)/2,y:a.y};}
        else if(Math.abs(a.x-b.x)<20){points=[{x:a.x,y:a.bottom},{x:b.x,y:b.top}];at={x:a.x,y:(a.bottom+b.top)/2};}
        else{var center=(a.bottom+b.top)/2;points=[{x:a.x,y:a.bottom},{x:a.x,y:center},{x:b.x,y:center},{x:b.x,y:b.top}];at={x:(a.x+b.x)/2,y:center};}
        lines.push(D.edge({id:e.from+'--'+e.to,d:D.roundedPath(points,8),status:e.branch?'review':'selected',markerId:marker,label:e.label,at:at}));
      });
      root.querySelector('[data-jp-edges]').innerHTML=String(D.svg(root.clientWidth,root.scrollHeight,A.util.raw(lines.map(String).join('')),{id:marker}));
    }
    draw();graphObserver=new ResizeObserver(draw);graphObserver.observe(root);
  }
  var people=window.AIAE_JAPAN_DATASET.advisors;
  var nav=[['dashboard','Dashboard','grid'],['leads','Leads','users'],['agents','Agents','bot'],['campaigns','Campaigns','workflow'],['reviews','Human reviews','clipboard-check'],['analytics','Analytics','chart-bar'],['settings','Settings','settings']];
  var demoAccounts = [
    {email:'advisor@example.test', name:'Aiko Tanaka', role:'Reviewer', permissions:['review','operate','settings']},
    {email:'reviewer@example.test', name:'Kenji Sato', role:'Reviewer', permissions:['review']},
    {email:'manager@example.test', name:'Japan Operations Manager', role:'Manager', permissions:['operate','settings']},
    {email:'admin@example.test', name:'Japan Workspace Admin', role:'Admin', permissions:['operate','settings']},
    {email:'viewer@example.test', name:'Japan Workspace Viewer', role:'Viewer', permissions:[]}
  ];
  var assignedReviewer = demoAccounts[0];
  var sessionKey = 'metlife.japan.demo-session', sessionEmail = null;
  try { sessionEmail = window.sessionStorage.getItem(sessionKey); } catch (e) { /* In-memory session. */ }
  var reviewForms = ['verify-score','identity','review','bulk-content','draft-source','campaign-approve','allocate','customer-handoff'];
  var readActions = ['nav-open','nav-close','nav-rail','audience','lead-history','email-detail','gate-detail','agent-detail','filter','page','select-lead','review-gate','review-queue','register-group','register-scenario','register-score','register-agent','register-sort','activity-type','agent-range','analytics-range','chart-days','agent-export','notifications','notification-read','notification-open','theme'];

  function sampleAccount(email) {
    return demoAccounts.find(function (account) { return account.email === email; });
  }
  function accountFor(workspace, email) {
    var overrides=workspace.members||{};
    if(Object.hasOwn(overrides,email)){var member=overrides[email];return member.disabled?null:member;}
    var account = workspace.account;
    return sampleAccount(email) || (account && account.email.toLowerCase() === email ?
      {email:email, name:account.name, role:'Viewer', permissions:[]} : null);
  }
  function currentAccount(workspace) {
    return sessionEmail && !workspace.blueprintTour&&!workspace.youngTour && !workspace.customerTour && !workspace.revivalTour && !workspace.s1Replay && !workspace.screenPreview ? accountFor(workspace, sessionEmail) : null;
  }
  function setSession(workspace, account) {
    sessionEmail = account ? account.email : null;
    workspace.signedIn = !!account;
    try {
      if (account) window.sessionStorage.setItem(sessionKey, sessionEmail);
      else window.sessionStorage.removeItem(sessionKey);
    } catch (e) { /* In-memory session. */ }
  }
  function mayView(ctx, workspace) {
    return workspace.screenPreview || !!currentAccount(workspace) || A.tour.isGuidedStep(ctx);
  }
  function may(workspace, permission) {
    var account = currentAccount(workspace);
    if(permission==='account')return !!account;
    if(permission==='admin')return account?.role==='Admin';
    return !!account && account.permissions.includes(permission) &&
      (permission !== 'review' || account.email === assignedReviewer.email);
  }
  function formPermission(kind, ctx) {
    var practice = {'JP-CUSTOMER-INTENT':'customer','JP-CUSTOMER-HANDOFF':'customer-handoff','JP-CUSTOMER-INBOX':'customer-outcome'};
    if (kind===practice[ctx.params.tourId] && state(ctx).customerTour===ctx.params.tourId) return null;
    if (kind === 'capture' && ctx.params.surface === 'lead-gen') return null;
    if (kind === 'login') return null;
    if(kind==='member-edit'||kind==='member-create')return 'admin';
    if(['profile-edit','activity-query','review-query'].includes(kind))return 'account';
    if (reviewForms.includes(kind)) return 'review';
    return ['settings','runtime','scenario-rules','template-edit'].includes(kind) ? 'settings' : 'operate';
  }
  function mayUseAction(ctx, workspace, command) {
    if (command === 'password'||command==='demo-password-help'||command==='theme'||command==='label-language') return true;
    if (command === 'signout' || command === 'export') return !!currentAccount(workspace);
    if(['member-select','member-new','member-close'].includes(command))return currentAccount(workspace)?.role==='Admin';
    if(command==='scan-dormant')return may(workspace,'settings');
    if (readActions.includes(command)) return mayView(ctx, workspace);
    return may(workspace, command === 'reset' || command === 'export-workspace' ? 'settings' : 'operate');
  }
  var labelLanguage='en',rememberedEmail='';
  try{rememberedEmail=localStorage.getItem('metlife.japan.remember-email')||'';}catch(e){}
  try{labelLanguage=localStorage.getItem('metlife.japan.labels')==='ja'?'ja':'en';}catch(e){}
  function uiLabel(value){return labelLanguage==='ja'&&typeof value==='string'&&Object.hasOwn(A.japanInterfaceLabels,value.toLowerCase())?A.japanInterfaceLabels[value.toLowerCase()]:value;}
  function languageControl(){
    return h`<select class="jp-language" aria-label="Interface labels · 表示言語" title="Interface labels · 表示言語" data-action="jp-action" data-command="label-language">
      <option value="en"${labelLanguage==='en'?A.util.raw(' selected'):''}>EN</option><option value="ja"${labelLanguage==='ja'?A.util.raw(' selected'):''} lang="ja">JP</option></select>`;
  }
  function icon(n,size){var aliases={'clipboard-check':'approvals','heart':'user-check','refresh-cw':'refresh','map-pin':'map','user-plus':'user-check','sun':'sparkles'};return A.ui.icon(aliases[n]||n,{size:size||18});}
  function btn(label,act,opts) {
    opts = opts || {};
    var ctx = A.ctx();
    var disabled = opts.disabled || act && !mayUseAction(ctx, state(ctx), act);
    return h`<button type="${opts.submit?'submit':'button'}" class="jp-btn${opts.primary?' is-primary':''}${opts.ghost?' is-ghost':''}"${A.util.raw(act?' data-action="jp-action"':'')}${act?h` data-command="${act}"`:''}${opts.id?h` data-id="${opts.id}"`:''}${disabled?A.util.raw(' disabled'):''}>${opts.icon?icon(opts.icon,16):''}${uiLabel(label)}</button>`;
  }
  function link(label,screen,id,primary){return h`<button type="button" class="jp-btn${primary?' is-primary':''}" data-action="jp-go" data-screen="${screen}"${id?h` data-id="${id}"`:''}>${uiLabel(label)}${icon('arrow-right',15)}</button>`;}
  function tag(text,tone){return h`<span class="jp-tag" data-tone="${tone||'blue'}">${text}</span>`;}
  function tone(status){return /hold|review|missing|pending|unresolved/i.test(status)?'amber':/sale|customer|approved|sent|assigned|complete|active/i.test(status)?'green':/closed|withdrawn|declined|stopped/i.test(status)?'red':'blue';}
  function field(label,name,value,type,required){var id='jp-field-'+name+'-'+(++fieldSerial);return h`<div class="jp-field"><label for="${id}">${uiLabel(label)}${required?' *':''}</label><input id="${id}" name="${name}" type="${type||'text'}"${name==='referral'?A.util.raw(' list="jp-sharing-agents"'):''} value="${value==null?'':value}"${required?A.util.raw(' required'):''}${type==='email'?A.util.raw(' autocomplete="email"'):''}${['threshold','score','base'].includes(name)?A.util.raw(' min="0" max="1" step="0.01"'):''}></div>`;}
  function select(label,name,values,value){var id='jp-field-'+name+'-'+(++fieldSerial);return h`<div class="jp-field"><label for="${id}">${uiLabel(label)}</label><select id="${id}" name="${name}">${values.map(function(v){var pair=Array.isArray(v)?v:[v,v];return h`<option value="${pair[0]}"${pair[0]===value?A.util.raw(' selected'):''}>${uiLabel(pair[1])}</option>`;})}</select></div>`;}
  function area(label,name,value,required){var id='jp-field-'+name+'-'+(++fieldSerial);return h`<div class="jp-field jp-span"><label for="${id}">${uiLabel(label)}${required?' *':''}</label><textarea id="${id}" name="${name}" rows="3"${required?A.util.raw(' required'):''}>${value||''}</textarea></div>`;}
  // Reuse the product controls. Only external inputs and alternate outcomes need simulation buttons.
  var s1Forms = {origin:'capture','consent-hold':'consent',persona:'review',draft:'review',
    revision:'review','cadence-due':'review',threshold:'allocate','allocation-hold':'allocate'};
  var s1Commands = {capture:'run',approval:'send',quiet:'send',failure:'send',
    send:'demo-mode',open:'demo-mode','cadence-wait':'cadence','email2-approved':'send',assigned:'first-contact'};
  var s1Decisions = {persona:'approve',draft:'changes',revision:'approve','cadence-due':'approve',
    threshold:'hold','allocation-hold':'accept'};
  function mountS1Controls(ctx,step) {
    var replay=state(ctx).s1Replay, main=document.querySelector('main[data-s1-step]');
    if (!main || !replay) return;
    var anchor=step.selector&&main.querySelector(step.selector), control;
    if (s1Forms[replay.id]) {
      var fields=main.querySelector('[data-s1-form]');
      if (fields) {
        var decision=fields.querySelector('[name=decision]');
        if (decision) decision.value=s1Decisions[replay.id];
        ['marketing','facts'].forEach(function (name) {
          var checkbox=fields.querySelector('[name="'+name+'"]');
          if (checkbox) checkbox.checked=name==='marketing'||decision?.value==='approve';
        });
        var evidence=fields.querySelector('[name=evidence]'), note=fields.querySelector('[name=note]');
        if (evidence) evidence.value='QUOTE-CONSENT-S1-01';
        if(replay.id==='consent-hold'&&fields.querySelector('[name=permission]'))fields.querySelector('[name=permission]').value='granted';
        if (note) note.value={persona:'The survey supports Young Professional.',draft:'Explain options plainly and use a clear consultation invitation.',
          threshold:'Confirm Tokyo advisor capacity and skills.','allocation-hold':'Tokyo, English and Life match confirmed.'}[replay.id]||'Product facts and disclosure checked.';
      }
      control=fields?.querySelector('.jp-form-foot button');
    } else if (s1Commands[replay.id]) {
      control=main.querySelector('[data-command="'+s1Commands[replay.id]+'"]');
      if (control) {
        control.disabled=true;
        control.removeAttribute('data-action');
      }
    }
    var stage=step.practice;
    if (stage.kind==='navigate') {
      var candidates=Array.from(document.querySelectorAll(stage.selector));
      anchor=candidates.find(function(el){return el.checkVisibility();});
      if (!anchor) {
        if(mobileNav.matches)setNavigation(true,false);
        anchor=candidates.find(function(el){return el.checkVisibility();});
      }
      if(anchor) anchor.addEventListener('click',function(ev){ev.preventDefault();ev.stopImmediatePropagation();A.tour.next();},true);
    }
    var fields=main.querySelector('[data-s1-form]');
    if(fields) {
      var values=A.japanS1Tour.entries[replay.id]||{};
      fields.querySelectorAll('input,select,textarea').forEach(function(input){
        if(input.name==='facts')input.required=fields.querySelector('[name=decision]')?.value==='approve';
        // Route-defining answers stay explicit so later demo checkpoints remain coherent.
        if(['type','age','ans3','ans4','location','product','source','decision','scenario','advisor','permission','marketing','servicing','consent','facts'].includes(input.name))
          input.dataset.demoExpected=input.type==='checkbox'?String(input.checked):input.value;
        if(Object.hasOwn(values,input.name)) {
          if(input.type==='checkbox') input.checked=values[input.name]; else input.value=values[input.name];
        }
        input.addEventListener('input',function(){input.setCustomValidity('');rememberS1(fields,replay.id);});
        input.addEventListener('change',function(){input.setCustomValidity('');rememberS1(fields,replay.id);});
      });
      fields.inert=stage.kind!=='fill'&&stage.kind!=='action';
      var button=fields.querySelector('.jp-form-foot button');
      button.disabled=stage.kind!=='action';
      if(stage.kind==='action') button.dataset.action='tour-next';
      if(stage.kind==='fill' && stage.form==='capture') {
        anchor=fields.querySelector('[name="'+stage.fields[0]+'"]').closest('.jp-intake-section');
      } else if(stage.kind==='fill' && stage.form==='consent') {
        anchor=fields.querySelector('fieldset.jp-form');
      } else if(stage.kind==='fill') {
        var group=document.createElement('div');group.className='jp-tour-fields';
        stage.fields.forEach(function(name){
          var input=fields.querySelector('[name="'+name+'"]'), row=input?.closest('.jp-quote-only')||input?.closest('.jp-field,.jp-check');
          if(!row)return;
          if(!group.isConnected)row.before(group);
          group.appendChild(row);
        });
        anchor=group;
      }
    }
    if(stage.kind==='action')anchor=control||anchor;
    if(anchor)anchor.dataset.tour=step.highlight;
  }
  function rememberS1(fields,id){
    var values={};fields.querySelectorAll('input,select,textarea').forEach(function(input){
      values[input.name]=input.type==='checkbox'?input.checked:input.value;
    });A.japanS1Tour.remember(id,values);
  }
  function validateS1(step){
    if(!['fill','action'].includes(step.practice?.kind))return true;
    var fields=document.querySelector('[data-s1-form]');if(!fields)return false;
    var inputs=Array.from(fields.querySelectorAll('input,select,textarea')).filter(function(input){
      return !input.disabled && (step.practice.kind==='action'||step.practice.fields.includes(input.name));
    });
    for(var input of inputs){
      input.setCustomValidity('');
      var expected=input.dataset.demoExpected, actual=input.type==='checkbox'?String(input.checked):input.value;
      if(expected!==undefined && actual!==expected) input.setCustomValidity('For this guided journey, use '+(input.type==='checkbox'?(expected==='true'?'checked':'unchecked'):expected)+'.');
      if(!input.reportValidity())return false;
    }
    rememberS1(fields,step.params.s1Step);return true;
  }
  function demoNext(s,l){
    if(!l.demoBatchId)return null;
    var m=l.messages.at(-1),gate=pendingGate(l);
    if(l.stage==='Consent hold' && l.identity && !l.suppressed && l.email && (!l.consent||!l.purposes.includes('marketing')))return ['consent','Simulate marketing permission'];
    if(l.stage==='New')return ['run','Run lead agents'];
    if(l.stage==='Awaiting score')return l.pendingScore?['verify','Simulate score verification']:['score','Receive sample score'];
    if(gate==='G1' && m && !blocked(s,l))return [gate,'Simulate draft approval'];
    if(gate==='G2')return [gate,'Simulate persona review'];
    if(l.stage==='Dormant' && l.scenario==='S4' && !revivalEligibility(s,l,workflowTime(A.ctx(),l)).reason)return ['revive','Simulate revival request'];
    if(gate==='G3' && !revivalEligibility(s,l,workflowTime(A.ctx(),l)).reason)return [gate,'Simulate revival approval'];
    if(gate==='G5')return [gate,'Simulate handoff recommendation'];
    if(gate==='G4' && advisorFor(s,l).length)return ['assign','Simulate advisor acceptance'];
    if(l.stage==='Advisor assigned' && !l.firstContact)return ['first-contact','Simulate first advisor contact'];
    if(m?.approved && ['Scheduled','Held','Delivery failed'].includes(l.stage) && !quiet(s.rules))return ['send',l.stage==='Delivery failed'?'Retry simulated delivery':'Simulate email send'];
    var due=cadenceDue(s,l);
    if(due!==null)return Date.parse(workflowTime(A.ctx(),l))<due?['advance-cadence','Advance to the next follow-up']:['cadence','Prepare follow-up email'];
    return null;
  }
  function demoBody(lead,s) {
    var calculated=japanScoring(s),options=Object.keys(signals).filter(function(key){return key!=='email_sent';}).concat(['bounce','unsubscribe']).flatMap(function(key){
      return key==='email_clicked'?['Medical','Life','Asset'].map(function(product){return [key,product];}):[[key,'']];
    });
    var latest=lead.messages.filter(function(m){return m.status==='Sent';}).at(-1);
    var next=demoNext(s,lead),gate=pendingGate(lead),linkTo=lead.stage==='Identity review'?['Resolve identity','identity']:
      lead.stage==='Consent hold'?['Review contact permission','consent']:lead.stage==='Held'||lead.stage==='Delivery failed'?['Check simulated delivery settings','settings']:
      gate?['Open '+gate+' review',gate==='G4'?'handoff':'review-detail']:lead.stage==='Advisor assigned'?['Track application','applications']:lead.stage==='Dormant'?['Review follow-up options','revival']:null;

    return h`<section class="jp-demo-stage"><strong>${lead.stage}</strong>
      ${next?.[0]==='consent'?h`<p>Simulate an opt-in to continue this email journey.</p>`:''}
      ${next?h`<button type="button" class="jp-btn is-primary" data-action="jp-action" data-command="demo-step" data-step="${next[0]}" data-id="${lead.id}">${next[1]}</button>`:linkTo?link(linkTo[0],linkTo[1],lead.id):''}
      ${!next&&lead.stage==='New'?btn('Run lead agents','run',{id:lead.id}):''}
      ${!next&&lead.stage==='Scheduled'?btn('Simulate email send','send',{id:lead.id}):''}
      ${lead.stage==='Delivery failed'&&s.rules.delivery==='failure'?link('Change simulated delivery result','settings'):''}
      ${next?.[0]==='G1'?h`<details><summary>View email draft</summary><strong>${lead.messages.at(-1).subject}</strong><p>${lead.messages.at(-1).text}</p></details>`:''}
      </section>${latest?h`<h3>Email engagement</h3><div class="jp-demo-events">${options.map(function(option){
      var [key,product]=option,label=product?'Click · '+product:signals[key]?.[0]||(key==='bounce'?'Delivery bounced':'Unsubscribe');
      return h`<button type="button" class="jp-demo-event" data-action="jp-action" data-command="simulate-event" data-id="${lead.id}" data-event="${key}" data-product="${product}">${label}${calculated&&signals[key]?h`<span>+${signals[key][1]}</span>`:''}</button>`;
    })}</div>`:h`<p>Email responses become available after the first simulated send.</p>`}
      ${calculated?h`<p>Current score ${lead.score??'Awaiting classification'} · ${lead.scenario} handoff threshold ${thresholdFor(s,lead)}</p>`:h`<details class="jp-demo-score"><summary>Simulate an upstream score</summary>${form('demo-score',h`<input type="hidden" name="lead" value="${lead.id}">${field('Supplied score (0–1)','score',lead.score,'number',true)}${field('Source reference (batch ID or version)','reference','','text',true)}`,'Receive score and check routing')}</details>`}
      ${!lead.demoBatchId?h`<div class="jp-demo-stage"><p>Practise the email journey on a new sample lead using this enquiry.</p>${btn('Create practice lead','demo-copy',{id:lead.id})}</div>`:''}`;
  }
  function demoControl(ctx,l,s){
    return h`<div class="jp-demo-control"><button type="button" class="jp-btn" aria-expanded="false" aria-controls="jp-demo-options"
      data-action="jp-action" data-command="demo-mode" data-id="${l.id}"${mayUseAction(ctx,s,'demo-mode')?'':A.util.raw(' disabled')}>${icon('activity',16)}${uiLabel('Demo simulator')}${icon('chevron-down',14)}</button>
      <div id="jp-demo-options" class="jp-demo-body" role="region" aria-label="Demo simulator" data-demo-lead="${l.id}" hidden></div></div>`;
  }
  function alignDemoPanel(panel){
    var rect=panel.previousElementSibling.getBoundingClientRect();
    var left=Math.max(8,Math.min(rect.right-panel.offsetWidth,document.documentElement.clientWidth-panel.offsetWidth-8));
    panel.style.insetInlineStart=(left-rect.left)+'px';
  }
  function setDemoOpen(open,l,s){
    var panel=document.getElementById('jp-demo-options');
    if(!panel || (!open && panel.hidden) || (open && panel.dataset.demoLead!==l.id))return;
    var trigger=panel.previousElementSibling;
    trigger.setAttribute('aria-expanded',String(open));
    panel.hidden=!open;
    if(open){
      panel.innerHTML=String(demoBody(l,s));
      alignDemoPanel(panel);
    }else panel.replaceChildren();
    return panel;
  }
  document.addEventListener('pointerdown',function(ev){
    if(!ev.target.closest('.jp-demo-control'))setDemoOpen(false);
  });
  document.addEventListener('keydown',function(ev){
    var panel=document.querySelector('.jp-demo-body:not([hidden])');
    if(ev.key==='Escape'&&panel){
      ev.preventDefault();ev.stopImmediatePropagation();setDemoOpen(false);panel.previousElementSibling.focus();
    }
  },true);
  document.addEventListener('keyup',function(ev){
    if(ev.key==='Tab'&&!document.activeElement.closest('.jp-demo-control'))setDemoOpen(false);
  });
  window.addEventListener('resize',function(){
    var panel=document.querySelector('.jp-demo-body:not([hidden])');
    if(panel)alignDemoPanel(panel);
  });
  function refreshDemo(el,l,s){
    if(!el.closest?.('[data-demo-lead]'))return;
    var panel=setDemoOpen(true,l,s);
    if(panel)A.productLoading.idle().then(function(){
      if(panel.isConnected&&!panel.hidden) {
        var same=Array.from(panel.querySelectorAll('[data-event]')).find(function(button){
          return button.dataset.event===el.dataset.event && button.dataset.product===el.dataset.product;
        });
        var target=same||panel.querySelector('button')||panel.previousElementSibling;
        target.focus({preventScroll:true});
        if(same)panel.scrollTop=Math.max(0,same.offsetTop-panel.clientHeight+same.offsetHeight);
      }
    });
  }
  function advanceDemo(ctx,s,l,el){
    var step=demoNext(s,l);
    if(!step || step[0]!==el.dataset.step)return refreshDemo(el,l,s);
    var command=step[0],note='Simulated decision for this demo lead.';
    var task={params:{id:l.id}};
    task[walkthroughRun]={workspace:s,at:workflowTime(ctx,l),leadId:l.id,actor:{name:'Demo simulator',role:'Simulation'}};
    var formName,values={lead:l.id,note:note};
    switch(command){
      case 'consent': formName='consent';Object.assign(values,{permission:'granted',marketing:true,evidence:'Simulated opt-in · '+l.demoBatchId});break;
      case 'score': formName='demo-score';Object.assign(values,{score:.45,reference:'Demo score feed · '+l.id});break;
      case 'verify': formName='verify-score';Object.assign(values,{receipt:l.pendingScore.id,decision:'accept'});break;
      case 'G1': case 'G2': case 'G3': case 'G5': formName='review';Object.assign(values,{decision:'approve',facts:true,scenario:l.scenario,snapshot:reviewSnapshot(s,l),draftId:l.messages.at(-1)?.id});break;
      case 'revive': formName='revival';Object.assign(values,{next:'nurture',segment:l.revivalSegment,reason:note});break;
      case 'assign': formName='allocate';Object.assign(values,{decision:'accept',advisor:advisorFor(s,l)[0].id});break;
    }
    if(formName)applyForm(task,formName,values,fail);
    else action(task,{dataset:{command:command,id:l.id}});
    save(ctx);ctx.rerender();refreshDemo(el,l,s);
  }
  function form(name,body,button,id) {
    var permission = formPermission(name, A.ctx());
    var reviewer = permission === 'review' ? h`<p class="jp-muted">Assigned reviewer · ${assignedReviewer.name}</p>` : '';
    if (permission && !may(state(A.ctx()), permission)) {
      var replay=state(A.ctx()).s1Replay;
      if((state(A.ctx()).revivalTour||state(A.ctx()).blueprintTour||state(A.ctx()).youngTour) && permission==='review'){
        return h`${reviewer}<fieldset class="jp-form" disabled>${body}</fieldset>`;
      }
      if (replay && s1Forms[replay.id]===name) {
        return h`${reviewer}<div data-s1-form="${name}" inert><fieldset class="jp-form">${body}</fieldset>
          <div class="jp-form-foot"><button type="button" class="jp-btn is-primary" disabled>${name==='allocate'&&replay.id==='threshold'?'Record allocation hold':button}</button></div></div>`;
      }
      if (permission === 'review') return h`${reviewer}<p class="jp-muted">Only the assigned reviewer can record a decision.</p>`;
      return h`<fieldset class="jp-form" disabled>${body}${state(A.ctx()).customerTour?h`<div class="jp-form-foot"><button type="button" class="jp-btn is-primary" disabled>${button}</button></div>`:''}</fieldset>`;
    }
    return h`${reviewer}<form class="jp-form" data-form="jp-form" data-kind="${name}"${id?h` data-id="${id}"`:''}>${body}<div class="jp-form-foot"><p class="jp-form-error" role="alert"></p>${btn(button||'Save',null,{submit:true,primary:true})}</div></form>`;
  }
  function panel(title,body,actions){return h`<section class="jp-card"><header class="jp-card-head"><h2>${uiLabel(title)}</h2>${actions||''}</header>${body}</section>`;}
  function empty(text){return h`<div class="jp-empty">${icon('check-circle',28)}<p>${text}</p></div>`;}
  function head(title,sub,actions){return h`<header class="jp-page-head"><div><h1 id="main-title" tabindex="-1">${uiLabel(title)}</h1>${sub?h`<p>${sub}</p>`:''}</div>${actions||''}</header>`;}
  // Scenario seeds and event deltas mirror the Japan reference workflow.
  var japanRules={S1:[.40,.80,3,5],S2:[.45,.80,3,5],S3:[.35,.80,1,5],S4:[.20,.75,7,2],S5:[.60,.80,2,3],S6:[.85,.85,1,1],S7:[.88,.85,1,1]};
  var signals={email_sent:['Email sent',.05],email_delivered:['Email delivered',.02],email_opened:['Email opened',.18],
    email_clicked:['Product link clicked',.20],cta_click:['Call to action clicked',.10],consult_page_visit:['Consultation page visited',.45],
    consultation_booked:['Consultation booked',.55],seminar_inquiry:['Seminar enquiry',.50],f2f_request:['Meeting requested',.30],
    direct_reply:['Direct reply',.25],two_consecutive_opens:['Two consecutive opens',.18]};
  function japanScoring(s){return s.rules.scoringPolicy==='engagement';}
  function initializeRules(r,fresh){
    r.scoringPolicy??='engagement';r.intake??='auto';r.scan??={enabled:true,seconds:86400,limit:200};
    if(fresh)r.quietStart='23:00';
  }
  function seed(){var s=A.util.clone(window.AIAE_JAPAN_DATASET);initializeRules(s.rules,true);s.rules.scoringPolicy='supplied';return s;}
  function thresholdFor(s,l){return japanScoring(s)?scenarioRule(s,l).threshold:s.rules.threshold;}
  function classificationConfidence(scenario,answer,age){
    if(['S6','S7'].includes(scenario))return .40;
    var survey=!!answer,knownAge=Number.isFinite(age)&&age>0;
    if(survey&&knownAge)return .92;
    return survey||knownAge ? .70 : .40;
  }
  function prepareScore(ctx,s,l){
    if(!japanScoring(s)||l.scoreStatus==='disputed'||l.scoredScenario===l.scenario)return;
    if(l.scoreStatus!=='Calculated'&&!l.suppliedSnapshot)l.suppliedSnapshot={score:l.score,scoreDate:l.scoreDate,scoreSource:l.scoreSource,scoreStatus:l.scoreStatus};
    var base=scenarioRule(s,l).base;
    if(l.score==null||l.score<base){l.score=base;l.scoreDate=workflowTime(ctx,l);l.scoreSource=l.scenario+' persona baseline';l.scoreStatus='Calculated';}
    l.scoredScenario=l.scenario;
  }
  function recordSignal(ctx,s,l,m,type){
    if(!japanScoring(s)||l.scoreStatus==='disputed')return;
    prepareScore(ctx,s,l);
    var before=l.score,delta=signals[type][1],value=Number((before+delta).toFixed(4)),at=workflowTime(ctx,l);
    l.score=value;l.scoreSource=signals[type][0];l.scoreDate=at;l.scoreStatus='Calculated';
    m.lastScore={value:value,source:l.scoreSource,at:at};
    event(ctx,l,'A8',l.scoreSource+' · '+before+' + '+delta+' → '+value+' · '+m.id);
  }
  function localizeWorkspace(workspace) {
    if (workspace.ui.language === 'en') return false;
    var sampleLeads = new Map(window.AIAE_JAPAN_DATASET.leads.map(function (lead) { return [lead.id, lead]; }));
    workspace.leads.forEach(function (lead) {
      if (lead.language === 'Japanese') lead.language = 'English';
      var sample = sampleLeads.get(lead.id);
      if (!sample) return;
      if (/[\u3040-\u30ff\u3400-\u9fff]/.test(lead.name)) lead.name = sample.name;
      if (lead.needs === sample.sourceData.MEMO) lead.needs = sample.needs;
      if (lead.location === sample.sourceData.PREFECTURE) lead.location = sample.location;
    });
    workspace.ui.language = 'en';
    return true;
  }
  function draftText(lead) {
    if(lead.scenario==='S4'&&lead.revivalSegment){
      var invitation={P1:'Would you like a short introduction to our coverage options?',P2:'Would you like to revisit the coverage illustration from your earlier enquiry?',P3:'Would you like us to arrange the consultation you previously considered?'};
      return 'Hello '+lead.name+', '+invitation[lead.revivalSegment]+' Please let us know whether you would like to continue.';
    }
    var need = lead.product === 'Life' ? 'protecting your family' : 'saving for the future';
    return 'Hello ' + lead.name + ', we can help you review options for ' + need +
      '. Please let us know if you would like a consultation.';
  }
  function followUpText(lead) {
    return 'Hello ' + lead.name + ', we are following up with information about your enquiry. Please let us know if you have questions or would like a consultation.';
  }
  function messageView(lead, message) {
    if (!message || message.language==='Japanese') return message;
    var subject = message.subject, text = message.text;
    var followUp = /^ご相談についてのフォローアップ (\d+)$/.exec(subject);
    if (subject === 'ご希望に合わせた保障のご案内') subject = 'Coverage options based on your needs';
    else if (followUp) subject = 'Follow-up on your enquiry ' + followUp[1];
    else return message;
    if (text.endsWith('様、ご希望に合わせた保障についてご相談を承ります。')) {
      text = 'Hello ' + lead.name + ', we can help you review coverage options based on your needs.';
    } else if (/様、(?:ご家族の保障|将来の資金準備)について、ご希望に合う選択肢をご確認いただけます。ご相談をご希望の場合はお知らせください。$/.test(text)) {
      text = draftText(lead);
    } else if (text.endsWith('様、ご希望に合わせた情報をご案内いたします。ご質問やご相談のご希望をお聞かせください。')) {
      text = followUpText(lead);
    }
    return Object.assign({}, message, {subject:subject, text:text});
  }
  function key(ctx){return 'metlife.standalone.japan-prototype.'+ctx.sys.id+'.v2';}
  function restoreSuppliedScores(workspace) {
    delete workspace.rules.scoreMode;
    var sources = new Map(window.AIAE_JAPAN_DATASET.leads.map(function (l) { return [l.id, l]; }));
    var pending = ['New', 'Awaiting score', 'Persona review', 'Content review', 'Scheduled', 'Held',
      'Delivery failed', 'Contacted', 'Priority review', 'Handoff review', 'Allocation hold'];
    workspace.leads.forEach(function (l) {
      if (!/^Japan POC event (baseline|scoring) · sample configuration$/.test(l.scoreSource)) return;
      var source = sources.get(l.id);
      l.score = source ? source.score : null;
      l.scoreSource = source ? source.scoreSource : 'Not supplied';
      l.scoreDate = source ? source.scoreDate : 'Not supplied';
      delete l.scoreEvents;
      if (!pending.includes(l.stage)) return;
      stopMessages(l);
      l.stage = l.score == null ? 'Awaiting score' : 'New';
    });
  }
  function restoreFeedForRouting(s){
    var sourceLeads=new Map(window.AIAE_JAPAN_DATASET.leads.map(function(row){return [row.id,row];}));
    var pending=['New','Awaiting score','Persona review','Content review','Scheduled','Held','Delivery failed','Contacted','Score review','Handoff review','Allocation hold'];
    s.leads.forEach(function(l){
      var source=l.suppliedSnapshot||sourceLeads.get(l.id);
      delete l.scoredScenario;
      delete l.suppliedSnapshot;
      if(l.scoreStatus!=='Calculated')return;
      Object.assign(l,{score:source?.score??null,scoreSource:source?.scoreSource||'Not supplied',scoreDate:source?.scoreDate||'Not supplied',scoreStatus:source?.scoreStatus});
      if(!pending.includes(l.stage))return;
      stopMessages(l);
      l.stage=scoreHold(l)?'Awaiting score':l.sent?routePriority(s,l):'New';
    });
  }
  function migratePriorityReviews(workspace) {
    var changed = false;
    workspace.leads.forEach(function (l) {
      if (l.stage === 'Priority review' ||
          l.handoffOverride && ['Handoff review', 'Allocation hold'].includes(l.stage)) {
        var route = routePriority(workspace, l);
        if (l.stage !== 'Allocation hold' || route !== 'Handoff review') l.stage = route;
        changed = true;
      }
      if (Object.hasOwn(l, 'priorityDecision') || Object.hasOwn(l, 'handoffOverride')) {
        delete l.priorityDecision;
        delete l.handoffOverride;
        changed = true;
      }
    });
    if (workspace.ui.filter === 'Priority review') {
      workspace.ui.filter = 'All';workspace.ui.registerGroup='All leads';
      workspace.ui.pages.leads = 0;
      changed = true;
    }
    return changed;
  }
  var walkthroughRun = Symbol('S1 simulation'), previewWorkspace;
  function screenPreview(ctx) {
    return ctx.params.screenPreview==='1' && ctx.params.surface!=='lead-gen' && !['login','signup'].includes(ctx.params.jpScreen);
  }
  function state(ctx) {
    if (ctx[walkthroughRun]) return ctx[walkthroughRun].workspace;
    if(/^JP-BRD-/.test(ctx.params.tourId||'')&&A.tour.isGuidedStep(ctx))return blueprintWorkspace(ctx.params.tourId);
    if(/^JP-WALK-S1-/.test(ctx.params.tourId||'')&&A.tour.isGuidedStep(ctx))return youngTourWorkspace(ctx.params.tourId);
    if (ctx.params.s1Step && A.tour.isGuidedStep(ctx)) {
      var replay = A.japanS1Tour.workspace(ctx.params.s1Step, simulateS1,ctx.params.walkthrough==='stakeholder');
      if (replay) return replay;
    }
    if (/^JP-S4-/.test(ctx.params.tourId || '') && A.tour.isGuidedStep(ctx)) {
      return revivalTourWorkspace(ctx.params.tourId);
    }
    if (/^JP-CUSTOMER(?:S|-)/.test(ctx.params.tourId || '') && A.tour.isGuidedStep(ctx)) {
      return customerTourWorkspace(ctx.params.tourId);
    }
    if (screenPreview(ctx)) {
      return previewWorkspace || (previewWorkspace=Object.assign(seed(),{screenPreview:true,signedIn:false}));
    }
    var k = key(ctx);
    if (!cache[k]) {
      var restored = A.japanStorage.restored;
      var workspace = cache[k] = restored || seed();
      A.japanStorage.restored = null;
      workspace.signedIn = !!currentAccount(workspace);
      workspace.ui.pages = workspace.ui.pages || {};
      if (restored) {
        var hasLegacyScores = Object.hasOwn(workspace.rules, 'scoreMode');
        if (hasLegacyScores) restoreSuppliedScores(workspace);
        var priorityChanged = migratePriorityReviews(workspace);
        initializeRules(workspace.rules,false);
        if (localizeWorkspace(workspace) || priorityChanged || hasLegacyScores) A.japanStorage.save(workspace);
      }
    }
    return cache[k];
  }
  function save(ctx){var workspace=state(ctx);if(!workspace.blueprintTour&&!workspace.youngTour&&!workspace.s1Replay&&!workspace.customerTour&&!workspace.revivalTour&&!workspace.screenPreview)A.japanStorage.save(workspace);}
  function event(ctx,lead,agent,text) {
    var workspace = state(ctx), simulation = ctx[walkthroughRun], account = simulation ? simulation.actor : currentAccount(workspace);
    if(!account && workspace.customerTour && agent==='G4 / LM3')account=assignedReviewer;
    if(ctx.runtime)account={name:'Japan workflow timer',role:'Workflow',email:'runtime@example.test'};
    var row = {at:workflowTime(ctx,lead), agent:agent, text:text, lead:lead&&lead.id||null};
    if (account) row.actor = {email:account.email, name:account.name, role:account.role};
    workspace.events.unshift(row);
    if (lead) lead.history.unshift(row);
    save(ctx);
  }
  function lead(ctx,id){var s=state(ctx);return s.leads.find(function(l){return l.id===(id||ctx.params.id||s.ui.lead);})||s.leads[0];}
  function active(s){return s.leads.filter(function(l){return l.stage!=='Merged';});}
  function workflowTime(ctx,l) {
    if(ctx[walkthroughRun])return ctx[walkthroughRun].at;
    if(/^JP-S4-/.test(ctx.params.tourId||''))return '2026-12-09T10:00:00+09:00';
    if(state(ctx).blueprintTour)return state(ctx).asOf;
    if(l&&state(ctx).youngTour)return l.history[0]?.at||'2026-12-01T09:00:00+09:00';
    if(l&&state(ctx).s1Replay&&l.history.length)return l.history[0].at;
    return new Date(Date.now()+(l?.demoOffsetMs||0)).toISOString();
  }
  function fail(message){A.ui.toast({tone:'warning',text:message});return false;}
  function success(ctx,text){if(ctx[walkthroughRun]||ctx.runtime)return;save(ctx);A.ui.toast({tone:'success',text:text||'Changes saved.'});ctx.rerender();}
  var parentScreens={'review-detail':'reviews',lead:'leads',customers:'leads',capture:'leads',identity:'leads',consent:'leads',revival:'leads','email-library':'campaigns',handoff:'reviews',applications:'handoff',activity:'dashboard'};
  function routeLabel(screen){
    return uiLabel(({lead:'Lead details','review-detail':'Review detail',users:'Users',handoff:'Advisor workspace'})[screen]||screens.find(function(row){return row[0]===screen;})?.[1]||'Dashboard');
  }
  function routeOwner(ctx){return screenPreview(ctx)?'preview':sessionEmail;}
  function workspaceBack(ctx,screen){
    var entry=history.state?.leadNavigation;
    if(entry && entry.owner===routeOwner(ctx)&&entry.screen===screen&&entry.id===(ctx.params.id||null)&&entry.from)return {screen:entry.from,previous:true};
    if(screen==='dashboard')return null;
    if(screen==='email-library'&&ctx.params.id)return {screen:'email-library'};
    if(screen==='consent'&&ctx.params.id)return {screen:'lead',id:ctx.params.id};
    return {screen:parentScreens[screen]||'dashboard'};
  }
  function go(ctx,screen,id,options){
    if(ctx[walkthroughRun]){state(ctx).ui.lead=id;return;}
    if(document.querySelector('dialog[open]'))A.ui.modal.close();
    var s=state(ctx),source=currentScreen(ctx),owner=routeOwner(ctx),entry;
    id=id||null;
    if(!A.tour.isGuidedStep(ctx)&&ctx.params.surface!=='lead-gen'){
      var current=history.state?.leadNavigation;
      var push=!!owner && source!=='login' && screen!=='login' && !options?.replace && (source!==screen||id!==(ctx.params.id||null));
      if(push){
        var saved=Object.assign({},current?.owner===owner?current:{},{owner:owner,screen:source,id:ctx.params.id||null,lead:s.ui.lead,scroll:window.scrollY});
        history.replaceState(Object.assign({},history.state,{leadNavigation:saved}),'');
      }
      var same=!push && current && current.owner===owner && current.screen===screen && current.id===id && !options?.replace;
      entry={push:push,state:Object.assign({},history.state,{leadNavigation:{owner:owner,screen:screen,id:id,from:push?source:same?current.from:null}})};
    }
    if(id&&s.leads.some(function(row){return row.id===id;}))s.ui.lead=id;
    if(!options?.preview)save(ctx);
    ctx.nav.setView('app',{experience:'japan',jpScreen:screen,id:id,screen:null,
      surface:null,submitted:null,screenPreview:['login','signup'].includes(screen)?null:options?.preview?'1':ctx.params.screenPreview},entry);
    window.scrollTo(0,0);
  }
  window.addEventListener('popstate',function(){
    var ctx=A.ctx(),entry=history.state?.leadNavigation;
    if(ctx.params.surface==='lead-gen'||A.tour.isGuidedStep(ctx))return;
    if(document.querySelector('dialog[open]'))A.ui.modal.close();
    if(entry && entry.owner===routeOwner(ctx)&&entry.lead)state(ctx).ui.lead=entry.lead;
    ctx.rerender();
    if(entry?.scroll!=null)window.scrollTo(0,entry.scroll);
  });
  function previewScreens(ctx){
    var options=[['lead-gen','Lead Gen form'],...screens];
    if(may(state(ctx),'admin'))options.push(['users','Users','users']);
    return options;
  }
  function pickScreen(ctx, screen) {
    if (!previewScreens(ctx).some(function(item){return item[0]===screen;})) return;
    if (screen==='lead-gen') {
      ctx.nav.setView('app',{surface:'lead-gen',jpScreen:null,screen:null,id:null,screenPreview:null,submitted:null});
      window.scrollTo(0,0);
      return;
    }
    if (screen==='login' || currentAccount(state(ctx))) return go(ctx,screen);
    go(ctx,screen,null,{preview:true});
  }
  function currentScreen(ctx) {
    if (ctx.params.surface==='lead-gen') return 'lead-gen';
    var screen = ctx.params.jpScreen;
    if (screen === 'login' || screen === 'signup') return 'login';
    if (screen === 'users') return may(state(ctx),'admin') ? 'users' : currentAccount(state(ctx)) ? 'dashboard' : 'login';
    if (!mayView(ctx, state(ctx))) return 'login';
    return screens.some(function (row) { return row[0] === screen; }) ||
      ['lead','profile','scope','review-detail'].includes(screen) ? screen : 'login';
  }
  function scenarioRule(s,l){var row=japanRules[l.scenario]||japanRules.S1;
    var defaults={base:row[0],threshold:row[1],days:japanScoring(s)?row[2]:1,limit:japanScoring(s)?row[3]:s.rules.limit,policy:'template'};
    return Object.assign(defaults,s.rules.scenarios?.[l.scenario]);}
  function journeySends(l){return Math.max(0,l.sent-(l.journeyStartSent||0));}
  function contactLimit(s,l){var limit=scenarioRule(s,l).limit;return l.scenario==='S6'?Math.min(1,limit):limit;}
  function cadenceDue(s,l){
    if(l.stage!=='Contacted')return null;
    var last=l.messages.filter(function(m){return m.status!=='Stopped';}).at(-1);
    if(last?.status!=='Sent'||l.advisor||scoreHold(l)||l.score>=thresholdFor(s,l)||blocked(s,l))return null;
    var at=Date.parse(last.sentAt);
    return Number.isFinite(at)?at+scenarioRule(s,l).days*86400000:null;
  }
  function scenarioSettings(s){
    return panel('Scenario rules',h`<div class="jp-list">${scenarios.map(function(sc){
      var sample={scenario:sc[0]},r=scenarioRule(s,sample);
      return h`<details class="jp-supporting"><summary>${sc[0]} · ${sc[1]} · ${r.days} days between emails · maximum ${contactLimit(s,sample)}</summary>
        ${form('scenario-rules',h`<input type="hidden" name="scenario" value="${sc[0]}">${field('Days between emails','days',r.days,'number',true)}
        ${field('Maximum emails','limit',contactLimit(s,sample),'number',true)}
        ${japanScoring(s)?h`${field('Persona baseline','base',r.base,'number',true)}${field('Handoff threshold','threshold',r.threshold,'number',true)}`:''}
        ${select('Draft preparation','policy',[['template','Use a matching template when available'],['compose','Prepare new copy']],r.policy)}`,'Save scenario rules')}</details>`;
    })}</div>`);
  }
  function leadJourney(ctx,s,l,when){
    var gate=pendingGate(l), due=cadenceDue(s,l), at=Date.parse(workflowTime(ctx,l));
    var pending=l.messages.at(-1), brief=s.journeys.filter(function(j){return j.lead===l.id;}).at(-1);
    return panel('Lead journey',h`<div class="jp-journey-checkpoint">
      <ol class="jp-journey-events"><li><strong>Enquiry received</strong><span>${l.source} · ${leadIdentifier(l)}</span></li>
      <li><strong>Identity and contact permission</strong><span>${permissionHold(l,['S6','S7'].includes(l.scenario)&&!l.email?'consultation':'marketing')||'Identity and permission confirmed'}</span></li>
      <li><strong>Persona and intent</strong><span>${l.scenario} · ${scenarios.find(function(sc){return sc[0]===l.scenario;})?.[1]} · ${l.personaReviewed?'Confirmed':gate==='G2'?'Awaiting G2 review':'Proposed'} · ${l.needs}</span></li>
      ${l.scenario==='S4'?h`<li><strong>Revival review · G3</strong><span>${l.revivalApproved?'Approved':gate==='G3'?'Awaiting reviewer':'Check eligibility before restart'}</span></li>`:''}
      ${l.messages.map(function(m,i){return h`<li><strong>Email ${m.emailNumber||i+1} · ${m.status}</strong><span>${messageView(l,m).subject} · ${m.origin||'Imported message'}${m.templateId?' · revision '+m.templateRevision:''}${m.status==='Draft'?' · requires G1 review':''}${m.sentAt?' · '+when(m.sentAt):''}</span>
        ${m.review?h`<span>G1 · ${m.review.decision} · ${m.review.by} · ${when(m.review.at)}</span>`:''}
        ${m.lastScore?h`<span>Latest score after this email · ${m.lastScore.value} · ${m.lastScore.source}</span>`:''}
        ${m.scoreAtDelivery!=null?h`<span>Score at delivery ${m.scoreAtDelivery} · threshold ${m.thresholdAtDelivery}</span>`:''}</li>`;})}
      <li aria-current="step"><strong>${gate?gate+' · ':''}${l.stage}</strong><span>${japanScoring(s)?'Engagement score':'Supplied score'} ${l.score??'missing'} · handoff threshold ${thresholdFor(s,l)}${l.scoreSource?' · '+l.scoreSource:''}</span>
      ${due!==null?h`<span>Email ${journeySends(l)+1} due ${when(due)} · ${scenarioRule(s,l).days} days after delivery</span>`:''}
      ${l.advisor?h`<span>Advisor · ${people.find(function(p){return p.id===l.advisor;})?.name||l.advisor}</span>`:''}</li></ol>
      ${due!==null?h`<div class="jp-row jp-wrap">${at<due?btn('Advance demo clock to due time','advance-cadence',{id:l.id}):''}${btn('Prepare email '+(journeySends(l)+1),'cadence',{id:l.id,primary:true,disabled:at<due})}</div>`:''}
      ${l.stage==='New'&&!pending?btn('Run persona and intent checks','run',{id:l.id,primary:true}):''}
      ${l.relationship==='Existing customer'||l.stage==='Customer'?h`<div class="jp-customer-case"><strong>Existing customer · ${brief?brief.kind:'Identify the opportunity'}</strong><p>${brief?brief.note:l.needs}</p>${brief?h`<p>${brief.outcome==='Complete'?brief.result:brief.advisor?'Handed to '+(people.find(function(p){return p.id===brief.advisor;})?.name||brief.advisor):'Advisor brief awaiting a G4 decision'}</p>`:''}${link('Customer needs & advisor brief','customers',l.id)}</div>`:''}
    </div>`);
  }
  function permissionHold(l,purpose){if(!l.identity||l.stage==='Merged')return 'Identity must be resolved first.';if(purpose!=='consultation'&&!l.email)return 'An email address is required for email contact.';if(purpose!=='consultation'&&!/^[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+$/.test(l.email))return 'The recipient email address is malformed.';if(l.suppressed)return 'Delivery is suppressed after a bounce; resolve the contact details first.';if(purpose==='consultation')return l.consultationConsent&&l.phone?'':'No evidenced permission for an advisor callback.';return !l.consent||!l.purposes.includes(purpose||'marketing')?'No current permission for this purpose and channel.':'';}
  function blocked(s,l,purpose){return permissionHold(l,purpose)||(journeySends(l)>=contactLimit(s,l)?'The configured message limit has been reached.':'');}
  var revivalSegments = {P1:'Brand interest',P2:'Product simulation',P3:'Consultation interest'};
  function revivalEligibility(s,l,at,segment) {
    var signals=(l.events||[]).filter(function(e){return !e.beforeIntake && ['open','click','email_opened','email_clicked','consultation_booked','page_view','product_simulation'].includes(e.type) && Number.isFinite(Date.parse(e.at));});
    var last=signals.reduce(function(latest,e){return !latest||Date.parse(e.at)>Date.parse(latest)?e.at:latest;},l.lastActiveAt||l.last_active_at||null);
    var intake=l.sourceData?.COMMIT_TIME || l.intakeAt;
    var since=last || (intake && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(intake)?intake.replace(' ','T')+'+09:00':intake);
    var days=Math.floor((Date.parse(at)-Date.parse(since))/86400000);
    var supplied=segment ?? l.revivalSegment ?? (l.id==='JP-1004'?'P2':'');
    var cutoff=s.rules.dormancyDays??180;
    var recentlyRevived=['Dormant','Not ready','Declined','Revival review'].includes(l.stage)&&Date.parse(at)-Date.parse(l.lastRevivalAt)<cutoff*86400000;
    var reason=permissionHold(l,'marketing') || (!contactLimit(s,{scenario:'S4'})?'The S4 contact limit is zero.':'') || (recentlyRevived?'The revival inactivity interval has not elapsed.':'') || (l.advisor||l.consultationBooked||['face_to_face','web_to_call','seminar'].includes(l.enquiryType)||signals.some(function(e){return e.type==='consultation_booked';})?'An advisor or consultation is already active.':'') ||
      (l.cooldownFlag || l.cooldown_flag?'A contact cooldown is active.':'') ||
      (l.followUpDate && new Date(at).toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'})<l.followUpDate?'The agreed follow-up date has not arrived.':'') ||
      (!Number.isFinite(days)?'Last customer activity or an intake timestamp is required.':days<cutoff?'The '+cutoff+'-day sample inactivity interval has not elapsed.':'') ||
      (!Object.hasOwn(revivalSegments,supplied)?'A supplied revival segment is required.':'');
    return {segment:supplied,days:days,since:since,basis:last?'Last customer activity':'Quote intake fallback',reason:reason};
  }
  function revivalFacts(s,l,at) {
    var e=revivalEligibility(s,l,at);
    return h`<div class="jp-revival-facts" data-tour="revival-evidence"><dl class="jp-dl"><div><dt>${e.basis}</dt><dd>${e.since?e.since.slice(0,10):'Missing'}</dd></div><div><dt>Inactivity · sample minimum ${s.rules.dormancyDays??180} days</dt><dd>${Number.isFinite(e.days)?e.days+' days':'Unknown'}</dd></div><div><dt>Supplied segment${l.id==='JP-1004'?' · sample fixture':''}</dt><dd>${e.segment?e.segment+' · '+revivalSegments[e.segment]:'Awaiting segment'}</dd></div><div><dt>Email permission</dt><dd>${permissionHold(l,'marketing')||'Marketing · '+l.consentSource}</dd></div><div><dt>Engagement score</dt><dd>${l.score??'Missing'} · ${l.scoreSource}</dd></div></dl><p>${e.reason||'Eligible for G3 review under the sample contact rules.'}</p></div>`;
  }
  function quiet(r){return r.quietStart>r.quietEnd?r.now>=r.quietStart||r.now<r.quietEnd:r.now>=r.quietStart&&r.now<r.quietEnd;}
  function stopMessages(l){l.messages.forEach(function(m){if(['Draft','Approved','Scheduled','Held','Failed'].includes(m.status)){m.status='Stopped';m.approved=false;}});}
  function scoreHold(l){
    if(l.pendingScore)return 'The supplied result is awaiting source verification.';
    if(l.scoreStatus==='disputed')return 'The supplied score is disputed. Await a verified source update.';
    return l.score==null?'A supplied score is required from the source system.':'';
  }
  function reviewSnapshot(s,l){return [l.score,l.sent,thresholdFor(s,l)].join('/');}
  function routePriority(s,l){
    if(scoreHold(l))return 'Awaiting score';
    var cutoff=thresholdFor(s,l);
    if(l.score>=cutoff||(!japanScoring(s)&&l.scenario==='S6')||l.events.some(function(e){return e.type==='consultation_booked';}))return 'Handoff review';
    if(japanScoring(s)&&l.score>=Number((cutoff-.10).toFixed(4))&&l.lastEdgeHold!==reviewSnapshot(s,l))return 'Score review';
    return journeySends(l)>=contactLimit(s,l)?'Dormant':'Contacted';
  }
  function routeAfterContact(s,l){
    l.stage=routePriority(s,l);
    l.dormantAtContactLimit=l.stage==='Dormant';
  }
  function recheckQueued(s,l){
    if(!['New','Contacted','Scheduled','Held','Content review','Delivery failed','Score review'].includes(l.stage))return;
    var denied=permissionHold(l,'marketing');
    if(denied){stopMessages(l);l.stage=l.identity?'Consent hold':'Identity review';return;}
    if(l.sent&&l.score!=null){
      var next=routePriority(s,l);
      if(['Handoff review','Score review'].includes(next)){stopMessages(l);l.stage=next;return;}
      if(l.stage==='Score review')l.stage=next;
    }
    if(journeySends(l)>=contactLimit(s,l)){stopMessages(l);l.stage='Dormant';l.dormantAtContactLimit=true;return;}
    l.messages.forEach(function(m){if(['Scheduled','Held'].includes(m.status)){
      m.status=quiet(s.rules)?'Held':'Scheduled';l.stage=m.status;
      m.scheduledFor=quiet(s.rules)?'Next permitted '+s.rules.quietEnd+' JST':'Today '+s.rules.now+' JST';
    }});
  }
  function run(ctx,l){var s=state(ctx);if(['Score review','Handoff review','Allocation hold','Dormant','Delivery hold','Merged','Closed','Customer','Advisor assigned','Application','Not ready','Declined','Withdrawn','Paused'].includes(l.stage))return;if(!l.identity){l.stage='Identity review';event(ctx,l,'A1','Possible duplicate: contact held for a human identity decision.');return;}var directConsult=['S6','S7'].includes(l.scenario)&&!l.email,reason=directConsult?permissionHold(l,'consultation'):blocked(s,l);if(reason){l.stage='Consent hold';event(ctx,l,'C1',reason);return;}if(!l.scenario){l.stage='Persona review';event(ctx,l,'A2','Age was not provided. Review the lead before choosing a journey.');return;}prepareScore(ctx,s,l);if(!directConsult&&scoreHold(l)){l.stage='Awaiting score';event(ctx,l,'A8',scoreHold(l));return;}if(['Dormant','Paused','Closed','Customer','Merged'].includes(l.stage))return;
    if(l.stage==='Revival review')return;
    if(l.stage==='Contacted'&&l.sent){routeAfterContact(s,l);return;}
    if(l.scenario==='S4'&&!l.revivalApproved){var eligibility=revivalEligibility(s,l,workflowTime(ctx));if(eligibility.reason){l.stage='Dormant';l.reason=eligibility.reason;event(ctx,l,'A10',eligibility.reason);return;}l.stage='Revival review';event(ctx,l,'A10','Dormant revival awaits G3 human campaign review.');return;}if(!l.personaReviewed){if(['S6','S7'].includes(l.scenario)||Number(l.personaConfidence==null?.55:l.personaConfidence)<.60){l.stage='Persona review';event(ctx,l,'A2','Proposed '+l.scenario+' from Japan survey rules. G2 review required.');return;}l.personaReviewed=true;event(ctx,l,'A2','High-confidence '+l.scenario+' classification accepted; G2 not required.');}
    if(!japanScoring(s)&&l.score!=null&&l.score>=thresholdFor(s,l)){
      stopMessages(l);l.stage='Handoff review';event(ctx,l,'A9','Supplied source score '+l.score+' meets the handoff threshold '+thresholdFor(s,l)+'.');return;
    }
    if(directConsult){l.stage='Handoff review';event(ctx,l,'A3 → A9','Consultation notes retained. No email captured: skip email and review the advisor handoff using evidenced callback permission.');return;}var m=l.messages[l.messages.length-1];if(!m||(l.scenario==='S4'&&l.revivalApproved&&['Sent','Stopped'].includes(m.status)&&l.newRevivalDraft)){m=journeyDraft(s,l,null);l.messages.push(m);delete l.newRevivalDraft;event(ctx,l,'A4 / A5','Email draft prepared using the campaign brief and approved product facts.');}
    if(!m.approved){if(m.status==='Stopped')m.status='Draft';l.stage='Content review';return;}if(m.status==='Sent'){routeAfterContact(s,l);event(ctx,l,'A8','Score '+l.score+' checked against threshold '+thresholdFor(s,l)+'.');return;}
    m.status=quiet(s.rules)?'Held':'Scheduled';m.scheduledFor=quiet(s.rules)?'Next permitted '+s.rules.quietEnd+' JST':'Today '+s.rules.now+' JST';l.stage=m.status;event(ctx,l,'A11',m.status==='Held'?'Quiet hours: hold until '+s.rules.quietEnd+' JST.':'Scheduled; consent and limits will be rechecked at release.');
  }
  function handoffCount(s, leads) {
    var ids = new Set(leads.map(function(l){return l.id;}));
    return leads.filter(function(l){return !!l.advisor;}).length +
      s.journeys.filter(function(j){return j.advisor && ids.has(j.lead);}).length;
  }
  function stats(s) {
    var leads = active(s);
    var activeStages = ['New','Awaiting score','Scheduled','Contacted','Advisor assigned','Application'];
    var open = leads.filter(function(l) {
      return !l.suppressed && activeStages.includes(l.stage);
    });
    return [
      ['Total Leads', leads.length, 'users', 'blue'],
      ['Active Leads', open.length, 'workflow', 'blue'],
      ['Awaiting review', pendingReviewCount(s), 'clipboard-check', 'violet'],
      ['Advisor handoffs', handoffCount(s,leads), 'hand-off', 'green'],
      ['Waiting for action',leads.filter(function(l){return l.stage==='Allocation hold'||(l.advisor&&!l.firstContact&&l.stage==='Advisor assigned');}).length,'clock','amber']
    ];
  }
  var metricExplanations=['Captured lead records','Leads with work in progress','Pending gate decisions','Lead and customer assignments','Waiting for allocation or first contact'];
  function kpis(s){return h`<div data-tour="dashboard-kpis" class="jp-kpis" tabindex="0" role="region" aria-label="Workspace metrics">${stats(s).map(function(k,i){return h`<article class="jp-kpi"><span class="jp-kpi-icon" data-tone="${k[3]}">${icon(k[2])}</span><span>${k[0]}</span><strong>${k[1].toLocaleString('en-US')}</strong><small>${metricExplanations[i]}</small></article>`;})}</div>`;}
  function leadSelect(ctx,label){var s=state(ctx),current=lead(ctx),rows=[current].concat(active(s).filter(function(l){return l.id!==current.id;}).slice(0,49));return h`<div class="jp-row jp-wrap"><label class="jp-field jp-lead-selector"><span>${label||'Lead'}</span><select data-action="jp-action" data-command="select-lead">${rows.map(function(l){return h`<option value="${l.id}"${l.id===current.id?A.util.raw(' selected'):''}>${l.name} / ${l.id} / ${l.stage}</option>`;})}</select></label>${link('Find another lead','leads')}</div>`;}

  function matchesLead(l,q){return [l.name,l.latin,l.email,l.phone,l.id,l.sourceKey,l.source,l.location,l.needs,l.scenario,l.stage,activeAgent(l),nodeLabel(activeAgent(l))].join(' ').toLowerCase().includes(q.toLowerCase());}
  function pageRows(ctx,rows,key){var s=state(ctx),size=25,wanted=ctx.params.id,index=rows.findIndex(function(row){return row.id===wanted||row.lead===wanted;});if(index>=0&&s.ui.focus!==key+'|'+wanted){s.ui.pages[key]=Math.floor(index/size);s.ui.focus=key+'|'+wanted;}var page=Math.max(0,Math.min(s.ui.pages[key]||0,Math.ceil(rows.length/size)-1));s.ui.pages[key]=page;return rows.slice(page*size,(page+1)*size);}
  function pager(ctx,rows,key){var page=state(ctx).ui.pages[key]||0,total=Math.ceil(rows.length/25);return h`<nav class="jp-pagination" aria-label="${key} pages"><span>${rows.length?Math.min(page*25+1,rows.length):0} - ${Math.min((page+1)*25,rows.length)} of ${rows.length} records</span><div><button class="jp-btn" data-action="jp-action" data-command="page" data-key="${key}" data-page="${page-1}"${page===0?A.util.raw(' disabled'):''}>Previous</button><button class="jp-btn" data-action="jp-action" data-command="page" data-key="${key}" data-page="${page+1}"${page+1>=total?A.util.raw(' disabled'):''}>Next</button></div></nav>`;}
  function leadResults(ctx,list){return h`${leadRows(ctx,pageRows(ctx,list,'leads'))}${pager(ctx,list,'leads')}`;}
  function leadRows(ctx,list){
    var s=state(ctx), selectable=ctx.params.jpScreen==='leads'&&may(s,'operate'), selected=s.ui.batchSelection||[];
    if(!list.length)return empty('No leads match these filters.');
    return h`<div class="jp-lead-grid jp-register jp-source-register${selectable?' is-selectable':''}"><div class="jp-register-head" aria-hidden="true">
      ${['Lead','Scenario','Persona','Current step','Score','Status','Added',''].map(function(label){return h`<span>${label}</span>`;})}</div>
      ${list.map(function(l){
        var persona=scenarios.find(function(sc){return sc[0]===l.scenario;});
        var at=l.intakeAt||l.sourceData?.COMMIT_TIME||l.history.find(function(e){return e.agent==='A0';})?.at;
        return h`<div class="jp-selectable-lead">${selectable?h`<input type="checkbox" data-register-select="${l.id}" aria-label="Select ${l.name}, ${l.id}"${selected.includes(l.id)?A.util.raw(' checked'):''}>`:''}<button class="jp-lead-card jp-register-row" type="button" data-action="jp-go" data-screen="lead" data-id="${l.id}">
          <span class="jp-person-cell"><strong>${l.name}</strong><small>${leadIdentifier(l)} · ${l.email||l.phone||l.source}</small></span>
          <span class="jp-scenario-cell">${l.scenario}</span><span class="jp-persona-cell">${persona?.[1]||'Under review'}</span>
          <span class="jp-step-cell">${nodeLabel(activeAgent(l))}</span><span class="jp-score-cell">${l.score??'—'}</span>
          <span class="jp-status-cell">${tag(l.stage,tone(l.stage))}</span><span class="jp-date-cell">${at?at.slice(0,10):'—'}</span>
          ${icon('chevron-right',16)}</button></div>`;
      })}</div>`;
  }
  function timeline(rows,plainNames){return rows.length?h`<ol class="jp-timeline">${rows.slice(0,30).map(function(r){return h`<li><span class="jp-timeline-dot">${icon('check',12)}</span><div><strong>${plainNames?nodeLabel(r.agent):r.agent}${r.actor?' · '+r.actor.name:''}</strong><p>${r.text}</p><time>${new Date(r.at).toLocaleString('en-GB',{timeZone:'Asia/Tokyo',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})} JST</time></div></li>`;})}</ol>`:empty('No additional activity yet. Run a workflow or record a review.');}
  var pages={};
  pages.scope=function(ctx){return h`${head('Lead Management scope','The existing lead workflow plus the 14 lead management capabilities in scope.',link('Explore agent execution','agents',null,true))}${panel('What this application does',h`<p>Capture a quote, consultation or referred enquiry; retain its source and introducing agent; resolve the person and permission; run the S1–S7 journeys with the G1–G5 human gates; allocate an eligible advisor; then track the application and actual policy outcome. Non-converted leads return to an agreed follow-up path. Existing customers enter purpose-permitted servicing journeys.</p><div class="jp-scope-boundary"><strong>Existing prototype capabilities</strong><span>A1 identity, A2 persona, A3 intent, A4 strategy, A5 writer, A6 send, A8 priority route, A9 briefing, A10 dormancy and A11 cadence; all four human gates.</span><strong>Lead management additions</strong><span>Acquisition briefs, dynamic capture, source attribution, duplicate review, evidenced consent, eligible advisor allocation, SLA tracking, applications, separate policy sales, customer journeys and reconciled reporting.</span><strong>Agreed score and outcome rules</strong><span>The supplied score is consumed unchanged. The routing threshold determines whether a scored lead proceeds to advisor handoff. G4 acceptance records an advisor handoff; a policy sale requires a separate application outcome.</span></div>`)}${panel('Connected agent & human-gate flow',connectedGraph())}${panel('All Japan review gates',gateCards(),link('Review queue','reviews'))}${panel('Lead management scope · 14 capabilities',h`<div class="jp-scope-grid">${scope.map(function(item){return h`<article class="jp-scope-card" data-scope="${item[0]}"><span class="jp-scope-number">${item[0]}</span><h3>${item[1]}</h3><p>${item[2]}</p><small>${item[4]}</small>${link('Explore this capability',item[3])}</article>`;})}</div>`)}${panel('Japan scenario paths',h`<div class="jp-scenario-paths"><article><h3>S1–S3 / S5 · prospect nurturing</h3><p>A1 → A2 → G2 when uncertain → A4 → A5 → G1 → A6 → A3 → A8. Continue through A11 follow-up or A10 dormancy below the threshold, or A9 / G4 advisor handoff when eligible.</p></article><article><h3>S4 · dormant revival</h3><p>A10 checks eligibility → G3 approves the revival → A1 / A2 restart the permitted nurturing loop. Suppressed or ineligible leads stay dormant.</p></article><article><h3>S6 · face-to-face consultation</h3><p>A1 → A2 → mandatory G2 → A3 reads enquiry notes → one reviewed email through A4 / A5 / G1 / A6 → A9 → G4.</p></article><article><h3>S7 · web-to-call / seminar</h3><p>A1 → A2 → mandatory G2 → A3. With permitted email, use the reviewed email path before handoff. Otherwise route to a human handoff review without inventing email permission.</p></article></div>`)}`;};
  pages.login=function(ctx){return h`<div class="jp-auth" data-theme="${currentTheme(state(ctx))}"><section class="jp-auth-story" data-context-help="off">
    <div class="jp-brand"><img src="assets/images/japan/brand.png" alt=""><strong>Lead Management<small>AI Agents Platform</small></strong></div>
    <div><h1>Smarter leads. <span>Stronger relationships.</span></h1><p>Understand the customer, review the opportunity and give the advisor a clear next action.</p>
    <ol class="jp-auth-path" aria-label="Lead management workflow">${[['shield-check','Customer insight','See the enquiry, permission and opportunity together.'],['workflow','Reviewed engagement','Review the proposed message before contact.'],['hand-off','Advisor handoff','Connect the customer with an eligible advisor.']].map(function(row){return h`<li><span>${icon(row[0],20)}</span><div><strong>${row[1]}</strong><small>${row[2]}</small></div></li>`;})}</ol></div></section>
    <section class="jp-auth-form">${languageControl()}<button type="button" class="jp-auth-theme" data-action="jp-action" data-command="theme" aria-label="Toggle theme">${icon(currentTheme(state(ctx))==='dark'?'sun':'moon',18)}</button><div data-tour="jp-auth-controls"><img class="jp-auth-mark" src="assets/images/japan/brand.png" alt="MetLife"><h2>${uiLabel('Welcome back!')}</h2><p>Sign in with your workspace account.</p>${form('login',h`${field('Email address','email',rememberedEmail||'advisor@example.test','email',true)}${field('Password','password','','password',true)}<div class="jp-row jp-wrap jp-span"><label class="jp-check"><input type="checkbox" name="remember"${rememberedEmail?A.util.raw(' checked'):''}> Remember my email</label>${btn('Show password','password',{ghost:true})}${btn('Forgot password?','demo-password-help',{ghost:true})}</div>`,'Sign in')}<details class="jp-demo"><summary>Demo accounts</summary><p>Demo password · Demo123!</p><ul>${demoAccounts.map(function(account){return h`<li>${account.role} · ${account.email}${account===assignedReviewer?' · assigned reviewer':''}</li>`;})}</ul></details><p data-tour="jp-account-access">Need an account? Contact your workspace admin.</p></div></section></div>`;}
  function leadSourceChart(leads) {
    if (!leads.length) return empty('Capture an enquiry to see where leads come from.');
    var counts = new Map();
    leads.forEach(function(l){
      var source=l.source||'Source not recorded';
      counts.set(source,(counts.get(source)||0)+1);
    });
    var sources=Array.from(counts).sort(function(a,b){return b[1]-a[1]||a[0].localeCompare(b[0]);});
    return h`<ul class="jp-source-chart">${sources.map(function(row){
      return h`<li><span>${row[0]}</span><meter min="0" max="${leads.length}" value="${row[1]}" aria-hidden="true"></meter><strong>${row[1].toLocaleString('en-US')}</strong></li>`;
    })}</ul>`;
  }

  function recentlyWorked(leads,events) {
    var byId=new Map(leads.map(function(l){return [l.id,l];})), rows=[];
    for (var e of events) {
      var l=byId.get(e.lead);
      if (!l) continue;
      rows.push(l);
      byId.delete(l.id);
      if (rows.length===5) break;
    }
    if (!rows.length) return empty('Leads appear here when work is recorded on them.');
    return h`<table class="jp-worked-leads"><thead><tr><th scope="col">Lead</th><th scope="col">Source</th><th scope="col">Current stage</th></tr></thead><tbody>${rows.map(function(l){
      return h`<tr><td><button type="button" data-action="jp-go" data-screen="lead" data-id="${l.id}">${l.name}</button><small>${l.id}</small></td><td>${l.source||'Unrecorded'}</td><td>${tag(l.stage,tone(l.stage))}</td></tr>`;
    })}</tbody></table>`;
  }

  function dashboardDistributions(leads,period){
    var totals=new Map(),segments=new Map(),latest='';
    leads.forEach(function(l){
      var raw=l.intakeAt||l.sourceData?.COMMIT_TIME;
      var day=raw?.includes('T')&&Number.isFinite(Date.parse(raw))?new Date(raw).toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'}):raw?.slice(0,10);
      if(day && /^\d{4}-\d{2}-\d{2}$/.test(day)&&Number.isFinite(Date.parse(day))){
        totals.set(day,(totals.get(day)||0)+1);if(day>latest)latest=day;
      }
      var key=l.scenario||'Unclassified';segments.set(key,(segments.get(key)||0)+1);
    });
    var days=latest?Array.from({length:period},function(_,i){
      var date=new Date(Date.parse(latest+'T00:00:00Z')-(period-1-i)*86400000).toISOString().slice(0,10);
      return [date,totals.get(date)||0];
    }):[];
    var max=Math.max(1,...days.map(function(d){return d[1];}));
    var daily=days.length?h`<p class="jp-muted">${period} days ending ${latest} · JST · recorded intake dates</p>
      <div class="jp-intake-chart" aria-label="Daily intake counts">${days.map(function(d){return h`<div title="${d[0]} · ${d[1]} leads"><small>${d[1]}</small><i style="height:${4+64*d[1]/max}px"></i><span>${d[0].slice(-2)}</span></div>`;})}</div>`:empty('No dated intake records.');
    var grouped=Array.from(segments.entries()).sort(function(a,b){return a[0].localeCompare(b[0]);});
    return h`${panel('New leads by day',h`${daily}<details class="jp-supporting"><summary>Daily totals</summary>${opsTable(['Date · JST','New leads'],days,'Daily totals')}</details>`,choiceControl('chart-days','Days to show',['7','14','30'],period))}${panel('Lead segment overview',h`<ul class="jp-segment-list">
      ${grouped.map(function(item){return h`<li><span>${item[0]}</span><meter min="0" max="${leads.length}" value="${item[1]}" aria-label="${item[0]} leads"></meter><strong>${item[1].toLocaleString('en-US')}</strong></li>`;})}</ul>${leads.length?'':empty('No scenarios have been recorded.')}`)}`;
  }

  pages.dashboard=function(ctx){
    var s=state(ctx), leads=active(s);
    var stages=[
      ['Captured',leads.length,'users'],
      ['Permission confirmed',leads.filter(function(l){return l.consent||l.consultationConsent;}).length,'shield-check'],
      ['Advisor assigned',leads.filter(function(l){return l.advisor;}).length,'hand-off'],
      ['Policy sales',s.applications.filter(function(a){return a.outcome==='Sale';}).length,'target']
    ];
    var journey=h`<ol class="jp-stage-counts" data-tour="dashboard-journey">${stages.map(function(stage){
      return h`<li><i aria-hidden="true">${icon(stage[2],18)}</i><span>${stage[0]}</span><strong>${stage[1].toLocaleString('en-US')}</strong></li>`;
    })}</ol>`;
    var today=new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'}),onDay=function(date){
      return date && Number.isFinite(Date.parse(date)) && new Date(date).toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'})===today;
    };
    var intakeToday=leads.filter(function(l){return onDay(l.intakeAt||l.history.find(function(e){return e.agent==='A0';})?.at);}).length;
    var revivalToday=s.events.filter(function(e){return e.agent==='A10'&&onDay(e.at);}).length;
    var backlog=leads.filter(function(l){return l.stage==='Revival review';}).length+s.campaigns.filter(function(c){return c.status==='Review';}).length;
    var daily=h`<div class="jp-daily-stats">${[['New leads today',intakeToday,'users'],['Revival checks today',revivalToday,'refresh'],['Campaign approval · G3',backlog,'approvals']].map(function(item){return h`<div><i>${icon(item[2],16)}</i><span><small>${item[0]}</small><strong>${item[1]}</strong></span></div>`;})}</div>`;
    return h`${head('Workspace overview','',link('Capture enquiry','capture',null,true))}${kpis(s)}${daily}
      <div class="jp-dashboard-grid">
        ${panel('Sales pipeline',journey,link('Open review queue','reviews'))}
        ${dashboardDistributions(leads,Number(s.ui.chartDays||14))}
        ${dashboardOperations(leads)}
        ${panel('Lead sources',leadSourceChart(leads))}
        ${panel('Recently worked leads',recentlyWorked(leads,s.events),link('All leads','leads'))}
        ${panel('Recent activity',timeline(s.events.slice(0,4),true),link('All activity','activity'))}
      </div>`;
  };
  var enquiryTypes=[['quote','Quote'],['face_to_face','Face-to-face consultation'],['web_to_call','Callback'],['seminar','Seminar']];
  var intakeSources=['Newsletter','Quote form','Consultation form','Campaign','Advisor referral'];
  pages.capture=function(ctx){
    var sample=(state(ctx).s1Replay||state(ctx).youngTour)?A.japanS1Tour.enquiry:{};
    var body=h`<section class="jp-intake-section" aria-labelledby="intake-request">
      <h2 id="intake-request">Enquiry details</h2>
      <div class="jp-intake-fields">
        ${select('Enquiry type','type',enquiryTypes,'quote')}
        ${select('Product interest','product',['Life','Savings'],'Life')}
        ${area('Reason for enquiry','needs',sample.needs||'',true)}
        ${select('Source channel','source',intakeSources,'Quote form')}
        ${field('Introducing agent','referral','AG-JP-002',null,true)}
        <datalist id="jp-sharing-agents">${Object.entries(sharingAgents).map(function([code,id]){return h`<option value="${code}">${people.find(function(p){return p.id===id;})?.name}</option>`;})}</datalist>
      </div></section>
    <section class="jp-intake-section" aria-labelledby="intake-contact">
      <h2 id="intake-contact">Contact details</h2>
      <div class="jp-intake-fields">
        <div class="jp-span">${field('Full name','name',sample.name||'',null,true)}</div>
        ${field('Email address','email',sample.email||'','email',true)}
        ${field('Phone number','phone',sample.phone||'','tel',true)}
        ${select('Location','location',['Tokyo','Osaka','Nagoya'],'Tokyo')}
        ${select('Advisor language','language',['English'],'English')}${select('Email language','emailLanguage',['Japanese','English'],japanScoring(state(ctx))?'Japanese':'English')}
      </div></section>
    <section class="jp-intake-section jp-quote-only" aria-labelledby="intake-quote">
      <h2 id="intake-quote">Quote details</h2>
      <div class="jp-intake-fields">
        ${field('Age','age',28,'number',true)}
        ${select('Buying stage','ans3',[['A','Ready to buy'],['B','Comparing products'],['C','Exploring']],'C')}
        ${select('Recent life event','ans4',['No','Yes'],'No')}
      </div></section>
    <section class="jp-intake-section" aria-labelledby="intake-permission">
      <h2 id="intake-permission">Permission to contact</h2>
      <div class="jp-intake-permissions">
        <label class="jp-check jp-consultation-only" hidden><input type="checkbox" name="consultationConsent" disabled><span>The person requested an advisor callback about this enquiry.</span></label>
        <label class="jp-check"><input type="checkbox" name="consent"><span>The person agreed to receive emails about this enquiry and marketing offers.</span></label>
      </div></section>`;
    var canGenerate=!A.tour.isGuidedStep(ctx) && may(state(ctx),'operate');
    var demoButton=canGenerate?h`<button type="button" class="jp-btn" data-action="jp-action" data-command="toggle-demo-generator"
      aria-controls="jp-demo-generator" aria-expanded="false">Create demo leads</button>`:'';
    return h`<div class="jp-intake-sheet" data-context-help="off">
      ${head('New enquiry','* Required fields',demoButton)}
      ${canGenerate?h`<div id="jp-demo-generator" class="jp-intake-demo" hidden>
        <p>Generate sample enquiries for one scenario. You can open each lead in the simulator.</p>
        ${form('scenario-demo',h`<div class="jp-intake-fields">
          ${select('Scenario','scenario',scenarioChoices,'S1')}
          ${select('Number of leads','count',Array.from({length:10},function(_,i){return String(i+1);}),'1')}
        </div>`,'Generate leads')}
      </div>`:''}
      ${form('capture',body,'Create lead')}
    </div>`;
  };
  var leadGenFields = {
    location:'Location', gender:'Gender', product:'Product interest', needs:'Reason for enquiry',
    dob:'DOB', ans3:'Buying stage', ans4:'Recent life event',
    consultationConsent:'Advisor callback permission', consent:'Email and marketing permission'
  };
  var leadGenOptions = {
    location:['Tokyo','Osaka','Nagoya'],
    gender:['Woman','Man','Non-binary','Prefer not to say']
  };
  function leadGenConfigKey(ctx) {
    var project = new URLSearchParams(ctx.params.aiaeReview).get('sys') || ctx.sys.id;
    return 'metlife.lead-gen-config.'+project;
  }
  function leadGenConfig(ctx) {
    var defaults = {fields:[], gender:[], location:[], source:'Quote form', bannerCode:''};
    try {
      var saved = {...defaults,...JSON.parse(localStorage.getItem(leadGenConfigKey(ctx)))};
      saved.fields = saved.fields.filter(function (name) { return Object.hasOwn(leadGenFields,name); });
      return saved;
    }
    catch (_) { return defaults; }
  }
  function leadGenChoice(group,label,value,checked) {
    return h`<label><input type="checkbox" name="${group}" value="${value}"${checked?A.util.raw(' checked'):''}> ${label}</label>`;
  }
  function leadGenConfiguration(config) {
    return h`<aside class="jp-lead-config" id="lead-gen-configuration" aria-labelledby="lead-gen-config-title">
      <header><h2 id="lead-gen-config-title">Form configuration</h2><p>Choose what customers see. The preview updates as you make changes.</p><a class="jp-lead-config-jump" href="#main">Back to form</a></header>
      <form data-lead-gen-config>
        <fieldset><legend>Available fields</legend><p>Full name, email and phone are included for follow-up. Select any other fields to add them to the form.</p>
          <div class="jp-lead-config-options">${Object.entries(leadGenFields).map(function([key,label]){
            return leadGenChoice('fields',label,key,config.fields.includes(key));
          })}</div>
        </fieldset>
        <fieldset data-lead-gen-options="gender"><legend>Gender options</legend><div class="jp-lead-config-options">${leadGenOptions.gender.map(function(option){
          return leadGenChoice('gender',option,option,config.gender.includes(option));
        })}</div></fieldset>
        <fieldset data-lead-gen-options="location"><legend>Location options</legend><div class="jp-lead-config-options">${leadGenOptions.location.map(function(option){
          return leadGenChoice('location',option,option,config.location.includes(option));
        })}</div></fieldset>
          <fieldset><legend>Hidden integration fields</legend><p>Sent to Lead Management with each enquiry.</p>
          ${select('Source channel','source',intakeSources,config.source)}
          <div class="jp-field"><label for="jp-lead-banner">Campaign code (optional)</label>
            <input id="jp-lead-banner" name="bannerCode" maxlength="64" value="${config.bannerCode}" placeholder="e.g. BN-0412">
          </div>
        </fieldset>
      </form>
    </aside>`;
  }
  function leadGenForm(ctx,config,draft) {
    function included(name) { return config.fields.includes(name); }
    function choices(name,label) { return select(label,name,[['','Select an option'],...config[name]],draft[name]); }
    var hasEnquiryFields = ['product','needs','dob','ans3','ans4'].some(included);
    return form('capture',h`
      <input type="hidden" name="source" value="${config.source}">
      ${config.bannerCode.trim()?h`<input type="hidden" name="bannerCode" value="${config.bannerCode.trim()}">`:''}
      <input type="hidden" name="emailLanguage" value="${japanScoring(state(ctx))?'Japanese':'English'}">
      <section class="jp-intake-section" aria-labelledby="intake-contact">
        <h2 id="intake-contact">Your details</h2>
        <div class="jp-intake-fields">
          <div class="jp-span">${field('Full name','name',draft.name,null,true)}</div>
          ${field('Email address','email',draft.email,'email',true)}
          ${field('Phone number','phone',draft.phone,'tel',true)}
          ${included('location')?choices('location','Location'):''}
          ${included('gender')?choices('gender','Gender (optional)'):''}
        </div>
      </section>
      ${hasEnquiryFields?h`<section class="jp-intake-section" aria-labelledby="intake-request">
        <h2 id="intake-request">Your enquiry</h2>
        <div class="jp-intake-fields">
          ${included('product')?select('Product interest','product',[['','Select an option'],'Life','Savings'],draft.product||''):''}
          ${included('needs')?area('What would you like to discuss?','needs',draft.needs,false):''}
          ${included('dob')?field('DOB','dob',draft.dob,'date',false):''}
          ${included('ans3')?select('Buying stage','ans3',[['','Select an option'],['A','Ready to buy'],['B','Comparing products'],['C','Exploring']],draft.ans3||''):''}
          ${included('ans4')?select('Recent life event','ans4',[['','Select an option'],'No','Yes'],draft.ans4||''):''}
        </div>
      </section>`:''}
      ${included('consultationConsent')||included('consent')?h`<section class="jp-intake-section" aria-labelledby="intake-permission">
        <h2 id="intake-permission">Contact preferences</h2>
        <div class="jp-intake-permissions">
          ${included('consultationConsent')?h`<label class="jp-check"><input type="checkbox" name="consultationConsent"${draft.consultationConsent?A.util.raw(' checked'):''}> <span>I would like an advisor to call me about this enquiry.</span></label>`:''}
          ${included('consent')?h`<label class="jp-check"><input type="checkbox" name="consent"${draft.consent?A.util.raw(' checked'):''}> <span>I agree to receive emails about this enquiry and marketing offers.</span></label>`:''}
        </div>
      </section>`:''}`,'Submit enquiry');
  }
  function renderLeadGen(ctx) {
    var config = leadGenConfig(ctx), submitted = ctx.params.submitted === '1';
    return h`<div class="jp-product"><div class="jp-content jp-lead-gen">
      <main id="main" class="jp-intake-sheet" data-context-help="off">
        <header class="jp-lead-form-header">
          <div class="jp-lead-form-brand"><img src="assets/images/metlife-logo.svg" alt="" width="28" height="30">MetLife</div>
          <a class="jp-lead-config-jump" href="#lead-gen-configuration">Configure form</a>
          <h1 id="main-title" tabindex="-1">${submitted?'Enquiry submitted':'How can we help you?'}</h1>
          <p>${submitted?'Thank you for sending your enquiry.':'Tell us what you’re looking for and how we can reach you.'}</p>
        </header>
        ${submitted?h`<a class="jp-btn" href="${ctx.nav.href('prototype',{sys:ctx.sys.id,surface:'lead-gen',aiaeReview:ctx.params.aiaeReview})}">Start a new enquiry</a>`:h`<div data-lead-gen-preview>${leadGenForm(ctx,config,{})}</div>`}
      </main>
      ${leadGenConfiguration(config)}
    </div></div>`;
  }
  function mountLeadGen(ctx) {
    var settings = document.querySelector('[data-lead-gen-config]');
    var preview = document.querySelector('[data-lead-gen-preview]');
    function syncOptions(config) {
      Object.keys(leadGenOptions).forEach(function(name){
        var group = settings.querySelector('[data-lead-gen-options="'+name+'"]');
        group.hidden = !config.fields.includes(name);
      });
    }
    syncOptions(leadGenConfig(ctx));
    settings.oninput=function(){
      var values = new FormData(settings);
      var config = {fields:values.getAll('fields'),source:values.get('source'),bannerCode:values.get('bannerCode')};
      Object.keys(leadGenOptions).forEach(function(name){
        config[name] = Array.from(settings.querySelectorAll('input[name="'+name+'"]:checked'),input=>input.value);
      });
      try { localStorage.setItem(leadGenConfigKey(ctx),JSON.stringify(config)); } catch (_) {}
      syncOptions(config);
      if(!preview)return;
      var draft = Object.fromEntries(Array.from(preview.querySelector('form').elements)
        .filter(el=>el.name && el.type!=='hidden').map(el=>[el.name,el.type==='checkbox'?el.checked:el.value]));
      preview.innerHTML=String(leadGenForm(ctx,config,draft));
    };
    settings.onsubmit=function(event){event.preventDefault();};
  }
  var registerGroups={
    'All leads':function(){return true;},
    Active:function(l){return !l.suppressed&&['New','Awaiting score','Scheduled','Contacted','Advisor assigned','Application'].includes(l.stage);},
    'Human review':function(l){return !!pendingGate(l);},
    Converted:function(l){return l.stage==='Customer';},Dormant:function(l){return l.stage==='Dormant';}
  };
  function filteredLeads(s){
    var group=registerGroups[s.ui.registerGroup]||registerGroups['All leads'];
    var rows=active(s).filter(function(l){var score=s.ui.registerScore||'All';
      var matchesScore=score==='All'||(score==='Missing'?l.score==null:l.score!=null&&(score==='Priority'?l.score>=thresholdFor(s,l):l.score<thresholdFor(s,l)));
      return (!s.ui.registerAgent||s.ui.registerAgent==='All'||activeAgent(l)===s.ui.registerAgent)&&matchesScore&&(!s.ui.registerScenario||s.ui.registerScenario==='All'||l.scenario===s.ui.registerScenario)&&group(l)&&(s.ui.filter==='All'||s.ui.filter===l.stage)&&matchesLead(l,s.ui.q);});
    var sort=s.ui.registerSort;
    if(sort&&sort!=='default'){
      var value=sort.startsWith('score')?function(l){return l.score;}:sort.startsWith('intake')?function(l){return intakeStamp(l)||null;}:function(l){return Date.parse(l.history[0]?.at)||null;};
      rows.sort(function(a,b){var x=value(a),y=value(b);return x==null?Number(y!=null):y==null?-1:(sort.endsWith('asc')?x-y:y-x);});
    }return rows;
  }
  pages.leads=function(ctx){var s=state(ctx),all=active(s),list=filteredLeads(s);return h`${head('Leads','',h`<div class="jp-row jp-wrap">${link('Follow-up & revival','revival')}<span data-tour="lead-new-enquiry">${link('New enquiry','capture',null,true)}</span></div>`)}<section class="jp-ref-surface"><div class="jp-ref-metrics">${Object.keys(registerGroups).map(function(group,i){return h`<button type="button" data-action="jp-action" data-command="register-group" data-id="${group}" aria-pressed="${String((s.ui.registerGroup||'All leads')===group)}"><i>${icon(['users','workflow','approvals','user-check','moon'][i],16)}</i><small>${group}</small><strong>${all.filter(registerGroups[group]).length.toLocaleString('en-US')}</strong></button>`;})}</div><div class="jp-toolbar jp-register-tools" data-tour="lead-search"><label class="jp-search">${icon('search')}<input type="search" aria-label="Search leads" data-action="jp-search" value="${s.ui.q}" placeholder="Search name, email, lead ID, scenario or status"></label>${btn('Run selected ('+(s.ui.batchSelection||[]).length+')','run-selected',{icon:'play',disabled:!(s.ui.batchSelection||[]).length})}${btn('Export','export',{icon:'download'})}</div><div class="jp-register-filters">${choiceControl('register-agent','Current step',[['All','Any step']].concat(agents.map(function(a){return [a[0],a[0]+' · '+a[1]];})),s.ui.registerAgent||'All')}${choiceControl('register-sort','Sort',[['default','Register order'],['intake-desc','Newest intake'],['intake-asc','Oldest intake'],['activity-desc','Latest activity'],['activity-asc','Oldest activity'],['score-desc','Highest score'],['score-asc','Lowest score']],s.ui.registerSort||'default')}${[['Scenario','register-scenario',['All'].concat(scenarios.map(function(sc){return sc[0];})),s.ui.registerScenario],['Score','register-score',['All','Priority','Below threshold','Missing'],s.ui.registerScore]].map(function(f){return h`<label class="jp-field"><span>${f[0]}</span><select data-action="jp-action" data-command="${f[1]}">${f[2].map(function(v){return h`<option value="${v}"${v===(f[3]||'All')?A.util.raw(' selected'):''}>${v==='All'?'Any '+f[0].toLowerCase():v}</option>`;})}</select></label>`;})}<label class="jp-field"><span>Status</span><select data-action="jp-action" data-command="filter">${['All'].concat(Array.from(new Set(active(s).map(function(l){return l.stage;})))).map(function(v){return h`<option${v===s.ui.filter?A.util.raw(' selected'):''}>${v}</option>`;})}</select></label></div><div data-jp-lead-results>${leadResults(ctx,list)}</div></section>`;};
  function leadIdentifier(lead) {
    return lead.latin && lead.latin!==lead.name && lead.latin!==lead.id ? lead.latin+' · '+lead.id : lead.id;
  }
  function reviewAction(gate) {
    return {G1:'Review email draft',G2:'Confirm lead persona',G3:'Review revival plan',G4:'Review advisor handoff',G5:'Review borderline score'}[gate];
  }
  function factRows(rows){return h`<dl class="jp-summary-facts">${rows.map(function(row){return h`<div><dt>${row[0]}</dt><dd>${row[1]}</dd></div>`;})}</dl>`;}
  function pendingGate(l){return {'Score review':'G5','Content review':'G1','Persona review':'G2','Revival review':'G3','Handoff review':'G4','Allocation hold':'G4'}[l.stage]||null;}
  function activeAgent(l){return {'Identity review':'A1','Consent hold':'C1','Persona review':'A2','Content review':'A5','Scheduled':'A11','Held':'A11','Delivery failed':'A6','Score review':'A8','Contacted':'A8','Awaiting score':'A8','Dormant':'A10','Revival review':'A10','Handoff review':'A9','Allocation hold':'LM1','Advisor assigned':'LM1','Application':'LM2','Customer':'LM3'}[l.stage]||'A1';}
  function pipeline(ctx,l){var current=activeAgent(l),gate=pendingGate(l),ids=['A1','C1','A2','A4','A5','A6','A11','A3','A8','A10','A9'],executed=function(id){return l.history.some(function(e){return new RegExp('(?:^|[^A-Z0-9])'+id+'(?:$|[^A-Z0-9])').test(e.agent);});};
    return h`<div class="jp-pipeline">${ids.map(function(id){var item=agents.find(function(a){return a[0]===id;}),done=id==='A1'?l.identity:id==='C1'?!permissionHold(l,['S6','S7'].includes(l.scenario)&&!l.email?'consultation':'marketing'):id==='A2'?!!l.personaReviewed||l.messages.length>0:id==='A4'||id==='A5'?l.messages.length>0:id==='A6'?l.messages.some(function(m){return m.status==='Sent';}):executed(id),status=id===current?'Current':done?'Completed':'Pending';return h`<button type="button" class="jp-pipeline-step" data-state="${status.toLowerCase()}" data-action="jp-action" data-command="agent-detail" data-id="${id}"><span class="jp-pipeline-icon">${icon(status==='Completed'?'check-circle':status==='Current'?'activity':'circle',17)}</span><span><strong>${item[1]}</strong><small>${item[2]}</small></span><span class="jp-pipeline-meta"><span>${id}</span>${id===current&&gate?tag(gate,'amber'):tag(status,status==='Completed'?'green':status==='Current'?'blue':'neutral')}</span></button>`;})}</div><footer class="jp-pipeline-footer">${link('View connected flow','agents',l.id)}${gate?link('Human review','reviews',l.id,true):btn('Run / resume','run',{id:l.id,primary:true})}</footer>`;
  }
  pages.lead=function(ctx){var s=state(ctx),l=lead(ctx),m=l.messages[l.messages.length-1],gate=pendingGate(l),scenario=scenarios.find(function(sc){return sc[0]===l.scenario;}),current=activeAgent(l),app=s.applications.find(function(a){return a.lead===l.id;}),advisor=people.find(function(p){return p.id===l.advisor;}),latest=l.history[0],when=function(at){return at?new Date(at).toLocaleString('en-GB',{timeZone:'Asia/Tokyo',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})+' JST':'—';};
    var nextScreen={
      Dormant:['Review revival eligibility','revival'],'Not ready':['Review follow-up options','revival'],
      'Identity review':['Review identity','identity'],'Consent hold':['Review contact preferences','consent'],
      'Advisor assigned':['Open advisor workspace','handoff'],Application:['Open application','applications'],
      Customer:['Open customer brief','customers']
    }[l.stage];
    return h`<div class="jp-lead-detail"><header class="jp-detail-heading"><div><h1 id="main-title" tabindex="-1">${l.name}</h1><p>${leadIdentifier(l)} · ${l.source}</p></div><div class="jp-row jp-wrap">${demoControl(ctx,l,s)}${btn('Export','export',{id:l.id,icon:'download'})}${tag(l.stage,tone(l.stage))}</div></header>
    <div class="jp-detail-layout"><div class="jp-detail-workflow" data-tour="lead-workflow">
      ${panel(gate?reviewAction(gate):'Next action',h`<div class="jp-status-copy"><p>${nextAction(l)}</p>${gate?h`<p class="jp-review-owner">Assigned to ${assignedReviewer.name}</p>${link('Open review',gate==='G4'?'handoff':'review-detail',l.id,true)}`:nextScreen?link(nextScreen[0],nextScreen[1],l.id,true):''}</div>${l.score!=null&&m&&['Scheduled','Held','Approved','Failed'].includes(m.status)?h`<div class="jp-status-actions">${btn(m.status==='Failed'?'Retry permitted contact':'Release permitted contact','send',{id:l.id,primary:true})}</div>`:''}`)}
      ${leadJourney(ctx,s,l,when)}
      ${scoreEvidence(ctx,s,l)}
      ${panel('Quick details',h`<div class="jp-quick-details">${[['Started',when(l.history[l.history.length-1]&&l.history[l.history.length-1].at)],['Emails sent',String(l.sent)],['Last updated',when(latest&&latest.at)]].map(function(row){return h`<div><span>${row[0]}</span><strong>${row[1]}</strong></div>`;})}</div>`)}
      ${panel('Agent pipeline',pipeline(ctx,l),tag('Current: '+current))}
      ${panel('Recent activity',timeline(l.history.slice(0,5)),btn('View all','lead-history',{id:l.id,ghost:true}))}
      ${panel('Communication history',h`<div class="jp-communication">${l.messages.length?l.messages.map(function(message,index){message=messageView(l,message);return h`<button type="button" data-action="jp-action" data-command="email-detail" data-id="${l.id}" data-message="${message.id}"><span><strong>Email #${index+1} · ${message.subject}</strong><small>${message.text}</small><span class="jp-row jp-wrap">${tag(message.status,tone(message.status))}${message.status==='Sent'&&l.events.some(function(e){return e.messageId===message.id&&!['bounce','unsubscribe'].includes(e.type);})?tag('Engagement recorded','green'):''}</span></span><time>${when(message.sentAt)}</time></button>`;}):h`<p class="jp-muted">No communication yet.</p>`}</div>${m&&m.status==='Sent'?h`<div class="jp-communication-actions">${btn('Record engagement','engagement',{id:l.id})}</div>`:''}`)}
      ${app||advisor?h`${panel('Advisor & application',h`${factRows([['Advisor',advisor?advisor.name:'Not assigned'],['Response deadline',when(l.deadline)],['First contact',when(l.firstContact)],['Application',app?app.id:'Not started'],['Policy outcome',app?app.outcome:'Not recorded']])}<div class="jp-detail-links">${link('Advisor workspace','handoff',l.id)}${link('Application details','applications',l.id)}</div>`)}`:''}
    </div><aside class="jp-detail-profile">
      ${panel('Lead summary',h`<div class="jp-summary-person"><span class="jp-avatar">${l.name.split(/\s+/).map(function(word){return word[0];}).slice(0,2).join('')}</span><div><strong>${l.name}</strong><small>${l.scenario} · ${scenario[1]}</small></div>${tag('Score · '+(l.score??'Missing'),'green')}</div>${factRows([['Email',l.email||'Not captured'],['Phone',l.phone],['Scenario',l.scenario+' · '+scenario[1]],['Confidence',l.personaConfidence!=null?Math.round(l.personaConfidence*100)+'%':'Not recorded'],['Email language',emailLanguage(l)],['Emails sent',journeySends(l)+' / '+contactLimit(s,l)],['Next email',m&&m.scheduledFor||'Not scheduled'],['Thread ID','demo-'+l.id.toLowerCase()]])}<details class="jp-supporting"><summary>Qualification details</summary>${factRows([['Engagement score',l.score??'Missing'],['Threshold',thresholdFor(s,l)],['Score status',l.scoreStatus||(l.score==null?'Missing':'Supplied')],['Score source',l.scoreSource],['Score date',Number.isFinite(Date.parse(l.scoreDate))?when(l.scoreDate):'Not supplied'],['Review gate',gate||'None pending']])}</details>`)}
      ${panel('What we know about this lead',h`<div class="jp-known"><article><strong>Buying interest · survey</strong><p>${l.survey?({A:'Ready to buy',B:'Comparing products',C:'Exploring options'}[l.survey.ans3]||'Not recorded'):l.needs}</p></article><article><strong>Life event · survey</strong><p>${l.survey?l.survey.ans4:l.scenario==='S2'?'Life event reported':'Not recorded'}</p></article><article><strong>Signals & product interest</strong><p>${l.product} · ${l.events.length?l.events.length+' engagement event(s) recorded':l.needs}</p></article></div>`)}
      ${l.provenance?panel('Source record',h`${factRows([['Origin',l.provenance.kind==='generated-scenario'?'Generated test scenario':'Imported enquiry'],['Source',l.provenance.source.workbook+' / row '+l.provenance.source.row],['Original identifier',(l.sourceData&&(l.sourceData.QUOTE_NO||l.sourceData.REQUEST_ID||l.sourceData.id))||l.sourceKey||l.id],['Quality checks',(l.qualityIssues||[]).join(', ')||'No source issues recorded']])}`):''}${l.events.length?panel('Recorded engagement',timeline(l.events.map(function(e){return {at:e.at,agent:e.id?'Adobe Analytics':'Engagement',text:e.type+(e.clickedLabel?' · '+e.clickedLabel:'')+(e.campaign?' / '+e.campaign:'')+(e.beforeIntake?' / Recorded before this enquiry; chronology review required.':'')};}))):''}${panel('Lead management details',h`${factRows([['Source channel',l.source],...(l.bannerCode?[['Campaign code',l.bannerCode]]:[]),...(l.gender?[['Gender',l.gender]]:[]),['Introducing agent',l.referral],['Sharing owner',l.owner],['Relationship',l.relationship],['Permission',l.consent?'Email · '+l.purposes.join(', '):l.consultationConsent?'Consultation callback':'Not granted'],['Location / language',l.location+' / '+l.language],['Advisor',advisor?advisor.name:'Not assigned']])}<div class="jp-detail-links">${link('Preferences','consent',l.id)}${!l.identity?link('Resolve identity','identity',l.id):''}${link(advisor?'Advisor workspace':'Advisor brief','handoff',l.id)}</div>`)}
    </aside></div></div>`;
  };
  function nextAction(l){return {'Score review':'Review engagement evidence and decide whether to promote to advisor handoff or continue nurturing.','Scheduled':'A reviewed email is scheduled. Recheck current permission and contact timing before release.','Held':'Waiting for the next permitted contact window. The approved email remains on hold.','Application':'Record identity checks, underwriting and the actual application outcome.','Delivery failed':'Review the failed sample delivery and retry only when contact is permitted.','Contacted':'Wait for engagement or prepare the next reviewed follow-up when cadence permits.','Identity review':'Review the possible duplicate and confirm the person before contact.','Consent hold':'Record current permission evidence or keep the lead on hold.','Persona review':'Confirm the proposed Japan scenario at G2.','Content review':'Review the draft, product facts and disclosure at G1.','Awaiting score':'Waiting for the source system to supply a score.','Handoff review':'Check advisor eligibility, capacity and the structured needs brief at G4.','Advisor assigned':'Record first contact, then track the application separately.','Customer':'Choose a purpose-permitted customer journey.','Revival review':'Review the proposed revival conditions at G3 before restarting the dormant journey.','Dormant':'Record the non-conversion reason and choose nurture, pause or close.'}[l.stage]||'Resume the agents to check the next permitted action.';}
  pages.identity=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return !l.identity;});return h`${head('Identity & duplicate review','Resolve uncertain matches without losing enquiry history, source or ownership.')}${rows.length?pageRows(ctx,rows,'identity').map(function(l){var match=s.leads.find(function(other){return other.id!==l.id&&((l.email&&other.email.toLowerCase()===l.email.toLowerCase())||(l.sourceKey&&other.sourceKey===l.sourceKey&&other.provenance&&l.provenance&&other.provenance.source.workbook===l.provenance.source.workbook))&&other.stage!=='Merged';});return panel('Possible match · '+l.id,h`<div class="jp-compare"><article><h3>${l.name}</h3><p>${l.email}</p><p>${l.source} · ${l.referral}</p>${tag(l.relationship,'amber')}</article><span>${icon('git-merge',24)}</span><article><h3>${match?match.name:'No exact email match'}</h3><p>${match?match.id:'Manual person confirmation'}</p><p>${match?match.source:''}</p></article></div>${form('identity',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="match" value="${match?match.id:''}">${select('Decision','decision',match?[['merge','Same person · merge into '+match.id],['separate','Different person · keep separate']]:[['separate','Confirm as a separate person']],'merge')}${select('Relationship','relationship',['New prospect','Existing customer'],'New prospect')}${area('Review reason','reason','',true)}`,'Record identity decision')}`); } ):empty('All current identities are resolved.')}${pager(ctx,rows,'identity')}`;};
  pages.consent=function(ctx){
    var l=lead(ctx), purposes=[['marketing','Enquiry and marketing'],['servicing','Policy servicing and renewal']];
    var allowed=purposes.filter(function(p){return l.consent&&l.purposes.includes(p[0]);}).map(function(p){return p[1];});
    return h`${head('Consent & preferences','Check which emails this person has agreed to receive.')}${leadSelect(ctx)}
      <div class="jp-two jp-permissions">
        ${panel('Email permission on file',h`<dl class="jp-dl">
          <div><dt>Person</dt><dd>${l.name} · ${l.id}</dd></div>
          <div><dt>Email contact</dt><dd>${tag(l.consent?'Permission granted':'No current permission',l.consent?'green':'amber')}</dd></div>
          <div><dt>Allowed emails</dt><dd>${allowed.join(', ')||'None'}</dd></div>
          <div><dt>Evidence on file</dt><dd>${l.consentSource||'None recorded'}</dd></div>
          <div><dt>Last updated</dt><dd>${when(l.consentAt)}</dd></div></dl>
          ${l.consent?btn('Withdraw email permission','withdraw',{id:l.id}):''}`)}
        ${panel('Update email permission',h`<p class="jp-permission-intro">Use this form when ${l.name} gives, changes or withdraws permission to receive email.</p>
          ${form('consent',h`<input type="hidden" name="lead" value="${l.id}">
            ${select('Permission to email','permission',[['unknown','Not granted or unknown'],['granted','Granted']],l.consent?'granted':'unknown')}
            <fieldset class="jp-permission-purposes jp-span"><legend>Which emails did they agree to?</legend><p>Select at least one.</p>
              ${purposes.map(function(p){return h`<label class="jp-check"><input type="checkbox" name="${p[0]}"${l.consent&&l.purposes.includes(p[0])?A.util.raw(' checked'):''}> ${p[1]}</label>`;})}</fieldset>
            <div class="jp-span jp-permission-source">${field('Source of this decision','evidence','',null,true)}<small>Enter a form reference or a dated note from the customer.</small></div>
            <p class="jp-permission-effect jp-span">Saving without permission stops pending emails for this person.</p>`,'Save email permission',l.id)}`)}
        <div class="jp-span">${panel('Email activity',l.messages.length?h`${l.messages.map(function(m){return h`<div class="jp-list-row"><span>${messageView(l,m).subject}</span>${tag(m.status,tone(m.status))}</div>`;})}`:h`<p>No emails recorded for ${l.name}.</p>`)}</div>
      </div>`;
  };
  function campaignAudience(s,campaign,leads){
    return leads.filter(function(l){
      return (campaign.audience==='All permitted sources'||l.source===campaign.audience)&&!blocked(s,l);
    });
  }

  pages.campaigns=function(ctx){
    var s=state(ctx), leads=active(s), canCreate=may(s,'operate');
    var samples=new Set(window.AIAE_JAPAN_DATASET.campaigns.map(function(c){return c.id;}));
    var create=canCreate?h`<button type="button" class="jp-btn is-primary" data-action="jp-action" data-command="campaign-new" aria-controls="jp-campaign-editor" aria-expanded="false">New campaign</button>`:'';
    var editor=canCreate?h`<section id="jp-campaign-editor" class="jp-card jp-campaign-editor" aria-labelledby="jp-new-campaign" hidden>
      <header class="jp-card-head"><h2 id="jp-new-campaign">New campaign</h2>${btn('Cancel','campaign-cancel')}</header>
      <p>Save the brief to add a draft to Saved campaigns. You can submit it for review from there.</p>
      ${form('campaign',h`${field('Campaign name','name','',null,true)}${field('Objective','objective','Consultation requests',null,true)}
        ${select('Product','product',['Life','Savings'],'Life')}${select('Audience source','audience',['All permitted sources','Newsletter','Quote form','Consultation form','Advisor referral'],'Newsletter')}
        ${field('Expected response','response','Request a consultation',null,true)}${area('Product facts and disclosures','disclosure','Product terms, eligibility and exclusions apply.',true)}`,'Save draft')}
      </section>`:'';
    return h`${head('Campaigns','',h`<div class="jp-row jp-wrap">${link('Email templates','email-library')}${create}</div>`)}${editor}${batchPanel(s)}
      <section class="jp-card jp-saved-campaigns" aria-labelledby="jp-saved-campaigns">
        <header data-tour="campaign-register"><h2 id="jp-saved-campaigns">Saved campaigns</h2>
        <p>New campaigns appear here as drafts. Open a row to read the brief, preview the audience or manage its review.</p></header>
        ${s.campaigns.length?h`<div class="jp-campaign-columns jp-campaign-labels" aria-hidden="true"><span>Campaign name</span><span>Audience</span><span>Status</span></div>
          ${s.campaigns.map(function(c){
            var count=campaignAudience(s,c,leads).length;
            var next=c.status==='Draft'?btn('Submit for review','campaign-review',{id:c.id,primary:true}):c.status==='Review'?link('Open reviews','reviews'):c.status==='Approved'?btn('Start eligible journeys','campaign-run',{id:c.id,primary:true}):'';
            return h`<details class="jp-campaign-record" data-campaign="${c.id}">
              <summary class="jp-campaign-columns"><span class="jp-campaign-name"><strong>${c.name}</strong><small>${c.id}${samples.has(c.id)?' · Sample campaign':''}</small></span>
              <span class="jp-campaign-audience">${c.audience}<small>${count.toLocaleString('en-US')} eligible ${count===1?'lead':'leads'}</small></span>
              <span>${tag(c.status==='Review'?'In review':c.status,tone(c.status))}</span>${icon('chevron-down',16)}</summary>
              <div class="jp-campaign-brief"><dl class="jp-dl">
                <div><dt>Objective</dt><dd>${c.objective}</dd></div><div><dt>Product</dt><dd>${c.product}</dd></div>
                <div><dt>Expected response</dt><dd>${c.response}</dd></div><div><dt>Product facts and disclosures</dt><dd>${c.disclosure}</dd></div>
              </dl><p>${(leads.length-count).toLocaleString('en-US')} leads excluded by source, identity, permission or contact limits.</p>
              <div class="jp-row jp-wrap jp-campaign-actions">${btn('Preview audience','audience',{id:c.id})}${next}</div></div></details>`;
          })}`:empty('No saved campaigns yet. A new campaign starts as a draft.')}
      </section>
      <details class="jp-card jp-journey-reference"${/^JP-ROUTE-/.test(ctx.params.tourId||'')?A.util.raw(' open'):''}>
        <summary><strong>Lead journey reference</strong><span>How leads are grouped for follow-up</span>${icon('chevron-down',16)}</summary>
        <dl>${scenarios.map(function(sc){return h`<div data-tour="route-${sc[0]}"><dt>${sc[1]}</dt><dd>${sc[2]}</dd></div>`;})}</dl>
      </details>`;
  };
  var scenarioChoices=scenarios.map(function(sc){return [sc[0],sc[0]+' · '+sc[1]];});
  function catalog(s){
    if(!s.emailTemplates)s.emailTemplates=A.japanEmailCatalog.map(function(ref){
      return {id:ref.id,name:ref.id.replace(/_/g,' '),scenario:ref.scenario,product:ref.product,number:ref.number,
        subject:ref.subject,language:'English',text:ref.number===1?'Hello {{name}}, thank you for your enquiry. We can help you review your {{product}} coverage options. Would you like to arrange a consultation?':'Hello {{name}}, have you had time to review your {{product}} options? Please let us know what you would like to discuss.',
        revision:1,reference:ref.id,active:ref.active};
    });
    return s.emailTemplates;
  }
  function emailLanguage(l){return l.emailLanguage||l.language||'English';}
  function templateCopy(t,language){
    if(t.language===language)return t;
    if(language==='Japanese'&&t.reference){
      var ref=A.japanEmailCatalog.find(function(ref){return ref.id===t.reference;});
      if(ref)return {subject:t.japaneseSubject||ref.sourceSubject,text:t.japaneseText||ref.sourceText};
    }
    return null;
  }
  function matchesTemplate(t,l,number){
    var shared=t.scenario==='SHARED'&&['S1','S2','S3'].includes(l.scenario);
    return t.active && (t.scenario===l.scenario||shared||t.scenario==='ALL') && t.number===number &&
      (t.product==='Any'||t.product.toLowerCase()===String(l.product).toLowerCase()) && !!templateCopy(t,emailLanguage(l));
  }
  function applyTemplate(message,t,l){
    var render=function(value){return value.replace(/\{\{(name|product)\}\}/g,function(_,key){return l[key]||'';});};
    var copy=templateCopy(t,emailLanguage(l));message.subject=render(copy.subject);message.text=render(copy.text);message.language=emailLanguage(l);
    message.templateId=t.id;message.templateRevision=t.revision;message.origin='Existing template';
  }
  function journeyDraft(s,l,previous,compose){
    var number=journeySends(l)+1, m={id:A.util.uid('M'),status:'Draft',approved:false,emailNumber:number,
      subject:previous?'Follow-up on your enquiry '+number:'Coverage options based on your needs',
      text:previous?followUpText(l):draftText(l),revival:l.scenario==='S4',
      disclosure:previous?.disclosure||'Product terms, eligibility and exclusions apply. No guaranteed result.',origin:'New copy'};
    if(emailLanguage(l)==='Japanese'){
      m.language='Japanese';m.subject=previous?'お見積もりについてのご確認':'お見積もりについてのご案内';
      m.text=l.name+'様、'+(previous?'先日のお見積もりはいかがでしたか。ご質問やご相談がございましたらお知らせください。':'お問い合わせありがとうございます。ご希望に合わせた保障についてご相談を承ります。');
      if(!previous&&l.scenario==='S4'&&l.revivalSegment){
        var invitations={P1:'保障について、改めてご案内してもよろしいでしょうか。',P2:'以前ご検討いただいたお見積もりを、もう一度ご確認なさいませんか。',P3:'以前ご希望いただいたご相談を、改めて手配いたしましょうか。'};
        if(invitations[l.revivalSegment])m.text=l.name+'様、'+invitations[l.revivalSegment];
      }
      m.disclosure='保障内容、加入条件、免責事項は商品によって異なります。';
    }
    if(!compose&&scenarioRule(s,l).policy!=='compose'){
      var choices=catalog(s).filter(function(t){return matchesTemplate(t,l,number);});
      var match=choices.find(function(t){return t.scenario===l.scenario;})||choices.find(function(t){return t.scenario==='SHARED';})||(['S1','S2','S3','S5'].includes(l.scenario)?choices[0]:null);
      if(match)applyTemplate(m,match,l);
    }
    return m;
  }
  function templateForm(t){
    return form('template-edit',h`<input type="hidden" name="templateId" value="${t.id||''}"><input type="hidden" name="revision" value="${t.revision||0}">
      ${field('Template name','name',t.name,'text',true)}${select('Scenario','scenario',scenarioChoices.concat([['ALL','General campaign'],['SHARED','Shared · S1–S3']]),t.scenario)}
      ${field('Email number','number',t.number||1,'number',true)}${select('Product','product',['Any','Life','Medical','Savings'],t.product||'Any')}
      ${select('Copy language','language',['English','Japanese'],t.language)}${select('Availability','availability',['Active','Archived'],t.active===false?'Archived':'Active')}
      ${field('Subject','subject',t.subject,'text',true)}${area('Email body','text',t.text||'',true)}
      ${t.reference&&t.language==='English'?h`<details class="jp-supporting jp-span"><summary>Japanese edition</summary>${field('Japanese subject','japaneseSubject',templateCopy(t,'Japanese').subject,'text',true)}${area('Japanese email body','japaneseText',templateCopy(t,'Japanese').text,true)}</details>`:''}
      <p class="jp-muted jp-span">Use {{name}} for the recipient and {{product}} for the product. Each outgoing email goes through G1 review.</p>`,t.id?'Save template revision':'Create template');
  }
  pages['email-library']=function(ctx){
    var s=state(ctx),templates=catalog(s),t=templates.find(function(row){return row.id===ctx.params.id;});
    if(t||ctx.params.id==='new'){
      var ref=t&&A.japanEmailCatalog.find(function(row){return row.id===t.reference;});
      return h`${head(t?t.name:'New email template','')}
        ${t?panel('Template preview',h`<div class="jp-row">${tag(t.active?'Active':'Archived')}${tag('Revision '+t.revision)}</div><h3>${t.subject}</h3><p class="jp-draft">${t.text}</p>
        ${ref?h`<details class="jp-supporting"><summary>Original Japanese reference</summary><h3 lang="ja">${ref.sourceSubject}</h3><p class="jp-draft" lang="ja">${ref.sourceText}</p></details><p class="jp-muted">The source contains Japanese campaign copy. The initial English body is sample copy for this demonstration.</p>`:''}`):''}
        ${panel(t?'Edit template':'Compose template',templateForm(t||{scenario:'S1',language:'English'}))}`;
    }
    return h`${head('Email templates','Choose a template to preview its copy, edit it or archive it.',may(s,'settings')?link('New template','email-library','new',true):'')}
      ${panel('Template library',h`<div class="jp-list jp-template-library">${templates.map(function(row){
        return h`<div class="jp-list-row"><span><strong>${row.subject}</strong><small>${row.scenario} · Email ${row.number} · ${row.product} · ${row.language} · Revision ${row.revision} · ${row.active?'Active':'Archived'}</small></span>${link('View template','email-library',row.id)}</div>`;
      })}</div>`)}`;
  };
  function reviewSource(s,l,message){
    var choices=catalog(s).filter(function(t){return matchesTemplate(t,l,message.emailNumber||journeySends(l)+1);});
    var origin=message.origin||'Imported draft';
    var entry=catalog(s).find(function(t){return t.id===message.templateId;}),reference=entry&&A.japanEmailCatalog.find(function(t){return t.id===entry.reference;});
    return h`<p class="jp-muted">Email ${message.emailNumber||journeySends(l)+1} · ${origin}${message.templateId?' · '+message.templateId+' · revision '+message.templateRevision:''} · To ${l.email}</p>
      ${reference?h`<details class="jp-supporting"><summary>Japanese source and review copy</summary><h3>Original Japanese template</h3><h4 lang="ja">${reference.sourceSubject}</h4><p lang="ja" class="jp-draft">${reference.sourceText}</p><h3>Draft for approval · ${message.language||'English'}</h3><p>${message.subject}</p><p class="jp-draft">${message.text}</p></details>`:''}
      <details class="jp-supporting"><summary>Choose existing template or new copy</summary>
      ${form('draft-source',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="messageId" value="${message.id}">${select('Draft source','source',[['new','Compose new copy']].concat(choices.map(function(t){return [t.id,t.name+' · revision '+t.revision];})),message.templateId||'new')}`,'Prepare for review')}
      ${link('Open template library','email-library')}</details>`;
  }
  function draftSignature(l){
    var m=l.messages.at(-1);
    return encodeURIComponent(JSON.stringify([l.id,m.id,l.email,m.subject,m.text,m.disclosure]));
  }
  function bulkContent(ctx,s,rows){
    if(!may(s,'review'))return '';
    var drafts=pageRows(ctx,rows,'reviews').filter(function(l){return pendingGate(l)==='G1'&&l.messages.at(-1)?.status==='Draft';});
    if(!drafts.length)return '';
    return h`<details class="jp-card jp-supporting"><summary>Review multiple email drafts · ${drafts.length} on this page</summary>
      ${form('bulk-content',h`<label class="jp-check jp-span"><input type="checkbox" data-select-drafts> Select all visible email drafts</label>
        ${drafts.map(function(l){var m=l.messages.at(-1);return h`<div class="jp-span jp-bulk-draft"><label class="jp-check"><input type="checkbox" name="draft" value="${draftSignature(l)}">${l.name} · ${l.email}</label>
        <strong>${m.subject}</strong><p>${m.text}</p><small>${m.disclosure}</small></div>`;})}
        ${area('Decision note for selected emails','note','',true)}
        <label class="jp-check jp-span"><input type="checkbox" name="facts" required> I reviewed the recipient, wording, product facts and disclosures for every selected draft.</label>`,'Approve selected drafts')}</details>`;
  }
  function approveMessage(ctx,s,l,m,subject,body,note){
    m.originalSubject??=m.subject;m.originalText??=m.text;
    if(subject?.trim())m.subject=subject.trim();
    m.text=body||m.text;m.approved=true;m.status='Approved';m.review={decision:'Approved',by:(ctx[walkthroughRun]?.actor||currentAccount(s)||assignedReviewer).name,at:workflowTime(ctx,l)};
    l.personaReviewed=true;event(ctx,l,'G1','Email content approved. '+note);run(ctx,l);
  }
  function reviewCard(ctx,s,l,single){
    var gate=pendingGate(l), message=messageView(l,l.messages.at(-1)), evidence='', controls='';
    var decisions=[['approve','Approve'],['changes','Request changes'],['reject',gate==='G1'?'Reject and redraft':'Reject'],['hold','Hold']];
    if(gate==='G5'){
      decisions=[['approve','Promote to advisor handoff'],['hold','Continue nurturing']];
      var last=l.messages.filter(function(m){return m.status==='Sent';}).at(-1);
      evidence=factRows([['Engagement score',l.score],['Scenario threshold',thresholdFor(s,l)],['Latest signal',l.scoreSource],['Last delivered email',last?.subject||'Imported contact'],['Delivered',journeySends(l)+' / '+contactLimit(s,l)]]);
      controls=h`<input type="hidden" name="snapshot" value="${reviewSnapshot(s,l)}">`;
    }else if(gate==='G2'){
      evidence=factRows([['Survey response',l.survey?.ans3||'Unknown'],['Recent life change',l.survey?.ans4||'Unknown'],
        ['Age at enquiry',l.survey?.age??'Unknown'],['Persona confidence',l.personaConfidence==null?'Unknown':Math.round(l.personaConfidence*100)+'%']]);
      controls=select('Confirmed Japan scenario','scenario',scenarios.map(function(sc){return [sc[0],sc[0]+' · '+sc[1]];}),l.scenario);
    }else if(gate==='G3'){
      evidence=revivalFacts(s,l,workflowTime(ctx));
    }else if(gate==='G1' && message){
      var compare=may(s,'review') || s1Forms[s.s1Replay?.id]==='review';
      evidence=h`<h3 class="jp-draft-subject">${message.subject}</h3>${single?reviewSource(s,l,message):''}
        ${compare?h`<details class="jp-supporting"><summary>Compare original draft</summary>
          <p><strong>${message.originalSubject||message.subject}</strong></p><p class="jp-draft">${message.originalText||message.text}</p></details>`:h`<p class="jp-draft">${message.text}</p>`}
        <p class="jp-muted">${message.disclosure}</p>
        ${l.reviewNote?h`<p class="jp-review-note"><strong>Reviewer feedback</strong> ${l.reviewNote}</p>`:''}`;
      controls=h`<input type="hidden" name="draftId" value="${message.id}">${field('Email subject','subject',message.subject,'text',true)}${area('Reviewed message','message',message.text,true)}`;
    }
    var decision=gate==='G4'?link('Review brief and allocate advisor','handoff',l.id,true):form('review',h`
      <input type="hidden" name="lead" value="${l.id}">${controls}
      ${select('Decision','decision',decisions,'approve')}${area('Review note','note','',true)}
      ${gate==='G1'?h`<label class="jp-check jp-span"><input type="checkbox" name="facts"> Checked product facts, suitability wording and disclosure against the approved brief.</label>`:''}`,'Record decision');
    return panel(gate+' · '+l.name+' · '+reviewAction(gate),h`<div class="jp-row jp-wrap">${tag(l.scenario)}${tag(l.source)}
      ${single?link('Lead details','lead',l.id):link('Open review details','review-detail',l.id)}</div>
      <p>${nextAction(l)}</p>${evidence}${decision}`);
  }
  pages['review-detail']=function(ctx){
    var s=state(ctx),id=ctx.params.id||((s.revivalTour||s.s1Replay)&&s.ui.lead);
    var l=s.leads.find(function(row){return row.id===id;});
    var heading=head('Review detail','');
    if(!l)return h`${heading}${empty('Select a lead from the review queue.')}`;
    var current=l.pendingScore?scoreEvidence(ctx,s,l):pendingGate(l)?reviewCard(ctx,s,l,true):panel(l.name,h`<p>${l.stage} · ${nextAction(l)}</p>${link('Open lead','lead',l.id)}`);
    var decisions=l.history.filter(function(e){return /^G[1-5]/.test(e.agent)||e.agent==='Score verification';});
    return h`${heading}${current}${panel('Decision history',timeline(decisions,false))}`;
  };
  function pendingCustomerBriefs(s){
    return s.journeys.filter(function(j){return j.outcome==='In progress'&&!j.advisor;});
  }
  function scoreChecks(s){return active(s).filter(function(l){return !!l.pendingScore;});}
  function pendingReviewCount(s){
    return active(s).filter(function(l){return pendingGate(l);}).length+
      s.campaigns.filter(function(c){return c.status==='Review';}).length+pendingCustomerBriefs(s).length+scoreChecks(s).length;
  }
  pages.reviews=function(ctx){
    var s=state(ctx),gate=s.ui.reviewGate||'All',resolved=s.ui.reviewQueue==='resolved';
    var accepts=function(id){return gate==='All'||gate===id;};
    var rows=active(s).filter(function(l){return pendingGate(l)&&accepts(pendingGate(l));});
    var campaigns=accepts('G3')?s.campaigns.filter(function(c){return c.status==='Review';}):[];
    var briefs=accepts('G4')?pendingCustomerBriefs(s):[];
    var decisions=s.events.filter(function(e){return /^G[1-5]\b/.test(e.agent)||e.agent==='Score verification';});
    var visibleDecisions=decisions.filter(function(e){return accepts(e.agent.slice(0,2));});
    var header=head('Human reviews','',h`<div class="jp-row jp-wrap">${link('Advisor workspace','handoff')}</div>`);
    var counts={G1:0,G2:0,G3:0,G4:0,G5:0};
    if(resolved)decisions.forEach(function(e){var gateId=e.agent.slice(0,2);if(Object.hasOwn(counts,gateId))counts[gateId]++;});
    else{
      active(s).forEach(function(l){var id=pendingGate(l);if(id)counts[id]++;});
      counts.G3+=s.campaigns.filter(function(c){return c.status==='Review';}).length;
      counts.G4+=pendingCustomerBriefs(s).length;
    }
    var query=(s.ui.reviewQuery||'').trim().toLowerCase();
    if(query){
      var searchLead=function(l){return l&&matchesLead(l,query)||l&&String(pendingGate(l)||'').toLowerCase()===query;};
      rows=rows.filter(searchLead);campaigns=campaigns.filter(function(c){return [c.name,c.id,'G3'].join(' ').toLowerCase().includes(query);});
      briefs=briefs.filter(function(j){return searchLead(s.leads.find(function(l){return l.id===j.lead;}))||j.kind.toLowerCase().includes(query);});
      var leadMap=new Map(s.leads.map(function(l){return [l.id,l];}));
      visibleDecisions=visibleDecisions.filter(function(e){return [e.lead,e.text,e.agent,e.actor?.name].join(' ').toLowerCase().includes(query)||searchLead(leadMap.get(e.lead));});
    }
    var pending=pendingReviewCount(s), busiest=Object.keys(counts).sort(function(a,b){return counts[b]-counts[a];})[0];
    var summary=h`<div class="jp-ref-surface"><div class="jp-ref-metrics">
      ${[['Pending',pending,'Awaiting review'],['Resolved',decisions.length,'Recorded decisions'],
        ['Queue health',Math.round(pending/Math.max(1,pending+decisions.length)*100)+'%','Pending share'],
        [resolved?'Most decisions':'Largest backlog',counts[busiest]?busiest:'—',counts[busiest]?nodeLabel(busiest):'No items']].map(function(item){return h`<div><small>${item[0]}</small><strong>${item[1]}</strong><small>${item[2]}</small></div>`;})}
      </div></div>`;
    var filter=h`${summary}${queryControl('review-query','Search by lead, email, gate or scenario',s.ui.reviewQuery)}<div class="jp-review-toolbar"><div class="jp-row" role="group" aria-label="Review queue">
      ${[['pending','Pending',pending],['resolved','Resolved',decisions.length]].map(function(item){
        return h`<button type="button" class="jp-btn" data-action="jp-action" data-command="review-queue" data-id="${item[0]}" aria-pressed="${String(item[0]===(resolved?'resolved':'pending'))}">${item[1]} · ${item[2]}</button>`;
      })}</div></div><div class="jp-review-toolbar jp-gate-filters"><strong>Filter by gate</strong><div class="jp-row jp-wrap">
      ${['All','G1','G2','G3','G4','G5'].map(function(id){return h`<button type="button" class="jp-btn" data-action="jp-action" data-command="review-gate" data-id="${id}" aria-pressed="${String(id===gate)}">${id==='All'?'All gates':id+' · '+nodeLabel(id)} <small>${id==='All'?(resolved?decisions.length:pending):counts[id]}</small></button>`;})}</div></div>`;
    if(resolved)return h`${header}${filter}${panel('Recorded decisions',h`<div class="jp-list">${pageRows(ctx,visibleDecisions,'decisions').map(function(e){
      return h`<div class="jp-list-row"><span><strong>${e.agent} · ${e.lead||'Campaign'}</strong><small>${e.text}</small>
        <small>${e.actor?.name||'Historical sample'} · ${when(e.at)}</small></span>${e.lead?link('Review history','review-detail',e.lead):''}</div>`;})}
      ${visibleDecisions.length?'':empty('No decisions match this gate.')}</div>`)}${pager(ctx,visibleDecisions,'decisions')}`;
    var checks=gate==='All'?scoreChecks(s).filter(function(row){return !query||matchesLead(row,query);}):[];
    return h`${header}${filter}${checks.length?panel('Supplied scores awaiting verification',h`<div class="jp-list">${checks.map(function(row){return h`<div class="jp-list-row"><span>${row.name} · ${row.pendingScore.reference}</span>${link('Verify source','review-detail',row.id)}</div>`;})}</div>`):''}${bulkContent(ctx,s,rows)}${campaigns.map(function(c){return panel('G3 · Campaign review',h`<h3>${c.name}</h3><p>${c.objective} · ${c.product} · ${c.audience}</p><p>${c.disclosure}</p>${form('campaign-approve',h`<input type="hidden" name="campaign" value="${c.id}">${area('Reviewer decision note','note','',true)}<label class="jp-check"><input type="checkbox" name="facts" required> The audience, product facts and disclosures match the brief.</label>`,'Approve campaign')}`);})}
      ${briefs.map(function(j){var l=lead(ctx,j.lead);return panel('G4 · '+l.name+' · Customer handoff',
        h`<p>${j.kind} · ${j.note}</p>${link('Review customer brief','customers',l.id)}`);})}
      ${pageRows(ctx,rows,'reviews').map(function(l){
        if(s.s1Replay)return reviewCard(ctx,s,l,false);
        var gate=pendingGate(l);
        return h`<details class="jp-queue-item"><summary><span class="jp-queue-gate">${gate}</span><span><strong>${l.name}</strong><small>${l.id} · ${l.scenario}</small></span>
          <span>${reviewAction(gate)}<small>Updated ${when(l.history[0]?.at)}</small></span></span><span class="jp-queue-stage">${tag('Pending','amber')}</span><span>${icon('chevron-down',16)}</span></summary>
          ${reviewCard(ctx,s,l,false)}</details>`;
      })}
      ${rows.length||campaigns.length||briefs.length?'':empty('No pending reviews match this gate.')}
      ${pager(ctx,rows,'reviews')}`;
  };
  function roleList(rows) {
    return h`<dl class="jp-role-list">${rows.map(function (row) {
      return h`<div><dt>${row[0]} · ${row[1]}</dt><dd>${row[2]}</dd></div>`;
    })}</dl>`;
  }
  function choiceControl(command,label,options,value){
    return h`<label class="jp-field"><span>${label}</span><select data-action="jp-action" data-command="${command}">${options.map(function(item){
      var pair=Array.isArray(item)?item:[item,item];
      return h`<option value="${pair[0]}"${String(value)===String(pair[0])?A.util.raw(' selected'):''}>${uiLabel(pair[1])}</option>`;
    })}</select></label>`;
  }
  function queryControl(kind,label,value){
    if(!currentAccount(state(A.ctx())))return '';
    return h`<form class="jp-query" data-form="jp-form" data-kind="${kind}"><label>${label}<input name="query" type="search" value="${value||''}"></label>${btn('Search',null,{submit:true})}</form>`;
  }
  function opsTable(headers,rows,caption){
    return rows.length?h`<div class="jp-table-wrap"><table class="jp-table"><caption class="sr-only">${caption}</caption><thead><tr>${headers.map(function(cell){return h`<th scope="col">${uiLabel(cell)}</th>`;})}</tr></thead><tbody>${rows.map(function(row){return h`<tr>${row.map(function(cell){return h`<td>${cell}</td>`;})}</tr>`;})}</tbody></table></div>`:empty('No matching records.');
  }
  function operationsLog(s){
    var entries=new Map();
    function add(event,leadId){
      var row=leadId&&!event.lead?Object.assign({lead:leadId},event):event;
      var key=JSON.stringify([row.at,row.agent,row.text,row.lead,row.actor?.email]);
      if(!entries.has(key))entries.set(key,row);
    }
    s.events.forEach(function(e){add(e,e.lead);});
    s.leads.forEach(function(l){l.history.forEach(function(e){add(e,l.id);});});
    return [...entries.values()].sort(function(a,b){return Date.parse(b.at)-Date.parse(a.at);});
  }
  function rangeRows(rows,days){
    if(!days||days==='all')return rows;
    var since=Date.now()-Number(days)*86400000;
    return rows.filter(function(e){return Date.parse(e.at)>=since&&Date.parse(e.at)<=Date.now();});
  }
  var reportRanges=[['all','All recorded dates'],['7','Last 7 days'],['30','Last 30 days'],['90','Last 90 days']];
  function agentReport(s){
    var events=rangeRows(operationsLog(s),s.ui.agentRange);
    return agents.map(function(agent){
      var id=agent[0],rows=events.filter(function(e){return String(e.agent).split(/[^A-Z0-9]+/).includes(id);});
      return [id+' · '+agent[1],rows.length,new Set(rows.map(function(e){return e.lead;}).filter(Boolean)).size,
        rows.filter(function(e){return /delivery failed|execution failed/i.test(e.text);}).length,rows.length?when(rows[0].at):'—'];
    });
  }
  function dailyActions(s){
    var counts=new Map(),day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo'});
    rangeRows(operationsLog(s),s.ui.agentRange).forEach(function(e){
      var at=Date.parse(e.at);if(!Number.isFinite(at))return;
      var key=day.format(at);counts.set(key,(counts.get(key)||0)+1);
    });return [...counts];
  }
  pages.agents=function(ctx){
    var s=state(ctx),rows=agentReport(s);
    return h`${head('Agents analytics','',link('Batch processing','campaigns'))}
      ${panel('Pipeline health',h`<div class="jp-ops-tools">${choiceControl('agent-range','Reporting period',reportRanges,s.ui.agentRange||'all')}${btn('Export agent activity','agent-export',{icon:'download'})}</div>
      ${opsTable(['Agent','Recorded actions','Leads touched','Recorded failures','Latest activity · JST'],rows,'Pipeline health')}`)}
      ${panel('Queue and throughput',h`${factRows([['Leads awaiting review',active(s).filter(pendingGate).length],['Held for identity or permission',active(s).filter(function(l){return ['Identity review','Consent hold'].includes(l.stage);}).length],['Delivery failures awaiting retry',active(s).filter(function(l){return l.stage==='Delivery failed';}).length]])}
        <details class="jp-supporting"><summary>Recorded workflow activity by day</summary>${opsTable(['Day · JST','Actions'],dailyActions(s),'Recorded workflow activity by day')}</details>
        <div class="jp-detail-links">${link('Inspect activity','activity')}${link('Open review queue','reviews')}</div>`)}
      ${panel('Agents',roleList(agents.filter(function(a){return !a[0].startsWith('LM');})))}
      ${panel('Human gates',roleList(gates.map(function(g){return [g.id,g.title,g.when+' '+g.choices];})))}
      ${panel('Score policy',h`<p>Japan scoring adds each recorded signal to the persona baseline. A score within 0.10 below the scenario threshold pauses at G5. A consultation booking or a score at the threshold goes to G4.</p>`)}`;
  };
  pages.activity=function(ctx){
    var s=state(ctx),q=(s.ui.activityQuery||'').toLowerCase(),filter=s.ui.activityType||'All',names=new Map(s.leads.map(function(l){return [l.id,l.name];}));
    var rows=operationsLog(s).filter(function(e){
      var gate=/^G[1-5]\b/.test(e.agent),kind=gate?'Human reviews':e.lead?'Lead activity':'Workspace changes';
      return (filter==='All'||filter===kind)&&[e.lead,names.get(e.lead),e.text,e.agent,e.actor?.name].join(' ').toLowerCase().includes(q);
    });
    return h`${head('Activity & decisions')}${panel('Activity feed',h`<div class="jp-ops-tools">${queryControl('activity-query','Search activity',s.ui.activityQuery)}${choiceControl('activity-type','Type',['All','Human reviews','Lead activity','Workspace changes'],filter)}</div>
      ${opsTable(['Time · JST','Agent or reviewer','Activity','Lead'],pageRows(ctx,rows,'activity').map(function(e){return [when(e.at),[e.agent,e.actor?.name].filter(Boolean).join(' · '),e.text,e.lead&&names.has(e.lead)?link(names.get(e.lead),'lead',e.lead):'Workspace'];}),'Activity feed')}${pager(ctx,rows,'activity')}`)}`;
  };
  function dashboardOperations(leads){
    var reviews=leads.filter(function(l){return pendingGate(l);}).sort(function(a,b){return Date.parse(a.history[0]?.at)-Date.parse(b.history[0]?.at);});
    var timers=leads.filter(function(l){return ['Held','Scheduled'].includes(l.stage);});
    return panel('Review queue and timers',h`${factRows([['Leads awaiting human review',reviews.length],['Scheduled or held emails',timers.length],['Delivery failures',leads.filter(function(l){return l.stage==='Delivery failed';}).length]])}
      <div class="jp-detail-links">${reviews[0]?link('Oldest pending lead review','review-detail',reviews[0].id):''}${link('Inspect agent activity','agents')}</div>`);
  }
  function intakeStamp(l){
    var raw=l.intakeAt||l.sourceData?.COMMIT_TIME||l.history.find(function(e){return e.agent==='A0';})?.at;
    if(!raw)return 0;
    return Date.parse(/^\d{4}-\d{2}-\d{2} \d\d:\d\d:\d\d$/.test(raw)?raw.replace(' ','T')+'+09:00':raw)||0;
  }
  function exportReport(filename,table){
    var csv=table.map(function(row){return row.map(function(cell){
      var value=String(cell??'');if(/^[=+@-]/.test(value))value="'"+value;return '"'+value.replace(/"/g,'""')+'"';
    }).join(',');}).join('\r\n');
    var url=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'})),anchor=document.createElement('a');
    anchor.href=url;anchor.download=filename;anchor.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);
  }
  function batchPanel(s){
    var members=active(s),last=s.lastOpsBatch;
    var rows=scenarios.map(function(sc){var group=members.filter(function(l){return l.scenario===sc[0];});return [
      sc[0]+' · '+sc[1],group.length,group.filter(function(l){return pendingGate(l);}).length,group.filter(function(l){return l.sent>0;}).length,
      group.filter(function(l){return !!l.advisor;}).length];});
    return panel('Batch processing',h`${form('ops-batch',h`${select('Scenario','scenario',scenarioChoices,'S1')}${field('Maximum leads in this batch','count',10,'number',true)}<p class="jp-muted jp-span">Check the selected cohort and advance ready enquiries. Pending reviews and permission holds stay in their queues.</p>`,'Run batch')}
      ${last?h`<p role="status">${last.scenario} · ${last.count} processed · ${last.review} waiting for review · ${last.held} held · ${when(last.at)}</p>`:''}
      <details class="jp-supporting" open><summary>Scenario overview</summary>${opsTable(['Scenario','Leads','Awaiting review','Contacted','Advisor assigned'],rows,'Scenario overview')}</details>
      <div class="jp-detail-links">${link('Agent execution pipeline','agents')}${link('Open reviews','reviews')}</div>`);
  }
  function analyticsProgress(s){
    var days=s.ui.analyticsRange||'all',leads=active(s),cutoff=days==='all'?0:Date.now()-Number(days)*86400000;
    var cohort=leads.filter(function(l){var at=intakeStamp(l);return !cutoff||at>=cutoff&&at<=Date.now();});
    var rows=scenarios.map(function(sc){
      var list=cohort.filter(function(l){return l.scenario===sc[0];});
      return [sc[0]+' · '+sc[1],list.length,list.filter(function(l){return l.events.some(function(e){return !e.beforeIntake&&['email_opened','email_clicked','open','click','consultation_booked'].includes(e.type);});}).length,
        list.filter(function(l){return !!l.advisor;}).length,list.reduce(function(sum,l){return sum+l.sent;},0)];
    }).sort(function(a,b){return b[1]-a[1];});
    return panel('Lead progression by scenario',h`<div class="jp-ops-tools">${choiceControl('analytics-range','Lead intake period',reportRanges,days)}</div>${opsTable(['Scenario','New leads','Engaged','Advisor assigned','Emails sent'],rows,'Lead progression by scenario')}`,link('Agent performance','agents'));
  }
  var jstDisplay=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Tokyo',dateStyle:'medium',timeStyle:'short'});
  function when(at){return at&&Number.isFinite(new Date(at).valueOf())?jstDisplay.format(new Date(at))+' JST':'—';}
  function directory(s){
    var byEmail=new Map(demoAccounts.map(function(a){return [a.email,a];}));
    if(s.account&&!byEmail.has(s.account.email))byEmail.set(s.account.email,{...s.account,role:'Viewer',permissions:[]});
    for(var a of Object.values(s.members||{}))byEmail.set(a.email,a);
    return [...byEmail.values()];
  }
  pages.profile=function(ctx){
    var s=state(ctx),a=currentAccount(s);
    if(!a)return h`${head('Profile')}${empty('Sign in to view your account.')}`;
    return h`${head('Profile')}${panel(a.name,h`${factRows([['Email',a.email],['Role',a.role],['Assigned decisions',a.email===assignedReviewer.email?'G1–G5':'None'],['Workspace','Lead Management']])}
      ${form('profile-edit',field('Display name','name',a.name,'text',true),'Save profile')}`)}`;
  };
  pages.users=function(ctx){
    var s=state(ctx),actor=currentAccount(s);
    if(!may(s,'admin'))return '';
    var accounts=directory(s),editing=accounts.find(function(a){return a.email===s.ui.memberEdit;});
    if(editing||s.ui.memberEdit==='new'){
      return h`${head(editing?'Edit user':'Create user','',btn('Back to users','member-close'))}
        ${panel(editing?editing.email:'Account details',form(editing?'member-edit':'member-create',h`
          ${editing?h`<input type="hidden" name="email" value="${editing.email}">`:field('Email address','email','','email',true)}
          ${field('Display name','name',editing?.name,'text',true)}
          ${select('Role','role',['Viewer','Reviewer','Manager','Admin'],editing?.role||'Viewer')}
          ${select('Access','access',['Active','Inactive'],editing?.disabled?'Inactive':'Active')}
          ${field(editing?'New password (optional)':'Password','password','','password',!editing)}
          <p class="jp-muted jp-span">Use at least eight characters for a new password.</p>`,editing?'Save changes':'Create user'))}`;
    }
    return h`${head('Users','',btn('Create user','member-new',{primary:true}))}
      ${panel('Workspace accounts',opsTable(['User','Email','Role','Access','Manage'],accounts.map(function(a){
        return [a.name,a.email,a.role,a.disabled?'Inactive':'Active',a.email===actor.email?link('Profile','profile'):a.email===assignedReviewer.email?'Assigned reviewer':btn('Manage user','member-select',{id:a.email})];
      }),'Workspace accounts'))}
      <details class="jp-supporting"><summary>Access history</summary>${timeline(s.events.filter(function(e){return e.agent==='Access control';}))}</details>`;
  };
  function scanDormant(ctx,s,now){
      var scan=s.rules.scan;
      var dormant=active(s).filter(function(row){return ['Dormant','Not ready','Declined'].includes(row.stage)&&!row.advisor;});
      var start=dormant.findIndex(function(row){return row.id===scan.cursor;})+1;
      var candidates=dormant.slice(start).concat(dormant.slice(0,start)).slice(0,scan.limit),eligible=0;
      candidates.forEach(function(row){var e=revivalEligibility(s,row,new Date(now).toISOString());if(!e.reason){row.stage='Revival review';row.scenario='S4';row.revivalApproved=false;row.revivalSegment=e.segment;event(ctx,row,'A10','Runtime scan proposed revival for G3.');eligible++;}});
      Object.assign(scan,{lastAt:new Date(now).toISOString(),checked:candidates.length,eligible:eligible,cursor:candidates.at(-1)?.id});
      event(ctx,null,'A10','Dormant scan checked '+candidates.length+' candidates and requested '+eligible+' reviews.');
  }
  function runtimePanel(s){
    var r=s.rules.scan||{enabled:false,seconds:86400,limit:200};
    return panel('Workflow runtime',h`${form('runtime',h`${select('Enquiry intake','intake',[['manual','Manual start'],['auto','Run checks on capture']],s.rules.intake||'manual')}
      ${select('Scheduled email and cadence checks','timers',[['on','Run while workspace is open'],['off','Manual release and follow-up']],s.rules.timers===false?'off':'on')}
      ${select('Dormant scan','scan',['Off','On'],r.enabled?'On':'Off')}${field('Minimum scan interval · seconds','seconds',r.seconds,'number',true)}
      ${field('Maximum candidates per scan','limit',r.limit,'number',true)}`,'Save runtime settings')}
      <div class="jp-ops-tools">${btn('Run dormant scan','scan-dormant',{disabled:!r.enabled})}${link('Review revival candidates','revival')}</div>
      ${r.lastAt?h`<p>Last scan ${when(r.lastAt)} · ${r.checked} checked · ${r.eligible} sent for G3 review.</p>`:''}`);
  }
  // Agent identifiers in the standalone sample directory.
  var sharingAgents={'AG-JP-002':'advisor-tokyo','AG-JP-014':'advisor-osaka'};
  function sharingAdvisor(l){return l.source==='Advisor referral'?sharingAgents[l.referral?.trim().toUpperCase()]||null:null;}
  function advisorFor(s,l){return people.filter(function(p){return (l.source!=='Advisor referral'||p.id===sharingAdvisor(l))&&p.location===l.location&&p.language===l.language&&p.skills.includes(l.product)&&s.leads.filter(function(other){return other.advisor===p.id&&other.stage!=='Closed'&&other.stage!=='Customer';}).length+s.journeys.filter(function(j){return j.advisor===p.id&&j.outcome==='In progress';}).length<p.capacity;});}
  pages.handoff=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return l.stage==='Handoff review'||l.advisor||l.stage==='Allocation hold';});
    var selected=rows.find(function(l){return l.id===ctx.params.id;});if(selected)rows=[selected];return h`${head('Advisor workspace','',link('Applications & outcomes','applications'))}${customerInbox(ctx,s)}${rows.length?pageRows(ctx,rows,'handoff').map(function(l){var advisor=people.find(function(p){return p.id===l.advisor;}),eligible=advisorFor(s,l);return panel(l.name+' · '+l.id,h`<div class="jp-handoff-layout"><section><h3>Structured needs brief</h3><dl class="jp-dl">${[['Need / enquiry',l.needs],['Source & introducing agent',l.source+' · '+l.referral],['Sharing owner',l.owner],['Allocation rule',l.source==='Advisor referral'?'Return to introducing agent · '+(people.find(function(p){return p.id===sharingAdvisor(l);})?.name||'Agent ID requires confirmation'):'Match an eligible advisor'],['Location / language / skill',l.location+' / '+l.language+' / '+l.product],['Permission',l.consent?'Email · '+l.purposes.join(', '):l.consultationConsent?'Advisor callback requested · evidenced enquiry':'Not granted'],['Engagement score',l.score==null?'Missing':l.score+' · '+l.scoreSource],['Latest product interest',l.events.filter(function(e){return e.clickedLabel;}).sort(function(a,b){return Date.parse(b.at)-Date.parse(a.at);})[0]?.clickedLabel||l.product],['Reason for review',l.edgePromotion?'G5 promoted at '+l.edgePromotion.score+' / '+l.edgePromotion.threshold+' · '+l.edgePromotion.note:l.events.some(function(e){return e.type==='consultation_booked';})?'Consultation requested':l.score>=thresholdFor(s,l)?'Engagement score reached the handoff threshold':'Advisor review requested'],['Suggested talking point','Confirm needs, discuss suitable options and agree the next action.']].map(function(r){return h`<div><dt>${r[0]}</dt><dd>${r[1]}</dd></div>`;})}</dl></section><section class="jp-handoff-assignment">${advisor?h`<header><h3>${advisor.name}</h3>${tag('Assigned','green')}</header>
      <dl class="jp-contact-times"><div><dt>Response deadline</dt><dd>${new Date(l.deadline).toLocaleString('en-GB',{timeZone:'Asia/Tokyo'})} JST</dd></div><div><dt>First contact</dt><dd>${l.firstContact?new Date(l.firstContact).toLocaleString('en-GB',{timeZone:'Asia/Tokyo'}):'Not yet recorded'}</dd></div></dl>
      ${!l.firstContact?btn('Record first contact','first-contact',{id:l.id,primary:true}):link('Track application','applications',l.id,true)}${Date.parse(l.deadline)<Date.parse(workflowTime(ctx,l))&&!l.firstContact?h`<p class="jp-warning">Overdue — escalation required.</p>${btn('Escalate to team lead','escalate',{id:l.id})}`:''}`:form('allocate',h`<input type="hidden" name="lead" value="${l.id}">${eligible.length?select('Eligible advisor','advisor',eligible.map(function(p){return [p.id,p.name+' · '+p.location+' · '+p.language];}),eligible[0].id):h`<p class="jp-warning">${l.source==='Advisor referral'?'The introducing agent is unknown or currently ineligible. Confirm the agent ID, match and capacity before accepting.':'No eligible advisor has capacity. Keep on hold and escalate to the team lead.'}</p>`}${select('G4 decision','decision',[['accept','Accept handoff'],['reject','Reject handoff'],['hold','Hold / escalate']],'accept')}${area('Advisor decision / next action','note','',true)}`,eligible.length?'Accept handoff & assign':'Record allocation hold')}</section></div>`); }):empty('No leads are ready for advisor handoff. Run or review a lead first.')}${pager(ctx,rows,'handoff')}`;};
  function applicationCheckpoint(a){
    if(a.outcome!=='Pending')return null;
    if(a.identity==='Pending')return 'Identity checks';
    return a.underwriting==='Pending'?'Underwriting':null;
  }
  function applicationFollowUp(ctx,l,a){
    var checkpoint=applicationCheckpoint(a),task=a.followUp;
    if(!checkpoint)return '';
    var now=Date.parse(workflowTime(ctx,l)),since=Date.parse(a.checkpointAt||a.updatedAt||a.at);
    if(!(now-since>=48*3600000))return '';
    var owner=people.find(function(p){return p.id===(task?.checkpoint===checkpoint?task.owner:l.advisor);}),recommendation=checkpoint==='Identity checks'?'Confirm which identity documents are outstanding.':'Ask underwriting for the outstanding requirement and expected decision date.';
    return h`<section class="jp-followup" data-application-followup><h3>${checkpoint} follow-up</h3>
      <p>${recommendation}</p>${factRows([['Waiting since',when(since)],['Demo follow-up threshold','48 hours'],['Accountable advisor',owner?.name||'Unassigned'],['Status',task?.checkpoint===checkpoint?task.status:'Action required']])}
      ${task?.checkpoint===checkpoint?h`<p>Due ${when(task.dueAt)} · ${task.note}</p>${task.result?h`<p>Outcome · ${task.result}</p>`:''}${task.status==='Open'?form('complete-followup',h`<input type="hidden" name="application" value="${a.id}"><input type="hidden" name="taskId" value="${task.id}">${area('Follow-up result','note','',true)}`,'Record follow-up completed'):''}`:owner?form('application-followup',h`<input type="hidden" name="application" value="${a.id}"><input type="hidden" name="checkpoint" value="${checkpoint}">${field('Follow-up due date · Japan time','due',new Date(now+86400000).toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'}),'date',true)}${area('Next action','note',recommendation,true)}`,'Assign follow-up'):''}</section>`;
  }
  pages.applications=function(ctx){var s=state(ctx),selected=s.applications.filter(function(a){return a.lead===ctx.params.id;}),applications=selected.length?selected:s.applications,list=active(s).filter(function(l){return !!l.advisor&&l.firstContact&&!s.applications.some(function(a){return a.lead===l.id;});});return h`${head('Applications & outcomes','A handoff is not a policy sale. Track the application and record the actual outcome separately.')}${list.length?panel('Ready for application',h`<div class="jp-list">${list.map(function(l){return h`<div class="jp-list-row"><span><strong>${l.name}</strong><small>${l.id} · first contact recorded</small></span>${btn('Create application','application-create',{id:l.id,primary:true})}</div>`;})}</div>`):''}${applications.length?applications.map(function(a){var l=lead(ctx,a.lead);return panel(a.id+' · '+l.name,h`<div class="jp-row jp-wrap">${tag(a.outcome,tone(a.outcome))}${tag(l.source)}<span>Advisor: ${people.find(function(p){return p.id===l.advisor;})?.name||'Unassigned'}</span></div>${applicationFollowUp(ctx,l,a)}${a.outcome==='Pending'?form('application',h`<input type="hidden" name="application" value="${a.id}">${select('Identity checks','identity',['Pending','Complete'],a.identity)}${select('Underwriting','underwriting',['Pending','Approved','Declined'],a.underwriting)}${select('Outcome','outcome',['Pending','Sale','Declined','Withdrawn','Not ready'],'Pending')}${field('Policy / outcome reference','reference',a.reference)}${area('Next action / outcome reason','note',a.note,true)}`,'Record application outcome'):h`<dl class="jp-dl"><div><dt>Outcome reference</dt><dd>${a.reference}</dd></div><div><dt>Reason / next action</dt><dd>${a.note}</dd></div></dl>${link(a.outcome==='Sale'?'Customer servicing':'Follow-up options',a.outcome==='Sale'?'customers':'revival',l.id,true)}`}`); }):empty('No applications yet. Accept an advisor handoff and record first contact. Pending applications stay open.')}`;};
  pages.revival=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return ['Dormant','Not ready','Declined','Withdrawn','Paused','Closed'].includes(l.stage);});return h`${head('Non-converted leads & revival','Use the reason for non-conversion to choose a permitted next step.')}${rows.length?pageRows(ctx,rows,'revival').map(function(l){return panel(l.name+' · '+l.id,h`${tag(l.stage,tone(l.stage))}<p>${l.reason||'A reason has not been recorded yet.'}</p>${revivalFacts(s,l,workflowTime(ctx))}${form('revival',h`<input type="hidden" name="lead" value="${l.id}">${select('Next action','next',[['nurture','Continue nurturing / S4 revival'],['pause','Pause for later'],['close','Close with no further contact']],'pause')}${select('Segment from the source record','segment',[['','Awaiting supplied segment']].concat(Object.entries(revivalSegments)),revivalEligibility(s,l,workflowTime(ctx)).segment)}${field('Follow-up date','date',l.followUpDate||'','date')}${area('Reason and restart conditions','reason',l.reason,true)}`,'Record follow-up decision')}`); }):empty('No non-converted leads need a follow-up decision.')}${pager(ctx,rows,'revival')}`;};
  var customerIntents = ['Onboarding','Renewal','Retention','Additional product needs','Referral'];
  var serviceSignals={
    renewal:['Renewal notice','Renewal'],cost:['Premium affordability concern','Retention'],
    cover:['Customer requested a coverage review','Additional product needs'],intro:['Customer requested an introduction','Referral']
  };
  function customerOpportunity(l,policy){
    var signal=l.serviceSignal,kind=signal&&serviceSignals[signal.type]?.[1];
    if(kind&&signal.reference)return {kind:kind,evidence:serviceSignals[signal.type][0]+' · '+signal.reference,detail:signal.note};
    if(policy?.reference)return {kind:'Onboarding',evidence:'Issued policy · '+policy.reference,detail:'Confirm the customer received the policy documents and understands the next servicing step.'};
    return null;
  }
  function customerPurpose(intent) {
    return ['Onboarding','Renewal','Retention'].includes(intent) ? 'servicing' : 'marketing';
  }
  var advisorQuestions={
    Onboarding:'Which policy details or documents would you like to go through first?',
    Renewal:'Has anything changed that we should review before renewal?',
    Retention:'What concern would you like your servicing advisor to address?',
    'Additional product needs':'What has changed in your needs since the original enquiry?',
    Referral:'How would you like to make the introduction, and what may we share?'
  };
  function customerInsight(l,j) {
    return h`<dl class="jp-dl"><div><dt>Enquiry on file</dt><dd>${j.needAtReview||l.needs||'No need recorded yet.'}</dd></div><div><dt>Opportunity selected</dt><dd>${j.kind} · ${l.product}</dd></div><div><dt>Advisor talking point</dt><dd>${j.note}</dd></div><div><dt>Suggested opening question</dt><dd>${advisorQuestions[j.kind]}</dd></div>${j.evidence?h`<div><dt>Evidence used for this brief</dt><dd>${j.evidence}</dd></div>`:''}<div><dt>Contact permission</dt><dd>${permissionHold(l,j.purpose) || 'Email permitted for '+j.purpose}</dd></div><div><dt>Permission evidence</dt><dd>${l.consentSource||'Missing'}</dd></div><div><dt>Servicing owner</dt><dd>${j.owner}</dd></div></dl>`;
  }
  var customerPreview;
  function customerTourWorkspace(step) {
    if (customerPreview && customerPreview.customerTour === step) return customerPreview;
    var sample = window.AIAE_JAPAN_DATASET;
    var original = sample.journeys.find(function(j){return j.lead==='JP-1009';});
    var fresh=step==='JP-CUSTOMERS'||!customerPreview;
    var customer = A.util.clone(fresh?sample.leads.find(function(l){return l.id===original.lead;}):customerPreview.leads[0]);
    customer.serviceSignal={type:'cost',reference:'DEMO-SVC-1009',note:'Haruka asked whether the premium would still fit her household budget.',at:'2026-12-01T10:00:00+09:00'};
    var previous = customerPreview && customerPreview.journeys.at(-1);
    var journey = A.util.clone(step==='JP-CUSTOMERS' || !previous ? original : previous);
    if(!previous||step==='JP-CUSTOMERS'){
      var opportunity=customerOpportunity(customer);
      Object.assign(journey,{kind:opportunity.kind,purpose:customerPurpose(opportunity.kind),evidence:opportunity.evidence+' · '+opportunity.detail,note:'Discuss the customer’s premium concern and agree a servicing follow-up.'});
    }
    journey.outcome = 'In progress';
    if (step==='JP-CUSTOMER-INBOX') {
      if(!journey.advisor && journey.decision!=='hold'){
        journey.advisor=customer.advisor;journey.decision='accept';journey.decisionNote='Guided example · advisor match and servicing permission confirmed.';
      }
    }
    else delete journey.advisor;
    customerPreview = Object.assign({},sample,{customerTour:step,leads:[customer],journeys:step==='JP-CUSTOMER-INTENT'?[]:[journey],
      ui:Object.assign({},sample.ui,{pages:{},lead:customer.id}),visited:[],events:fresh?[]:customerPreview.events.slice(),applications:sample.applications.filter(function(a){return a.lead===customer.id;})});
    return customerPreview;
  }
  var blueprintPreview;
  function blueprintWorkspace(step){
    if(blueprintPreview?.blueprintTour===step)return blueprintPreview;
    var sample=window.AIAE_JAPAN_DATASET,id='DEMO-REF-001';
    var s={blueprintTour:step,leads:[],events:[],visited:[],journeys:[],campaigns:[],applications:[],
      metadata:sample.metadata,ui:{...sample.ui,lead:id,pages:{}},rules:{...sample.rules,scoringPolicy:'supplied',now:'10:00'}};
    initializeRules(s.rules,true);
    function simulate(at,effect){
      if(effect.values)effect.values.lead=id;
      simulateS1(s,{...effect,at:at,leadId:id,actor:reviewForms.includes(effect.form)?assignedReviewer:null});
    }
    for(var [key] of A.blueprintReferralTour){
      var at='2026-12-'+(['delayed','task','complete'].includes(key)?'04':'01')+'T10:'+String(A.blueprintReferralTour.findIndex(function(row){return row[0]===key;})).padStart(2,'0')+':00+09:00';
      s.asOf=at;
      var l=s.leads[0],a=s.applications[0];
      switch(key){
        case 'capture':simulate(at,{form:'capture',values:{...A.japanS1Tour.enquiry,name:'Yuna Mori',email:'yuna.referral@example.test',source:'Advisor referral',referral:'AG-JP-002',consent:true,needs:'Compare life cover after a referral from my Tokyo advisor.'}});break;
        case 'verify':simulate(at,{form:'demo-score',values:{score:.82,reference:'JP-BATCH-014 · row 18'}});break;
        case 'persona':simulate(at,{form:'verify-score',values:{receipt:l.pendingScore.id,decision:'accept',note:'Matched the lead and value to row 18.'}});break;
        case 'return':simulate(at,{form:'review',values:{scenario:'S1',decision:'approve',note:'Confirmed the survey and referral context.'}});break;
        case 'assigned':simulate(at,{form:'allocate',values:{advisor:'advisor-tokyo',decision:'accept',note:'Returned to the eligible introducing advisor.'}});
          simulate(at,{command:'first-contact'});simulate(at,{command:'application-create'});
          simulate(at,{form:'application',values:{application:s.applications[0].id,identity:'Complete',underwriting:'Pending',outcome:'Pending',reference:'',note:'Identity evidence accepted. Awaiting underwriting.'}});break;
        case 'task':simulate(at,{form:'application-followup',values:{application:a.id,checkpoint:'Underwriting',due:'2026-12-05',note:'Request the outstanding underwriting requirement and decision date.'}});break;
        case 'complete':simulate(at,{form:'complete-followup',values:{application:a.id,taskId:a.followUp.id,note:'Underwriting confirmed the required document. The advisor will collect it.'}});break;
      }
      if(step==='JP-BRD-'+key)break;
    }
    blueprintPreview=s;return s;
  }
  var youngPreview;
  function youngTourWorkspace(step){
    if(youngPreview?.youngTour===step)return youngPreview;
    var sample=window.AIAE_JAPAN_DATASET,id='DEMO-S1-001';
    var s={youngTour:step,leads:[],events:[],visited:[],journeys:[],campaigns:[],applications:[],
      metadata:sample.metadata,ui:{...sample.ui,lead:id,pages:{}},rules:{...sample.rules,now:'10:00'}};
    initializeRules(s.rules,true);
    for(var [key] of A.japanYoungTour){
      var day=['cadence-due','email2-approved','email2-sent','edge','threshold','assigned'].includes(key)?4:1;
      var at='2026-12-0'+day+'T10:'+String(A.japanYoungTour.findIndex(function(row){return row[0]===key;})).padStart(2,'0')+':00+09:00';
      var l=s.leads[0],m=l?.messages.at(-1),effect=null;
      switch(key){
        case 'capture':effect={form:'capture',values:{...A.japanS1Tour.enquiry,consent:false,emailLanguage:'English'}};break;
        case 'persona':effect={form:'consent',values:{permission:'granted',marketing:true,evidence:'Maya’s recorded quote consent'}};break;
        case 'draft':break;
        case 'changes':effect={form:'review',values:{decision:'changes',note:'Invite Maya to compare affordable cover with an advisor.'}};break;
        case 'approval':case 'email2-approved':effect={form:'review',values:{decision:'approve',facts:true,message:key==='approval'?'Hello Maya, would you like an advisor to help you compare affordable life cover?':m.text,note:'Recipient, wording and disclosure checked.'}};break;
        case 'send':case 'email2-sent':effect={command:'send'};break;
        case 'click':effect={command:'simulate-event',event:'email_clicked',product:'Life'};break;
        case 'cadence-due':effect={command:'cadence'};break;
        case 'threshold':effect={form:'review',values:{decision:'approve',snapshot:reviewSnapshot(s,l),note:'Product interest and the stated budget justify an advisor conversation.'}};break;
        case 'assigned':effect={form:'allocate',values:{decision:'accept',advisor:'advisor-tokyo',note:'Tokyo, language, product and capacity checked.'}};break;
      }
      if(effect){if(effect.values)effect.values.lead=id;simulateS1(s,{...effect,leadId:id,at:at,actor:['review','allocate'].includes(effect.form)?assignedReviewer:null});}
      if(step==='JP-WALK-S1-'+key)break;
    }
    youngPreview=s;return s;
  }
  var revivalPreview;
  function revivalTourWorkspace(step) {
    if(revivalPreview?.revivalTour===step)return revivalPreview;
    var sample=window.AIAE_JAPAN_DATASET, l=A.util.clone(sample.leads.find(function(row){return row.id==='JP-1004';}));
    var workspace=Object.assign({},sample,{revivalTour:step,leads:[l],events:[],visited:[],journeys:[],campaigns:[],applications:[],
      ui:Object.assign({},sample.ui,{lead:l.id,pages:{}}),rules:Object.assign({},sample.rules)});
    initializeRules(workspace.rules,true);
    var changes={
      request:{form:'revival',values:{next:'nurture',segment:'P2',reason:l.reason}},
      content:{form:'review',values:{decision:'approve',note:'Inactivity, P2 segment and contact eligibility verified.'}},
      scheduled:{form:'review',values:{decision:'approve',facts:true,note:'Illustration invitation and product disclosure checked.'}},
      sent:{command:'send'}, booking:{command:'simulate-event',event:'consultation_booked'},
      assigned:{form:'allocate',values:{decision:'accept',advisor:'advisor-tokyo',note:'Booked consultation. Tokyo, language, product and capacity confirmed.'}},
      contact:{command:'first-contact'},application:{command:'application-create'},
      outcome:{form:'application',values:{identity:'Complete',underwriting:'Pending',outcome:'Not ready',reference:'TEST-OUTCOME-S4-01',note:'Keiko wants to review affordability before proceeding. Advisor to wait for her next request.'}}
    };
    for(var i=0;i<A.japanRevivalTour.length;i++){
      var key=A.japanRevivalTour[i][0],effect=changes[key];
      if(effect){
        if(effect.values){effect.values.lead=l.id;if(key==='scheduled')effect.values.message=l.messages.at(-1).text;
          if(key==='outcome')effect.values.application=workspace.applications[0].id;}
        simulateS1(workspace,Object.assign({leadId:l.id,at:'2026-12-09T10:'+String(i).padStart(2,'0')+':00+09:00',actor:effect.form==='review'||effect.form==='allocate'?assignedReviewer:null},effect));
      }
      if(step==='JP-S4-'+key)break;
    }
    revivalPreview=workspace;
    return workspace;
  }
  var customerResults={
    Onboarding:['Servicing completed','Follow-up agreed','No further need'],Renewal:['Renewal confirmed','Follow-up agreed','No further need'],
    Retention:['Retention confirmed','Follow-up agreed','No further need'],'Additional product needs':['Additional need confirmed','Follow-up agreed','No further need'],Referral:['Referral agreed','Follow-up agreed','No further need']
  };
  function customerInbox(ctx,s) {
    var cases = s.journeys.filter(function(j){return j.advisor && (!ctx.params.id||j.lead===ctx.params.id) && (j.outcome==='In progress'||j.lead===ctx.params.id||s.customerTour==='JP-CUSTOMER-INBOX');});
    if (!cases.length) return s.customerTour==='JP-CUSTOMER-INBOX'?panel('Handoff on hold',h`<div data-tour="customer-inbox"><p>${s.journeys[0]?.decisionNote||'The brief has no assigned advisor.'}</p></div>`):'';
    return panel('Customer handoffs',h`<div data-tour="customer-inbox">${cases.map(function(j){
      var l=lead(ctx,j.lead), advisor=people.find(function(p){return p.id===j.advisor;});
      return h`<article class="jp-customer-case"><h3>${l.name} · ${j.kind}</h3><p>Assigned to ${advisor.name}</p>${j.decisionNote?h`<p><strong>Handoff decision</strong> · ${j.decisionNote}${j.reviewer?' Reviewed by '+j.reviewer+'.':''}${j.deadline?' Response due '+when(j.deadline)+'.':''}</p>`:''}${customerInsight(l,j)}${j.outcome==='Complete'?h`<p><strong>Outcome recorded</strong> · ${j.resultType?j.resultType+' · ':''}${j.result}</p>`:form('customer-outcome',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="caseId" value="${j.id}">${select('Customer outcome','resultType',customerResults[j.kind]||customerResults.Onboarding,'Follow-up agreed')}${area('What happened?','note',s.customerTour?'Customer agreed to discuss premium affordability with the servicing advisor.':'',true)}`,'Record outcome')}</article>`;
    })}</div>`);
  }
  pages.customers=function(ctx) {
    var s=state(ctx), list=active(s).filter(function(l){return l.relationship==='Existing customer'||l.stage==='Customer';});
    var l=list.find(function(row){return row.id===(ctx.params.id||s.ui.lead);}) || list[0];
    if (!l) return h`${head('Customer servicing')}${empty('Customers appear here after a confirmed match or a policy sale.')}`;
    var cases=s.journeys.filter(function(j){return j.lead===l.id;}).slice().reverse();
    var latest=cases[0],policy=s.applications.find(function(a){return a.lead===l.id && a.outcome==='Sale';});
    var opportunity=customerOpportunity(l,policy);
    var step=ctx.params.tourId, guidedPhase={'JP-CUSTOMERS':0,'JP-CUSTOMER-PROFILE':0,'JP-CUSTOMER-INTENT':1,'JP-CUSTOMER-BRIEF':2,'JP-CUSTOMER-HANDOFF':3,'JP-CUSTOMER-INBOX':4};
    var progress=s.customerTour?guidedPhase[step]:latest?(latest.outcome==='Complete'?4:latest.advisor?3:2):0;
    return h`${head('Customer servicing','',link('Back to '+l.name,'lead',l.id))}<ol class="jp-customer-progress" aria-label="Customer journey">${['Understand customer','Identify opportunity','Prepare advisor insight','Hand off','Record outcome'].map(function(label,i){return h`<li class="${i<=progress?'is-reached':''}" aria-current="${i===progress?'step':'false'}">${label}</li>`;})}</ol><div data-tour="customer-picker"><label class="jp-field">Existing customer<select data-action="jp-action" data-command="select-lead">${list.map(function(row){return h`<option value="${row.id}"${row.id===l.id?A.util.raw(' selected'):''}>${row.name} · ${row.id}</option>`;})}</select></label></div>
      ${panel(l.name,h`<div data-tour="customer-profile"><dl class="jp-dl"><div><dt>Policy / relationship evidence</dt><dd>${policy?policy.reference+' · '+policy.underwriting:l.relationship}</dd></div><div><dt>Enquiry source</dt><dd>${l.source} · ${l.referral}</dd></div><div><dt>Recorded need</dt><dd>${l.needs||'No need recorded yet.'}</dd></div><div><dt>Product</dt><dd>${l.product}</dd></div><div><dt>Contact permission</dt><dd>${l.consent?l.purposes.join(', ')||'No purpose recorded':'No email permission'}</dd></div><div><dt>Servicing owner</dt><dd>${l.owner}</dd></div></dl><div class="jp-row jp-wrap">${link('View lead record','lead',l.id)}${link('Contact preferences','consent',l.id)}</div></div>`)}
      ${panel('Identify the opportunity',h`<div data-tour="customer-intent">
      ${opportunity?h`<div class="jp-evidence-block"><h3>Suggested conversation · ${opportunity.kind}</h3><p>${opportunity.detail}</p>${factRows([['Evidence',opportunity.evidence],['Contact permission',permissionHold(l,customerPurpose(opportunity.kind))||'Permitted for '+customerPurpose(opportunity.kind)]])}</div>`:h`<p>Record the customer’s request or policy evidence to identify an opportunity.</p>`}
      ${!s.customerTour?h`<details class="jp-supporting"><summary>Record a servicing signal</summary>${form('servicing-signal',h`<input type="hidden" name="lead" value="${l.id}">${select('Observed signal','type',Object.keys(serviceSignals).map(function(k){return [k,serviceSignals[k][0]];}),'renewal')}${field('Source or interaction reference','reference','','text',true)}${area('What was recorded?','note','',true)}`,'Save servicing evidence')}</details>`:''}${form('customer',h`<input type="hidden" name="lead" value="${l.id}">${select('What does the customer need?','journey',customerIntents,opportunity?.kind||'Onboarding')}${area('What should the advisor discuss?','note',s.customerTour?'Discuss Haruka’s premium concern and agree a servicing follow-up.':'',true)}`,'Prepare advisor brief')}</div>`)}
      ${cases.map(function(j,i){
        var eligible=advisorFor(s,l), hold=permissionHold(l,j.purpose), advisor=people.find(function(p){return p.id===j.advisor;});
        return panel('Advisor brief · '+j.kind,h`<div${i===0?A.util.raw(' data-tour="customer-brief"'):''}>${customerInsight(l,j)}</div>
          ${j.outcome==='Complete'?h`<p><strong>Completed</strong> · ${j.resultType?j.resultType+' · ':''}${j.result||'Completion recorded'}</p>`:advisor?h`<p>Assigned to ${advisor.name}</p>${link('Open advisor workspace','handoff',l.id)}`:h`<div${i===0?A.util.raw(' data-tour="customer-handoff"'):''}>${j.decision==='hold'?h`<p class="jp-warning">Handoff on hold · ${j.decisionNote}</p>`:''}${hold?h`<p class="jp-warning">${hold}</p>${link('Review contact preferences','consent',l.id)}`:eligible.length?form('customer-handoff',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="caseId" value="${j.id}">${select('Handoff decision','decision',[['accept','Accept and assign'],['hold','Hold for clarification']],'accept')}${area('Decision note','note',j.decisionNote||'',false)}${select('Advisor','advisor',eligible.map(function(p){return [p.id,p.name+' · '+p.location];}),eligible[0].id)}`,'Hand off to advisor'):h`<p>No matching advisor has capacity. This brief stays open.</p>`}</div>`}`);
      })}`;
  };
  function firstContactSummary(s){
    var measured=active(s).filter(function(l){return l.advisor&&l.firstContact&&Number.isFinite(Date.parse(l.assignedAt))&&Date.parse(l.firstContact)>=Date.parse(l.assignedAt)&&Number.isFinite(Date.parse(l.deadline));});
    var onTime=measured.filter(function(l){return Date.parse(l.firstContact)<=Date.parse(l.deadline);}).length;
    var totalMinutes=measured.reduce(function(n,l){return n+(Date.parse(l.firstContact)-Date.parse(l.assignedAt))/60000;},0);
    var withoutBasis=active(s).filter(function(l){return l.advisor&&l.firstContact;}).length-measured.length;
    return panel('Time to first contact',h`${factRows([['Completed contacts within their assigned deadline',measured.length?onTime+' of '+measured.length:'No measured contacts'],['Average from assignment to first contact',measured.length?Math.round(totalMinutes/measured.length)+' minutes':'—'],['Completed contacts missing valid timing evidence',withoutBasis]])}<p class="jp-muted">All recorded lead handoffs. Open assignments appear under Awaiting first contact.</p>`);
  }
  pages.analytics=function(ctx){var s=state(ctx),sources=Array.from(new Set(active(s).map(function(l){return l.source;})));return h`${head('Attribution & outcomes','Follow each source through lead creation, advisor handoff, application and recorded sale.',btn('Export report','export',{icon:'download'}))}${kpis(s)}${panel('Imported engagement',h`<div class="jp-metrics-strip">${Object.entries(s.metadata.counts.analyticsTypes).map(function(row){return h`<div><strong>${row[1]}</strong><span>${row[0]}</span></div>`;})}</div><p class="jp-muted">${s.metadata.counts.analyticsLinkage.matched} events linked to a unique quote; ${s.metadata.counts.analyticsLinkage.unmatched} unmatched and ${s.metadata.counts.analyticsLinkage.ambiguous} ambiguous events retained for reconciliation. ${s.metadata.counts.eventsBeforeIntake} linked events precede their enquiry. Source events do not establish consent or a policy sale.</p>`)}${panel('Source-to-outcome reporting',h`<div class="jp-table-wrap"><table class="jp-table"><thead><tr><th>Source</th><th>Leads</th><th>Handoffs</th><th>Applications</th><th>Policy sales</th><th>Awaiting first contact</th></tr></thead><tbody>${sources.map(function(source){var list=active(s).filter(function(l){return l.source===source;}),ids=list.map(function(l){return l.id;}),apps=s.applications.filter(function(a){return ids.includes(a.lead);});return h`<tr><td>${source}</td><td>${list.length}</td><td>${handoffCount(s,list)}</td><td>${apps.length}</td><td>${apps.filter(function(a){return a.outcome==='Sale';}).length}</td><td>${list.filter(function(l){return l.advisor&&!l.firstContact;}).length}</td></tr>`;})}</tbody></table></div><p class="jp-muted">Totals are derived from the visible sample records. Duplicate merges keep original source attribution in the lead history. Pending and missing outcomes remain separate from recorded sales.</p>`)}${analyticsProgress(s)}${firstContactSummary(s)}${panel('Pending outcomes to reconcile',h`<div class="jp-list">${s.applications.filter(function(a){return a.outcome==='Pending';}).map(function(a){return h`<div class="jp-list-row"><span>${a.id} · ${lead(ctx,a.lead).name}</span>${link('Review application','applications',a.lead)}</div>`;})}${!s.applications.some(function(a){return a.outcome==='Pending';})?empty('No pending application outcomes.'):''}</div>`)}${panel('Nurture outcomes',h`<div class="jp-metrics-strip">${['Sent','Scheduled','Held','Stopped'].map(function(status){return h`<div><strong>${s.leads.reduce(function(n,l){return n+l.messages.filter(function(m){return m.status===status;}).length;},0)}</strong><span>${status}</span></div>`;})}</div>`)}`;};
  pages.settings=function(ctx){var s=state(ctx),r=s.rules,account=currentAccount(s);return h`${head('Settings')}${panel('Contact rules',form('settings',h`${select('Score source','scoringPolicy',[['engagement','Japan persona and engagement events'],['supplied','Supplied score feed']],r.scoringPolicy)}${select('Time zone','timezone',['Asia/Tokyo'],'Asia/Tokyo')}${field('Quiet hours start','quietStart',r.quietStart,'time',true)}${field('Quiet hours end','quietEnd',r.quietEnd,'time',true)}${field('Minimum dormant interval · days','dormancyDays',r.dormancyDays??180,'number',true)}${field('Fallback message limit · supplied score mode','limit',r.limit,'number',true)}${field('Priority threshold (supplied score)','threshold',r.threshold,'number',true)}${field('Advisor response SLA · hours','sla',r.sla,'number',true)}${field('Simulated contact clock · JST','now',r.now,'time',true)}${select('Simulated delivery result','delivery',[['success','Successful delivery'],['failure','Delivery failure']],r.delivery||'success')}<p class="jp-muted jp-span">Japan journeys use the cadence, threshold and contact limit configured for each scenario below.</p>`,'Apply controls'))}${scenarioSettings(s)}${runtimePanel(s)}${may(s,'admin')?link('Manage users','users'):''}${panel('Account',h`<div data-tour="jp-account"><p>${account?account.name+' · '+account.role:'Guided preview · read-only'}</p><p>${account?account.email:''}</p><div class="jp-row">${link('Open profile','profile')}${btn('Sign out','signout')}${btn('Export workspace','export-workspace')}${btn('Reset sample workspace','reset')}</div></div>`)}`;};
  var navCollapsed=false;
  try {navCollapsed=localStorage.getItem('metlife.lead-management.nav-collapsed')==='1';} catch(e){}
  var mobileNav=window.matchMedia('(max-width:1023px)');
  function setNavigation(open,focus){
    var app=document.querySelector('.jp-app');
    if(!app)return;
    app.toggleAttribute('data-nav-open',open);
    app.querySelector('.jp-main').inert=open;
    var toggle=app.querySelector('.jp-nav-open');
    toggle.setAttribute('aria-expanded',String(open));
    if(focus)(open?app.querySelector('.jp-nav-close'):toggle).focus();
  }
  mobileNav.addEventListener('change',function(){setNavigation(false,false);});
  document.addEventListener('keydown',function(ev){
    if(ev.key==='Escape' && document.querySelector('.jp-app[data-nav-open]')){setNavigation(false,true);}
  });
  var screenHeadings={
    dashboard:['Dashboard','Lead counts, recent activity and the decisions that need attention.'],
    leads:['All leads','Lead records across seven scenarios.'],
    reviews:['Human review queue','Human-in-the-loop gates awaiting review.'],
    'review-detail':['Review detail','Review the evidence and record a decision.'],
    customers:['Customer servicing','Customer needs, servicing opportunities and advisor briefs.'],
    handoff:['Advisor workspace','Reviewed handoffs, assignments and first contact.'],
    applications:['Applications & outcomes','Track underwriting, decisions and policy outcomes.'],
    analytics:['Analytics','Source attribution and recorded outcomes.'],
    lead:['Lead details','Lead profile, agent pipeline and communication history.']
  };
  var preferredTheme;
  try{preferredTheme=localStorage.getItem('metlife.japan.theme');}catch(e){}
  function notifications(s){
    var email=currentAccount(s)?.email,read=s.ui.noticeRead?.[email]||{};
    var counts={New:0,G1:0,G2:0,G3:0,G4:0,G5:0};
    active(s).forEach(function(l){var key=pendingGate(l)||(l.stage==='New'?'New':null);if(key)counts[key]++;});
    counts.G3+=s.campaigns.filter(function(c){return c.status==='Review';}).length;
    counts.G4+=pendingCustomerBriefs(s).length;
    var day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo'}).format(Date.now());
    return Object.entries(counts).filter(function(pair){return pair[1]>0;}).map(function(pair){
      var stamp=day+'|'+pair[1];return {key:pair[0],count:pair[1],stamp:stamp,read:read[pair[0]]===stamp,label:pair[0]==='New'?'New leads awaiting checks':pair[0]+' · '+nodeLabel(pair[0])};
    });
  }
  function currentTheme(s){return preferredTheme||s.ui.theme||'light';}
  function shell(ctx,screen,body){
    var s=state(ctx),account=currentAccount(s),unread=notifications(s).filter(function(n){return !n.read;}).length;
    var meta=screen==='users'?['Users','']:screenHeadings[screen]||[screens.find(function(row){return row[0]===screen;})?.[1]||'Workspace',''];
    var back=!A.tour.isGuidedStep(ctx) && !(screen==='users'&&s.ui.memberEdit) && workspaceBack(ctx,screen);
    function navItem(item){
      var parent=screen==='applications'?'reviews':parentScreens[screen];
      var current=(parent||screen)===item[0];
      return h`<button type="button" data-action="jp-go" data-screen="${item[0]}" title="${uiLabel(item[1])}" aria-label="${uiLabel(item[1])}"${current?A.util.raw(' aria-current="page"'):''}>
        ${icon(item[2])}<span>${uiLabel(item[1])}</span>${item[0]==='reviews'?h`<small>${pendingReviewCount(s)}</small>`:''}</button>`;
    }
    return h`<div class="jp-app" data-screen-name="${screen}" data-theme="${currentTheme(s)}" data-rail="${String(navCollapsed)}">
      <header class="jp-topbar">
        <button type="button" class="jp-icon-button jp-nav-open" data-action="jp-action" data-command="nav-open" aria-label="Open navigation" aria-expanded="false" aria-controls="jp-navigation">${icon('menu',20)}</button>
        <div class="jp-screen-name"><strong>${uiLabel(meta[0])}</strong>${meta[1]?h`<small>${meta[1]}</small>`:''}</div>
        <div class="jp-header-actions">${languageControl()}<button class="jp-icon-button" data-action="jp-go" data-screen="settings" aria-label="Settings">${icon('settings',18)}</button><button class="jp-icon-button jp-notifications" data-action="jp-action" data-command="notifications" aria-label="Notifications · ${unread} unread groups">${icon('bell',18)}${unread?h`<i aria-hidden="true"></i>`:''}</button>
          <button class="jp-icon-button" data-action="jp-action" data-command="theme" aria-label="Toggle theme">${icon(currentTheme(s)==='dark'?'sun':'moon',18)}</button>
          ${account?h`<button type="button" class="jp-account-chip" data-action="jp-go" data-screen="profile" aria-label="Open profile"><span class="jp-avatar" title="${account.name+' · '+account.role}">${account.name.split(/\s+/).slice(0,2).map(function(word){return word[0];}).join('')}</span><span><strong>${account.name}</strong><small>${account.role}</small></span></button>${btn('Sign out','signout',{ghost:true})}`:link('Sign in','login')}</div>
      </header>
      <aside id="jp-navigation" class="jp-sidebar" aria-label="Workspace navigation"><button type="button" class="jp-icon-button jp-nav-close" data-action="jp-action" data-command="nav-close" aria-label="Close navigation">${icon('x',18)}</button>
        <button type="button" class="jp-side-brand" data-action="jp-go" data-screen="dashboard" aria-label="Lead Management dashboard"><img src="assets/images/japan/brand.png" alt=""><span><strong>MetLife</strong><small>Lead Management Platform</small></span></button>
        <nav aria-label="Lead Management application">${nav.map(navItem)}${may(s,'admin')?navItem(['users','Users','users']):''}</nav>
      </aside>
      <button type="button" class="jp-nav-rail" data-action="jp-action" data-command="nav-rail" aria-expanded="${String(!navCollapsed)}" aria-label="${navCollapsed?'Expand navigation':'Collapse navigation'}" aria-controls="jp-navigation">${icon('chevron-left',16)}</button>
      <button type="button" tabindex="-1" class="jp-nav-scrim" data-action="jp-action" data-command="nav-close" aria-label="Close navigation"></button>
      <div class="jp-main"><main id="main" class="jp-content"${s.s1Replay?h` data-s1-step="${s.s1Replay.id}" data-s1-stage="${ctx.params.tourId}"`:''} data-tour="jp-workspace-content">${back?h`<button type="button" class="jp-btn jp-back" data-action="jp-back">${icon('arrow-left',16)} Back to ${routeLabel(back.screen)}</button>`:''}${s.s1Replay?'':s.blueprintTour?h`<p class="jp-demo-context">Yuna Mori · Agent referral · Supplied-score scenario</p>`:s.youngTour?h`<p class="jp-demo-context">Maya Sato · Japan reference · Young professional · Simulated 1–4 December 2026</p>`:s.revivalTour?h`<p class="jp-demo-context">Keiko Jozuka · Japan reference · Dormant revival · Simulated 9 December 2026</p>`:s.customerTour?h`<p class="jp-muted">Sample customer journey · Enter your own decision or use Next to follow the worked example.</p>`:!account?h`<p class="jp-muted">Read-only preview with sample data. Sign in to make changes in the demo workspace.</p>`:!may(s,'operate')&&!may(s,'review')?h`<p class="jp-muted">Read-only access · ${account.role}</p>`:''}${body}</main></div></div>`;
  }

  function availableScreens(ctx){var list=screens.concat([['lead','Lead details','users'],['scope','Project scope','grid']]);return A.tour.audience(ctx)==='full'?screens:list.filter(function(s){return A.tour.allows('prototype',{jpScreen:s[0]},ctx);});}
  function render(ctx){
    if (ctx.params.surface === 'lead-gen') {
      fieldSerial = 0;
      document.title = 'Lead Gen form · Lead Management';
      return renderLeadGen(ctx);
    }
    var screens=availableScreens(ctx);fieldSerial=0;var s=state(ctx),screen=currentScreen(ctx),info=screens.find(function(n){return n[0]===screen;});if(!s.visited.includes(screen)){s.visited.push(screen);save(ctx);}document.title=(info?info[1]:screen==='users'?'Users':screen==='review-detail'?'Review detail':'Lead details')+' · Lead Management';return h`<div class="jp-product">${screen==='login'?pages.login(ctx):shell(ctx,screen,(pages[screen]||pages.dashboard)(ctx))}</div>`;}
  function search(ctx,el){var s=state(ctx);if(!mayView(ctx,s))return;s.ui.q=el.value;s.ui.pages.leads=0;var list=filteredLeads(s),host=document.querySelector('[data-jp-lead-results]');if(host)host.innerHTML=String(leadResults(ctx,list));save(ctx);}
  function action(ctx,el){
    var s=state(ctx),command=el.dataset.command,simulation=ctx[walkthroughRun];
    if(!simulation&&!mayUseAction(ctx,s,command))return fail('This action requires an authorised demo account.');
    if(command==='toggle-demo-generator'){
      var generator=document.getElementById(el.getAttribute('aria-controls'));
      generator.hidden=!generator.hidden;
      el.setAttribute('aria-expanded',String(!generator.hidden));
      return;
    }
    var l=lead(ctx,s.leads.some(function(row){return row.id===el.dataset.id;})?el.dataset.id:null);
    if(command==='demo-mode'){setDemoOpen(el.getAttribute('aria-expanded')!=='true',l,s);return;}
    if(command==='demo-step' || command==='demo-copy'){
      if(!may(s,'operate') || el.dataset.id!==l.id)return fail('Select a lead with an operator account.');
      if(command==='demo-step')return advanceDemo(ctx,s,l,el);
      var age=Number(l.survey?.age);
      var copy=captureLead(ctx,{type:'quote',name:l.name+' (practice)',email:A.util.uid('practice')+'@example.test',phone:'',consent:false,
        age:Number.isInteger(age)&&age>=18&&age<=100?age:28,ans3:l.survey?.ans3||'C',ans4:l.survey?.ans4||'No',product:l.product,location:l.location,
        needs:l.needs||'Compare cover options.',source:'Quote form',referral:'DEMO',emailLanguage:l.emailLanguage},fail);
      copy.demoBatchId=A.util.uid('PRACTICE');copy.practiceSource=l.id;
      event(ctx,copy,'A0','Email practice lead created from '+l.id+'.');
      go(ctx,'lead',copy.id);refreshDemo(el,copy,s);return;
    }
    if(command==='simulate-event'){
      var name=el.dataset.event,delivered=l.messages.filter(function(m){return m.status==='Sent';}).at(-1);
      if(!delivered||name==='email_sent'||(!Object.hasOwn(signals,name)&&!['bounce','unsubscribe'].includes(name)))return fail('Choose an event for a delivered email.');
      var item={type:name,at:workflowTime(ctx,l),messageId:delivered.id};
      if(name==='email_clicked'&&['Medical','Life','Asset'].includes(el.dataset.product))item.clickedLabel=el.dataset.product;
      if(simulation)l.events.unshift(item);else l.events.push(item);
      if(name==='unsubscribe'){action(ctx,{dataset:{command:'withdraw',id:l.id}});refreshDemo(el,l,s);return;}
      if(name==='bounce'){l.suppressed=true;l.stage='Delivery hold';stopMessages(l);}
      else if(!permissionHold(l,'marketing')){
        recordSignal(ctx,s,l,delivered,name);
        if(!l.advisor&&(['Contacted','Score review','Scheduled','Held','Content review','Awaiting score'].includes(l.stage)||l.dormantAtContactLimit)){
          var next=routePriority(s,l);
          if(['Handoff review','Score review'].includes(next)){stopMessages(l);l.stage=next;l.dormantAtContactLimit=false;}
          else if(japanScoring(s)&&l.stage==='Content review'&&l.messages.at(-1)?.status==='Draft'){
            var stale=l.messages.at(-1);stale.status='Stopped';
            l.messages.push(journeyDraft(s,l,delivered));event(ctx,l,'A5','Follow-up refreshed after '+name+'. G1 review required.');
          }
        }
      }
      event(ctx,l,'A3',name.replace(/_/g,' ')+(item.clickedLabel?' · '+item.clickedLabel:'')+' simulated.');success(ctx);refreshDemo(el,l,s);return;
    }
    if(command==='lead-history'){A.ui.modal.open({title:'Activity · '+l.name,body:h`<div class="jp-agent-detail">${timeline(l.history)}</div>`,secondary:'Close'});return;}
    if(command==='email-detail'){var message=l.messages.find(function(m){return m.id===el.dataset.message;});if(!message)return;message=messageView(l,message);A.ui.modal.open({title:message.subject,description:l.name+' · '+message.status,size:'lg',body:h`<article class="jp-email-preview">${tag(message.status,tone(message.status))}<h3>${message.subject}</h3><p>${message.text}</p><p>${message.origin||'Imported message'}${message.templateId?' · '+message.templateId+' · revision '+message.templateRevision:''}</p><small>${message.disclosure}</small><details><summary>Plain text</summary><pre>${message.text}</pre></details></article>`,secondary:'Close'});return;}
    if(command==='demo-password-help'){A.ui.modal.open({title:'Local demo sign-in',body:h`<p>Contact your workspace admin to reset your password. Sample accounts use the password <strong>Demo123!</strong>.</p>`,secondary:'Close'});return;}
    if(command==='password'){var input=document.querySelector('[name=password]');input.type=input.type==='password'?'text':'password';el.textContent=input.type==='password'?'Show password':'Hide password';return;}
    var viewFilters={'register-agent':['registerAgent','leads'],'register-sort':['registerSort','leads'],'activity-type':['activityType','activity'],'agent-range':['agentRange'],'analytics-range':['analyticsRange'],'chart-days':['chartDays']};
    if(viewFilters[command]){
      var binding=viewFilters[command];s.ui[binding[0]]=el.value;if(binding[1])s.ui.pages[binding[1]]=0;save(ctx);ctx.rerender();return;
    }
    if(command==='agent-export'){
      var table=[['Agent','Recorded actions','Leads touched','Recorded failures','Latest activity JST']].concat(agentReport(s));
      exportReport('agent-activity.csv',table);return;
    }
    if(command==='notifications'){
      var notices=notifications(s);
      A.ui.modal.open({title:'Notifications',body:h`<div class="jp-list">${notices.map(function(n){return h`<div class="jp-list-row"><span><strong>${n.label}</strong><small>${n.count} waiting · ${n.read?'Read':'Unread'}</small></span>${btn('Open queue','notification-open',{id:n.key})}</div>`;})}</div>
        ${!notices.length?empty('No pending work.'):(currentAccount(s)?btn('Mark all as read','notification-read'): '')}`,secondary:'Close'});return;
    }
    if(command==='notification-read'||command==='notification-open'){
      var items=notifications(s),email=currentAccount(s)?.email,keyName=el.dataset.id;
      if(email){s.ui.noticeRead??={};s.ui.noticeRead[email]??={};items.filter(function(n){return command==='notification-read'||n.key===keyName;}).forEach(function(n){s.ui.noticeRead[email][n.key]=n.stamp;});}
      if(command==='notification-read'){A.ui.modal.close();save(ctx);ctx.rerender();return;}
      if(keyName==='New'){Object.assign(s.ui,{filter:'New',q:'',registerGroup:'All leads',registerAgent:'All',registerScenario:'All',registerScore:'All'});s.ui.pages.leads=0;go(ctx,'leads');}
      else{Object.assign(s.ui,{reviewGate:keyName,reviewQueue:'pending',reviewQuery:''});s.ui.pages.reviews=0;go(ctx,'reviews');}return;
    }
    if(['member-select','member-new','member-close'].includes(command)){s.ui.memberEdit=command==='member-new'?'new':command==='member-select'?el.dataset.id:null;ctx.rerender();document.querySelector('form[data-kind^=member-] input:not([type=hidden])')?.focus();return;}
    if(command==='scan-dormant'){
      var scan=s.rules.scan,now=Date.now();
      if(!scan?.enabled||now-Date.parse(scan.lastAt)<scan.seconds*1000)return fail('The scan is disabled or its next interval has not elapsed.');
      scanDormant(ctx,s,now);success(ctx);return;
    }
    if(command==='register-scenario'||command==='register-score'){
      s.ui[command==='register-scenario'?'registerScenario':'registerScore']=el.value;s.ui.pages.leads=0;save(ctx);ctx.rerender();return;
    }
    if(command==='register-group'){
      s.ui.registerGroup=el.dataset.id;s.ui.filter='All';s.ui.pages.leads=0;save(ctx);ctx.rerender();return;
    }
    if(command==='review-gate'||command==='review-queue'){
      if(command==='review-gate')s.ui.reviewGate=el.dataset.id||el.value;else s.ui.reviewQueue=el.dataset.id;
      s.ui.pages.reviews=0;s.ui.pages.decisions=0;ctx.rerender();return;
    }
    if(command==='filter'){s.ui.filter=el.value;s.ui.pages.leads=0;save(ctx);ctx.rerender();return;}
    if(command==='page'){s.ui.pages[el.dataset.key]=Number(el.dataset.page);ctx.rerender();return;}
    if(command==='select-lead'){go(ctx,currentScreen(ctx),el.value);return;}
    if(command==='nav-open'||command==='nav-close'){setNavigation(command==='nav-open',true);return;}
    if(command==='nav-rail'){
      navCollapsed=!navCollapsed;el.closest('.jp-app').dataset.rail=String(navCollapsed);
      el.setAttribute('aria-expanded',String(!navCollapsed));el.setAttribute('aria-label',navCollapsed?'Expand navigation':'Collapse navigation');
      try{localStorage.setItem('metlife.lead-management.nav-collapsed',String(Number(navCollapsed)));}catch(e){}
      return;
    }
    if(command==='label-language'){labelLanguage=el.value==='ja'?'ja':'en';try{localStorage.setItem('metlife.japan.labels',labelLanguage);}catch(e){}ctx.rerender();return;}
    if(command==='theme'){
      preferredTheme=currentTheme(s)==='dark'?'light':'dark';s.ui.theme=preferredTheme;
      try{localStorage.setItem('metlife.japan.theme',preferredTheme);}catch(e){}
      save(ctx);ctx.rerender();return;
    }
    if(command==='signout'){delete s.ui.memberEdit;setSession(s,null);save(ctx);go(ctx,'login');return;}
    if(command==='reset'){A.ui.confirm({title:'Reset sample workspace?',body:'This restores the bundled dataset and clears your local lead, review, application and customer-journey changes.',confirmLabel:'Reset samples',onConfirm:function(){if(!may(state(ctx),'settings'))return;cache[key(ctx)]=seed();setSession(state(ctx),currentAccount(s));save(ctx);ctx.rerender();}});return;}
    if(command==='run-selected'){
      var ids=new Set(s.ui.batchSelection||[]), batch=active(s).filter(function(row){return ids.has(row.id);});
      if(!batch.length)return fail('Select a lead to run.');
      batch.forEach(function(row){run(ctx,row);});s.ui.batchSelection=[];
      success(ctx,'Checked '+batch.length+' selected lead(s).');return;
    }
    if(command==='run'||command==='run-all'){(command==='run'?[l]:active(s)).forEach(function(item){run(ctx,item);});success(ctx,'Agents reached the next review or permitted action.');refreshDemo(el,l,s);return;}
    if(command==='withdraw'){l.consent=false;l.purposes=[];l.consentAt=workflowTime(ctx,l);stopMessages(l);l.stage='Consent hold';event(ctx,l,'C1','Email permission withdrawn. Pending approved and scheduled contact stopped.');success(ctx);return;}
    if(command==='send'){var reason=blocked(s,l),m=l.messages[l.messages.length-1];
      if(!m||m.status==='Sent'||l.advisor||['G4','G5'].includes(pendingGate(l)))return fail('There is no approved email awaiting release.');
      if(l.scenario==='S4' && m && m.status!=='Sent'){
        var revivalHold=!l.revivalApproved?'G3 approval is required before revival contact.':m.revival?revivalEligibility(s,l,workflowTime(ctx)).reason:'';
        if(revivalHold){stopMessages(l);l.revivalApproved=false;l.stage='Dormant';l.reason=revivalHold;event(ctx,l,'A10',revivalHold);success(ctx,'Revival contact held.');return;}
      }
      if(reason){stopMessages(l);l.stage='Consent hold';event(ctx,l,'A6',reason);success(ctx,'Contact stopped: '+reason);return;}if(scoreHold(l)){l.stage='Awaiting score';event(ctx,l,'A8',scoreHold(l));success(ctx,scoreHold(l));return;}if(!m||!m.approved||!['Approved','Scheduled','Held','Failed'].includes(m.status))return fail('A currently approved, unsent message is required.');if(quiet(s.rules)){m.status='Held';l.stage='Held';m.scheduledFor='Next permitted '+s.rules.quietEnd+' JST';event(ctx,l,'A11','Quiet hours: contact remains held.');success(ctx,'Held until '+s.rules.quietEnd+' JST.');return;}if(s.rules.delivery==='failure'){m.status='Failed';l.stage='Delivery failed';event(ctx,l,'A6','Simulated delivery failed. No successful send counted; retry still requires current permission and timing.');success(ctx,'Sample delivery failed; adjust the simulated result and retry.');return;}m.status='Sent';m.sentAt=workflowTime(ctx,l);recordSignal(ctx,s,l,m,'email_sent');m.scoreAtDelivery=l.score;m.thresholdAtDelivery=thresholdFor(s,l);if(simulation)m.scheduledFor=null;l.sent++;routeAfterContact(s,l);event(ctx,l,'A6','Sample email sent after current permission, timing and contact-limit checks.');success(ctx);refreshDemo(el,l,s);return;}
    if(command==='advance-cadence'){
      var due=cadenceDue(s,l);if(due===null)return fail('No follow-up is pending for this lead.');
      l.demoOffsetMs=Math.max(l.demoOffsetMs||0,due-Date.now());
      event(ctx,l,'A11','Demo clock advanced to the next follow-up for this lead.');success(ctx);return;
    }
    if(command==='cadence'){
      var due=cadenceDue(s,l);
      if(due===null||Date.parse(workflowTime(ctx,l))<due)return fail('A follow-up requires an eligible lead and an elapsed interval.');if(l.scenario==='S4'&&!l.revivalApproved)return fail('G3 must approve this revival before follow-up.');var denied=blocked(s,l),previous=l.messages.filter(function(m){return m.status!=='Stopped';}).at(-1);if(denied)return fail(denied);if(!previous||previous.status!=='Sent'||l.advisor)return fail('A sent contact and an unassigned lead are required.');l.messages.push(journeyDraft(s,l,previous));l.stage='Content review';event(ctx,l,'A11 → A4 / A5','Simulated cadence elapsed. Follow-up '+(journeySends(l)+1)+' drafted; G1 review is required again.');success(ctx);return;}
    if(command==='engagement'){action(ctx,{dataset:{command:'simulate-event',id:l.id,event:'email_clicked'}});return;}
    if(command==='campaign-new'||command==='campaign-cancel'){
      var editor=document.getElementById('jp-campaign-editor'), trigger=document.querySelector('[data-command="campaign-new"]');
      var opening=command==='campaign-new';
      editor.hidden=!opening;
      trigger.setAttribute('aria-expanded',String(opening));
      if(opening)editor.querySelector('[name=name]').focus();
      else {editor.querySelector('form').reset();editor.querySelector('.jp-form-error').textContent='';trigger.focus();}
      return;
    }
    if(command==='campaign-review'){var c=s.campaigns.find(function(c){return c.id===el.dataset.id;});c.status='Review';event(ctx,null,'G3','Campaign '+c.id+' submitted for audience, product and disclosure review.');success(ctx);return;}
    if(command==='campaign-run'||command==='audience'){var campaign=s.campaigns.find(function(c){return c.id===el.dataset.id;}),eligible=campaignAudience(s,campaign,active(s));if(command==='audience'){A.ui.modal.open({title:campaign.name+' · Audience',size:'lg',body:h`<p>${eligible.length} eligible leads. Others are excluded by the selected source, unresolved identity, purpose permission or contact limit.</p>${leadRows(ctx,eligible)}`,secondary:'Close'});return;}if(campaign.status!=='Approved')return fail('Approve this campaign brief before starting.');eligible.forEach(function(l){l.campaign=campaign.id;run(ctx,l);});campaign.status='Active';event(ctx,null,'A4','Campaign '+campaign.id+' started for '+eligible.length+' eligible sample leads.');success(ctx);return;}
    if(command==='first-contact'){if(!l.advisor)return fail('Assign an eligible advisor first.');if(l.firstContact)return fail('First contact has already been recorded.');l.firstContact=workflowTime(ctx,l);event(ctx,l,'Advisor','First contact recorded. Handoff accepted; no policy sale recorded.');success(ctx);return;}
    if(command==='escalate'){l.escalatedTo='Japan advisor team lead';event(ctx,l,'LM1','Overdue response escalated to '+l.escalatedTo+'.');success(ctx);return;}
    if(command==='application-create'){if(!l.advisor||!l.firstContact)return fail('Record advisor acceptance and first contact first.');if(s.applications.some(function(a){return a.lead===l.id&&a.outcome==='Pending';}))return fail('This lead already has an open application.');s.applications.push({id:'APP-'+(1001+s.applications.length),lead:l.id,outcome:'Pending',identity:'Pending',underwriting:'Pending',at:workflowTime(ctx,l),note:'Awaiting identity checks and underwriting.',reference:''});l.stage='Application';event(ctx,l,'LM2','Application opened separately from advisor handoff. Policy sale remains unconfirmed.');success(ctx);return;}

    if(command==='gate-detail'){var g=gates.find(function(g){return g.id===el.dataset.id;});A.ui.modal.open({title:g.id+' · '+g.title,body:h`<article class="jp-agent-detail"><h3>Agent before the gate</h3><p>${g.agent}</p><h3>When the graph pauses</h3><p>${g.when}</p><h3>Human decision</h3><p>${g.choices}</p><h3>Approved route</h3><p>${g.yes}</p><h3>Changes / hold route</h3><p>${g.no}</p>${link('Open human reviews','reviews',l.id,true)}</article>`,secondary:'Close'});return;}
    if(command==='agent-detail'){var a=agents.find(function(a){return a[0]===el.dataset.id;});A.ui.modal.open({title:a[0]+' · '+a[1],body:h`<article class="jp-agent-detail"><h3>Responsibility</h3><p>${a[2]}</p><h3>Inputs</h3><p>${l.id} · ${l.name}. Enquiry: ${l.needs} Source: ${l.source}; introducing agent: ${l.referral}. Current permission: ${l.consent?'granted':'not granted'}. Engagement score: ${l.score==null?'missing':l.score}.</p><h3>Output / current handoff</h3><p>${nextAction(l)}</p><h3>Execution boundary</h3><p>The proposed LangGraph flow and MetIQ calls are simulated locally here. The sample lead state, human decisions, supplied score, contact rules and outcomes are interactive; no model or external service is called.</p></article>`,secondary:'Close'});return;}
    if(command==='export-workspace'){var payload=Object.assign({exportedAt:new Date().toISOString()},s);delete payload.loginCredentials;var url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'})),download=document.createElement('a');download.href=url;download.download='lead-management-workspace.json';download.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);return;}
    if(command==='export'&&ctx.params.jpScreen==='analytics'){
      var report=[['Section','Metric or scenario','Values']];
      document.querySelectorAll('.jp-content .jp-card').forEach(function(section){
        var title=section.querySelector('h2')?.textContent;
        section.querySelectorAll('table tr,.jp-metrics-strip > div').forEach(function(row){report.push([title,...Array.from(row.children,cell=>cell.textContent.trim())]);});
      });
      exportReport('lead-analytics.csv',report);return;
    }
    if(command==='export'){
      var exported=s.leads.some(function(row){return row.id===el.dataset.id;})?[lead(ctx,el.dataset.id)]:ctx.params.jpScreen==='leads'?filteredLeads(s):active(s);
      if(ctx.params.jpScreen==='leads'&&s.ui.batchSelection?.length)exported=active(s).filter(function(row){return s.ui.batchSelection.includes(row.id);});
      var rows=[['Lead ID','Name','Source','Introducing agent','Status','Advisor','Application','Outcome']].concat(exported.map(function(l){var app=s.applications.find(function(a){return a.lead===l.id;});return [l.id,l.name,l.source,l.referral,l.stage,l.advisor||'',app&&app.id||'',app&&app.outcome||'Not recorded'];}));
      exportReport('lead-management-report.csv',rows);return;}
  }
  function submit(ctx,formEl,d){var s=state(ctx),kind=formEl.dataset.kind;function error(text){var node=formEl.querySelector('.jp-form-error');if(node)node.textContent=text;return false;}
    if(kind==='find-leads'&&currentAccount(s)){s.ui.q=String(d.query||'').trim();s.ui.filter='All';s.ui.pages.leads=0;go(ctx,'leads');return;}
    if(s.s1Replay||s.revivalTour||s.youngTour||s.blueprintTour)return error('This walkthrough uses isolated sample records.');
    var permission=formPermission(kind, ctx);
    var intake = ctx.params.surface === 'lead-gen';
    if (intake && kind !== 'capture') return error('Use the enquiry form to submit your details.');
    if(permission&&!may(s,permission))return error(permission==='review'?'Only the assigned reviewer can record this decision.':'This action requires an authorised demo account.');
    if(d.lead&&!s.leads.some(function(row){return row.id===d.lead;}))return error('Select an existing lead.');
    if(Array.from(formEl.querySelectorAll('input[required]:not([type=checkbox]):not([type=password]),textarea[required]')).some(function(input){return !input.disabled&&!input.value.trim();}))return error('Complete the required fields before continuing.');if(!formEl.checkValidity()){formEl.reportValidity();return error('Complete the required fields before continuing.');}
    if(kind==='login')return signIn(ctx,s,formEl,d,error);
    if(kind==='member-create'||kind==='member-edit')return saveMember(ctx,kind,d,error);
    return applyForm(ctx,kind,d,error);
  }
  var demoIntakes = [
    {name:'Maya Sato', age:28, score:.45, needs:'Compare affordable life cover after starting work.'},
    {name:'Ren Ito', age:34, ans4:'Yes', score:.68, needs:'Review protection after the birth of a child.'},
    {name:'Emi Mori', age:55, consent:false, needs:'Explore protection ahead of retirement.'},
    {name:'Haru Kato', age:40, ans3:'A', score:.85, needs:'Discuss a quote before choosing a policy.'},
    {name:'Yui Abe', age:38, type:'face_to_face', score:.64, needs:'Meet an advisor to compare life insurance options.'},
    {name:'Riku Ono', age:42, type:'web_to_call', needs:'Requested a phone consultation about family cover.'}
  ];

  function createDemoBatch(ctx, rawCount, error, scenario) {
    var count=Number(rawCount);
    if (!Number.isInteger(count) || count<1 || count>10) return error('Choose between 1 and 10 leads.');
    var workspace=state(ctx);
    var offset=workspace.leads.filter(function(lead){return lead.demoBatchId;}).length;
    var batch=A.util.uid('BATCH');
    for (var index=0; index<count; index++) {
      var number=offset+index+1;
      var source={S1:0,S2:1,S3:2,S5:3,S6:4,S7:5};
      var preset=scenario==='S4'?{name:'Keiko Jozuka',age:45,score:.41,needs:'Revisit the earlier product illustration.'}:demoIntakes[source[scenario]];
      var callback=preset.type==='web_to_call';
      var data=Object.assign({type:'quote', ans3:'C', ans4:'No', consent:!callback},preset,{
        email:callback?'':'lead-'+batch.toLowerCase()+'-'+index+'@example.test',
        phone:'090-0000-'+String(number%10000).padStart(4,'0'),
        location:number%2?'Tokyo':'Osaka', product:'Life', referral:'DEMO-JP',
        source:preset.type?'Consultation form':'Quote form', emailLanguage:japanScoring(workspace)?'Japanese':'English', consultationConsent:callback
      });
      var lead=captureLead(ctx,data,error);
      lead.demoBatchId=batch;
      lead.consentSource=lead.consent?'Simulated enquiry permission':'No marketing permission recorded';
      if (preset.score!=null && !japanScoring(workspace)) {
        lead.score=preset.score;
        lead.scoreSource='Simulated upstream score';
        lead.scoreDate=workflowTime(ctx);
        lead.personaConfidence = preset.type ? 0.55 : 0.80;
        event(ctx,lead,'A8','Simulated score feed supplied '+preset.score+'.');
      }
      if(scenario==='S4'){
        lead.scenario='S4';lead.stage='Dormant';lead.revivalSegment='P2';
        lead.lastActiveAt=new Date(Date.now()-((workspace.rules.dormancyDays||180)+1)*86400000).toISOString();
      }
      event(ctx,lead,'A0','Created for simulation in batch '+batch+'.');
      if(workspace.rules.intake==='auto')run(ctx,lead);
      else if(scenario!=='S4'&&lead.identity&&lead.consent&&lead.score!=null)lead.stage='New';
    }
    workspace.ui.q='';
    workspace.ui.filter='All';workspace.ui.registerGroup='All leads';workspace.ui.registerAgent='All';workspace.ui.registerScenario='All';workspace.ui.registerScore='All';workspace.ui.registerSort='default';
    workspace.ui.pages.leads=0;
    go(ctx,'leads');
    A.ui.toast({tone:'success',text:'Created '+count+' '+scenario+' demo '+(count===1?'lead.':'leads.')});
  }

  function acceptSuppliedScore(ctx,s,l,score,ref,receivedAt){
      var prior=l.score, delivered=l.messages.filter(function(m){return m.status==='Sent';}).at(-1);
      if(delivered)delivered.lastScore={value:score,source:ref,at:workflowTime(ctx,l)};
      Object.assign(l,{score:score,scoreSource:ref,scoreDate:receivedAt,scoreStatus:'supplied'});
      event(ctx,l,'A8','Simulated upstream score '+(prior??'missing')+' → '+score+' from '+ref+'. Threshold '+s.rules.threshold+'.');
      if(['Handoff review','Allocation hold'].includes(l.stage)&&!l.advisor&&score<thresholdFor(s,l)&&!['S6','S7'].includes(l.scenario)&&!l.events.some(function(e){return e.type==='consultation_booked';})){
        l.stage=l.sent?routePriority(s,l):'New';event(ctx,l,'A8','Updated source result falls below handoff threshold. Routing rechecked.');
      }
      if(['New','Awaiting score','Contacted','Content review','Scheduled','Held','Delivery failed'].includes(l.stage)||(l.stage==='Dormant'&&l.dormantAtContactLimit)){
        if(permissionHold(l,'marketing')){stopMessages(l);l.stage=l.identity?'Consent hold':'Identity review';}
        else if((l.sent||l.personaReviewed)&&(score>=thresholdFor(s,l)||l.events.some(function(e){return e.type==='consultation_booked';}))){
          stopMessages(l);l.dormantAtContactLimit=false;l.stage='Handoff review';event(ctx,l,'A9','Advisor brief ready for G4 review.');
        }else if(['Awaiting score','New'].includes(l.stage)){run(ctx,l);}
      }
  }
  function scoreEvidence(ctx,s,l){
    if(!l.pendingScore&&(japanScoring(s)||l.stage!=='Awaiting score')){
      var verified=l.verifiedScore;
      if(!verified)return '';
      return h`<details class="jp-supporting"><summary>Last verified source result · ${verified.value}</summary>
        ${factRows([['Source reference',verified.reference],['Received',when(verified.at)],['Verified by',verified.reviewer],['Decision note',verified.note]])}</details>`;
    }
    var incoming=l.pendingScore;
    return panel('Verify supplied score',h`<div class="jp-evidence-block" data-score-evidence>
      <p>${incoming?'Check the result against its source before releasing the hold.':'Waiting for a source extract. Receive a result through the demo simulator.'}</p>
      ${factRows([['Lead',l.name],['Source reference',incoming?.reference||'Awaiting source'],['Supplied score',incoming?.value??'Missing'],['Received',incoming?when(incoming.at):'—'],['Handoff threshold',thresholdFor(s,l)]])}
      ${!incoming?h`<p>Assigned reviewer · ${assignedReviewer.name}</p>`:''}
      ${incoming?form('verify-score',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="receipt" value="${incoming.id}">${select('Source decision','decision',[['accept','Accept supplied result'],['return','Return for correction']],'accept')}${area('Verification note','note','',true)}`,'Record source decision'):''}
    </div>`);
  }
  function ageAtIntake(dob, at) {
    var date = new Date(dob+'T00:00:00Z');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dob) || !Number.isFinite(+date) || date.toISOString().slice(0,10)!==dob) return null;
    var today = new Date(at).toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'});
    if (dob>today) return null;
    return Number(today.slice(0,4))-Number(dob.slice(0,4))-Number(today.slice(5)<dob.slice(5));
  }
  function captureLead(ctx,d,error){
    var s=state(ctx);
    var isLeadGen = ctx.params.surface==='lead-gen';
    var age = isLeadGen ? (d.dob ? ageAtIntake(d.dob,workflowTime(ctx)) : null) : Number(d.age);
    if (isLeadGen && d.dob && age===null) return error('Enter a valid date of birth.');
    if (d.type==='quote' && (!isLeadGen || d.dob) && (!Number.isInteger(age)||age<18||age>100)) {
      return error(isLeadGen?'Enter a date of birth for someone aged 18 to 100.':'Enter an age between 18 and 100.');
    }
    var scenario=d.type==='face_to_face'?'S6':d.type!=='quote'?'S7':['A','B'].includes(d.ans3)?'S5':d.ans4==='Yes'?'S2':age===null?null:age<35?'S1':'S3',same=d.email&&active(s).find(function(l){return l.email.toLowerCase()===d.email.trim().toLowerCase();});var l={id:ctx[walkthroughRun]?.leadId||A.util.uid('LEAD'),name:d.name.trim(),latin:d.name.trim(),email:d.email.trim(),phone:d.phone.trim(),location:d.location,language:'English',emailLanguage:d.emailLanguage==='Japanese'?'Japanese':'English',product:d.product,source:d.source,referral:ctx.params.surface==='lead-gen'?'':d.referral.trim(),owner:'Japan Digital Sales',relationship:same?'Unresolved':'New prospect',identity:!same,consultationConsent:!!d.consultationConsent,consent:!!d.consent,purposes:d.consent?['marketing']:[],intakeAt:workflowTime(ctx),consentAt:workflowTime(ctx),consentSource:'Enquiry form v2',scenario:scenario,personaConfidence:scenario===null?null:japanScoring(s)?classificationConfidence(scenario,d.ans3,age):.55,score:null,scoreSource:'Not supplied',scoreDate:'Not supplied',stage:same?'Identity review':!d.email&&['face_to_face','web_to_call','seminar'].includes(d.type)&&d.consultationConsent?'Persona review':d.consent?(japanScoring(s)?'New':'Awaiting score'):'Consent hold',needs:d.needs.trim(),enquiryType:d.type,survey:{ans3:d.ans3,ans4:d.ans4,age:age},sent:0,messages:[],history:[],events:[],advisor:null};
    if(isLeadGen){
      if(d.dob)l.birthDate=d.dob;
      if(leadGenOptions.gender.includes(d.gender))l.gender=d.gender;
      var bannerCode=d.bannerCode?.trim();
      if(bannerCode)l.bannerCode=bannerCode.slice(0,64);
    }
    s.leads.unshift(l);event(ctx,l,'A0','Captured '+d.type+' enquiry; source '+d.source+(l.referral?' and introducing agent '+l.referral:'')+' retained. '+(same?'Possible duplicate held for review.':l.stage==='Consent hold'?'Contact paused until permission is evidenced.':japanScoring(s)?'Ready for persona classification.':'Awaiting approved supplied score.'));
    return l;
  }
  async function signIn(ctx,s,formEl,d,error){
    var account=accountFor(s,d.email.trim().toLowerCase()),credential=account && s.loginCredentials?.[account.email];
    formEl.elements.password.value='';
    if(!account || (credential?await passwordHash(d.password,credential.salt)!==credential.hash:d.password!=='Demo123!')){
      return error('The email or password is incorrect, or this account is inactive.');
    }
    rememberedEmail=d.remember?account.email:'';
    try{
      if(rememberedEmail)localStorage.setItem('metlife.japan.remember-email',rememberedEmail);
      else localStorage.removeItem('metlife.japan.remember-email');
    }catch(e){}
    setSession(s,account);save(ctx);go(ctx,'dashboard',null,{replace:true});
  }
  async function passwordHash(password,salt){
    var key=await crypto.subtle.importKey('raw',new TextEncoder().encode(password),'PBKDF2',false,['deriveBits']);
    var bits=await crypto.subtle.deriveBits({name:'PBKDF2',salt:Uint8Array.from(salt),iterations:600000,hash:'SHA-256'},key,256);
    return Array.from(new Uint8Array(bits)).join('.');
  }
  async function saveMember(ctx,kind,d,error){
    var s=state(ctx),email=String(d.email||'').trim().toLowerCase(),name=String(d.name||'').trim();
    var existing=directory(s).find(function(a){return a.email===email;}),creating=kind==='member-create';
    if(!may(s,'admin'))return error('Only an admin can manage users.');
    if(creating && existing)return error('An account already uses this email.');
    if(!creating && (!existing||s.ui.memberEdit!==email||email===sessionEmail||email===assignedReviewer.email))return error('Select an editable account from Users.');
    if(!name||!email||!['Viewer','Reviewer','Manager','Admin'].includes(d.role)||!['Active','Inactive'].includes(d.access))return error('Enter a name, email, role and access status.');
    if((creating||d.password)&&String(d.password||'').length<8)return error('Use a password with at least eight characters.');
    if(d.password){
      var salt=Array.from(crypto.getRandomValues(new Uint8Array(16)));
      var hash=await passwordHash(d.password,salt);
      s.loginCredentials??={};s.loginCredentials[email]={salt:salt,hash:hash};
    }
    var permissions=['Admin','Manager'].includes(d.role)?['settings','operate']:d.role==='Reviewer'?['review']:[];
    s.members??={};s.members[email]={email:email,name:name,role:d.role,disabled:d.access==='Inactive',permissions:permissions};
    delete s.ui.memberEdit;
    event(ctx,null,'Access control',(creating?'Account created for ':'Account updated for ')+email+'. '+d.role+' · '+d.access+'.');
    success(ctx,creating?'User created.':'User updated.');
  }
  function applyForm(ctx,kind,d,error){var s=state(ctx),l=d.lead?s.leads.find(function(row){return row.id===d.lead;}):null;
    if(kind==='activity-query'||kind==='review-query'){
      var activity=kind==='activity-query';s.ui[activity?'activityQuery':'reviewQuery']=String(d.query||'').trim();
      s.ui.pages[activity?'activity':'reviews']=0;if(!activity)s.ui.pages.decisions=0;save(ctx);ctx.rerender();return;
    }
    if(kind==='bulk-content'){
      var selected=new Set(d.getAll?d.getAll('draft'):[].concat(d.draft||[]));
      if(!selected.size||!d.facts||!String(d.note||'').trim())return error('Select at least one email and confirm the reviewed content.');
      var candidates=s.leads.filter(function(row){return pendingGate(row)==='G1'&&row.messages.at(-1)?.status==='Draft'&&selected.has(draftSignature(row));});
      if(candidates.length!==selected.size)return error('A selected draft changed. Reopen the queue to review its current wording.');
      var denied=candidates.find(function(row){return blocked(s,row)||scoreHold(row);});
      if(denied)return error(denied.name+' · '+(blocked(s,denied)||scoreHold(denied)));
      candidates.forEach(function(row){var m=row.messages.at(-1);approveMessage(ctx,s,row,m,m.subject,m.text,d.note.trim());});
      success(ctx,candidates.length+' email drafts approved.');return;
    }
    if(kind==='profile-edit'){
      var actor=currentAccount(s),name=String(d.name||'').trim();
      if(!name)return error('Enter a display name.');
      s.members??={};s.members[actor.email]={...actor,name:name};
      event(ctx,null,'Profile','Profile updated for '+actor.email+'.');success(ctx);return;
    }
    if(kind==='runtime'){
      var seconds=Number(d.seconds),limit=Number(d.limit);
      if(!Number.isInteger(seconds)||seconds<60||seconds>604800||!Number.isInteger(limit)||limit<1||limit>10000)return error('Use 60–604800 seconds and a scan size of 1–10000.');
      s.rules.intake=d.intake==='auto'?'auto':'manual';s.rules.timers=d.timers!=='off';s.rules.scan={...s.rules.scan,enabled:d.scan==='On',seconds:seconds,limit:limit};
      event(ctx,null,'Regional controls','Intake and dormant scan settings saved.');success(ctx);return;
    }
    if(kind==='ops-batch'){
      var cap=Number(d.count);
      if(!Number.isInteger(cap)||cap<1||cap>100||!scenarios.some(function(sc){return sc[0]===d.scenario;}))return error('Select a scenario and 1–100 leads.');
      var queue=active(s).filter(function(row){return row.scenario===d.scenario&&['New','Awaiting score','Consent hold','Identity review','Persona review','Content review','Revival review','Handoff review'].includes(row.stage);}).slice(0,cap);
      queue.forEach(function(row){if(row.stage==='New'||(row.stage==='Awaiting score'&&(japanScoring(s)&&row.scoreStatus!=='disputed'||!scoreHold(row)))||(row.stage==='Consent hold'&&!permissionHold(row,'marketing')))run(ctx,row);});
      s.lastOpsBatch={scenario:d.scenario,at:workflowTime(ctx),count:queue.length,review:queue.filter(pendingGate).length,held:queue.filter(function(row){return ['Awaiting score','Consent hold','Identity review','Dormant'].includes(row.stage);}).length};
      event(ctx,null,'Batch processing',d.scenario+' batch checked '+queue.length+' leads.');success(ctx);return;
    }
    if(kind==='verify-score'){
      var receipt=l?.pendingScore,note=String(d.note||'').trim();
      if(!receipt||receipt.id!==d.receipt||!note||!['accept','return'].includes(d.decision))return error('Reopen the current source result and enter a verification note.');
      delete l.pendingScore;
      event(ctx,l,'Score verification',(d.decision==='accept'?'Accepted':'Returned')+' '+receipt.reference+' · '+receipt.value+'. '+note);
      if(d.decision==='accept'){
        l.verifiedScore={...receipt,reviewer:(ctx[walkthroughRun]?.actor||currentAccount(s)).name,note:note};
        acceptSuppliedScore(ctx,s,l,receipt.value,receipt.reference,receipt.at);
      }else{l.scoreStatus='disputed';stopMessages(l);l.stage='Awaiting score';}
      success(ctx);return;
    }
    if(kind==='demo-score'){
      if(japanScoring(s))return error('Japan scoring uses the persona and recorded engagement events.');
      var score=Number(d.score),ref=String(d.reference||'').trim();
      if(!l||d.score==null||String(d.score).trim()===''||!Number.isFinite(score)||score<0||score>1||!ref)return error('Provide a score from 0 to 1 and the source reference.');
      var receivedAt=workflowTime(ctx,l);
      if(l.stage==='Awaiting score'||l.scoreStatus==='disputed'||l.pendingScore){
        l.pendingScore={id:A.util.uid('SRC'),value:score,reference:ref,at:receivedAt};
        event(ctx,l,'A8','Source result '+ref+' received at '+score+'. Waiting for '+assignedReviewer.name+' to verify it.');
      }else{
        acceptSuppliedScore(ctx,s,l,score,ref,receivedAt);
      }
      success(ctx,'Score received.');return;
    }
    if(kind==='scenario-rules'){
      var days=Number(d.days),limit=Number(d.limit);
      if(!scenarioChoices.some(function(sc){return sc[0]===d.scenario;})||!Number.isInteger(days)||days<0||days>365||!Number.isInteger(limit)||limit<0||limit>(d.scenario==='S6'?1:50))return error('Use 0–365 days and 0–50 emails. S6 allows up to one email.');
      var existing=scenarioRule(s,{scenario:d.scenario}),base=Number(d.base??existing.base),cutoff=Number(d.threshold??existing.threshold);
      if(!Number.isFinite(base)||!Number.isFinite(cutoff)||base<0||base>1||cutoff<0||cutoff>1)return error('Enter a baseline and handoff threshold between 0 and 1.');
      s.rules.scenarios??={};s.rules.scenarios[d.scenario]={base:base,threshold:cutoff,days:days,limit:limit,policy:d.policy==='compose'?'compose':'template'};
      active(s).filter(function(row){return row.scenario===d.scenario;}).forEach(function(row){recheckQueued(s,row);});
      event(ctx,null,'Regional controls',d.scenario+' cadence, contact limit and drafting policy updated.');success(ctx);return;
    }
    if(kind==='template-edit'){
      var list=catalog(s),existing=list.find(function(t){return t.id===d.templateId;}),number=Number(d.number);
      if(d.templateId&&(!existing||existing.revision!==Number(d.revision)))return error('Reopen the current template revision.');
      if(!Number.isInteger(number)||number<1||number>50)return error('Choose an email number between 1 and 50.');
      var updated=Object.assign(existing||{id:A.util.uid('TPL')},{name:d.name.trim(),subject:d.subject.trim(),text:d.text.trim(),scenario:d.scenario,
        number:number,product:d.product,language:d.language,active:d.availability==='Active',revision:(existing?.revision||0)+1});
      if(updated.reference&&d.japaneseSubject&&d.japaneseText){updated.japaneseSubject=d.japaneseSubject.trim();updated.japaneseText=d.japaneseText.trim();}
      if(!existing)list.unshift(updated);
      event(ctx,null,'Template library',updated.name+' · revision '+updated.revision+' saved.');
      go(ctx,'email-library',updated.id);return;
    }
    if(kind==='draft-source'){
      var current=l?.messages.at(-1);
      if(!current||current.id!==d.messageId||current.status!=='Draft'||l.stage!=='Content review')return error('Reopen the current draft.');
      var source=catalog(s).find(function(t){return t.id===d.source&&matchesTemplate(t,l,current.emailNumber||journeySends(l)+1);});
      if(!source&&d.source!=='new')return error('Choose an active matching template.');
      if(source)applyTemplate(current,source,l);
      else{var draft=journeyDraft(s,l,l.messages.filter(function(m){return m.status==='Sent';}).at(-1),true);
        delete current.templateId;delete current.templateRevision;Object.assign(current,{subject:draft.subject,text:draft.text,language:draft.language,origin:draft.origin,disclosure:draft.disclosure});}
      delete current.review;current.originalSubject=current.subject;current.originalText=current.text;
      event(ctx,l,'A5','Draft source changed to '+(source?source.name+' revision '+source.revision:'new copy')+'. G1 review pending.');
      success(ctx,'Draft ready for G1 review.');return;
    }
    if(kind==='scenario-demo'&&!scenarioChoices.some(function(sc){return sc[0]===d.scenario;}))return error('Select a demo scenario.');
    if(kind==='scenario-demo') return createDemoBatch(ctx,d.count,error,d.scenario);
    if(kind==='capture'){
      if(ctx.params.surface==='lead-gen')d={needs:'',email:'',location:'',...d,type:'quote',product:d.product||'Life'};
      l=captureLead(ctx,d,error);
      if(!l)return false;
      if(s.rules.intake==='auto')run(ctx,l);
      if (ctx.params.surface === 'lead-gen') ctx.nav.setView('app', {submitted:'1'});
      else go(ctx,'lead',l.id);
      return;
    }
    if(kind==='identity'){if(!l||l.identity||l.stage==='Merged')return error('This identity decision is no longer pending.');if(d.decision==='merge'){var target=s.leads.find(function(other){return other.id===d.match&&other.id!==l.id&&other.stage!=='Merged';});if(!target)return error('The matching person is no longer available.');target.history=target.history.concat(l.history);target.sourceLineage=(target.sourceLineage||[target.provenance]).concat(l.sourceLineage||[l.provenance]).filter(Boolean);target.events=target.events.concat(l.events);target.sources=Array.from(new Set([target.source,l.source].concat(target.sources||[])));target.referrals=Array.from(new Set([target.referral,l.referral].concat(target.referrals||[])));l.stage='Merged';l.mergedInto=target.id;l.identity=true;target.relationship=d.relationship;event(ctx,target,'A1','Human confirmed duplicate '+l.id+'. Combined history; retained sources '+target.sources.join(', ')+' and introducing agents '+target.referrals.join(', ')+'. Reason: '+d.reason);stopMessages(l);}else{l.identity=true;l.relationship=d.relationship;l.stage=l.consent?(l.score==null&&!japanScoring(s)?'Awaiting score':'New'):'Consent hold';event(ctx,l,'A1','Confirmed separate person. '+d.reason);}success(ctx);return;}
    if(kind==='consent'){var permitted=d.permission==='granted',purposes=permitted?[d.marketing?'marketing':null,d.servicing?'servicing':null].filter(Boolean):[];if(permitted&&!purposes.length)return error('Select at least one email type the person agreed to receive.');l.consent=permitted;l.purposes=purposes;l.consentAt=workflowTime(ctx,l);l.consentSource=d.evidence.trim();if(!l.consent){stopMessages(l);l.stage='Consent hold';}else if(l.stage==='Consent hold')l.stage=l.score==null&&!japanScoring(s)?'Awaiting score':'New';if(s.rules.intake==='auto'&&japanScoring(s)&&l.stage==='New')run(ctx,l);event(ctx,l,'C1','Preference recorded: '+(l.consent?l.purposes.join(', '):'not granted')+'. Evidence: '+l.consentSource);success(ctx);return;}
    if(kind==='campaign'){s.campaigns.unshift({id:'CMP-'+(s.campaigns.length+1),name:d.name.trim(),objective:d.objective.trim(),product:d.product,audience:d.audience,response:d.response.trim(),disclosure:d.disclosure.trim(),status:'Draft'});event(ctx,null,'Campaign owner','Campaign brief created: '+d.name);success(ctx,'Draft saved to Saved campaigns.');var record=document.querySelector('.jp-campaign-record');if(record){record.open=true;record.querySelector('summary').focus();}return;}
    if(kind==='campaign-approve'){var c=s.campaigns.find(function(c){return c.id===d.campaign;});if(!c||c.status!=='Review')return error('This campaign decision is no longer pending.');if(d.facts){c.status='Approved';c.reviewNote=d.note;event(ctx,null,'G3','Approved campaign '+c.id+'. '+d.note);success(ctx);}return;}
    if(kind==='review'){if(!l||!['G1','G2','G3','G5'].includes(pendingGate(l)))return error('This decision is no longer pending.');var stage=l.stage,m=l.messages[l.messages.length-1];
      if(stage==='Score review'){
        if(!japanScoring(s)||d.snapshot!==reviewSnapshot(s,l)||!['approve','hold'].includes(d.decision)||!String(d.note||'').trim())return error('Reopen the current score review and record a decision with a reason.');
        var denied=permissionHold(l,'marketing');if(denied)return error(denied);
        if(d.decision==='approve'){l.stage='Handoff review';l.edgePromotion={note:d.note.trim(),score:l.score,threshold:thresholdFor(s,l),at:workflowTime(ctx,l)};}
        else{l.lastEdgeHold=d.snapshot;routeAfterContact(s,l);}
        event(ctx,l,'G5',(d.decision==='approve'?'Promoted to handoff':'Continued nurturing')+' at '+l.score+' / '+thresholdFor(s,l)+'. '+l.stage+'. '+d.note.trim());success(ctx);return;
      }
      if(stage==='Revival review'){
        if(d.decision==='approve'){
          var check=revivalEligibility(s,l,workflowTime(ctx));if(check.reason)return error(check.reason);
          l.journeyStartSent=l.sent;l.lastRevivalAt=workflowTime(ctx,l);l.revivalApproved=true;l.newRevivalDraft=true;l.stage='New';event(ctx,l,'G3','Revival approved for '+check.segment+'. '+d.note);run(ctx,l);
        }else{l.stage=d.decision==='hold'?'Paused':'Dormant';l.revivalApproved=false;l.reason=d.note;stopMessages(l);event(ctx,l,'G3','Revival '+d.decision+'. '+d.note);}
        success(ctx);return;
      }
      if(stage==='Content review'&&m){if(!ctx[walkthroughRun]&&d.draftId!==m.id)return error('The email changed. Reopen the current draft to review it.');m.originalSubject??=m.subject;m.originalText??=m.text;}
      if(d.decision==='changes'||d.decision==='reject'){if(m){if(stage==='Content review')m.review={decision:d.decision==='reject'?'Rejected':'Changes requested',by:(currentAccount(s)||assignedReviewer).name,at:workflowTime(ctx,l)};if(d.subject?.trim())m.subject=d.subject.trim();m.approved=false;m.status='Draft';m.text=d.message||m.text;}l.reviewNote=d.note;event(ctx,l,stage==='Content review'?'G1':'G2',(d.decision==='reject'?'Rejected; redraft required: ':'Changes requested: ')+d.note);success(ctx);return;}if(d.decision==='hold'){l.stage='Paused';l.reason=d.note;event(ctx,l,'Human reviewer','Held: '+d.note);success(ctx);return;}if(stage==='Persona review'){l.scenario=d.scenario;l.personaReviewed=true;l.stage='New';event(ctx,l,'G2','Scenario '+d.scenario+' approved. '+d.note);run(ctx,l);}else if(stage==='Content review'&&m){var hold=blocked(s,l);if(hold)return error(hold);if(!d.facts)return error('Confirm product facts and disclosure before approval.');approveMessage(ctx,s,l,m,d.subject,d.message,d.note);}success(ctx);return;}
    if(kind==='allocate'){if(!l||pendingGate(l)!=='G4'||l.advisor)return error('This handoff decision is no longer pending.');if(d.decision==='reject'||d.decision==='hold'){l.dormantAtContactLimit=false;l.stage=d.decision==='reject'?'Dormant':'Allocation hold';l.reason=d.note;event(ctx,l,'G4','Handoff '+d.decision+'. '+d.note+'. No application or sale recorded.');success(ctx);return;}var reason=permissionHold(l,['S6','S7'].includes(l.scenario)&&!l.email?'consultation':'marketing');if(reason)return error(reason);if(scoreHold(l)&&!(['S6','S7'].includes(l.scenario)&&!l.email))return error(scoreHold(l));var advisor=advisorFor(s,l).find(function(p){return p.id===d.advisor;});if(!advisor){l.stage='Allocation hold';event(ctx,l,'LM1','No eligible advisor. Held and escalated to Japan advisor team lead. '+d.note);success(ctx);return;}l.advisor=advisor.id;l.assignedAt=workflowTime(ctx,l);l.deadline=new Date(Date.parse(l.assignedAt)+s.rules.sla*3600000).toISOString();l.stage='Advisor assigned';l.advisorNote=d.note;event(ctx,l,'G4 / LM1','Handoff accepted by '+advisor.name+(l.source==='Advisor referral'?' · returned to '+l.referral:'')+'. Sharing owner '+l.owner+' retained. Response due '+l.deadline+'. '+d.note);success(ctx,'Advisor assigned. No policy sale has been recorded.');return;}
    if(kind==='application-followup'||kind==='complete-followup'){
      var a=s.applications.find(function(row){return row.id===d.application;}), checkpoint=a&&applicationCheckpoint(a),note=String(d.note||'').trim();
      if(!checkpoint||!note)return error('Reopen the pending application and record the next action.');
      l=lead(ctx,a.lead);var now=Date.parse(workflowTime(ctx,l));
      if(kind==='application-followup'){
        var due=Date.parse(d.due+'T23:59:59+09:00'),since=Date.parse(a.checkpointAt||a.updatedAt||a.at);
        if(!l.advisor||a.followUp?.checkpoint===checkpoint||d.checkpoint!==checkpoint||!Number.isFinite(due)||due<now||!(now-since>=48*3600000))return error('Check the current waiting stage, advisor and due date.');
        a.followUp={id:A.util.uid('TASK'),checkpoint:checkpoint,owner:l.advisor,status:'Open',dueAt:new Date(due).toISOString(),note:note};
        event(ctx,l,'LM2',checkpoint+' follow-up assigned to '+l.advisor+', due '+d.due+' JST. '+note);
      }else{
        if(a.followUp?.status!=='Open'||a.followUp.id!==d.taskId||a.followUp.checkpoint!==checkpoint)return error('This follow-up is no longer open.');
        a.followUp.status='Completed';a.followUp.result=note;event(ctx,l,'LM2',checkpoint+' follow-up completed. '+note);
      }
      success(ctx);return;
    }
    if(kind==='application'){var application=s.applications.find(function(a){return a.id===d.application;});if(!application||application.outcome!=='Pending')return error('This application outcome has already been recorded.');l=lead(ctx,application.lead);if(d.outcome==='Sale'&&(d.identity!=='Complete'||d.underwriting!=='Approved'||!d.reference.trim()))return error('A sale requires completed identity checks, approved underwriting and a test policy reference.');if(d.outcome!=='Pending'&&!d.reference.trim())return error('Record an outcome reference.');var previousCheckpoint=applicationCheckpoint(application);
      application.checkpointAt??=application.updatedAt||application.at;
      Object.assign(application,{identity:d.identity,underwriting:d.underwriting,outcome:d.outcome,reference:d.reference.trim(),note:d.note.trim(),updatedAt:workflowTime(ctx,l)});
      if(previousCheckpoint!==applicationCheckpoint(application)){application.checkpointAt=application.updatedAt;if(application.followUp){if(application.followUp.status==='Open')application.followUp.status='Closed after status change';(application.followUpHistory??=[]).push(application.followUp);delete application.followUp;}}
      if(d.outcome==='Sale'){l.stage='Customer';l.relationship='Existing customer';}else if(d.outcome!=='Pending'){l.stage=d.outcome;l.reason=d.note;}event(ctx,l,'LM2','Application '+application.id+': '+d.outcome+'. '+d.note+' Reference: '+(application.reference||'Pending'));success(ctx);return;}
    if(kind==='revival'){
      if(!l||!['Dormant','Not ready','Declined','Withdrawn','Paused','Closed'].includes(l.stage))return error('This follow-up decision is no longer pending.');
      if(d.next==='nurture'){
        var evidence=revivalEligibility(s,Object.assign({},l,{followUpDate:[l.followUpDate,d.date].filter(Boolean).sort().at(-1)}),workflowTime(ctx),d.segment);
        if(evidence.reason)return error(evidence.reason);
        stopMessages(l);l.revivalSegment=evidence.segment;l.scenario='S4';l.revivalApproved=false;l.personaReviewed=false;l.stage='Revival review';
      }else{l.stage=d.next==='close'?'Closed':'Paused';stopMessages(l);}
      l.reason=d.reason;l.followUpDate=d.date||l.followUpDate||null;
      event(ctx,l,'A10','Next action '+d.next+'. '+(evidence?evidence.segment+' · '+evidence.days+' days since '+evidence.basis+'. ':'')+d.reason);
      success(ctx);return;
    }
    if(kind==='servicing-signal'){
      if(!l||!l.identity||!(l.relationship==='Existing customer'||l.stage==='Customer')||!Object.hasOwn(serviceSignals,d.type)||!String(d.reference||'').trim()||!String(d.note||'').trim())return error('Choose a customer and record a signal with its source.');
      l.serviceSignal={type:d.type,reference:d.reference.trim(),note:d.note.trim(),at:workflowTime(ctx,l)};
      event(ctx,l,'LM3',serviceSignals[d.type][0]+' · '+l.serviceSignal.reference+'. '+l.serviceSignal.note);success(ctx);return;
    }
    if(kind==='customer'){
      if(!l || !(l.relationship==='Existing customer'||l.stage==='Customer') || !customerIntents.includes(d.journey) || !d.note.trim())return error('Choose a customer need and describe what to discuss.');
      var purpose=customerPurpose(d.journey), hold=permissionHold(l,purpose);
      var policy=s.applications.find(function(a){return a.lead===l.id && a.outcome==='Sale';});
      if(hold)return error(hold+' Review contact preferences first.');
      var suggestion=customerOpportunity(l,policy);
      var evidence=suggestion?.kind===d.journey?suggestion.evidence+' · '+suggestion.detail:'Advisor-confirmed need · '+d.note.trim();
      s.journeys.push({id:A.util.uid('CJ'),lead:l.id,kind:d.journey,purpose:purpose,needAtReview:l.needs,evidence:evidence+' · '+l.source+' · '+l.id,note:d.note.trim(),outcome:'In progress',at:workflowTime(ctx),owner:l.owner});
      event(ctx,l,'LM3',d.journey+' brief prepared. '+d.note.trim());success(ctx,'Advisor brief ready.');if(s.customerTour)A.tour.next(true);return;
    }
    if(kind==='customer-handoff'||kind==='customer-outcome'){
      var j=s.journeys.find(function(row){return row.id===d.caseId && l && row.lead===l.id;});
      if(!j||j.outcome!=='In progress')return error('This customer journey is already closed or unavailable.');
      if(kind==='customer-handoff'){
        if(j.advisor)return error('An advisor already has this brief.');
        var contactHold=permissionHold(l,j.purpose), recipient=advisorFor(s,l).find(function(p){return p.id===d.advisor;});
        if(d.decision==='hold'){
          if(!d.note?.trim())return error('Enter what must be clarified before handoff.');
          j.decision='hold';j.decisionNote=d.note.trim();event(ctx,l,'G4 / LM3','Customer brief held. '+j.decisionNote);success(ctx,'Brief held for clarification.');return;
        }
        if(contactHold)return error(contactHold);
        if(!recipient)return error('Select an available advisor who matches this customer.');
        j.advisor=recipient.id;j.decision='accept';j.decisionNote=d.note?.trim()||'Advisor match and contact permission checked.';j.handoffAt=workflowTime(ctx);j.deadline=new Date(Date.parse(j.handoffAt)+s.rules.sla*3600000).toISOString();j.reviewer=(currentAccount(s)||assignedReviewer).name;
        event(ctx,l,'G4 / LM3',j.kind+' brief handed to '+recipient.name+'. '+j.decisionNote);success(ctx,'Brief sent to the advisor workspace.');if(s.customerTour)A.tour.next(true);return;
      }
      if(!j.advisor||!d.note.trim())return error('Enter the outcome for this handoff.');
      var resultType=d.resultType||'Follow-up agreed';
      if(!(customerResults[j.kind]||customerResults.Onboarding).includes(resultType))return error('Choose an outcome for this journey.');
      j.outcome='Complete';j.resultType=resultType;j.result=d.note.trim();j.completedAt=workflowTime(ctx);
      event(ctx,l,'LM3',j.kind+' · '+resultType+'. '+j.result);success(ctx,'Customer outcome recorded.');return;
    }
    if(kind==='settings'){var limit=Number(d.limit),threshold=Number(d.threshold),sla=Number(d.sla),dormancy=Number(d.dormancyDays??s.rules.dormancyDays??180);if(!Number.isInteger(dormancy)||dormancy<1||dormancy>3650)return error('Enter a dormant interval between 1 and 3650 days.');if(!Number.isInteger(limit)||limit<1||limit>10||!Number.isFinite(threshold)||threshold<0||threshold>1||!Number.isFinite(sla)||sla<1||sla>168||d.quietStart===d.quietEnd)return error('Use 1–10 follow-ups, a 0–1 threshold, a 1–168 hour SLA, and different quiet-hour start/end times.');var restoringFeed=japanScoring(s)&&d.scoringPolicy==='supplied';s.rules={...s.rules,scoringPolicy:d.scoringPolicy||s.rules.scoringPolicy,region:s.rules.region,dormancyDays:dormancy,timezone:'Asia/Tokyo',quietStart:d.quietStart,quietEnd:d.quietEnd,limit:limit,threshold:threshold,sla:sla,delivery:d.delivery==='failure'?'failure':'success',now:d.now};if(restoringFeed)restoreFeedForRouting(s);active(s).forEach(function(l){recheckQueued(s,l);});event(ctx,null,'Regional controls','Japan controls updated. Queued contact rechecked; supplied scores and historical decisions unchanged.');success(ctx);}
  }
  function simulateS1(workspace, effect) {
    var ctx = {params:{id:effect.leadId}};
    ctx[walkthroughRun] = { workspace:workspace, at:effect.at, actor:effect.actor, leadId:effect.leadId };
    if (effect.form) {
      applyForm(ctx,effect.form,effect.values,function (message) { throw new Error('S1 simulation: '+message); });
    } else {
      action(ctx,{dataset:{command:effect.command,id:effect.leadId,event:effect.event,product:effect.product}});
    }
  }
  A.japanPrototype={render:render,go:go,back:function(ctx){
    var target=workspaceBack(ctx,currentScreen(ctx));
    if(!target)return;
    if(target.previous)history.back();else go(ctx,target.screen,target.id,{replace:true});
  },action:action,search:search,submit:submit,screens:screens,currentScreen:currentScreen,previewScreens:previewScreens,pickScreen:pickScreen,state:state,mount:mount,validateS1:validateS1};
  document.addEventListener('change',function(ev){
    if(ev.target.matches('[data-select-drafts]')){
      for(var box of ev.target.form.querySelectorAll('[name=draft]'))box.checked=ev.target.checked;return;
    }
    if(ev.target.matches('[data-register-select]')){
      var ctx=A.ctx(),workspace=state(ctx);if(!may(workspace,'operate'))return;
      var selected=new Set(workspace.ui.batchSelection||[]),id=ev.target.dataset.registerSelect;
      if(ev.target.checked)selected.add(id);else selected.delete(id);
      workspace.ui.batchSelection=Array.from(selected);ctx.rerender();
      Array.from(document.querySelectorAll('[data-register-select]')).find(function(el){return el.dataset.registerSelect===id;})?.focus({preventScroll:true});return;
    }
    if(ev.target.matches('form[data-kind="review"] [name="decision"]')){
      var facts=ev.target.form.elements.facts;
      if(facts)facts.required=ev.target.value==='approve';
    }
    if(ev.target.matches('.jp-intake-sheet [name=type]'))syncIntake(ev.target);
  });
  function syncIntake(select){
    var sheet=select.closest('.jp-intake-sheet'), quote=select.value==='quote';
    var email=sheet.querySelector('[name=email]');
    email.required=quote;
    email.labels[0].textContent=email.required?'Email address *':'Email address (optional)';

    sheet.querySelectorAll('.jp-consultation-only').forEach(function(row){
      row.hidden=quote;row.querySelector('input').disabled=quote;
    });
    sheet.querySelectorAll('.jp-quote-only').forEach(function(row){
      row.hidden=!quote;
      row.querySelectorAll('input,select').forEach(function(input){input.disabled=!quote;});
    });
  }
  document.addEventListener('input',function(ev){if(ev.target.matches('[data-action="jp-search"]'))search(A.ctx(),ev.target);});
})();
