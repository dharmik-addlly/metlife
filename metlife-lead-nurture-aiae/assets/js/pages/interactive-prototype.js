(function () {
  'use strict';
  var A=window.AIAE,h=A.util.html;
  var preparing=null,attempted={};
  function mutate(ctx,label,fn){var result;ctx.store.commit(label,function(state){result=fn(state.systems[ctx.sys.id]);});ctx.ui.toast({tone:result&&result.ok?'success':'warning',text:result&&result.ok?'Saved.':result&&result.reason||'No change recorded.'});ctx.rerender();return result;}
  function prototypeVersion(ctx){var p=ctx.sys.interactivePrototype;return p&&p.version||A.design.latest(ctx.sys)||(A.preview?((A.content(ctx.sys,'design').prototype.versions||[]).slice(-1)[0]||{}).v:null);}
  var prototypeSource = '../metlife-lead-management-prototype/index.html';
  var openedRequest = false;
  var previewSurfaces = {
    'lead-gen': {label:'Lead Gen form', launch:'Launch Lead Gen form', image:'lead-gen-form-preview.png', width:1080, height:710},
    admin: {label:'Admin Portal', launch:'Launch Admin Lead Management Prototype', image:'admin-prototype-dashboard.png', width:1440, height:820}
  };
  function surfaces(ctx) { return A.workspaceAccess.visible(ctx,A.stage('prototype')); }
  function previewSurface(ctx) { return surfaces(ctx).find(function (s) { return s.key===ctx.params.surface; })?.key || surfaces(ctx)[0]?.key; }
  function headerTabs(ctx) {
    return {
      label:'Interactive preview', active:previewSurface(ctx), action:'wf-prototype-tab', panel:'interactive-preview-panel',
      items:surfaces(ctx)
    };
  }
  function reviewHref(ctx) {
    return ctx.nav.href('interactive-prototype', {sys:ctx.sys.id, view:'prototype',
      surface:previewSurface(ctx), tourId:null});
  }
  function prototypePreview(ctx) {
    var surface = previewSurface(ctx), content = previewSurfaces[surface];
    var query = new URLSearchParams({aiaeReview:new URL(reviewHref(ctx), location.href).search.slice(1)});
    if (surface==='lead-gen') query.set('surface',surface);
    return h`<a class="prototype-launch" href="${prototypeSource + '?' + query}" target="_blank" rel="noopener">
      <img src="assets/images/${content.image}" alt="" width="${content.width}" height="${content.height}">
      <span class="c-btn c-btn--primary">${content.launch}</span>
    </a>`;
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
      <h1 id="s-page-title" class="sr-only">Interactive preview</h1>
      <div id="interactive-preview-panel" role="tabpanel" aria-labelledby="s-viewtabs-${previewSurface(ctx)}">
      ${previewAvailable ? prototypePreview(ctx)
        : ready ? h`<section class="wf-empty" role="status"><span class="c-spinner" aria-hidden="true"></span><h2>Preparing your interactive prototype</h2><p>Connecting the reviewed application screens and workflows…</p></section>`
        : h`<section class="wf-empty"><h2>Prototype review is locked</h2><p>Both Solution Design and Test Cases need approval before these screens can open.</p></section>`}
      </div>
      <footer class="wf-decision c-review-footer" data-tour="prototype-decision"><p>${nextStep}</p><div class="c-review-footer__actions">
        ${ctx.ui.button({label:'Next', variant:'approve', action:approved&&!A.preview?'wf-prototype-next':'wf-prototype-approve', disabled:disabled, disabledReason:disabled?nextStep:null})}
      </div></footer></div>`;
  }
  function mount(ctx){
    if (ctx.params.requestChanges === '1' && !openedRequest) {
      openedRequest = true;
      ctx.ui.requestChangesSheet(ctx, 'preview', {stage:'prototype', topic:'Interactive preview',
        version:prototypeVersion(ctx), href:reviewHref(ctx),
        placeholder:'Describe the change you would like to request.'});
    }
    if(A.preview||!ctx.user||!A.workflow.prototypeReady(ctx.sys))return;
    var p=ctx.sys.interactivePrototype;if(p&&p.basis===A.workflow.prototypeBasis(ctx.sys))return;
    var basis=A.workflow.prototypeBasis(ctx.sys);
    if(preparing===ctx.sys.id||attempted[ctx.sys.id]===basis)return;preparing=ctx.sys.id;
    setTimeout(function(){try{var current=A.ctx();if(current.pageKey==='interactive-prototype'&&current.sys.id===ctx.sys.id){attempted[ctx.sys.id]=basis;var result;A.store.commit('Prepare interactive prototype',function(state){result=A.workflow.preparePrototype(state.systems[ctx.sys.id]);});if(result&&!result.ok)A.ui.toast({tone:'warning',text:result.reason});}}finally{preparing=null;}},0);
  }
  A.page('interactive-prototype',{stage:'prototype',header:false,compactHead:false,requiresSystem:true,coach:false,views:{prototype:{stageDescription:function(){return "Choose a preview to explore the Lead Management template.";},render:render,mount:mount,update:mount,headerTabs:headerTabs}},defaultView:function(){return 'prototype';},actions:{
    'wf-prototype-tab':function(ctx,el){
      var surface=el.dataset.key;
      if(Object.hasOwn(previewSurfaces,surface))ctx.nav.setView('prototype',{surface:surface,requestChanges:null});
    },
    'wf-prototype-next':function(ctx){ctx.ui.advanceAfterApproval(ctx,'preview');},
    'wf-prototype-approve':function(ctx){if(A.preview||A.workflow.currentPrototypeApproval(ctx.sys)){ctx.ui.advanceAfterApproval(ctx,'preview');return;}return ctx.ui.withApprovalLock(ctx,'preview',function(){var result=mutate(ctx,'Approve interactive prototype',function(sys){return A.workflow.approvePrototype(sys,ctx.user.id);});if(result&&result.ok)ctx.ui.advanceAfterApproval(ctx,'preview');return result;});}
  }});
})();
