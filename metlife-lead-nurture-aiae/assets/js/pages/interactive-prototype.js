(function () {
  'use strict';
  var A=window.AIAE,h=A.util.html;
  var preparing=null,attempted={};
  function mutate(ctx,label,fn){var result;ctx.store.commit(label,function(state){result=fn(state.systems[ctx.sys.id]);});ctx.ui.toast({tone:result&&result.ok?'success':'warning',text:result&&result.ok?'Saved.':result&&result.reason||'No change recorded.'});ctx.rerender();return result;}
  function prototypeVersion(ctx){var p=ctx.sys.interactivePrototype;return p&&p.version||A.design.latest(ctx.sys)||(A.preview?((A.content(ctx.sys,'design').prototype.versions||[]).slice(-1)[0]||{}).v:null);}
  var prototypeSource = '../metlife-lead-management-prototype/index.html';
  var openedRequest = false;
  function previewLinks(ctx) {
    var review = ctx.nav.href('interactive-prototype', {sys:ctx.sys.id, view:'prototype', tourId:null});
    var query = new URLSearchParams({aiaeReview:new URL(review, location.href).search.slice(1)});
    var portal = prototypeSource + '?' + query;
    query.set('surface', 'lead-gen');
    return h`<div class="prototype-launch-actions">
      <a class="c-btn c-btn--primary" href="${portal}" target="_blank" rel="noopener">Launch Admin Lead Management Portal</a>
      <a class="c-btn c-btn--secondary" href="${prototypeSource + '?' + query}" target="_blank" rel="noopener">Launch Lead Gen form</a>
    </div>`;
  }
  function render(ctx){
    var p=ctx.sys.interactivePrototype,ready=A.preview||A.prototypeApprovalsOpen&&!!p||A.workflow.prototypeReady(ctx.sys),version=prototypeVersion(ctx),approved=!!(A.preview&&ctx.sys.gates.preview.sample&&ctx.sys.gates.preview.status==='approved')||A.workflow.currentPrototypeApproval(ctx.sys);
    var previewAvailable = ready && version && (p || A.preview);
    var disabled = !approved && (!ctx.user || (!p && !A.preview) || (!A.prototypeApprovalsOpen && !ready));
    var nextStep = !ready ? 'Approve Solution Design and Test Cases to unlock this review.'
      : !ctx.user ? 'Sign in to review the prototype.'
      : !previewAvailable ? 'The review opens when the prototype is ready.'
      : A.preview ? 'Continue the walkthrough to Synthetic Test Data.'
      : approved ? 'Continue to Synthetic Test Data.'
      : 'Next records your approval and opens Synthetic Test Data.';
    return h`<div class="wf-page" data-tour="prototype-workspace">
      <header class="wf-heading"><div><h1 id="s-page-title">Interactive Prototype</h1><p>Open either preview in a new tab. Select Request changes in the preview to send feedback to AIAE.</p></div></header>
      ${A.preview?h`<div class="wf-notice">Sample interactive screens for this walkthrough. Review decisions are recorded only in saved work.</div>`:''}
      ${previewAvailable ? previewLinks(ctx)
        : ready ? h`<section class="wf-empty" role="status"><span class="c-spinner" aria-hidden="true"></span><h2>Preparing your interactive prototype</h2><p>Connecting the reviewed application screens and workflows…</p></section>`
        : h`<section class="wf-empty"><h2>Prototype review is locked</h2><p>Both Solution Design and Test Cases need approval before these screens can open.</p></section>`}
      <footer class="wf-decision" data-tour="prototype-decision"><p>${nextStep}</p><div>
        ${ctx.ui.button({label:'Next', variant:'approve', action:approved&&!A.preview?'wf-prototype-next':'wf-prototype-approve', disabled:disabled, disabledReason:disabled?nextStep:null})}
      </div></footer></div>`;
  }
  function mount(ctx){
    if (ctx.params.requestChanges === '1' && !openedRequest) {
      openedRequest = true;
      ctx.ui.requestChangesSheet(ctx, 'preview', {stage:'prototype', topic:'Interactive Prototype',
        version:prototypeVersion(ctx), href:ctx.nav.href('interactive-prototype', {sys:ctx.sys.id, view:'prototype', tourId:null}),
        placeholder:'Describe the change you would like to request.'});
    }
    if(A.preview||!ctx.user||!A.workflow.prototypeReady(ctx.sys))return;
    var p=ctx.sys.interactivePrototype;if(p&&p.basis===A.workflow.prototypeBasis(ctx.sys))return;
    var basis=A.workflow.prototypeBasis(ctx.sys);
    if(preparing===ctx.sys.id||attempted[ctx.sys.id]===basis)return;preparing=ctx.sys.id;
    setTimeout(function(){try{var current=A.ctx();if(current.pageKey==='interactive-prototype'&&current.sys.id===ctx.sys.id){attempted[ctx.sys.id]=basis;var result;A.store.commit('Prepare interactive prototype',function(state){result=A.workflow.preparePrototype(state.systems[ctx.sys.id]);});if(result&&!result.ok)A.ui.toast({tone:'warning',text:result.reason});}}finally{preparing=null;}},0);
  }
  A.page('interactive-prototype',{stage:'prototype',header:false,compactHead:false,requiresSystem:true,coach:false,views:{prototype:{render:render,mount:mount,update:mount}},defaultView:function(){return 'prototype';},actions:{
    'wf-prototype-next':function(ctx){ctx.ui.advanceAfterApproval(ctx,'preview');},
    'wf-prototype-approve':function(ctx){if(A.preview||A.workflow.currentPrototypeApproval(ctx.sys)){ctx.ui.advanceAfterApproval(ctx,'preview');return;}return ctx.ui.withApprovalLock(ctx,'preview',function(){var result=mutate(ctx,'Approve interactive prototype',function(sys){return A.workflow.approvePrototype(sys,ctx.user.id);});if(result&&result.ok)ctx.ui.advanceAfterApproval(ctx,'preview');return result;});}
  }});
})();
