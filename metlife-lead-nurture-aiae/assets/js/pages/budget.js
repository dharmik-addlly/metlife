/* Existing bookmarks point reviewers to the current delivery workflow. */
(function () {
  'use strict';
  var A = window.AIAE;
  function render(ctx) {
    return ctx.ui.emptyState({
      boxed: true, icon: 'calendar', title: 'Continue from Plan to Build',
      body: 'MetLife manages budgets and schedules separately. Historical records are retained, and the plan can proceed directly to Build.',
      actions: [
        { label: 'Open Build', variant: 'primary', href: ctx.nav.stageHref(ctx.sys, 'build') },
        { label: 'Review Plan', variant: 'secondary', href: ctx.nav.stageHref(ctx.sys, 'plan') }
      ]
    });
  }
  A.page('budget', {
    requiresSystem:true, coach:false, layout:'reading',
    views:{budget:{title:function(){return 'Time & budget removed';}, render:render}},
    defaultView:function(){return 'budget';}
  });
})();
