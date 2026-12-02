/* AIAE Lead Management — data/workspaces.js. Owner: package A1.
 * A workspace = one department in one region instance. Japan and India never share data, rules or approvers.
 * approverDefaults pre-fill the wizard's "People and approvals" step and every new system's sys.approvers. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  AIAE.defineWorkspaces([
    {
      id: 'ws-jp-digital-sales', name: 'Japan', shortName: 'Digital Sales', department: 'Digital Sales',
      market: 'JP', region: 'Japan', instance: 'Digital Sales AIAE instance',
      description: 'Lead management systems for MetLife Digital Sales. Proof of concept on sample data.',
      members: [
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
})();
