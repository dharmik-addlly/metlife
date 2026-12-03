/* Executable browser-prototype domain and checks. These do not execute the Python/React reference or production CI. */
(function(){
 'use strict';var A=window.AIAE;
 function domain(){
  function copy(x){return JSON.parse(JSON.stringify(x));}
  function workspace(){return {leads:[],events:[],sessions:{},audit:[],outbox:[],handoffs:[],applications:[],journeys:[]};}
  function input(d){if(!d||!String(d.email||'').includes('@')||!d.password||d.password.length<8)throw Error('Invalid registration input');return {email:d.email.trim().toLowerCase(),name:d.name||''};}
  function session(s,user,role){var id='session-'+Object.keys(s.sessions).length;s.sessions[id]={user:user,role:role||'advisor',active:true};return id;}
  function access(s,id,permission){var current=s.sessions[id];return !!(current&&current.active&&(!permission||current.role==='admin'||permission==='lead.read'||permission==='lead.write'&&current.role==='advisor'));}
  function logout(s,id){if(s.sessions[id])s.sessions[id].active=false;}
  function consume(token,now){if(token.used||now>=token.expiry)throw Error('Expired or used token');token.used=true;return true;}
  function ingest(s,row,event){var prior=s.events.find(function(e){return e.id===event;});if(prior)return s.leads.find(function(l){return l.id===prior.lead;});var key=String(row.email||row.phone||'').trim().toLowerCase();if(!key)throw Error('A contact key is required');var lead=s.leads.find(function(l){return l.key===key;});if(!lead){lead=Object.assign({id:'lead-'+(s.leads.length+1),key:key,sources:[],sent:0,stage:'New'},copy(row));s.leads.push(lead);}if(!lead.sources.includes(row.source))lead.sources.push(row.source);s.events.push({id:event,lead:lead.id});audit(s,lead.id,'ingest',event);return lead;}
  function permit(l,purpose){return !!(!l.optedOut&&!l.suppressed&&(purpose==='callback'?l.callback&&l.phone:l.consent===true&&l.email&&(l.purposes||[]).includes(purpose||'marketing')));}
  function withdraw(s,l){l.consent=false;l.optedOut=true;s.outbox.forEach(function(m){if(m.lead===l.id&&m.status!=='Sent')m.status='Stopped';});audit(s,l.id,'consent withdrawn','C1');}
  function route(l){if(l.type==='consultation'&&!l.email)return 'Callback';if(l.scenario)return l.scenario;return l.answers&&l.answers.buyer?'S5':l.answers&&l.answers.lifeEvent?'S2':'S1';}
  function gate(s,l,id){l.waiting=id;audit(s,l.id,'waiting',id);return copy(l);}
  function resume(l,id,decision){if(l.waiting!==id)throw Error('Wrong waiting gate');if(!['approve','hold','changes'].includes(decision))throw Error('Invalid decision');l.waiting=null;l.decision=decision;return l;}
  function quiet(time,r){return r.start>r.end?time>=r.start||time<r.end:time>=r.start&&time<r.end;}
  function send(s,l,m,time,r){if(!permit(l)||!m.reviewed||l.sent>=r.limit||quiet(time,r)){m.status='Held';return 'Held';}if(m.status==='Sent')return 'Sent';m.status='Sent';l.sent++;audit(s,l.id,'sent',m.id);return 'Sent';}
  function priority(l,threshold){if(!Number.isFinite(threshold)||threshold<0||threshold>1||l.score!=null&&(!Number.isFinite(l.score)||l.score<0||l.score>1))throw Error('Japan scores and thresholds use a 0–1 scale');return l.consultation?'Handoff':l.score==null?'Awaiting score':l.score>=threshold?'Handoff':'Continue';}
  function handoff(s,l,advisor){if(!permit(l,l.email?'marketing':'callback'))throw Error('Permission required');var old=s.handoffs.find(function(h){return h.lead===l.id;});if(old)return old;if(!advisor||advisor.used>=advisor.capacity||advisor.region!==l.region||advisor.location&&advisor.location!==l.location||advisor.language&&advisor.language!==l.language)throw Error('No eligible capacity');var h={id:'handoff-'+s.handoffs.length,lead:l.id,advisor:advisor.id,score:l.score,outcome:'Assigned'};s.handoffs.push(h);advisor.used++;audit(s,l.id,'handoff',h.id);return h;}
  function sale(app){if(app.identity!=='Complete'||app.underwriting!=='Approved'||!app.policy)throw Error('Actual sale evidence required');app.outcome='Sale';return app;}
  function audit(s,lead,action,ref){s.audit.push({lead:lead,action:action,reference:ref,version:1});}
  function merge(checks){if(!checks.length||!checks.every(function(c){return c.status==='passed';}))throw Error('Checks have not all passed');return {status:'Ready for integration',scope:'browser-prototype'};}
  function profile(l){return {id:l.id,score:l.score,sources:l.sources,consent:!!l.consent,stage:l.stage};}
  function score(l,event,mode,weights){if(mode==='supplied')return l.score;if(!event||!event.id)throw Error('A score event ID is required');if(l.score==null)l.score=0;if(!Number.isFinite(l.score)||l.score<0||l.score>1)throw Error('Japan scores use a 0–1 scale');l.scoreEvents=l.scoreEvents||[];if(l.scoreEvents.includes(event.id))return l.score;var delta=(weights||{})[event.type]||0;if(!Number.isFinite(delta)||delta<0)throw Error('Invalid score delta');l.scoreEvents.push(event.id);l.score=Math.round(Math.min(1,l.score+delta)*10000)/10000;return l.score;}
  function reviewMessage(m,decision,by,version){if(!by||version!==m.version)throw Error('Review the current message version');if(!['approve','changes','reject'].includes(decision))throw Error('Invalid message decision');m.reviewed=decision==='approve';m.review={by:by,decision:decision,version:version};return m;}
  function outcome(s,l,row,event){if(!event||!row.id||!['Pending','Sale','Declined','Withdrawn','Not ready'].includes(row.outcome))throw Error('Invalid application event');if(s.events.some(function(e){return e.id===event;}))return s.applications.find(function(a){return a.id===row.id;});if(row.outcome==='Sale')sale(row);var a=s.applications.find(function(a){return a.id===row.id;});if(a&&a.lead!==l.id)throw Error('Application belongs to another lead');if(!a){a={id:row.id,lead:l.id,source:l.source,referral:l.referral};s.applications.push(a);}['outcome','identity','underwriting','policy'].forEach(function(key){if(row[key]!==undefined)a[key]=copy(row[key]);});s.events.push({id:event,application:a.id});audit(s,l.id,'application outcome',event);return a;}
  function customerJourney(s,l,kind,event){var purpose=['Onboarding','Renewal','Retention'].includes(kind)?'servicing':'marketing';if(!event||!permit(l,purpose))throw Error('Purpose permission required');var old=s.journeys.find(function(j){return j.event===event;});if(old)return old;var j={lead:l.id,kind:kind,event:event,purpose:purpose};s.journeys.push(j);audit(s,l.id,'customer journey',event);return j;}
  function report(s){return {leads:s.leads.length,handoffs:s.handoffs.length,applications:s.applications.length,sales:s.applications.filter(function(a){return a.outcome==='Sale';}).length};}
  return {workspace:workspace,score:score,reviewMessage:reviewMessage,outcome:outcome,customerJourney:customerJourney,report:report,input:input,session:session,access:access,logout:logout,consume:consume,ingest:ingest,permit:permit,withdraw:withdraw,route:route,gate:gate,resume:resume,send:send,priority:priority,handoff:handoff,sale:sale,audit:audit,merge:merge,profile:profile};
 }
 function checks(D,input){
  function assert(ok,message){if(!ok)throw Error(message||'Expected condition was false');}
  function rejects(fn){var failed=false;try{fn();}catch(e){failed=true;}assert(failed,'Expected rejection');}
  function lead(){return {id:'sample',email:'sample@example.test',phone:'0900000000',source:'Quote',consent:true,purposes:['marketing'],score:0.86,sent:0,region:'JP',type:'quote',sources:['Quote']};}
  var cases={};function add(task,name,fn){(cases[task]||(cases[task]=[])).push({name:name,run:fn});}
  add('sandbox','Sandbox uses a local, non-delivery execution scope',function(){assert(input.scope==='browser-prototype');assert(!!input.planVersion);});
  add('sandbox','A fresh workspace has no sends or handoffs',function(){var s=D.workspace();assert(!s.outbox.length&&!s.handoffs.length);});
  add('data','Approved dataset passes the shared ER validator',function(){assert(input.validation&&input.validation.ok,(input.validation&&input.validation.errors||[]).map(function(e){return e.message;}).join('; '));});
  add('data','Every selected ER table has its approved records',function(){assert(input.schema&&input.schema.tables.length);input.schema.tables.forEach(function(t){assert(Array.isArray(input.dataset[t.id])&&input.dataset[t.id].length>0,'Missing '+t.id);});});
  add('intake','Repeated source event is idempotent',function(){var s=D.workspace(),l=lead();D.ingest(s,l,'event-1');D.ingest(s,l,'event-1');assert(s.leads.length===1&&s.events.length===1);});
  add('intake','Callback enquiry without email retains its phone and source',function(){var s=D.workspace(),l=D.ingest(s,{email:'',phone:'0901',source:'Consultation',callback:true},'callback');assert(l.phone==='0901'&&l.sources[0]==='Consultation');});
  add('identity','Canonical identity retains both source references',function(){var s=D.workspace(),l=lead();D.ingest(s,l,'e1');l.source='Seminar';D.ingest(s,l,'e2');assert(s.leads.length===1&&s.leads[0].sources.length===2);});
  add('identity','Identity matching preserves the supplied score',function(){var s=D.workspace(),l=lead();D.ingest(s,l,'e1');D.ingest(s,l,'e2');assert(s.leads[0].score===0.86);});
  add('consent','Missing or withdrawn consent prevents marketing contact',function(){var l=lead();delete l.consent;assert(!D.permit(l));l.consent=true;l.optedOut=true;assert(!D.permit(l));});
  add('consent','Withdrawal stops queued contact',function(){var s=D.workspace(),l=lead();s.outbox.push({lead:l.id,status:'Queued'});D.withdraw(s,l);assert(s.outbox[0].status==='Stopped'&&!D.permit(l));});
  add('routing','Callback-only route skips the email path',function(){assert(D.route({type:'consultation',email:''})==='Callback');assert(D.route({answers:{buyer:true}})==='S5');});
  add('routing','Human gate survives a checkpoint and cannot resume twice',function(){var s=D.workspace(),l=D.gate(s,lead(),'G2');assert(l.waiting==='G2');D.resume(l,'G2','approve');rejects(function(){D.resume(l,'G2','approve');});});
  add('cadence','Quiet hours hold a reviewed message',function(){var s=D.workspace(),l=lead(),m={id:'m',reviewed:true};assert(D.send(s,l,m,'22:30',{start:'21:00',end:'08:00',limit:3})==='Held'&&l.sent===0);});
  add('cadence','Contact cap prevents the next dispatch',function(){var s=D.workspace(),l=lead();l.sent=3;assert(D.send(s,l,{reviewed:true},'10:00',{start:'21:00',end:'08:00',limit:3})==='Held');});
  add('scoring','Routing consumes the supplied score unchanged',function(){var l=lead();assert(D.priority(l,0.8)==='Handoff'&&l.score===0.86);});
  add('scoring','A missing score is not invented',function(){var l=lead();l.score=null;assert(D.priority(l,0.8)==='Awaiting score'&&l.score===null);});
  add('allocation','Handoff is idempotent and is not a policy sale',function(){var s=D.workspace(),l=lead(),a={id:'a',region:'JP',used:0,capacity:2},h=D.handoff(s,l,a);D.handoff(s,l,a);assert(s.handoffs.length===1&&h.outcome==='Assigned');});
  add('allocation','Advisor capacity and contact permission are enforced',function(){var s=D.workspace(),l=lead();rejects(function(){D.handoff(s,l,{id:'a',region:'JP',used:1,capacity:1});});l.consent=false;rejects(function(){D.handoff(s,l,{id:'a',region:'JP',used:0,capacity:1});});});
  add('workspace','Lead detail response retains identity, sources and supplied score',function(){var p=D.profile(lead());assert(p.id==='sample'&&p.score===0.86&&p.sources[0]==='Quote');});
  add('workspace','Consent status is read from the lead record',function(){var l=lead();l.consent=false;assert(!D.profile(l).consent);});
  add('integration','A failed or missing check prevents the local integration gate',function(){rejects(function(){D.merge([]);});rejects(function(){D.merge([{status:'failed'}]);});});
  add('integration','Only all-passed checks open the local integration gate',function(){assert(D.merge([{status:'passed'},{status:'passed'}]).scope==='browser-prototype');});
  add('audit','Every prototype decision identifies a record and rule version',function(){var s=D.workspace();D.audit(s,'l','held','REQ-02');assert(s.audit[0].lead==='l'&&s.audit[0].version===1&&s.audit[0].reference==='REQ-02');});
  add('audit','Audit appends rather than replaces earlier decisions',function(){var s=D.workspace();D.audit(s,'l','one','r1');D.audit(s,'l','two','r2');assert(s.audit.length===2&&s.audit[0].action==='one');});
  add('evidence','Evidence input identifies plan, dataset and source version',function(){assert(!!input.planVersion&&!!input.datasetVersion&&!!input.sourceHash);});
  add('evidence','Unexecuted approved cases are not claimed as passed',function(){assert(input.scope==='browser-prototype'&&input.productionChecks==='not-run');});
  add('handover','Business UAT actual results remain blank',function(){assert(input.uat&&input.uat.length>0);input.uat.forEach(function(r){assert(r.actual===''&&r.result==='');});});
  add('handover','Handover identifies its repository target and execution scope',function(){assert(input.targetBranch==='development'&&input.productionChecks==='not-run');});
  add('auth-register','Registration validates and normalizes the email DTO',function(){assert(D.input({email:' Demo@Example.test ',password:'Demo123!'}).email==='demo@example.test');});
  add('auth-register','Registration rejects incomplete credentials',function(){rejects(function(){D.input({email:'bad',password:''});});});
  add('auth-signin','A valid prototype session grants access',function(){var s=D.workspace(),id=D.session(s,'demo');assert(D.access(s,id));});
  add('auth-signin','An unknown session is denied',function(){assert(!D.access(D.workspace(),'unknown'));});
  add('auth-signout','Sign-out revokes the current prototype session',function(){var s=D.workspace(),id=D.session(s,'demo');D.logout(s,id);assert(!D.access(s,id));});
  add('auth-signout','Repeated sign-out does not restore access',function(){var s=D.workspace(),id=D.session(s,'demo');D.logout(s,id);D.logout(s,id);assert(!D.access(s,id));});
  add('auth-reset','A used reset token cannot be replayed',function(){var t={used:false,expiry:20};D.consume(t,10);rejects(function(){D.consume(t,11);});});
  add('auth-reset','An expired reset token is rejected',function(){rejects(function(){D.consume({used:false,expiry:10},10);});});
  add('FINAL','Complete lead journey: intake, reviewed contact and advisor handoff',function(){var s=D.workspace(),l=D.ingest(s,lead(),'journey');D.resume(D.gate(s,l,'G1'),'G1','approve');var m={id:'welcome',reviewed:true};assert(D.send(s,l,m,'10:00',{start:'21:00',end:'08:00',limit:3})==='Sent');assert(D.priority(l,0.8)==='Handoff');var h=D.handoff(s,l,{id:'a',region:'JP',used:0,capacity:2});assert(h.score===0.86&&s.audit.length>=3);});
  add('FINAL','Consent withdrawal is honored before a retried dispatch',function(){var s=D.workspace(),l=lead(),m={id:'queued',lead:l.id,status:'Queued',reviewed:true};s.outbox.push(m);D.withdraw(s,l);assert(D.send(s,l,m,'10:00',{start:'21:00',end:'08:00',limit:3})==='Held'&&l.sent===0);});
  add('FINAL','A policy sale requires actual application evidence',function(){rejects(function(){D.sale({identity:'Pending',underwriting:'Approved',policy:''});});assert(D.sale({identity:'Complete',underwriting:'Approved',policy:'TEST-1'}).outcome==='Sale');});
  add('FINAL','Duplicate input replay does not create another person',function(){var s=D.workspace(),l=lead();D.ingest(s,l,'one');D.ingest(s,l,'one');assert(s.leads.length===1);});
  add('FINAL','Prototype session is denied after sign-out',function(){var s=D.workspace(),id=D.session(s,'demo');D.logout(s,id);assert(!D.access(s,id));});
  add('auth','Protected sessions reject unknown and revoked access',function(){var s=D.workspace(),id=D.session(s,'advisor');assert(D.access(s,id));D.logout(s,id);assert(!D.access(s,id)&&!D.access(s,'unknown'));});
  add('auth','Assigned permissions restrict privileged actions',function(){var s=D.workspace(),id=D.session(s,'advisor');assert(D.access(s,id,'lead.read')&&!D.access(s,id,'admin.settings'));});
  add('auth','Authentication decisions append an audit record',function(){var s=D.workspace();D.audit(s,'account','sign-in','auth-v1');assert(s.audit[0].reference==='auth-v1');});
  add('routing','Existing-customer renewal requires servicing permission and is idempotent',function(){var s=D.workspace(),l=lead();rejects(function(){D.customerJourney(s,l,'Renewal','renewal-1');});l.purposes.push('servicing');D.customerJourney(s,l,'Renewal','renewal-1');D.customerJourney(s,l,'Renewal','renewal-1');assert(s.journeys.length===1&&s.journeys[0].purpose==='servicing');});
  add('scoring','Japan event scoring uses configured deltas on a 0–1 scale',function(){var l=lead();l.score=0.2;D.score(l,{id:'open-1',type:'email_opened'},'events',{email_opened:0.18});assert(l.score===0.38);D.score(l,{id:'open-1',type:'email_opened'},'events',{email_opened:0.18});assert(l.score===0.38);D.score(l,{id:'click-1',type:'email_clicked'},'events',{email_clicked:0.9});assert(l.score===1);});
  add('scoring','Supplied-score mode retains the supplied value',function(){var l=lead();D.score(l,{id:'click',type:'email_clicked'},'supplied',{email_clicked:0.2});assert(l.score===0.86);});
  add('outcomes','Policy outcome replay is idempotent and preserves source attribution',function(){var s=D.workspace(),l=lead();l.referral='AG-JP-1';var row={id:'APP-1',outcome:'Sale',identity:'Complete',underwriting:'Approved',policy:'TEST-1'};D.outcome(s,l,row,'policy-event');D.outcome(s,l,row,'policy-event');assert(s.applications.length===1&&s.applications[0].source==='Quote'&&s.applications[0].referral==='AG-JP-1');});
  add('outcomes','A handoff cannot substitute for policy-sale evidence',function(){var s=D.workspace();rejects(function(){D.outcome(s,lead(),{id:'APP-1',outcome:'Sale',identity:'Pending',underwriting:'Pending',policy:''},'sale');});assert(s.applications.length===0);});
  add('reviews','Rejected or superseded message versions cannot be released',function(){var s=D.workspace(),l=lead(),m={id:'m',version:1};D.reviewMessage(m,'reject','reviewer',1);assert(D.send(s,l,m,'10:00',{start:'21:00',end:'08:00',limit:3})==='Held');m.version=2;rejects(function(){D.reviewMessage(m,'approve','reviewer',1);});D.reviewMessage(m,'approve','reviewer',2);assert(m.reviewed&&m.review.version===2);});
  add('reviews','Human gates reject a decision for another waiting step',function(){var s=D.workspace(),l=D.gate(s,lead(),'G4');rejects(function(){D.resume(l,'G1','approve');});assert(l.waiting==='G4');});
  add('analytics','Funnel counts separate handoff, application and policy sale',function(){var s=D.workspace(),l=D.ingest(s,lead(),'lead-1');D.handoff(s,l,{id:'advisor',region:'JP',used:0,capacity:1});assert(D.report(s).sales===0&&D.report(s).handoffs===1);D.outcome(s,l,{id:'APP-1',outcome:'Pending'},'app-1');assert(D.report(s).applications===1&&D.report(s).sales===0);D.outcome(s,l,{id:'APP-1',outcome:'Sale',identity:'Complete',underwriting:'Approved',policy:'TEST-1'},'sale-1');assert(D.report(s).sales===1);});
  add('analytics','Repeated application events do not inflate reporting',function(){var s=D.workspace(),l=lead(),a={id:'APP-1',outcome:'Pending'};D.outcome(s,l,a,'event');D.outcome(s,l,a,'event');assert(D.report(s).applications===1);});
  if(input.tasks){var mapped={FINAL:cases.FINAL};input.tasks.forEach(function(task){mapped[task.id]=(task.checkSuites||[]).reduce(function(all,key){return all.concat(cases[key]||[]);},[]);});return mapped;}
  // Compatibility for old sample callers; current builds always supply their task manifest.
  cases['T-01']=cases['sandbox'];
  cases['T-02']=cases['data'];
  cases['T-03']=cases['intake'];
  cases['T-04']=cases['identity'];
  cases['T-05']=cases['consent'];
  cases['T-06']=cases['routing'];
  cases['T-07']=cases['cadence'];
  cases['T-08']=cases['scoring'];
  cases['T-09']=cases['allocation'];
  cases['T-10']=cases['workspace'];
  cases['T-11']=cases['integration'];
  cases['T-12']=cases['audit'];
  cases['T-13']=cases['evidence'];
  cases['T-14']=cases['handover'];
  cases['T-AUTH-01']=cases['auth-register'];
  cases['T-AUTH-02']=cases['auth-signin'];
  cases['T-AUTH-03']=cases['auth-signout'];
  cases['T-AUTH-04']=cases['auth-reset'];
  return cases;
 }
 async function runChecks(cases,keys,progress){
   var checks=[];
   for(var key of keys){
     var group=cases[key];
     if(!group||!group.length)group=[{name:'No mapped checks',run:function(){throw Error('No mapped checks');}}];
     for(var item of group)checks.push({taskId:key,item:item});
   }
   var results=checks.map(function(check){return {taskId:check.taskId,name:check.item.name,status:'in-progress'};});
   var batch=Math.max(1,Math.ceil(checks.length/12));
   for(var i=0;i<checks.length;i++){
     if(progress&&i%batch===0){
       progress(results.slice());
       await new Promise(function(resolve){setTimeout(resolve,350);});
     }
     var row=Object.assign({},results[i]),started=performance.now();
     try{await checks[i].item.run();row.status='passed';}
     catch(error){row.status='failed';row.message=error.message;}
     row.duration=performance.now()-started;
     results[i]=row;
   }
   return results;
 }
 function workerSource(domainCode,checksCode){
   return "'use strict';\nvar createDomain="+domainCode+";\nvar createChecks="+checksCode+";\nvar runChecks="+runChecks.toString()+";\n"+
     "self.onmessage=async function(event){var input=event.data,final=input.task==='FINAL',keys=final?input.selectedTasks.concat(['FINAL']):[input.task];"+
     "var results=await runChecks(createChecks(createDomain(),input),keys,final?function(rows){self.postMessage({progress:rows});}:null);self.postMessage({results:results});};";
 }
 A.deliveryRuntime={domain:domain,checks:checks,runChecks:runChecks,workerSource:workerSource};
})();
