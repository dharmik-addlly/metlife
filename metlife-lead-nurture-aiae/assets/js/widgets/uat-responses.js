/* Records business test results without running the application's automated checks. */
(function () {
  'use strict';
  var A=window.AIAE, M=A.uatResponses, U=A.util, h=U.html;
  function literal(value){return U.raw(U.escapeLiteral(value));}
  function selected(ctx){
    var reports=M.reports(ctx.sys), key=ctx.sys.deliveryFinal && A.workflow.deliveryKey(ctx.sys.deliveryFinal);
    return reports.find(function(r){return r.id===ctx.params.uatReport;}) ||
      reports.findLast(function(r){return !r.sample && r.delivery.key===key;}) || reports.at(-1);
  }
  function responseView(ctx,ready){
    var reports=M.reports(ctx.sys), report=selected(ctx), input=ready && M.source(ctx.sys), writable=M.canWrite(ctx), ui=ctx.ui;
    var signed=A.workflow.currentHandoverApproval(ctx.sys);
    return h`
      ${ready && A.tour.allowsArtifact('uat',ctx)?h`<section class="uat-responses-upload" data-tour="handover-package" aria-labelledby="uat-upload-title">
        <header class="uat-upload-heading" data-tour="handover-uat">
          <span class="delivery-artifact-icon">${ui.icon('table',{size:22})}</span>
          <div><h2 id="uat-upload-title">Business UAT sheet</h2>
          <p>${input?h`business-uat.csv · ${U.plural(input.rows.length,'test case')}`:'No business test cases available.'}</p></div>
          ${input?h`<div class="uat-upload-actions">
            ${ui.button({label:'Preview',ariaLabel:'Preview Business UAT sheet',icon:'eye',action:'delivery-artifact-preview',data:{kind:'uat'},variant:'secondary'})}
            ${ui.button({label:A.preview?'Download sample CSV':'Download UAT sheet',icon:'download',variant:'primary',action:'delivery-artifact-download',data:{kind:'uat'}})}
          </div>`:''}
        </header>
        ${input?h`<div class="uat-instructions"><h3>Complete the sheet and upload it here</h3>
          <p>Test each case against its expected outcome. In the Result column, enter Passed, Failed or Blocked. Add the actual result, tester, date and any notes. Keep the test case IDs unchanged.</p></div>
          ${!writable?h`<p>${A.preview?'Open your saved project to upload results and sign off.':'You need permission to upload results for this project.'}</p>`:h`<form data-form="uat-response-upload" data-delivery="${input.key}">
            <div class="uat-upload-controls"><div class="uat-upload-file"><label class="sr-only" for="uat-response-file">Completed UAT sheet (required)</label><input type="file" id="uat-response-file" name="file" accept=".xlsx,.xls,.csv" aria-describedby="uat-upload-help" required>
              <p id="uat-upload-help">CSV or Excel · Up to 512 KB</p></div>
            <div class="uat-upload-actions">${ui.button({label:'Use sample',type:'button',variant:'secondary',action:'uat-response-sample'})}${ui.button({label:'Upload results',type:'submit',variant:'primary',icon:'upload'})}</div></div>
            <p data-uat-error role="alert" class="uat-response-error"></p>
            ${signed?h`<p>Uploading a replacement sheet will reopen business sign-off. The previous decision stays in the history.</p>`:''}
          </form>`}
        `:''}
      </section>`:''}
      ${report?reportView(ctx,report,reports,writable):''}
    `;
  }
  function outcomeSummary(report){
    return ['Passed','Failed','Blocked','Not run'].map(function(status){
      var count=report.entries.filter(function(row){return row.result===status;}).length;
      return count?count+' '+status.toLowerCase():'';
    }).filter(Boolean).join(' · ');
  }
  function decision(ctx){
    var review=A.workflow.businessReview(ctx.sys), report=selected(ctx), signed=A.workflow.currentHandoverApproval(ctx.sys) && report===review.report;
    var approval=ctx.sys.handover?.approval, reason='';
    if(A.preview)reason='Sign-off is available in saved projects.';
    else if(!M.canWrite(ctx))reason='You need permission to sign off on this delivery.';
    else if(!A.canApproveAs(ctx.user.id,A.workflow.reviewerIds(ctx.sys,'golive','deploymentOwner')))reason='Waiting for the assigned reviewer to sign off.';
    else if(report?.sample)reason='Sample results are for practice. Upload your completed sheet to sign off.';
    else if(report && report.delivery.key!==review.report?.delivery.key)reason='These results belong to an earlier delivery. Upload the current sheet to sign off.';
    else if(!review.report)reason='Upload the completed Business UAT sheet to sign off.';
    else if(report!==review.report)reason='Select the latest upload for this delivery to sign off.';
    else if(!review.ready)reason=review.complete+' of '+review.total+' cases complete. Upload the sheet with a result for every case.';
    return h`<footer class="delivery-decision c-review-footer business-signoff" data-tour="handover-decision">
      ${signed?h`<div role="status"><strong>${ctx.ui.icon('check-circle',{size:17})} Signed off by ${A.person(approval.by)?.name || approval.by}</strong>
        <p>${literal(approval.file)} · ${U.fmtDateTime(approval.at,ctx.sys.market)}</p></div>`:h`
        <div><strong>Review results</strong><p>${reason||outcomeSummary(report)}</p></div>
        ${ctx.ui.button({label:'Sign off',action:'uat-review-decision',variant:'approve',disabled:!!reason,disabledReason:reason||null,data:{report:report?.id||''}})}`}
    </footer>`;
  }
  function signOff(ctx,el){
    var report=selected(ctx);
    if(!M.canWrite(ctx)||!report||report.sample||report.id!==el.dataset.report)return;
    ctx.ui.confirm({title:'Confirm business sign-off',body:h`<p>I have reviewed ${literal(report.file)} and accept this delivery with the following results.</p><p><strong>${outcomeSummary(report)}</strong></p>`,confirmLabel:'Confirm sign-off',onConfirm:async function(){
        try{
          await A.deliveryCode.sources();
          var result=save(ctx,'Record business sign-off',function(live){
            return A.workflow.approveHandover(live.sys,live.user.id,report.id);
          });
          ctx.ui.toast({tone:result.ok?'success':'warning',text:result.ok?'Business sign-off recorded.':result.reason});
          ctx.rerender();
        } catch(e){ctx.ui.toast({tone:'warning',text:e.message});}
      }});
  }
  function reportView(ctx,report,reports,writable){
    var ui=ctx.ui, decision=ctx.sys.handover?.approvals?.findLast(function(a){return a.reportId===report.id;});
    return h`<section class="delivery-result-explorer uat-response-report" aria-labelledby="uat-response-heading">
      <header><div><h2 id="uat-response-heading">${report.sample?'Sample results':'Uploaded results'}</h2><p>${outcomeSummary(report)}</p><p>${literal(report.file)} · ${report.sample?'Loaded by':'Uploaded by'} ${literal(A.person(report.by)?.name || report.by)} · ${U.fmtDateTime(report.at,ctx.sys.market)}</p>${report.delivery.at?h`<p>Delivery recorded ${U.fmtDateTime(report.delivery.at,ctx.sys.market)}</p>`:''}
        ${decision?h`<p>Signed off by ${A.person(decision.by)?.name || decision.by} · ${U.fmtDateTime(decision.at,ctx.sys.market)}</p>`:''}</div>
        ${reports.length>1?ui.select({name:'uat-response-history',label:'Result history',value:report.id,action:'uat-response-select',options:reports.slice().reverse().map(function(item){return {value:item.id,label:(item.sample?'Sample · ':'Upload '+item.number+' · ')+item.file};})}):''}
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
    if(live.pageKey!=='test'||live.view!=='handover'||live.sys?.id!==ctx.sys.id||live.user?.id!==ctx.user?.id||!M.canWrite(live))throw Error('Open Business Sign-Off with permission to record results.');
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
      var grid=await M.read(file), report=save(ctx,'Upload Business UAT sheet',function(live){return M.save(live,file.name,grid,form.dataset.delivery);});
      form.reset();ctx.nav.setView('handover',{uatReport:report.id});
      ctx.ui.toast({tone:'success',text:U.plural(report.entries.length,'test result')+' recorded.'});
    } catch(e) {message.textContent=e.message;}
    finally {delete form.dataset.busy;form.removeAttribute('aria-busy');buttons.forEach(function(button){button.disabled=false;});}
  }
  function useSample(ctx,button){
    var form=button.form;
    if(!form||form.dataset.busy||!M.canWrite(ctx))return;
    var message=form.querySelector('[data-uat-error]');
    message.textContent='';
    try {
      var report=save(ctx,'Load sample Business UAT sheet',function(live){
        return M.save(live,'business-uat-sample.csv',null,form.dataset.delivery,{sample:true});
      });
      form.reset();
      ctx.nav.setView('handover',{uatReport:report.id});
      ctx.ui.toast({tone:'success',text:'Sample results loaded.'});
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
  A.uatResponsesView={render:responseView,decision:decision,forms:{'uat-response-upload':upload},actions:{
    'uat-response-sample':useSample,
    'uat-response-select':function(ctx,el){ctx.nav.setView('handover',{uatReport:el.value});},
    'uat-response-follow-up':followUp,
    'uat-review-decision':signOff
  }};
})();
