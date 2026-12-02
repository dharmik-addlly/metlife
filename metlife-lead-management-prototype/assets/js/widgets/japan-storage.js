/* Browser-local workspace persistence, isolated from the AIAE engineering workspace. */
(function () {
  'use strict';
  var A = window.AIAE, db, pending, timer, warned = false;
  function warn() {
    if (warned) return;
    warned = true;
    A.ui.toast({tone:'warning',text:'Browser storage is unavailable. Changes remain in this tab; export your workspace from Settings before closing it.'});
  }
  function open() {
    return new Promise(function (resolve) {
      try {
        var request = indexedDB.open('metlife-japan-lead-management', 1);
        request.onupgradeneeded = function () { request.result.createObjectStore('workspace'); };
        request.onsuccess = function () { db = request.result; resolve(db); };
        request.onerror = request.onblocked = function () { resolve(null); };
      } catch (e) { resolve(null); }
    });
  }
  function flush() {
    clearTimeout(timer);
    if (!pending) return Promise.resolve();
    var snapshot = pending;
    pending = null;
    return new Promise(function (resolve) {
      if (!db) { warn(); resolve(); return; }
      try {
        var transaction = db.transaction('workspace','readwrite');
        transaction.objectStore('workspace').put(snapshot, 'current');
        transaction.oncomplete = function () { resolve(); };
        transaction.onerror = transaction.onabort = function () { warn(); resolve(); };
      } catch (e) { warn(); resolve(); }
    });
  }
  A.japanStorage = {
    restored: null,
    load: async function () {
      if (!await open()) return;
      return new Promise(function (resolve) {
        var transaction = db.transaction('workspace', 'readonly');
        var request = transaction.objectStore('workspace').get('current');
        request.onsuccess = function () {
          var saved = request.result;
          if (saved && saved.datasetVersion === window.AIAE_JAPAN_DATASET.datasetVersion && Array.isArray(saved.leads) && saved.rules && saved.ui) {
            A.japanStorage.restored = saved;
          }
        };
        transaction.oncomplete = transaction.onerror = transaction.onabort = function () { resolve(); };
      });
    },
    save: function (workspace) { pending = workspace; clearTimeout(timer); timer = setTimeout(flush, 200); },
    flush: flush
  };
  document.addEventListener('visibilitychange', function () { if (document.hidden) flush(); });
  window.addEventListener('pagehide', flush);
})();
