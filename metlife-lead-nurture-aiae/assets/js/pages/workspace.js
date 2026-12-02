/* AIAE Lead Management — pages/workspace.js. Owner: package B1.
 * S47 workspace settings: ?tab=people|approvers|repos|about. Editable defaults are kept in the session. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var TABS = [{ key: 'people', label: 'People & access' }, { key: 'approvers', label: 'Approvers & substitutes' }, { key: 'repos', label: 'Repositories' }, { key: 'about', label: 'About this region' }];
  var ROLES = ['businessOwner', 'techLead', 'dataOwner', 'designReviewers', 'securityOwner', 'prReviewer', 'qaLead', 'governanceOwner', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner', 'compliance'];
  var MEMBER_ROLES = ['requester', 'viewer', 'businessOwner', 'techLead', 'dataOwner', 'designReviewer', 'securityOwner', 'prReviewer', 'qaLead', 'governanceOwner', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner', 'compliance'];
  var DECIDES = {
    businessOwner: 'Business scope, requirements, expected results and acceptance', techLead: 'Technical feasibility of requirements and repository baseline', dataOwner: 'Context package and data design', designReviewers: 'Design and build plan',
    securityOwner: 'Security checks on designs and MetLife UAT deployment', prReviewer: 'Code changes', qaLead: 'Test and UAT cases and their expected results', governanceOwner: 'MetLife registration and the ARB decision', uatTech: 'Test release and user testing sign-off',
    uatBiz: 'User testing sign-off', deploymentOwner: 'Hand over and MetLife UAT deployment', opsOwner: 'Monitoring and roll-back', compliance: 'Consent and outreach changes'
  };

  function baseWs(ctx) { return AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {}; }
  function settingsOverride(ctx) { return ((ctx.session.p_wsSettings || {})[baseWs(ctx).id]) || {}; }
  function ws(ctx) {
    var base = baseWs(ctx), o = settingsOverride(ctx), out = U.clone(base);
    out.department = o.department || base.department;
    out.description = o.description || base.description;
    out.repoDefaults = Object.assign({}, base.repoDefaults || {}, o.repoDefaults || {});
    var memberOverride = ((ctx.session.p_wsMembers || {})[base.id]);
    out.members = memberOverride ? U.clone(memberOverride) : U.clone(base.members || []);
    return out;
  }
  function tabOf(ctx) { var t = ctx.params.tab; return TABS.some(function (x) { return x.key === t; }) ? t : 'people'; }
  function roleLabel(r) { return AIAE.model.roleLabel(r); }
  function override(ctx) { var o = ctx.session.p_wsApprovers || {}; return o[ws(ctx).id] || {}; }
  function approverOf(ctx, role) {
    var o = override(ctx)[role];
    if (o && o.person) return o.person;
    var v = (ws(ctx).approverDefaults || {})[role];
    return Array.isArray(v) ? v[v.length - 1] : v;
  }
  function substituteOf(ctx, role) {
    var o = override(ctx)[role];
    if (o && o.sub !== undefined) return o.sub || null;
    return (ws(ctx).substitutes || {})[role] || null;
  }
  function wsPeople(ctx) { return (ws(ctx).members || []).map(function (m) { return AIAE.person(m.userId); }).filter(Boolean); }

  function groupLabel(w, id) {
    var g = (w.ssoGroups || []).filter(function (x) { return x.id === id; })[0];
    var label = g ? g.label : String(id || '').split('-').pop();
    return label.replace(/^Lead Management\s+/i, '').replace(/^Digital Sales\s+/i, '');
  }
  function memberDirectory(ctx) {
    var w = ws(ctx), people = (AIAE.registry && AIAE.registry.people) || {};
    return Object.keys(people).map(function (id) { return AIAE.person(id); }).filter(function (p) { return p && p.market === w.market; }).sort(function (a, b) { return a.name.localeCompare(b.name); });
  }
  function assignedApprovalRoles(ctx, personId) {
    return ROLES.filter(function (r) {
      var v = approverOf(ctx, r);
      return (Array.isArray(v) ? v : [v]).indexOf(personId) !== -1;
    });
  }
  function personCell(ctx, p) {
    return h`<span class="p-workspace-person">${ctx.ui.avatar(p, { size: 28, decorative: true })}<span><span class="p-workspace-person__name">${p.name}${ctx.user && ctx.user.id === p.id ? h` <span class="c-you">You</span>` : ''}</span><span class="p-workspace-person__title">${p.title || ''}</span></span></span>`;
  }

  function people(ctx) {
    var ui = ctx.ui, w = ws(ctx);
    var rows = (w.members || []).map(function (m) {
      var p = AIAE.person(m.userId) || { name: m.userId };
      return h`<tr data-member="${m.userId}"><th scope="row">${personCell(ctx, p)}</th>
        <td data-label="Roles"><span class="p-workspace-roles">${(m.roles || []).map(function (r) { return ui.tag({ label: roleLabel(r), tone: r === 'viewer' ? null : 'info' }); })}</span></td>
        <td data-label="Access group"><span class="p-workspace-access">${groupLabel(w, m.ssoGroup)}</span></td>
        <td class="p-workspace-member-actions" data-label="Actions">${ui.iconButton({ label: 'Edit ' + p.name, icon: 'edit', size: 'sm', action: 'p-workspace-edit-member', data: { member: m.userId } })}${ui.iconButton({ label: 'Remove ' + p.name, icon: 'trash', size: 'sm', action: 'p-workspace-remove-member', data: { member: m.userId } })}</td></tr>`;
    });
    return h`<section class="p-workspace-card p-workspace-members" data-tour="members" aria-labelledby="p-ws-members">
      <header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title" id="p-ws-members">People</h2><p class="p-workspace-card__sub">${U.plural((w.members || []).length, 'person', 'people')} · workspace roles determine access.</p></div><div class="p-workspace-card__actions">${ui.button({ label: 'Add person', variant: 'primary', size: 'sm', icon: 'plus', action: 'p-workspace-add-member' })}</div></header>
      <div class="c-table-wrap"><table class="c-table"><caption class="sr-only">People with access</caption><thead><tr><th scope="col">Person</th><th scope="col">Roles</th><th scope="col">Access group</th><th scope="col" class="is-num">Actions</th></tr></thead><tbody>${rows}</tbody></table></div>
    </section>`;
  }

  function memberForm(ctx, member) {
    var ui = ctx.ui, w = ws(ctx), editing = !!member;
    var used = (w.members || []).map(function (m) { return m.userId; });
    var directory = memberDirectory(ctx).filter(function (p) { return editing || used.indexOf(p.id) === -1; });
    var roles = member ? member.roles || [] : [];
    return h`<div class="p-workspace-form">
      ${ui.select({ name: 'person', label: 'Person', value: member ? member.userId : '', disabled: editing, placeholder: 'Select an approved directory user', options: directory.map(function (p) { return { value: p.id, label: p.name + ' · ' + p.title }; }) })}
      ${ui.chipSelect({ name: 'roles', label: 'Roles', value: roles, options: MEMBER_ROLES.map(function (r) { return { value: r, label: roleLabel(r) }; }) })}
      ${ui.select({ name: 'group', label: 'Access group', value: member ? member.ssoGroup : '', placeholder: 'Select an access group', options: (w.ssoGroups || []).map(function (g) { return { value: g.id, label: groupLabel(w, g.id) }; }) })}
    </div>`;
  }
  function saveMember(ctx, member, data) {
    var wid = baseWs(ctx).id, current = ws(ctx).members || [], id = member ? member.userId : String(data.person || '');
    var roles = Array.isArray(data.roles) ? data.roles : (data.roles ? [data.roles] : []);
    var group = String(data.group || '');
    if (!id || !roles.length || !group) { ctx.ui.toast({ tone: 'warning', text: 'Choose a person, at least one role and an access group.' }); return false; }
    ctx.store.commit(member ? 'Edit workspace member' : 'Add workspace member', function (st) {
      var next = U.clone(current).filter(function (m) { return m.userId !== id; });
      next.push({ userId: id, roles: roles, ssoGroup: group });
      st.session.p_wsMembers = st.session.p_wsMembers || {};
      st.session.p_wsMembers[wid] = next;
    });
    ctx.ui.toast({ tone: 'success', text: member ? 'Access updated.' : 'Person added to the workspace.' });
    return true;
  }
  function approvers(ctx) {
    var ui = ctx.ui;
    var rows = ROLES.map(function (r) {
      var sub = substituteOf(ctx, r);
      return h`<tr><th scope="row"><span class="p-workspace-rolename">${roleLabel(r)}</span><span class="p-workspace-sub">${DECIDES[r]}</span></th>
        <td>${ui.personChip(approverOf(ctx, r), null, { title: true, ctx: ctx })}</td>
        <td>${sub ? ui.personChip(sub, null, { title: true }) : h`<span class="u-subtle">No substitute</span>`}</td>
        <td class="is-num">${ui.button({ label: 'Change', ariaLabel: 'Change approver and substitute for ' + roleLabel(r), variant: 'tertiary', size: 'sm', action: 'p-workspace-edit-role', data: { role: r } })}</td></tr>`;
    });
    return h`<section class="p-workspace-card" aria-labelledby="p-ws-appr">
      <header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title" id="p-ws-appr">Approvers and substitutes</h2><p class="p-workspace-card__sub">New lead management systems start with these approvers. A substitute can approve while the approver is away. Each system can change its own approvers in its settings.</p></div></header>
      <div class="c-table-wrap"><table class="c-table"><caption class="sr-only">Approvers</caption><thead><tr><th scope="col">Decision</th><th scope="col">Approver</th><th scope="col">Substitute</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead><tbody>${rows}</tbody></table></div>
    </section>`;
  }
  function repos(ctx) {
    var ui = ctx.ui, w = ws(ctx), d = w.repoDefaults || {};
    var sys = ctx.lifecycle.systemsInWorkspace(ctx.state, w.id);
    return h`<div class="p-workspace-repos">
      <section class="p-workspace-card p-workspace-provider" aria-labelledby="p-ws-azure">
        <header class="p-workspace-card__head"><span class="p-workspace-provider__logo" aria-hidden="true">${ui.icon('git-branch', { size: 20 })}</span><div><h2 class="p-workspace-card__title" id="p-ws-azure">Azure Repos</h2><p class="p-workspace-card__sub">Organisation <strong>${d.org}</strong> · area ${d.project}</p></div><div class="p-workspace-card__actions">${ui.statusChip('connected')}${ui.button({ label: 'Edit defaults', variant: 'secondary', size: 'sm', icon: 'edit', action: 'p-workspace-edit-repo' })}</div></header>
        <p class="p-workspace-text">AIAE works on its own branch in each repository and proposes every change for code review. It never changes the main branch directly.</p>
        <h3 class="p-workspace-h3">Repositories used by systems here</h3>
        ${sys.length ? h`<ul class="p-workspace-repolist">${sys.map(function (s) { return h`<li><span class="u-mono">${s.repo.name || s.id}</span><a href="${ctx.nav.systemHref(s, { view: 'settings', section: 'repository' })}">${s.shortName || s.name}</a></li>`; })}</ul>` : h`<p class="u-subtle">No systems yet.</p>`}
      </section>
      </div>`;
  }
  function about(ctx) {
    var ui = ctx.ui, w = ws(ctx), m = AIAE.market(w.market) || {};
    var dates = (m.keyDates || []).map(function (k) {
      var when = k.date ? fmt(k.date) : fmt(k.from) + ' – ' + fmt(k.to);
      return { label: k.label, value: when };
    });
    return h`<div class="p-workspace-about">
      <section class="p-workspace-card"><header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title">${w.instance}</h2><p class="p-workspace-card__sub">Region is fixed. Workspace details can be edited.</p></div>${ui.button({ label: 'Edit details', variant: 'secondary', size: 'sm', icon: 'edit', action: 'p-workspace-edit-about' })}</header>
        ${ui.dl([{ label: 'Region', value: m.name }, { label: 'Phase', value: m.phaseLabel + ' · ' + m.phaseNote }, { label: 'Department', value: w.department }, { label: 'Time zone', value: m.tzLabel }, { label: 'Channels', value: (m.channels || []).map(function (c) { return c.label + (c.tier === 'future' ? ' (future)' : ''); }).join(' · ') }])}
        <p class="p-workspace-text">${w.description}</p>
      </section>
      <section class="p-workspace-card"><h2 class="p-workspace-card__title">Data stays in the region</h2>
        <p class="p-workspace-text">Lead data, documents, decisions and approvals for ${w.name} stay in the ${w.instance}. Each workspace has its own data, rules and approvers.</p>
        <ul class="p-workspace-regs">${(m.regs || []).map(function (r) { return h`<li>${ui.icon('shield', { size: 14 })}<span>${r.label}</span><span class="u-subtle">${r.note}</span></li>`; })}</ul>
      </section>
      <section class="p-workspace-card"><h2 class="p-workspace-card__title">Key dates</h2>${ui.dl(dates)}</section>
      <section class="p-workspace-card"><h2 class="p-workspace-card__title">Out of scope for this phase</h2><ul class="p-workspace-out">${(m.outOfScope || []).map(function (x) { return h`<li>${x}</li>`; })}</ul></section>
    </div>`;
  }
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function fmt(iso) { var p = String(iso || '').split('-'); return p.length === 3 ? (+p[2]) + ' ' + MONTHS[+p[1] - 1] + ' ' + p[0] : iso; }

  function render(ctx) {
    var ui = ctx.ui;
    var tab = tabOf(ctx);
    var bar = ui.tabs({ id: 'p-workspace-tabs', label: 'Workspace settings', active: tab, items: TABS.map(function (t) { return { key: t.key, label: t.label, href: ctx.nav.href('workspace', t.key === 'people' ? {} : { tab: t.key }) }; }) });
    var body;
    if (ctx.sim === 'loading') body = ui.skeleton({ kind: 'table', count: 6 });
    else if (ctx.sim === 'error') body = ui.errorState({ title: "Workspace settings didn't load", body: 'AIAE could not read the members for this workspace. Nothing was changed. Try again.', retryAction: 'p-workspace-retry' });
    else if (ctx.sim === 'empty') body = ui.emptyState({ illustration: 'inbox', boxed: true, title: 'No access records available', body: 'An administrator can add people and assign workspace roles.' });
    else body = tab === 'approvers' ? approvers(ctx) : tab === 'repos' ? repos(ctx) : tab === 'about' ? about(ctx) : people(ctx);
    return h`${bar}<div class="p-workspace-body">${body}</div>`;
  }

  AIAE.page('workspace', {
    requiresSystem: false,
    layout: 'dashboard',
    title: function (ctx) { return 'Workspace settings · ' + (ws(ctx).name || ''); },
    subtitle: function () { return 'Manage access, approvers and repository defaults.'; },
    headerActions: function (ctx) { return ctx.ui.tag({ label: (AIAE.market(ws(ctx).market) || {}).name + ' workspace · region locked', icon: 'lock' }); },
    render: render,
    actions: {
      'p-workspace-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-workspace-add-member': function (ctx) {
        var ui = ctx.ui;
        ui.sheet.open({ title: 'Add person', description: 'Choose a ' + (AIAE.market(ws(ctx).market) || {}).name + ' directory user, their roles and access group.', body: memberForm(ctx, null), primary: 'Add person', secondary: 'Cancel', onPrimary: function (d) { return saveMember(ctx, null, d); } });
      },
      'p-workspace-edit-member': function (ctx, el) {
        var id = el.getAttribute('data-member'), member = (ws(ctx).members || []).filter(function (m) { return m.userId === id; })[0];
        if (!member) return;
        ctx.ui.sheet.open({ title: 'Edit access', description: (AIAE.person(id) || { name: id }).name, body: memberForm(ctx, member), primary: 'Save changes', secondary: 'Cancel', onPrimary: function (d) { return saveMember(ctx, member, d); } });
      },
      'p-workspace-remove-member': function (ctx, el) {
        var id = el.getAttribute('data-member'), p = AIAE.person(id) || { name: id };
        if (ctx.user && ctx.user.id === id) { ctx.ui.toast({ tone: 'warning', text: 'You cannot remove your own access.' }); return; }
        var assigned = assignedApprovalRoles(ctx, id);
        if (assigned.length) { ctx.ui.toast({ tone: 'warning', text: 'Change this person’s approval assignments before removing access.' }); return; }
        ctx.ui.confirm({ title: 'Remove ' + p.name + '?', body: 'This removes their access to this workspace.', tone: 'danger', confirmLabel: 'Remove access' }).then(function (ok) {
          if (!ok) return;
          var wid = baseWs(ctx).id, current = ws(ctx).members || [];
          ctx.store.commit('Remove workspace member', function (st) {
            st.session.p_wsMembers = st.session.p_wsMembers || {};
            st.session.p_wsMembers[wid] = U.clone(current).filter(function (m) { return m.userId !== id; });
          });
          ctx.ui.toast({ tone: 'success', text: p.name + ' removed.' });
        });
      },
      'p-workspace-edit-about': function (ctx) {
        var ui = ctx.ui, w = ws(ctx);
        ui.modal.open({
          title: 'Edit workspace details', description: 'The ' + (AIAE.market(w.market) || {}).name + ' region and AIAE instance stay fixed.',
          body: h`<div class="p-workspace-form">${ui.input({ name: 'department', label: 'Department', placeholder: 'Digital Marketing', value: w.department })}${ui.textarea({ name: 'description', label: 'Description', placeholder: 'Describe how your team uses this workspace.', rows: 3, value: w.description })}</div>`,
          primary: { label: 'Save changes', icon: 'check' }, secondary: 'Cancel'
        }).then(function (v) {
          if (v !== 'primary') return;
          var d = ui.modal.lastData || {}, wid = baseWs(ctx).id;
          ctx.store.commit('Update workspace details', function (st) {
            st.session.p_wsSettings = st.session.p_wsSettings || {};
            st.session.p_wsSettings[wid] = st.session.p_wsSettings[wid] || {};
            st.session.p_wsSettings[wid].department = String(d.department || w.department).trim();
            st.session.p_wsSettings[wid].description = String(d.description || w.description).trim();
          });
          ui.toast({ tone: 'success', text: 'Workspace details updated.' });
        });
      },
      'p-workspace-edit-repo': function (ctx) {
        var ui = ctx.ui, w = ws(ctx), repo = w.repoDefaults || {};
        ui.modal.open({
          title: 'Edit repository defaults', description: 'New systems use these Azure Repos values. Existing systems keep their own repository.',
          body: h`<div class="p-workspace-form">${ui.input({ name: 'org', label: 'Organisation', placeholder: 'metlife-digital', value: repo.org || '' })}${ui.input({ name: 'area', label: 'Azure DevOps area', placeholder: 'Digital Sales', value: repo.project || '' })}</div>`,
          primary: { label: 'Save defaults', icon: 'check' }, secondary: 'Cancel'
        }).then(function (v) {
          if (v !== 'primary') return;
          var d = ui.modal.lastData || {}, wid = baseWs(ctx).id;
          ctx.store.commit('Update repository defaults', function (st) {
            st.session.p_wsSettings = st.session.p_wsSettings || {};
            st.session.p_wsSettings[wid] = st.session.p_wsSettings[wid] || {};
            st.session.p_wsSettings[wid].repoDefaults = { org: String(d.org || repo.org || '').trim(), project: String(d.area || repo.project || '').trim() };
          });
          ui.toast({ tone: 'success', text: 'Repository defaults updated for new systems.' });
        });
      },
      'p-workspace-edit-role': function (ctx, el) {
        var ui = ctx.ui, role = el.getAttribute('data-role'), list = wsPeople(ctx);
        var subList = [{ id: '', name: 'No substitute' }].concat(list);
        ui.sheet.open({
          title: 'Change ' + roleLabel(role), description: DECIDES[role] + '. Applies to new systems in ' + ws(ctx).name + '.',
          body: h`<div class="p-workspace-form">${ui.peoplePicker({ name: 'person', label: 'Approver', people: list, value: approverOf(ctx, role) })}
            ${ui.select({ name: 'sub', label: 'Substitute', value: substituteOf(ctx, role) || '', options: subList.map(function (p) { return { value: p.id, label: p.name }; }) })}</div>`,
          primary: 'Save', secondary: 'Cancel'
        }).then(function (v) {
          if (v !== 'primary') return;
          var d = ui.modal.lastData || {};
          var wid = ws(ctx).id;
          ctx.store.commit('Change approver', function (st) {
            st.session.p_wsApprovers = st.session.p_wsApprovers || {};
            st.session.p_wsApprovers[wid] = st.session.p_wsApprovers[wid] || {};
            st.session.p_wsApprovers[wid][role] = { person: d.person || approverOf(ctx, role), sub: d.sub || '' };
          });
          ui.toast({ tone: 'success', text: roleLabel(role) + ' updated for new systems.' });
        });
      }
    }
  });
})();
