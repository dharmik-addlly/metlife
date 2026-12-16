/* AIAE Lead Management — data/workspaces.js. Owner: package A1.
 * A workspace = one department in one region instance. Japan and India never share data, rules or approvers.
 * approverDefaults pre-fill the wizard's "People and approvals" step and every new system's sys.approvers. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  var roles = {
    businessOwner:'Business Owner', productOwner:'Product Owner', businessAnalyst:'Business Analyst',
    businessDevelopmentExecutive:'Business Development Executive', requester:'Project Requester',
    dataOwner:'Data Owner', technicalOwner:'Technical Owner', designReviewer:'Solution Architect',
    repositoryOwner:'Repository Owner', prReviewer:'Code Reviewer', securityOwner:'Security Owner',
    governanceOwner:'Governance Owner', compliance:'Compliance Reviewer', qaLead:'QA Lead',
    deploymentOwner:'Release Owner',
    opsOwner:'Operations Owner', budgetOwner:'Finance Reviewer', viewer:'Viewer'
  };
  var previousScreenRoles = {techLead:'technicalOwner', uatBiz:'businessAnalyst', uatTech:'qaLead'};
  var defaultStages = {
    businessAnalyst:['context','requirements','data','cases','prototype','test','improvements.business'],
    businessDevelopmentExecutive:['context','requirements','prototype','test','improvements.business'],
    requester:['context','requirements','data','prototype','test'],
    dataOwner:['context','requirements','data','synthetic'],
    designReviewer:['context','requirements','data','design','prototype','plan','build'],
    repositoryOwner:['context','plan','build'],
    prReviewer:['requirements','design','plan','build','test'],
    securityOwner:['requirements','data','design','build','test'],
    governanceOwner:['context','requirements','data','design','test'],
    compliance:['context','requirements','data','design','cases','test'],
    qaLead:['requirements','data','design','cases','synthetic','prototype','build','test'],
    deploymentOwner:['design','plan','build','test'],
    opsOwner:['design','build','test','improvements'],
    budgetOwner:['requirements','plan']
  };
  var tools = {key:'project',label:'Project tools',views:[{key:'files',label:'Inputs & files'},{key:'settings',label:'Project settings'},{key:'audit',label:'Audit logs'}]};
  var logs = {key:'improvements',label:'AI recommendations',views:AIAE.PAGES.improvements.views};
  function stages() { return AIAE.aiaeStages().concat([logs, tools]); }
  function stageFor(page) {
    if (page === 'system') return tools;
    if (page === 'improvements') return logs;
    if (page === 'prototype') return AIAE.stage('prototype');
    return AIAE.stageByPage(page);
  }
  function ownerRoles(member) {
    if (!member) return [];
    return Array.from(new Set((member.screenRoles || member.roles || []).map(function (role) {
      return previousScreenRoles[role] || role;
    }).filter(function (role) { return Object.hasOwn(roles,role); })));
  }
  function members(session, workspace) {
    return session.p_wsMembers?.[workspace.id] || workspace.members || [];
  }
  function localUsers(session) {
    return Object.values(session?.p_wsMembers || {}).flat().filter(function (member) { return member.account; });
  }
  function directoryEmail(person) {
    return person.name.toLowerCase().replace(/\s+/g,'.') + '@example.com';
  }
  async function passwordHash(password, salt) {
    var key = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveBits']);
    var bits = await crypto.subtle.deriveBits({name:'PBKDF2',hash:'SHA-256',salt:Uint8Array.from(salt),iterations:600000}, key, 256);
    return btoa(String.fromCharCode(...new Uint8Array(bits)));
  }
  function screens(stage) {
    if (stage.key === 'design') return [{key:'infrastructure',label:'Infrastructure architecture'},{key:'ai',label:'AI architecture'}];
    if (stage.key === 'prototype') return [{key:'lead-gen',label:'Lead Gen form'},{key:'admin',label:'Admin Portal'}];
    return stage.views;
  }
  function isAdmin(user, workspaceId, session) {
    if (user?.admin) return true;
    var workspace = AIAE.workspace(workspaceId);
    return !!(workspace && members(session || {},workspace).some(function (member) {
      return member.userId===user?.id && member.roles?.includes('admin');
    }));
  }
  function defaultScreens(role) {
    var groups = defaultStages[role];
    return stages().flatMap(function (stage) {
      var ids = screens(stage).map(function (screen) { return stage.key+'.'+screen.key; });
      if (role==='viewer') return ids.filter(function (id) { return id!=='project.settings'; });
      if (!groups || groups.includes(stage.key)) return ids;
      return stage.key==='project' ? ['project.files','project.audit'] : ids.filter(function (id) { return groups.includes(id); });
    });
  }
  function screenGrants(session, workspaceId, role) {
    var policy = session.p_wsRoleScreens?.[workspaceId];
    var previous = {businessAnalyst:'uatBiz',qaLead:'uatTech'}[role];
    return policy?.[role] ?? (previous && policy?.[previous]) ?? defaultScreens(role);
  }
  function permits(ctx, stage, key) {
    var ws = ctx.ws;
    if (!ws) return false;
    if (isAdmin(ctx.user,ws.id,ctx.session)) return true;
    var policy = ctx.session.p_wsRoleScreens?.[ws.id];
    var member = members(ctx.session, ws).find(function (m) { return m.userId === ctx.user?.id; });
    // Existing demo checkpoints can open another market before it has configured access.
    if (!member) return !!(AIAE.preview && !policy && !ctx.session.p_wsMembers?.[ws.id]);
    if (AIAE.preview && !policy && !member.screenRoles) return true;
    return ownerRoles(member).some(function (role) {
      return screenGrants(ctx.session,ws.id,role).includes(stage.key+'.'+key);
    });
  }
  function visible(ctx, stage) {
    return screens(stage).filter(function (screen) { return permits(ctx, stage, screen.key); });
  }
  function canView(ctx, stage, view) {
    if (stage === tools && view === 'logs') return visible(ctx, logs).length > 0;
    if (!stages().includes(stage) || stage === tools && view === 'overview') return true;
    if (stage.key === 'data' && view === 'cases') return permits(ctx,AIAE.stage('cases'),'cases');
    var options = visible(ctx, stage);
    if (!view || stage.key === 'prototype' || stage.key === 'design') return options.length > 0;
    var parent = {context:{package:'analysis',documents:'analysis'},test:{evidence:'final',running:'final'}}[stage.key];
    var key = parent?.[view] || (stage.views.some(function (v) { return v.key === view; }) ? view : stage.views[0].key);
    return options.some(function (screen) { return screen.key === key; });
  }
  AIAE.workspaceAccess = {roles:roles, ownerRoles:ownerRoles, members:members, stages:stages, stageFor:stageFor, screens:screens, visible:visible, canView:canView, isAdmin:isAdmin,
    localUsers:localUsers, directoryEmail:directoryEmail, passwordHash:passwordHash,
    screenGrants:screenGrants, restoreMarkets:restoreMarkets};

  AIAE.defineWorkspaces([
    {
      id: 'ws-jp-digital-sales', name: 'Japan', shortName: 'Digital Sales', department: 'Digital Sales',
      market: 'JP', region: 'Japan', instance: 'Digital Sales AIAE instance',
      description: 'Lead management systems for MetLife Digital Sales. Proof of concept on sample data.',
      members: [
        { userId: 'p-jp-admin', roles: ['admin'], ssoGroup: 'AIAE-JP-Workspace-Admins' },
        { userId: 'u-aiko', roles: ['requester', 'businessOwner', 'designReviewer', 'prReviewer'], ssoGroup: 'AIAE-JP-DigitalSales-Owners' },
        { userId: 'p-priya', roles: ['viewer'], ssoGroup: 'AIAE-JP-DigitalSales-Viewers' },
        { userId: 'p-kenji', roles: ['dataOwner'], ssoGroup: 'AIAE-JP-DigitalSales-Approvers' },
        { userId: 'p-yuki', roles: ['designReviewer', 'techLead'], ssoGroup: 'AIAE-JP-DigitalSales-Approvers' },
        { userId: 'p-haruto', roles: ['securityOwner'], ssoGroup: 'AIAE-JP-Security' },
        { userId: 'p-daichi', roles: ['uatTech', 'qaLead'], ssoGroup: 'AIAE-JP-DigitalSales-Testers' },
        { userId: 'p-mei', roles: ['uatBiz'], ssoGroup: 'AIAE-JP-DigitalSales-Testers' },
        { userId: 'p-ren', roles: ['deploymentOwner'], ssoGroup: 'AIAE-JP-Release' },
        { userId: 'p-sora', roles: ['opsOwner'], ssoGroup: 'AIAE-JP-Operations' },
        { userId: 'p-hana', roles: ['budgetOwner'], ssoGroup: 'AIAE-JP-Finance' },
        { userId: 'p-emi', roles: ['compliance', 'governanceOwner'], ssoGroup: 'AIAE-JP-Compliance' }
      ],
      ssoGroups: [
        { id: 'AIAE-JP-DigitalSales-Owners', label: 'Digital Sales owners', grants: 'Create and change systems; approve as Business Owner' },
        { id: 'AIAE-JP-DigitalSales-Approvers', label: 'Digital Sales approvers', grants: 'Approve context, data and design' },
        { id: 'AIAE-JP-DigitalSales-Testers', label: 'User testing approvers', grants: 'Run and sign off user testing' },
        { id: 'AIAE-JP-DigitalSales-Viewers', label: 'Viewers', grants: 'Read-only access' },
        { id: 'AIAE-JP-Security', label: 'Security', grants: 'Security checks on designs and releases' },
        { id: 'AIAE-JP-Release', label: 'Release', grants: 'Accept the handover and approve the MetLife UAT deployment' },
        { id: 'AIAE-JP-Operations', label: 'Operations', grants: 'Monitoring, incidents, roll-back' },
        { id: 'AIAE-JP-Finance', label: 'Finance', grants: 'Historical group; no AIAE budget approval workflow' },
        { id: 'AIAE-JP-Compliance', label: 'Compliance', grants: 'Review consent and outreach changes' }
      ],
      approverDefaults: {
        businessOwner: 'u-aiko', dataOwner: 'p-kenji', designReviewers: ['u-aiko', 'p-yuki'], securityOwner: 'p-haruto',
        budgetOwner: 'p-hana', prReviewer: 'u-aiko', techLead: 'p-yuki', qaLead: 'p-daichi', governanceOwner: 'p-emi', uatTech: 'p-daichi', uatBiz: 'p-mei', deploymentOwner: 'p-ren', opsOwner: 'p-sora', compliance: 'p-emi'
      },
      substitutes: { dataOwner: 'p-haruto', deploymentOwner: 'p-sora' },
      repoDefaults: { provider: 'azure-repos', org: 'metlife-jp-aiae', project: 'Lead Management' },
      platformOwnerLabel: 'Platform Owner · Digital Sales (MetLife)'
    },
    {
      id: 'ws-in-digital-marketing', name: 'India · Lead Management', shortName: 'Lead Management', department: 'Lead Management',
      market: 'IN', region: 'India', instance: 'India AIAE instance (PNB MetLife)',
      description: 'Lead management systems for PNB MetLife India. Pilot.',
      members: [
        { userId: 'p-priya', roles: ['requester', 'businessOwner', 'designReviewer', 'prReviewer'], ssoGroup: 'AIAE-IN-DigitalMarketing-Owners' },
        { userId: 'p-arjun', roles: ['dataOwner'], ssoGroup: 'AIAE-IN-DigitalMarketing-Approvers' },
        { userId: 'p-neha', roles: ['designReviewer', 'techLead'], ssoGroup: 'AIAE-IN-DigitalMarketing-Approvers' },
        { userId: 'p-rohan', roles: ['uatTech', 'securityOwner', 'qaLead'], ssoGroup: 'AIAE-IN-DigitalMarketing-Testers' },
        { userId: 'p-kavya', roles: ['uatBiz'], ssoGroup: 'AIAE-IN-DigitalMarketing-Testers' },
        { userId: 'p-vikram', roles: ['deploymentOwner'], ssoGroup: 'AIAE-IN-Release' },
        { userId: 'p-ananya', roles: ['opsOwner'], ssoGroup: 'AIAE-IN-Operations' },
        { userId: 'p-nisha', roles: ['budgetOwner'], ssoGroup: 'AIAE-IN-Finance' },
        { userId: 'p-sanjay', roles: ['compliance', 'governanceOwner'], ssoGroup: 'AIAE-IN-Compliance' }
      ],
      ssoGroups: [
        { id: 'AIAE-IN-DigitalMarketing-Owners', label: 'Lead Management owners', grants: 'Create and change systems; approve as Business Owner' },
        { id: 'AIAE-IN-DigitalMarketing-Approvers', label: 'Lead Management approvers', grants: 'Approve context, data and design' },
        { id: 'AIAE-IN-DigitalMarketing-Testers', label: 'User testing approvers', grants: 'Run and sign off user testing' },
        { id: 'AIAE-IN-DigitalMarketing-Viewers', label: 'Viewers', grants: 'Read-only access' },
        { id: 'AIAE-IN-Release', label: 'Release', grants: 'Accept the handover and approve the MetLife UAT deployment' },
        { id: 'AIAE-IN-Operations', label: 'Operations', grants: 'Monitoring, incidents, roll-back' },
        { id: 'AIAE-IN-Finance', label: 'Finance', grants: 'Historical group; no AIAE budget approval workflow' },
        { id: 'AIAE-IN-Compliance', label: 'Compliance', grants: 'Review consent and outreach changes' }
      ],
      approverDefaults: {
        businessOwner: 'p-priya', dataOwner: 'p-arjun', designReviewers: ['p-priya', 'p-neha'], securityOwner: 'p-rohan',
        budgetOwner: 'p-nisha', prReviewer: 'p-priya', techLead: 'p-neha', qaLead: 'p-rohan', governanceOwner: 'p-sanjay', uatTech: 'p-rohan', uatBiz: 'p-kavya', deploymentOwner: 'p-vikram', opsOwner: 'p-ananya', compliance: 'p-sanjay'
      },
      substitutes: { dataOwner: 'p-priya', deploymentOwner: 'p-ananya' },
      repoDefaults: { provider: 'azure-repos', org: 'pnbmetlife-aiae', project: 'Lead Management' },
      platformOwnerLabel: 'Platform Owner · India (PNB MetLife)'
    }
  ]);

  AIAE.marketOptions = [
    AIAE.workspace('ws-in-digital-marketing'),
    AIAE.workspace('ws-jp-digital-sales'),
    { id: 'BD', market: 'BD', region: 'Bangladesh', name: 'Bangladesh' },
    { id: 'KR', market: 'KR', region: 'Korea', name: 'Korea' },
    { id: 'all', market: 'All', region: 'All', name: 'All markets' }
  ];
  var builtInOptions = AIAE.marketOptions.slice();
  var provisioned = [];
  function restoreMarkets(session) {
    provisioned.forEach(function (entry) {
      delete AIAE.registry.markets[entry.code];
      delete AIAE.registry.workspaces[entry.id];
    });
    provisioned = [];
    var custom = (session?.p_markets || []).map(function (entry) {
      var id = 'ws-market-'+entry.code.toLowerCase();
      var workspace = {
        id:id, market:entry.code, name:entry.name, region:entry.name,
        department:'Lead Management', shortName:entry.name, instance:entry.name+' AIAE workspace',
        members:[], approverDefaults:{}, repoDefaults:{}, customMarket:true
      };
      AIAE.defineMarket(entry.code, {
        name:entry.name, label:entry.name, adjective:entry.name, tz:entry.timeZone, tzLabel:entry.timeZone,
        locale:'en', phase:'Pilot', phaseLabel:'Pilot', goLiveMode:'pilot', goLiveLabel:'Hand over',
        languages:[{id:'en',label:'English'}], defaultLanguages:['English'],
        channels:[{id:'email',label:'Email',tier:'active'}], defaults:{}
      });
      AIAE.defineWorkspaces([workspace]);
      provisioned.push({code:entry.code,id:id});
      return workspace;
    });
    AIAE.marketOptions = builtInOptions.filter(function (option) {
      return !custom.some(function (market) { return market.market===option.market; });
    }).concat(custom);
  }
})();
