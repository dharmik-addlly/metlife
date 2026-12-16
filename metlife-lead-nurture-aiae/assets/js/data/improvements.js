/* Log-backed improvement proposals. Local prototype analysis; no external model or system calls. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util;
  var LIMIT = 250 * 1024;
  var rules = [
    {key:'recovery', category:'technical', match:/timeout|timed.out|retry.exhausted|delivery.failed|\b5\d\d\b/i,
      title:'Improve recovery from service failures', stage:'Solution Design',
      proposal:'Add bounded retries and a visible recovery queue for failed service calls. Preserve the original operation ID so a retry cannot create a duplicate contact or record.',
      check:'Replay a failed call and confirm that retries stop at the agreed limit.\nConfirm that replaying the same operation creates only one result.\nShow unresolved failures with an owner and a recovery action.'},
    {key:'identity', match:/duplicate|identity.conflict|merge.failed/i,
      title:'Make duplicate and identity review clearer', stage:'Data Design',
      proposal:'Route uncertain identity matches to a review queue with the compared fields, source records and a recorded decision. Preserve the history when a person confirms a merge.',
      check:'Import the same enquiry twice and confirm that it does not create duplicate follow-up.\nHold uncertain matches for review without automatically merging them.\nRetain source and decision history after a confirmed merge.'},
    {key:'consent', match:/consent|opt.out|permission.denied|suppressed/i,
      title:'Explain contact-permission holds', stage:'Requirements',
      proposal:'Show the permission, purpose and source behind each contact hold, with a clear next action. Continue to block contact when permission is absent or withdrawn.',
      check:'Withdraw permission and confirm pending contact is stopped.\nShow the reason and evidence for a held contact.\nConfirm that resolving an unrelated issue does not restore permission.'},
    {key:'allocation', match:/unassigned|allocation.failed|sla.breach|advisor.unavailable|handoff.delayed/i,
      title:'Improve visibility of advisor handoff delays', stage:'Solution Design',
      proposal:'Track the owner and response deadline for each advisor handoff. Show overdue or unassigned leads in an exception queue and offer eligible reassignment for human review.',
      check:'Show an unassigned lead with its owner and next action.\nFlag a missed response deadline using the agreed SLA.\nReassign only to an eligible advisor and retain the decision history.'},
    {key:'validation', category:'technical', match:/validation.error|invalid.field|missing.required|schema.mismatch/i,
      title:'Make failed input validation actionable', stage:'Data Design',
      proposal:'Return field-level validation messages and keep rejected records in a review queue. Allow corrected records to be resubmitted without duplicating accepted enquiries.',
      check:'Identify the field and reason for a rejected record.\nResubmit a corrected record and retain its original source reference.\nConfirm that accepted records are not imported again.'},
    {key:'follow-up', category:'business', match:/follow.up.overdue|no.response|not.contacted|lead.stalled|inactive.lead/i,
      title:'Help the team follow up on leads sooner', stage:'Requirements',
      proposal:'Show leads waiting for a response or follow-up, with a named owner and next action. Let the team review reminders while respecting contact permissions and limits.',
      check:'Show overdue follow-ups with their owner and next action.\nCheck that reminders follow the agreed timing and contact limits.\nRecord the outcome when a follow-up is completed.'},
    {key:'conversion', category:'business', match:/application.abandoned|form.abandoned|conversion.dropped|lead.lost|drop.off/i,
      title:'Show where leads stop moving forward', stage:'Requirements',
      proposal:'Show the journey stage and recorded reason when a lead drops out. Let the team compare outcomes by source and review changes to the journey before using them.',
      check:'Link each recorded drop-off to its journey stage and lead source.\nKeep missing reasons visible rather than guessing them.\nCompare results with the agreed baseline after an approved change.'}
  ];
  function state(sys) { return sys.improvements || {logs:[], reports:[]}; }
  function category(item) { return item && item.category === 'business' ? 'business' : 'technical'; }
  function writable(sys) { return sys.improvements || (sys.improvements = {logs:[], reports:[]}); }
  function canWrite(sys, by) { return A.model.roleOf(A.person(by), sys.workspaceId).some(function (role) { return role !== 'viewer'; }); }
  function checkWriter(sys, by) { if (!canWrite(sys, by)) throw Error('A contributor to this workspace needs to save logs or prepare improvements. Your access is read-only.'); }
  function parse(text, format) {
    text = String(text || '').replace(/^\uFEFF/, '').trim();
    if (!text) throw Error('Add log content before continuing.');
    if (new Blob([text]).size > LIMIT) throw Error('Use logs smaller than 250 KB per import.');
    if (/\u0000/.test(text)) throw Error('This file is not readable text. Export the logs as text, CSV or JSON.');
    var rows;
    try {
      if (format === 'json') {
        var data = JSON.parse(text);
        rows = Array.isArray(data) ? data : data.logs || data.events || [data];
      } else if (format === 'jsonl' || format === 'ndjson') rows = text.split(/\r?\n/).filter(Boolean).map(function (line) { return JSON.parse(line); });
      else if (format === 'csv') rows = A.syntheticData.parseCSV(text);
      else rows = text.split(/\r?\n/).filter(function (line) { return line.trim(); });
    } catch (e) { throw Error('The ' + format.toUpperCase() + ' logs could not be read. Check the format and try again.'); }
    if (!Array.isArray(rows) || !rows.length || rows.length > 2000) throw Error('Use between 1 and 2,000 log records per import.');
    if (format !== 'txt' && format !== 'log' && rows.some(function (row) { return !row || typeof row !== 'object' || Array.isArray(row) || !Object.keys(row).length; })) throw Error('Each log record must contain named fields.');
    return rows.map(function (row, i) { return {number:i+1, text:typeof row === 'string' ? row : JSON.stringify(row)}; });
  }
  function addLog(sys, title, text, format, by, logCategory) {
    if (A.preview) throw Error('Open saved work to add logs.');
    checkWriter(sys, by);
    if (logCategory !== undefined && ['technical','business'].indexOf(logCategory) === -1) throw Error('Choose Technical logs or Business logs.');
    title = String(title || '').trim();
    if (!title || title.length > 120) throw Error('Give this import a name of up to 120 characters.');
    if (['txt','log','csv','json','jsonl','ndjson'].indexOf(format) === -1) throw Error('Choose a text, CSV, JSON or JSONL log file.');
    var records = parse(text, format), s = state(sys);
    if (s.logs.reduce(function (n, log) { return n + log.bytes; }, new Blob([text]).size) > 1024 * 1024) throw Error('This system has reached the 1 MB prototype log limit. Use a smaller export.');
    var log = {id:U.uid('log'), title:title, category:logCategory || 'technical', text:text, format:format, count:records.length, bytes:new Blob([text]).size, at:Date.now(), by:by};
    writable(sys).logs.push(log); return log;
  }
  function analyze(sys, ids, focus, by) {
    if (A.preview) throw Error('Open saved work to analyze logs.');
    checkWriter(sys, by);
    var logs = state(sys).logs.filter(function (log) { return ids.indexOf(log.id) !== -1; });
    if (!logs.length) throw Error('Select at least one log import to analyze.');
    var logCategory=category(logs[0]);
    if (logs.some(function (log) {return category(log)!==logCategory;})) throw Error('Analyze technical and business logs separately.');
    var records = [];
    logs.forEach(function (log) { parse(log.text, log.format).forEach(function (record) { records.push({logId:log.id, source:log.title, number:record.number, text:record.text}); }); });
    var suggestions = rules.map(function (rule) {
      if (rule.category && rule.category !== logCategory) return null;
      var hits = records.filter(function (record) { return rule.match.test(record.text); });
      if (!hits.length) return null;
      return {id:rule.key, title:rule.title, stage:rule.stage, proposal:rule.proposal, acceptance:rule.check,
        observation:hits.length + ' of ' + records.length + ' records mention this signal. A matching entry may describe an expected hold; confirm the context before treating it as a defect.',
        evidence:hits.slice(0,3).map(function (row) { return Object.assign({}, row, {text:row.text.slice(0,700)}); }), count:hits.length};
    }).filter(Boolean);
    var report = {id:U.uid('improvement'), version:state(sys).reports.length+1, category:logCategory, title:(logCategory==='business'?'Business':'Technical')+' log recommendations',
      at:Date.now(), by:by, focus:String(focus || '').trim().slice(0,2000), logIds:logs.map(function (log) { return log.id; }), recordCount:records.length,
      suggestions:suggestions, status:'review', requests:[]};
    writable(sys).reports.push(report);
    A.lifecycle.upsertArtifact(sys, {id:report.id, kind:'improvement-report', title:report.title, stage:'improvements', version:report.version,
      status:'draft', createdAt:report.at, builtFrom:report.logIds, href:'system.html?sys='+encodeURIComponent(sys.id)+'&view=logs&logType='+logCategory+'&report='+encodeURIComponent(report.id)});
    return report;
  }
  function build(sys, reportId, suggestionId, request, by) {
    if (A.preview) throw Error('Open saved work to prepare a lifecycle draft.');
    checkWriter(sys, by);
    var report = state(sys).reports.find(function (item) { return item.id === reportId; });
    var suggestion = report && report.suggestions.find(function (item) { return item.id === suggestionId; });
    if (!suggestion) throw Error('Select a recommendation from the current artifact.');
    var existing = report.requests.find(function (item) { return item.suggestionId === suggestionId; });
    if (existing) return existing;
    request = String(request || '').trim();
    if (!request || request.length > 2000) throw Error('Describe the requested improvement in up to 2,000 characters.');
    var RM = A.requirementsModel;
    RM.ensureVersion(sys);
    A.lifecycle.invalidate(sys, 'requirements', 'Improvement requested from log review Version '+report.version);
    var r = RM.ensure(sys), id = RM.nextId(sys);
    r.items.push({id:id, title:suggestion.title, statement:suggestion.proposal+'\nRequested scope: '+request, acceptance:suggestion.acceptance,
      flowStage:'improvement', type:'Functional', priority:'Should', status:'drafted', pendingReview:true, review:null,
      exclusions:[], dependencies:[], cites:[], notes:[], sourceRefs:[], ownerId:by, origin:'improvement',
      businessReason:'Proposed from '+suggestion.count+' matching log records. Confirm the cause and expected outcome during review.',
      improvementOrigin:{reportId:report.id, version:report.version, suggestionId:suggestion.id, logIds:report.logIds.slice()}});
    var saved = RM.saveVersion(sys, by, 'Improvement from log review Version '+report.version, {refresh:true});
    RM.artifact(sys, {status:'draft', updatedAt:Date.now()});
    var item = {suggestionId:suggestion.id, requirementId:id, requirementsVersion:saved.number, request:request, by:by, at:Date.now()};
    report.requests.push(item); report.status = 'in-lifecycle';
    (sys.threads.improvements || (sys.threads.improvements=[])).push({id:U.uid('m'), role:'user', by:by, at:item.at, text:'Build on '+suggestion.title+': '+request},
      {id:U.uid('m'), role:'assistant', at:item.at, text:'I prepared '+id+' in Requirements Version '+saved.number+'. '+(sys.gates.context.status==='approved'?'Review and approve the scope before the remaining lifecycle stages proceed.':'Complete the Context review, then review this requirements draft through the lifecycle.')});
    return item;
  }
  A.improvements = {state:state, category:category, parse:parse, addLog:addLog, analyze:analyze, build:build, canWrite:canWrite, limit:LIMIT};
})();
