/* Japan product walkthrough adapted from the original AIAE demo steps. */
(function () {
  'use strict';
  var A = window.AIAE;
  var steps = [
  {
    "id": "JP-LOGIN",
    "chapter": "Getting started",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "login",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-auth-controls",
    "title": "Sign in to Lead Management",
    "narration": "Use the sample account shown to work with leads. Choose Next to look around first.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-SIGNUP",
    "chapter": "Getting started",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "login",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-auth-controls",
    "title": "Check account access",
    "narration": "A new account can view records. Use the sample advisor account when you want to enter data or make decisions.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-DASHBOARD",
    "chapter": "Getting started",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "dashboard",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "dashboard-kpis",
    "title": "Read the dashboard",
    "narration": "Check how many leads are active, waiting for review, or with an advisor. Select a name under Recently worked leads to open its record.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-JOURNEY",
    "chapter": "Getting started",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "dashboard",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "dashboard-journey",
    "title": "Follow the lead journey",
    "narration": "Read the four milestones. A policy sale is counted when an application has a recorded sale.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CAPTURE",
    "chapter": "Capture and qualify",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "capture",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Capture an enquiry",
    "narration": "In Leads, choose New enquiry. Select Quote or a consultation, enter contact details and the customer’s question, then record the source and permission.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-LEADS",
    "chapter": "Capture and qualify",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "leads",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "lead-search",
    "title": "Find the lead",
    "narration": "Open Leads in the sidebar. Search by name, email or ID. Use the status filter to find work at a particular stage.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-SIMULATE",
    "chapter": "Capture and qualify",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "leads",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "lead-new-enquiry",
    "title": "Create sample leads",
    "narration": "To create samples in the workspace, open New enquiry and choose Create demo leads. Pick a scenario and 1 to 10 leads, then select Generate leads.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-LEAD",
    "chapter": "Capture and qualify",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "lead",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "lead-workflow",
    "title": "Check the next action",
    "narration": "Open the lead. Follow its workflow to see which checks passed and which decision is due. Open its history to see why.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-IDENTITY",
    "chapter": "Capture and qualify",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "identity",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Check for an existing person",
    "narration": "Compare the name, email and enquiry before merging records. Mark a confirmed match as an existing customer. Leave uncertain matches open for review.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CONSENT",
    "chapter": "Capture and qualify",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "consent",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Check contact permission",
    "narration": "Choose the lead. Check the channel, permitted purpose and evidence. Record a preference only when you have evidence. Withdrawal stops queued email.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CAMPAIGNS",
    "chapter": "Campaigns and orchestration",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "campaign-register",
    "title": "Create and review a campaign",
    "narration": "Choose New campaign, enter the brief and select Save draft. Open the draft in Saved campaigns to preview eligible leads and submit it for review. Approval lets you start the campaign.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S1",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S1",
    "title": "Young professional",
    "narration": "Start with the quote answers. For a younger customer exploring cover, review the first email and wait for their response.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S2",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S2",
    "title": "Life change",
    "narration": "Read the life change reported in the quote. Use it to frame the follow-up and confirm the customer’s current need.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S3",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S3",
    "title": "Later-life enquiry",
    "narration": "Check the stated goals and budget. Review the proposed message before it goes out.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S4",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S4",
    "title": "Dormant enquiry",
    "narration": "Open Follow-up & revival. Record why contact stopped and when to follow up. Submit the restart for review.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S5",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S5",
    "title": "Active buyer",
    "narration": "Read which products the customer is comparing. Check the supplied score and prepare a brief when the lead is ready for an advisor.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S6",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S6",
    "title": "Meeting request",
    "narration": "Capture a face-to-face consultation. Confirm the request in Reviews and pass the meeting details to an eligible advisor.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ROUTE-S7",
    "chapter": "Lead journeys",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "campaigns",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "route-S7",
    "title": "Callback request",
    "narration": "Record the phone number and callback permission. Confirm the request, then hand it to an advisor. A callback can proceed without an email address.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-REVIEWS",
    "chapter": "Campaigns and orchestration",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "reviews",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Review a lead or message",
    "narration": "Open Reviews. Confirm the customer group if asked. Check the message and product facts, then approve it or return it with a note. Approved emails still wait for permission and a suitable contact time.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-HANDOFF",
    "chapter": "Advisor handoff and outcomes",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "handoff",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Assign an advisor",
    "narration": "In Advisor workspace, read the need and choose an advisor with the right language, skills and capacity. Accept the handoff, or record why it should wait.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CONTACT",
    "chapter": "Advisor handoff and outcomes",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "handoff",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Record the first conversation",
    "narration": "Find the assigned lead and its response deadline. Choose Record first contact after the conversation. Then open Track application.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-APPLICATIONS",
    "chapter": "Advisor handoff and outcomes",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "applications",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Record an application outcome",
    "narration": "Open Applications and create the application. Enter the identity and underwriting results. For a sale, enter the policy reference. For a decline or withdrawal, record the reason.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-REVIVAL",
    "chapter": "Customer follow-up",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "revival",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Choose what happens after a missed sale",
    "narration": "Open Follow-up & revival. Choose a follow-up date, pause the lead or close it. Restart contact only after the revival review and permission checks.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CUSTOMERS",
    "chapter": "Existing customers",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "customers",
      "id": "JP-1009",
      "v": "2"
    },
    "highlight": "customer-picker",
    "title": "Choose an existing customer",
    "narration": "Open Haruka Ito’s lead and choose Customer needs & advisor brief to review her needs after a policy sale.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CUSTOMER-PROFILE",
    "chapter": "Existing customers",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "customers",
      "id": "JP-1009",
      "v": "2"
    },
    "highlight": "customer-profile",
    "title": "Understand the customer",
    "narration": "Read Haruka’s recorded need, product and servicing owner. Open the lead record for history, or Contact preferences to check permission.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CUSTOMER-INTENT",
    "chapter": "Existing customers",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "customers",
      "id": "JP-1009",
      "v": "2"
    },
    "highlight": "customer-intent",
    "title": "Identify the opportunity",
    "narration": "Haruka reported a premium affordability concern. Review the servicing note and permission, confirm Retention or choose another need, then prepare the advisor brief.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CUSTOMER-BRIEF",
    "chapter": "Existing customers",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "customers",
      "id": "JP-1009",
      "v": "2"
    },
    "highlight": "customer-brief",
    "title": "Read the advisor brief",
    "narration": "Check the recorded enquiry, the opportunity you selected, the talking point and the permission evidence. The advisor receives these details.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CUSTOMER-HANDOFF",
    "chapter": "Existing customers",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "customers",
      "id": "JP-1009",
      "v": "2"
    },
    "highlight": "customer-handoff",
    "title": "Hand off the customer",
    "narration": "At G4, check the advisor match and servicing permission. Accept the handoff or record what needs clarification. The servicing owner stays on the record.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-CUSTOMER-INBOX",
    "chapter": "Existing customers",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "handoff",
      "id": "JP-1009",
      "v": "2"
    },
    "highlight": "customer-inbox",
    "title": "Record the customer outcome",
    "narration": "Open Advisor workspace. Read Haruka’s brief, discuss her need, then enter the agreed next step under What happened? and choose Record outcome.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ANALYTICS",
    "chapter": "Reporting and controls",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "analytics",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Review outcomes by source",
    "narration": "Open Analytics and find the source of the enquiry. Compare leads, applications and recorded sales. Use Export report to keep a copy.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-ACTIVITY",
    "chapter": "Reporting and controls",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "activity",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Look up a decision",
    "narration": "Open Activity to see who took each action and when. Use the lead record to read one person’s history.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-SETTINGS",
    "chapter": "Reporting and controls",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "settings",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Set the contact rules",
    "narration": "Open Settings to review quiet hours, message limits and advisor response times. Change the simulated delivery result to test a failed send.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-SIGNOUT",
    "chapter": "Reporting and controls",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "settings",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-account",
    "title": "Finish the tour",
    "narration": "Choose Finish to return to the workspace. Your sample changes stay in this browser. Use the Lead Journey tour to practise filling the forms for a new enquiry.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  }
];
  steps.filter(function(step){return step.chapter==='Existing customers';}).forEach(function(step){step.track.push('stakeholder');});
  steps = steps.concat(A.japanS1Tour.steps);
  A.blueprintReferralTour=[
    ['capture','lead','Receive an advisor referral','Yuna’s quote retains her introducing agent and marketing permission. The missing source score pauses qualification.','.jp-journey-checkpoint'],
    ['verify','review-detail','Verify the missing score against the extract','The test extract supplies 0.82. Aiko checks the source and row before accepting the result.','[data-score-evidence]'],
    ['persona','review-detail','Confirm the proposed persona','The reviewer accepted the supplied score unchanged. The persona still needs confirmation before handoff.','.jp-card'],
    ['return','handoff','Return the lead to its introducing agent','The 0.82 result meets the 0.80 threshold. G4 checks that the Tokyo sharing agent is eligible and has capacity.','.jp-dl'],
    ['assigned','handoff','Inspect the accepted handoff','The sharing advisor accepts responsibility, records first contact and opens the application. Underwriting is pending.','.jp-two'],
    ['delayed','applications','Identify the stalled application','Three days later, underwriting is still pending. The two-day demo threshold makes a follow-up due.','[data-application-followup]'],
    ['task','applications','Assign the next action','The application records the advisor, due date and request for the outstanding underwriting requirement.','[data-application-followup]'],
    ['complete','applications','Record the follow-up result','The advisor records which document is needed. The follow-up is complete and the application remains pending.','[data-application-followup]']
  ];
  A.blueprintReferralTour.forEach(function(row){
    steps.push({id:'JP-BRD-'+row[0],chapter:'Agent referral · Yuna',page:'prototype',track:['stakeholder'],
      params:{sys:'jp-newsletter',view:'app',at:'design.done',experience:'japan',jpScreen:row[1],id:'DEMO-REF-001',v:'2'},
      title:row[2],narration:row[3],selector:row[4],highlight:'brd-ref-'+row[0]});
  });
  A.japanYoungTour=[
    ['origin','capture','Start with Maya’s quote','Maya is 28 and wants affordable life cover after starting her first full-time job. Her survey records that she is exploring options.','.jp-intake-sheet'],
    ['capture','lead','Inspect the incoming enquiry','The lead carries the quote source, introducing agent and customer need. Email contact is held until the operator records permission.','.jp-journey-checkpoint'],
    ['persona','lead','Inspect the persona decision','Maya has supplied both her age and survey answer. A2 assigns S1 at 92% confidence and starts at 0.40. With permission recorded, the writer prepares the first email for G1.','.jp-journey-checkpoint'],
    ['draft','review-detail','Inspect the first email','After classification, the writer selects a matching template. Check the recipient, source copy and proposed wording at G1.','.jp-draft-subject'],
    ['changes','review-detail','Request a clearer invitation','Aiko returns the wording with feedback. The first email stays in review.','.jp-review-note'],
    ['approval','lead','Approve the revised first email','The reviewed copy enters the outbox. Release checks permission, the contact limit and Japan quiet hours.','.jp-communication'],
    ['send','lead','Deliver email one','The successful simulated send adds 0.05 to the 0.40 persona baseline. The three-day follow-up interval starts now.','.jp-journey-checkpoint'],
    ['click','lead','Record product interest','Maya clicks the product link. A8 adds 0.20 to reach 0.65. Her next email is still due three days after the first delivery.','.jp-journey-checkpoint'],
    ['cadence-due','review-detail','Review email two','Three days have elapsed. The follow-up has its own subject, copy and G1 decision.','.jp-draft-subject'],
    ['email2-approved','lead','Check the second approval','Aiko approves the follow-up. The first delivery and its engagement remain visible on the same lead.','.jp-communication'],
    ['email2-sent','lead','See the borderline score','The second delivery adds 0.05. At 0.70, Maya enters the G5 band below the S1 handoff threshold of 0.80.','.jp-journey-checkpoint'],
    ['edge','review-detail','Decide whether an advisor should follow up','G5 shows the score, threshold and latest signal. The reviewer can promote this lead or continue nurturing.','.jp-card'],
    ['threshold','handoff','Review the advisor brief','Aiko promotes Maya at 0.70. G4 now checks the need, contact permission, location, language, product and advisor capacity.','.jp-dl'],
    ['assigned','handoff','Confirm ownership and response time','Aiko accepts the handoff. The advisor workspace records the owner and deadline for first contact.','.jp-two']
  ];
  A.japanYoungTour.forEach(function(row){
    steps.push({id:'JP-WALK-S1-'+row[0],chapter:'Young professional · Maya',page:'prototype',track:['stakeholder'],
      params:{sys:'jp-newsletter',view:'app',at:'design.done',experience:'japan',jpScreen:row[1],id:'DEMO-S1-001',v:'2'},
      title:row[2],narration:row[3],selector:row[4],highlight:'exec-s1-'+row[0]});
  });
  A.japanRevivalTour=[
    ['intake','revival','Check Keiko’s eligibility for revival','Keiko asked to revisit affordability. Inspect the quote intake fallback, the sample inactivity cutoff, the supplied P2 segment and current email permission. A segment alone cannot establish a website visit.','.jp-revival-facts'],
    ['request','review-detail','Decide whether contact may restart','G3 reviews the dormant cohort and restart conditions. The reviewer can approve, return or hold this request. Keiko has received zero revival emails.','.jp-revival-facts'],
    ['content','review-detail','Review the product illustration invitation','G3 has approved the P2 revival. G1 now checks the individual draft, product facts, invitation and disclosure before release.','.jp-draft-subject'],
    ['scheduled','lead','Inspect the approved message','Aiko has approved the copy. The outbox holds one scheduled email. Delivery rechecks permission, quiet hours and the contact limit.','.jp-communication'],
    ['sent','lead','Check the result of simulated delivery','One reviewed email has been delivered in the demo. The send raises the imported 0.41 score to 0.46, below the S4 threshold of 0.75. Keiko remains eligible for follow-up within the contact limit.','.jp-communication'],
    ['booking','handoff','Review the consultation request','Keiko now requests a consultation. G4 sees the booking, the updated 1.01 score and the advisor match before deciding who takes responsibility.','.jp-dl'],
    ['assigned','handoff','Confirm the advisor receipt','Aiko accepts the handoff. The workspace records the sharing owner, assignment and first-contact deadline. The application outcome remains open.','.jp-two'],
    ['contact','handoff','Record first contact','The advisor records first contact. An application can now be opened, and any eventual policy outcome is tracked separately.','[data-screen=applications][data-id]'],
    ['application','applications','Open the application','The consultation has led to an application. Identity checks and underwriting have their own statuses. The advisor records a separate outcome reference.','.jp-card'],
    ['outcome','applications','Record Keiko’s decision','Keiko wants more time to review affordability. The advisor records Not ready, the reason and the outcome reference. Her original source stays on the application, and the demo records zero policy sales.','.jp-dl']
  ];
  A.japanRevivalTour.forEach(function(row){
    steps.push({id:'JP-S4-'+row[0],chapter:'Dormant revival · Keiko',page:'prototype',track:['stakeholder'],
      params:{sys:'jp-newsletter',view:'app',at:'design.done',experience:'japan',jpScreen:row[1],id:'JP-1004',v:'2'},
      title:row[2],narration:row[3],selector:row[4],highlight:'exec-s4-'+row[0]});
  });
  A.tourTracks = [
    {key:'stakeholder',label:'Stakeholder walkthrough',description:'Review an existing customer and an agent referral, then compare the Japan young-professional and revival journeys.'},
    {key:'full', label:'Demo Tour', description:'Follow a new enquiry and an existing customer through to their outcomes.'},
    {key:'s1', label:'Lead Journey', description:'Practise the supplied-score integration. Submit a quote and move one sample lead through agent checks, reviews, email nurturing and advisor handoff.'}
  ];
  A.tourStepsFor = function (track) {
    return steps.filter(function (step) { return step.track.includes(track || 'full'); });
  };
  A.defineTourSteps(steps);
})();
