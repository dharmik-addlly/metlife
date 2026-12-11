/* AIAE Lead Management — data/people.js. Owner: package A1.
 * Fictional sample personas with role labels (CONTRACT §4.4). Aiko Tanaka is the default Japan sample user; India personas remain available.
 * roles: workspaceId → role keys (requester, businessOwner, budgetOwner, dataOwner, designReviewer, securityOwner, prReviewer,
 * uatTech, uatBiz, deploymentOwner, opsOwner, compliance, viewer). Approvals use sys.approvers, not these roles. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var JP = 'ws-jp-digital-sales';
  var IN = 'ws-in-digital-marketing';
  function roles(ws, list) { var o = {}; o[ws] = list; return o; }

  AIAE.definePeople([
    {
      id: 'u-aiko', name: 'Aiko Tanaka', initials: 'AT', title: 'Digital Sales Manager, Japan', roleLabel: 'Business Owner',
      market: 'JP', demoUser: true, persona: true, tone: 1,
      roles: (function () { var o = {}; o[JP] = ['requester', 'businessOwner', 'designReviewer', 'prReviewer']; return o; })()
    },

    /* Japan · Digital Sales */
    { id: 'p-jp-admin', name: 'Akira Watanabe', initials: 'AW', title: 'Market administrator, Japan', roleLabel: 'Market admin', market: 'JP', persona: true, tone: 4, roles: roles(JP, ['admin']) },
    { id: 'p-kenji', name: 'Kenji Sato', initials: 'KS', title: 'Customer Data Manager', roleLabel: 'Data Owner', market: 'JP', persona: true, tone: 2, roles: roles(JP, ['dataOwner']) },
    { id: 'p-yuki', name: 'Yuki Mori', initials: 'YM', title: 'Solution Architect', roleLabel: 'Design Reviewer · Architecture', market: 'JP', persona: true, tone: 3, roles: roles(JP, ['designReviewer']) },
    { id: 'p-haruto', name: 'Haruto Ito', initials: 'HI', title: 'Information Security Lead', roleLabel: 'Security Owner', market: 'JP', persona: true, tone: 4, roles: roles(JP, ['securityOwner']) },
    { id: 'p-daichi', name: 'Daichi Suzuki', initials: 'DS', title: 'QA Lead, Digital Sales', roleLabel: 'Technical UAT Approver', market: 'JP', persona: true, tone: 5, roles: roles(JP, ['uatTech', 'qaLead']) },
    { id: 'p-mei', name: 'Mei Kobayashi', initials: 'MK', title: 'Campaign Manager', roleLabel: 'Business UAT Approver', market: 'JP', persona: true, tone: 6, roles: roles(JP, ['uatBiz']) },
    { id: 'p-ren', name: 'Ren Takahashi', initials: 'RT', title: 'Release Manager', roleLabel: 'Deployment Owner', market: 'JP', persona: true, tone: 2, roles: roles(JP, ['deploymentOwner']) },
    { id: 'p-sora', name: 'Sora Watanabe', initials: 'SW', title: 'Platform Operations Lead', roleLabel: 'Operations Owner', market: 'JP', persona: true, tone: 3, roles: roles(JP, ['opsOwner']) },
    { id: 'p-hana', name: 'Hana Ogawa', initials: 'HO', title: 'Finance Business Partner', roleLabel: 'Budget Owner', market: 'JP', persona: true, tone: 5, roles: roles(JP, ['budgetOwner']) },
    { id: 'p-emi', name: 'Emi Nakamura', initials: 'EN', title: 'Compliance Officer · Governance', roleLabel: 'Compliance', market: 'JP', persona: true, tone: 4, roles: roles(JP, ['compliance', 'governanceOwner']) },

    /* India · Lead Management (PNB MetLife) */
    {
      id: 'p-priya', name: 'Priya Sharma', initials: 'PS', title: 'Head of Digital Marketing, PNB MetLife India', roleLabel: 'Business Owner',
      market: 'IN', persona: true, tone: 5,
      roles: (function () { var o = {}; o[IN] = ['requester', 'businessOwner', 'designReviewer', 'prReviewer']; o[JP] = ['viewer']; return o; })()
    },
    { id: 'p-arjun', name: 'Arjun Mehta', initials: 'AM', title: 'Customer Data Lead', roleLabel: 'Data Owner', market: 'IN', persona: true, tone: 6, roles: roles(IN, ['dataOwner']) },
    { id: 'p-neha', name: 'Neha Iyer', initials: 'NI', title: 'Solution Architect', roleLabel: 'Design Reviewer · Architecture', market: 'IN', persona: true, tone: 1, roles: roles(IN, ['designReviewer']) },
    { id: 'p-rohan', name: 'Rohan Gupta', initials: 'RG', title: 'QA and Security Lead', roleLabel: 'Technical UAT Approver', market: 'IN', persona: true, tone: 2, roles: roles(IN, ['uatTech', 'securityOwner', 'qaLead']) },
    { id: 'p-kavya', name: 'Kavya Reddy', initials: 'KR', title: 'Campaign Manager', roleLabel: 'Business UAT Approver', market: 'IN', persona: true, tone: 3, roles: roles(IN, ['uatBiz']) },
    { id: 'p-vikram', name: 'Vikram Singh', initials: 'VS', title: 'Release Manager', roleLabel: 'Deployment Owner', market: 'IN', persona: true, tone: 4, roles: roles(IN, ['deploymentOwner']) },
    { id: 'p-ananya', name: 'Ananya Das', initials: 'AD', title: 'Platform Operations Lead', roleLabel: 'Operations Owner', market: 'IN', persona: true, tone: 5, roles: roles(IN, ['opsOwner']) },
    { id: 'p-nisha', name: 'Nisha Bhatt', initials: 'NB', title: 'Finance Business Partner', roleLabel: 'Budget Owner', market: 'IN', persona: true, tone: 2, roles: roles(IN, ['budgetOwner']) },
    { id: 'p-sanjay', name: 'Sanjay Kulkarni', initials: 'SK', title: 'Compliance Officer · Governance', roleLabel: 'Compliance', market: 'IN', persona: true, tone: 6, roles: roles(IN, ['compliance', 'governanceOwner']) },
    {
      id: 'p-admin', name: 'Ishaan Verma', initials: 'IV', title: 'AIAE Platform Administrator, sample workspace', roleLabel: 'Administrator',
      market: 'JP', persona: true, admin: true, tone: 4, roles: (function () { var o = {}; o[JP] = ['admin']; o[IN] = ['admin']; return o; })()
    },
    { id: 'p-meera', name: 'Meera Joshi', initials: 'MJ', title: 'CRM Platform Lead', roleLabel: 'Viewer', market: 'IN', persona: true, tone: 1, roles: roles(IN, []) },
    { id: 'p-nao', name: 'Nao Ito', initials: 'NI', title: 'Project Analyst', market: 'JP', persona: true, tone: 1, roles: roles(JP, []) }
  ]);
})();
