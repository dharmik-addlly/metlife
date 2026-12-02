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
    "title": "Review application access and account controls",
    "narration": "Welcome to Japan Lead Management. Follow an enquiry through advisor handoff and its recorded outcome. Sign in as advisor@example.test with Demo123! to record sample decisions, or use Next to view the sample screens.",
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
    "title": "Create a Japan application account",
    "narration": "Review the account registration form and its validation. A new demo account receives read-only Viewer access.",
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
    "highlight": "jp-workspace-content",
    "title": "Read the Japan operations dashboard",
    "narration": "See lead volumes, journey stages, pending human reviews and handoff activity. Use the navigation to explore each operating area with the same sample lead.",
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
    "title": "Capture an enquiry and retain its source",
    "narration": "Inspect how a quote, consultation or referred enquiry records contact details, purpose and acquisition source. Source attribution continues through allocation and outcome reporting.",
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
    "highlight": "jp-workspace-content",
    "title": "Find and prioritize leads",
    "narration": "Search the lead list and review each lead’s scenario, 0–1 engagement score, permission and current stage. Open a lead to inspect the full operating context.",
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
    "highlight": "jp-workspace-content",
    "title": "Inspect a lead and its operating context",
    "narration": "Review identity, needs, purpose/channel permission, supplied score, engagement and decision history. The next action explains the pending agent or human step. Advisor handoff and policy sale remain distinct.",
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
    "title": "Resolve identity and possible duplicates",
    "narration": "Review duplicate candidates and the evidence linking source records to one person. An uncertain match holds the affected lead instead of silently merging identities.",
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
    "title": "Check permission, withdrawal and suppression",
    "narration": "Inspect permission by purpose and channel. Withdrawal must affect queued and future contact; missing or conflicting permission cannot authorise sending. Check the contact-window and frequency cases before release.",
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
    "highlight": "jp-workspace-content",
    "title": "Review campaigns and communication",
    "narration": "Inspect campaign journeys and drafted content. Sending remains subject to content review, current permission, quiet hours and contact limits.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-AGENTS",
    "chapter": "Campaigns and orchestration",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "agents",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Trace orchestration, agents and decision history",
    "narration": "Follow the connected LangGraph flow and the selected lead state. Inspect agent inputs, outputs, retries and human-return paths; use Activity for the decision history. These local samples do not call external model or delivery services.",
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
    "title": "Work through the human review queue",
    "narration": "See the pending review decisions and the lead context behind each one. Approve, request changes, hold or reject within the local sample experience.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-SCOPE",
    "chapter": "Journeys and human gates",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "scope",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Review S1–S7 and all four human gates",
    "narration": "Inspect the journeys and their human gates: G1 content review, G2 uncertain routing, G3 dormant revival and G4 advisor acceptance. Holds and rejection return work for correction. Open individual reviews when more detail is needed.",
    "track": [
      "full"
    ],
    "intro": true,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-G1",
    "chapter": "Journeys and human gates",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "scope",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-gate-G1",
    "title": "G1 · Content compliance before sending",
    "narration": "G1 reviews every outgoing email. Approval returns it to dispatch checks; edits or rejection return it to content strategy and writing without bypassing permission.",
    "track": [
      "full"
    ],
    "intro": false,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-G2",
    "chapter": "Journeys and human gates",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "scope",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-gate-G2",
    "title": "G2 · Persona and scenario review",
    "narration": "G2 resolves uncertain classification and the S6/S7 consultation routes. Confirm the scenario or hold the lead; the approved decision determines the next agent path.",
    "track": [
      "full"
    ],
    "intro": false,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-G3",
    "chapter": "Journeys and human gates",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "scope",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-gate-G3",
    "title": "G3 · Approve dormant lead revival",
    "narration": "G3 reviews the audience and conditions before an S4 revival restarts. A held or rejected campaign leaves the lead dormant without releasing a revival email.",
    "track": [
      "full"
    ],
    "intro": false,
    "oldScreens": [],
    "notes": [],
    "feedback": []
  },
  {
    "id": "JP-G4",
    "chapter": "Journeys and human gates",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "scope",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-gate-G4",
    "title": "G4 · Accept an advisor handoff",
    "narration": "G4 records advisor acceptance with eligibility, capacity and a response deadline. Rejection or hold returns the lead for follow-up or reallocation; handoff is not a sale.",
    "track": [
      "full"
    ],
    "intro": false,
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
    "title": "Allocate an eligible advisor",
    "narration": "Inspect region, language, skill and capacity when assigning an advisor. Track acceptance and follow-up responsibility without treating assignment as an application or sale.",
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
    "title": "Separate advisor handoff from application and sale",
    "narration": "Follow application, identity checks, underwriting and authoritative policy outcomes. Retried events must not duplicate sales. After an actual sale, permitted onboarding, renewal and retention journeys continue in Customers.",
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
    "title": "Manage follow-up and dormant leads",
    "narration": "Record why a lead did not convert, then choose follow-up, pause, revival or closure. Revival returns through G3 and the permitted lead management loop.",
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
    "chapter": "Customer follow-up",
    "page": "prototype",
    "params": {
      "sys": "jp-newsletter",
      "view": "app",
      "at": "design.done",
      "experience": "japan",
      "jpScreen": "customers",
      "id": "JP-1001",
      "v": "2"
    },
    "highlight": "jp-workspace-content",
    "title": "Continue the customer relationship",
    "narration": "Review onboarding, renewal, retention and additional-needs journeys after an actual sale. Servicing ownership and permitted purposes still govern contact.",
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
    "title": "Reconcile lead and business outcomes",
    "narration": "Follow acquisition source through lead, advisor handoff, application and sale. Counts describe the isolated sample and do not represent live MetLife performance.",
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
    "title": "Inspect agent and human decision history",
    "narration": "Review the recorded sequence of actions, decisions and reasons for the sample lead. History explains what happened and which agent or person made the decision.",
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
    "title": "Review regional operating controls",
    "narration": "Inspect Japan time, quiet hours, contact caps, priority thresholds and response deadlines. Changed rules must be rechecked before queued work proceeds.",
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
    "title": "Review account controls and sign-out",
    "narration": "Use Sign out to return to the application sign-in screen. Finish closes this guide so you can explore freely. Your changes stay saved in this browser. Use Export workspace to keep a test snapshot, or Reset sample workspace in Settings to restore the bundled records.",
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
    {key:'full', label:'Demo Tour', description:'Explore the Japan lead management workspace and its main features.'},
    {key:'s1', label:'S1 Young Professional', description:'Submit a quote and move one sample lead through agent checks, reviews, email nurturing and advisor handoff.'}
  ];
  A.tourStepsFor = function (track) {
    return steps.filter(function (step) { return step.track.includes(track || 'full'); });
  };
  A.defineTourSteps(steps);
})();
