/* Standalone Lead Management product, using the original preview's screens and interactions. */
(function () {
  'use strict';
  var A = window.AIAE;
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
      'jp-go': function (ctx, el) { A.japanPrototype.go(ctx, el.dataset.screen, el.dataset.id); },
      'jp-action': function (ctx, el) { return A.japanPrototype.action(ctx, el); },
      'jp-search': function (ctx, el) { return A.japanPrototype.search(ctx, el); }
    },
    forms: {
      'jp-form': function (ctx, form, data) { return A.japanPrototype.submit(ctx, form, data); }
    }
  });
})();
