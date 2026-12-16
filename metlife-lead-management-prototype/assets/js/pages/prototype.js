/* Standalone Lead Management product, using the original preview's screens and interactions. */
(function () {
  'use strict';
  var A = window.AIAE;
  var previewBarObserver;
  function mountPreviewBar() {
    if (previewBarObserver) previewBarObserver.disconnect();
    var bar = document.querySelector('.jp-prototype-review');
    if (!bar) return;
    function setHeight() {
      bar.parentElement?.style.setProperty('--jp-preview-bar-height', bar.offsetHeight+'px');
    }
    setHeight();
    previewBarObserver = new ResizeObserver(setHeight);
    previewBarObserver.observe(bar);
  }
  var busyActions={'demo-step':'Simulating workflow step?','demo-copy':'Preparing practice lead?',run:'Processing lead…','run-all':'Processing eligible leads…',send:'Checking and sending contact…',
    withdraw:'Updating contact permissions…',cadence:'Preparing follow-up…',engagement:'Recording engagement…',
    'simulate-event':'Recording engagement…','campaign-review':'Submitting campaign for review…','campaign-run':'Starting campaign…',
    'first-contact':'Recording first contact…',escalate:'Escalating response…',merge:'Merging lead records…',
    'application-create':'Creating application…','customer-complete':'Completing customer journey…',signout:'Signing out…',export:'Preparing export…','export-workspace':'Preparing workspace export…',
    page:'Loading records…','select-lead':'Loading lead…'};
  var busyForms={'scenario-demo':'Creating demo leads…',login:'Signing in…','member-create':'Creating user…','member-edit':'Updating user…',capture:'Creating lead…',consent:'Saving contact preferences…',
    review:'Recording review decision…',allocate:'Recording advisor decision…',application:'Saving application outcome…',
    settings:'Applying workspace settings…',campaign:'Saving campaign…',revival:'Saving follow-up plan…'};
  A.page('prototype', {
    shell: false, requiresSystem: true, tabs: false, coach: false,
    views: {
      app: {
        label: 'Lead Management',
        render: function (ctx) {
          var preview = A.japanPrototype.render(ctx);
          if (!ctx.params.aiaeReview) return preview;
          var showPicker = !A.tour.isGuidedStep(ctx);
          var screen = A.japanPrototype.currentScreen(ctx);
          var query = new URLSearchParams(ctx.params.aiaeReview);
          query.set('surface', screen==='lead-gen'?'lead-gen':'admin');
          query.set('requestChanges', '1');
          var review = '../metlife-lead-nurture-aiae/interactive-prototype.html?' + query;
          return A.util.html`<div class="jp-preview-layout"><header class="jp-prototype-review" aria-label="Preview controls">
            ${!showPicker?'':A.util.html`<label class="jp-preview-picker"><span>Preview screen</span><select class="c-select" data-action="jp-preview-screen">${A.japanPrototype.previewScreens(ctx).map(function(item){return A.util.html`<option value="${item[0]}"${A.util.raw(screen===item[0]?' selected':'')}>${item[1]}</option>`;})}</select></label>`}
            <a class="c-btn c-btn--secondary" href="${review}">Request changes</a>
          </header>${preview}</div>`;
        },
        mount: function (ctx) { mountPreviewBar(); A.japanPrototype.mount(ctx); }
      }
    },
    defaultView: function () { return 'app'; },
    actions: {
      'jp-back': function(ctx){A.japanPrototype.back(ctx);},
      'jp-preview-screen': function(ctx, el) {
        A.japanPrototype.pickScreen(ctx,el.value);
        document.querySelector('[data-action="jp-preview-screen"]')?.focus();
      },
      'jp-go': function (ctx, el) {
        var screen=A.japanPrototype.screens.find(function(item){return item[0]===el.dataset.screen;});
        return A.productLoading.run('Loading '+(screen?screen[1]:el.dataset.screen==='lead'?'lead details':'workspace')+'…',function(){A.japanPrototype.go(ctx, el.dataset.screen, el.dataset.id);});
      },
      'jp-action': function (ctx, el) {
        var label=busyActions[el.dataset.command];
        return label?A.productLoading.run(label,function(){return A.japanPrototype.action(ctx,el);},true):A.japanPrototype.action(ctx,el);
      },
      'jp-search': function (ctx, el) { return A.japanPrototype.search(ctx, el); }
    },
    forms: {
      'jp-form': function (ctx, form, data) { return A.productLoading.run(busyForms[form.dataset.kind]||'Saving changes…',function(){return A.japanPrototype.submit(ctx, form, data);},true); }
    }
  });
})();
