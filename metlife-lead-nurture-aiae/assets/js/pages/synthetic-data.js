(function(){
  'use strict';
  var A=window.AIAE,h=A.util.html,raw=A.util.raw,S=A.syntheticData,page={sys:null};
  function reset(ctx){if(page.sys!==ctx.sys.id)page={sys:ctx.sys.id,table:null,mode:null,error:null,preparing:false,attempted:null,offset:0,size:10};}
  function selected(ctx){var s=S.schema(ctx.sys);return s&&s.tables.find(function(t){return t.id===page.table;})||s&&s.tables[0];}
  function mutate(ctx,label,fn){var result;ctx.store.commit(label,function(state){result=fn(state.systems[ctx.sys.id]);});page.error=result&&!result.ok?result.reason:null;ctx.rerender();return result;}
  function prepare(sys,fn){var result=fn(sys);if(result.ok)S.validate(sys);return result;}
  function render(ctx){
    reset(ctx);var schema=S.schema(ctx.sys),v=S.current(ctx.sys)||S.preview(ctx.sys),table=selected(ctx),check=ctx.sys.syntheticData&&ctx.sys.syntheticData.validation,approved=!!(A.preview&&ctx.sys.gates.synthetic.sample&&ctx.sys.gates.synthetic.status==='approved')||S.currentApproval(ctx.sys),ready=S.ready(ctx.sys),mode=page.mode||(A.preview&&ctx.params.source==='uploaded'?'uploaded':null)||(v&&v.origin)||'generated';
    if(A.preview&&mode==='uploaded'&&page.sampleUpload)v=page.sampleUpload;
    var awaitingUpload=mode==='uploaded'&&(!v||v.origin!=='uploaded');
    if(awaitingUpload)v=null;
    var fresh=!!(v&&v.basis===S.basis(ctx.sys)&&check&&check.version===v.id&&check.signature===S.signature(v)),mine=ctx.user&&A.canApproveAs(ctx.user.id,S.reviewers(ctx.sys));
    var rows=v&&table&&v.tables[table.id]||[],count=v?Object.keys(v.tables).reduce(function(n,id){return n+v.tables[id].length;},0):0;
    page.offset=Math.min(page.offset||0,Math.max(0,Math.ceil(rows.length/(page.size||10))-1)*(page.size||10));
    var start=page.offset||0,end=Math.min(start+(page.size||10),rows.length);
    var readinessHelp='Approve the ER model, Test Cases and Interactive preview first.';
    var approvalReason=!mine?'Sign in with approval access to review this dataset.':!v?'Generate or upload a dataset first.':null;
    if(!approvalReason&&!A.prototypeApprovalsOpen){
      if(!ready)approvalReason=readinessHelp;
      else if(!fresh||!check.ok)approvalReason='Refresh the dataset and resolve its validation errors first.';
    }
    return h`<div class="wf-page sd-page"><header class="wf-heading"><div><h1 id="s-page-title">Synthetic Test Data</h1></div>${mode==='generated'&&v?ctx.ui.button({label:'Download dataset',variant:'secondary',action:'sd-download'}):''}</header>
      ${!ready&&!A.preview?h`<div class="wf-notice">Approve the ER model, Test Cases and Interactive preview to prepare test data.</div>`:''}
      ${page.error?h`<p class="wf-error" role="alert">${page.error}</p>`:''}
      <fieldset class="sd-sources"><legend class="sr-only">Choose your test data</legend>
        <label class="sd-source"><input type="radio" name="sd-source" value="generated" data-action="sd-source"${raw(mode==='generated'?' checked':'')}><span class="sd-source-icon">${ctx.ui.icon('sparkles',{size:22})}</span><span><strong>AIAE generated</strong><small>50 records per business table · 4 for auth and reference tables</small></span></label>
        <label class="sd-source"><input type="radio" name="sd-source" value="uploaded" data-action="sd-source"${raw(mode==='uploaded'?' checked':'')}><span class="sd-source-icon">${ctx.ui.icon('upload',{size:22})}</span><span><strong>Upload and use existing</strong><small>Excel (.xlsx, .xls), CSV and JSON</small></span></label>
      </fieldset>
      ${mode==='uploaded'?h`<section class="wf-card" data-tour="synthetic-upload"><header class="wf-card-head"><div><h2>Upload and use existing</h2><p>Use ER table and column names. Records are checked automatically after upload. Uploaded and generated datasets are separate. AIAE does not fill in missing rows or combine them.</p></div></header><div class="wf-upload"><label for="sd-upload-table">Table for a CSV or JSON array</label><select class="c-select" id="sd-upload-table" data-action="sd-table">${schema?schema.tables.map(function(t){return h`<option value="${t.id}"${raw(table&&t.id===table.id?' selected':'')}>${t.label}</option>`;}):''}</select><div class="sd-preview-actions">${ctx.ui.button({label:'Upload file',icon:'upload',variant:'primary',action:'sd-upload-file',disabled:!ready||A.preview,disabledReason:A.preview?'Open saved work to change the dataset.':readinessHelp})}${ctx.ui.button({label:'Use sample data',variant:'secondary',action:'sd-use-sample',disabled:!table||(!A.preview&&!ready)})}</div><input hidden type="file" accept=".xlsx,.xls,.csv,.json" id="sd-upload" aria-label="Upload existing test data" aria-describedby="sd-file-help"><p id="sd-file-help">Supported formats: Excel (.xlsx, .xls), CSV and JSON. Use one worksheet per ER table, named after the table, or upload a single sheet for the selected table. Maximum 2 MB.</p></div></section>`:''}
      ${(v||awaitingUpload)&&table?h`<section class="wf-card sd-preview" data-tour="synthetic-preview"><header class="wf-card-head"><div><div class="sd-dataset-meta"><span class="wf-badge">${mode==='uploaded'||v.origin==='uploaded'?'Uploaded data':'AIAE generated'}</span>${v?h`<span>Version ${v.id} · ${count} records</span>`:''}${fresh&&check.ok?h`<span class="sd-valid">${ctx.ui.icon('check-circle',{size:16})} ER checks passed</span>`:''}</div><h2>Data preview</h2><p>Choose a table to preview. The number in parentheses is the record count for that table.</p><p>${rows.length} records in ${table.label} · Rows ${rows.length?start+1:0}–${end}</p></div><div class="sd-preview-actions">${mode==='generated'?ctx.ui.button({label:'Regenerate',variant:'secondary',action:'sd-generate',disabled:!ready||A.preview,disabledReason:A.preview?'Open saved work to change the dataset.':readinessHelp}):''}<select class="c-select wf-table-picker" aria-label="Preview ER table" data-action="sd-table">${schema.tables.map(function(t){return h`<option value="${t.id}"${raw(t.id===table.id?' selected':'')}>${t.label} (${v&&v.tables[t.id]?v.tables[t.id].length:0})</option>`;})}</select></div></header><div class="wf-table-wrap" tabindex="0" role="region" aria-label="${table.label} data preview"><table class="c-table"><caption class="sr-only">${table.label} · rows ${rows.length?start+1:0}–${end}</caption><thead><tr><th scope="col">Row</th>${table.fields.map(function(f){return h`<th scope="col">${f.id}</th>`;})}</tr></thead><tbody>${rows.slice(start,end).map(function(row,index){return h`<tr id="sd-row-${start+index+1}"><th scope="row">${start+index+1}</th>${table.fields.map(function(f){return h`<td>${row&&row[f.id]===undefined?'—':typeof(row&&row[f.id])==='object'?JSON.stringify(row[f.id]):String(row&&row[f.id])}</td>`;})}</tr>`;})}</tbody></table>${!rows.length?h`<p class="wf-empty">No records uploaded for this table yet.</p>`:''}</div><footer class="sd-pagination"><span role="status">${rows.length?start+1:0}–${end} of ${rows.length} records</span><div><label>Rows <select class="c-select" data-action="sd-page-size">${[10,25,50].map(function(n){return h`<option value="${n}"${raw(n===(page.size||10)?' selected':'')}>${n}</option>`;})}</select></label>${ctx.ui.button({label:'Previous',variant:'secondary',size:'sm',action:'sd-page',data:{offset:Math.max(0,start-(page.size||10))},disabled:start===0})}${ctx.ui.button({label:'Next',variant:'secondary',size:'sm',action:'sd-page',data:{offset:end},disabled:end>=rows.length})}</div></footer></section>`:mode==='generated'?h`<section class="wf-card wf-empty sd-generating" role="status">${ready&&!page.error?h`<span class="c-spinner" aria-hidden="true"></span><h2>Generating data from your ER diagram</h2>`:h`<h2>Your generated data will appear here</h2>`}<p>Table columns, keys and relationships follow the ER model.</p></section>`:''}
      ${v&&check&&(!fresh||!check.ok)?h`<section class="wf-card wf-validation" role="status"><h2>${!fresh?'Dataset needs refreshing':'Check the uploaded records'}</h2><p>${!fresh?'The ER model or prototype has changed. Generate or upload data for the current version.':'Correct these records and upload the table again.'}</p>${check.errors.length?h`<ul>${check.errors.slice(0,20).map(function(e){return h`<li><strong>${e.table}${e.row?' · row '+e.row:''}</strong>: ${e.message}${e.row?ctx.ui.button({label:'View row '+e.row,variant:'tertiary',size:'sm',action:'sd-error-row',data:{table:e.table,row:e.row}}):''}</li>`;})}</ul>`:''}</section>`:''}
      ${(!approved||awaitingUpload)?h`<footer class="wf-decision c-review-footer" data-tour="synthetic-decision"><div class="c-review-footer__actions">${ctx.ui.button({label:'Request changes',variant:'secondary',action:'sd-request-changes'})}${ctx.ui.button({label:'Approve',variant:'approve',action:'sd-approve',disabled:!!approvalReason,disabledReason:approvalReason})}</div></footer>`:h`<footer class="wf-decision c-review-footer" data-tour="synthetic-decision">${ctx.ui.statusChip({label:'Dataset approved',tone:'success',icon:'check-circle'})}</footer>`}</div>`;
  }
  function mount(ctx){
    reset(ctx);if(A.preview||!ctx.user||!S.ready(ctx.sys)||page.preparing)return;
    var v=S.current(ctx.sys),check=ctx.sys.syntheticData&&ctx.sys.syntheticData.validation;
    if(!v&&page.mode==='uploaded'||v&&(v.basis!==S.basis(ctx.sys)||check&&check.version===v.id&&check.signature===S.signature(v)))return;
    var basis=S.basis(ctx.sys)+'|'+(v?S.signature(v):'new');if(page.attempted===basis)return;
    page.attempted=basis;page.preparing=true;
    setTimeout(function(){try{var current=A.ctx();if(current.pageKey!=='synthetic-data'||current.sys.id!==ctx.sys.id||!S.current(current.sys)&&page.mode==='uploaded')return;mutate(current,'Prepare ER test data',function(sys){return S.current(sys)?S.validate(sys):prepare(sys,function(s){return S.generate(s);});});}finally{page.preparing=false;}},0);
  }
  function delay(ms){return new Promise(function(resolve){setTimeout(resolve,ms);});}
  async function upload(ctx,file){
    var table=selected(ctx),session=page;
    if(session.uploading||!table||(A.preview?!!file:!S.ready(ctx.sys)))return;
    session.uploading=true;
    var dialog=ctx.ui.modal.open({
      title:file?'Uploading test data':'Loading sample data',
      description:file?file.name:'Sample records for your ER tables',
      size:'sm',form:false,dismissible:false,maximizable:false,
      body:h`<div data-upload-progress>${ctx.ui.progressBar(0,{showLabel:true,label:'Preparing records'})}</div>`
    });
    function progress(percent,label){
      dialog.el.querySelector('[data-upload-progress]').innerHTML=String(ctx.ui.progressBar(percent,{showLabel:true,label:label}));
    }
    function stillHere(){
      var current=A.ctx();
      return page===session&&current.pageKey==='synthetic-data'&&current.sys&&current.sys.id===ctx.sys.id;
    }
    try{
      await delay(220);
      var payload=file?await S.parseUpload(file,ctx.sys,table.id):S.sampleDataset(ctx.sys);
      if(!payload)throw Error('No records are available for this ER model.');
      progress(50,'Checking records');
      await delay(250);
      if(!stillHere())return;
      var tables=Array.isArray(payload)?{[table.id]:payload}:payload.tables||payload;
      var previewTable=Object.hasOwn(tables,table.id)?table.id:Object.keys(tables)[0];
      if(A.preview){
        session.sampleUpload=Object.assign({},payload,{origin:'uploaded'});
      }else{
        var result;
        ctx.store.commit(file?'Use uploaded test data':'Use sample test data',function(state){
          result=prepare(state.systems[ctx.sys.id],function(sys){return S.importRows(sys,payload,table.id,file?undefined:payload.config);});
        });
        if(!result.ok)throw Error(result.reason);
      }
      session.table=previewTable;
      session.offset=0;
      session.error=null;
      progress(100,'Records loaded');
      await delay(300);
    }catch(error){
      session.error=error.message||'The data could not be loaded.';
    }finally{
      dialog.close();
      session.uploading=false;
      if(stillHere()){
        ctx.rerender();
        var target=document.querySelector(session.error?'.wf-error':'.sd-preview');
        if(target){target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:'center'});}
      }
    }
  }
  document.addEventListener('change',function(event){
    if(event.target.id!=='sd-upload')return;
    var file=event.target.files&&event.target.files[0],ctx=A.ctx();
    event.target.value='';
    if(file&&ctx.pageKey==='synthetic-data')upload(ctx,file);
  });
  A.page('synthetic-data',{stage:'synthetic',header:false,compactHead:false,requiresSystem:true,coach:false,views:{data:{stageDescription:function(){return 'Generate data from your ER diagram or use an existing dataset.';},render:render,mount:mount,update:mount}},defaultView:function(){return 'data';},actions:{
    'sd-upload-file':function(){document.getElementById('sd-upload').click();},
    'sd-use-sample':function(ctx){return upload(ctx);},
    'sd-source':function(ctx,el){page.mode=el.value;page.error=null;ctx.rerender();},
    'sd-table':function(ctx,el){page.table=el.value;page.offset=0;ctx.rerender();},
    'sd-page':function(ctx,el){
      page.offset=Number(el.dataset.offset);ctx.rerender();
      var count=document.querySelector('.sd-pagination [role="status"]');
      if(count){count.tabIndex=-1;count.focus({preventScroll:true});}
    },
    'sd-page-size':function(ctx,el){page.size=Number(el.value);page.offset=0;ctx.rerender();},
    'sd-error-row':function(ctx,el){var table=S.schema(ctx.sys).tables.find(function(t){return t.id===el.dataset.table||t.label===el.dataset.table;});if(!table)return;page.table=table.id;page.offset=Math.floor((Number(el.dataset.row)-1)/(page.size||10))*(page.size||10);ctx.rerender();var row=document.getElementById('sd-row-'+el.dataset.row);if(row){row.tabIndex=-1;row.scrollIntoView({block:'center'});row.focus({preventScroll:true});}},
    'sd-generate':function(ctx){page.mode='generated';mutate(ctx,'Generate ER test data',function(sys){return prepare(sys,function(s){return S.generate(s);});});},
    'sd-request-changes':function(ctx){ctx.ui.requestChangesSheet(ctx,'synthetic',{topic:'Synthetic test data',version:(S.current(ctx.sys)||{}).id});},
    'sd-approve':function(ctx){if(A.preview){ctx.ui.advanceAfterApproval(ctx,'synthetic');return;}return ctx.ui.withApprovalLock(ctx,'synthetic',function(){var result=mutate(ctx,'Approve synthetic test data',function(sys){return S.approve(sys,ctx.user.id);});if(result&&result.ok)ctx.ui.advanceAfterApproval(ctx,'synthetic');return result;});},
    'sd-download':function(ctx){var v=S.current(ctx.sys)||S.preview(ctx.sys);if(!v)return;var blob=new Blob([JSON.stringify({erVersion:S.schema(ctx.sys).version,tables:v.tables},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='test-data-v'+v.id+'.json';a.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
  }});
})();
