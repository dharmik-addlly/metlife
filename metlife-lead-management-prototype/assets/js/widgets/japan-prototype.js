/* Lead Management product sandbox. Japan S1–S7 journeys use a distinct workspace design.
 * All actions use isolated sample records, never the project decisions or a production API. */
(function(){
  'use strict';
  var A=window.AIAE,h=A.util.html,cache={},schema=3,fieldSerial=0;
  var screens=[['login','Sign in','lock'],['dashboard','Dashboard','grid'],['capture','Capture enquiry','user-plus'],['leads','Leads','users'],['identity','Identity review','copy'],['consent','Consent & preferences','shield-check'],['campaigns','Campaigns','workflow'],['reviews','Human reviews','clipboard-check'],['agents','Agents & human gates','bot'],['handoff','Advisor allocation','hand-off'],['applications','Applications & outcomes','file-text'],['revival','Follow-up & revival','refresh-cw'],['customers','Customer journeys','heart'],['analytics','Analytics','chart-bar'],['activity','Activity','history'],['settings','Settings','settings']];
  var scenarios=[['S1','Young professional','Exploring cover, under 35, with no recent life change.'],['S2','Life event','A recent life change prompted the enquiry.'],['S3','Senior','Exploring cover, age 35 or over, with no recent life change.'],['S4','Dormant revival','A previous enquiry is ready for a follow-up review.'],['S5','Active buyer','Comparing products or ready to discuss a purchase.'],['S6','Face-to-face consultation','The customer asked to meet an advisor.'],['S7','Web-to-call / seminar','The customer requested a callback online or after a seminar.']];
  var agents=[['A0','Intake','Retain enquiry, channel and introducing agent.'],['A1','Identity','Match a person; hold uncertain duplicates for review.'],['C1','Consent','Verify purpose, channel, evidence and withdrawal.'],['A2','Persona','Apply the Japan S1–S7 rules; ask for human review at G2.'],['A3','Intent','Interpret enquiry and engagement with grounded evidence.'],['A4','Content strategy','Select the agreed offer, product facts and journey.'],['A5','Writer','Draft English content; await compliance review at G1.'],['A6','Send','Recheck permission, quiet hours and contact limits.'],['A8','Engagement score','Use the supplied 0–1 engagement score for routing and retain its source and date.'],['A9','Advisor briefing','Build the needs brief and await acceptance at G4.'],['A10','Dormancy','Choose revival, pause or closure using the recorded reason.'],['A11','Cadence timer','Hold until the next permitted contact time.'],['LM1','Allocation','Match location, language, skill and available capacity.'],['LM2','Application & outcome','Track checks, underwriting and a separate recorded sale.'],['LM3','Customer journey','Route onboarding, renewal, retention and additional needs.'],['LM4','Attribution','Reconcile lead sources, advisor handoffs, applications and recorded sales.']];
  var gateTours={G1:'jp-gate-G1',G2:'jp-gate-G2',G3:'jp-gate-G3',G4:'jp-gate-G4'};
  var gates=[
    {id:'G1',title:'Content compliance',agent:'A4 → A5',when:'Before every outgoing email.',choices:'Approve, edit, request changes or reject with feedback.',yes:'A6 Send → current consent, quiet hours and contact-limit checks.',no:'A4 / A5 → revise the same email and return to G1.'},
    {id:'G2',title:'Persona / scenario review',agent:'A2 Persona',when:'Low-confidence classification; always for S6 and S7 consultation routes.',choices:'Confirm the proposed persona or select another S1–S7 scenario; hold if unclear.',yes:'S6 / S7 → A3 intent from enquiry notes. Other scenarios → A4 content strategy.',no:'Pause the affected lead until the classification is resolved.'},
    {id:'G3',title:'Revival campaign approval',agent:'A10 Dormancy',when:'Before an S4 dormant-revival journey restarts.',choices:'Approve the revival audience and conditions, request changes, or hold.',yes:'A1 identity → A2 persona → the permitted nurturing loop.',no:'Remain dormant or paused; no revival email is released.'},
    {id:'G4',title:'Advisor handoff acceptance',agent:'A9 Briefing + LM1 Allocation',when:'After the advisor briefing, before the advisor accepts responsibility.',choices:'Accept with an eligible advisor, reject with a reason, or hold / escalate.',yes:'Assigned advisor + response deadline → first contact → a separate application.',no:'Record the reason → follow-up, pause, reallocation or close. No sale is recorded.'}
  ];
  var scope=[
    ['01','Traffic & acquisition campaigns','Choose audience, objective, product, expected response and approved claims. Preview eligible and excluded leads before review.','campaigns','A4 / A5 · campaign review'],
    ['02','Enquiry capture','Quote and consultation forms change their questions, validate required answers, and retain enquiry context.','capture','A0 · intake'],
    ['03','Channel & introducing-agent attribution','Keep the original channel, enquiry and introducing agent through nurturing, assignment and outcome reporting.','leads','A0 / LM4'],
    ['04','Identity & duplicates','Review uncertain matches, merge confirmed duplicates without losing history, and record the customer relationship.','identity','A1 · human identity review'],
    ['05','Consent & contact preferences','Retain purpose, channel, evidence and time. Unknown consent holds contact; withdrawal stops queued messages.','consent','C1 / A6'],
    ['06','Qualification & engagement score','Use the supplied score unchanged and retain its source and date. Route eligible leads for handoff and continue permitted follow-up below the threshold.','agents','A2 / A3 / A8 · G2'],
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
    {from:'A2',to:'A4',label:'High confidence',branch:true},{from:'G1',to:'A4',label:'Revise',branch:true},{from:'A8',to:'A11',label:'Below threshold',branch:true},{from:'A11',to:'A4',label:'Next cadence',branch:true},{from:'LM2',to:'A10',label:'No sale',branch:true},{from:'A10',to:'G3',label:'Eligible S4',branch:true},{from:'G3',to:'A1',label:'Approved revival',branch:true}
  ]);
  function nodeLabel(id){var gate=gates.find(function(g){return g.id===id;}),agent=agents.find(function(a){return a[0]===id;});return gate?gate.title:agent?agent[1]:id;}
  function graphNode(id,index,branch){var row=Math.floor(index/5),col=row%2?5-index%5:index%5+1;return h`<button type="button" class="jp-route-node${id[0]==='G'?' is-gate':''}" data-flow-node="${id}" data-action="jp-action" data-command="${id[0]==='G'?'gate-detail':'agent-detail'}" data-id="${id}"${!branch?h` style="--flow-c:${col};--flow-r:${row+1}"`:''}><span>${id} · ${id[0]==='G'?'Human gate':/^LM|A0|C1/.test(id)?'Lead management':'Japan agent'}</span><strong>${nodeLabel(id)}</strong></button>`;}
  function connectedGraph(){return h`<div class="jp-route-legend"><span>Prototype agents</span><span>G1–G4 · human decision</span><span>LM · lead management scope</span></div><div class="jp-route-graph" data-jp-graph><div class="jp-route-edges" data-jp-edges aria-hidden="true"></div><div class="jp-route-main">${mainRoute.map(function(id,i){return graphNode(id,i,false);})}</div><div class="jp-route-returns"><h3>Return paths · dormant revival & follow-up</h3><div>${['A10','G3','A11'].map(function(id,i){return graphNode(id,i,true);})}</div></div><div class="sr-only"><h3>Connected workflow</h3><ul>${flowEdges.map(function(e){return h`<li>${e.from} ${nodeLabel(e.from)} → ${e.to} ${nodeLabel(e.to)}${e.label?' · '+e.label:''}</li>`;})}</ul></div></div><p class="jp-muted">G2 applies when persona review is required. G1 pauses every email; G3 pauses S4 revival; G4 pauses advisor acceptance. Purple return paths show revision, cadence and revival. Identity or consent holds stop the affected contact.</p>`;}
  var graphObserver=null;
  function mount(ctx){A.a11y.prepareScrollRegions(document);
    if (ctx.params.s1Step && A.tour.isGuidedStep(ctx)) {
      var step = A.japanS1Tour.steps.find(function (item) { return item.id === ctx.params.tourId; });
      if (step) mountS1Controls(ctx,step);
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
  var nav=[['dashboard','Dashboard','grid'],['leads','Leads','users'],['agents','Agents','bot'],['campaigns','Campaigns','workflow'],['reviews','Reviews','clipboard-check'],['handoff','Advisor workspace','hand-off'],['applications','Applications','file-text'],['customers','Customer journeys','heart'],['analytics','Analytics','chart-bar'],['settings','Settings','settings']];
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
  var reviewForms = ['identity','review','campaign-approve','allocate'];
  var readActions = ['nav-open','nav-close','nav-rail','audience','lead-history','email-detail','gate-detail','agent-detail','filter','page','select-lead','theme'];

  function sampleAccount(email) {
    return demoAccounts.find(function (account) { return account.email === email; });
  }
  function accountFor(workspace, email) {
    var account = workspace.account;
    return sampleAccount(email) || (account && account.email.toLowerCase() === email ?
      {email:email, name:account.name, role:'Viewer', permissions:[]} : null);
  }
  function currentAccount(workspace) {
    return sessionEmail && !workspace.customerTour && !workspace.s1Replay ? accountFor(workspace, sessionEmail) : null;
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
    return !!currentAccount(workspace) || A.tour.isGuidedStep(ctx);
  }
  function may(workspace, permission) {
    var account = currentAccount(workspace);
    return !!account && account.permissions.includes(permission) &&
      (permission !== 'review' || account.email === assignedReviewer.email);
  }
  function formPermission(kind, ctx) {
    var practice = {'JP-CUSTOMER-INTENT':'customer','JP-CUSTOMER-HANDOFF':'customer-handoff','JP-CUSTOMER-INBOX':'customer-outcome'};
    if (kind===practice[ctx.params.tourId] && state(ctx).customerTour===ctx.params.tourId) return null;
    if (kind === 'capture' && ctx.params.surface === 'lead-gen') return null;
    if (kind === 'login' || kind === 'signup') return null;
    if (reviewForms.includes(kind)) return 'review';
    return kind === 'settings' ? 'settings' : 'operate';
  }
  function mayUseAction(ctx, workspace, command) {
    if (command === 'password') return true;
    if (command === 'signout' || command === 'export') return !!currentAccount(workspace);
    if (readActions.includes(command)) return mayView(ctx, workspace);
    return may(workspace, command === 'reset' || command === 'export-workspace' ? 'settings' : 'operate');
  }
  function icon(n,size){var aliases={'clipboard-check':'approvals','heart':'user-check','refresh-cw':'refresh','map-pin':'map','user-plus':'user-check','sun':'sparkles'};return A.ui.icon(aliases[n]||n,{size:size||18});}
  function btn(label,act,opts) {
    opts = opts || {};
    var ctx = A.ctx();
    var disabled = opts.disabled || act && !mayUseAction(ctx, state(ctx), act);
    return h`<button type="${opts.submit?'submit':'button'}" class="jp-btn${opts.primary?' is-primary':''}${opts.ghost?' is-ghost':''}"${A.util.raw(act?' data-action="jp-action"':'')}${act?h` data-command="${act}"`:''}${opts.id?h` data-id="${opts.id}"`:''}${disabled?A.util.raw(' disabled'):''}>${opts.icon?icon(opts.icon,16):''}${label}</button>`;
  }
  function link(label,screen,id,primary){return h`<button type="button" class="jp-btn${primary?' is-primary':''}" data-action="jp-go" data-screen="${screen}"${id?h` data-id="${id}"`:''}>${label}${icon('arrow-right',15)}</button>`;}
  function tag(text,tone){return h`<span class="jp-tag" data-tone="${tone||'blue'}">${text}</span>`;}
  function tone(status){return /hold|review|missing|pending|unresolved/i.test(status)?'amber':/sale|customer|approved|sent|assigned|complete|active/i.test(status)?'green':/closed|withdrawn|declined|stopped/i.test(status)?'red':'blue';}
  function field(label,name,value,type,required){var id='jp-field-'+name+'-'+(++fieldSerial);return h`<div class="jp-field"><label for="${id}">${label}${required?' *':''}</label><input id="${id}" name="${name}" type="${type||'text'}" value="${value==null?'':value}"${required?A.util.raw(' required'):''}${type==='email'?A.util.raw(' autocomplete="email"'):''}${name==='threshold'?A.util.raw(' min="0" max="1" step="0.01"'):''}></div>`;}
  function select(label,name,values,value){var id='jp-field-'+name+'-'+(++fieldSerial);return h`<div class="jp-field"><label for="${id}">${label}</label><select id="${id}" name="${name}">${values.map(function(v){var pair=Array.isArray(v)?v:[v,v];return h`<option value="${pair[0]}"${pair[0]===value?A.util.raw(' selected'):''}>${pair[1]}</option>`;})}</select></div>`;}
  function area(label,name,value,required){var id='jp-field-'+name+'-'+(++fieldSerial);return h`<div class="jp-field jp-span"><label for="${id}">${label}${required?' *':''}</label><textarea id="${id}" name="${name}" rows="3"${required?A.util.raw(' required'):''}>${value||''}</textarea></div>`;}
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
  function openDemoEvents(lead) {
    var options=[['email_opened','Email opened'],['email_clicked','Email clicked'],['consultation_booked','Consultation requested'],['bounce','Delivery bounced'],['unsubscribe','Unsubscribe']];
    A.ui.modal.open({title:'Demo events · '+lead.name,body:h`<div class="jp-demo-events">${options.map(function (option) {
      return h`<button type="button" class="jp-btn" data-action="jp-action" data-command="simulate-event" data-id="${lead.id}" data-event="${option[0]}">${option[1]}</button>`;
    })}<p>Demo events appear in the lead history. The upstream feed supplies the score.</p></div>`,secondary:'Close'});
  }
  function form(name,body,button,id) {
    var permission = formPermission(name, A.ctx());
    var reviewer = permission === 'review' ? h`<p class="jp-muted">Assigned reviewer · ${assignedReviewer.name}</p>` : '';
    if (permission && !may(state(A.ctx()), permission)) {
      var replay=state(A.ctx()).s1Replay;
      if (replay && s1Forms[replay.id]===name) {
        return h`${reviewer}<div data-s1-form="${name}" inert><fieldset class="jp-form">${body}</fieldset>
          <div class="jp-form-foot"><button type="button" class="jp-btn is-primary" disabled>${name==='allocate'&&replay.id==='threshold'?'Record allocation hold':button}</button></div></div>`;
      }
      if (permission === 'review') return h`${reviewer}<p class="jp-muted">Only the assigned reviewer can record a decision.</p>`;
      return h`<fieldset class="jp-form" disabled>${body}${state(A.ctx()).customerTour?h`<div class="jp-form-foot"><button type="button" class="jp-btn is-primary" disabled>${button}</button></div>`:''}</fieldset>`;
    }
    return h`${reviewer}<form class="jp-form" data-form="jp-form" data-kind="${name}"${id?h` data-id="${id}"`:''}>${body}<div class="jp-form-foot"><p class="jp-form-error" role="alert"></p>${btn(button||'Save',null,{submit:true,primary:true})}</div></form>`;
  }
  function panel(title,body,actions){return h`<section class="jp-card"><header class="jp-card-head"><h2>${title}</h2>${actions||''}</header>${body}</section>`;}
  function empty(text){return h`<div class="jp-empty">${icon('check-circle',28)}<p>${text}</p></div>`;}
  function head(title,sub,actions){return h`<header class="jp-page-head"><div><h1 id="main-title" tabindex="-1">${title}</h1>${sub?h`<p>${sub}</p>`:''}</div>${actions||''}</header>`;}
  function seed(){return A.util.clone(window.AIAE_JAPAN_DATASET);}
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
    var need = lead.product === 'Life' ? 'protecting your family' : 'saving for the future';
    return 'Hello ' + lead.name + ', we can help you review options for ' + need +
      '. Please let us know if you would like a consultation.';
  }
  function followUpText(lead) {
    return 'Hello ' + lead.name + ', we are following up with information about your enquiry. Please let us know if you have questions or would like a consultation.';
  }
  function messageView(lead, message) {
    if (!message) return message;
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
      workspace.ui.filter = 'All';
      workspace.ui.pages.leads = 0;
      changed = true;
    }
    return changed;
  }
  var walkthroughRun = Symbol('S1 simulation');
  function state(ctx) {
    if (ctx[walkthroughRun]) return ctx[walkthroughRun].workspace;
    if (ctx.params.s1Step && A.tour.isGuidedStep(ctx)) {
      var replay = A.japanS1Tour.workspace(ctx.params.s1Step, simulateS1);
      if (replay) return replay;
    }
    if (/^JP-CUSTOMER(?:S|-)/.test(ctx.params.tourId || '') && A.tour.isGuidedStep(ctx)) {
      return customerTourWorkspace(ctx.params.tourId);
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
        if (localizeWorkspace(workspace) || priorityChanged || hasLegacyScores) A.japanStorage.save(workspace);
      }
    }
    return cache[k];
  }
  function save(ctx){var workspace=state(ctx);if(!workspace.s1Replay&&!workspace.customerTour)A.japanStorage.save(workspace);}
  function event(ctx,lead,agent,text) {
    var workspace = state(ctx), simulation = ctx[walkthroughRun], account = simulation ? simulation.actor : currentAccount(workspace);
    var row = {at:workflowTime(ctx), agent:agent, text:text, lead:lead&&lead.id||null};
    if (account) row.actor = {email:account.email, name:account.name, role:account.role};
    workspace.events.unshift(row);
    if (lead) lead.history.unshift(row);
    save(ctx);
  }
  function lead(ctx,id){var s=state(ctx);return s.leads.find(function(l){return l.id===(id||ctx.params.id||s.ui.lead);})||s.leads[0];}
  function active(s){return s.leads.filter(function(l){return l.stage!=='Merged';});}
  function workflowTime(ctx) { return ctx[walkthroughRun]?.at || new Date().toISOString(); }
  function fail(message){A.ui.toast({tone:'warning',text:message});return false;}
  function success(ctx,text){if(ctx[walkthroughRun])return;save(ctx);A.ui.toast({tone:'success',text:text||'Changes saved.'});ctx.rerender();}
  function go(ctx,screen,id){if(ctx[walkthroughRun]){state(ctx).ui.lead=id;return;}if(document.querySelector('dialog[open]'))A.ui.modal.close();if(id&&state(ctx).leads.some(function(row){return row.id===id;}))state(ctx).ui.lead=id;save(ctx);ctx.nav.setView('app',{experience:'japan',jpScreen:screen,id:id||null,screen:null});window.scrollTo(0,0);}
  function currentScreen(ctx) {
    var screen = ctx.params.jpScreen;
    if (screen === 'login' || screen === 'signup') return screen;
    if (!mayView(ctx, state(ctx))) return 'login';
    return screens.some(function (row) { return row[0] === screen; }) ||
      ['lead','profile','scope'].includes(screen) ? screen : 'login';
  }
  function contactLimit(s,l){return l.scenario==='S6'?1:s.rules.limit;}
  function permissionHold(l,purpose){if(!l.identity||l.stage==='Merged')return 'Identity must be resolved first.';if(purpose!=='consultation'&&!l.email)return 'An email address is required for email contact.';if(l.suppressed)return 'Delivery is suppressed after a bounce; resolve the contact details first.';if(purpose==='consultation')return l.consultationConsent&&l.phone?'':'No evidenced permission for an advisor callback.';return !l.consent||!l.purposes.includes(purpose||'marketing')?'No current permission for this purpose and channel.':'';}
  function blocked(s,l,purpose){return permissionHold(l,purpose)||(l.sent>=contactLimit(s,l)?'The configured message limit has been reached.':'');}
  function quiet(r){return r.quietStart>r.quietEnd?r.now>=r.quietStart||r.now<r.quietEnd:r.now>=r.quietStart&&r.now<r.quietEnd;}
  function stopMessages(l){l.messages.forEach(function(m){if(['Draft','Approved','Scheduled','Held','Failed'].includes(m.status)){m.status='Stopped';m.approved=false;}});}
  function routePriority(s,l){if(l.score==null)return 'Awaiting score';if(l.score>=s.rules.threshold||l.scenario==='S6')return 'Handoff review';return l.sent>=s.rules.limit?'Dormant':'Contacted';}
  function run(ctx,l){var s=state(ctx);if(['Merged','Closed','Customer','Advisor assigned','Application','Not ready','Declined','Withdrawn','Paused'].includes(l.stage))return;if(!l.identity){l.stage='Identity review';event(ctx,l,'A1','Possible duplicate: contact held for a human identity decision.');return;}var directConsult=l.scenario==='S7'&&!l.email,reason=directConsult?permissionHold(l,'consultation'):blocked(s,l);if(reason){l.stage='Consent hold';event(ctx,l,'C1',reason);return;}if(!directConsult&&l.score==null){l.stage='Awaiting score';event(ctx,l,'A8','Supplied score is missing. Waiting for the source system.');return;}if(['Dormant','Paused','Closed','Customer','Merged'].includes(l.stage))return;
    if(l.scenario==='S4'&&!l.revivalApproved){l.stage='Revival review';event(ctx,l,'A10','Dormant revival awaits G3 human campaign review.');return;}if(!l.personaReviewed){if(['S6','S7'].includes(l.scenario)||Number(l.personaConfidence==null?.55:l.personaConfidence)<.60){l.stage='Persona review';event(ctx,l,'A2','Proposed '+l.scenario+' from Japan survey rules. G2 review required.');return;}l.personaReviewed=true;event(ctx,l,'A2','High-confidence '+l.scenario+' classification accepted; G2 not required.');}
    if(directConsult){l.stage='Handoff review';event(ctx,l,'A3 → A9','Consultation notes retained. No email captured: skip email and review the advisor handoff using evidenced callback permission.');return;}var m=l.messages[l.messages.length-1];if(!m){m={id:A.util.uid('M'),status:'Draft',approved:false,subject:'Coverage options based on your needs',text:draftText(l),disclosure:'Product terms, eligibility and exclusions apply. No guaranteed result.'};l.messages.push(m);event(ctx,l,'A4 / A5','English draft prepared using the campaign brief and approved product facts.');}
    if(!m.approved){l.stage='Content review';return;}if(m.status==='Sent'){l.stage=routePriority(s,l);event(ctx,l,'A8','Supplied score '+l.score+' retained; next action explained by threshold '+s.rules.threshold+'.');return;}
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
      ['Awaiting review', leads.filter(function(l){return /review/i.test(l.stage);}).length, 'clipboard-check', 'violet'],
      ['Advisor handoffs', handoffCount(s,leads), 'hand-off', 'green']
    ];
  }
  function kpis(s){return h`<div data-tour="dashboard-kpis" class="jp-kpis" tabindex="0" role="region" aria-label="Workspace metrics">${stats(s).map(function(k){return h`<article class="jp-kpi"><span class="jp-kpi-icon" data-tone="${k[3]}">${icon(k[2])}</span><span>${k[0]}</span><strong>${k[1].toLocaleString('en-US')}</strong></article>`;})}</div>`;}
  function leadSelect(ctx,label){var s=state(ctx),current=lead(ctx),rows=[current].concat(active(s).filter(function(l){return l.id!==current.id;}).slice(0,49));return h`<div class="jp-row jp-wrap"><label class="jp-field jp-lead-selector"><span>${label||'Lead'}</span><select data-action="jp-action" data-command="select-lead">${rows.map(function(l){return h`<option value="${l.id}"${l.id===current.id?A.util.raw(' selected'):''}>${l.name} / ${l.id} / ${l.stage}</option>`;})}</select></label>${link('Find another lead','leads')}</div>`;}

  function matchesLead(l,q){return [l.name,l.latin,l.email,l.phone,l.id,l.sourceKey,l.source,l.location,l.needs].join(' ').toLowerCase().includes(q.toLowerCase());}
  function pageRows(ctx,rows,key){var s=state(ctx),size=25,wanted=ctx.params.id,index=rows.findIndex(function(row){return row.id===wanted||row.lead===wanted;});if(index>=0&&s.ui.focus!==key+'|'+wanted){s.ui.pages[key]=Math.floor(index/size);s.ui.focus=key+'|'+wanted;}var page=Math.max(0,Math.min(s.ui.pages[key]||0,Math.ceil(rows.length/size)-1));s.ui.pages[key]=page;return rows.slice(page*size,(page+1)*size);}
  function pager(ctx,rows,key){var page=state(ctx).ui.pages[key]||0,total=Math.ceil(rows.length/25);return h`<nav class="jp-pagination" aria-label="${key} pages"><span>${rows.length?Math.min(page*25+1,rows.length):0} - ${Math.min((page+1)*25,rows.length)} of ${rows.length} records</span><div><button class="jp-btn" data-action="jp-action" data-command="page" data-key="${key}" data-page="${page-1}"${page===0?A.util.raw(' disabled'):''}>Previous</button><button class="jp-btn" data-action="jp-action" data-command="page" data-key="${key}" data-page="${page+1}"${page+1>=total?A.util.raw(' disabled'):''}>Next</button></div></nav>`;}
  function leadResults(ctx,list){return h`${leadRows(ctx,pageRows(ctx,list,'leads'))}${pager(ctx,list,'leads')}`;}
  function leadRows(ctx,list){return list.length?h`<div class="jp-lead-grid jp-register"><div class="jp-register-head" aria-hidden="true"><span>Person</span><span>Contact & source</span><span>Qualification</span><span>Status & owner</span><span></span></div>${list.map(function(l){return h`<button class="jp-lead-card jp-register-row" type="button" data-action="jp-go" data-screen="lead" data-id="${l.id}"><span class="jp-register-person"><span class="jp-avatar">${l.name.slice(0,1)}</span><span><strong>${l.name}</strong><small>${leadIdentifier(l)}</small></span></span><span class="jp-register-contact"><strong>${l.email||l.phone}</strong><small>${l.source} · ${l.location}</small></span><span class="jp-register-qualification"><span class="jp-score" aria-label="Supplied score ${l.score==null?'not available':l.score}">${l.score==null?'—':l.score}</span><span><strong>${l.scenario}</strong><small>Supplied score</small></span></span><span class="jp-register-status">${tag(l.stage,tone(l.stage))}<small>${l.owner}</small></span>${icon('chevron-right',16)}</button>`;})}</div>`:empty('No leads match these filters.');}
  function timeline(rows,plainNames){return rows.length?h`<ol class="jp-timeline">${rows.slice(0,30).map(function(r){return h`<li><span class="jp-timeline-dot">${icon('check',12)}</span><div><strong>${plainNames?nodeLabel(r.agent):r.agent}${r.actor?' · '+r.actor.name:''}</strong><p>${r.text}</p><time>${new Date(r.at).toLocaleString('en-GB',{timeZone:'Asia/Tokyo',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})} JST</time></div></li>`;})}</ol>`:empty('No additional activity yet. Run a workflow or record a review.');}
  var pages={};
  pages.scope=function(ctx){return h`${head('Lead Management scope','The existing lead workflow plus the 14 lead management capabilities in scope.',link('Explore agent execution','agents',null,true))}${panel('What this application does',h`<p>Capture a quote, consultation or referred enquiry; retain its source and introducing agent; resolve the person and permission; run the S1–S7 journeys with the G1–G4 human gates; allocate an eligible advisor; then track the application and actual policy outcome. Non-converted leads return to an agreed follow-up path. Existing customers enter purpose-permitted servicing journeys.</p><div class="jp-scope-boundary"><strong>Existing prototype capabilities</strong><span>A1 identity, A2 persona, A3 intent, A4 strategy, A5 writer, A6 send, A8 priority route, A9 briefing, A10 dormancy and A11 cadence; all four human gates.</span><strong>Lead management additions</strong><span>Acquisition briefs, dynamic capture, source attribution, duplicate review, evidenced consent, eligible advisor allocation, SLA tracking, applications, separate policy sales, customer journeys and reconciled reporting.</span><strong>Agreed score and outcome rules</strong><span>The supplied score is consumed unchanged. The routing threshold determines whether a scored lead proceeds to advisor handoff. G4 acceptance records an advisor handoff; a policy sale requires a separate application outcome.</span></div>`)}${panel('Connected agent & human-gate flow',connectedGraph())}${panel('All Japan review gates',gateCards(),link('Review queue','reviews'))}${panel('Lead management scope · 14 capabilities',h`<div class="jp-scope-grid">${scope.map(function(item){return h`<article class="jp-scope-card" data-scope="${item[0]}"><span class="jp-scope-number">${item[0]}</span><h3>${item[1]}</h3><p>${item[2]}</p><small>${item[4]}</small>${link('Explore this capability',item[3])}</article>`;})}</div>`)}${panel('Japan scenario paths',h`<div class="jp-scenario-paths"><article><h3>S1–S3 / S5 · prospect nurturing</h3><p>A1 → A2 → G2 when uncertain → A4 → A5 → G1 → A6 → A3 → A8. Continue through A11 follow-up or A10 dormancy below the threshold, or A9 / G4 advisor handoff when eligible.</p></article><article><h3>S4 · dormant revival</h3><p>A10 checks eligibility → G3 approves the revival → A1 / A2 restart the permitted nurturing loop. Suppressed or ineligible leads stay dormant.</p></article><article><h3>S6 · face-to-face consultation</h3><p>A1 → A2 → mandatory G2 → A3 reads enquiry notes → one reviewed email through A4 / A5 / G1 / A6 → A9 → G4.</p></article><article><h3>S7 · web-to-call / seminar</h3><p>A1 → A2 → mandatory G2 → A3. With permitted email, use the reviewed email path before handoff. Otherwise route to a human handoff review without inventing email permission.</p></article></div>`)}`;};
  pages.login=function(ctx){return auth(ctx,false);};pages.signup=function(ctx){return auth(ctx,true);};
  function auth(ctx,signup){return h`<div class="jp-auth"><section class="jp-auth-story" data-context-help="off"><div class="jp-brand"><img src="assets/images/metlife-logo.svg" alt=""><strong>MetLife <small>Lead Management</small></strong></div><div><span class="jp-auth-label">LEAD MANAGEMENT</span><h1>One workspace.<span>Every opportunity.</span></h1><p>Bring every enquiry, agent decision and advisor handoff into one clear workflow.</p><ol class="jp-auth-path" aria-label="Lead management workflow"><li><span>01</span><div><strong>Capture</strong><small>Keep the person, source and permission together.</small></div></li><li><span>02</span><div><strong>Qualify</strong><small>Coordinate agents and human review.</small></div></li><li><span>03</span><div><strong>Connect</strong><small>Give the right advisor a clear next action.</small></div></li></ol></div><small>Lead Management workspace</small></section><section class="jp-auth-form"><div data-tour="jp-auth-controls"><img class="jp-auth-mark" src="assets/images/metlife-logo.svg" alt="MetLife"><p class="jp-eyebrow">Lead Management</p><h2>${signup?'Create your account':'Welcome back'}</h2><p>${signup?'Create a read-only demo Viewer account.':'Use your work email to sign in.'}</p>${form(signup?'signup':'login',h`${signup?field('Full name','name','',null,true):''}${field('Email address','email',signup?'':'advisor@example.test','email',true)}${field('Password','password','','password',true)}${signup?h`<label class="jp-check"><input type="checkbox" name="terms" required> I agree to the workspace terms.</label>`:h`<div class="jp-row"><label class="jp-check"><input type="checkbox" name="remember"> Remember my email</label>${btn('Show password','password',{ghost:true})}</div>`}`,signup?'Create account':'Sign in')}<details class="jp-demo"><summary>Demo accounts</summary><p>Demo password · Demo123!</p><ul>${demoAccounts.map(function(account){return h`<li>${account.role} · ${account.email}${account===assignedReviewer?' · assigned reviewer':''}</li>`;})}</ul></details><p>${signup?'Already have an account?':'New to the workspace?'} <button class="jp-inline" data-action="jp-go" data-screen="${signup?'login':'signup'}">${signup?'Sign in':'Create an account'}</button></p></div></section></div>`;}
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
    return h`${head('Workspace overview','',link('Capture enquiry','capture',null,true))}${kpis(s)}
      <div class="jp-dashboard-grid">
        ${panel('Lead journey',journey,link('View analytics','analytics'))}
        ${panel('Lead sources',leadSourceChart(leads))}
        ${panel('Recently worked leads',recentlyWorked(leads,s.events),link('All leads','leads'))}
        ${panel('Recent activity',timeline(s.events.slice(0,4),true),link('All activity','activity'))}
      </div>`;
  };
  pages.capture=function(ctx){
    var sample=state(ctx).s1Replay?A.japanS1Tour.enquiry:{}, publicForm=ctx.params.surface==='lead-gen';
    var body=h`<section class="jp-intake-section" aria-labelledby="intake-request">
      <h2 id="intake-request">Enquiry details</h2>
      <div class="jp-intake-fields">
        ${select('Enquiry type','type',[['quote','Quote'],['face_to_face','Face-to-face consultation'],['web_to_call','Callback'],['seminar','Seminar']],'quote')}
        ${select('Product interest','product',['Life','Savings'],'Life')}
        ${area(publicForm?'What would you like to discuss?':'Reason for enquiry','needs',sample.needs||'',true)}
        ${select('Source channel','source',['Newsletter','Quote form','Consultation form','Campaign','Advisor referral'],'Quote form')}
        ${field('Introducing agent','referral','AG-JP-002',null,true)}
      </div></section>
    <section class="jp-intake-section" aria-labelledby="intake-contact">
      <h2 id="intake-contact">Contact details</h2>
      <div class="jp-intake-fields">
        <div class="jp-span">${field('Full name','name',sample.name||'',null,true)}</div>
        ${field('Email address','email',sample.email||'','email',true)}
        ${field('Phone number','phone',sample.phone||'','tel',true)}
        ${select('Location','location',['Tokyo','Osaka','Nagoya'],'Tokyo')}
        ${select('Preferred language','language',['English'],'English')}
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
        <label class="jp-check jp-consultation-only" hidden><input type="checkbox" name="consultationConsent" disabled><span>${publicForm?'I would like an advisor to call me about this enquiry.':'The person requested an advisor callback about this enquiry.'}</span></label>
        <label class="jp-check"><input type="checkbox" name="consent"><span>${publicForm?'I agree to receive emails about this enquiry and marketing offers.':'The person agreed to receive emails about this enquiry and marketing offers.'}</span></label>
      </div></section>`;
    return h`<div class="jp-intake-sheet" data-context-help="off">
      ${head(publicForm?'Submit an enquiry':'New enquiry','* Required fields')}
      ${form('capture',body,publicForm?'Submit enquiry':'Create lead')}
    </div>`;
  };
  pages.leads=function(ctx){var s=state(ctx),list=active(s).filter(function(l){return (s.ui.filter==='All'||l.stage===s.ui.filter)&&matchesLead(l,s.ui.q);});return h`${head('Leads','',h`<div class="jp-row jp-wrap">${demoBatchControls(s)}${link('New enquiry','capture',null,true)}</div>`)}<div class="jp-toolbar jp-register-tools" data-tour="lead-search"><label class="jp-search">${icon('search')}<input type="search" aria-label="Search leads" data-action="jp-search" value="${s.ui.q}" placeholder="Search by name, email or lead ID"></label><label class="jp-field"><span class="sr-only">Lead status</span><select data-action="jp-action" data-command="filter">${['All'].concat(Array.from(new Set(active(s).map(function(l){return l.stage;})))).map(function(v){return h`<option${v===s.ui.filter?A.util.raw(' selected'):''}>${v}</option>`;})}</select></label>${btn('Run eligible leads','run-all',{icon:'play'})}</div><div data-jp-lead-results>${leadResults(ctx,list)}</div>`;};
  function leadIdentifier(lead) {
    return lead.latin && lead.latin!==lead.name && lead.latin!==lead.id ? lead.latin+' · '+lead.id : lead.id;
  }
  function reviewAction(gate) {
    return {G1:'Review email draft',G2:'Confirm lead persona',G3:'Review revival plan',G4:'Review advisor handoff'}[gate];
  }
  function factRows(rows){return h`<dl class="jp-summary-facts">${rows.map(function(row){return h`<div><dt>${row[0]}</dt><dd>${row[1]}</dd></div>`;})}</dl>`;}
  function pendingGate(l){return {'Content review':'G1','Persona review':'G2','Revival review':'G3','Handoff review':'G4','Allocation hold':'G4'}[l.stage]||null;}
  function activeAgent(l){return {'Identity review':'A1','Consent hold':'C1','Persona review':'A2','Content review':'A5','Scheduled':'A11','Held':'A11','Delivery failed':'A6','Contacted':'A8','Awaiting score':'A8','Dormant':'A10','Revival review':'A10','Handoff review':'A9','Allocation hold':'LM1','Advisor assigned':'LM1','Application':'LM2','Customer':'LM3'}[l.stage]||'A1';}
  function pipeline(ctx,l){var current=activeAgent(l),gate=pendingGate(l),ids=['A1','C1','A2','A4','A5','A6','A11','A3','A8','A10','A9'],executed=function(id){return l.history.some(function(e){return new RegExp('(?:^|[^A-Z0-9])'+id+'(?:$|[^A-Z0-9])').test(e.agent);});};
    return h`<div class="jp-pipeline">${ids.map(function(id){var item=agents.find(function(a){return a[0]===id;}),done=id==='A1'?l.identity:id==='C1'?!permissionHold(l,l.scenario==='S7'&&!l.email?'consultation':'marketing'):id==='A2'?!!l.personaReviewed||l.messages.length>0:id==='A4'||id==='A5'?l.messages.length>0:id==='A6'?l.messages.some(function(m){return m.status==='Sent';}):executed(id),status=id===current?'Current':done?'Completed':'Pending';return h`<button type="button" class="jp-pipeline-step" data-state="${status.toLowerCase()}" data-action="jp-action" data-command="agent-detail" data-id="${id}"><span class="jp-pipeline-icon">${icon(status==='Completed'?'check-circle':status==='Current'?'activity':'circle',17)}</span><span><strong>${item[1]}</strong><small>${item[2]}</small></span><span class="jp-pipeline-meta"><span>${id}</span>${id===current&&gate?tag(gate,'amber'):tag(status,status==='Completed'?'green':status==='Current'?'blue':'neutral')}</span></button>`;})}</div><footer class="jp-pipeline-footer">${link('View connected flow','agents',l.id)}${gate?link('Human review','reviews',l.id,true):btn('Run / resume','run',{id:l.id,primary:true})}</footer>`;
  }
  pages.lead=function(ctx){var s=state(ctx),l=lead(ctx),m=l.messages[l.messages.length-1],gate=pendingGate(l),scenario=scenarios.find(function(sc){return sc[0]===l.scenario;}),current=activeAgent(l),app=s.applications.find(function(a){return a.lead===l.id;}),advisor=people.find(function(p){return p.id===l.advisor;}),latest=l.history[0],when=function(at){return at?new Date(at).toLocaleString('en-GB',{timeZone:'Asia/Tokyo',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})+' JST':'—';};
    return h`<div class="jp-lead-detail"><header class="jp-detail-heading"><div><div class="jp-detail-breadcrumb"><button data-action="jp-go" data-screen="leads">${icon('arrow-left',14)} Back to leads</button><span>/</span><span>Lead details</span></div><h1 id="main-title" tabindex="-1">${l.name}</h1><p>${leadIdentifier(l)} · ${l.source}</p></div><div class="jp-row jp-wrap">${btn('Simulation','demo-mode',{id:l.id,icon:'activity'})}${btn('Export','export',{id:l.id,icon:'download'})}${tag(l.stage,tone(l.stage))}</div></header>
    <div class="jp-detail-layout"><div class="jp-detail-workflow" data-tour="lead-workflow">
      ${panel(gate?reviewAction(gate):'Next action',h`<div class="jp-status-copy"><p>${nextAction(l)}</p>${gate?h`<p class="jp-review-owner">Assigned to ${assignedReviewer.name}</p>${link('Open review',gate==='G4'?'handoff':'reviews',l.id,true)}`:''}</div>${l.score!=null&&m&&['Scheduled','Held','Approved','Failed'].includes(m.status)?h`<div class="jp-status-actions">${btn(m.status==='Failed'?'Retry permitted contact':'Release permitted contact','send',{id:l.id,primary:true})}</div>`:''}`)}
      ${panel('Quick details',h`<div class="jp-quick-details">${[['Started',when(l.history[l.history.length-1]&&l.history[l.history.length-1].at)],['Emails sent',String(l.sent)],['Last updated',when(latest&&latest.at)]].map(function(row){return h`<div><span>${row[0]}</span><strong>${row[1]}</strong></div>`;})}</div>`)}
      ${panel('Agent pipeline',pipeline(ctx,l),tag('Current: '+current))}
      ${panel('Recent activity',timeline(l.history.slice(0,5)),btn('View all','lead-history',{id:l.id,ghost:true}))}
      ${panel('Communication history',h`<div class="jp-communication">${l.messages.length?l.messages.map(function(message,index){message=messageView(l,message);return h`<button type="button" data-action="jp-action" data-command="email-detail" data-id="${l.id}" data-message="${message.id}"><span><strong>Email #${index+1} · ${message.subject}</strong><small>${message.text}</small><span class="jp-row jp-wrap">${tag(message.status,tone(message.status))}${message.status==='Sent'?tag(l.events.length?'Engagement recorded':'No response yet',l.events.length?'green':'neutral'):''}</span></span><time>${when(message.sentAt)}</time></button>`;}):h`<p class="jp-muted">No communication yet.</p>`}</div>${m&&m.status==='Sent'?h`<div class="jp-communication-actions">${btn('Record engagement','engagement',{id:l.id})}${!l.advisor&&l.sent<contactLimit(s,l)?btn('Simulate next cadence','cadence',{id:l.id}):''}</div>`:''}`)}
      ${app||advisor?h`${panel('Advisor & application',h`${factRows([['Advisor',advisor?advisor.name:'Not assigned'],['Response deadline',when(l.deadline)],['First contact',when(l.firstContact)],['Application',app?app.id:'Not started'],['Policy outcome',app?app.outcome:'Not recorded']])}<div class="jp-detail-links">${link('Advisor workspace','handoff',l.id)}${link('Application details','applications',l.id)}</div>`)}`:''}
    </div><aside class="jp-detail-profile">
      ${panel('Lead summary',h`${factRows([['Email',l.email||'Not captured'],['Phone',l.phone],['Scenario',l.scenario+' · '+scenario[1]],['Confidence',l.personaConfidence!=null?Math.round(l.personaConfidence*100)+'%':'Not recorded'],['Message tone','Polite English'],['Emails sent',l.sent+' / '+contactLimit(s,l)],['Next email',m&&m.scheduledFor||'Not scheduled'],['Thread ID','demo-'+l.id.toLowerCase()]])}<details class="jp-supporting"><summary>Qualification details</summary>${factRows([['Supplied score',l.score??'Missing'],['Threshold',s.rules.threshold],['Score source',l.scoreSource],['Score date',Number.isFinite(Date.parse(l.scoreDate))?when(l.scoreDate):'Not supplied'],['Review gate',gate||'None pending']])}</details>`)}
      ${panel('What we know about this lead',h`<div class="jp-known"><article><strong>Buying interest · survey</strong><p>${l.survey?({A:'Ready to buy',B:'Comparing products',C:'Exploring options'}[l.survey.ans3]||'Not recorded'):l.needs}</p></article><article><strong>Life event · survey</strong><p>${l.survey?l.survey.ans4:l.scenario==='S2'?'Life event reported':'Not recorded'}</p></article><article><strong>Signals & product interest</strong><p>${l.product} · ${l.events.length?l.events.length+' engagement event(s) recorded':l.needs}</p></article></div>`)}
      ${l.provenance?panel('Source record',h`${factRows([['Origin',l.provenance.kind==='generated-scenario'?'Generated test scenario':'Imported enquiry'],['Source',l.provenance.source.workbook+' / row '+l.provenance.source.row],['Original identifier',(l.sourceData&&(l.sourceData.QUOTE_NO||l.sourceData.REQUEST_ID||l.sourceData.id))||l.sourceKey||l.id],['Quality checks',(l.qualityIssues||[]).join(', ')||'No source issues recorded']])}`):''}${l.events.length?panel('Recorded engagement',timeline(l.events.map(function(e){return {at:e.at,agent:e.id?'Adobe Analytics':'Engagement',text:e.type+(e.campaign?' / '+e.campaign:'')+(e.beforeIntake?' / Recorded before this enquiry; chronology review required.':'')};}))):''}${panel('Lead management details',h`${factRows([['Source channel',l.source],['Introducing agent',l.referral],['Sharing owner',l.owner],['Relationship',l.relationship],['Permission',l.consent?'Email · '+l.purposes.join(', '):l.consultationConsent?'Consultation callback':'Not granted'],['Location / language',l.location+' / '+l.language],['Advisor',advisor?advisor.name:'Not assigned']])}<div class="jp-detail-links">${link('Preferences','consent',l.id)}${!l.identity?link('Resolve identity','identity',l.id):''}${link(advisor?'Advisor workspace':'Advisor brief','handoff',l.id)}</div>`)}
    </aside></div></div>`;
  };
  function nextAction(l){return {'Scheduled':'A reviewed email is scheduled. Recheck current permission and contact timing before release.','Held':'Waiting for the next permitted contact window. The approved email remains on hold.','Application':'Record identity checks, underwriting and the actual application outcome.','Delivery failed':'Review the failed sample delivery and retry only when contact is permitted.','Contacted':'Wait for engagement or prepare the next reviewed follow-up when cadence permits.','Identity review':'Review the possible duplicate and confirm the person before contact.','Consent hold':'Record current permission evidence or keep the lead on hold.','Persona review':'Confirm the proposed Japan scenario at G2.','Content review':'Review the draft, product facts and disclosure at G1.','Awaiting score':'Waiting for the source system to supply a score.','Handoff review':'Check advisor eligibility, capacity and the structured needs brief at G4.','Advisor assigned':'Record first contact, then track the application separately.','Customer':'Choose a purpose-permitted customer journey.','Revival review':'Review the proposed revival conditions at G3 before restarting the dormant journey.','Dormant':'Record the non-conversion reason and choose nurture, pause or close.'}[l.stage]||'Resume the agents to check the next permitted action.';}
  pages.identity=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return !l.identity;});return h`${head('Identity & duplicate review','Resolve uncertain matches without losing enquiry history, source or ownership.')}${rows.length?pageRows(ctx,rows,'identity').map(function(l){var match=s.leads.find(function(other){return other.id!==l.id&&((l.email&&other.email.toLowerCase()===l.email.toLowerCase())||(l.sourceKey&&other.sourceKey===l.sourceKey&&other.provenance&&l.provenance&&other.provenance.source.workbook===l.provenance.source.workbook))&&other.stage!=='Merged';});return panel('Possible match · '+l.id,h`<div class="jp-compare"><article><h3>${l.name}</h3><p>${l.email}</p><p>${l.source} · ${l.referral}</p>${tag(l.relationship,'amber')}</article><span>${icon('git-merge',24)}</span><article><h3>${match?match.name:'No exact email match'}</h3><p>${match?match.id:'Manual person confirmation'}</p><p>${match?match.source:''}</p></article></div>${form('identity',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="match" value="${match?match.id:''}">${select('Decision','decision',match?[['merge','Same person · merge into '+match.id],['separate','Different person · keep separate']]:[['separate','Confirm as a separate person']],'merge')}${select('Relationship','relationship',['New prospect','Existing customer'],'New prospect')}${area('Review reason','reason','',true)}`,'Record identity decision')}`); } ):empty('All current identities are resolved.')}${pager(ctx,rows,'identity')}`;};
  pages.consent=function(ctx){var l=lead(ctx);return h`${head('Consent & preferences','Every contact checks purpose, channel, evidence and the latest withdrawal.')}${leadSelect(ctx)}<div class="jp-two">${panel('Permission record',h`<dl class="jp-dl"><div><dt>Person</dt><dd>${l.name} · ${l.id}</dd></div><div><dt>Current email permission</dt><dd>${tag(l.consent?'Granted':'Unknown / withdrawn',l.consent?'green':'amber')}</dd></div><div><dt>Purpose</dt><dd>${l.purposes.join(', ')||'None'}</dd></div><div><dt>Evidence</dt><dd>${l.consentSource} · ${l.consentAt}</dd></div></dl>${btn('Withdraw email permission','withdraw',{id:l.id})}`)}${panel('Record an evidenced preference',form('consent',h`<input type="hidden" name="lead" value="${l.id}">${select('Email permission','permission',[['granted','Granted'],['unknown','Unknown / not granted']],'granted')}${field('Evidence / form reference','evidence','',null,true)}<label class="jp-check"><input type="checkbox" name="marketing"${l.purposes.includes('marketing')?A.util.raw(' checked'):''}> Enquiry and marketing</label><label class="jp-check"><input type="checkbox" name="servicing"${l.purposes.includes('servicing')?A.util.raw(' checked'):''}> Policy servicing / renewal</label>`,'Save preference',l.id))}<div class="jp-span">${panel('Contact status',h`<p>Approved and scheduled contact is stopped immediately when permission is withdrawn. A consultation request alone does not grant marketing permission.</p>${l.messages.map(function(m){return h`<div class="jp-list-row"><span>${messageView(l,m).subject}</span>${tag(m.status,tone(m.status))}</div>`;})}`)}</div></div>`;};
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
    return h`${head('Campaigns','',create)}${editor}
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
  pages.reviews=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return /Persona review|Content review|Handoff review|Revival review/.test(l.stage);});return h`${head('Human reviews','')}${s.campaigns.filter(function(c){return c.status==='Review';}).map(function(c){return panel('G3 · Campaign review',h`<h3>${c.name}</h3><p>${c.objective} · ${c.product} · ${c.audience}</p><p>${c.disclosure}</p>${form('campaign-approve',h`<input type="hidden" name="campaign" value="${c.id}">${area('Reviewer decision note','note','',true)}<label class="jp-check"><input type="checkbox" name="facts" required> The audience, product facts and disclosures match the brief.</label>`,'Approve campaign')}`);})}${pageRows(ctx,rows,'reviews').map(function(l){var gate=pendingGate(l),m=messageView(l,l.messages.at(-1));return panel(l.name+' · '+reviewAction(gate),h`<div class="jp-row jp-wrap">${tag(l.scenario)}${tag(l.source)}${link('Lead details','lead',l.id)}</div><p>${nextAction(l)}</p>${l.stage==='Content review'&&m?h`<h3 class="jp-draft-subject">${m.subject}</h3>${may(s,'review') || s1Forms[s.s1Replay?.id]==='review' ? h`<details class="jp-supporting"><summary>Compare original draft</summary><p class="jp-draft">${m.text}</p></details>` : h`<p class="jp-draft">${m.text}</p>`}<p class="jp-muted">${m.disclosure}</p>${l.reviewNote?h`<p class="jp-review-note"><strong>Reviewer feedback</strong> ${l.reviewNote}</p>`:''}`:''}${l.stage==='Handoff review'?link('Review brief and allocate advisor','handoff',l.id,true):form('review',h`<input type="hidden" name="lead" value="${l.id}">${l.stage==='Persona review'?select('Confirmed Japan scenario','scenario',scenarios.map(function(sc){return [sc[0],sc[0]+' · '+sc[1]];}),l.scenario):l.stage==='Content review'?area('Reviewed message','message',m&&m.text,true):''}${select('Decision','decision',[['approve','Approve'],['changes','Request changes'],['reject','Reject and redraft'],['hold','Hold']],'approve')}${area('Review note','note','',true)}${l.stage==='Content review'?h`<label class="jp-check jp-span"><input type="checkbox" name="facts" required> Checked product facts, suitability wording and disclosure against the approved brief.</label>`:''}`,'Record decision')}`);})}${!rows.length&&!s.campaigns.some(function(c){return c.status==='Review';})?empty('No open reviews. Run eligible leads or submit a campaign brief.'):''}${pager(ctx,rows,'reviews')}`;};
  function roleList(rows) {
    return h`<dl class="jp-role-list">${rows.map(function (row) {
      return h`<div><dt>${row[0]} · ${row[1]}</dt><dd>${row[2]}</dd></div>`;
    })}</dl>`;
  }
  pages.agents=function(){
    var listedAgents = agents.filter(function (agent) { return !agent[0].startsWith('LM'); });
    var humanGates = gates.map(function (gate) {
      return [gate.id, gate.title, gate.when + ' ' + gate.choices];
    });
    return h`${head('Agents & human gates')}${panel('Agents',roleList(listedAgents))}${panel('Human gates',roleList(humanGates))}`;
  };
  function advisorFor(s,l){return people.filter(function(p){return p.location===l.location&&p.language===l.language&&p.skills.includes(l.product)&&s.leads.filter(function(other){return other.advisor===p.id&&other.stage!=='Closed'&&other.stage!=='Customer';}).length+s.journeys.filter(function(j){return j.advisor===p.id&&j.outcome==='In progress';}).length<p.capacity;});}
  pages.handoff=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return l.stage==='Handoff review'||l.advisor||l.stage==='Allocation hold';});return h`${head('Advisor workspace')}${customerInbox(ctx,s)}${rows.length?pageRows(ctx,rows,'handoff').map(function(l){var advisor=people.find(function(p){return p.id===l.advisor;}),eligible=advisorFor(s,l);return panel(l.name+' · '+l.id,h`<div class="jp-two"><div><h3>Structured needs brief</h3><dl class="jp-dl">${[['Need / enquiry',l.needs],['Source & introducing agent',l.source+' · '+l.referral],['Sharing owner',l.owner],['Location / language / skill',l.location+' / '+l.language+' / '+l.product],['Permission',l.consent?'Email · '+l.purposes.join(', '):l.consultationConsent?'Advisor callback requested · evidenced enquiry':'Not granted'],['Engagement score',l.score==null?'Missing':l.score+' · '+l.scoreSource],['Suggested talking point','Confirm needs, discuss suitable options and agree the next action.']].map(function(r){return h`<div><dt>${r[0]}</dt><dd>${r[1]}</dd></div>`;})}</dl></div><div>${advisor?h`<h3>${advisor.name}</h3>${tag('Assigned','green')}<p>Response deadline: ${new Date(l.deadline).toLocaleString('en-GB',{timeZone:'Asia/Tokyo'})} JST</p><p>First contact: ${l.firstContact?new Date(l.firstContact).toLocaleString('en-GB',{timeZone:'Asia/Tokyo'}):'Not yet recorded'}</p>${!l.firstContact?btn('Record first contact','first-contact',{id:l.id,primary:true}):link('Track application','applications',l.id,true)}${Date.parse(l.deadline)<Date.now()&&!l.firstContact?h`<p class="jp-warning">Overdue — escalation required.</p>${btn('Escalate to team lead','escalate',{id:l.id})}`:''}`:form('allocate',h`<input type="hidden" name="lead" value="${l.id}">${eligible.length?select('Eligible advisor','advisor',eligible.map(function(p){return [p.id,p.name+' · '+p.location+' · '+p.language];}),eligible[0].id):h`<p class="jp-warning">No eligible advisor has capacity. Keep on hold and escalate to the team lead.</p>`}${select('G4 decision','decision',[['accept','Accept handoff'],['reject','Reject handoff'],['hold','Hold / escalate']],'accept')}${area('Advisor decision / next action','note','',true)}`,eligible.length?'Accept handoff & assign':'Record allocation hold')}</div></div>`); }):empty('No leads are ready for advisor handoff. Run or review a lead first.')}${pager(ctx,rows,'handoff')}`;};
  pages.applications=function(ctx){var s=state(ctx),list=active(s).filter(function(l){return !!l.advisor&&l.firstContact&&!s.applications.some(function(a){return a.lead===l.id;});});return h`${head('Applications & outcomes','A handoff is not a policy sale. Track the application and record the actual outcome separately.')}${list.length?panel('Ready for application',h`<div class="jp-list">${list.map(function(l){return h`<div class="jp-list-row"><span><strong>${l.name}</strong><small>${l.id} · first contact recorded</small></span>${btn('Create application','application-create',{id:l.id,primary:true})}</div>`;})}</div>`):''}${s.applications.length?s.applications.map(function(a){var l=lead(ctx,a.lead);return panel(a.id+' · '+l.name,h`<div class="jp-row jp-wrap">${tag(a.outcome,tone(a.outcome))}${tag(l.source)}<span>Advisor: ${people.find(function(p){return p.id===l.advisor;}).name}</span></div>${a.outcome==='Pending'?form('application',h`<input type="hidden" name="application" value="${a.id}">${select('Identity checks','identity',['Pending','Complete'],a.identity)}${select('Underwriting','underwriting',['Pending','Approved','Declined'],a.underwriting)}${select('Outcome','outcome',['Pending','Sale','Declined','Withdrawn','Not ready'],'Pending')}${field('Policy / outcome reference','reference',a.reference)}${area('Next action / outcome reason','note',a.note,true)}`,'Record application outcome'):h`<dl class="jp-dl"><div><dt>Outcome reference</dt><dd>${a.reference}</dd></div><div><dt>Reason / next action</dt><dd>${a.note}</dd></div></dl>${link(a.outcome==='Sale'?'Customer journeys':'Follow-up options',a.outcome==='Sale'?'customers':'revival',l.id,true)}`}`); }):empty('No applications yet. Accept an advisor handoff and record first contact. Pending applications stay open.')}`;};
  pages.revival=function(ctx){var s=state(ctx),rows=active(s).filter(function(l){return ['Dormant','Not ready','Declined','Withdrawn','Paused','Closed'].includes(l.stage);});return h`${head('Non-converted leads & revival','Use the reason for non-conversion to choose a permitted next step.')}${rows.length?pageRows(ctx,rows,'revival').map(function(l){return panel(l.name+' · '+l.id,h`${tag(l.stage,tone(l.stage))}<p>${l.reason||'A reason has not been recorded yet.'}</p>${form('revival',h`<input type="hidden" name="lead" value="${l.id}">${select('Next action','next',[['nurture','Continue nurturing / S4 revival'],['pause','Pause for later'],['close','Close with no further contact']],'pause')}${field('Follow-up date','date','','date')}${area('Reason and restart conditions','reason',l.reason,true)}`,'Record follow-up decision')}`); }):empty('No non-converted leads need a follow-up decision.')}${pager(ctx,rows,'revival')}`;};
  var customerIntents = ['Onboarding','Renewal','Retention','Additional product needs','Referral'];
  function customerPurpose(intent) {
    return ['Onboarding','Renewal','Retention'].includes(intent) ? 'servicing' : 'marketing';
  }
  function customerInsight(l,j) {
    return h`<dl class="jp-dl"><div><dt>Enquiry on file</dt><dd>${j.needAtReview||l.needs||'No need recorded yet.'}</dd></div><div><dt>Customer asked about</dt><dd>${j.kind} · ${l.product}</dd></div><div><dt>What to discuss</dt><dd>${j.note}</dd></div><div><dt>Contact permission</dt><dd>${permissionHold(l,j.purpose) || 'Email permitted for '+j.purpose}</dd></div><div><dt>Servicing owner</dt><dd>${j.owner}</dd></div></dl>`;
  }
  var customerPreview;
  function customerTourWorkspace(step) {
    if (customerPreview && customerPreview.customerTour === step) return customerPreview;
    var sample = window.AIAE_JAPAN_DATASET;
    var original = sample.journeys.find(function(j){return j.lead==='JP-1009';});
    var customer = A.util.clone(sample.leads.find(function(l){return l.id===original.lead;}));
    var previous = customerPreview && customerPreview.journeys.at(-1);
    var journey = A.util.clone(step==='JP-CUSTOMERS' || !previous ? original : previous);
    journey.outcome = 'In progress';
    if (step==='JP-CUSTOMER-INBOX') journey.advisor = journey.advisor || customer.advisor;
    else delete journey.advisor;
    customerPreview = Object.assign({},sample,{customerTour:step,leads:[customer],journeys:step==='JP-CUSTOMER-INTENT'?[]:[journey],
      ui:Object.assign({},sample.ui,{pages:{},lead:customer.id}),visited:[],events:[],applications:[]});
    return customerPreview;
  }
  function customerInbox(ctx,s) {
    var cases = s.journeys.filter(function(j){return j.advisor && (j.outcome==='In progress'||s.customerTour==='JP-CUSTOMER-INBOX');});
    if (!cases.length) return '';
    return panel('Customer handoffs',h`<div data-tour="customer-inbox">${cases.map(function(j){
      var l=lead(ctx,j.lead), advisor=people.find(function(p){return p.id===j.advisor;});
      return h`<article class="jp-customer-case"><h3>${l.name} · ${j.kind}</h3><p>Assigned to ${advisor.name}</p>${customerInsight(l,j)}${j.outcome==='Complete'?h`<p><strong>Outcome recorded</strong> · ${j.result}</p>`:form('customer-outcome',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="caseId" value="${j.id}">${area('What happened?','note','',true)}`,'Record outcome')}</article>`;
    })}</div>`);
  }
  pages.customers=function(ctx) {
    var s=state(ctx), list=active(s).filter(function(l){return l.relationship==='Existing customer'||l.stage==='Customer';});
    var l=list.find(function(row){return row.id===(ctx.params.id||s.ui.lead);}) || list[0];
    if (!l) return h`${head('Customer journeys')}${empty('Customers appear here after a confirmed match or a policy sale.')}`;
    var cases=s.journeys.filter(function(j){return j.lead===l.id;}).slice().reverse();
    return h`${head('Customer journeys')}<div data-tour="customer-picker"><label class="jp-field">Existing customer<select data-action="jp-action" data-command="select-lead">${list.map(function(row){return h`<option value="${row.id}"${row.id===l.id?A.util.raw(' selected'):''}>${row.name} · ${row.id}</option>`;})}</select></label></div>
      ${panel(l.name,h`<div data-tour="customer-profile"><dl class="jp-dl"><div><dt>Recorded need</dt><dd>${l.needs||'No need recorded yet.'}</dd></div><div><dt>Product</dt><dd>${l.product}</dd></div><div><dt>Contact permission</dt><dd>${l.consent?l.purposes.join(', ')||'No purpose recorded':'No email permission'}</dd></div><div><dt>Servicing owner</dt><dd>${l.owner}</dd></div></dl><div class="jp-row jp-wrap">${link('View lead record','lead',l.id)}${link('Contact preferences','consent',l.id)}</div></div>`)}
      ${panel('Identify the opportunity',h`<div data-tour="customer-intent">${form('customer',h`<input type="hidden" name="lead" value="${l.id}">${select('What does the customer need?','journey',customerIntents,'Onboarding')}${area('What should the advisor discuss?','note','',true)}`,'Prepare advisor brief')}</div>`)}
      ${cases.map(function(j,i){
        var eligible=advisorFor(s,l), hold=permissionHold(l,j.purpose), advisor=people.find(function(p){return p.id===j.advisor;});
        return panel('Advisor brief · '+j.kind,h`<div${i===0?A.util.raw(' data-tour="customer-brief"'):''}>${customerInsight(l,j)}</div>
          ${j.outcome==='Complete'?h`<p><strong>Completed</strong> · ${j.result||'Completion recorded'}</p>`:advisor?h`<p>Assigned to ${advisor.name}</p>${link('Open advisor workspace','handoff',l.id)}`:h`<div${i===0?A.util.raw(' data-tour="customer-handoff"'):''}>${hold?h`<p class="jp-warning">${hold}</p>${link('Review contact preferences','consent',l.id)}`:eligible.length?form('customer-handoff',h`<input type="hidden" name="lead" value="${l.id}"><input type="hidden" name="caseId" value="${j.id}">${select('Advisor','advisor',eligible.map(function(p){return [p.id,p.name+' · '+p.location];}),eligible[0].id)}`,'Hand off to advisor'):h`<p>No matching advisor has capacity. This brief stays open.</p>`}</div>`}`);
      })}`;
  };
  pages.analytics=function(ctx){var s=state(ctx),sources=Array.from(new Set(active(s).map(function(l){return l.source;})));return h`${head('Attribution & outcomes','Follow each source through lead creation, advisor handoff, application and recorded sale.',btn('Export report','export',{icon:'download'}))}${kpis(s)}${panel('Imported engagement',h`<div class="jp-metrics-strip">${Object.entries(s.metadata.counts.analyticsTypes).map(function(row){return h`<div><strong>${row[1]}</strong><span>${row[0]}</span></div>`;})}</div><p class="jp-muted">${s.metadata.counts.analyticsLinkage.matched} events linked to a unique quote; ${s.metadata.counts.analyticsLinkage.unmatched} unmatched and ${s.metadata.counts.analyticsLinkage.ambiguous} ambiguous events retained for reconciliation. ${s.metadata.counts.eventsBeforeIntake} linked events precede their enquiry. Source events do not establish consent or a policy sale.</p>`)}${panel('Source-to-outcome reporting',h`<div class="jp-table-wrap"><table class="jp-table"><thead><tr><th>Source</th><th>Leads</th><th>Handoffs</th><th>Applications</th><th>Policy sales</th><th>Awaiting first contact</th></tr></thead><tbody>${sources.map(function(source){var list=active(s).filter(function(l){return l.source===source;}),ids=list.map(function(l){return l.id;}),apps=s.applications.filter(function(a){return ids.includes(a.lead);});return h`<tr><td>${source}</td><td>${list.length}</td><td>${handoffCount(s,list)}</td><td>${apps.length}</td><td>${apps.filter(function(a){return a.outcome==='Sale';}).length}</td><td>${list.filter(function(l){return l.advisor&&!l.firstContact;}).length}</td></tr>`;})}</tbody></table></div><p class="jp-muted">Totals are derived from the visible sample records. Duplicate merges keep original source attribution in the lead history. Pending and missing outcomes remain separate from recorded sales.</p>`)}${panel('Pending outcomes to reconcile',h`<div class="jp-list">${s.applications.filter(function(a){return a.outcome==='Pending';}).map(function(a){return h`<div class="jp-list-row"><span>${a.id} · ${lead(ctx,a.lead).name}</span>${link('Review application','applications',a.lead)}</div>`;})}${!s.applications.some(function(a){return a.outcome==='Pending';})?empty('No pending application outcomes.'):''}</div>`)}${panel('Nurture outcomes',h`<div class="jp-metrics-strip">${['Sent','Scheduled','Held','Stopped'].map(function(status){return h`<div><strong>${s.leads.reduce(function(n,l){return n+l.messages.filter(function(m){return m.status===status;}).length;},0)}</strong><span>${status}</span></div>`;})}</div>`)}`;};
  pages.activity=function(ctx){var s=state(ctx);return h`${head('Activity & decisions','Trace agent work, human decisions, contact and outcomes against each lead.')}${panel('Workspace activity',timeline(s.events.concat(s.leads.flatMap(function(l){return l.history.filter(function(e){return !s.events.includes(e);});}))))}`;};
  pages.settings=function(ctx){var s=state(ctx),r=s.rules,account=currentAccount(s);return h`${head('Settings')}${panel('Contact rules',form('settings',h`${select('Time zone','timezone',['Asia/Tokyo'],'Asia/Tokyo')}${field('Quiet hours start','quietStart',r.quietStart,'time',true)}${field('Quiet hours end','quietEnd',r.quietEnd,'time',true)}${field('Maximum messages per journey','limit',r.limit,'number',true)}${field('Priority threshold (supplied score)','threshold',r.threshold,'number',true)}${field('Advisor response SLA · hours','sla',r.sla,'number',true)}${field('Simulated contact clock · JST','now',r.now,'time',true)}${select('Simulated delivery result','delivery',[['success','Successful delivery'],['failure','Delivery failure']],r.delivery||'success')}<p class="jp-muted jp-span">Changes affect the next action and recheck queued contact. Priority routing uses the supplied 0–1 score. These sample limits and the advisor deadline are not confirmed requirements. Changes affect future actions; historical decisions remain recorded.</p>`,'Apply controls'))}${panel('Account',h`<div data-tour="jp-account"><p>${account?account.name+' · '+account.role:'Guided preview · read-only'}</p><p>${account?account.email:''}</p><div class="jp-row">${btn('Sign out','signout')}${btn('Export workspace','export-workspace')}${btn('Reset sample workspace','reset')}</div></div>`)}`;};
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
  function shell(ctx,screen,body){
    var s=state(ctx),account=currentAccount(s);
    function navItem(item){
      var current=screen===item[0] || screen==='lead' && item[0]==='leads';
      return h`<button type="button" data-action="jp-go" data-screen="${item[0]}" title="${item[1]}" aria-label="${item[1]}"${current?A.util.raw(' aria-current="page"'):''}>
        ${icon(item[2])}<span>${item[1]}</span>${item[0]==='reviews'?h`<small>${active(s).filter(function(l){return /review/.test(l.stage);}).length}</small>`:''}</button>`;
    }
    return h`<div class="jp-app" data-theme="${s.ui.theme}" data-rail="${navCollapsed}">
      <header class="jp-topbar">
        <button type="button" class="jp-icon-button jp-nav-open" data-action="jp-action" data-command="nav-open" aria-label="Open navigation" aria-expanded="false" aria-controls="jp-navigation">${icon('menu',20)}</button>
        <button type="button" class="jp-lockup" data-action="jp-go" data-screen="dashboard" aria-label="Lead Management dashboard"><img src="assets/images/metlife-logo.svg" alt=""><strong>MetLife</strong><span>Lead Management</span></button>
        ${account?h`<form class="jp-header-search" data-form="jp-form" data-kind="find-leads" role="search">${icon('search',16)}<input type="search" name="query" aria-label="Search leads" placeholder="Search leads" value="${screen==='leads'?s.ui.q||'':''}"></form>`:''}
        <div class="jp-header-actions"><button class="jp-icon-button" data-action="jp-go" data-screen="reviews" aria-label="Open pending reviews">${icon('bell',18)}</button>
          <button class="jp-icon-button" data-action="jp-action" data-command="theme" aria-label="Toggle theme">${icon(s.ui.theme==='dark'?'sun':'moon',18)}</button>
          ${account?h`<span class="jp-avatar" title="${account.name+' · '+account.role}">${account.name.split(/\s+/).slice(0,2).map(function(word){return word[0];}).join('')}</span>${btn('Sign out','signout',{ghost:true})}`:link('Sign in','login')}</div>
      </header>
      <aside id="jp-navigation" class="jp-sidebar" aria-label="Workspace navigation"><button type="button" class="jp-icon-button jp-nav-close" data-action="jp-action" data-command="nav-close" aria-label="Close navigation">${icon('x',18)}</button>
        <nav aria-label="Lead Management application">${nav.map(function(item,i){return h`${i===0||i===4||i===8?h`<span class="jp-nav-group">${i===0?'Workspace':i===4?'Operations':'Manage'}</span>`:''}${navItem(item)}`;})}</nav>
        <div class="jp-sidebar-bottom">${navItem(['revival','Follow-up & revival','refresh-cw'])}${navItem(['activity','Activity','history'])}</div>
      </aside>
      <button type="button" class="jp-nav-rail" data-action="jp-action" data-command="nav-rail" aria-expanded="${!navCollapsed}" aria-label="${navCollapsed?'Expand navigation':'Collapse navigation'}" aria-controls="jp-navigation">${icon('chevron-left',16)}</button>
      <button type="button" tabindex="-1" class="jp-nav-scrim" data-action="jp-action" data-command="nav-close" aria-label="Close navigation"></button>
      <div class="jp-main"><main id="main" class="jp-content"${s.s1Replay?h` data-s1-step="${s.s1Replay.id}" data-s1-stage="${ctx.params.tourId}"`:''} data-tour="jp-workspace-content">${s.s1Replay?'':s.customerTour?h`<p class="jp-muted">Practise with this customer. Your entries stay in the tour.</p>`:!account?h`<p class="jp-muted">Read-only demo preview. Sign in to work on sample records.</p>`:!may(s,'operate')&&!may(s,'review')?h`<p class="jp-muted">Read-only access · ${account.role}</p>`:''}${body}</main></div></div>`;
  }

  function availableScreens(ctx){var list=screens.concat([['lead','Lead details','users'],['scope','Project scope','grid']]);return A.tour.audience(ctx)==='full'?screens:list.filter(function(s){return A.tour.allows('prototype',{jpScreen:s[0]},ctx);});}
  function render(ctx){
    if (ctx.params.surface === 'lead-gen') {
      fieldSerial = 0;
      document.title = 'Lead Gen form · Lead Management';
      return h`<div class="jp-product"><div class="jp-content jp-lead-gen">
        ${ctx.params.submitted === '1' ? head('Enquiry submitted', 'Thank you for sending your enquiry.') : pages.capture(ctx)}
      </div></div>`;
    }
    var screens=availableScreens(ctx);fieldSerial=0;var s=state(ctx),screen=currentScreen(ctx),info=screens.find(function(n){return n[0]===screen;});if(!s.visited.includes(screen)){s.visited.push(screen);save(ctx);}document.title=(info?info[1]:'Lead details')+' · Lead Management';return h`<div class="jp-product">${screen==='login'||screen==='signup'?pages[screen](ctx):shell(ctx,screen,(pages[screen]||pages.dashboard)(ctx))}</div>`;}
  function search(ctx,el){var s=state(ctx);if(!mayView(ctx,s))return;s.ui.q=el.value;s.ui.pages.leads=0;var list=active(s).filter(function(l){return (s.ui.filter==='All'||s.ui.filter===l.stage)&&matchesLead(l,el.value);}),host=document.querySelector('[data-jp-lead-results]');if(host)host.innerHTML=String(leadResults(ctx,list));save(ctx);}
  function action(ctx,el){
    var s=state(ctx),command=el.dataset.command,simulation=ctx[walkthroughRun];
    if(!simulation&&!mayUseAction(ctx,s,command))return fail('This action requires an authorised demo account.');
    var l=lead(ctx,s.leads.some(function(row){return row.id===el.dataset.id;})?el.dataset.id:null);
    if(command==='demo-mode'){openDemoEvents(l);return;}
    if(command==='simulate-event'){var name=el.dataset.event;if(name==='unsubscribe'){if(!simulation)A.ui.modal.close();action(ctx,{dataset:{command:'withdraw',id:l.id}});return;}if(!l.messages.some(function(m){return m.status==='Sent';}))return fail('Send a reviewed sample email before simulating an engagement or delivery event.');if(name==='bounce'){l.suppressed=true;l.stage='Delivery hold';stopMessages(l);}else{var item={type:name,at:workflowTime(ctx)};if(simulation)l.events.unshift(item);else l.events.push(item);if(name==='consultation_booked')l.stage=l.score==null?'Awaiting score':'Handoff review';}event(ctx,l,'A3',name.replace(/_/g,' ')+' simulated.');if(!simulation)A.ui.modal.close();success(ctx);return;}
    if(command==='lead-history'){A.ui.modal.open({title:'Activity · '+l.name,body:h`<div class="jp-agent-detail">${timeline(l.history)}</div>`,secondary:'Close'});return;}
    if(command==='email-detail'){var message=l.messages.find(function(m){return m.id===el.dataset.message;});if(!message)return;message=messageView(l,message);A.ui.modal.open({title:message.subject,description:l.name+' · '+message.status,size:'lg',body:h`<article class="jp-email-preview">${tag(message.status,tone(message.status))}<h3>${message.subject}</h3><p>${message.text}</p><small>${message.disclosure}</small><details><summary>Plain text</summary><pre>${message.text}</pre></details></article>`,secondary:'Close'});return;}
    if(command==='password'){var input=document.querySelector('[name=password]');input.type=input.type==='password'?'text':'password';el.textContent=input.type==='password'?'Show password':'Hide password';return;}
    if(command==='filter'){s.ui.filter=el.value;s.ui.pages.leads=0;save(ctx);ctx.rerender();return;}
    if(command==='page'){s.ui.pages[el.dataset.key]=Number(el.dataset.page);ctx.rerender();return;}
    if(command==='select-lead'){s.ui.lead=el.value;go(ctx,currentScreen(ctx),el.value);return;}
    if(command==='nav-open'||command==='nav-close'){setNavigation(command==='nav-open',true);return;}
    if(command==='nav-rail'){
      navCollapsed=!navCollapsed;el.closest('.jp-app').dataset.rail=String(navCollapsed);
      el.setAttribute('aria-expanded',String(!navCollapsed));el.setAttribute('aria-label',navCollapsed?'Expand navigation':'Collapse navigation');
      try{localStorage.setItem('metlife.lead-management.nav-collapsed',String(Number(navCollapsed)));}catch(e){}
      return;
    }
    if(command==='theme'){s.ui.theme=s.ui.theme==='dark'?'light':'dark';success(ctx);return;}
    if(command==='signout'){setSession(s,null);save(ctx);go(ctx,'login');return;}
    if(command==='reset'){A.ui.confirm({title:'Reset sample workspace?',body:'This restores the bundled dataset and clears your local lead, review, application and customer-journey changes.',confirmLabel:'Reset samples',onConfirm:function(){if(!may(state(ctx),'settings'))return;cache[key(ctx)]=seed();setSession(state(ctx),currentAccount(s));save(ctx);ctx.rerender();}});return;}
    if(command==='run'||command==='run-all'){(command==='run'?[l]:active(s)).forEach(function(item){run(ctx,item);});success(ctx,'Agents reached the next review or permitted action.');return;}
    if(command==='withdraw'){l.consent=false;l.purposes=[];l.consentAt=workflowTime(ctx);stopMessages(l);l.stage='Consent hold';event(ctx,l,'C1','Email permission withdrawn. Pending approved and scheduled contact stopped.');success(ctx);return;}
    if(command==='send'){var reason=blocked(s,l),m=l.messages[l.messages.length-1];if(reason){stopMessages(l);l.stage='Consent hold';event(ctx,l,'A6',reason);success(ctx,'Contact stopped: '+reason);return;}if(l.score==null){l.stage='Awaiting score';success(ctx,'Contact is held until a supplied score is available.');return;}if(!m||!m.approved||!['Approved','Scheduled','Held','Failed'].includes(m.status))return fail('A currently approved, unsent message is required.');if(quiet(s.rules)){m.status='Held';l.stage='Held';m.scheduledFor='Next permitted '+s.rules.quietEnd+' JST';event(ctx,l,'A11','Quiet hours: contact remains held.');success(ctx,'Held until '+s.rules.quietEnd+' JST.');return;}if(s.rules.delivery==='failure'){m.status='Failed';l.stage='Delivery failed';event(ctx,l,'A6','Simulated delivery failed. No successful send counted; retry still requires current permission and timing.');success(ctx,'Sample delivery failed; adjust the simulated result and retry.');return;}m.status='Sent';m.sentAt=workflowTime(ctx);if(simulation)m.scheduledFor=null;l.sent++;l.stage=routePriority(s,l);event(ctx,l,'A6','Sample email sent after current permission, timing and contact-limit checks.');success(ctx);return;}
    if(command==='cadence'){var denied=blocked(s,l),previous=l.messages[l.messages.length-1];if(denied)return fail(denied);if(!previous||previous.status!=='Sent'||l.advisor)return fail('A sent contact and an unassigned lead are required.');l.messages.push({id:A.util.uid('M'),status:'Draft',approved:false,subject:'Follow-up on your enquiry '+(l.sent+1),text:followUpText(l),disclosure:previous.disclosure,emailNumber:l.sent+1});l.stage='Content review';event(ctx,l,'A11 → A4 / A5','Simulated cadence elapsed. Follow-up '+(l.sent+1)+' drafted; G1 review is required again.');success(ctx);return;}
    if(command==='engagement'){l.events.push({type:'click',at:new Date().toISOString()});event(ctx,l,'A3','Sample click recorded.');success(ctx);return;}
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
    if(command==='first-contact'){if(!l.advisor)return fail('Assign an eligible advisor first.');l.firstContact=workflowTime(ctx);event(ctx,l,'Advisor','First contact recorded. Handoff accepted; no policy sale recorded.');success(ctx);return;}
    if(command==='escalate'){l.escalatedTo='Japan advisor team lead';event(ctx,l,'LM1','Overdue response escalated to '+l.escalatedTo+'.');success(ctx);return;}
    if(command==='application-create'){if(!l.advisor||!l.firstContact)return fail('Record advisor acceptance and first contact first.');if(s.applications.some(function(a){return a.lead===l.id&&a.outcome==='Pending';}))return fail('This lead already has an open application.');s.applications.push({id:'APP-'+(1001+s.applications.length),lead:l.id,outcome:'Pending',identity:'Pending',underwriting:'Pending',at:new Date().toISOString(),note:'Awaiting identity checks and underwriting.',reference:''});l.stage='Application';event(ctx,l,'LM2','Application opened separately from advisor handoff. Policy sale remains unconfirmed.');success(ctx);return;}

    if(command==='gate-detail'){var g=gates.find(function(g){return g.id===el.dataset.id;});A.ui.modal.open({title:g.id+' · '+g.title,body:h`<article class="jp-agent-detail"><h3>Agent before the gate</h3><p>${g.agent}</p><h3>When the graph pauses</h3><p>${g.when}</p><h3>Human decision</h3><p>${g.choices}</p><h3>Approved route</h3><p>${g.yes}</p><h3>Changes / hold route</h3><p>${g.no}</p>${link('Open human reviews','reviews',l.id,true)}</article>`,secondary:'Close'});return;}
    if(command==='agent-detail'){var a=agents.find(function(a){return a[0]===el.dataset.id;});A.ui.modal.open({title:a[0]+' · '+a[1],body:h`<article class="jp-agent-detail"><h3>Responsibility</h3><p>${a[2]}</p><h3>Inputs</h3><p>${l.id} · ${l.name}. Enquiry: ${l.needs} Source: ${l.source}; introducing agent: ${l.referral}. Current permission: ${l.consent?'granted':'not granted'}. Engagement score: ${l.score==null?'missing':l.score}.</p><h3>Output / current handoff</h3><p>${nextAction(l)}</p><h3>Execution boundary</h3><p>The proposed LangGraph flow and MetIQ calls are simulated locally here. The sample lead state, human decisions, supplied score, contact rules and outcomes are interactive; no model or external service is called.</p></article>`,secondary:'Close'});return;}
    if(command==='export-workspace'){var payload=Object.assign({exportedAt:new Date().toISOString()},s),url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'})),download=document.createElement('a');download.href=url;download.download='lead-management-workspace.json';download.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);return;}
    if(command==='export'){var rows=[['Lead ID','Name','Source','Introducing agent','Status','Advisor','Application','Outcome']].concat((s.leads.some(function(l){return l.id===el.dataset.id;})?[lead(ctx,el.dataset.id)]:active(s)).map(function(l){var app=s.applications.find(function(a){return a.lead===l.id;});return [l.id,l.name,l.source,l.referral,l.stage,l.advisor||'',app&&app.id||'',app&&app.outcome||'Not recorded'];})),csv=rows.map(function(row){return row.map(function(v){v=String(v);if(/^[=+@-]/.test(v))v="'"+v;return '"'+v.replace(/"/g,'""')+'"';}).join(',');}).join('\r\n'),url=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='lead-management-report.csv';a.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);return;}
  }
  function submit(ctx,formEl,d){var s=state(ctx),kind=formEl.dataset.kind;function error(text){var node=formEl.querySelector('.jp-form-error');if(node)node.textContent=text;return false;}
    if(kind==='find-leads'&&currentAccount(s)){s.ui.q=String(d.query||'').trim();s.ui.filter='All';s.ui.pages.leads=0;go(ctx,'leads');return;}
    if(s.s1Replay)return error('This S1 walkthrough is read-only.');
    var permission=formPermission(kind, ctx);
    var intake = ctx.params.surface === 'lead-gen';
    if (intake && kind !== 'capture') return error('Use the enquiry form to submit your details.');
    if(permission&&!may(s,permission))return error(permission==='review'?'Only the assigned reviewer can record this decision.':'This action requires an authorised demo account.');
    if(d.lead&&!s.leads.some(function(row){return row.id===d.lead;}))return error('Select an existing lead.');
    if(Array.from(formEl.querySelectorAll('input[required]:not([type=checkbox]):not([type=password]),textarea[required]')).some(function(input){return !input.disabled&&!input.value.trim();}))return error('Complete the required fields before continuing.');if(!formEl.checkValidity()){formEl.reportValidity();return error('Complete the required fields before continuing.');}
    if(kind==='login'){var account=accountFor(s,d.email.trim().toLowerCase());formEl.elements.password.value='';if(!account||d.password!=='Demo123!')return error('Use a demo account and the password shown below.');setSession(s,account);save(ctx);go(ctx,'dashboard');return;}
    if(kind==='signup'){if(d.password!=='Demo123!')return error('For this sample account use Demo123! as the password.');var email=d.email.trim().toLowerCase();if(sampleAccount(email))return error('This demo account already exists. Sign in with its demo credentials.');s.account={name:d.name.trim(),email:email};setSession(s,accountFor(s,email));formEl.elements.password.value='';save(ctx);go(ctx,'dashboard');return;}
    return applyForm(ctx,kind,d,error);
  }
  function demoBatchControls(workspace) {
    var permitted=may(workspace,'operate');
    if (!permitted && !(A.ctx().params.tourId==='JP-SIMULATE' && A.tour.isGuidedStep(A.ctx()))) return '';
    return h`<form class="jp-row jp-wrap" data-form="jp-form" data-kind="demo-batch" data-tour="lead-simulation">
      <label class="jp-field">Demo leads<select name="count"${permitted?'':A.util.raw(' disabled')}>${Array.from({length:10}, function(_, index) {
        return h`<option value="${index+1}">${index+1}</option>`;
      })}</select></label>
      ${btn('Create & simulate', null, {submit:true,disabled:!permitted})}
      <span class="jp-form-error" role="alert"></span>
    </form>`;
  }

  var demoIntakes = [
    {name:'Maya Sato', age:28, score:.45, needs:'Compare affordable life cover after starting work.'},
    {name:'Ren Ito', age:34, ans4:'Yes', score:.68, needs:'Review protection after the birth of a child.'},
    {name:'Emi Mori', age:55, consent:false, needs:'Explore protection ahead of retirement.'},
    {name:'Haru Kato', age:40, ans3:'A', score:.85, needs:'Discuss a quote before choosing a policy.'},
    {name:'Yui Abe', age:38, type:'face_to_face', score:.64, needs:'Meet an advisor to compare life insurance options.'},
    {name:'Riku Ono', age:42, type:'web_to_call', needs:'Requested a phone consultation about family cover.'}
  ];

  function createDemoBatch(ctx, rawCount, error) {
    var count=Number(rawCount);
    if (!Number.isInteger(count) || count<1 || count>10) return error('Choose between 1 and 10 leads.');
    var workspace=state(ctx);
    var offset=workspace.leads.filter(function(lead){return lead.demoBatchId;}).length;
    var batch=A.util.uid('BATCH');
    for (var index=0; index<count; index++) {
      var number=offset+index+1;
      var preset=demoIntakes[(number-1)%demoIntakes.length];
      var callback=preset.type==='web_to_call';
      var data=Object.assign({type:'quote', ans3:'C', ans4:'No', consent:!callback},preset,{
        email:callback?'':'lead-'+batch.toLowerCase()+'-'+index+'@example.test',
        phone:'090-0000-'+String(number%10000).padStart(4,'0'),
        location:number%2?'Tokyo':'Osaka', product:'Life', referral:'DEMO-JP',
        source:preset.type?'Consultation form':'Quote form', consultationConsent:callback
      });
      var lead=captureLead(ctx,data,error);
      lead.demoBatchId=batch;
      lead.consentSource=lead.consent?'Simulated enquiry permission':'No marketing permission recorded';
      if (preset.score!=null) {
        lead.score=preset.score;
        lead.scoreSource='Simulated upstream score';
        lead.scoreDate=workflowTime(ctx);
        lead.personaConfidence = preset.type ? 0.55 : 0.80;
        event(ctx,lead,'A8','Simulated score feed supplied '+preset.score+'.');
      }
      event(ctx,lead,'A0','Created for simulation in batch '+batch+'.');
      run(ctx,lead);
    }
    workspace.ui.q='';
    workspace.ui.filter='All';
    workspace.ui.pages.leads=0;
    success(ctx,count===1?'Created and simulated 1 demo lead.':'Created and simulated '+count+' demo leads.');
  }

  function captureLead(ctx,d,error){
    var s=state(ctx);
    var age=Number(d.age);if(d.type==='quote'&&(!Number.isInteger(age)||age<18||age>100))return error('Enter an age between 18 and 100.');var scenario=d.type==='face_to_face'?'S6':d.type!=='quote'?'S7':['A','B'].includes(d.ans3)?'S5':d.ans4==='Yes'?'S2':age<35?'S1':'S3',same=d.email&&active(s).find(function(l){return l.email.toLowerCase()===d.email.trim().toLowerCase();});var l={id:ctx[walkthroughRun]?.leadId||A.util.uid('LEAD'),name:d.name.trim(),latin:d.name.trim(),email:d.email.trim(),phone:d.phone.trim(),location:d.location,language:'English',product:d.product,source:d.source,referral:d.referral.trim(),owner:'Japan Digital Sales',relationship:same?'Unresolved':'New prospect',identity:!same,consultationConsent:!!d.consultationConsent,consent:!!d.consent,purposes:d.consent?['marketing']:[],consentAt:workflowTime(ctx),consentSource:'Enquiry form v2',scenario:scenario,personaConfidence:.55,score:null,scoreSource:'Not supplied',scoreDate:'Not supplied',stage:same?'Identity review':!d.email&&['web_to_call','seminar'].includes(d.type)&&d.consultationConsent?'Persona review':d.consent?'Awaiting score':'Consent hold',needs:d.needs.trim(),enquiryType:d.type,survey:{ans3:d.ans3,ans4:d.ans4,age:age},sent:0,messages:[],history:[],events:[],advisor:null};s.leads.unshift(l);event(ctx,l,'A0','Captured '+d.type+' enquiry; source '+d.source+' and introducing agent '+l.referral+' retained. '+(same?'Possible duplicate held for review.':l.stage==='Consent hold'?'Contact paused until permission is evidenced.':'Awaiting approved supplied score.'));
    return l;
  }
  function applyForm(ctx,kind,d,error){var s=state(ctx),l=d.lead?s.leads.find(function(row){return row.id===d.lead;}):null;
    if(kind==='demo-batch') return createDemoBatch(ctx,d.count,error);
    if(kind==='capture'){l=captureLead(ctx,d,error);if(!l)return false;
      if (ctx.params.surface === 'lead-gen') ctx.nav.setView('app', {submitted:'1'});
      else go(ctx,'lead',l.id);
      return;
    }
    if(kind==='identity'){if(!l||l.identity||l.stage==='Merged')return error('This identity decision is no longer pending.');if(d.decision==='merge'){var target=s.leads.find(function(other){return other.id===d.match&&other.id!==l.id&&other.stage!=='Merged';});if(!target)return error('The matching person is no longer available.');target.history=target.history.concat(l.history);target.sourceLineage=(target.sourceLineage||[target.provenance]).concat(l.sourceLineage||[l.provenance]).filter(Boolean);target.events=target.events.concat(l.events);target.sources=Array.from(new Set([target.source,l.source].concat(target.sources||[])));target.referrals=Array.from(new Set([target.referral,l.referral].concat(target.referrals||[])));l.stage='Merged';l.mergedInto=target.id;l.identity=true;target.relationship=d.relationship;event(ctx,target,'A1','Human confirmed duplicate '+l.id+'. Combined history; retained sources '+target.sources.join(', ')+' and introducing agents '+target.referrals.join(', ')+'. Reason: '+d.reason);stopMessages(l);}else{l.identity=true;l.relationship=d.relationship;l.stage=l.consent?(l.score==null?'Awaiting score':'New'):'Consent hold';event(ctx,l,'A1','Confirmed separate person. '+d.reason);}success(ctx);return;}
    if(kind==='consent'){var permitted=d.permission==='granted',purposes=permitted?[d.marketing?'marketing':null,d.servicing?'servicing':null].filter(Boolean):[];if(permitted&&!purposes.length)return error('Choose the purpose supported by this permission evidence.');l.consent=permitted;l.purposes=purposes;l.consentAt=workflowTime(ctx);l.consentSource=d.evidence.trim();if(!l.consent){stopMessages(l);l.stage='Consent hold';}else if(l.stage==='Consent hold')l.stage=l.score==null?'Awaiting score':'New';event(ctx,l,'C1','Preference recorded: '+(l.consent?l.purposes.join(', '):'not granted')+'. Evidence: '+l.consentSource);success(ctx);return;}
    if(kind==='campaign'){s.campaigns.unshift({id:'CMP-'+(s.campaigns.length+1),name:d.name.trim(),objective:d.objective.trim(),product:d.product,audience:d.audience,response:d.response.trim(),disclosure:d.disclosure.trim(),status:'Draft'});event(ctx,null,'Campaign owner','Campaign brief created: '+d.name);success(ctx,'Draft saved to Saved campaigns.');var record=document.querySelector('.jp-campaign-record');if(record){record.open=true;record.querySelector('summary').focus();}return;}
    if(kind==='campaign-approve'){var c=s.campaigns.find(function(c){return c.id===d.campaign;});if(!c||c.status!=='Review')return error('This campaign decision is no longer pending.');if(d.facts){c.status='Approved';c.reviewNote=d.note;event(ctx,null,'G3','Approved campaign '+c.id+'. '+d.note);success(ctx);}return;}
    if(kind==='review'){if(!l||!['G1','G2','G3'].includes(pendingGate(l)))return error('This decision is no longer pending.');var stage=l.stage,m=l.messages[l.messages.length-1];if(d.decision==='changes'||d.decision==='reject'){if(m){m.approved=false;m.status='Draft';m.text=d.message||m.text;}l.reviewNote=d.note;event(ctx,l,stage==='Content review'?'G1':'G2',(d.decision==='reject'?'Rejected; redraft required: ':'Changes requested: ')+d.note);success(ctx);return;}if(d.decision==='hold'){l.stage='Paused';l.reason=d.note;event(ctx,l,'Human reviewer','Held: '+d.note);success(ctx);return;}if(stage==='Revival review'){l.revivalApproved=true;l.stage='New';event(ctx,l,'G3','Revival campaign approved. '+d.note);run(ctx,l);}else if(stage==='Persona review'){l.scenario=d.scenario;l.personaReviewed=true;l.stage='New';event(ctx,l,'G2','Scenario '+d.scenario+' approved. '+d.note);run(ctx,l);}else if(stage==='Content review'&&m){if(!d.facts)return error('Confirm product facts and disclosure before approval.');m.text=d.message;m.approved=true;m.status='Approved';l.personaReviewed=true;event(ctx,l,'G1','English content approved. '+d.note);run(ctx,l);}success(ctx);return;}
    if(kind==='allocate'){if(!l||pendingGate(l)!=='G4'||l.advisor)return error('This handoff decision is no longer pending.');if(d.decision==='reject'||d.decision==='hold'){l.stage=d.decision==='reject'?'Dormant':'Allocation hold';l.reason=d.note;event(ctx,l,'G4','Handoff '+d.decision+'. '+d.note+'. No application or sale recorded.');success(ctx);return;}var reason=permissionHold(l,l.scenario==='S7'&&!l.email?'consultation':'marketing');if(reason)return error(reason);if(l.score==null&&!(l.scenario==='S7'&&!l.email))return error('A supplied score is required before handoff.');var advisor=advisorFor(s,l).find(function(p){return p.id===d.advisor;});if(!advisor){l.stage='Allocation hold';event(ctx,l,'LM1','No eligible advisor. Held and escalated to Japan advisor team lead. '+d.note);success(ctx);return;}l.advisor=advisor.id;l.deadline=new Date(Date.parse(workflowTime(ctx))+s.rules.sla*3600000).toISOString();l.stage='Advisor assigned';l.advisorNote=d.note;event(ctx,l,'G4 / LM1','Handoff accepted by '+advisor.name+'. Sharing owner '+l.owner+' retained. Response due '+l.deadline+'. '+d.note);success(ctx,'Advisor assigned. No policy sale has been recorded.');return;}
    if(kind==='application'){var application=s.applications.find(function(a){return a.id===d.application;});if(!application||application.outcome!=='Pending')return error('This application outcome has already been recorded.');l=lead(ctx,application.lead);if(d.outcome==='Sale'&&(d.identity!=='Complete'||d.underwriting!=='Approved'||!d.reference.trim()))return error('A sale requires completed identity checks, approved underwriting and a test policy reference.');if(d.outcome!=='Pending'&&!d.reference.trim())return error('Record an outcome reference.');Object.assign(application,{identity:d.identity,underwriting:d.underwriting,outcome:d.outcome,reference:d.reference.trim(),note:d.note.trim(),updatedAt:new Date().toISOString()});if(d.outcome==='Sale'){l.stage='Customer';l.relationship='Existing customer';}else if(d.outcome!=='Pending'){l.stage=d.outcome;l.reason=d.note;}event(ctx,l,'LM2','Application '+application.id+': '+d.outcome+'. '+d.note+' Reference: '+(application.reference||'Pending'));success(ctx);return;}
    if(kind==='revival'){l.reason=d.reason;l.followUpDate=d.date||null;if(d.next==='nurture'){var hold=blocked(s,l);if(hold)return error(hold);l.scenario='S4';l.revivalApproved=false;l.personaReviewed=false;l.stage='Revival review';}else{l.stage=d.next==='close'?'Closed':'Paused';stopMessages(l);}event(ctx,l,'A10','Next action '+d.next+'. Reason and restart conditions: '+d.reason+(d.date?' Follow-up date '+d.date:''));success(ctx);return;}
    if(kind==='customer'){
      if(!l || !(l.relationship==='Existing customer'||l.stage==='Customer') || !customerIntents.includes(d.journey) || !d.note.trim())return error('Choose a customer need and describe what to discuss.');
      var purpose=customerPurpose(d.journey), hold=permissionHold(l,purpose);
      if(hold)return error(hold+' Review contact preferences first.');
      s.journeys.push({id:A.util.uid('CJ'),lead:l.id,kind:d.journey,purpose:purpose,needAtReview:l.needs,note:d.note.trim(),outcome:'In progress',at:workflowTime(ctx),owner:l.owner});
      event(ctx,l,'LM3',d.journey+' brief prepared. '+d.note.trim());success(ctx,'Advisor brief ready.');if(s.customerTour)A.tour.next();return;
    }
    if(kind==='customer-handoff'||kind==='customer-outcome'){
      var j=s.journeys.find(function(row){return row.id===d.caseId && l && row.lead===l.id;});
      if(!j||j.outcome!=='In progress')return error('This customer journey is already closed or unavailable.');
      if(kind==='customer-handoff'){
        if(j.advisor)return error('An advisor already has this brief.');
        var contactHold=permissionHold(l,j.purpose), recipient=advisorFor(s,l).find(function(p){return p.id===d.advisor;});
        if(contactHold)return error(contactHold);
        if(!recipient)return error('Select an available advisor who matches this customer.');
        j.advisor=recipient.id;j.handoffAt=workflowTime(ctx);
        event(ctx,l,'LM3',j.kind+' brief handed to '+recipient.name+'.');success(ctx,'Brief sent to the advisor workspace.');if(s.customerTour)A.tour.next();return;
      }
      if(!j.advisor||!d.note.trim())return error('Enter the outcome for this handoff.');
      j.outcome='Complete';j.result=d.note.trim();j.completedAt=workflowTime(ctx);
      event(ctx,l,'LM3',j.kind+' completed. '+j.result);success(ctx,'Customer outcome recorded.');return;
    }
    if(kind==='settings'){var limit=Number(d.limit),threshold=Number(d.threshold),sla=Number(d.sla);if(!Number.isInteger(limit)||limit<1||limit>10||!Number.isFinite(threshold)||threshold<0||threshold>1||!Number.isFinite(sla)||sla<1||sla>168||d.quietStart===d.quietEnd)return error('Use 1–10 follow-ups, a 0–1 threshold, a 1–168 hour SLA, and different quiet-hour start/end times.');s.rules={region:s.rules.region,timezone:'Asia/Tokyo',quietStart:d.quietStart,quietEnd:d.quietEnd,limit:limit,threshold:threshold,sla:sla,delivery:d.delivery==='failure'?'failure':'success',now:d.now};active(s).forEach(function(l){if(blocked(s,l)){stopMessages(l);}else l.messages.forEach(function(m){if(['Scheduled','Held'].includes(m.status)){m.status=quiet(s.rules)?'Held':'Scheduled';m.scheduledFor=quiet(s.rules)?'Next permitted '+s.rules.quietEnd+' JST':'Today '+s.rules.now+' JST';}});});event(ctx,null,'Regional controls','Japan controls updated. Queued contact rechecked; supplied scores and historical decisions unchanged.');success(ctx);}
  }
  function simulateS1(workspace, effect) {
    var ctx = {params:{id:effect.leadId}};
    ctx[walkthroughRun] = { workspace:workspace, at:effect.at, actor:effect.actor, leadId:effect.leadId };
    if (effect.form) {
      applyForm(ctx,effect.form,effect.values,function (message) { throw new Error('S1 simulation: '+message); });
    } else {
      action(ctx,{dataset:{command:effect.command,id:effect.leadId,event:effect.event}});
    }
  }
  A.japanPrototype={render:render,go:go,action:action,search:search,submit:submit,screens:screens,state:state,mount:mount,validateS1:validateS1};
  document.addEventListener('change',function(ev){
    if(!ev.target.matches('.jp-intake-sheet [name=type]'))return;
    var sheet=ev.target.closest('.jp-intake-sheet'), type=ev.target.value, quote=type==='quote';
    var email=sheet.querySelector('[name=email]');
    email.required=quote||type==='face_to_face';
    email.labels[0].textContent=email.required?'Email address *':'Email address (optional)';

    sheet.querySelectorAll('.jp-consultation-only').forEach(function(row){
      row.hidden=quote;row.querySelector('input').disabled=quote;
    });
    sheet.querySelectorAll('.jp-quote-only').forEach(function(row){
      row.hidden=!quote;
      row.querySelectorAll('input,select').forEach(function(input){input.disabled=!quote;});
    });
  });
  document.addEventListener('input',function(ev){if(ev.target.matches('[data-action="jp-search"]'))search(A.ctx(),ev.target);});
})();
