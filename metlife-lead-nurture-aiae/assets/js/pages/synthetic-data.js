(function(){
  'use strict';
  var A=window.AIAE,h=A.util.html,raw=A.util.raw,S=A.syntheticData,page={sys:null};
  function reset(ctx){if(page.sys!==ctx.sys.id)page={sys:ctx.sys.id,table:null,error:null,preparing:false,attempted:null,offset:0,size:10};}
  function selected(ctx){var s=S.schema(ctx.sys);return s&&s.tables.find(function(t){return t.id===page.table;})||s&&s.tables[0];}
  function mutate(ctx,label,fn){var result;ctx.store.commit(label,function(state){result=fn(state.systems[ctx.sys.id]);});page.error=result&&!result.ok?result.reason:null;ctx.rerender();return result;}
  function prepare(sys,fn){var result=fn(sys);if(result.ok)S.validate(sys);return result;}
  function render(ctx){
    reset(ctx);var schema=S.schema(ctx.sys),v=S.current(ctx.sys)||S.preview(ctx.sys),table=selected(ctx),check=ctx.sys.syntheticData&&ctx.sys.syntheticData.validation,approved=!!(A.preview&&ctx.sys.gates.synthetic.sample&&ctx.sys.gates.synthetic.status==='approved')||S.currentApproval(ctx.sys),ready=S.ready(ctx.sys);
    var fresh=!!(S.basisCurrent(ctx.sys,v)&&check&&check.version===v.id&&check.signature===S.signature(v)),mine=ctx.user&&A.canApproveAs(ctx.user.id,S.reviewers(ctx.sys));
    var rows=v&&table&&v.tables[table.id]||[],count=v?Object.keys(v.tables).reduce(function(n,id){return n+v.tables[id].length;},0):0;
    page.offset=Math.min(page.offset||0,Math.max(0,Math.ceil(rows.length/(page.size||10))-1)*(page.size||10));
    var start=page.offset||0,end=Math.min(start+(page.size||10),rows.length);
    var readinessHelp='Approve the ER diagram, Architecture and Test Cases first.';
    var approvalReason=!mine?'Sign in with approval access to review this dataset.':!v?'Wait for AIAE to generate the dataset.':null;
    if(!approvalReason&&!A.preview&&!ready)approvalReason=readinessHelp;
    if(!approvalReason&&!A.prototypeApprovalsOpen&&(!fresh||!check.ok))approvalReason='Refresh the dataset and resolve its validation errors first.';
    return h`<div class="wf-page sd-page">
      ${!ready&&!A.preview?h`<div class="wf-notice">Approve the ER diagram, Architecture and Test Cases to prepare test data.</div>`:''}
      ${page.error?h`<p class="wf-error" role="alert">${page.error}</p>`:''}
      ${v&&table?h`<section class="wf-card sd-preview" data-tour="synthetic-preview"><header class="wf-card-head"><div><div class="sd-dataset-meta"><span class="wf-badge">${v.origin==='uploaded'?'Uploaded data':'AIAE generated'}</span>${v?h`<span>Version ${v.id} · ${count} records</span>`:''}${fresh&&check.ok?h`<span class="sd-valid">${ctx.ui.icon('check-circle',{size:16})} ER checks passed</span>`:''}</div><h2>Data preview</h2><p>Choose a table to preview. The number in parentheses is the record count for that table.</p><p>${rows.length} records in ${table.label} · Rows ${rows.length?start+1:0}–${end}</p></div><div class="sd-preview-actions">
        <div class="sd-preview-buttons">
          ${v.origin==='generated'?ctx.ui.button({label:'Download dataset',variant:'secondary',action:'sd-download'}):''}
          ${ctx.ui.button({label:'Regenerate',variant:'secondary',action:'sd-generate',disabled:!ready||A.preview,disabledReason:A.preview?'Open saved work to change the dataset.':readinessHelp})}
        </div>
        <select class="c-select wf-table-picker" aria-label="Preview ER table" data-action="sd-table">${schema.tables.map(function(t){return h`<option value="${t.id}"${raw(t.id===table.id?' selected':'')}>${t.label} (${v&&v.tables[t.id]?v.tables[t.id].length:0})</option>`;})}</select></div></header><div class="wf-table-wrap" tabindex="0" role="region" aria-label="${table.label} data preview"><table class="c-table"><caption class="sr-only">${table.label} · rows ${rows.length?start+1:0}–${end}</caption><thead><tr><th scope="col">Row</th>${table.fields.map(function(f){return h`<th scope="col">${f.id}</th>`;})}</tr></thead><tbody>${rows.slice(start,end).map(function(row,index){return h`<tr id="sd-row-${start+index+1}"><th scope="row">${start+index+1}</th>${table.fields.map(function(f){return h`<td>${row&&row[f.id]===undefined?'—':typeof(row&&row[f.id])==='object'?JSON.stringify(row[f.id]):String(row&&row[f.id])}</td>`;})}</tr>`;})}</tbody></table>${!rows.length?h`<p class="wf-empty">No records in this table.</p>`:''}</div><footer class="sd-pagination"><span role="status">${rows.length?start+1:0}–${end} of ${rows.length} records</span><div><label>Rows <select class="c-select" data-action="sd-page-size">${[10,25,50].map(function(n){return h`<option value="${n}"${raw(n===(page.size||10)?' selected':'')}>${n}</option>`;})}</select></label>${ctx.ui.button({label:'Previous',variant:'secondary',size:'sm',action:'sd-page',data:{offset:Math.max(0,start-(page.size||10))},disabled:start===0})}${ctx.ui.button({label:'Next',variant:'secondary',size:'sm',action:'sd-page',data:{offset:end},disabled:end>=rows.length})}</div></footer></section>`:h`<section class="wf-card wf-empty sd-generating" role="status">${ready&&!page.error?h`<span class="c-spinner" aria-hidden="true"></span><h2>Generating data from your ER diagram</h2>`:h`<h2>Your generated data will appear here</h2>`}<p>Table columns, keys and relationships follow the ER model.</p>${ready&&page.error&&!A.preview?ctx.ui.button({label:'Retry generation',variant:'secondary',action:'sd-generate'}):''}</section>`}
      ${v&&check&&(!fresh||!check.ok)?h`<section class="wf-card wf-validation" role="status"><h2>${!fresh?'Dataset needs refreshing':'Dataset validation failed'}</h2><p>${!fresh?'Regenerate test data for the current ER diagram and approved test cases.':'Review the issues below and regenerate the dataset after they are resolved.'}</p>${check.errors.length?h`<ul>${check.errors.slice(0,20).map(function(e){return h`<li><strong>${e.table}${e.row?' · row '+e.row:''}</strong>: ${e.message}${e.row?ctx.ui.button({label:'View row '+e.row,variant:'tertiary',size:'sm',action:'sd-error-row',data:{table:e.table,row:e.row}}):''}</li>`;})}</ul>`:''}</section>`:''}
      ${!approved?h`<footer class="wf-decision c-review-footer" data-tour="synthetic-decision"><div class="c-review-footer__actions">${ctx.ui.button({label:'Request changes',variant:'secondary',action:'sd-request-changes'})}${ctx.ui.button({label:'Approve',variant:'approve',action:'sd-approve',disabled:!!approvalReason,disabledReason:approvalReason})}</div></footer>`:h`<footer class="wf-decision c-review-footer" data-tour="synthetic-decision">${ctx.ui.statusChip({label:'Dataset approved',tone:'success',icon:'check-circle'})}</footer>`}</div>`;
  }
  function mount(ctx){
    reset(ctx);if(A.preview||!ctx.user||!S.ready(ctx.sys)||page.preparing)return;
    var v=S.current(ctx.sys),check=ctx.sys.syntheticData&&ctx.sys.syntheticData.validation;
    if(S.basisCurrent(ctx.sys,v)&&check&&check.version===v.id&&check.signature===S.signature(v))return;
    var basis=S.basis(ctx.sys)+'|'+(v?S.signature(v):'new');if(page.attempted===basis)return;
    page.attempted=basis;page.preparing=true;
    setTimeout(function(){
      try {
        var current=A.ctx();
        if(current.pageKey!=='synthetic-data'||current.sys?.id!==ctx.sys.id||!current.user||!S.ready(current.sys))return;
        mutate(current,'Prepare ER test data',function(sys){
          return S.basisCurrent(sys,S.current(sys))?S.validate(sys):prepare(sys,S.generate);
        });
      } finally { page.preparing=false; }
    },0);
  }
  A.page('synthetic-data',{stage:'synthetic',header:false,compactHead:false,requiresSystem:true,coach:false,views:{data:{
    stageDescription:function(){return 'AIAE generates test records from the ER diagram built from your project inputs. Build and Application Testing use the approved dataset.';},
    render:render,mount:mount,update:mount}},defaultView:function(){return 'data';},actions:{
    'sd-table':function(ctx,el){page.table=el.value;page.offset=0;ctx.rerender();},
    'sd-page':function(ctx,el){
      page.offset=Number(el.dataset.offset);ctx.rerender();
      var count=document.querySelector('.sd-pagination [role="status"]');
      if(count){count.tabIndex=-1;count.focus({preventScroll:true});}
    },
    'sd-page-size':function(ctx,el){page.size=Number(el.value);page.offset=0;ctx.rerender();},
    'sd-error-row':function(ctx,el){var table=S.schema(ctx.sys).tables.find(function(t){return t.id===el.dataset.table||t.label===el.dataset.table;});if(!table)return;page.table=table.id;page.offset=Math.floor((Number(el.dataset.row)-1)/(page.size||10))*(page.size||10);ctx.rerender();var row=document.getElementById('sd-row-'+el.dataset.row);if(row){row.tabIndex=-1;row.scrollIntoView({block:'center'});row.focus({preventScroll:true});}},
    'sd-generate':function(ctx){mutate(ctx,'Generate ER test data',function(sys){return prepare(sys,function(s){return S.generate(s);});});},
    'sd-request-changes':function(ctx){ctx.ui.requestChangesSheet(ctx,'synthetic',{topic:'Synthetic Data',version:(S.current(ctx.sys)||{}).id});},
    'sd-approve':function(ctx){if(A.preview){ctx.ui.finishApproval(ctx,'synthetic');return;}return ctx.ui.withApprovalLock(ctx,'synthetic',function(){var result=mutate(ctx,'Approve synthetic data',function(sys){return S.approve(sys,ctx.user.id);});if(result&&result.ok)ctx.ui.finishApproval(ctx,'synthetic');return result;});},
    'sd-download':function(ctx){var v=S.current(ctx.sys)||S.preview(ctx.sys);if(!v)return;var blob=new Blob([JSON.stringify({erVersion:S.schema(ctx.sys).version,tables:v.tables},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='test-data-v'+v.id+'.json';a.click();setTimeout(function(){URL.revokeObjectURL(url);},1000);}
  }});
})();
