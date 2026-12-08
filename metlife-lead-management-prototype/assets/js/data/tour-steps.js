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
      "jpScreen": "signup",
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
    "highlight": "lead-simulation",
    "title": "Create sample leads",
    "narration": "Choose 1 to 10 under Demo leads, then Create & simulate. Open a new record to see where it stopped and what to do next.",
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
    "narration": "Open Customer journeys and choose a customer. This example follows Haruka Ito after a policy sale.",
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
    "narration": "Choose Onboarding for Haruka. In the discussion field, enter “Confirm policy details and agree the next service contact.” Choose Prepare advisor brief.",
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
    "narration": "Check that the brief explains what Haruka asked for, what to discuss, and which contact is permitted. The advisor receives these details.",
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
    "narration": "Choose an available advisor and select Hand off to advisor. The servicing owner stays on the record.",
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
  steps = steps.concat(A.japanS1Tour.steps);
  A.tourTracks = [
    {key:'full', label:'Demo Tour', description:'Follow a new enquiry and an existing customer through to their outcomes.'},
    {key:'s1', label:'Lead Journey', description:'Submit a quote and move one sample lead through agent checks, reviews, email nurturing and advisor handoff.'}
  ];
  A.tourStepsFor = function (track) {
    return steps.filter(function (step) { return step.track.includes(track || 'full'); });
  };
  A.defineTourSteps(steps);
})();
