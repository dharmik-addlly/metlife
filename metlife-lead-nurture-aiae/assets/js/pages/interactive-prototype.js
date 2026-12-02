(function () {
  'use strict';
  var A=window.AIAE,h=A.util.html;
  var preparing=null,attempted={};
  function mutate(ctx,label,fn){var result;ctx.store.commit(label,function(state){result=fn(state.systems[ctx.sys.id]);});ctx.ui.toast({tone:result&&result.ok?'success':'warning',text:result&&result.ok?'Saved.':result&&result.reason||'No change recorded.'});ctx.rerender();return result;}
  function prototypeVersion(ctx){var p=ctx.sys.interactivePrototype;return p&&p.version||A.design.latest(ctx.sys)||(A.preview?((A.content(ctx.sys,'design').prototype.versions||[]).slice(-1)[0]||{}).v:null);}
  function prototypeSource(ctx, version, extra) {
    return ctx.nav.href('prototype',Object.assign({sys:ctx.sys.id,v:version,embed:'1',tour:null,tourId:null,track:A.tour.audience(ctx),demo:null,experience:ctx.sys.market==='JP'?'japan':null,at:A.preview?ctx.params.at:null},extra));
  }
  function revisionConversation(ctx, version) {
    var screen = ctx.sys.market === 'JP' ? {jpScreen:'leads'} : {screen:'lead-queue'};
    return [
      {id:'prototype-request',role:'user',text:'Please add a reminder to check contact permission before advisors reach out to a lead.'},
      {id:'prototype-question',role:'assistant',text:'Should the reminder appear on the lead list or inside each lead’s details?'},
      {id:'prototype-feedback',role:'user',text:'Above the lead list, please. Advisors should see it before opening a lead.'},
      {id:'prototype-revision',role:'assistant',text:'The revised lead list now shows “'+A.prototypeRevisionReminder+'” above the results. Please review the sample.',links:[
        {label:'Original lead list',action:'wf-prototype-expand',data:{src:prototypeSource(ctx,version,screen),title:'Original lead list'}},
        {label:'Revised lead list',action:'wf-prototype-expand',data:{src:prototypeSource(ctx,version,Object.assign({sampleRevision:'1'},screen)),title:'Revised lead list · Sample'}}
      ]}
    ];
  }
  function render(ctx){
    var p=ctx.sys.interactivePrototype,ready=A.preview||A.prototypeApprovalsOpen&&!!p||A.workflow.prototypeReady(ctx.sys),version=prototypeVersion(ctx),approved=!!(A.preview&&ctx.sys.gates.preview.sample&&ctx.sys.gates.preview.status==='approved')||A.workflow.currentPrototypeApproval(ctx.sys);
    var source=prototypeSource(ctx,version);
    return h`<div class="wf-page" data-tour="prototype-workspace"><header class="wf-heading"><div><h1 id="s-page-title">Interactive Prototype</h1><p>Explore the screens and workflows before preparing test data and implementation tasks.</p></div>${ctx.ui.button({label:p?'Refresh prototype':'Prepare prototype',variant:'primary',action:'wf-prototype-prepare',disabled:!ready||A.preview,disabledReason:'Approve Solution Design and Test Cases first.'})}</header>
      ${A.preview?h`<div class="wf-notice">Sample interactive screens for this walkthrough. Review decisions are recorded only in saved work.</div>`:''}
      ${ctx.sys.design.pending?h`<div class="wf-notice">Prototype changes are being prepared. Review and refresh the updated version before approving.</div>`:''}
      ${!ready?h`<div class="wf-notice">Approve Solution Design and Test Cases before preparing the interactive prototype.</div>`:''}
      ${ready&&version&&(p||A.preview)?h`<section class="wf-card"><header class="wf-card-head"><h2>Prototype v${version}</h2><div>${ctx.ui.button({label:'Expand preview',icon:'maximize',variant:'tertiary',size:'sm',action:'wf-prototype-expand',data:{src:source}})}<a class="c-btn c-btn--secondary c-btn--sm" href="${source}" target="_blank" rel="noopener">Open in new tab</a></div></header><iframe class="wf-prototype-frame" src="${source}" title="Interactive application prototype"></iframe></section>`:ready?h`<section class="wf-empty" role="status"><span class="c-spinner" aria-hidden="true"></span><h2>Preparing your interactive prototype</h2><p>Connecting the reviewed application screens and workflows…</p></section>`:h`<section class="wf-empty">The prototype opens after Solution Design and Test Cases are approved.</section>`}
      ${!approved?h`<footer class="wf-decision" data-tour="prototype-decision"><div>${ctx.ui.button({label:'Request changes',variant:'secondary',action:'wf-prototype-change',disabled:!p&&!A.preview})}${ctx.ui.button({label:'Approve',variant:'approve',action:'wf-prototype-approve',disabled:!ctx.user||(!p&&!A.preview)||!A.prototypeApprovalsOpen&&(!ready||!!ctx.sys.design.pending)})}</div></footer>`:h`<footer class="wf-decision" data-tour="prototype-decision">${ctx.ui.statusChip({label:'Prototype approved',tone:'success',icon:'check-circle'})}</footer>`}</div>`;
  }
  function mount(ctx){
    if(A.preview||!ctx.user||!A.workflow.prototypeReady(ctx.sys)||ctx.sys.design.pending)return;
    var p=ctx.sys.interactivePrototype;if(p&&p.basis===A.workflow.prototypeBasis(ctx.sys))return;
    var basis=A.workflow.prototypeBasis(ctx.sys);
    if(preparing===ctx.sys.id||attempted[ctx.sys.id]===basis)return;preparing=ctx.sys.id;attempted[ctx.sys.id]=basis;
    setTimeout(function(){try{var current=A.ctx();if(current.pageKey==='interactive-prototype'&&current.sys.id===ctx.sys.id){var result;A.store.commit('Prepare interactive prototype',function(state){result=A.workflow.preparePrototype(state.systems[ctx.sys.id]);});if(result&&!result.ok)A.ui.toast({tone:'warning',text:result.reason});}}finally{preparing=null;}},0);
  }
  A.page('interactive-prototype',{stage:'prototype',header:false,compactHead:false,requiresSystem:true,coach:false,views:{prototype:{render:render,mount:mount,update:mount}},defaultView:function(){return 'prototype';},actions:{
    'wf-prototype-expand':function(ctx,el){ctx.ui.modal.open({title:el.dataset.title||'Interactive prototype',size:'lg',className:'prototype-expanded',body:h`<iframe class="wf-prototype-frame" src="${el.dataset.src}" title="Interactive application prototype"></iframe>`});},
    'wf-prototype-prepare':function(ctx){mutate(ctx,'Prepare interactive prototype',function(sys){return A.workflow.preparePrototype(sys);});},
    'wf-prototype-approve':function(ctx){if(A.preview){ctx.ui.advanceAfterApproval(ctx,'preview');return;}return ctx.ui.withApprovalLock(ctx,'preview',function(){var result=mutate(ctx,'Approve interactive prototype',function(sys){return A.workflow.approvePrototype(sys,ctx.user.id);});if(result&&result.ok)ctx.ui.advanceAfterApproval(ctx,'preview');return result;});},
    'wf-prototype-change':function(ctx){
      var version=prototypeVersion(ctx), opts={topic:'Interactive prototype',version:version};
      if (A.preview && ctx.params.tourId==='T43C') {
        opts.initialMessage='Sample conversation about the advisor lead list.';
        opts.previewMessages=revisionConversation(ctx,version);
        opts.placeholder='Show the assigned advisor beside each lead.';
      }
      ctx.ui.requestChangesSheet(ctx,'preview',opts);
    }
  }});
})();
