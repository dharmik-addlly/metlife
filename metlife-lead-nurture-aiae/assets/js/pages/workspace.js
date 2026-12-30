/* AIAE Lead Management — pages/workspace.js. Owner: package B1.
 * Workspace settings: manage people and access. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util, h = U.html;
  var ROLES = ['businessOwner', 'techLead', 'dataOwner', 'designReviewers', 'securityOwner', 'prReviewer', 'qaLead', 'governanceOwner', 'uatTech', 'uatBiz', 'deploymentOwner', 'opsOwner', 'compliance'];
  var access = AIAE.workspaceAccess;
  var MEMBER_ROLES = Object.keys(access.roles);
  var tableStates = {}, tabObserver;
  function revealSelectedTab(tabs) {
    requestAnimationFrame(function() {
      if(!tabs?.isConnected)return;
      var selected=tabs.querySelector('[aria-selected=true]');
      if(!selected)return;
      var bar=tabs.getBoundingClientRect(), item=selected.getBoundingClientRect();
      if(item.left<bar.left)tabs.scrollLeft-=bar.left-item.left;
      else if(item.right>bar.right)tabs.scrollLeft+=item.right-bar.right;
    });
  }
  function tableState(ctx) { return tableStates[baseWs(ctx).id] ||= {q:'',role:'',status:'',page:0,size:10}; }
  function currentTab(ctx) { if(ctx.params.tab==='roles')return 'roles';return ['region','about','repos','approvers'].includes(ctx.params.tab) ? 'region' : 'people'; }
  function memberRoles(ctx, member) {
    var person = AIAE.person(member.userId);
    return access.isAdmin(person,baseWs(ctx).id,ctx.session) ? [person?.admin ? 'regionalAdmin' : 'marketAdmin'] : access.ownerRoles(member);
  }
  function memberRoleLabel(role) { return role==='regionalAdmin' ? 'Regional admin' : role==='marketAdmin' ? 'Market admin' : roleLabel(role); }
  function memberEmail(person) { return person.email || access.directoryEmail(person); }
  function filteredMembers(ctx) {
    var state = tableState(ctx), query=state.q.trim().toLowerCase();
    return (ws(ctx).members || []).filter(function(member) {
      var person=AIAE.person(member.userId) || {name:member.userId};
      return (!query || [person.name,memberEmail(person),person.title].join(' ').toLowerCase().includes(query)) &&
        (!state.role || memberRoles(ctx,member).includes(state.role)) && (!state.status || state.status==='active');
    });
  }
  function activeFilters(ctx) { var state=tableState(ctx); return [state.q.trim(),state.role,state.status].filter(Boolean).length; }
  function status(label) { return h`<span class="p-workspace-status"><span aria-hidden="true"></span>${label}</span>`; }

  function admin(ctx) { return ctx.session.signedIn && access.isAdmin(ctx.user,baseWs(ctx).id,ctx.session); }
  function baseWs(ctx) { return AIAE.workspace(ctx.session.workspaceId) || ctx.ws || {}; }
  function ws(ctx) {
    var base = baseWs(ctx), out = U.clone(base);
    out.members = access.members(ctx.session, base);
    return out;
  }
  function roleLabel(r) { return r==='marketAdmin'?'Market Admin':access.roles[r]; }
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
    return h`<span class="p-workspace-person">${ctx.ui.avatar(p, { size: 32, decorative: true })}<span><span class="p-workspace-person__name">${p.name}${ctx.user && ctx.user.id === p.id ? h` <span class="c-you">You</span>` : ''}</span><span class="p-workspace-person__title">${memberEmail(p)}</span></span></span>`;
  }
  function peopleContent(ctx) {
    var state=tableState(ctx), members=ctx.sim==='empty' ? [] : filteredMembers(ctx), total=members.length;
    var all=(ws(ctx).members || []).length, pages=Math.max(1,Math.ceil(total/state.size));
    state.page=Math.min(state.page,pages-1);
    var start=state.page*state.size, visible=members.slice(start,start+state.size), ui=ctx.ui;
    if (!total) return h`<div class="p-workspace-empty">${ui.emptyState({icon:'users',title:all && ctx.sim!=='empty' ? 'No people match these filters' : 'No people in this workspace yet',body:all && ctx.sim!=='empty' ? 'Try another name, role, or access status.' : 'Add a person to give someone access to this workspace.',actions:[all && ctx.sim!=='empty' ? {label:'Clear filters',action:'p-workspace-clear-filters',variant:'secondary'} : {label:'Add person',action:'p-workspace-create-user',variant:'secondary'}]})}</div>`;
    return h`<div class="p-workspace-table-scroll" tabindex="0" role="region" aria-label="Workspace people table"><table class="c-table p-workspace-table"><caption class="sr-only">Workspace people and access</caption>
      <thead><tr><th scope="col" class="p-workspace-row-number">No.</th><th scope="col">Person</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col" class="p-workspace-member-actions">Actions</th></tr></thead>
      <tbody>${visible.map(function(member,index) {
        var person=AIAE.person(member.userId) || {name:member.userId}, roles=memberRoles(ctx,member);
        return h`<tr data-member="${member.userId}"><td class="p-workspace-row-number">${start+index+1}</td><td>${personCell(ctx,person)}</td><td><span class="p-workspace-roles">${roles.length ? roles.map(function(role) {return ui.tag({label:memberRoleLabel(role),tone:'info'});}) : 'No owner role'}</span></td><td>${status('Active')}</td>
        <td class="p-workspace-member-actions"><span>${ui.iconButton({label:'Edit '+person.name,icon:'edit',size:'sm',action:'p-workspace-edit-member',data:{member:member.userId}})}${ui.iconButton({label:'Remove '+person.name,icon:'trash',size:'sm',action:'p-workspace-remove-member',data:{member:member.userId}})}</span></td></tr>`;
      })}</tbody></table></div>
      <div class="p-workspace-pagination"><p role="status">Showing ${start+1}–${Math.min(start+state.size,total)} of ${total} people</p><div class="p-workspace-pagination__controls"><label class="sr-only" for="p-workspace-page-size">Rows per page</label><select id="p-workspace-page-size" aria-label="Rows per page">${[10,20,25].map(function(size) {return h`<option value="${size}" ${U.raw(size===state.size?'selected':'')}>${size}</option>`;})}</select>${ui.iconButton({label:'Previous page',icon:'chevron-left',size:'sm',action:'p-workspace-page',data:{direction:-1},disabled:state.page===0,disabledReason:'This is the first page.'})}<span class="p-workspace-current-page" aria-current="page" aria-label="Page ${state.page+1} of ${pages}">${state.page+1}</span>${ui.iconButton({label:'Next page',icon:'chevron-right',size:'sm',action:'p-workspace-page',data:{direction:1},disabled:state.page>=pages-1,disabledReason:'This is the last page.'})}</div></div>`;
  }
  function people(ctx) {
    var ui=ctx.ui, count=activeFilters(ctx);
    var body=ctx.sim==='loading' ? ui.skeleton({kind:'table',count:6}) : ctx.sim==='error' ? ui.errorState({title:'People could not be loaded',body:'Workspace members could not be read. Try again.',retryAction:'p-workspace-retry'}) : peopleContent(ctx);
    return h`<section class="p-workspace-card p-workspace-members" data-tour="members" aria-labelledby="p-ws-members">
      <header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title" id="p-ws-members">People</h2><p class="p-workspace-card__sub">Manage workspace roles and access.</p></div><div class="p-workspace-card__actions">
        <button type="button" class="c-btn c-btn--secondary" data-action="p-workspace-filter" aria-label="Filter people" aria-haspopup="dialog" aria-expanded="false">${ui.icon('filter',{size:16})}<span>Filter</span><span class="p-workspace-filter-count" ${U.raw(count?'':'hidden')}>${count}</span></button>
        ${ui.button({label:'Add person',variant:'secondary',icon:'plus',action:'p-workspace-create-user'})}${ui.iconButton({label:'Refresh people',icon:'refresh',action:'p-workspace-refresh'})}
      </div></header><div class="p-workspace-people-content">${body}</div>
    </section>`;
  }
  function aboutRegion(ctx) {
    var workspace=baseWs(ctx), roles=memberRoles(ctx,(ws(ctx).members || []).find(function(member){return member.userId===ctx.user.id;}) || {userId:ctx.user.id});
    var fields=[['Workspace',workspace.id],['Region',workspace.market],['Environment','Local prototype'],['Status',status('Active')],['Your workspace role',roles.map(memberRoleLabel).join(', ') || 'No owner role']];
    return h`<section class="p-workspace-card p-workspace-details" aria-labelledby="p-workspace-details-title"><header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title" id="p-workspace-details-title">Workspace details</h2><p class="p-workspace-card__sub">Regional configuration and your workspace access.</p></div></header><dl class="p-workspace-detail-grid">${fields.map(function(field){return h`<div><dt>${field[0]}</dt><dd>${field[1]}</dd></div>`;})}</dl></section>
      ${regional(ctx) ? h`<details class="p-workspace-advanced"><summary>Additional workspace controls</summary><div class="p-workspace-stack">${markets(ctx)}</div></details>` : ''}`;
  }
  function refreshPeople(ctx) {
    var content=document.querySelector('.p-workspace-people-content');
    if (content) { content.innerHTML=String(peopleContent(ctx)); bindPagination(ctx,content); }
    var badge=document.querySelector('.p-workspace-filter-count');
    if (badge) {var count=activeFilters(ctx);badge.textContent=count;badge.hidden=!count;}
  }
  function bindPagination(ctx,root) {
    root.querySelector('#p-workspace-page-size')?.addEventListener('change',function(event) {
      tableState(ctx).size=Number(event.target.value);tableState(ctx).page=0;refreshPeople(AIAE.ctx());
    });
  }
  function openFilters(ctx,el) {
    var state=tableState(ctx), ui=ctx.ui;
    var content=h`<div class="p-workspace-filter-head"><strong>Filter</strong>${ui.iconButton({label:'Close filters',icon:'close',size:'sm',action:'close-overlay'})}</div><div class="p-workspace-filter-fields">
      <div>${ui.input({name:'q',label:'Search people',type:'search',value:state.q,placeholder:'Search by name or email…'})}</div>
      ${ui.select({name:'role',label:'All roles',value:state.role,options:[{value:'',label:'All roles'}].concat(['regionalAdmin','marketAdmin'].concat(MEMBER_ROLES).map(function(role){return {value:role,label:memberRoleLabel(role)};}))})}
      ${ui.select({name:'status',label:'All statuses',value:state.status,options:[{value:'',label:'All statuses'},{value:'active',label:'Active'},{value:'pending',label:'Pending'},{value:'revoked',label:'Revoked'}]})}
      </div>${ui.button({label:'Reset',variant:'secondary',size:'sm',icon:'refresh',action:'p-workspace-clear-filters'})}`;
    var pop=ui.popover(el,content,{label:'Filter people',className:'p-workspace-filter-popover',placement:'bottom-end',focusFirst:true});
    if (!pop) return;
    pop.el.addEventListener('input',function(event) {
      if(event.target.name!=='q')return;state.q=event.target.value;state.page=0;refreshPeople(AIAE.ctx());
    });
    pop.el.addEventListener('change',function(event) {
      if(!['role','status'].includes(event.target.name))return;state[event.target.name]=event.target.value;state.page=0;refreshPeople(AIAE.ctx());
    });
  }

  function roleSettings(ctx) {
    var wid = ws(ctx).id;
    return h`<section class="p-workspace-card p-workspace-role-settings" aria-labelledby="role-access-title">
      <header class="p-workspace-card__head"><div><h2 class="p-workspace-card__title" id="role-access-title">Role access</h2>
      <p class="p-workspace-card__sub">Addlly provides default screen access for each role. MetLife admins can override it for this market.</p></div></header>
      <div class="p-workspace-role-list">${MEMBER_ROLES.map(function (role) {
        var count = access.screenGrants(ctx.session,wid,role).length;
        return h`<div class="p-workspace-role-row"><div><strong>${roleLabel(role)}</strong><p class="p-workspace-card__sub">${U.plural(count,'screen')}</p></div>
          ${ctx.ui.button({label:'Edit screens',ariaLabel:'Edit screens for '+roleLabel(role),size:'sm',variant:'secondary',action:'p-workspace-role-access',data:{role:role}})}</div>`;
      })}</div></section>`;
  }
  function editScreens(ctx, el) {
    var role = el.dataset.role, wid = ws(ctx).id;
    if (!admin(ctx) || !MEMBER_ROLES.includes(role)) return;
    var grants = access.screenGrants(ctx.session,wid,role);
    var body = h`<div class="p-workspace-form">${access.stages().map(function (stage) {
      return h`<fieldset class="p-workspace-screen-group"><legend>${stage.label}</legend>
        ${access.screens(stage).map(function (screen) {
          var id = stage.key+'.'+screen.key;
          return h`<label><input type="checkbox" name="screens" value="${id}" ${U.raw(grants.includes(id) ? 'checked' : '')}> ${screen.label}</label>`;
        })}</fieldset>`;
    })}</div>`;
    ctx.ui.sheet.open({title:roleLabel(role)+' screen access',description:'Select the screens people with this role can open.',body:body,primary:'Save access',secondary:'Cancel',onPrimary:function (data) {
      var live = AIAE.ctx();
      if (!admin(live) || baseWs(live).id!==wid) return false;
      ctx.store.commit('Save role screen access',function (st) {
        var policies = st.session.p_wsRoleScreens ||= {};
        (policies[wid] ||= {})[role] = [].concat(data.screens || []);
      });
      ctx.ui.toast({tone:'success',text:'Screen access saved.'});
    }});
  }
  function memberForm(ctx, member) {
    var ui = ctx.ui;
    var roles = member?.roles.includes('admin') ? ['marketAdmin'] : access.ownerRoles(member);
    var person=member && AIAE.person(member.userId);
    var roleOptions = regional(ctx) ? MEMBER_ROLES.concat('marketAdmin') : MEMBER_ROLES;
    return h`<div class="p-workspace-form">
      ${!member ? h`
        ${ui.input({name:'name',label:'Name (optional)',placeholder:'Hana Mori'})}
        ${ui.input({name:'email',label:'Email',type:'email',required:true,placeholder:'hana.mori@example.com',autocomplete:'off'})}
        ${ui.input({name:'password',label:'Password',type:'password',required:true,autocomplete:'new-password'})}
      ` : ui.input({name:'email',label:'Email',type:'email',value:memberEmail(person),disabled:true,help:'Used to sign in to this account.'})}
      ${ui.select({name:'role',label:'Workspace role',required:true,placeholder:'Select a role',value:roles.length === 1 ? roles[0] : '',options:roleOptions.map(function (r) { return {value:r,label:roleLabel(r)}; })})}
      ${!member ? h`<p class="c-field-error" role="alert" hidden></p>` : ''}
    </div>`;
  }
  function saveMember(ctx, member, data, account) {
    var live = AIAE.ctx(), wid = baseWs(ctx).id, current = ws(live).members;
    var id = member?.userId || account.person.id;
    var role = data.role;
    if (!admin(live) || live.session.workspaceId !== wid) return false;
    var existing = current.find(function (m) { return m.userId === id; });
    if (member && (!existing || existing.roles.includes('admin') && !regional(live))) return false;
    if (!MEMBER_ROLES.includes(role) && !(role==='marketAdmin' && regional(live))) {
      ctx.ui.toast({tone:'warning',text:'Choose a role.'});
      return false;
    }
    ctx.store.commit(member ? 'Edit workspace member' : 'Add workspace member', function (st) {
      var next = U.clone(current).filter(function (m) { return m.userId !== id; });
      var previous = (existing?.roles || []).filter(function (r) { return r!=='admin'; });
      var roles = role==='marketAdmin'?['admin']:account || existing?.account ? [role] : previous;
      var saved = Object.assign({}, existing, {userId:id, roles:roles, screenRoles:role==='marketAdmin'?[]:[role]});
      if (account) saved.account = account;
      next.push(saved);
      st.session.p_wsMembers = st.session.p_wsMembers || {};
      st.session.p_wsMembers[wid] = next;
    });
    var table=tableState(ctx);table.q='';table.role='';table.status='';table.page=Math.floor((current.length-(member?1:0))/table.size);
    ctx.ui.toast({ tone: 'success', text: member ? 'Access updated.' : 'Person added.' });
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
  function markets(ctx) {
    var entries = AIAE.marketOptions.filter(function (item) { return AIAE.workspace(item.id); });
    return h`<section class="p-workspace-card" aria-labelledby="markets-title">
      <header class="p-workspace-card__head"><div>
        <h2 class="p-workspace-card__title" id="markets-title">Markets</h2>
        <p class="p-workspace-card__sub">Create a market workspace for its people and projects.</p>
      </div>${ctx.ui.button({label:'Create market',variant:'primary',size:'sm',icon:'plus',action:'p-workspace-create-market'})}</header>
      ${ctx.ui.table({caption:'Configured markets',captionHidden:true,columns:[
        {key:'name',label:'Market',render:function (market) {
          return h`<a href="${ctx.nav.href('workspace',{ws:market.id})}">${AIAE.market(market.market)?.name || market.name}</a>`;
        }},
        {key:'market',label:'Code'}
      ],rows:entries})}
    </section>`;
  }
  function regional(ctx) {
    return ctx.session.signedIn && ctx.regionalAdmin && !AIAE.preview;
  }
  function createMarket(ctx) {
    if (!regional(ctx)) return;
    var ui = ctx.ui;
    ui.sheet.open({
      title:'Create market', description:'Set up a market workspace with the default roles and screen access.',
      body:h`<div class="p-workspace-form">
        ${ui.input({name:'name',label:'Market name',required:true,placeholder:'Singapore',maxlength:80})}
        ${ui.input({name:'code',label:'Two-letter market code',required:true,placeholder:'SG',maxlength:2})}
        ${ui.input({name:'timeZone',label:'Time zone (optional)',placeholder:'Asia/Singapore',help:'Defaults to UTC.'})}
        <p class="c-field-error" role="alert" hidden></p>
      </div>`, primary:'Create market', secondary:'Cancel',
      onPrimary:function (data, dialog) {
        var live = AIAE.ctx();
        if (!regional(live)) return false;
        var form = dialog.querySelector('form');
        var name = String(data.name || '').trim();
        var code = String(data.code || '').trim().toUpperCase();
        var timeZone = String(data.timeZone || '').trim() || 'UTC';
        function fieldError(field, message) {
          AIAE.a11y.fieldError(form,form.elements[field],message);
          return false;
        }
        if (!name || name.length>80) return fieldError('name','Enter a market name up to 80 characters.');
        if (!/^[A-Z]{2}$/.test(code)) return fieldError('code','Enter a two-letter market code.');
        if (AIAE.marketOptions.some(function (item) {
          return AIAE.workspace(item.id) && item.market===code;
        })) return fieldError('code','This market code is already in use.');
        try { new Intl.DateTimeFormat('en',{timeZone:timeZone}); }
        catch (_) { return fieldError('timeZone','Enter a valid time zone, such as Asia/Singapore.'); }
        live.store.commit('Create market',function (st) {
          (st.session.p_markets ||= []).push({code:code,name:name,timeZone:timeZone});
          access.restoreMarkets(st.session);
          st.session.flash = {tone:'success',text:name+' market created.'};
        });
        live.nav.go('workspace',{ws:'ws-market-'+code.toLowerCase()});
        return true;
      }
    });
  }
  function render(ctx) {
    var ui=ctx.ui, tab=currentTab(ctx);
    if (!admin(ctx)) return h`<div class="p-workspace-body"><h1 id="s-page-title">Workspace settings</h1>${ui.emptyState({title:'Workspace settings is restricted',body:'A market or regional admin can manage access for this workspace.',boxed:true})}</div>`;
    return h`<article class="p-workspace-body p-workspace-settings" data-context-help="off" aria-labelledby="s-page-title"><header class="p-workspace-settings__head"><h1 id="s-page-title">Workspace settings</h1><button type="button" class="p-workspace-info" data-action="p-workspace-info" aria-label="About Workspace settings" aria-haspopup="dialog" title="About Workspace settings">${ui.icon('info',{size:17})}</button></header>
      <section class="p-workspace-settings__canvas"><div class="p-workspace-tabs" role="tablist" aria-label="Workspace settings">${[{key:'people',label:'People & access'},{key:'region',label:'About this region'},{key:'roles',label:'Role access'}].map(function(item){return h`<button type="button" id="settings-tab-${item.key}" role="tab" aria-selected="${tab===item.key?'true':'false'}" aria-controls="settings-panel-${item.key}" tabindex="${tab===item.key?'0':'-1'}" data-action="p-workspace-tab" data-tab="${item.key}">${item.label}</button>`;})}</div>
      <div class="p-workspace-tabpanel" id="settings-panel-${tab}" role="tabpanel" aria-labelledby="settings-tab-${tab}" tabindex="-1">${tab==='roles' ? roleSettings(ctx) : tab==='region' ? aboutRegion(ctx) : people(ctx)}</div></section></article>`;
  }

  AIAE.page('workspace', {
    requiresSystem:false,
    layout:'dashboard',
    title:function(){return 'Workspace settings';},
    header:false,
    render:render,
    mount:function(ctx,root) {
      bindPagination(ctx,root);
      tabObserver?.disconnect();
      var tabs=root.querySelector('[role=tablist]');
      if(tabs) {
        revealSelectedTab(tabs);
        tabObserver=new ResizeObserver(function(){revealSelectedTab(tabs);});
        tabObserver.observe(tabs);
        tabObserver.observe(tabs.querySelector('[aria-selected=true]'));
      }
      tabs?.addEventListener('keydown',function(event) {
        if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
        var buttons=Array.from(tabs.querySelectorAll('[role=tab]')), index=buttons.indexOf(document.activeElement);
        if(index<0)return;
        event.preventDefault();
        var next=event.key==='Home'?0:event.key==='End'?buttons.length-1:(index+(event.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length;
        buttons[next].click();
      });
    },
    onLeave:function(){tabObserver?.disconnect();},
    actions: {
      'p-workspace-tab':function(ctx,el) {
        var tab=el.dataset.tab;if(!['people','region','roles'].includes(tab))return;
        ctx.nav.setView(null,{tab:tab});
        requestAnimationFrame(function(){document.getElementById('settings-tab-'+tab)?.focus({preventScroll:true});});
      },
      'p-workspace-info':function(ctx,el) {ctx.ui.popover(el,h`<strong>Workspace settings</strong><p>Manage people and regional information for ${baseWs(ctx).name}.</p>`,{label:'Workspace settings'});},
      'p-workspace-filter':openFilters,
      'p-workspace-clear-filters':function(ctx) {Object.assign(tableState(ctx),{q:'',role:'',status:'',page:0});ctx.ui.closePopover();refreshPeople(ctx);},
      'p-workspace-refresh':function(ctx) {if(ctx.sim)ctx.nav.setView(null,{sim:''});else refreshPeople(ctx);ctx.ui.toast({tone:'info',text:'People refreshed.'});},
      'p-workspace-page':function(ctx,el) {tableState(ctx).page+=Number(el.dataset.direction);refreshPeople(ctx);},
      'p-workspace-create-market':createMarket,
      'p-workspace-role-access': editScreens,
      'p-workspace-retry': function () { AIAE.nav.setView(null, { sim: '' }); },
      'p-workspace-create-user': function (ctx) {
        if (!admin(ctx)) return;
        ctx.ui.sheet.open({title:'Add person',description:'Add a person, set their sign-in password, and choose their workspace role.',body:memberForm(ctx,null),primary:'Add person',secondary:'Cancel',onPrimary:function (data, dialog) {
          return createUser(ctx,data,dialog);
        }});
      },
      'p-workspace-edit-member': function (ctx, el) {
        if (!admin(ctx)) return;
        var id = el.getAttribute('data-member'), member = (ws(ctx).members || []).filter(function (m) { return m.userId === id; })[0];
        if (!member || member.roles.includes('admin') && !regional(ctx)) return;
        ctx.ui.sheet.open({ title: 'Edit ' + (AIAE.person(id) || { name: id }).name, description: 'Change the workspace role.', body: memberForm(ctx, member), primary: 'Save changes', secondary: 'Cancel', onPrimary: function (d) { return saveMember(ctx, member, d); } });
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
