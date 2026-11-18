/* Retired work-tracking route. Historical project records remain unchanged. */
(function () {
  'use strict';
  var A = window.AIAE;
  function render(ctx) { return A.ui.emptyState({title:'Work tracking is no longer part of AIAE',body:'Review actions stay on their lifecycle screens. AIAE work ends with the Test evidence report and its handover link; MetLife manages its own work tracking.',boxed:true,actions:[{label:'Open overview',href:ctx.nav.href('system',{sys:ctx.sys.id,view:'overview'}),variant:'primary'},{label:'Open the evidence report',href:ctx.nav.href('test',{sys:ctx.sys.id,view:'evidence'}),variant:'secondary'}]}); }
  A.page('boards',{requiresSystem:true,coach:false,title:function(){return 'Work tracking retired';},views:{board:{render:render},'work-items':{render:render}},defaultView:function(){return 'board';},actions:{}});
})();
