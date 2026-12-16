/* AIAE project audit history. Records saved actions, not form values or credentials. */
(function () {
  'use strict';
  var A = window.AIAE;
  var ignored = new Set(['audit', 'jobs', 'updatedAt', 'checkpoint', 'lastVisited']);
  var background = {
    'Prepare task-wise build': ['build', 'tasks'],
    'Start dependency-aware build': ['build', 'tasks'],
    'Start local task checks': ['build', 'tasks'],
    'Record actual local task results': ['build', 'tasks'],
    'Record final regression evidence': ['test', 'final'],
    'Record regression execution failure': ['test', 'final'],
    'Add authentication to requirement scope': ['requirements', 'review']
  };
  var gateViews = { context:'analysis', requirements:'review', data:'model', design:'architecture', testCases:'cases', preview:'prototype', synthetic:'data', plan:'plan', code:'tasks', uatRelease:'final', golive:'handover' };
  function signature(sys) {
    return JSON.stringify(sys, function (key, value) { return this === sys && ignored.has(key) ? undefined : value; });
  }
  function screen(page, view, variant, sys) {
    var access = A.workspaceAccess, stage = access.stageFor(page);
    var specific = stage && variant && access.screens(stage).find(function (item) { return item.key === variant; });
    var label = specific?.label || A.routeTitle(page, view, sys);
    if (page === 'system') label = { overview:'System home', settings:'System settings' }[view] || label;
    if (stage && stage.key !== 'project' && stage.key !== 'improvements' && label !== stage.label &&
        (stage.views.length === 1 || /^(Overview|Review|Plan|Tasks|Dataset)$/.test(label))) label = stage.label + ' · ' + label;
    return { page:page, view:view, variant:specific?.key || null, label:label };
  }
  function gateScreen(event, sys) {
    var gate = A.GATES[event.gate], stage = gate && A.stage(gate.stage);
    var page = gate?.page || stage?.page;
    return page ? screen(page,gateViews[event.gate] || stage?.views[0]?.key,null,sys) : null;
  }
  function actorName(actor) {
    if (!actor) return 'Not recorded';
    if (actor.name) return actor.name;
    if (actor.type === 'human') return A.person(actor.id)?.name || actor.id || 'Unknown user';
    return 'AIAE';
  }
  function before(state, label) {
    if (!state.session.signedIn || !label || /^(?:Job step: |(?:Run|Resume) [\w-]+\.[\w.-]+$)/.test(label)) return null;
    var ctx = A.ctx();
    var ids = ctx.sys ? [ctx.sys.id] : Object.keys(state.systems);
    var automatic = background[label];
    var where = ctx.pageKey==='system' && ctx.view==='logs'
      ? screen('improvements',A.logReview.logType(ctx),null,ctx.sys)
      : automatic ? screen(automatic[0],automatic[1],null,ctx.sys) : screen(ctx.pageKey,ctx.view,ctx.params.kind || ctx.params.surface,ctx.sys);
    return { where:where, actor:automatic || label === 'AIAE reply' ? {type:'system',id:'aiae',name:'AIAE'} : {type:'human',id:ctx.user?.id,name:ctx.user?.name},
      existing:new Set(Object.keys(state.systems)), projects:ids.map(function (id) {
        var sys = state.systems[id];
        return { id:id, signature:signature(sys), auditCount:sys.audit?.length || 0 };
      }) };
  }
  function record(state,label,change) {
    var targets = change.projects.concat(Object.keys(state.systems).filter(function (id) { return !change.existing.has(id); }).map(function (id) { return {id:id,auditCount:0}; }));
    targets.forEach(function (target) {
      var sys = state.systems[target.id];
      if (!sys) return;
      var added = (sys.audit || []).slice(target.auditCount);
      added.forEach(function (entry) {
        if (!entry.actor) return;
        entry.actor = Object.assign({},entry.actor,{name:actorName(entry.actor)});
        if (!entry.screen && entry.actor.type === 'human') entry.screen = change.where;
      });
      if (added.some(function (entry) { return entry.actor?.type === change.actor.type; }) || target.signature === signature(sys)) return;
      (sys.audit || (sys.audit = [])).push({ id:A.util.uid('aud'), at:Date.now(), actor:change.actor, action:label, screen:change.where,
        gate:null, version:sys.revision?.working || 1, detail:'' });
    });
  }
  var columns = [
    {key:'time',label:'Timestamp (UTC)',className:'u-tabular'},
    {key:'actor',label:'Changed by'},
    {key:'screen',label:'Screen'},
    {key:'action',label:'Change'}
  ];
  function rows(ctx) {
    var access = A.workspaceAccess;
    if (!ctx.session.signedIn || !ctx.sys || !access.canView(ctx,access.stageFor('system'),'audit')) return [];
    return (ctx.sys.audit || []).slice().reverse().sort(function (a,b) { return (b.at || 0) - (a.at || 0); }).flatMap(function (entry) {
      var scoped = gateScreen(entry,ctx.sys), where = entry.screen || scoped;
      var permitted = [where,scoped].every(function (item) {
        if (!item) return true;
        var stage = access.stageFor(item.page);
        return access.canView(ctx,stage,item.view) && (!item.variant || access.visible(ctx,stage).some(function (v) { return v.key === item.variant; }));
      });
      if (!permitted) return [];
      var at = Number(entry.at), date = at > 0 && new Date(at);
      return [{id:entry.id, time:date && Number.isFinite(date.valueOf()) ? date.toISOString().slice(0,19).replace('T',' ') : 'Not recorded',
        actor:actorName(entry.actor), screen:where?.label || 'Project', action:entry.action || 'Change recorded'}];
    });
  }
  A.projectAudit = {before:before,record:record,rows:rows,columns:columns};
})();
