/* AIAE Lead Management — pages/workspace.js. Owner: package B1.
 * Workspace settings: manage people and access. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var ROLES = ['businessOwner', 'techLead', 'dataOwner', 'designReviewers', 'securityOwner', 'prReviewer', 'qaLead', 'governanceOwner', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner', 'compliance'];
  var access = AIAE.workspaceAccess;
  var MEMBER_ROLES = Object.keys(access.roles);
  function admin(ctx) { return ctx.session.signedIn && access.isAdmin(ctx.user,baseWs(ctx).id,ctx.session); }
  function baseWs(ctx) { return AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {}; }
  function ws(ctx) {
    var base = baseWs(ctx), out = U.clone(base);
    out.members = access.members(ctx.session, base);
    return out;
  }
  function roleLabel(r) { return access.roles[r]; }
  function override(ctx) { var o = ctx.session.p_wsApprovers || {}; return o[ws(ctx).id] || {}; }
  function approverOf(ctx, role) {
    var o = override(ctx)[role];
    if (o && o.person) return o.person;
    var v = (ws(ctx).approverDefaults || {})[role];
    return Array.isArray(v) ? v[v.length - 1] : v;
  }
  function assignedApprovalRoles(ctx, personId) {
    return ROLES.filter(function (r) {
      var v = approverOf(ctx, r);
      return (Array.isArray(v) ? v : [v]).indexOf(personId) !== -1;
    });
  }
  function personCell(ctx, p) {
    return h`<span class="p-workspace-person">${ctx.ui.avatar(p, { size: 28, decorative: true })}<span><span class="p-workspace-person__name">${p.name}${ctx.user && ctx.user.id === p.id ? h` <span class="c-you">You</span>` : ''}</span><span class="p-workspace-person__title">${p.name !== p.email ? p.email || p.title || '' : ''}</span></span></span>`;
  }

  function people(ctx) {
    var ui = ctx.ui, w = ws(ctx);
    var rows = (w.members || []).map(function (m) {
      var p = AIAE.person(m.userId) || { name: m.userId };
      return h`<tr data-member="${m.userId}"><th scope="row">${personCell(ctx, p)}</th>
        <td data-label="Roles"><span class="p-workspace-roles">${access.isAdmin(p,w.id,ctx.session) ? ui.tag({label:p.admin?'Regional admin':'Market admin',tone:'info'}) : access.ownerRoles(m).length ? access.ownerRoles(m).map(function (r) { return ui.tag({label:roleLabel(r),tone:'info'}); }) : 'No owner role'}</span></td>
        ${admin(ctx) ? h`<td class="p-workspace-member-actions" data-label="Actions"><span>${ui.iconButton({ label: 'Edit ' + p.name, icon: 'edit', size: 'sm', action: 'p-workspace-edit-member', data: { member: m.userId } })}${ui.iconButton({ label: 'Remove ' + p.name, icon: 'trash', size: 'sm', action: 'p-workspace-remove-member', data: { member: m.userId } })}</span></td>` : ''}</tr>`;
    });
    return h`<section class="p-workspace-card p-workspace-members" data-tour="members" aria-labelledby="p-ws-members">
      <header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title" id="p-ws-members">People &amp; access</h2><p class="p-workspace-card__sub">${U.plural((w.members || []).length, 'person', 'people')} · workspace roles determine access.</p></div>${admin(ctx) ? h`<div class="p-workspace-card__actions">${ui.button({label:'Manage role access',size:'sm',variant:'secondary',href:'#role-access-title'})}${ui.button({label:'Create user',variant:'primary',size:'sm',icon:'plus',action:'p-workspace-create-user'})}</div>` : ''}</header>
      <div class="c-table-wrap"><table class="c-table"><caption class="sr-only">People with access</caption><thead><tr><th scope="col">Person</th><th scope="col">Roles</th>${admin(ctx) ? h`<th scope="col" class="p-workspace-member-actions">Actions</th>` : ''}</tr></thead><tbody>${rows}</tbody></table></div>
    </section>`;
  }

  function roleSettings(ctx) {
    var configured = ctx.session.p_wsRoleScreens?.[ws(ctx).id] || {};
    return h`<section class="p-workspace-card" aria-labelledby="role-access-title">
      <div><h2 class="p-workspace-card__title" id="role-access-title">Role access</h2>
      <p class="p-workspace-card__sub">Choose which project screens each role can open in this workspace.</p></div>
      ${MEMBER_ROLES.map(function (role) {
        var count = configured[role]?.length ?? access.stages().reduce(function (n, stage) { return n + access.screens(stage).length; }, 0);
        return h`<div class="p-workspace-role-row"><div><strong>${roleLabel(role)}</strong><p class="p-workspace-card__sub">${U.plural(count,'screen')}</p></div>
          ${ctx.ui.button({label:'Edit screens',ariaLabel:'Edit screens for '+roleLabel(role),size:'sm',variant:'secondary',action:'p-workspace-role-access',data:{role:role}})}</div>`;
      })}</section>`;
  }
  function editScreens(ctx, el) {
    var role = el.dataset.role, wid = ws(ctx).id;
    if (!admin(ctx) || !MEMBER_ROLES.includes(role)) return;
    var grants = ctx.session.p_wsRoleScreens?.[wid]?.[role];
    var body = h`<div class="p-workspace-form">${access.stages().map(function (stage) {
      return h`<fieldset class="p-workspace-screen-group"><legend>${stage.label}</legend>
        ${access.screens(stage).map(function (screen) {
          var id = stage.key+'.'+screen.key;
          return h`<label><input type="checkbox" name="screens" value="${id}" ${U.raw(!grants || grants.includes(id) ? 'checked' : '')}> ${screen.label}</label>`;
        })}</fieldset>`;
    })}</div>`;
    ctx.ui.sheet.open({title:roleLabel(role)+' screen access',description:'Select the screens people with this role can open.',body:body,primary:'Save access',secondary:'Cancel',onPrimary:function (data) {
      if (!admin(AIAE.ctx())) return false;
      ctx.store.commit('Save role screen access',function (st) {
        var policies = st.session.p_wsRoleScreens ||= {};
        (policies[wid] ||= {})[role] = [].concat(data.screens || []);
      });
      ctx.ui.toast({tone:'success',text:'Screen access saved.'});
    }});
  }
  function memberForm(ctx, member) {
    var ui = ctx.ui;
    var roles = access.ownerRoles(member);
    return h`<div class="p-workspace-form">
      ${!member ? h`
        ${ui.input({name:'name',label:'Name (optional)',placeholder:'Hana Mori'})}
        ${ui.input({name:'email',label:'Email address',type:'email',required:true,placeholder:'hana.mori@example.com',autocomplete:'off'})}
        ${ui.input({name:'password',label:'Password',type:'password',required:true,autocomplete:'new-password'})}
      ` : ''}
      ${ui.select({name:'role',label:'Role',required:true,placeholder:'Select a role',value:roles.length === 1 ? roles[0] : '',options:MEMBER_ROLES.map(function (r) { return {value:r,label:roleLabel(r)}; })})}
      ${!member ? h`<p class="c-field-error" role="alert" hidden></p>` : ''}
    </div>`;
  }
  function saveMember(ctx, member, data, account) {
    var live = AIAE.ctx(), wid = baseWs(ctx).id, current = ws(live).members;
    var id = member?.userId || account.person.id;
    var role = data.role;
    if (!admin(live) || live.session.workspaceId !== wid) return false;
    var existing = current.find(function (m) { return m.userId === id; });
    if (member && !existing) return false;
    if (!MEMBER_ROLES.includes(role)) {
      ctx.ui.toast({tone:'warning',text:'Choose a role.'});
      return false;
    }
    ctx.store.commit(member ? 'Edit workspace member' : 'Add workspace member', function (st) {
      var next = U.clone(current).filter(function (m) { return m.userId !== id; });
      var saved = Object.assign({}, existing, {userId:id, roles:existing?.roles || [role], screenRoles:[role]});
      if (account) saved.account = account;
      next.push(saved);
      st.session.p_wsMembers = st.session.p_wsMembers || {};
      st.session.p_wsMembers[wid] = next;
    });
    ctx.ui.toast({ tone: 'success', text: member ? 'Access updated.' : 'User created.' });
    return true;
  }
  async function createUser(ctx, data, dialog) {
    var form = dialog.querySelector('form');
    var email = String(data.email || '').trim().toLowerCase(), password = data.password;
    delete data.password;
    if (!admin(AIAE.ctx()) || !email || !password || !form.reportValidity()) return false;
    function emailTaken() {
      return access.localUsers(AIAE.store.session()).some(function (m) { return m.account.person.email === email; }) ||
        Object.values(AIAE.registry.people).some(function (p) { return access.directoryEmail(p) === email; });
    }
    if (emailTaken()) {
      AIAE.a11y.fieldError(form, form.elements.email, 'An account already uses this email address.');
      return false;
    }
    var salt = Array.from(crypto.getRandomValues(new Uint8Array(16)));
    var hash = await access.passwordHash(password, salt);
    if (!dialog.open) return false;
    if (emailTaken()) {
      AIAE.a11y.fieldError(form, form.elements.email, 'An account already uses this email address.');
      return false;
    }
    var w = baseWs(ctx), name = String(data.name || '').trim() || email;
    var person = {id:crypto.randomUUID(),name:name,email:email,market:w.market,workspaceId:w.id};
    if (!saveMember(ctx, null, data, {person:person,salt:salt,hash:hash})) return false;
    form.reset();
    return true;
  }
  function render(ctx) {
    var ui = ctx.ui;
    var body;
    if (ctx.sim === 'loading') body = ui.skeleton({ kind: 'table', count: 6 });
    else if (ctx.sim === 'error') body = ui.errorState({ title: "Admin Settings didn’t load", body: 'AIAE could not read the members for this workspace. Nothing was changed. Try again.', retryAction: 'p-workspace-retry' });
    else if (ctx.sim === 'empty') body = ui.emptyState({ illustration: 'inbox', boxed: true, title: 'No access records available', body: 'An administrator can add people and assign workspace roles.' });
    else body = h`<div class="p-workspace-stack">${people(ctx)}${admin(ctx) ? roleSettings(ctx) : ''}</div>`;
    return h`<div class="p-workspace-body">${body}</div>`;
  }

  AIAE.page('workspace', {
    requiresSystem: false,
    layout: 'dashboard',
    title: function () { return 'Admin Settings'; },
    subtitle: function () { return 'Manage who can access this workspace and what roles they have.'; },
    headerActions: function (ctx) { return ctx.ui.tag({ label: h`${ws(ctx).name}${ctx.regionalAdmin ? ' workspace' : ' · Market locked'}`, icon: ctx.regionalAdmin ? 'users' : 'lock' }); },
    render: render,
    actions: {
      'p-workspace-role-access': editScreens,
      'p-workspace-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-workspace-create-user': function (ctx) {
        if (!admin(ctx)) return;
        ctx.ui.sheet.open({title:'Create user',description:'Set sign-in details and assign access to this workspace.',body:memberForm(ctx,null),primary:'Create user',secondary:'Cancel',onPrimary:function (data, dialog) {
          return createUser(ctx,data,dialog);
        }});
      },
      'p-workspace-edit-member': function (ctx, el) {
        if (!admin(ctx)) return;
        var id = el.getAttribute('data-member'), member = (ws(ctx).members || []).filter(function (m) { return m.userId === id; })[0];
        if (!member) return;
        ctx.ui.sheet.open({ title: 'Edit access', description: (AIAE.person(id) || { name: id }).name, body: memberForm(ctx, member), primary: 'Save changes', secondary: 'Cancel', onPrimary: function (d) { return saveMember(ctx, member, d); } });
      },
      'p-workspace-remove-member': function (ctx, el) {
        if (!admin(ctx)) return;
        var id = el.getAttribute('data-member'), p = AIAE.person(id) || { name: id };
        if (ctx.user && ctx.user.id === id) { ctx.ui.toast({ tone: 'warning', text: 'You cannot remove your own access.' }); return; }
        var assigned = assignedApprovalRoles(ctx, id);
        if (assigned.length) { ctx.ui.toast({ tone: 'warning', text: 'This person is assigned to approve workspace decisions and cannot be removed.' }); return; }
        ctx.ui.confirm({ title: 'Remove ' + p.name + '?', body: 'This removes their access to this workspace.', tone: 'danger', confirmLabel: 'Remove access' }).then(function (ok) {
          if (!ok) return;
          var wid = baseWs(ctx).id, current = ws(ctx).members || [];
          ctx.store.commit('Remove workspace member', function (st) {
            st.session.p_wsMembers = st.session.p_wsMembers || {};
            st.session.p_wsMembers[wid] = U.clone(current).filter(function (m) { return m.userId !== id; });
          });
          ctx.ui.toast({ tone: 'success', text: p.name + ' removed.' });
        });
      }
    }
  });
})();
