/* Business UAT uploads and their links to the existing Requirements lifecycle. */
(function () {
  'use strict';
  var A=window.AIAE, U=A.util, limit=512*1024;
  var results={pass:'Passed',passed:'Passed',fail:'Failed',failed:'Failed',blocked:'Blocked',notrun:'Not run'};
  function reports(sys){return sys.uatResponses || [];}
  function canWrite(ctx){
    if(A.preview||!ctx.session.signedIn||!ctx.sys||!ctx.ws||!ctx.user||
      !A.workspaceAccess.canView(ctx,A.stage('test'),'uat-responses'))return false;
    if(A.prototypeApprovalsOpen)return !!A.person(ctx.user.id);
    var member=A.workspaceAccess.members(ctx.session,ctx.ws).find(function(m){return m.userId===ctx.user.id;});
    var approvers=ctx.sys.approvers || {};
    var owners=[approvers.businessOwner,approvers.productOwner,ctx.sys.productOwnerId].flat();
    return owners.includes(ctx.user.id)||(member?.screenRoles || member?.roles || []).some(function(role){return role==='businessOwner'||role==='productOwner';});
  }
  function source(sys){
    var approval=sys.handover?.approval;
    if(approval?.basis){
      try {
        var saved=JSON.parse(approval.basis), rows=saved.pack?.businessUat;
        if(rows?.length)return {key:saved.final ? deliveryKey(saved.final) : 'handover-'+approval.at,at:approval.at,rows:rows};
      } catch (e) { /* Older packs may not store a readable delivery snapshot. */ }
    }
    if(!A.deliveryArtifacts.handoverAvailable(sys))return null;
    var rows=A.workflow.businessUat(sys);
    return rows.length && sys.deliveryFinal ? {key:deliveryKey(sys.deliveryFinal),at:sys.deliveryFinal.finishedAt,rows:rows} : null;
  }
  function deliveryKey(final){return 'delivery-'+final.buildId+'-'+final.finishedAt;}
  function recorded(sys){
    var key=sys.deliveryFinal && deliveryKey(sys.deliveryFinal), rows=new Map();
    if(!A.preview&&key)reports(sys).filter(function(report){return !report.sample&&report.delivery.key===key;}).forEach(function(report){
      report.entries.forEach(function(entry){rows.set(entry.id,entry);});
    });
    return rows;
  }
  function parse(grid,sourceRows){
    var header=grid.findIndex(function(row){return row.some(function(value){return key(value)==='testcase'||key(value)==='testcaseid';})&&row.some(function(value){return key(value)==='result'||key(value)==='status';});});
    if(header<0)throw Error('Use the Business UAT sheet. Test case and Result columns are required.');
    var columns=grid[header].map(key), allowed=new Map(sourceRows.map(function(c){return [c.testCase.toUpperCase(),c];})), seen=new Set(), entries=[];
    function index(names){return columns.findIndex(function(name){return names.includes(name);});}
    var idIndex=index(['testcase','testcaseid']), resultIndex=index(['result','status']);
    var fields={actual:index(['actual','actualresult','actualoutcome']),notes:index(['notes','comments']),tester:index(['tester','testedby']),testedAt:index(['testedat','testdate','date'])};
    grid.slice(header+1).forEach(function(row,i){
      var id=clean(row[idIndex]).toUpperCase(), status=clean(row[resultIndex]);
      var details=Object.fromEntries(Object.entries(fields).map(function(pair){return [pair[0],clean(row[pair[1]])];}));
      if(!status&&!Object.values(details).some(Boolean))return;
      var at='Row '+(header+i+2)+'. ', expectedCase=allowed.get(id), result=results[key(status)];
      if(!expectedCase)throw Error(at+'Enter a test case ID from the Business UAT sheet for this delivery.');
      if(seen.has(id))throw Error(at+'Test case '+expectedCase.testCase+' appears more than once.');
      if(!Object.values(results).includes(result))throw Error(at+'Use Passed, Failed, Blocked, or Not run in the Result column.');
      if(Object.values(details).some(function(value){return value.length>1500;}))throw Error(at+'Keep each response field to 1,500 characters or fewer.');
      if(entries.length>=500)throw Error('Upload up to 500 completed rows at a time.');
      seen.add(id);
      entries.push(Object.assign({id:expectedCase.testCase,requirement:expectedCase.requirement,scenario:expectedCase.scenario,expected:expectedCase.expected,result:result},details));
    });
    if(!entries.length)throw Error('Enter a result for at least one test case before uploading.');
    return entries;
  }
  function clean(value){return String(value ?? '').trim();}
  function key(value){return clean(value).toLowerCase().replace(/[^a-z0-9]/g,'');}
  async function read(file){
    if(!file||!/^.+\.(xlsx|xls|csv)$/i.test(file.name))throw Error('Choose a completed Business UAT sheet in Excel or CSV format.');
    if(!file.size||file.size>limit)throw Error('Choose a non-empty file up to 512 KB.');
    var X=window.XLSX, book;
    try {book=X.read(await file.arrayBuffer(),{type:'array',raw:true,sheetRows:1502});}
    catch(e){throw Error('This file could not be read. Save it as Excel or CSV and try again.');}
    var sheet=book.Sheets[book.SheetNames[0]];
    if(!sheet||!sheet['!ref'])throw Error('This sheet is empty.');
    if(sheet['!fullref'])throw Error('Use a sheet with no more than 1,500 rows.');
    return X.utils.sheet_to_json(sheet,{header:1,raw:false,defval:''});
  }
  function sampleGrid(rows){
    var examples=[
      ['Failed','The observed result differed from the expected behavior.','Review the discrepancy and retest after the fix.'],
      ['Passed','The observed result matched the expected behavior.',''],
      ['Blocked','The test data needed to complete this case was unavailable.','Prepare the test data and try again.']
    ];
    return [['testCase','result','actual','notes','tester']].concat(rows.slice(0,examples.length).map(function(row,index){
      return [row.testCase].concat(examples[index],['Sample tester']);
    }));
  }
  function save(ctx,name,grid,basis,options){
    if(!canWrite(ctx))throw Error('You need permission to record UAT responses for this project.');
    var current=source(ctx.sys);
    if(!current||current.key!==basis)throw Error('The delivery changed while the file was being uploaded. Check the Business UAT sheet and try again.');
    if(options?.sample){
      var existing=reports(ctx.sys).find(function(report){return report.sample&&report.delivery.key===current.key;});
      if(existing)return existing;
      grid=sampleGrid(current.rows);
    }
    var report={id:U.uid('uat-response'),number:reports(ctx.sys).length+1,file:clean(name).slice(0,180),at:Date.now(),by:ctx.user.id,
      delivery:{key:current.key,at:current.at},entries:parse(grid,current.rows),requests:{}};
    if(options?.sample)report.sample=true;
    (ctx.sys.uatResponses || (ctx.sys.uatResponses=[])).push(report);
    return report;
  }
  function start(ctx,reportId,caseId,type,request,expected){
    if(!canWrite(ctx))throw Error('You need permission to request UAT follow-up work for this project.');
    var sys=ctx.sys, report=reports(sys).find(function(r){return r.id===reportId;}), row=report?.entries.find(function(r){return r.id===caseId;});
    if(!row||row.result==='Not run')throw Error('Select a tested case with a recorded result.');
    if(report.requests[row.id])return report.requests[row.id];
    if(type!=='change'&&type!=='bug')throw Error('Choose Bug or Change request.');
    request=clean(request);expected=clean(expected);
    if(!request||!expected||request.length>1500||expected.length>1500)throw Error('Describe the requested work and expected result in up to 1,500 characters each.');
    var RM=A.requirementsModel, label=type==='bug'?'UAT bug':'UAT change request';
    if(report.sample)label='Sample '+label;
    RM.ensureVersion(sys);
    A.lifecycle.invalidate(sys,'requirements',label+' from '+row.id);
    var draft=RM.ensure(sys), id=RM.nextId(sys), origin={reportId:report.id,number:report.number,caseId:row.id,type:type};
    if(report.sample)origin.sample=true;
    draft.items.push({id:id,title:label+' · '+row.id,statement:request,acceptance:expected,flowStage:'uat',type:'Functional',priority:type==='bug'?'Must':'Should',
      status:'drafted',pendingReview:true,review:null,exclusions:[],dependencies:row.requirement?[row.requirement]:[],cites:[],notes:[],sourceRefs:[],ownerId:ctx.user.id,
      origin:'uat-response',uatOrigin:origin,businessReason:(report.sample?'Sample UAT result for ':'Reported in business UAT for ')+row.id+' ('+row.result+').',
    });
    var version=RM.saveVersion(sys,ctx.user.id,label+' from '+row.id,{refresh:true});
    RM.artifact(sys,{status:'draft',version:version.number,updatedAt:Date.now()});
    var followUp={type:type,requirementId:id,requirementsVersion:version.number,by:ctx.user.id,at:Date.now()};
    report.requests[row.id]=followUp;
    return followUp;
  }
  A.uatResponses={reports:reports,canWrite:canWrite,source:source,recorded:recorded,read:read,parse:parse,save:save,start:start};
})();
