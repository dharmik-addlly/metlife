/* Export real available sources, documents and scoped execution evidence as a ZIP. */
(function(){
 'use strict';var A=window.AIAE;
 function safe(value){return JSON.parse(JSON.stringify(value,function(key,val){return /^(password|secret|token|privateKey|personalAccessToken|pat|accessToken|refreshToken|apiKey|clientSecret)$/i.test(key)&&typeof val==='string'?undefined:val;}));}
 function uatCSV(rows){var keys=['requirement','scenario','testCase','preconditions','steps','inputs','expected','actual','result','tester','testedAt','notes'];function cell(v){var s=String(v==null?'':v);if(/^[=+@-]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}return '\uFEFF'+[keys.map(cell).join(',')].concat(rows.map(function(row){return keys.map(function(k){return cell(row[k]);}).join(',');})).join('\r\n');}
 function markdown(title,content){return '# '+title+'\n\n'+content+'\n';}
 function files(sys,catalog){var pack=safe(A.workflow.handover(sys)),run=A.deliveryBuild.current(sys),out={},json=function(path,value){out[path]={content:JSON.stringify(value,null,2),encoding:'utf8'};};
  // Approved ER fixtures are artifacts, not connection credentials; retain every schema column and row.
  var demo=A.deliveryBuild.sample(sys);pack.testData=A.util.clone(demo?demo.dataset:A.syntheticData.current(sys));if(demo)pack.plan=A.util.clone(demo.plan);
  catalog.files.forEach(function(f){out[(f.kind==='reference-source'?'reference-application/':'')+f.path]={content:f.content,encoding:f.encoding};});
  if(run)Object.keys(run.files).forEach(function(path){out[path]={content:run.files[path],encoding:'utf8'};});
  out['README.md']={encoding:'utf8',content:markdown(sys.name,'This pack contains the available source code, project documents, approved data, interactive prototype, browser-prototype test evidence and a Business UAT sheet.\n\n## Execution scope\nBrowser-prototype checks ran against prototype-runtime/domain.js and prototype-runtime/checks.js. The React/Python application in reference-application/frontend/ and reference-application/backend/ is the supplied Japan reference source; it was not generated or executed by these browser checks. Production CI, external integrations, security scans and business UAT remain unexecuted. Consult evidence/coverage.json.\n\n## Source and startup\nprototype/ contains the current Japan UI; prototype-runtime/ contains the executed domain and task checks. reference-application/frontend/ and reference-application/backend/ contain the earlier Japan application as reference, not a newly generated project implementation.\nRun the frontend using its package.json scripts after installing its locked dependencies. Set up the backend using pyproject.toml/uv.lock and its configuration instructions. Credentials and .env files are excluded.\n\n## Interactive prototype\nFrom prototype/, run python3 -m http.server 8000 and open index.html. It uses sample data and does not authenticate against MetLife.\n\n## Repository\nTarget branch: development. repository.json records any available repository references; this export does not create a remote repository or commit.\n\n## Business UAT\nFill in actual results and sign-off in business-uat.csv after testing; those fields are deliberately blank.')};
  out['business-uat.csv']={encoding:'utf8',content:uatCSV(pack.businessUat)};
  var design=pack.architecture&&pack.architecture.content||A.content(sys,'design');
  ['ai','infrastructure'].forEach(function(kind){json('project/'+kind+'-architecture.json',A.widgets.architecture.layout(kind,design,sys,true));out['documents/japan-'+kind+'-architecture.svg']={encoding:'utf8',content:A.widgets.architecture.toSvg(kind,design,sys)};});
  json('source-status.json',{projectId:sys.id,implementedScope:'Interactive browser prototype',executedSource:'prototype-runtime/',currentPrototype:'prototype/',referenceApplication:'reference-application/',currentArchitecture:'project/ai-architecture.json',approvedDesignSnapshot:'project/solution-design.json',referenceApplicationGeneratedForProject:false,referenceApplicationExecuted:false,liveModelsConnected:false,externalServicesConnected:false});
  json('project/context.json',pack.context);json('project/requirements.json',pack.requirements);json('project/solution-design.json',pack.architecture);json('project/er-model.json',pack.erModel);json('project/test-data.json',pack.testData);json('project/implementation-plan.json',pack.plan);json('project/prototype-specification.json',pack.prototype);json('project/approvals.json',pack.approvals);
  out['documents/requirements.md']={encoding:'utf8',content:markdown('Requirements',(pack.requirements||[]).map(function(r){return '## '+r.id+' · '+r.title+'\n\n'+(r.statement||'')+'\n\nAcceptance: '+(r.acceptance||'');}).join('\n\n'))};
  out['documents/implementation-plan.md']={encoding:'utf8',content:markdown('Implementation Plan',(pack.plan&&pack.plan.tasks||[]).map(function(t){var d=t.implementation||{};return '## '+t.id+' · '+t.title+'\n\n'+(d.scope||t.description||t.detail||'')+'\n\n'+(d.steps||[]).map(function(s,i){return (i+1)+'. '+s;}).join('\n')+'\n\nLibraries: '+(d.libraries||[]).map(function(l){return l.name;}).join(', ');}).join('\n\n'))};
  json('documents/source-register.json',(pack.context&&pack.context.sources||[]).map(function(s){return {name:s.name||s.label,id:s.id,originalFileIncluded:false,availability:'Recorded source metadata; original uploaded bytes are not stored in this prototype.'};}));
  json('evidence/task-checks.json',run);json('evidence/final-regression.json',sys.deliveryFinal||null);json('evidence/coverage.json',{scope:'browser-prototype',executedSourceFiles:run?Object.keys(run.files):[],referenceSourceExecuted:false,productionCI:'not-run',externalIntegrations:'not-run',securityScans:'not-run',approvedBusinessCases:pack.businessUat.map(function(r){return {id:r.testCase,status:'not-run'};}),businessUat:'not-run'});
  var repo=sys.repo||{};json('repository.json',{url:repo.url||repo.repositoryUrl||repo.remoteUrl||null,name:repo.name||null,targetBranch:'development',remoteCommit:null,sourceBundleRevision:catalog.revision,scope:'Local export; no remote repository was written.'});
  var snapshot=safe(sys),store=A.store.get(),seed={schema:store.schema,seedVersion:store.seedVersion,seededAt:Date.now(),updatedAt:Date.now(),session:{signedIn:true,userId:A.store.get().session.userId,workspaceId:sys.workspaceId,activeSystem:sys.id},systems:{},notifications:[]};snapshot.syntheticData=A.util.clone(sys.syntheticData);delete snapshot.build;delete snapshot.deliveryFinal;seed.systems[sys.id]=snapshot;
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
  archive.file('manifest.json',JSON.stringify({project:sys.id,generatedAt:Date.now(),sourceHash:A.deliveryBuild.current(sys).sourceHash,scope:sample?'tour-sample':'browser-prototype',hashEncoding:'SHA-256 of stored UTF-8 or base64 content, as indicated per file',files:manifest},null,2));
  assertCurrent();
  var blob=await archive.generateAsync({type:'blob',compression:'DEFLATE',compressionOptions:{level:4}});
  assertCurrent();
  return blob;
 }
 function download(name,value,type){var url=URL.createObjectURL(value instanceof Blob?value:new Blob([value],{type:type||'application/json'})),link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
 A.deliveryArtifacts={safe:safe,files:files,handoverAvailable:handoverAvailable,zip:zip,download:download,uatCSV:uatCSV};
})();
