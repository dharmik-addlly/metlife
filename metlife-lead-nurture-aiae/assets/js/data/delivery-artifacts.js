/* Export real available sources, documents and scoped execution evidence as a ZIP. */
(function(){
 'use strict';var A=window.AIAE;
 function safe(value){return JSON.parse(JSON.stringify(value,function(key,val){return /^(password|secret|token|privateKey|personalAccessToken|pat|accessToken|refreshToken|apiKey|clientSecret)$/i.test(key)&&typeof val==='string'?undefined:val;}));}
 function uatCSV(rows){var keys=['requirement','scenario','testCase','preconditions','steps','inputs','expected','actual','result','tester','testedAt','notes'];function cell(v){var s=String(v==null?'':v);if(/^[=+@-]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}return '\uFEFF'+[keys.map(cell).join(',')].concat(rows.map(function(row){return keys.map(function(k){return cell(row[k]);}).join(',');})).join('\r\n');}
 function markdown(title,content){return '# '+title+'\n\n'+content+'\n';}
 var excelType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
 function workbook(sheets){
  var X=window.XLSX;
  if(!X)throw Error('Excel export could not load. Refresh the page and try again.');
  var book=X.utils.book_new();
  sheets.forEach(function(sheet){X.utils.book_append_sheet(book,X.utils.aoa_to_sheet(sheet.rows),sheet.name.replace(/[\[\]:*?\/\\]/g,'_').slice(0,31)||'Table',true);});
  return new Uint8Array(X.write(book,{bookType:'xlsx',type:'array'}));
 }
 function cell(value){return value!=null&&typeof value==='object'?JSON.stringify(value):value;}
 function tableRows(rows,columns){
  return [columns].concat(rows.map(function(row){return columns.map(function(key){return cell(row[key]);});}));
 }
 function dataWorkbook(sys,dataset){
  if(!dataset)throw Error('The test dataset is unavailable.');
  var schema=A.syntheticData.schema(sys),tables=dataset.tables||{};
  var names=Object.keys(tables);
  if(!names.length)throw Error('The test dataset has no tables.');
  return workbook(names.map(function(name){
   var table=schema&&schema.tables.find(function(t){return t.id===name;}),rows=tables[name];
   var fields=new Set(table?table.fields.map(function(f){return f.id;}):[]);
   rows.forEach(function(row){Object.keys(row).forEach(function(key){fields.add(key);});});
   return {name:name,rows:tableRows(rows,Array.from(fields))};
  }));
 }
 function evidenceWorkbook(sys){
  var demo=A.deliveryBuild.sample(sys),run=A.deliveryBuild.current(sys),final=demo?demo.final:sys.deliveryFinal;
  if(!final||final.status==='running'||!run)throw Error('The test evidence is unavailable.');
  var detail=['id','name','status','duration','message','taskId','requirements'];
  var checks=final.results.map(function(check,i){
   var task=run.tasks.find(function(t){return t.id===check.taskId;});
   return Object.assign({},check,{id:'REG-'+String(i+1).padStart(3,'0'),requirements:task?(task.reqs||[]).join(', '):''});
  });
  var taskChecks=[];
  run.tasks.forEach(function(task){task.checks.forEach(function(check,i){taskChecks.push(Object.assign({},check,{id:task.id+'-'+String(i+1).padStart(2,'0'),taskId:task.id,requirements:(task.reqs||[]).join(', ')}));});});
  function date(value){return value?new Date(value).toISOString():'';}
  return workbook([
   {name:'Execution summary',rows:[['Field','Value'],['Project',A.util.displayText(sys.name)],['Scope',demo?'Sample tour':'Browser prototype'],['Build',run.id],['Source hash',run.sourceHash],['Result',final.status],['Started (UTC)',date(final.startedAt)],['Finished (UTC)',date(final.finishedAt)],['Execution error',final.error||''],['Production CI','Not run'],['Business UAT','Not run']]},
   {name:'Final regression',rows:tableRows(checks,detail)},
   {name:'Build task checks',rows:tableRows(taskChecks,detail)},
   {name:'Business UAT cases',rows:tableRows(A.workflow.handover(sys).businessUat,['testCase','requirement','scenario','preconditions','steps','inputs','expected','actual','result','tester','testedAt','notes'])}
  ]);
 }
 function documentText(value,depth){
  if(value==null)return '—';
  if(Array.isArray(value))return value.length?value.map(function(item){return '- '+documentText(item,depth+1).replace(/\n/g,'\n  ');}).join('\n'):'—';
  if(typeof value!=='object')return A.util.displayText(value);
  return Object.keys(value).map(function(key){
   var label=key.replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/[_-]/g,' ');
   var content=documentText(value[key],depth+1);
   return depth===0?'## '+label+'\n\n'+content:'**'+label+'**'+(/\n/.test(content)?'\n\n':': ')+content;
  }).join('\n\n');
 }
 function documents(sys,pack){
  pack=pack||safe(A.workflow.handover(sys));
  var design=pack.architecture&&pack.architecture.content||A.content(sys,'design'),out={};
  function add(name,title,content){out['documents/'+name+'.md']={title:title,content:markdown(title,content),encoding:'utf8',type:'text/markdown;charset=utf-8'};}
  add('context','Context package',documentText(pack.context,0));
  add('requirements','Requirements',(pack.requirements||[]).map(function(r){
   return '## '+r.id+' · '+A.util.displayText(r.title)+'\n\n'+A.util.displayText(r.statement||'')+'\n\n'+documentText({businessRules:r.rules||r.businessRules,acceptanceCriteria:r.acceptance||r.acceptanceCriteria,priority:r.priority,status:r.status},1);
  }).join('\n\n'));
  add('solution-design','Solution design',documentText(pack.architecture,0));
  add('er-model','ER model',documentText(pack.erModel,0));
  add('implementation-plan','Build Plan',documentText(pack.plan,0));
  add('prototype-specification','Prototype specification',documentText(pack.prototype,0));
  add('approvals','Approval records',documentText(pack.approvals,0));
  add('setup-and-operating-notes','Setup, operating notes and known limitations',[
   '## Preview the prototype\nUnzip the complete pack. Serve the prototype folder locally and open index.html. This demo uses sample data and does not connect to MetLife sign-in or live integrations.',
   '## Review and operate\nUse the approved Build Plan and approval record to confirm the version being handed over. Review application test evidence and record business test results in the Business UAT sheet. Keep that sheet with the release records.',
   '## Known limitations\nThe recorded checks cover the browser prototype. The separate reference application, production CI, external integrations, security scans and business UAT are not verified by those checks. Follow the target environment and release instructions agreed with MetLife before any deployment.'
  ].join('\n\n'));
  ['ai','infrastructure'].forEach(function(kind){
   out['documents/'+kind+'-architecture.svg']={title:kind==='ai'?'AI architecture diagram':'Infrastructure diagram',content:A.widgets.architecture.toSvg(kind,design,sys),encoding:'utf8',type:'image/svg+xml'};
  });
  return out;
 }
 function documentZip(sys){
  var archive=new window.JSZip(),items=documents(sys);
  Object.keys(items).forEach(function(path){archive.file(path,items[path].content);});
  return archive.generateAsync({type:'blob',compression:'DEFLATE'});
 }
 function files(sys,catalog){var pack=safe(A.workflow.handover(sys)),run=A.deliveryBuild.current(sys),out={},json=function(path,value){out[path]={content:JSON.stringify(value,null,2),encoding:'utf8'};};
  // Approved ER fixtures are artifacts, not connection credentials; retain every schema column and row.
  var demo=A.deliveryBuild.sample(sys);pack.testData=A.util.clone(demo?demo.dataset:A.syntheticData.current(sys));if(demo)pack.plan=A.util.clone(demo.plan);
  catalog.files.forEach(function(f){out[(f.kind==='reference-source'?'reference-application/':'')+f.path]={content:f.content,encoding:f.encoding};});
  if(run)Object.keys(run.files).forEach(function(path){out[path]={content:run.files[path],encoding:'utf8'};});
  out['README.md']={encoding:'utf8',content:markdown(A.util.displayText(sys.name),'This pack contains the available source code, project documents, approved data, interactive prototype, browser-prototype test evidence and a Business UAT sheet.\n\n## Execution scope\nBrowser-prototype checks ran against prototype-runtime/domain.js and prototype-runtime/checks.js. The React/Python application in reference-application/frontend/ and reference-application/backend/ is the supplied reference source; it was not generated or executed by these browser checks. These automated checks exclude production CI, external integrations, security scans and business UAT. Consult evidence/coverage.json.\n\n## Source and startup\nprototype/ contains the current UI; prototype-runtime/ contains the executed domain and task checks. reference-application/frontend/ and reference-application/backend/ contain the earlier application as reference, not a newly generated project implementation.\nRun the frontend using its package.json scripts after installing its locked dependencies. Set up the backend using pyproject.toml/uv.lock and its configuration instructions. Credentials and .env files are excluded.\n\n## Interactive prototype\nFrom prototype/, run python3 -m http.server 8000 and open index.html. It uses sample data and does not authenticate against MetLife.\n\n## Repository\nTarget branch: development. repository.json records any available repository references; this export does not create a remote repository or commit.\n\n## Business UAT\nComplete business-uat.csv after testing. Upload it in Business Sign-Off to review the results and sign off. This archive contains the blank template.')};
  out['business-uat.csv']={encoding:'utf8',content:uatCSV(pack.businessUat)};
  var design=pack.architecture&&pack.architecture.content||A.content(sys,'design');
  ['ai','infrastructure'].forEach(function(kind){json('project/'+kind+'-architecture.json',A.widgets.architecture.layout(kind,design,sys,true));});
  Object.assign(out,documents(sys,pack));
  json('source-status.json',{projectId:sys.id,implementedScope:'Interactive browser prototype',executedSource:'prototype-runtime/',currentPrototype:'prototype/',referenceApplication:'reference-application/',currentArchitecture:'project/ai-architecture.json',approvedDesignSnapshot:'project/solution-design.json',referenceApplicationGeneratedForProject:false,referenceApplicationExecuted:false,liveModelsConnected:false,externalServicesConnected:false});
  json('project/context.json',pack.context);json('project/requirements.json',pack.requirements);json('project/solution-design.json',pack.architecture);json('project/er-model.json',pack.erModel);json('project/test-data.json',pack.testData);json('project/implementation-plan.json',pack.plan);json('project/prototype-specification.json',pack.prototype);json('project/approvals.json',pack.approvals);
  json('documents/source-register.json',(pack.context&&pack.context.sources||[]).map(function(s){return {name:s.name||s.label,id:s.id,originalFileIncluded:false,availability:'Recorded source metadata; original uploaded bytes are not stored in this prototype.'};}));
  json('evidence/task-checks.json',run);json('evidence/final-regression.json',sys.deliveryFinal||null);json('evidence/coverage.json',{scope:'browser-prototype',executedSourceFiles:run?Object.keys(run.files):[],referenceSourceExecuted:false,productionCI:'not-run',externalIntegrations:'not-run',securityScans:'not-run',approvedBusinessCases:pack.businessUat.map(function(r){return {id:r.testCase,status:'not-run'};}),businessUat:'not-run'});
  var repo=sys.repo||{};json('repository.json',{url:repo.url||repo.repositoryUrl||repo.remoteUrl||null,name:repo.name||null,targetBranch:'development',remoteCommit:null,sourceBundleRevision:catalog.revision,scope:'Local export; no remote repository was written.'});
  var snapshot=safe(sys),store=A.store.get(),seed={schema:store.schema,seedVersion:store.seedVersion,seededAt:Date.now(),updatedAt:Date.now(),session:{signedIn:true,userId:A.store.get().session.userId,workspaceId:sys.workspaceId,activeSystem:sys.id},systems:{},notifications:[]};snapshot.syntheticData=A.util.clone(sys.syntheticData);delete snapshot.build;delete snapshot.deliveryFinal;delete snapshot.uatResponses;seed.systems[sys.id]=snapshot;
  out['prototype/project-state.js']={encoding:'utf8',content:'/* Exported sample project state; no credentials. */\nlocalStorage.setItem('+JSON.stringify(A.store.key)+','+JSON.stringify(JSON.stringify(seed))+');\nif(!location.search)location.replace("index.html?sys="+encodeURIComponent('+JSON.stringify(sys.id)+')+"&experience=template&embed=1");\n'};
  if(out['prototype/index.html'])out['prototype/index.html'].content=out['prototype/index.html'].content.replace('<script src="assets/js/load.js','<script src="project-state.js"></script>\n<script src="assets/js/load.js');
  return out;
 }
 function handoverAvailable(sys){
  if(A.preview)return A.deliveryBuild.finalPassed(sys);
  return A.prototypeApprovalsOpen?A.workflow.handoverReady(sys):A.deliveryBuild.finalPassed(sys)&&sys.gates.uatRelease.status==='approved';
 }
 async function zip(sys,kind){
  if(kind&&kind!=='prototype'&&kind!=='code')throw Error('Unknown source archive.');
  var sample=A.preview;
  if(sample&&!kind)throw Error('Sample tour artifacts cannot be exported as saved execution evidence.');
  if(!handoverAvailable(sys))throw Error('Prepare the current final test evidence first.');
  var projectId=sys.id;
  function basis(project){return JSON.stringify({run:A.deliveryBuild.current(project),final:project.deliveryFinal,approval:project.gates.uatRelease});}
  var stamp=sample?null:basis(sys);
  function assertCurrent(){
   if(sample)return;
   var live=A.store.sys(projectId);
   if(!live||!handoverAvailable(live)||basis(live)!==stamp)throw Error('Source, inputs or evidence changed while packaging. Review the current evidence before exporting.');
  }
  var catalog=await A.deliveryCode.sources(),items=files(sys,catalog),archive=new window.JSZip(),manifest=[];
  for(var path of Object.keys(items)){
   if(kind==='prototype'&&!path.startsWith('prototype/'))continue;
   if(kind==='code'&&!/^(prototype\/|prototype-runtime\/|reference-application\/|source-status\.json$)/.test(path))continue;
   var item=items[path];
   archive.file(path,item.content,{base64:item.encoding==='base64'});
   manifest.push({path:path,hash:await A.deliveryBuild.hash(item.content),encoding:item.encoding});
  }
  if(!kind&&window.XLSX){
   for(var report of [['data/test-data.xlsx',dataWorkbook(sys,A.syntheticData.current(sys))],['evidence/test-evidence.xlsx',evidenceWorkbook(sys)]]){
    archive.file(report[0],report[1]);
    manifest.push({path:report[0],hash:await A.deliveryBuild.hash(report[1]),encoding:'binary'});
   }
  }
  archive.file('manifest.json',JSON.stringify({project:sys.id,generatedAt:Date.now(),sourceHash:A.deliveryBuild.current(sys).sourceHash,scope:sample?'tour-sample':'browser-prototype',hashEncoding:'SHA-256 of UTF-8 text, base64 text or raw binary, as indicated per file',files:manifest},null,2));
  assertCurrent();
  var blob=await archive.generateAsync({type:'blob',compression:'DEFLATE',compressionOptions:{level:4}});
  assertCurrent();
  return blob;
 }
 function download(name,value,type){var url=URL.createObjectURL(value instanceof Blob?value:new Blob([value],{type:type||'application/json'})),link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
 A.deliveryArtifacts={safe:safe,files:files,documents:documents,documentZip:documentZip,dataWorkbook:dataWorkbook,evidenceWorkbook:evidenceWorkbook,excelType:excelType,handoverAvailable:handoverAvailable,zip:zip,download:download,uatCSV:uatCSV};
})();
