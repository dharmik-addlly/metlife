/* Standalone Lead Management product, using the original preview's screens and interactions. */
(function () {
  'use strict';
  var A = window.AIAE;
  var busyActions={run:'Processing lead…','run-all':'Processing eligible leads…',send:'Checking and sending contact…',
    withdraw:'Updating contact permissions…',cadence:'Preparing follow-up…',engagement:'Recording engagement…',
    'simulate-event':'Recording engagement…','campaign-review':'Submitting campaign for review…','campaign-run':'Starting campaign…',
    'first-contact':'Recording first contact…',escalate:'Escalating response…',merge:'Merging lead records…',
    'application-create':'Creating application…','customer-complete':'Completing customer journey…',signout:'Signing out…',export:'Preparing export…','export-workspace':'Preparing workspace export…',
    page:'Loading records…','select-lead':'Loading lead…'};
  var busyForms={'demo-batch':'Creating leads and simulating workflows…',login:'Signing in…',signup:'Creating your account…',capture:'Creating lead…',consent:'Saving contact preferences…',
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
          var query = new URLSearchParams(ctx.params.aiaeReview);
          query.set('requestChanges', '1');
          var review = '../metlife-lead-nurture-aiae/interactive-prototype.html?' + query;
          return A.util.html`${preview}<footer class="c-gatebar jp-prototype-review" aria-label="Prototype review">
            <a class="c-btn c-btn--secondary" href="${review}">Request changes</a>
          </footer>`;
        },
        mount: function (ctx) { A.japanPrototype.mount(ctx); }
      }
    },
    defaultView: function () { return 'app'; },
    actions: {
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
