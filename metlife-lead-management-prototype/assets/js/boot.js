/* AIAE Lead Management — last script in the manifest. Starts the app. Owned by the orchestrator. */
(async function () {
  'use strict';
  if (window.AIAE && typeof window.AIAE.boot === 'function') {
    try {
      if (window.AIAE.japanStorage) await window.AIAE.japanStorage.load();
      window.AIAE.boot();
    } catch (e) { console.error('AIAE boot failed', e); }
  } else {
    console.error('AIAE: core not loaded');
  }
})();
