/* A readable project brief from recorded answers and eligible document evidence. No source text is executed. */
(function(){
  'use strict';
  var A=window.AIAE,H=A.contextKit;
  // Plain-language summaries of built-in samples; the original source files stay unchanged.
  var summaries={
    'doc-jp-brd':{
      s2:'Enquiries come from newsletter and quote registrations, consultation requests and seminar enquiries. Adobe Campaign records email activity. Website activity is recorded in Adobe Analytics, but cannot yet be linked to individual leads.',
      s3:'Ready leads go to the advisor queue in Salesforce. The pilot does not receive advisor updates back from Salesforce. A person may appear in more than one lead list; the documents propose matching records by email address.',
      s4:'After 180 days without activity, a lead moves from the usual follow-ups to one revival email each month.',
      s5:'Compare results with the existing pilot: consultation requests per week, time to reach an advisor, email opens, clicks and unsubscribes. Current results and improvement targets still need confirmation.'
    },
    'doc-jp-journeys':{
      s2:'Choose the follow-up journey using survey answers about buying plans, life events and savings interests, together with the person’s age group. Use the standard subscriber journey when answers are missing.',
      s3:'Send up to three follow-up emails, starting one day after sign-up. Do not send a survey reminder once the survey is complete.',
      s4:'Use email opens, clicks and visits to the consultation page to assess interest. Pass leads to an advisor when their priority score reaches 80, or immediately when they request a consultation.'
    },
    'doc-jp-consent':{
      s1:'Before each email, check permission in the newsletter and quote registration record. Send only when permission is recorded as yes (OPT_IN = 1). Do not send if permission is missing or withdrawn.',
      s2:'The proposed rule is no marketing email between 9 pm and 8 am JST. Hold messages due during that time until 8 am. Compliance still needs to confirm this rule.',
      s3:'Use email through Adobe Campaign for this pilot. LINE and SMS are possible later additions and are not included now.',
      s4:'Include an unsubscribe link in every email. An unsubscribe removes email permission and stops further emails. Compliance must confirm the privacy wording.'
    },
    'doc-jp-schema':{
      s1:'Registration records include a reference number, email address, survey answers, gender, date of birth, registration time, email permission and campaign code. The source file contains the exact field names.',
      s2:'Consultation records include contact details, requested meeting type, campaign, notes and application status. Email may be missing for callback requests, and no email-permission field is listed.',
      s3:'Seminar records include email and name. Gender is recorded as M/F in one source and 0/1 in another; confirm what the codes mean before combining the lists.'
    },
    'doc-in-brd':{s3:'Pass leads to sales when their priority score reaches 80. The receiving team or system still needs confirmation.'},
    'doc-in-intake':{s1:'Enquiry records include a lead reference, name, email, phone, source, product interest, life-event answer, contact permission, permission date and preferred contact channel. The source file contains the exact field names.'},
    'doc-in-consent':{
      s1:'Check permission separately for email, SMS and WhatsApp template messages. Contact someone only through a channel they have agreed to use.',
      s2:'Check the do-not-contact list before each message. An opt-out stops messages on that channel. Compliance must confirm the applicable privacy rules.',
      s3:'The proposed contact window is 9 am to 9 pm IST, with no more than three follow-ups.'
    }
  };
  H.understandingDocument=function(sys,content){
    var context=sys.context||{},sources=(context.sources||[]).filter(function(s){return s.status==='read'&&!s.unreadable;}),questions=context.clarifications||[],assumptions=[],decisions=[],sections=[];
    function source(id){return sources.find(function(s){return s.id===id||s.docId===id;});}
    function doc(id,section){var src=source(id),record=src&&A.registry.documents[id];return record&&(record.sections||[]).find(function(s){return s.id===section;})||null;}
    function text(id,section){var part=doc(id,section);return part?(summaries[id]&&summaries[id][section]||part.body):'';}
    function answer(id){var q=questions.find(function(q){return q.id===id;});if(!q||q.status!=='answered')return '';var fact={id:'answer-'+q.id,text:q.answerLabel||q.answer||'',clarificationId:q.id};var value=String(H.factRecord(sys,fact).value||fact.text).trim();return H.isMissingAnswer(value)?'':value;}
    function unclear(value){return H.isUnclearAnswer(value);}
    function refs(ids){return (ids||[]).map(source).filter(Boolean).map(function(s){return {id:s.id,name:s.name};}).filter(function(s,i,list){return list.findIndex(function(x){return x.id===s.id;})===i;});}
    function add(id,title,paragraphs,items,steps,evidence){var value={id:id,title:title,paragraphs:(paragraphs||[]).filter(Boolean),items:items||[],steps:steps||[],sources:refs(evidence)};sections.push(value);return value;}
    function choice(id,fallback,label,impact){var value=answer(id),q=questions.find(function(q){return q.id===id;});if(!unclear(value))return value;if(q){assumptions.push({id:id,label:label,reason:value?'More detail is needed to make this decision.':q.status==='skipped'?'No answer was supplied.':'No answer has been recorded.',recordedAnswer:value||null,workingBasis:fallback||'No answer is assumed. Confirmation is still needed.',impact:impact});}return fallback;}
    function facts(topic){var t=(content.topics||[]).find(function(t){return t.id===topic;});return (t&&t.facts||[]).filter(function(f){return !f.clarificationId&&!f.excerpt&&f.cite&&source(f.cite.docId);}).map(function(f){return {title:'',text:H.factRecord(sys,f).value||f.text};});}
    var followups=(context.questions||[]).filter(function(q){return !q.inheritedFrom&&H.hasClearAnswer(q);}).map(function(q){var def=(content.questions||[]).find(function(d){return d.id===q.id;});return {title:def&&def.topic||'Confirmed document decision',text:q.answerLabel||q.answer};}).concat((context.packageQuestions||[]).filter(H.hasClearAnswer).map(function(q,index){return {title:'Confirmed review decision '+(index+1),text:q.answerLabel||q.answer};}));
    questions.filter(function(q){return ['clarify-readiness','clarify-followups','clarify-customer-triggers','clarify-message-approval','clarify-consent-source'].indexOf(q.id)>=0;}).forEach(function(q){
      var value=choice(q.id,'',q.topic,q.text);
      if(value)followups.push({title:q.topic,text:value});
    });
    (context.packageQuestions||[]).filter(function(q){return !H.hasClearAnswer(q);}).forEach(function(q,index){assumptions.push({id:q.id,label:'Context review decision '+(index+1),reason:'This question still needs a clear answer.',workingBasis:'No change to the system is assumed from this request.',impact:q.text});});
    var jp=!!doc('doc-jp-brd','s1'),india=!!doc('doc-in-brd','s1');
    var goal=choice('clarify-goal',jp?'Increase completed consultations within the same budget.':india?'Manage consented web and campaign leads and pass ready leads to sales.':'','Business goal and success measures','Confirm current results and targets so the team can judge whether the system is successful.');
    var journeys=choice('clarify-workflows',jp&&doc('doc-jp-journeys','s1')?'Newsletter subscriber, brochure requester, OLB applicant and seminar applicant journeys.':text('doc-in-brd','s2'),'Journeys included in the first release','Confirm which customer journeys to include before the detailed requirements are prepared.');
    var channels=choice('clarify-channels',text('doc-jp-consent','s3')||text('doc-in-consent','s1'),'Contact channels','Confirm which channels and sending services to use. Each needs agreed permission and contact rules.');
    var intake=choice('clarify-sources',text('doc-jp-brd','s2')||text('doc-in-intake','s1'),'Lead sources','Confirm which information is available and may be used before planning the data connections.');
    var handoff=choice('clarify-handoff',text('doc-jp-brd','s3')||text('doc-in-brd','s3'),'Who receives ready leads','Confirm the receiving team, the information to send and how it will reach them.');
    var products=choice('clarify-products','','Products in scope','Product-specific wording and rules remain open until the product scope is confirmed.');
    choice('clarify-data','','Field interpretation','Confirm what each piece of information means and how the sources fit together. Missing details are not treated as confirmed.');
    choice('clarify-source','','Source priority','If documents disagree, confirm which statement to follow.');
    choice('clarify-status','','Document approval status','Reference documents and proposed rules are not treated as approved policy or approved message wording without confirmation.');
    var workflowAnswer=answer('clarify-workflows'),channelAnswer=answer('clarify-channels');
    var japanEmail=jp&&(unclear(channelAnswer)||/email/i.test(channelAnswer));
    var documentedJourney=unclear(workflowAnswer)||/newsletter|brochure|olb|seminar|subscriber|quote/i.test(workflowAnswer);
    var overview=jp?'Build a lead management system that receives newsletter and quote registrations, sends suitable follow-ups where permission is recorded, tracks responses and passes ready leads to advisors.':india?'Build a lead management system that receives web and campaign enquiries, follows the agreed contact rules, sends helpful messages and passes ready leads to sales.':'Build the system described in the supplied documents and answers. The details below set out what the first release should do.';
    if(!unclear(workflowAnswer))overview='Develop a '+(jp?'Japan ':india?'India ':'')+'lead management system for these agreed journeys: '+journeys+' The system receives enquiries, follows the agreed contact rules and passes ready leads to the right team.';
    if(!jp&&!india&&journeys)overview='Build a system for these agreed journeys: '+journeys;
    add('overview','What the system will do',[overview,goal?'The intended result is: '+goal:'The intended business result still needs confirmation.', 'Review this summary to confirm what the system should do. Technical details will be agreed with the delivery team during design.'],[],[],jp?['doc-jp-brd']:india?['doc-in-brd']:[]);
    var goalRecord=questions.find(function(q){return q.id==='clarify-goal';}),measures=text('doc-jp-brd','s5');if(goalRecord&&goalRecord.secondaryAnswerLabel&&!H.isUnclearAnswer(goalRecord.secondaryAnswerLabel))measures='Recorded success measures: '+goalRecord.secondaryAnswerLabel;if(goalRecord&&goalRecord.secondaryUnknown)assumptions.push({id:'clarify-goal-secondary',label:'Success measures',reason:'No clear success measure is recorded.',workingBasis:'No numerical target is assumed.',impact:'Confirm current results and the target before agreeing how success will be checked.'});
    add('goal','Goals and measures of success',[goal||'Confirm the business result the system should achieve.',answer('clarify-goal')&&!unclear(answer('clarify-goal'))?'This goal reflects the latest recorded answer.':'This proposed goal is based on the documents and still needs confirmation.',measures],[],[],jp?['doc-jp-brd']:india?['doc-in-brd']:[]);
    var roles=[];
    if(jp){roles=[{title:'Prospective customer',text:'Registers interest, answers the survey and chooses whether to receive emails.'},{title:'Advisor',text:'Receives ready leads, reviews their interests and responses, and follows up on consultation requests.'}];if(doc('doc-jp-workshop','s1'))roles.push({title:'Digital Sales and Data Owner',text:'Confirm the goals, available information and business rules. The Data Owner is responsible for the supplied information. Access to the system will be agreed during design.'});}
    if(india)roles=[{title:'Prospective customer',text:'Submits an enquiry and records contact preferences and channel consent.'},{title:'Sales or consultation recipient',text:'Receives ready leads and the details needed for follow-up. The receiving team and information to send still need confirmation.'}];
    add('users','People and responsibilities',roles.length?[]:['Confirm who will submit enquiries, manage follow-ups and receive ready leads, and what each person may access.'],roles,[],jp?['doc-jp-brd','doc-jp-workshop']:india?['doc-in-brd']:[]);
    var scope=[{title:'Customer journeys',text:journeys||'The journeys to include first still need confirmation.'},{title:'Contact channels',text:channels||'The contact channels remain undecided.'},{title:'Passing ready leads to advisors',text:handoff||'The receiving team and the information to send still need confirmation.'}];
    if(jp&&doc('doc-jp-journeys','s1')&&unclear(answer('clarify-workflows')))scope.push({title:'Lead groups needing more information',text:'The documents describe eight lead groups, but information is available for only four. Confirm the missing information before including the other groups.'});
    if(jp&&unclear(answer('clarify-channels'))&&doc('doc-jp-consent','s3'))scope.push({title:'Channels outside this release',text:'LINE and SMS are not included in the documented pilot. Adding either needs a separate decision.'});
    if(jp&&doc('doc-jp-brd','s2'))scope.push({title:'Website activity needs a link to the person',text:'Adobe Analytics cannot yet connect website activity to an individual lead. Confirm that connection before using website visits to judge a person’s interest.'});
    add('scope','What is included in the first release',[],scope,[],jp?['doc-jp-brd','doc-jp-journeys','doc-jp-consent']:india?['doc-in-brd']:[]);
    var steps=[];
    if(jp&&documentedJourney){
      steps.push({title:'Receive and identify a lead',text:intake||'Receive the enquiry and keep its original reference number.'});
      if(doc('doc-jp-brd','s3'))steps.push({title:'Match repeated records',text:'The same person may appear in more than one lead list. The documents propose matching by email address. Agree how to handle records without an email before combining them.'});
      if(doc('doc-jp-journeys','s2'))steps.push({title:'Choose the right follow-up',text:text('doc-jp-journeys','s2')});
      if(japanEmail&&doc('doc-jp-consent','s1'))steps.push({title:'Check permission before contact',text:'Before each email, check that the person has agreed to receive it. Do not send if permission is missing, refused or withdrawn. Asking for a consultation does not by itself give permission for marketing emails.'});
      if(japanEmail&&doc('doc-jp-journeys','s3'))steps.push({title:'Deliver follow-ups',text:text('doc-jp-journeys','s3')+' Send only during the agreed contact hours.'});
      if(doc('doc-jp-journeys','s4'))steps.push({title:'Check whether a lead is ready for an advisor',text:text('doc-jp-journeys','s4')+' Website visits can count only after they can be linked to the right person.'});
      steps.push({title:'Pass ready leads to the agreed team',text:handoff||'Confirm who should receive the lead and which details to send.'});
      if(doc('doc-jp-brd','s4'))steps.push({title:'Follow up with people who have gone quiet',text:text('doc-jp-brd','s4')});
    }else if(journeys){steps=[{title:'Start the agreed workflow',text:journeys},{title:'Receive its inputs',text:intake||'Confirm where enquiries will come from and what information they must include.'},{title:'Apply contact and processing rules',text:channels||'Contact channels and operating rules still need confirmation.'},{title:'Produce the agreed outcome',text:handoff||goal||'Confirm the expected result and who receives it before building this step.'}];}
    add('journeys','How a lead moves through the system',steps.length?['The following steps describe the proposed journey. Missing answers and rules that still need confirmation are listed below.']:['The documents do not yet explain the full lead journey. Its steps still need confirmation.'],[],steps,jp?['doc-jp-brd','doc-jp-journeys','doc-jp-consent']:india?['doc-in-brd','doc-in-journeys']:[]);
    var dataItems=[];
    if(intake)dataItems.push({title:'Where enquiries come from',text:intake});
    if(jp&&doc('doc-jp-schema','s1'))dataItems.push({title:'Information collected at registration',text:text('doc-jp-schema','s1')});
    if(jp&&doc('doc-jp-schema','s2'))dataItems.push({title:'Consultation details and missing contact permission',text:text('doc-jp-schema','s2')});
    if(jp&&doc('doc-jp-schema','s3'))dataItems.push({title:'Seminar details and differences between lists',text:text('doc-jp-schema','s3')+' The Data Owner must confirm how these values match before they are used together.'});
    if(jp&&doc('doc-jp-brd','s2'))dataItems.push({title:'Engagement events',text:'Adobe Campaign records email activity. Adobe Analytics records website visits, but these cannot yet be linked to individual leads.'});
    var dataAnswer=answer('clarify-data');
    add('data','Information needed and systems to connect',[dataAnswer&&!unclear(dataAnswer)?'Confirmed meaning of the supplied information: '+dataAnswer:'The data team will check what each item means and how records fit together before connecting the systems. Exact field names remain available in the source files.'],dataItems.length?dataItems:facts('data'),[],jp?['doc-jp-brd','doc-jp-schema']:india?['doc-in-intake','doc-in-workshop']:[]);
    add('channels','How customers will be contacted',[channels||'The contact channels and sending services still need confirmation.'],[],[],jp?['doc-jp-consent']:india?['doc-in-consent']:[]);
    var consentItems=[];
    if(japanEmail){['s1','s2','s4'].forEach(function(id){var part=doc('doc-jp-consent',id);if(part)consentItems.push({title:part.title.replace(/^\d+\.\s*/,''),text:text('doc-jp-consent',id)});});}
    if(india){['s1','s2','s3'].forEach(function(id){var part=doc('doc-in-consent',id);if(part)consentItems.push({title:part.title,text:text('doc-in-consent',id)});});}
    add('consent','Permission and contact rules',consentItems.length?['Check permission before every message. If permission is missing, do not send.']:['Approved contact rules have not been supplied. Messages must not be sent until the rules and required permissions are confirmed.'],consentItems,[],jp?['doc-jp-consent','doc-jp-schema']:india?['doc-in-consent']:[]);
    var conflict=(content.questions||[]).find(function(q){return q.type==='conflict';}),decision=conflict&&(context.questions||[]).find(function(q){return q.id===conflict.id&&H.hasClearAnswer(q)&&q.answer!=='ask';});
    if(content.conflict&&!decision){decisions.push({id:'document-conflict',label:content.conflict.title,reason:'The documents disagree, and no decision has been recorded.',workingBasis:'Neither conflicting rule is treated as agreed.',impact:'Confirm which rule to follow before using it.'});}
    if(decision)sections[sections.length-1].items.push({title:'Recorded policy decision',text:decision.answerLabel||decision.answer});
    var handoffItems=[];
    if(jp&&doc('doc-jp-journeys','s4'))handoffItems.push({title:'When to pass a lead to an advisor',text:'The documents say to pass a lead to an advisor at a priority score of 80, or immediately after a consultation request. Website activity can count only when it is linked to that person.'});
    if(jp&&doc('doc-jp-workshop','s3'))handoffItems.push({title:'Advisor summary',text:text('doc-jp-workshop','s3')});
    if(jp&&doc('doc-jp-brd','s3')&&(unclear(answer('clarify-handoff'))||/salesforce/i.test(answer('clarify-handoff'))))handoffItems.push({title:'Updates after advisor contact',text:'The pilot does not currently receive updates from Salesforce on what happened after an advisor contacted the lead.'});
    add('handoff','Passing ready leads to advisors',[handoff||'Confirm which team receives ready leads, which system they use and what information they need.'],handoffItems,[],jp?['doc-jp-brd','doc-jp-journeys','doc-jp-workshop']:india?['doc-in-brd']:[]);
    add('products','Products and message content',[products||'Confirm which products are included before preparing product-specific messages.','Supply approved message templates and product information. New wording still needs review before use.'],[],[],[]);
    var caseItems=[];
    var uat=source('doc-jp-uat')&&A.registry.documents['doc-jp-uat'];if(uat)(uat.sections||[]).forEach(function(section){caseItems.push({title:section.title,text:section.body});});
    add('tests','How the system will be checked and handed over',[goal?'The business review should check whether the system supports this agreed result: '+goal:'Confirm the intended business result before agreeing what to test.','First agree the business brief, detailed requirements and design. Review the prototype and test examples before building. The delivery team then tests each part and the complete system, fixes problems and provides the results for business review. Handover includes the test results and a checklist for business users.','Use approved test records to check the agreed journeys and rules. Review and approve the test records before testing.'],caseItems,[],jp?['doc-jp-uat']:[]);
    var uploads=sources.filter(function(s){return !s.docId&&s.text;});
    if(uploads.length)add('uploaded-documents','Additional information from uploaded documents',[],uploads.map(function(s){return {title:s.name,text:String(s.text).trim()};}),[],uploads.map(function(s){return s.id;}));
    var statuses=[answer('clarify-source')?'Document to follow when sources disagree: '+answer('clarify-source'):'Confirm which document to follow wherever sources disagree.',answer('clarify-status')?'Recorded document status: '+answer('clarify-status'):'Approval status for the supplied documents has not been confirmed.'];
    add('references','Documents and decisions to confirm',statuses,[],[],[]);
    if(followups.length)add('review-decisions','Answers recorded during review',[],followups,[],[]);
    return {title:'Overall understanding',summary:overview,sections:sections,assumptions:assumptions,decisions:decisions};
  };
})();
