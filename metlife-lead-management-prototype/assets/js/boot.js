/* AIAE Lead Management — last script in the manifest. Starts the app. Owned by the orchestrator. */
(async function () {
  'use strict';
  if (window.AIAE && typeof window.AIAE.boot === 'function') {
    try {
      if(window.AIAE_LOAD.failed.length)throw new Error('Application resources could not be loaded');
      var message=document.querySelector('[data-startup-message]');
      if(message)message.textContent='Restoring your workspace…';
      if (window.AIAE.japanStorage) await window.AIAE.japanStorage.load();
      await new Promise(function(resolve){setTimeout(resolve,Math.max(0,600-performance.now()));});
      window.AIAE.boot();
    } catch (e) { console.error('AIAE boot failed', e);window.metlifeStartupError(); }
  } else {
    console.error('AIAE: core not loaded');
    window.metlifeStartupError();
  }
})();
