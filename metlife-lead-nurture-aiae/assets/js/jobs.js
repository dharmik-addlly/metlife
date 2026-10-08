/* AIAE Lead Nurturing — jobs.js. Owner: package A1.
 * Simulated AI agent jobs (design_implementation.md §5.1). Definitions come from AIAE.defineJob(key, def):
 *
 *   AIAE.defineJob('design.architecture', {
 *     agent: 'Architecture', title: 'Drafting the architecture',
 *     steps: (sys, content) => [{ id: 'read', label: 'Reading 8 approved requirements', ms: 900, detail: '' }, …],
 *     signature: (sys) => …,          // optional: if it changes mid-run the job fails with "The system changed during this run"
 *     onStep: (sys, step, i, content) => {},   // optional: called when step i FINISHES (stream partial results here)
 *     complete: (sys, content) => {},          // apply the results (never called on cancel or failure)
 *     fail: (sys) => {},                       // optional: called when the job fails
 *     checkpoint: 'design.running'             // optional: fastForward leaves this job running at that checkpoint
 *   });
 *
 * Run with AIAE.jobs.start(sysId, key) / startGroup(sysId, [keys]). State lives in sys.jobs[key] (persisted), so a
 * reload resumes: steps whose time has passed complete at once, the rest continue. Every step is a store commit, so
 * the page re-renders per step. Bus events: 'job' {sysId, key, type:'start'|'step'|'done'|'failed'|'cancelled', job}
 * and 'job-group' {sysId, group, status:'done'|'failed'}.
 * Demo controls: ?speed=normal|fast|instant · ?freeze=1 · ?sim=fail:<key> (fails at step 2; retry succeeds).
 */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var R = AIAE.registry;
  var U = AIAE.util;
  var SPEEDS = { normal: 1, fast: 0.25, instant: 0 };
  var timers = {};
  var failedOnce = {};
  var overrides = { speed: null, freeze: null, fail: null };

  function tid(sysId, key) { return sysId + '::' + key; }
  function model() { return AIAE.model; }
  function params() { try { return AIAE.nav ? AIAE.nav.params() : {}; } catch (e) { return {}; } }
  /* Effective demo settings: per-job mode > programmatic override > URL. */
  function config(mode) {
    var p = params();
    mode = mode || {};
    var speed = mode.speed || overrides.speed || p.speed || 'normal';
    var freeze = mode.freeze !== undefined && mode.freeze !== null ? !!mode.freeze : (overrides.freeze !== null ? !!overrides.freeze : p.freeze === '1');
    var fail = mode.fail !== undefined ? mode.fail : (overrides.fail !== null ? overrides.fail : (p.sim && String(p.sim).indexOf('fail:') === 0 ? String(p.sim).slice(5) : null));
    return { speed: speed, factor: Object.prototype.hasOwnProperty.call(SPEEDS, speed) ? SPEEDS[speed] : 1, freeze: freeze || !!AIAE.preview, fail: fail || null };
  }
  function failMatches(fail, key) {
    if (!fail) return false;
    return fail === '*' || fail === key || String(key).indexOf(fail + '.') === 0;
  }
  function clearTimer(sysId, key) {
    var id = tid(sysId, key);
    if (timers[id]) { clearTimeout(timers[id]); delete timers[id]; }
  }
  function stopTimers(sysId) {
    Object.keys(timers).forEach(function (id) {
      if (!sysId || id.indexOf(sysId + '::') === 0) { clearTimeout(timers[id]); delete timers[id]; }
    });
  }
  function getJob(sysId, key) { var sys = AIAE.store.sys(sysId); return sys && sys.jobs ? sys.jobs[key] || null : null; }
  function emit(sysId, key, type) {
    AIAE.bus.emit('job', { sysId: sysId, key: key, type: type, job: getJob(sysId, key) });
    if (type === 'done' || type === 'failed' || type === 'cancelled') checkGroup(sysId, key);
  }
  function checkGroup(sysId, key) {
    var job = getJob(sysId, key);
    if (!job || !job.group) return;
    var sys = AIAE.store.sys(sysId);
    var members = Object.keys(sys.jobs).map(function (k) { return sys.jobs[k]; }).filter(function (j) { return j.group === job.group; });
    if (members.some(function (j) { return j.status === 'running'; })) return;
    var status = members.every(function (j) { return j.status === 'done'; }) ? 'done' : (members.some(function (j) { return j.status === 'failed'; }) ? 'failed' : 'cancelled');
    AIAE.bus.emit('job-group', { sysId: sysId, group: job.group, status: status });
  }
  function handle(sysId, key) {
    return { sysId: sysId, key: key, cancel: function () { return cancel(sysId, key); }, get: function () { return getJob(sysId, key); } };
  }
  function failJob(sys, key, job, def, message, t) {
    var step = job.steps[job.stepIndex];
    if (step) step.status = 'failed';
    job.status = 'failed';
    job.error = message;
    job.finishedAt = t;
    job.epoch += 1;
    if (typeof def.fail === 'function') { try { def.fail(sys); } catch (e) { console.error('AIAE: job fail hook failed for ' + key, e); } }
    model().audit(sys, t, { type: 'agent', id: def.agent || 'AIAE' }, 'failed', null, (def.title || key) + ' stopped: ' + message);
    if (String(key).indexOf('approval.') !== 0) model().notify(sys, (def.title || key) + ' stopped. Open it to try again.', null);
    return 'failed';
  }
  /* Finishes the current step of a running job. t = when the step finished (the next step starts then). */
  function stepOnce(sysId, sys, key, job, def, t) {
    var cfg = config(job.mode);
    var i = job.stepIndex;
    var failAt = Math.min(1, job.steps.length - 1);
    if (failMatches(cfg.fail, key) && !failedOnce[tid(sysId, key)] && i === failAt) {
      failedOnce[tid(sysId, key)] = true;
      var label = job.steps[i] ? job.steps[i].label : 'this step';
      return failJob(sys, key, job, def, 'This run stopped at “' + label + '” because the demo is set to show a failed run. Run it again to continue.', t);
    }
    if (job.signature !== null && job.signature !== undefined) {
      var sig = model().jobSignature(sys, key);
      if (sig !== job.signature) return failJob(sys, key, job, def, 'The system changed during this run. Check the latest changes, then run it again.', t);
    }
    var content = model().contentFor(sys, model().jobContentKey(key));
    job.steps[i].status = 'done';
    model().callOnStep(def, sys, job.steps[i], i, content);
    if (i + 1 >= job.steps.length) {
      model().finishJob(sys, key, t, i + 1);
      if (String(key).indexOf('approval.') !== 0) model().notify(sys, (def.title || key) + ' finished.', null);
      return 'done';
    }
    job.stepIndex = i + 1;
    job.steps[i + 1].status = 'running';
    job.stepStartedAt = t;
    job.progress = U.pct(i + 1, job.steps.length);
    return 'step';
  }
  function stepMs(job, cfg) { var s = job.steps[job.stepIndex]; return (s && typeof s.ms === 'number' ? s.ms : 1200) * cfg.factor; }
  function schedule(sysId, key) {
    clearTimer(sysId, key);
    var job = getJob(sysId, key);
    if (!job || job.status !== 'running' || !R.jobDefs[key]) return;
    var cfg = config(job.mode);
    if (cfg.freeze) return;
    var wait = Math.max(0, (job.stepStartedAt || Date.now()) + stepMs(job, cfg) - Date.now());
    var epoch = job.epoch;
    timers[tid(sysId, key)] = setTimeout(function () {
      delete timers[tid(sysId, key)];
      advance(sysId, key, epoch);
    }, wait);
  }
  function advance(sysId, key, epoch) {
    var job = getJob(sysId, key);
    var def = R.jobDefs[key];
    if (!job || !def || job.status !== 'running' || job.epoch !== epoch) return;
    var outcome = null;
    AIAE.store.commit('Job step: ' + key, function (state) {
      var sys = state.systems[sysId];
      var j = sys && sys.jobs[key];
      if (!j || j.status !== 'running' || j.epoch !== epoch) { outcome = 'stale'; return; }
      outcome = stepOnce(sysId, sys, key, j, def, Date.now());
    });
    if (outcome === 'stale' || !outcome) return;
    emit(sysId, key, outcome);
    if (outcome === 'step') schedule(sysId, key);
  }
  /* Runs every remaining step now (speed=instant). */
  function runToEnd(sysId, key) {
    var outcome = null;
    AIAE.store.commit('Run ' + key, function (state) {
      var sys = state.systems[sysId];
      var job = sys && sys.jobs[key];
      var def = R.jobDefs[key];
      if (!job || !def) return;
      var guard = 0;
      outcome = 'step';
      while (job.status === 'running' && outcome === 'step' && guard++ < 500) outcome = stepOnce(sysId, sys, key, job, def, Date.now());
    });
    if (outcome) emit(sysId, key, outcome);
    return outcome;
  }
  /* After a reload: complete the steps whose time has already passed. Returns the last outcome or null. */
  function catchUp(sysId, key) {
    var job = getJob(sysId, key);
    if (!job || job.status !== 'running') return null;
    var cfg = config(job.mode);
    if (cfg.freeze || (job.stepStartedAt || 0) + stepMs(job, cfg) > Date.now()) return null;
    var outcome = null;
    AIAE.store.commit('Resume ' + key, function (state) {
      var sys = state.systems[sysId];
      var j = sys && sys.jobs[key];
      var def = R.jobDefs[key];
      if (!j || !def) return;
      var guard = 0;
      while (j.status === 'running' && guard++ < 500) {
        var due = (j.stepStartedAt || Date.now()) + stepMs(j, cfg);
        if (due > Date.now()) break;
        outcome = stepOnce(sysId, sys, key, j, def, due);
        if (outcome !== 'step') break;
      }
    });
    if (outcome) emit(sysId, key, outcome);
    return outcome;
  }

  /**
   * Starts (or restarts) a job. opts: { group, speed, freeze, fail } — per-job demo settings override the URL.
   * @returns {{sysId:string, key:string, cancel:Function, get:Function}}
   */
  function start(sysId, key, opts) {
    opts = opts || {};
    var def = R.jobDefs[key];
    if (!def) { console.warn('AIAE: no job definition for "' + key + '"'); return handle(sysId, key); }
    if (!AIAE.store.sys(sysId)) { console.warn('AIAE: no lead nurturing system "' + sysId + '" for job "' + key + '"'); return handle(sysId, key); }
    clearTimer(sysId, key);
    var mode = null;
    if (opts.speed !== undefined || opts.freeze !== undefined || opts.fail !== undefined) {
      mode = {};
      if (opts.speed !== undefined) mode.speed = opts.speed;
      if (opts.freeze !== undefined) mode.freeze = opts.freeze;
      if (opts.fail !== undefined) mode.fail = opts.fail;
    }
    AIAE.store.commit('Start ' + (def.title || key), function (state) {
      model().jobRecord(state.systems[sysId], key, { group: opts.group || null, mode: mode });
    });
    emit(sysId, key, 'start');
    var cfg = config(mode);
    if (!cfg.freeze && cfg.factor === 0) runToEnd(sysId, key);
    else schedule(sysId, key);
    return handle(sysId, key);
  }
  /** Starts several jobs side by side (parallel agent cards); 'job-group' fires when all have finished. */
  function startGroup(sysId, keys, opts) {
    opts = opts || {};
    var group = opts.group || keys.join('+');
    keys.forEach(function (k) { start(sysId, k, Object.assign({}, opts, { group: group })); });
    return { sysId: sysId, group: group, keys: keys.slice(), cancel: function () { keys.forEach(function (k) { cancel(sysId, k); }); } };
  }
  /** Cancels a running job. Nothing from the run is applied (complete() is never called). */
  function cancel(sysId, key) {
    clearTimer(sysId, key);
    var job = getJob(sysId, key);
    if (!job || job.status !== 'running') return false;
    AIAE.store.commit('Cancel ' + key, function (state) {
      var sys = state.systems[sysId];
      var j = sys.jobs[key];
      j.status = 'cancelled';
      j.epoch += 1;
      j.finishedAt = Date.now();
      j.error = null;
      j.steps.forEach(function (s) { if (s.status === 'running') s.status = 'cancelled'; });
      var def = R.jobDefs[key] || {};
      model().audit(sys, j.finishedAt, { type: 'human', id: (state.session && state.session.userId) || 'p-priya' }, 'cancelled', null, (def.title || key) + ' cancelled. Nothing from this run was applied.');
    });
    emit(sysId, key, 'cancelled');
    return true;
  }
  /** Picks up running jobs of one system after a load or a fast-forward. */
  function resume(sysId) {
    var sys = AIAE.store.sys(sysId);
    if (!sys || !sys.jobs) return;
    Object.keys(sys.jobs).forEach(function (key) {
      var job = sys.jobs[key];
      if (!job || job.status !== 'running' || !R.jobDefs[key] || timers[tid(sysId, key)]) return;
      var cfg = config(job.mode);
      if (cfg.freeze) return;
      if (cfg.factor === 0) { runToEnd(sysId, key); return; }
      var outcome = catchUp(sysId, key);
      if (outcome === null || outcome === 'step') schedule(sysId, key);
    });
  }
  function resumeAll() {
    var st = AIAE.store.get();
    if (!st || !st.systems) return;
    Object.keys(st.systems).forEach(resume);
  }

  /* ---------------------------------------------------------------- simulated approvers: 'approval.<gate>' */
  function personaApprovers(sys, gate) {
    var out = [];
    AIAE.lifecycle.pendingRoles(sys, gate).forEach(function (role) {
      model().approverIds(sys, role).forEach(function (id) {
        if (!model().isDemoUser(id) && !out.some(function (x) { return x.id === id; })) out.push({ id: id, role: role });
      });
    });
    return out;
  }
  AIAE.GATE_ORDER.forEach(function (gate) {
    AIAE.defineJob('approval.' + gate, {
      agent: 'Approvals',
      title: 'Approval: ' + AIAE.GATES[gate].label,
      steps: function (sys) {
        var people = personaApprovers(sys, gate);
        var names = people.map(function (p) { return model().personName(p.id); });
        var first = names[0] || 'The approver';
        return [
          { id: 'record', label: 'Request recorded for ' + (names.join(' and ') || 'the approvers'), ms: 900, detail: 'Visible in the approvals inbox' },
          { id: 'review', label: first + ' is reviewing', ms: 1900, detail: 'Checking the readiness items and the version' },
          { id: 'decide', label: 'Recording the decision', ms: 800, detail: 'Linked to Version ' + sys.revision.working }
        ];
      },
      signature: function (sys) { var g = sys.gates[gate]; return sys.revision.working + '|' + (g && g.status === 'awaiting' ? 'awaiting' : (g ? g.status : '')); },
      complete: function (sys) {
        var g = sys.gates[gate];
        if (!g || g.status !== 'awaiting') return;
        AIAE.lifecycle.pendingRoles(sys, gate).forEach(function (role) {
          var id = model().approverIds(sys, role).filter(function (x) { return !model().isDemoUser(x); })[0];
          if (id) AIAE.lifecycle.approve(sys, gate, { by: id, role: role, comment: 'Reviewed and approved.', requestOthers: false });
        });
      }
    });
  });

  AIAE.jobs = {
    start: start, startGroup: startGroup, cancel: cancel, retry: start, resume: resume, resumeAll: resumeAll,
    stopTimers: stopTimers,
    /** Programmatic demo settings (the tour and tests use these); pass null to fall back to the URL. */
    configure: function (o) {
      o = o || {};
      ['speed', 'freeze', 'fail'].forEach(function (k) { if (k in o) overrides[k] = o[k]; });
      if ('fail' in o) failedOnce = {};
      return config();
    },
    config: config,
    get: function (sys, key) {
      var j = sys && sys.jobs ? sys.jobs[key] : null;
      return j || { key: key, status: 'idle', stepIndex: 0, progress: 0, steps: [], error: null };
    },
    status: function (sys, key) { var j = sys && sys.jobs ? sys.jobs[key] : null; return j ? j.status : 'idle'; },
    isRunning: function (sys, key) { var j = sys && sys.jobs ? sys.jobs[key] : null; return !!(j && j.status === 'running'); },
    running: function (sys) { return sys && sys.jobs ? Object.keys(sys.jobs).filter(function (k) { return sys.jobs[k].status === 'running'; }) : []; },
    forStage: function (sys, stageKey) {
      return sys && sys.jobs ? Object.keys(sys.jobs).filter(function (k) { return model().jobStage(k) === stageKey; }).map(function (k) { return sys.jobs[k]; }) : [];
    },
    defined: function (key) { return !!R.jobDefs[key]; },
    _timers: timers
  };
})();
