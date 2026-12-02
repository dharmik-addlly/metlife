/* Standalone Lead Management product, using the original preview's screens and interactions. */
(function () {
  'use strict';
  var A = window.AIAE;
  A.page('prototype', {
    shell: false, requiresSystem: true, tabs: false, coach: false,
    views: {
      app: {
        label: 'Lead Management',
        render: function (ctx) { return A.japanPrototype.render(ctx); },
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
