/* Compatibility route: load.js redirects saved handover links to the combined stage. */
(function(){
  'use strict';
  window.AIAE.page('go-live',{stage:'test',requiresSystem:true,views:{readiness:{render:function(){return '';}}}});
})();
