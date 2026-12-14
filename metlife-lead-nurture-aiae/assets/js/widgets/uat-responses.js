/* Records business test results without running the application's automated checks. */
(function () {
  'use strict';
  var A=window.AIAE, M=A.uatResponses, U=A.util, h=U.html;
  function literal(value){return U.raw(U.escapeLiteral(value));}
  function responseView(ctx){
    var reports=M.reports(ctx.sys), report=reports.find(function(r){return r.id===ctx.params.uatReport;})||reports.at(-1);
    var input=M.source(ctx.sys), writable=M.canWrite(ctx), ui=ctx.ui;
    return h`<div class="delivery-page uat-responses-page"><header class="delivery-heading"><div><h1 id="s-page-title">UAT responses</h1><p>Record the results of business acceptance testing and decide which findings need follow-up.</p></div>${input?ui.button({label:'Download Business UAT sheet',icon:'download',variant:'secondary',action:'uat-response-template'}):''}</header>
      <section class="uat-responses-upload" aria-labelledby="uat-upload-title"><header class="uat-upload-heading"><h2 id="uat-upload-title">Upload completed UAT sheet</h2>
        <p>Upload the Business UAT sheet downloaded from AIAE, with your results filled in.</p></header>
        ${!writable?h`<p>${A.preview?'Open your saved project to upload results.':A.prototypeApprovalsOpen?'Sign in with access to this project’s UAT responses to upload results.':'A business or product owner can upload responses and request follow-up work.'}</p>`:!input?h`<p>The Business UAT sheet will be available when the project has a handover pack with test cases.</p>`:h`<form data-form="uat-response-upload" data-delivery="${input.key}">
          <div class="uat-upload-controls"><div class="uat-upload-file"><label class="sr-only" for="uat-response-file">Completed UAT sheet (required)</label><input type="file" id="uat-response-file" name="file" accept=".xlsx,.xls,.csv" aria-describedby="uat-upload-help uat-upload-delivery" required>
            <p id="uat-upload-help">Keep the original file format and columns &middot; Up to 512 KB</p></div>
          <div class="uat-upload-actions">${ui.button({label:'Use sample',type:'button',variant:'secondary',action:'uat-response-sample'})}${ui.button({label:'Upload results',type:'submit',variant:'primary',icon:'upload'})}</div></div>
          <p data-uat-error role="alert" class="uat-response-error"></p>
          <p id="uat-upload-delivery" class="uat-upload-delivery">${ui.icon('file-text',{size:16})}<span>${input.at?h`For delivery recorded on ${U.fmtDateTime(input.at,ctx.sys.market)}.`:'Use the Business UAT sheet for this delivery.'} Fill in Result and any supporting details before uploading.</span></p>
        </form>`}
      </section>
      ${report?reportView(ctx,report,reports,writable):h`<section class="delivery-empty"><h2>No UAT responses yet</h2><p>Uploaded results will appear here. Uploading results does not create a bug or change request.</p></section>`}
    </div>`;
  }
  function reportView(ctx,report,reports,writable){
    var ui=ctx.ui;
    return h`<section class="delivery-result-explorer uat-response-report" aria-labelledby="uat-response-heading">
      <header><div><h2 id="uat-response-heading">${report.sample?'Sample responses':'Recorded responses'}</h2><p>${literal(report.file)} · ${report.sample?'Loaded by':'Uploaded by'} ${literal(A.person(report.by)?.name || report.by)} · ${U.fmtDateTime(report.at,ctx.sys.market)}</p>${report.delivery.at?h`<p>Delivery recorded ${U.fmtDateTime(report.delivery.at,ctx.sys.market)}</p>`:''}</div>
        ${reports.length>1?ui.select({name:'uat-response-history',label:'Response sheet',value:report.id,action:'uat-response-select',options:reports.slice().reverse().map(function(item){return {value:item.id,label:(item.sample?'Sample · ':'Upload '+item.number+' · ')+item.file};})}):''}
      </header>
      ${ui.table({caption:'Business UAT results',captionHidden:true,className:'uat-response-table',rows:report.entries,columns:[
        {label:'Test case',rowHeader:true,render:function(row){return h`<strong>${row.id}</strong><small>${row.scenario}${row.requirement?' · '+row.requirement:''}</small>`;}},
        {label:'Result',render:function(row){return ui.tag({label:row.result,tone:row.result==='Passed'?'success':row.result==='Failed'?'danger':row.result==='Blocked'?'warning':'neutral'});}},
        {label:'Actual result and notes',render:function(row){return h`<span class="uat-result-text">${literal([row.actual,row.notes].filter(Boolean).join('\n')||'—')}</span>`;}},
        {label:'Tested by',render:function(row){return h`${literal(row.tester||'—')}${row.testedAt?h`<small>${literal(row.testedAt)}</small>`:''}`;}},
        {label:'Follow-up',render:function(row){var follow=report.requests[row.id];return follow ? requestLink(ctx,follow) : writable&&row.result!=='Not run' ? ui.button({label:'Create follow-up',ariaLabel:'Create follow-up for '+row.id,action:'uat-response-follow-up',variant:'secondary',size:'sm',data:{report:report.id,case:row.id}}) : '—';}}
      ]})}
    </section>`;
  }
  function requestLink(ctx,follow){
    if(!A.workspaceAccess.canView(ctx,A.stage('requirements'),'review'))return h`<span>${follow.requirementId} · Requirements draft</span>`;
    return h`<a href="${ctx.nav.href('requirements',{sys:ctx.sys.id,view:'review',req:follow.requirementId})}">${follow.requirementId} · ${follow.type==='bug'?'Bug':'Change request'}</a>`;
  }
  function save(ctx,label,fn){
    var live=A.ctx();
    if(live.pageKey!=='test'||live.view!=='uat-responses'||live.sys?.id!==ctx.sys.id||live.user?.id!==ctx.user?.id||!M.canWrite(live))throw Error('Open your project with permission to record UAT responses to continue.');
    var result;
    live.store.commit(label,function(state){result=fn(Object.assign({},live,{sys:state.systems[live.sys.id]}));});
    return result;
  }
  async function upload(ctx,form){
    if(form.dataset.busy||!M.canWrite(ctx))return;
    var buttons=form.querySelectorAll('button'), message=form.querySelector('[data-uat-error]');
    var file=form.elements.file.files[0];
    form.dataset.busy='true';form.setAttribute('aria-busy','true');buttons.forEach(function(button){button.disabled=true;});message.textContent='';
    try {
      var grid=await M.read(file), report=save(ctx,'Record business UAT responses',function(live){return M.save(live,file.name,grid,form.dataset.delivery);});
      form.reset();ctx.nav.setView('uat-responses',{uatReport:report.id});
      ctx.ui.toast({tone:'success',text:U.plural(report.entries.length,'UAT response')+' recorded.'});
    } catch(e) {message.textContent=e.message;}
    finally {delete form.dataset.busy;form.removeAttribute('aria-busy');buttons.forEach(function(button){button.disabled=false;});}
  }
  function useSample(ctx,button){
    var form=button.form;
    if(!form||form.dataset.busy||!M.canWrite(ctx))return;
    var message=form.querySelector('[data-uat-error]');
    message.textContent='';
    try {
      var report=save(ctx,'Load sample UAT responses',function(live){
        return M.save(live,'business-uat-sample.csv',null,form.dataset.delivery,{sample:true});
      });
      form.reset();
      ctx.nav.setView('uat-responses',{uatReport:report.id});
      ctx.ui.toast({tone:'success',text:'Sample responses loaded.'});
    } catch(e) {message.textContent=e.message;}
  }
  function followUp(ctx,el){
    var report=M.reports(ctx.sys).find(function(r){return r.id===el.dataset.report;}), row=report?.entries.find(function(r){return r.id===el.dataset.case;});
    if(!M.canWrite(ctx)||!row||row.result==='Not run'||report.requests[row.id])return;
    var ui=ctx.ui;
    ui.modal.open({title:'Create UAT follow-up',description:row.id+' · '+row.result,primary:'Create Requirements draft',secondary:'Cancel',body:h`<div class="uat-follow-up-form">
      <p>${report.sample?'Creating this sample draft reopens Requirements review for this project.':'Review the requested work in Requirements. The existing lifecycle handles the fix, testing and handover after approval.'}</p>
      ${ui.dl([{label:'Expected in UAT',value:literal(row.expected)},{label:'Reported in UAT',value:literal([row.actual,row.notes].filter(Boolean).join(' · '))}])}
      ${ui.select({name:'kind',label:'Type',required:true,value:row.result==='Passed'?'change':'bug',options:[{value:'bug',label:'Bug'},{value:'change',label:'Change request'}]})}
      ${ui.textarea({name:'request',label:'Requested work',required:true,rows:3,maxLength:1500,placeholder:'e.g. Fix the duplicate lead created when a customer submits the same form twice'})}
      ${ui.textarea({name:'expected',label:'Expected result',required:true,rows:2,maxLength:1500,placeholder:'e.g. A repeat submission updates the existing lead without creating another record'})}
      <p class="uat-response-error" data-uat-error role="alert"></p>
    </div>`,onPrimary:function(data,dialog){
      try {var result=save(ctx,'Create UAT follow-up for '+row.id,function(live){return M.start(live,report.id,row.id,data.kind,data.request,data.expected);});
        ui.toast({tone:'success',text:result.requirementId+' saved as a Requirements draft.'});return true;
      } catch(e) {dialog.querySelector('[data-uat-error]').textContent=e.message;return false;}
    }});
  }
  A.uatResponsesView={render:responseView,forms:{'uat-response-upload':upload},actions:{
    'uat-response-sample':useSample,
    'uat-response-select':function(ctx,el){ctx.nav.setView('uat-responses',{uatReport:el.value});},
    'uat-response-follow-up':followUp,
    'uat-response-template':function(ctx){var source=M.source(ctx.sys);if(source&&!A.preview)A.deliveryArtifacts.download('business-uat.csv',A.deliveryArtifacts.uatCSV(source.rows),'text/csv;charset=utf-8');}
  }};
})();
