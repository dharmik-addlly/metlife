/**
 * Sample data for the remaining portfolio, boards, and reference screens.
 * Named fixtures follow the current sample project, with Japan as the default.
 */

const india = (() => {

const systems = [
  {
    id: "sys-001",
    name: "India Lead Nurturing System",
    release: "Release 1.0",
    summary:
      "One system for PNB MetLife India digital leads: captures and de-duplicates web and campaign leads, checks consent per channel and routes qualified enquiries to an advisor.",
    health: "Healthy",
    stage: "POC",
    /** Which lifecycle module this system is in — the switcher shows it. */
    currentModule: "context",
    contextPercent: 0,
    /** Stands in for the system's inputs plus the documents AIAE has generated,
        which is what the header's Files button counts. */
    fileCount: 6,
    owner: "Advisory",
    journeys: ["J1 Intake", "J2 Nurture", "J3 Revival"],
    channels: ["Email", "WhatsApp", "Web"],
    pendingApprovals: 0,
    handoffs: 188,
    handoffWindow: "30 days",
    trend: [9, 14, 11, 18, 15, 23, 20, 27, 24, 32, 29, 38],
    note: "Synced 2 hours ago",
  },
];

/**
 * The Requirements stage for the India Lead Nurturing System.
 *
 * AIAE drafts these from the approved Context Package, so every requirement
 * carries where it came from, why it matters and how a tester proves it. The
 * open questions are the rules the approved sources do not settle on their own;
 * answering one folds the chosen rule into the requirement it affects.
 */
const requirementDetails = {
  version: 1,
  status: "Draft",
  businessOwner: "Priya Sharma",

  scope: {
    body: "A lead nurturing system for PNB MetLife India that captures website and campaign leads, contacts each lead only on channels they consented to, sends approved messages in their preferred language and hands ready leads to sales. It is a proof of concept: MetLife leads validation and any wider use is a separate decision.",
    facts: [
      { label: "Market", value: "India · proof of concept · times in IST" },
      {
        label: "Channels",
        value: "Email (Adobe Campaign), SMS, WhatsApp template messages",
      },
      { label: "Languages", value: "English and Hindi (Tamil later)" },
      { label: "Handoff", value: "Sales destination at a priority score of 80" },
    ],
    cites: ["India BRD · Goals"],
  },

  /** The POC BRD summary: the baseline later stages trace back to. */
  brd: {
    objective:
      "Re-engage consented web and campaign leads with approved messages, and hand ready leads to sales faster.",
    inScope: [
      "Lead capture and de-duplication",
      "Per-channel consent and do-not-contact checks",
      "Journey segments, contact window and follow-ups",
      "Approved templates in English and Hindi",
      "Priority score and sales handoff",
    ],
    dependencies: [
      "Approved Context Package, Version 1",
      "SMS and WhatsApp provider access (Enabler readiness)",
      "Compliance confirmation of the contact window",
    ],
    gate: "The Business Owner and the Technical Owner approve the BRD, scope baseline and requirement baseline.",
  },

  /** Priority and what each requirement leaves out. Kept by requirement id. */
  itemExtras: {
    "REQ-01": { priority: "Must", exclusions: "Merging leads across different people with similar details." },
    "REQ-02": { priority: "Must", exclusions: "Inferring marketing consent from a service interaction." },
    "REQ-03": { priority: "Should", exclusions: "Product recommendation and open-ended assistants." },
    "REQ-04": { priority: "Must", exclusions: "Voice bots and automated calls." },
    "REQ-05": { priority: "Must", exclusions: "Machine-learned scoring; the score is rule-based." },
    "REQ-06": { priority: "Should", exclusions: "Tamil templates; they come in a later approved version." },
  },

  items: [
    {
      id: "REQ-01",
      title: "Capture and de-duplicate leads (phone_e164 or email)",
      flowStage: "capture",
      dependencies: [],
      businessReason:
        "Creates one trusted lead record before routing, messaging or sales handoff begins.",
      statement:
        "Capture website and campaign form leads and keep one record per person, matched by phone number (E.164) or email.",
      acceptance:
        "A person who submits two forms with the same phone number is stored once, with both sources recorded.",
      status: "reviewed",
      cites: ["Lead form fields · phone_e164"],
      rewrite: {
        statement:
          "Capture every website and campaign lead, and keep a single record per person, matched on phone_e164 or email.",
        acceptance:
          "Two forms from the same phone number create one lead that lists both sources.",
      },
    },
    {
      id: "REQ-02",
      title: "Respect per-channel consent, opt-out and do-not-contact",
      flowStage: "consent",
      dependencies: ["REQ-01"],
      businessReason:
        "Prevents contact on a channel the lead has not approved and protects do-not-contact choices.",
      statement:
        "Contact a lead on a channel only with valid consent for that channel. Opt-outs and the do-not-contact list are checked before every message.",
      acceptance:
        "No email, SMS or WhatsApp message goes to a lead without consent for that channel, or to a lead on the do-not-contact list.",
      status: "reviewed",
      cites: ["Consent policy · per channel"],
      rewrite: {
        statement:
          "Before every message, check that the lead consented to that channel, has not opted out and is not on the do-not-contact list.",
        acceptance:
          "A lead without consent for a channel, or on the do-not-contact list, never receives a message on it.",
      },
    },
    {
      status: "drafted",
      id: "REQ-03",
      title:
        "Segment by journey (young professional / life event / senior / dormant revival)",
      flowStage: "routing",
      dependencies: ["REQ-01"],
      businessReason:
        "Ensures each lead follows one relevant journey instead of receiving conflicting messages.",
      statement:
        "Put each lead into one journey using survey answers and age: young professional, life event, senior customer or dormant revival.",
      acceptance:
        "Each lead lands in exactly one journey that matches its answers.",
      cites: ["Journeys · segments"],
      rewrite: {
        statement:
          "Use the survey answers and age to place each lead in one journey: young professional, life event, senior customer or dormant revival.",
        acceptance:
          "Every lead is in exactly one journey that fits its answers.",
      },
    },
    {
      status: "drafted",
      id: "REQ-04",
      title:
        "Contact window 09:00–21:00 IST (proposed) and at most 3 follow-ups",
      flowStage: "nurture",
      dependencies: ["REQ-02", "REQ-03"],
      businessReason:
        "Controls when and how often the lead is contacted so the journey stays consistent and compliant.",
      statement:
        "Send messages only between 09:00 and 21:00 IST (proposed), with at most 3 follow-ups per journey.",
      acceptance:
        "A message due at 22:00 IST waits until 09:00 IST, and a 4th follow-up is never sent.",
      cites: ["Consent policy · contact window"],
      rewrite: {
        statement:
          "Only send between 09:00 and 21:00 IST (proposed), and never more than 3 follow-ups in a journey.",
        acceptance:
          "A message due at 22:00 IST is held until 09:00 IST, and no lead gets a 4th follow-up.",
      },
    },
    {
      status: "drafted",
      id: "REQ-05",
      title: "Priority handoff to sales at a score of 80",
      flowStage: "handoff",
      dependencies: ["REQ-03", "REQ-04"],
      businessReason:
        "Ensures sales receives ready leads with enough context to take the next action.",
      statement:
        "Score priority (rule-based) from message opens, clicks and replies. Leads at 80+ go to sales with a handoff summary.",
      acceptance:
        "A lead at 80+ reaches the sales destination with its summary and the reasons for its score.",
      cites: ["India BRD · Sales handoff"],
      rewrite: {
        statement:
          "Raise the priority score (rule-based) on opens, clicks and replies, and send leads at 80+ to sales with a summary.",
        acceptance:
          "A lead at 80+ arrives at the sales destination with its summary and score reasons.",
      },
    },
    {
      status: "drafted",
      id: "REQ-06",
      title: "Messages in the lead’s preferred language (English or Hindi)",
      flowStage: "nurture",
      dependencies: ["REQ-02", "REQ-03"],
      businessReason:
        "Controls when and how often the lead is contacted so the journey stays consistent and compliant.",
      statement:
        "Use the lead’s preferred language for every message, English or Hindi, from approved templates. WhatsApp uses template messages only.",
      acceptance:
        "A lead who chose Hindi gets every message in Hindi from an approved template.",
      cites: ["India BRD · Languages"],
      rewrite: {
        statement:
          "Send every message in the language the lead chose (English or Hindi), using approved templates only. WhatsApp messages are templates only.",
        acceptance:
          "A lead who prefers Hindi receives every message in Hindi from an approved template.",
      },
    },
  ],

  nonFunctional: [
    {
      id: "NFR-01",
      title: "Use India time consistently",
      text: "Evaluate contact windows, schedule messages and show business reports in IST.",
      verification:
        "Test messages due at 08:59, 09:00, 21:00 and 21:01 IST. The system must send or hold each message at the correct boundary.",
      status: "Ready to test",
    },
    {
      id: "NFR-02",
      title: "Keep lead data in India",
      text: "Store and process lead data, uploaded files, backups and operational logs only in the approved India hosting boundary.",
      verification:
        "Review the deployment, storage, backup and logging locations before handoff and confirm that customer data is not sent outside the approved boundary.",
      status: "Compliance confirmation required",
    },
    {
      id: "NFR-03",
      title: "Send approved message versions only",
      text: "SMS and WhatsApp can use only the active version of a template approved for the selected channel and language.",
      verification:
        "An active approved template sends successfully. A missing, retired or unapproved template is blocked and the reason is recorded.",
      status: "Template owner confirmation required",
    },
    {
      id: "NFR-04",
      title: "Make every automated decision traceable",
      text: "Record each send, hold, block and sales handoff with the lead, outcome, rule, rule version and time of the decision.",
      verification:
        "Choose one recorded outcome and trace it back to the exact rule version and source information that produced it.",
      status: "Ready to test",
    },
  ],

  measures: [
    {
      id: "SM-01",
      title: "Survey completion rate",
      text: "Compare the share of eligible nurtured leads who complete the survey with the approved current-campaign baseline.",
      target:
        "Improve on the approved baseline; the Business Owner confirms the numeric target before the POC demonstration.",
      calculation:
        "Completed surveys divided by eligible nurtured leads during the same reporting period.",
    },
    {
      id: "SM-02",
      title: "Consent breaches",
      text: "Measure confirmed outbound messages sent without valid channel consent or sent to a do-not-contact lead.",
      target: "0 confirmed consent breaches.",
      calculation:
        "Count confirmed invalid sends. Report messages blocked by the consent check separately as prevented sends.",
    },
    {
      id: "SM-03",
      title: "Timely sales handoff",
      text: "Measure how quickly a lead with a priority score of 80 or more reaches the selected sales destination with its handoff summary.",
      target: "Every eligible lead reaches sales on the same business day.",
      calculation:
        "Time the handoff from the first qualifying score to confirmed receipt by the sales destination, and report any failures.",
    },
  ],

  assumptions: [
    {
      id: "AS-01",
      title: "The contact window is 09:00–21:00 IST",
      text: "AIAE uses this proposed window for the draft journeys until Compliance confirms or changes it.",
      impact:
        "Message schedules and contact-window tests cannot be finalized until the window is confirmed.",
      confirmedBy: "Compliance",
    },
    {
      id: "AS-02",
      title: "SMS and WhatsApp providers will be available",
      text: "The selected providers, test access, credentials and webhook documentation will be available before channel integration starts.",
      impact:
        "SMS and WhatsApp integration and end-to-end testing cannot finish without provider access.",
      confirmedBy: "Integration Owner",
    },
    {
      id: "AS-03",
      title: "Version 1 supports English and Hindi",
      text: "Tamil message templates are outside this POC and will be added in a later approved version.",
      impact: "The POC needs an agreed fallback for a lead who requests Tamil.",
      confirmedBy: "Business Owner",
    },
  ],

  /** Rules the approved sources do not settle. Answering one updates the requirement it affects. */
  questions: [
    {
      id: "RQ-1",
      affects: "REQ-02",
      topic: "Consent",
      text: "If a lead replies STOP to an SMS, should email stop too?",
      why: "REQ-02 checks consent per channel. A STOP reply is clear for SMS, but the policy does not say whether it covers email.",
      impact:
        "This decision controls whether an SMS opt-out also blocks email. Until it is confirmed, AIAE cannot finalize or test the cross-channel suppression rule in REQ-02.",
      cites: ["Consent policy · opt-out"],
      options: [
        {
          value: "sms",
          label: "No, SMS only",
          effect:
            "A STOP reply to an SMS stops SMS only.",
        },
        {
          value: "all",
          label: "Yes, every channel",
          effect: "A STOP reply to an SMS stops every channel.",
        },
      ],
      defaultValue: "sms",
    },
    {
      id: "RQ-2",
      affects: "REQ-06",
      topic: "Language",
      text: "Which language should the first message use when a lead hasn’t chosen one?",
      why: "REQ-06 uses the preferred language, but some campaign forms do not ask for it.",
      impact:
        "This decision sets the default first-message language. Until it is confirmed, AIAE cannot fully test the language fallback in REQ-06.",
      cites: ["Lead form fields · channel_pref"],
      options: [
        {
          value: "en",
          label: "English",
          effect: "Without a preference, the first message is in English.",
        },
        {
          value: "hi",
          label: "Hindi",
          effect: "Without a preference, the first message is in Hindi.",
        },
        {
          value: "ask",
          label: "Ask in the first message",
          effect:
            "Without a preference, the first message asks which language the lead prefers.",
        },
      ],
      defaultValue: "en",
    },
  ],

  /** What approval hands on to the next stage. */
  approvesUnlock:
    "Approving locks the requirement baseline and unlocks Sources and mapping, the next stage.",

  /** Shown while AIAE prepares the draft the first time the stage is opened. */
  prepareSteps: [
    { id: "context", label: "Reading the approved Context Package" },
    { id: "draft", label: "Drafting requirements and acceptance checks" },
    { id: "ambiguities", label: "Finding ambiguities that need a decision" },
    { id: "dependencies", label: "Linking requirement dependencies" },
  ],
};

/**
 * The Data stage: where leads come from before anything can be built on them.
 *
 * AIAE reads the schemas out of the approved Context Package, so each source
 * says where its fields came from and who owns it. A source stays "AI
 * Discovered" until someone confirms it, and the stage is not approvable until
 * every one of them has been.
 */
const dataSources = {
  sources: [
    {
      id: "src-web",
      name: "Web / campaign lead forms",
      system: "Web lead forms",
      table: "Lead form submissions",
      icon: "globe",
      direction: "in",
      owner: "Arjun Mehta",
      /** Can AIAE use it: "documented" (schema only), "sample" (a synthetic sample is permitted) or "unconfirmed". */
      access: "sample",
      /** The requirements that depend on this system. */
      neededBy: ["REQ-01", "REQ-03", "REQ-06"],
      /** A schema that arrived as a file can be replaced; one AIAE read from prose cannot. */
      fromFile: true,
      fieldLabel: "fields",
      cite: "Lead form field list",
      fields: [
        { id: "lead_id", label: "Lead ID", type: "id", samples: ["IN-L-20931"] },
        { id: "full_name", label: "Full name", type: "text", pii: true, samples: ["Ananya Rao"] },
        { id: "email", label: "Email", type: "email", pii: true, samples: ["ananya.rao@example.in"] },
        { id: "phone_e164", label: "Phone (E.164)", type: "phone", pii: true, samples: ["98201 23456"] },
        { id: "source", label: "Campaign source", type: "code", samples: ["term-search"] },
        { id: "product_interest", label: "Product interest", type: "code", samples: ["Term life"] },
        { id: "age", label: "Age", type: "number", pii: true, samples: ["27"] },
        { id: "survey_life_event", label: "Life event", type: "code", samples: ["new job"] },
        { id: "consent_active", label: "Consent (one flag)", type: "bool", samples: ["true"] },
        { id: "consent_timestamp", label: "Consent time", type: "time", samples: ["2026-09-12 11:05"] },
        { id: "channel_pref", label: "Preferred channel", type: "code", samples: ["WhatsApp"] },
      ],
    },
    {
      id: "src-prefs",
      name: "Consent & contact preferences",
      system: "Consent store",
      table: "Per-channel preferences",
      icon: "shield",
      direction: "in",
      owner: "Arjun Mehta",
      access: "documented",
      neededBy: ["REQ-02", "REQ-04"],
      cite: "Consent policy",
      fields: [
        { id: "consent_status", label: "Consent per channel", type: "code", samples: ["email:yes sms:no"] },
        { id: "dnd_flag", label: "Do not contact", type: "bool", samples: ["false"] },
        { id: "updated_at", label: "Last updated", type: "time", samples: ["2026-09-20 10:00"] },
      ],
    },
    {
      id: "src-campaign",
      name: "Adobe Campaign",
      system: "Adobe Campaign",
      table: "Email tracking logs",
      icon: "mail",
      direction: "in",
      owner: "Kavya Reddy",
      access: "documented",
      neededBy: ["REQ-04", "REQ-05"],
      cite: "India BRD",
      fields: [
        { id: "open_time", label: "Email opened", type: "time", samples: ["2026-09-17 12:04"] },
        { id: "click_url", label: "Link clicked", type: "url", samples: ["/term-plans"] },
        { id: "unsubscribe", label: "Unsubscribed", type: "time", samples: ["2026-09-20 09:15"] },
      ],
    },
    {
      id: "src-messaging",
      name: "SMS / WhatsApp provider",
      system: "Messaging provider",
      table: "Delivery receipts and replies",
      icon: "sms",
      direction: "in",
      owner: "Kavya Reddy",
      access: "unconfirmed",
      accessNote:
        "Provider test access is an assumption (AS-02) until the Integration Owner confirms it.",
      neededBy: ["REQ-02", "REQ-04"],
      cite: "India BRD",
      gap: "Provider confirmed in discovery. WhatsApp uses template messages only.",
      fields: [
        { id: "delivery_status", label: "Delivery status", type: "code", samples: ["delivered"] },
        { id: "reply_keyword", label: "Reply keyword", type: "text", samples: ["STOP"] },
      ],
    },
    {
      id: "src-salesforce",
      name: "Sales destination",
      system: "Salesforce",
      table: "Sales / consultation queue",
      icon: "handoff",
      direction: "out",
      owner: "Ananya Das",
      access: "documented",
      neededBy: ["REQ-05"],
      cite: "India BRD",
      gap: "Handoff destination. Confirm the queue in discovery.",
      /** Named in the documents, but its column list has not been supplied yet. */
      fieldCount: 8,
      fieldLabel: "handoff fields",
      fields: [],
    },
  ],
};

/**
 * Monitoring overview (S38): the standing health picture for the live system —
 * hero funnel, headline measures per time range and the AIAE suggestions that
 * are waiting for a decision. Sample evidence only.
 */
const monitoringOverview = {
  trafficNote: "POC: only leads with valid consent for a channel are contacted.",
  healthTitle: "Running normally",
  healthBody:
    "No breach appears in the latest configured sample evidence; one message-language suggestion needs review.",
  heroLabel: "leads handed to sales",

  ranges: {
    "24h": { factor: 1 / 30, label: "last 24 hours", prevLabel: "previous day" },
    "7d": { factor: 7 / 30, label: "last 7 days", prevLabel: "previous 7 days" },
    "30d": { factor: 1, label: "last 30 days", prevLabel: "previous 30 days" },
  },

  funnel: [
    { id: "selected", label: "Selected", count: 3400 },
    { id: "passed", label: "Consent passed", count: 2210 },
    { id: "messaged", label: "Messaged", count: 2050 },
    { id: "replied", label: "Replied", count: 236 },
    { id: "handedOff", label: "Handed to sales", count: 74 },
  ],

  funnelPrev: [3310, 2120, 1960, 198, 61],

  filters: {
    journeys: [
      { value: "senior", label: "Senior customer", share: 0.38, mult: [1, 1.05, 1, 1.2, 1.25] },
      { value: "dormant", label: "Dormant revival", share: 0.62, mult: [1, 0.97, 1, 0.88, 0.85] },
    ],
    sources: [
      { value: "web", label: "Website / campaign forms", share: 0.45, mult: [1, 1.04, 1, 1.05, 1.05] },
      { value: "history", label: "Earlier campaign leads", share: 0.55, mult: [1, 0.97, 1, 0.96, 0.96] },
    ],
    channels: [
      { value: "email", label: "Email · Adobe Campaign", share: 0.68, mult: [1, 1, 1, 1, 1] },
      { value: "sms", label: "SMS", share: 0.22, mult: [1, 1, 1, 0.82, 0.82] },
      { value: "whatsapp", label: "WhatsApp (template messages)", share: 0.1, mult: [1, 1, 1, 0.65, 0.65] },
    ],
  },

  breakdowns: {
    journeyTitle: "Handed to sales, by journey",
    journeyStage: 4,
    sourceTitle: "Selected, by source",
    sourceStage: 0,
  },

  stuck: [
    {
      id: "hindi",
      icon: "language",
      count: 640,
      label: "{n} seniors who prefer Hindi get English revival messages",
      reason: "Version 1 sends revival messages in English only.",
      recId: "REC-IN-01",
    },
    {
      id: "dnc",
      icon: "shield",
      count: 312,
      label: "{n} leads on the do-not-contact list",
      reason: "They get no messages, as designed.",
    },
    {
      id: "template",
      icon: "message",
      count: 38,
      label: "{n} WhatsApp messages waiting for an approved template",
      reason:
        "WhatsApp sends approved template messages only; email went out instead.",
    },
  ],

  dropText:
    "Biggest drop: 88% of messaged leads have not replied yet. REC-IN-01 looks at seniors who prefer Hindi.",

  incidents: 0,
  incidentLog: [
    {
      id: "INC-OK",
      status: "Closed",
      title: "No open incidents",
      detail: "Guardrails and delivery checks are normal in this range.",
      timeAgo: "45 min ago",
    },
  ],

  kpis: [
    {
      id: "recheck",
      label: "Consent recheck pass rate",
      unit: "%",
      values: { "24h": "66", "7d": "65", "30d": "65" },
      deltas: {
        "24h": "+1 pt vs previous day",
        "7d": "No change",
        "30d": "+1 pt vs previous 30 days",
      },
      tones: { "24h": "neutral", "7d": "neutral", "30d": "success" },
      spark: [64, 64.5, 63.8, 65, 64.2, 65.1, 64.8, 65.5, 65, 64.6, 65.2, 65, 64.9, 65],
    },
    {
      id: "reply",
      label: "Reply rate",
      unit: "%",
      values: { "24h": "10.9", "7d": "11.4", "30d": "11.5" },
      deltas: {
        "24h": "−0.6 pts",
        "7d": "+0.4 pts",
        "30d": "+1.4 pts vs previous 30 days",
      },
      tones: { "24h": "neutral", "7d": "success", "30d": "success" },
      spark: [10.1, 10.3, 10.2, 10.6, 10.9, 10.7, 11.1, 11, 11.3, 11.2, 11.5, 11.4, 11.3, 11.5],
    },
    {
      id: "optout",
      label: "Opt-out rate",
      unit: "%",
      values: { "24h": "1.5", "7d": "1.4", "30d": "1.4" },
      deltas: {
        "24h": "+0.1 pts",
        "7d": "No change",
        "30d": "−0.2 pts vs previous 30 days",
      },
      tones: { "24h": "neutral", "7d": "neutral", "30d": "success" },
      spark: [1.6, 1.55, 1.6, 1.5, 1.55, 1.45, 1.5, 1.42, 1.48, 1.4, 1.45, 1.4, 1.42, 1.4],
    },
    {
      id: "failures",
      label: "Delivery failures",
      unit: "%",
      values: { "24h": "0.6", "7d": "0.6", "30d": "0.6" },
      deltas: {
        "24h": "No change",
        "7d": "No change",
        "30d": "No change",
      },
      tones: { "24h": "neutral", "7d": "neutral", "30d": "neutral" },
      spark: [0.6, 0.62, 0.58, 0.6, 0.61, 0.59, 0.6, 0.58, 0.62, 0.6, 0.59, 0.6, 0.61, 0.6],
    },
    {
      id: "p95",
      label: "p95 send delay",
      unit: "min",
      values: { "24h": "5.2", "7d": "5.0", "30d": "5.0" },
      hint: "Limit 10 min · 8.2 min at 09:00 IST",
      spark: [5.1, 5.0, 5.05, 4.95, 5.0, 4.9, 5.0, 5.05, 4.95, 5.0, 4.98, 5.0, 5.02, 5.0],
    },
  ],

  guardrailStats: [
    {
      id: "consent",
      label: "Consent rechecked",
      value: "100%",
      detail:
        "Every one of {sends} revival messages rechecked consent for its channel first.",
      scale: { sends: 5240 },
    },
    {
      id: "dnc",
      label: "Do-not-contact respected",
      value: "0",
      valueNote: "breaches",
      detail: "{dnc} leads on the do-not-contact list got nothing.",
      scale: { dnc: 312 },
    },
    {
      id: "window",
      label: "Contact-window holds",
      value: "{holds}",
      valueNote: "held",
      detail:
        "Messages due outside 09:00–21:00 IST were held until 09:00 IST.",
      scale: { holds: 455 },
    },
  ],

  suggestions: [
    {
      id: "REC-IN-01",
      kind: "business",
      title: "Send revival messages in Hindi to Hindi-preferring seniors",
      summary:
        "Seniors who chose Hindi reply far less often to English revival messages. Sending the approved Hindi templates to them should bring replies close to the English-speaking group.",
      evidence:
        "In 30 days, 640 seniors who chose Hindi replied to 4.1% of English revival messages, versus 9.8% for seniors who chose English.",
      sample: "640 leads in 30 days",
      validation: "Development sample · outcome not yet validated by MetLife",
      reqs: ["REQ-06"],
      reqTitle:
        "Messages in the lead’s preferred language (English or Hindi)",
      effect: "+40 replies a month (estimate)",
      impact: "+40 replies a month",
      approverRoles: ["businessOwner", "compliance"],
      compliance: true,
      complianceNote:
        "Compliance is added automatically because the outreach wording changes.",
      technical: [
        "Language + segment: choose the Hindi revival template when the preferred language is Hindi; otherwise English.",
        "Templates: use only Hindi templates approved by Compliance; WhatsApp stays template messages only.",
        "Consent per channel and the do-not-contact recheck do not change.",
      ],
     },
   ],
};

// Azure Boards mock data for the India lead nurturing system. The board is
// one project per system: AIAE generates work items automatically as the
// lifecycle stages progress (aiTasksFor), and anything the team adds by hand
// is stamped as person-created, so readers can tell the two apart. Keep
// API-shaped records here so the UI can later switch to real endpoints
// without rewriting the component layout.

const boardMembers = [
  { id: "m1", name: "Priya Sharma", initials: "PS", color: "#dbeafe", ink: "#1e40af", role: "Business Owner" },
  { id: "m2", name: "Arjun Mehta", initials: "AM", color: "#ffedd5", ink: "#9a3412", role: "Customer Data Lead" },
  { id: "m3", name: "Neha Iyer", initials: "NI", color: "#dbeafe", ink: "#1e40af", role: "Solution Architect" },
  { id: "m4", name: "Rohan Gupta", initials: "RG", color: "#e9f2fd", ink: "#0b57ae", role: "QA and Security Lead" },
  { id: "m5", name: "Kavya Reddy", initials: "KR", color: "#dcfce7", ink: "#166534", role: "Campaign Manager" },
  { id: "m6", name: "Ananya Das", initials: "AD", color: "#ecfccb", ink: "#3f6212", role: "Platform Operations Lead" },
  { id: "m7", name: "Sanjay Kulkarni", initials: "SK", color: "#fee2e2", ink: "#991b1b", role: "Compliance Officer" },
];

const boardLabels = {
  Feature: { tone: "info" },
  Integration: { tone: "warning" },
  Consent: { tone: "ai" },
  Messaging: { tone: "success" },
  Compliance: { tone: "danger" },
  Data: { tone: "neutral" },
};

/** The work-item types the project's process defines (Agile here). */
const workItemTypes = ["Task", "Bug", "User Story", "Feature", "Epic"];

const workItemTypeTone = {
  Task: "neutral",
  Bug: "danger",
  "User Story": "info",
  Feature: "ai",
  Epic: "warning",
  Enabler: "warning",
};

const boardColumns = [
  { id: "todo", title: "To do", dot: "bg-n-400" },
  { id: "progress", title: "In progress", dot: "bg-blue-600" },
  { id: "review", title: "In review", dot: "bg-ai-500" },
  { id: "done", title: "Done", dot: "bg-success-600" },
];

/** The single board: one system, one project. */
const boardProject = {
  id: "india-lead-nurturing",
  key: "LNS",
  name: "India Lead Nurturing System",
  shortName: "India Lead Nurturing",
  // The Azure DevOps organization this project maps to, so a work item can
  // link out to its source record. Null until a project really exists there.
  url: "https://dev.azure.com/metlife-india/Lead%20Nurturing",
  description:
    "AIAE creates work items as the system moves through its lifecycle. Items it generates carry the AIAE badge; anything the team adds is marked with its creator.",
};

/** Every workspace project has a board — one project per system. The India
    system owns the mock project as-is; for any other system, the name and key
    follow the system until boards arrive from the API. */
const boardProjectFor = (system) => {
  if (system.name === boardProject.name) return boardProject;

  const initials = system.name
    .split(/[\s-]+/)
    .filter(Boolean)
    .slice(0, 3)
    .map((part) => part[0].toUpperCase())
    .join("");

  return {
    ...boardProject,
    id: system.id,
    key: initials || system.id.toUpperCase(),
    name: system.name,
    shortName: system.name,
    url: null,
  };
};

/** Work items AIAE generates, grouped by the lifecycle stage that produced
    them. `activeStatus` is the status while the stage is still running; once
    the stage finishes, every one of its items is Done. */
const aiWorkItemsByModuleId = {
  context: [
    { key: "LNS-101", title: "Summarise the India BRD into the system brief", description: "Distil goals, journeys and scope from the India BRD so every later stage reads the same brief.", priority: "Normal", assigneeId: "m1", labels: ["Feature"], due: "Nov 2", dueISO: "2026-11-02", activeStatus: "In progress" },
    { key: "LNS-102", title: "Draft clarification questions for consent gaps", description: "Ask about the SMS STOP reply scope and the channel-wide opt-out before requirements begin.", priority: "High", assigneeId: "m1", labels: ["Consent"], due: "Nov 3", dueISO: "2026-11-03", activeStatus: "In progress" },
    { key: "LNS-103", title: "Assemble the context package for reviewers", description: "Collect the inputs, constraints and open questions into the package the stage review signs off.", priority: "Normal", assigneeId: "m3", labels: ["Feature"], due: "Nov 3", dueISO: "2026-11-03", activeStatus: "In review" },
  ],
  requirements: [
    { key: "LNS-201", title: "Write REQ-01 · Capture and de-duplicate leads", description: "One record per person, matched on phone_e164 or email, with every source listed.", priority: "High", assigneeId: "m2", labels: ["Data"], due: "Nov 4", dueISO: "2026-11-04", activeStatus: "In progress" },
    { key: "LNS-202", title: "Write REQ-02 · Per-channel consent and opt-outs", description: "Consent per email, SMS and WhatsApp is checked before every message, along with the do-not-contact list.", priority: "High", assigneeId: "m3", labels: ["Consent"], due: "Nov 4", dueISO: "2026-11-04", activeStatus: "In progress" },
    { key: "LNS-203", title: "Write REQ-03 · Segment leads into four journeys", description: "Young professional, life event, senior customer and dormant revival, from survey answers and age.", priority: "Normal", assigneeId: "m3", labels: ["Feature"], due: "Nov 4", dueISO: "2026-11-04", activeStatus: "In review" },
    { key: "LNS-204", title: "Write REQ-04 · Contact window and follow-up limits", description: "Messages only between 09:00 and 21:00 IST, with at most three follow-ups per journey.", priority: "Normal", assigneeId: "m3", labels: ["Messaging"], due: "Nov 5", dueISO: "2026-11-05", activeStatus: "In review" },
    { key: "LNS-205", title: "Write REQ-05 · Priority handoff at score 80", description: "Rule-based score from opens, clicks and replies; leads at 80+ go to sales with a summary.", priority: "High", assigneeId: "m3", labels: ["Integration"], due: "Nov 5", dueISO: "2026-11-05", activeStatus: "In review" },
    { key: "LNS-206", title: "Write REQ-06 · Messages in the preferred language", description: "English or Hindi templates only, with WhatsApp messages drawn from approved templates.", priority: "Normal", assigneeId: "m5", labels: ["Messaging"], due: "Nov 5", dueISO: "2026-11-05", activeStatus: "To do" },
  ],
  data: [
    { key: "LNS-301", title: "Map lead form fields to the lead table", description: "Field mapping across the web, preference-centre and campaign sources into the lead record.", priority: "High", assigneeId: "m2", labels: ["Data", "Integration"], due: "Nov 6", dueISO: "2026-11-06", activeStatus: "In progress" },
    { key: "LNS-302", title: "Schema the consent and message events tables", description: "The consent state per channel and the open, click, reply and opt-out events behind the score.", priority: "High", assigneeId: "m2", labels: ["Data"], due: "Nov 6", dueISO: "2026-11-06", activeStatus: "In progress" },
    { key: "LNS-303", title: "Draft the model and expected results", description: "The record model and the expected results the build will be tested against.", priority: "Normal", assigneeId: "m3", labels: ["Data", "Feature"], due: "Nov 7", dueISO: "2026-11-07", activeStatus: "In review" },
  ],
  plan: [
    { key: "LNS-401", title: "Draft the build plan from approved requirements", description: "Sequence the build work so REQ-01 and REQ-02 land first and every requirement has an owner.", priority: "High", assigneeId: "m3", labels: ["Feature"], due: "Nov 7", dueISO: "2026-11-07", activeStatus: "In progress" },
    { key: "LNS-402", title: "Write REQ-02 and REQ-04 test scenarios", description: "Scenario tests for the consent gate and the 09:00–21:00 IST window boundaries.", priority: "Normal", assigneeId: "m4", labels: ["Feature"], due: "Nov 7", dueISO: "2026-11-07", activeStatus: "To do" },
  ],
  build: [
    { key: "LNS-501", title: "Build the consent pre-send gate", description: "The check before every send: per-channel consent, opt-outs and the do-not-contact list.", priority: "High", assigneeId: "m3", labels: ["Consent", "Integration"], due: "Nov 8", dueISO: "2026-11-08", activeStatus: "In progress" },
    { key: "LNS-502", title: "Build journey routing for the four segments", description: "Score survey answers and age into one journey per lead, with no double routing.", priority: "High", assigneeId: "m3", labels: ["Feature"], due: "Nov 8", dueISO: "2026-11-08", activeStatus: "In progress" },
    { key: "LNS-503", title: "Wire in the priority score and sales handoff", description: "Opens, clicks and replies raise the rule-based score; 80+ hands off with a summary.", priority: "Normal", assigneeId: "m2", labels: ["Integration"], due: "Nov 9", dueISO: "2026-11-09", activeStatus: "To do" },
  ],
  test: [
    { key: "LNS-601", title: "Run the 09:00 and 21:00 IST boundary tests", description: "Messages due just outside the window are held, not dropped, and sent at the next open.", priority: "High", assigneeId: "m4", labels: ["Feature"], due: "Nov 9", dueISO: "2026-11-09", activeStatus: "In progress" },
    { key: "LNS-602", title: "Test duplicate capture with two forms, one phone", description: "Same phone number across web and campaign forms leaves a single lead with both sources.", priority: "Normal", assigneeId: "m4", labels: ["Data"], due: "Nov 9", dueISO: "2026-11-09", activeStatus: "To do" },
  ],
  uat: [
    { key: "LNS-701", title: "Prepare the UAT checklist with the testers", description: "Sign-off list for the business and technical testers, walking every requirement.", priority: "High", assigneeId: "m1", labels: ["Feature"], due: "Nov 10", dueISO: "2026-11-10", activeStatus: "In progress" },
    { key: "LNS-702", title: "Capture UAT feedback into fixes", description: "Turn tester findings into fixes and re-tests before the release is approved.", priority: "Normal", assigneeId: "m4", labels: ["Feature"], due: "Nov 10", dueISO: "2026-11-10", activeStatus: "To do" },
  ],
  handover: [
    { key: "LNS-801", title: "Prepare the runbook for operations", description: "Run instructions, contact owners and the 09:00 IST contact window for the live system.", priority: "High", assigneeId: "m6", labels: ["Feature"], due: "Nov 11", dueISO: "2026-11-11", activeStatus: "In progress" },
    { key: "LNS-802", title: "Publish the handover report and next steps", description: "What was built, what was verified and what MetLife validates next for the India system.", priority: "Normal", assigneeId: "m6", labels: ["Feature"], due: "Nov 11", dueISO: "2026-11-11", activeStatus: "To do" },
  ],
};

/** Fields the board reads beyond the source records: the process type, story
    points, the sprint each item is planned into and its backlog parent. Later
    this merges with the Work Item Tracking payload instead. */
const workItemMeta = {
  "LNS-101": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-102": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-103": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-capture", attachments: 2 },
  "LNS-201": { type: "User Story", effort: 5, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-202": { type: "User Story", effort: 5, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-203": { type: "User Story", effort: 3, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-204": { type: "User Story", effort: 3, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-205": { type: "User Story", effort: 5, sprintId: "sprint-6", parentId: "feat-scoring" },
  "LNS-206": { type: "User Story", effort: 2, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-301": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-302": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-303": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform", attachments: 1 },
  "LNS-401": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-402": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-501": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-502": { type: "Task", effort: 5, sprintId: "sprint-6", parentId: "feat-journeys" },
  "LNS-503": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-scoring" },
  "LNS-601": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-602": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-capture" },
  "LNS-701": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-702": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform" },
  "LNS-801": { type: "Task", effort: 3, sprintId: "sprint-6", parentId: "feat-platform", attachments: 1 },
  "LNS-802": { type: "Task", effort: 2, sprintId: "sprint-6", parentId: "feat-platform" },
};

/** Discussion that already happened on the items, so the drawer opens with a
    live-looking thread. New comments append locally in the session. */
const workItemComments = {
  "LNS-201": [
    { authorId: "m1", at: "Nov 1, 2026", text: "Reads well. The de-duplicate must run before enrichment so we never merge two campaign leads into one." },
    { authorId: "m2", at: "Nov 2, 2026", text: "Agreed — order is dedupe first, then the enrichment joins." },
  ],
  "LNS-501": [
    { authorId: "m4", at: "Nov 3, 2026", text: "Boundary cases to cover: consent revoked mid-sentence and the do-not-contact flag set between events and send." },
  ],
  "LNS-801": [
    { authorId: "m6", at: "Nov 4, 2026", text: "Ops wants the runbook to name the contact-window owner for each channel explicitly." },
  ],
};

/** Where a work item links on the Azure DevOps org. */
const workItemUrl = (key, baseUrl = "https://dev.azure.com/metlife-india/Lead%20Nurturing") =>
  `${baseUrl}/_workitems/edit/${String(key).split("-").pop()}`;

/** The project's iterations. Sprint 6 is running; its planning data carries
    the capacity board. Sprint 7 holds the planned backlog items. */
const boardSprints = [
  { id: "sprint-5", name: "Sprint 5", startISO: "2026-10-12", endISO: "2026-10-25", state: "closed" },
  { id: "sprint-6", name: "Sprint 6", startISO: "2026-10-26", endISO: "2026-11-08", state: "current" },
  { id: "sprint-7", name: "Sprint 7", startISO: "2026-11-09", endISO: "2026-11-22", state: "future" },
];

/** Per-member capacity for sprint planning, in working days of the sprint. */
const boardCapacity = {
  "sprint-6": [
    { memberId: "m1", capacity: 7, daysOff: 3 },
    { memberId: "m2", capacity: 9, daysOff: 1 },
    { memberId: "m3", capacity: 10, daysOff: 0 },
    { memberId: "m4", capacity: 8, daysOff: 2 },
    { memberId: "m5", capacity: 6, daysOff: 4 },
    { memberId: "m6", capacity: 9, daysOff: 1 },
    { memberId: "m7", capacity: 5, daysOff: 5 },
  ],
};

/** The backlog tree the project's process renders: one epic, its features and
    the stories or tasks beneath them. Feature leaves are the work items the
    process defines, gathered from the meta; the seeds each feature carries are
    the next sprint's planned rows. Leaves whose key matches a live board item
    show that item's state; anything not generated yet shows Planned. */
const workItemSourceByKey = new Map(
  Object.values(aiWorkItemsByModuleId).flat().map((item) => [item.key, item]),
);

const leavesForFeature = (featureId) => [
  ...Object.entries(workItemMeta)
    .filter(([, meta]) => meta.parentId === featureId)
    .map(([key, meta]) => {
      const source = workItemSourceByKey.get(key) ?? {};
      return {
        key,
        type: meta.type,
        title: source.title ?? key,
        effort: meta.effort,
        sprintId: meta.sprintId,
        assigneeId: source.assigneeId,
        priority: source.priority ?? "Normal",
        labels: source.labels ?? [],
      };
    }),
];

const featureLeaves = {
  "feat-capture": [
    { key: "LNS-901", type: "User Story", title: "Survey answers mapped into lead attributes", effort: 5, sprintId: "sprint-7", assigneeId: "m2", priority: "Normal", labels: ["Data"] },
  ],
  "feat-journeys": [
    { key: "LNS-902", type: "User Story", title: "Author journey copy in Hindi and English", effort: 3, sprintId: "sprint-7", assigneeId: "m5", priority: "High", labels: ["Messaging"] },
  ],
  "feat-scoring": [
    { key: "LNS-903", type: "Task", title: "Instrument the handoff summary payload for CRM", effort: 2, sprintId: "sprint-7", assigneeId: "m3", priority: "Normal", labels: ["Integration"] },
  ],
  "feat-platform": [
    { key: "LNS-904", type: "User Story", title: "Audit log for every consent state change", effort: 5, sprintId: "sprint-7", assigneeId: "m6", priority: "Normal", labels: ["Compliance"] },
  ],
};

const featureNode = (id, key, title) => ({
  id,
  key,
  type: "Feature",
  title,
  children: [...leavesForFeature(id), ...featureLeaves[id]],
});

const boardBacklog = [
  {
    id: "epic-lns-v1",
    key: "LNS-1",
    type: "Epic",
    title: "India Lead Nurturing — v1.0",
    children: [
      featureNode("feat-capture", "LNS-2", "Capture, de-duplicate and consent-gate every lead"),
      featureNode("feat-journeys", "LNS-3", "Segment leads into journeys and message them"),
      featureNode("feat-scoring", "LNS-4", "Score, route and hand off qualified leads"),
      featureNode("feat-platform", "LNS-5", "Data platform, development validation and candidate handoff"),
    ],
  },
];

/** The AIAE work items the given lifecycle progress has produced. A stage
    that has started puts its items on the board; a finished stage marks them
    all Done; a stage not yet reached stays off the board entirely. */
const aiTasksFor = (progressById = {}) => {
  const tasks = [];
  for (const [moduleId, items] of Object.entries(aiWorkItemsByModuleId)) {
    const percent = progressById[moduleId] ?? 0;
    if (!percent) continue;
    for (const item of items) {
      const meta = workItemMeta[item.key] ?? {};
      tasks.push({
        ...item,
        type: meta.type ?? "Task",
        effort: meta.effort ?? 0,
        sprintId: meta.sprintId ?? "sprint-6",
        parentId: meta.parentId ?? null,
        attachments: meta.attachments ?? 0,
        status: percent >= 100 ? "Done" : (item.activeStatus ?? "In progress"),
        id: item.key.toLowerCase(),
        source: "ai",
        comments: workItemComments[item.key] ?? [],
        dueSoon: false,
        activity: `Generated by AIAE from the ${moduleId} stage, v1.0.`,
        url: boardProject.url ? workItemUrl(item.key, boardProject.url) : null,
      });
    }
  }
  return tasks;
};
/**
 * Enabler readiness (Stage 00a): the one record of every access, registration
 * and environment MetLife has to provide. MetLife raises and owns each ticket;
 * AIAE only tracks it here. Each row says what it is needed before, so only
 * that activity pauses while it is open.
 *
 * `needed` is a key of `enablerNeeded`. `preview` marks the rows the deployed
 * preview waits on. Ticket, owner, scope, target date, escalation, evidence,
 * verification and expiry start empty — MetLife fills them in.
 */
const enablerNeeded = {
  metlife: "MetLife onboarding",
  design: "Stage 04 · Design",
  build: "Stage 06 · Build",
  test: "Stage 07 · Test",
  demo: "Stage 08 · Demonstration",
};

const enabler = (row) => ({
  ticket: "", action: "", owner: "", scope: "", targetDate: "", escalation: "",
  status: "not-raised", evidence: "", verification: "", expiry: "",
  source: "intake", ...row,
});

const enablerRecords = [
  enabler({ id: "EN-01", action: "01", title: "EAI code", category: "Registration", group: "Governance", needed: "metlife", team: "Enterprise Application Inventory",
    summary: "Register the application in the Enterprise Application Inventory.",
    message: "Please raise the EAI registration for this use case and share the EAI code once it is issued." }),
  enabler({ id: "EN-02", action: "02", title: "DPC code(s)", category: "Registration", group: "Governance", needed: "metlife", team: "Finance and project codes",
    summary: "Request the Distributed Project Codes that fund and link the application.",
    message: "Please request the DPC code(s) for this use case and link them to the EAI code." }),
  enabler({ id: "EN-03", action: "03", title: "PEGA (AI Lifecycle) registration", category: "Registration", group: "Governance", needed: "metlife", team: "AI governance",
    summary: "Register the use case on the PEGA AI Lifecycle platform before the MetIQ team is engaged.",
    message: "Please register this use case on PEGA (AI Lifecycle) and share the registration reference." }),
  enabler({ id: "EN-04", action: "04", title: "RUAI questionnaire", category: "Registration", group: "Governance", needed: "metlife", team: "Responsible Use of AI control partners",
    summary: "Complete the Responsible Use of AI questionnaire after alignment with the AI Engine.",
    message: "Please start the RUAI questionnaire for this use case and confirm who the control partner is." }),
  enabler({ id: "EN-05", action: "05", title: "PRA (Privacy Risk Assessment)", category: "Registration", group: "Governance", needed: "metlife", team: "Privacy office",
    summary: "Complete the Privacy Risk Assessment for the personal data this system handles.",
    message: "Please start the Privacy Risk Assessment for this use case and confirm the filing reference." }),
  enabler({ id: "IT-01", title: "Source and repository baseline", category: "Repository", group: "Code & CI", needed: "build",
    team: "MetLife source and repository support",
    summary: "Confirm the approved source repository, access boundaries, and the branch AIAE may use for proposed changes.",
    message: "Please confirm the approved repository, the correct working branch, and the reviewers for proposed changes. AIAE should work only within the approved scope and use the standard review process." }),
  enabler({ id: "IT-02", title: "Engineering tools and pipeline", category: "Engineering", group: "Code & CI", needed: "build",
    team: "MetLife DevOps / engineering support",
    summary: "Confirm the approved development environment, CI pipeline, code scans and delivery permissions.",
    message: "Please identify the approved development and pipeline tools and how AIAE can request limited access. Share the relevant policies and the team responsible for reviewing pipeline and security results." }),
  enabler({ id: "IT-03", title: "India dev runtime, registry and network", category: "Infrastructure", group: "Infrastructure", needed: "build",
    team: "MetLife cloud and network support",
    summary: "Confirm the permitted runtime location, network routes, storage and image registry for India development.",
    message: "Please confirm the approved India development environment, network routes and container registry. Specify access limits, retention rules and any infrastructure approvals required before provisioning." }),
  enabler({ id: "IT-04", title: "Preview review group", category: "Review", group: "Security", needed: "demo",
    team: "MetLife business and security reviewers",
    summary: "Identify the people who can review demonstrations and authorize the limited preview environment.",
    message: "Please provide the authorized preview reviewers and how approvals should be recorded. Preview access should remain limited to the named audience." }),
  enabler({ id: "IT-05", title: "System integration prerequisites", category: "Integrations", group: "Infrastructure", needed: "build",
    team: "MetLife application / integration support",
    summary: "Confirm integration endpoints, test data and prerequisites without requesting production secrets.",
    message: "Please confirm the development environment integration endpoints, documented interfaces and approved test data. Do not send production credentials or secrets in this request; use the approved secrets-management process." }),
  enabler({ id: "IT-06", title: "Runtime security profile", category: "Security", group: "Security", needed: "build",
    team: "MetLife security operations",
    summary: "Define the runtime security controls, access boundaries and evidence needed for review.",
    message: "Please confirm the runtime security baseline, audit logs, access restrictions and evidence required for approval. Specify the security owner for exceptions and periodic access review." }),
];

  return {
    systems,
    requirementDetails,
    dataSources,
    monitoringOverview,
    boardMembers,
    boardLabels,
    workItemTypes,
    workItemTypeTone,
    boardColumns,
    boardProject,
    boardProjectFor,
    boardSprints,
    boardCapacity,
    boardBacklog,
    aiTasksFor,
    enablerNeeded,
    enablerRecords,
  };
})();

const JP_ID = "jp-newsletter";
const IN_ID = "sys-001";

const registrySystems = [
  {
    id: JP_ID,
    name: "Japan Lead Management System",
    release: "POC",
    summary:
      "Routes newsletter and quote sign-ups into email journeys, emails only people who opted in, and hands engaged leads to advisors. Proof of concept on sample data.",
    health: "Healthy",
    stage: "POC",
    currentModule: "context",
    contextPercent: 0,
    fileCount: 6,
    owner: "Digital Sales",
    journeys: ["Newsletter subscriber", "Consultation request"],
    channels: ["Email"],
    pendingApprovals: 0,
    handoffs: 96,
    handoffWindow: "30 days",
    trend: [12, 18, 16, 24, 21, 30, 28, 38, 35, 46, 43, 52],
    note: "Synced 2 hours ago",
    marketCode: "JP",
    marketName: "Japan",
    workspaceId: "ws-jp-digital-sales",
    locale: "ja-JP",
    timeZone: "Asia/Tokyo",
    timeZoneLabel: "JST",
  },
  {
    ...india.systems[0],
    marketCode: "IN",
    marketName: "India",
    workspaceId: "ws-in-digital-marketing",
    locale: "en-IN",
    timeZone: "Asia/Kolkata",
    timeZoneLabel: "IST",
  },
];

/** Deep-copy while turning India wording into the Japan example's wording. */
function japanize(value) {
  if (typeof value === "string") return japanizeString(value);
  if (Array.isArray(value)) return value.map(japanize);
  if (value && typeof value === "object") {
    if (value instanceof Date) return value;
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [key, japanize(item)]),
    );
  }
  return value;
}

const INDIA_NAMES = [
  "Priya Sharma", "Arjun Mehta", "Neha Iyer", "Rohan Gupta", "Kavya Reddy",
  "Vikram Singh", "Ananya Das", "Sanjay Kulkarni", "Meera Joshi", "Rahul Thakur",
  "Aditi Nair", "Suresh Pillai", "Nisha Bhandari", "Imtiaz Khan", "Deepak Rao",
  "Pooja Menon", "Rajesh Pillai", "Anjali Verma", "Sameer Gupta", "Kiran Patel",
  "Riya Chatterjee", "Manish Agarwal", "Sneha Kulkarni", "Arjun Desai", "Farhan Ali",
  "Divya Rao", "Nikhil Verma", "Priyanka Sen", "Rohan Malhotra", "Tanvi Shah",
];

const JAPAN_NAMES = [
  "Aiko Tanaka", "Kenji Sato", "Yuki Mori", "Haruto Ito", "Daichi Suzuki",
  "Mei Kobayashi", "Ren Takahashi", "Sora Watanabe", "Hana Ogawa", "Emi Nakamura",
  "Yui Sato", "Ken Tanaka", "Misaki Suzuki", "Hina Takahashi", "Daisuke Watanabe",
  "Akira Ito", "Yu Kobayashi", "Megumi Yamamoto", "Sakura Kato", "Sota Yamada",
  "Aoi Nishimura", "Riku Hashimoto", "Hana Fujimoto", "Ren Matsumoto", "Emi Chiba",
  "Yuto Ikeda", "Nana Saito", "Kaito Okada", "Mio Hasegawa", "Haru Nakamura",
];

/* Longest first so a phrase is replaced once, as a whole. */
const REPLACEMENTS = [
  ["PNB MetLife India Insurance Company Limited", "MetLife Japan"],
  ["India Lead Nurturing System", "Japan Lead Management System"],
  ["India AIAE instance (PNB MetLife)", "Japan AIAE instance"],
  ["India telemarketing preferences (TRAI TCCCPR / DND)", "Japan rules for marketing email (opt-in)"],
  ["India data protection rules (PDDP Act 2023)", "Japan privacy rules (APPI)"],
  ["aiae-india-lead-nurturing-shared", "aiae-japan-lead-management-shared"],
  ["aiae-india-lead-nurturing-system", "aiae-japan-lead-management-system"],
  ["Reusing Japan content, data or rules", "Reusing India content, data or rules"],
  ["Go live (pilot)", "Hand over the Japan POC"],
  ["Business UAT sheet", "Business UAT sheet"],
  ["India pilot environment", "Japan POC environment · sample traffic"],
  ["per-channel consent and opt-outs", "email opt-in (OPT_IN)"],
  ["per-channel consent", "email opt-in (OPT_IN)"],
  ["SMS STOP reply scope", "OPT_IN withdrawal scope"],
  ["do-not-contact list", "opt-in withdrawal list"],
  ["Do-not-contact list", "Opt-in withdrawal list"],
  ["do-not-contact", "opt-in withdrawal"],
  ["Do-not-contact", "Opt-in withdrawal"],
  ["WhatsApp messages waiting for an approved template", "Japanese emails waiting for compliance review"],
  ["WhatsApp templates", "approved Japanese email templates"],
  ["English or Hindi", "Japanese or English"],
  ["English, Hindi", "Japanese, English"],
  ["English revival messages", "Japanese revival messages"],
  ["Head of Digital Marketing", "Digital Sales Manager, Japan"],
  ["Customer Data Lead", "Customer Data Manager"],
  ["QA and Security Lead", "QA Lead, Digital Sales"],
  ["CRM Platform Lead", "Platform Operations Lead"],
  ["Growth Analyst", "Digital Sales Analyst"],
  ["Pune", "Tokyo"],
  ["Central India", "Japan"],
  ["PNB MetLife", "MetLife Japan"],
  ["pnbmetlife-aiae", "metlife-jp-aiae"],
  ["metlife-india", "metlife-japan"],
  ["metlife.in", "newsletter.metlife-japan.example"],
  ["DPDP Act 2023", "APPI"],
  ["TRAI TCCCPR / DND", "Japan email opt-in rules"],
  ["Aadhaar", "customer reference number"],
  ["PAN card", "identity document"],
  ["IRDAI", "Japan regulator"],
  ["PMLI", "MetLife Japan"],
  ["印度", "日本"],
  ["India Lead Nurturing", "Japan Lead Management"],
  ["Lead Nurturing", "Lead Management"],
  ["WhatsApp", "LINE"],
  ["whatsapp", "line"],
  ["Hindi", "Japanese"],
  ["Tamil", "Japanese"],
  ["Indian", "Japanese"],
  ["India", "Japan"],
  ["Asia/Kolkata", "Asia/Tokyo"],
  ["en-IN", "ja-JP"],
  ["IST", "JST"],
  ["INR", "JPY"],
  ["₹", "¥"],
  ["Young professional", "Newsletter subscriber"],
  ["young professional", "newsletter subscriber"],
  ["Senior customer", "Consultation request"],
  ["senior customer", "consultation request"],
  ["Dormant revival", "Seminar applicant"],
  ["dormant revival", "seminar applicant"],
  ["Active buyer", "Consultation request"],
  ["active buyer", "consultation request"],
  ["J1 Intake", "Newsletter subscriber"],
  ["J2 Nurture", "Brochure requester"],
  ["J3 Revival", "Seminar applicant"],
  ["J4 Escalation", "Consultation request"],
  ["consent_active", "OPT_IN"],
  ["phone_e164", "QUOTE_NO / MAIL_ID"],
  ["Pilot", "POC"],
  ["pilot", "POC"],
  ...INDIA_NAMES.map((name, i) => [name, JAPAN_NAMES[i]]),
].sort((a, b) => b[0].length - a[0].length);

function japanizeString(text) {
  return REPLACEMENTS.reduce(
    (value, [from, to]) => value.split(from).join(to),
    text,
  );
}

function makeJapanData() {
  const transformed = Object.fromEntries(
    Object.entries(india).map(([key, value]) => {
      if (typeof value === "function") {
        return [key, (...args) => japanize(value(...args))];
      }
      return [key, japanize(value)];
    }),
  );

  return {
    ...transformed,
    requirementDetails: {
      ...transformed.requirementDetails,
      version: 1,
      status: "Draft",
      businessOwner: "Aiko Tanaka",
      scope: {
        body:
          "A lead management system for MetLife Japan that captures newsletter, quote, consultation and seminar sign-ups, emails only people who opted in, routes each lead into one of four journeys and hands engaged leads to advisors in Salesforce. It runs as a proof of concept on sample data and must match the deployed Japan POC for J-01–J-04.",
        facts: [
          { label: "Goal", value: "More completed consultations within the same budget" },
          { label: "Market", value: "Japan · proof of concept · times in JST" },
          { label: "Channel", value: "Email through Adobe Campaign. LINE and SMS later." },
          { label: "Handoff", value: "Salesforce advisor queue with an 8-field summary" },
        ],
        cites: ["BRD v1.2 · Goals", "Workshop notes · Sep 2026"],
      },
      brd: {
        objective:
          "Email only opted-in people and hand ready leads to advisors in Salesforce.",
        inScope: [
          "Newsletter, quote, consultation and seminar sign-ups",
          "OPT_IN gating and quiet hours (proposed)",
          "Four journeys with survey and age-based routing",
          "Rule-based priority score",
          "Salesforce advisor handoff with an 8-field summary",
        ],
        dependencies: [
          "Approved Context Package, Version 1",
          "Adobe Campaign email access",
          "Compliance confirmation of quiet hours",
        ],
        gate: "The Business Owner approves the exact requirements version before Data design opens.",
      },
      itemExtras: {
        "REQ-01": { priority: "Must", exclusions: "Merging separate people who happen to share an email." },
        "REQ-02": { priority: "Must", exclusions: "Sending email on the basis of a service interaction alone." },
        "REQ-03": { priority: "Must", exclusions: "Free-text product recommendation." },
        "REQ-04": { priority: "Must", exclusions: "LINE and SMS sends; they are a later tier." },
        "REQ-05": { priority: "Should", exclusions: "Predictive or machine-learned scoring." },
        "REQ-06": { priority: "Must", exclusions: "Sending to a queue without the 8-field summary." },
        "REQ-07": { priority: "Should", exclusions: "Contacting active leads more often than their journey allows." },
        "REQ-08": { priority: "Must", exclusions: "Reading advisor outcomes back from Salesforce in the POC." },
      },
      items: [
        {
          id: "REQ-01",
          title: "Capture and de-duplicate sign-ups",
          type: "Functional",
          priority: "Must",
          flowStage: "capture",
          dependencies: [],
          businessReason: "Creates one trusted lead record before routing, emailing or handoff.",
          statement:
            "Capture newsletter, quote, consultation and seminar sign-ups, and match the same person across the three tables by email.",
          acceptance:
            "A person who signs up twice is stored once, with both sources recorded.",
          exclusions: "Merging separate people who happen to share an email.",
          status: "drafted",
          cites: ["Schema · 3 lead tables", "BRD v1.2 · §2 Lead capture"],
          rewrite: {
            statement:
              "Capture every newsletter, quote, consultation and seminar sign-up. When the same email appears in more than one table, keep one lead and record each source.",
            acceptance:
              "A person who signs up twice is stored once, and both sign-ups are listed on the lead.",
          },
        },
        {
          id: "REQ-02",
          title: "Email only people who opted in",
          type: "Functional",
          priority: "Must",
          flowStage: "consent",
          dependencies: ["REQ-01"],
          businessReason: "Protects opt-in and prevents email to people who withdrew consent.",
          statement:
            "Send lead management email only when OPT_IN is 1. A missing or withdrawn opt-in blocks all email.",
          acceptance:
            "No email is queued for a lead whose opt-in is 0, missing or withdrawn.",
          exclusions: "Sending email on the basis of a service interaction alone.",
          status: "drafted",
          cites: ["Consent rules · §1 Opt-in", "Schema · OPT_IN"],
          rewrite: {
            statement:
              "Send lead management email only to people whose OPT_IN is 1. If the opt-in is missing or has been withdrawn, send nothing.",
            acceptance:
              "A lead with OPT_IN 0, no OPT_IN or a withdrawn opt-in never has an email queued.",
          },
        },
        {
          id: "REQ-03",
          title: "Route each lead to the right journey",
          type: "Functional",
          priority: "Must",
          flowStage: "routing",
          dependencies: ["REQ-01"],
          businessReason: "Keeps each lead on one relevant journey instead of conflicting messages.",
          statement:
            "Route each lead using survey answers (consideration status ANS3, life event ANS4, asset formation ANS5) and age (from POWN_DOB) into four journeys: Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant.",
          acceptance:
            "Each sample lead lands in exactly one journey that matches its answers and age band.",
          exclusions: "Free-text product recommendation.",
          status: "drafted",
          cites: ["Journeys deck · Survey routing", "Schema · ANS3–ANS5"],
          rewrite: {
            statement:
              "Put each lead into one of four journeys (Email newsletter subscriber, Brochure requester, OLB applicant, Seminar applicant) using the survey answers ANS3, ANS4 and ANS5 and the age band from POWN_DOB.",
            acceptance:
              "Every sample lead ends up in exactly one journey that fits its answers and age band.",
          },
        },
        {
          id: "REQ-04",
          title: "Respect quiet hours and follow-up limits",
          type: "Functional",
          priority: "Must",
          flowStage: "nurture",
          dependencies: ["REQ-02", "REQ-03"],
          businessReason: "Controls when and how often email is sent so the journey stays consistent.",
          statement:
            "No email 21:00–08:00 JST (proposed). At most 3 follow-ups, the first after 1 day. Skip the survey reminder if the survey is already complete.",
          acceptance:
            "Email due during quiet hours is held until 08:00 JST, and a 4th follow-up is never sent.",
          exclusions: "LINE and SMS sends; they are a later tier.",
          status: "drafted",
          cites: ["Consent rules · §3 Quiet hours", "Workshop notes · follow-ups"],
          rewrite: {
            statement:
              "Hold email between 21:00 and 08:00 JST (proposed). Send at most 3 follow-ups, starting 1 day after sign-up, and skip the survey reminder when the survey is already done.",
            acceptance:
              "An email due during quiet hours waits until 08:00 JST, and no lead ever gets a 4th follow-up.",
          },
        },
        {
          id: "REQ-05",
          title: "Rule-based priority score",
          type: "Functional",
          priority: "Should",
          flowStage: "priority",
          dependencies: ["REQ-03", "REQ-04"],
          businessReason: "Makes advisor handoff decisions explainable.",
          statement:
            "Score priority from email opens and clicks and consultation-page visits. Every score change is explainable.",
          acceptance: "Each score change lists the events that caused it.",
          exclusions: "Predictive or machine-learned scoring.",
          status: "drafted",
          cites: ["BRD v1.2 · §5 Priority score"],
          rewrite: {
            statement:
              "Raise a lead’s priority score (rule-based) when they open or click an email or visit the consultation page, and keep the reason for every change.",
            acceptance: "Every score change shows the events that caused it.",
          },
        },
        {
          id: "REQ-06",
          title: "Hand off ready leads to advisors",
          type: "Functional",
          priority: "Must",
          flowStage: "handoff",
          dependencies: ["REQ-05"],
          businessReason: "Gives advisors the context they need to take the next action.",
          statement:
            "Leads at priority 80+, or who request a consultation, go to the Salesforce advisor queue with an 8-field summary.",
          acceptance:
            "Leads at 80+ reach the advisor queue within 5 minutes with all 8 fields.",
          exclusions: "Sending to a queue without the 8-field summary.",
          status: "drafted",
          cites: ["BRD v1.2 · §6 Advisor handoff", "Your answer · handoff fields"],
          rewrite: {
            statement:
              "Send a lead to the Salesforce advisor queue when its priority score reaches 80 or when it asks for a consultation, with the 8-field handoff summary.",
            acceptance:
              "A lead at 80+ is in the advisor queue within 5 minutes, with all 8 summary fields filled.",
          },
        },
        {
          id: "REQ-07",
          title: "Slow down dormant leads",
          type: "Functional",
          priority: "Should",
          flowStage: "nurture",
          dependencies: ["REQ-02", "REQ-03"],
          businessReason: "Prevents repeated email to leads who have stopped engaging.",
          statement:
            "Leads with no activity for 180 days move to a monthly revival email (reference rule).",
          acceptance: "An inactive lead gets at most one email a month.",
          exclusions: "Contacting active leads more often than their journey allows.",
          status: "drafted",
          cites: ["Journeys deck · Dormant leads"],
          rewrite: {
            statement:
              "When a lead has done nothing for 180 days, switch it to one revival email a month (reference rule).",
            acceptance: "A lead inactive for 180 days receives no more than one email a month.",
          },
        },
        {
          id: "REQ-08",
          title: "Record decisions and match the deployed Japan POC",
          type: "Functional",
          priority: "Must",
          flowStage: "audit",
          dependencies: ["REQ-02", "REQ-04", "REQ-06"],
          businessReason: "Makes every send, hold and handoff traceable for review.",
          statement:
            "Keep an audit trail of every send, hold and handoff decision with its rule and version. Outputs match the deployed Japan POC for J-01–J-04.",
          acceptance: "J-01–J-04 pass, and each decision shows its rule and version.",
          exclusions: "Reading advisor outcomes back from Salesforce in the POC.",
          status: "drafted",
          cites: ["UAT cases · J-01–J-04"],
          rewrite: {
            statement:
              "Log every send, hold and handoff with the rule and version that decided it, and produce the same results as the deployed Japan POC for J-01–J-04.",
            acceptance:
              "J-01 to J-04 pass, and every decision in the log names its rule and version.",
          },
        },
      ],
      nonFunctional: [
        { id: "NFR-01", title: "Times in Japan time", text: "Every schedule, hold and report uses JST." },
        { id: "NFR-02", title: "Data stays in Japan", text: "Lead data is stored and processed only in the Japan AIAE instance (confirm with Compliance)." },
        { id: "NFR-03", title: "Fast advisor handoff", text: "A ready lead reaches the advisor queue within 5 minutes." },
        { id: "NFR-04", title: "Sample data in the POC", text: "The proof of concept runs on sample leads and never contacts live customers." },
        { id: "NFR-05", title: "Explainable decisions", text: "Every send, hold and handoff can be traced to its rule and version." },
      ],
      measures: [
        { id: "SM-01", title: "Completed consultations", text: "More completed consultations within the same budget, against the KPI baseline from the deployed Japan POC." },
        { id: "SM-02", title: "Zero consent breaches", text: "No email to a lead without OPT_IN 1, and none during quiet hours." },
        { id: "SM-03", title: "Handoff time", text: "Leads at priority 80+ reach an advisor within 5 minutes." },
        { id: "SM-04", title: "Matches the deployed POC", text: "J-01–J-04 produce the same outcomes as the deployed Japan POC." },
      ],
      assumptions: [
        { id: "AS-01", title: "Quiet hours are proposed", text: "Quiet hours of 21:00–08:00 JST stay proposed until Compliance confirms them." },
        { id: "AS-02", title: "Four prospect types first", text: "Data is confirmed for 4 of 8 prospect types. The other four follow discovery." },
        { id: "AS-03", title: "Salesforce is one-way", text: "Salesforce is not connected back in the POC, so advisor outcomes are not read." },
        { id: "AS-04", title: "Page visits after linking", text: "Consultation-page visits count once Adobe Analytics is linked to lead IDs." },
      ],
      questions: [
        {
          id: "RQ-1",
          affects: "REQ-04",
          topic: "Follow-ups",
          text: "Does the survey reminder count toward the 3 follow-ups?",
          why: "REQ-04 allows at most 3 follow-ups, but the journeys deck lists the survey reminder separately.",
          impact: "Until this is recorded, AIAE cannot finalize or test the follow-up limit in REQ-04.",
          cites: ["Journeys deck · Survey reminder"],
          options: [
            {
              value: "separate",
              label: "No, it’s separate",
              effect: { field: "statement", append: "The survey reminder does not count toward the 3 follow-ups." },
            },
            {
              value: "counts",
              label: "Yes, it counts as one",
              effect: { field: "statement", append: "The survey reminder counts as one of the 3 follow-ups." },
            },
          ],
          defaultValue: "separate",
        },
        {
          id: "RQ-2",
          affects: "REQ-06",
          topic: "Handoff",
          text: "A consultation request can arrive without an email address (web-to-call). Should it still go to an advisor?",
          why: "T_CONSULT_REQ allows an empty EMAIL_ADDRESS. REQ-06 hands consultation requests to advisors, but REQ-01 matches people by email.",
          impact: "Until this is recorded, AIAE cannot finalize the handoff check in REQ-06.",
          cites: ["Schema · T_CONSULT_REQ"],
          options: [
            {
              value: "phone",
              label: "Yes, with the phone number",
              effect: { field: "acceptance", append: "A consultation request without an email still reaches the advisor queue, with the phone number." },
            },
            {
              value: "hold",
              label: "No, hold it",
              effect: { field: "acceptance", append: "A consultation request without an email is held until an email is added." },
            },
          ],
          defaultValue: "phone",
        },
      ],
      approvesUnlock: "Data design unlocks: AIAE maps your lead data sources to the new system.",
    },
    monitoringOverview: {
      ...transformed.monitoringOverview,
      trafficNote: "POC: only leads with email opt-in (OPT_IN) are contacted.",
      healthBody: "No breach appears in the latest sample evidence; one advisor handoff suggestion needs review.",
      heroLabel: "leads handed to advisors",
      funnel: [
        { id: "captured", label: "Captured", count: 1240 },
        { id: "optedIn", label: "Opted in", count: 930 },
        { id: "nurture", label: "In lead management", count: 860 },
        { id: "priority", label: "Priority score 80+", count: 112 },
        { id: "handedOff", label: "Handed to advisors", count: 96 },
      ],
      funnelPrev: [1180, 880, 820, 96, 82],
      filters: {
        journeys: [
          { value: "newsletter", label: "Newsletter subscriber", share: 0.58, mult: [1, 1.02, 1, 1.18, 1.22] },
          { value: "consultation", label: "Consultation request", share: 0.42, mult: [1, 0.98, 1, 1.1, 1.12] },
        ],
        sources: [
          { value: "quote", label: "Newsletter / quote registration", share: 0.62, mult: [1, 1.04, 1, 1.06, 1.06] },
          { value: "consult", label: "Consultation request form", share: 0.38, mult: [1, 0.98, 1, 1.02, 1.04] },
        ],
        channels: [
          { value: "email", label: "Email · Adobe Campaign", share: 1, mult: [1, 1, 1, 1, 1] },
        ],
      },
      stuck: [
        { id: "optin", icon: "shield", count: 310, label: "{n} leads have no OPT_IN evidence", reason: "No email is sent until opt-in is recorded." },
        { id: "quiet", icon: "clock", count: 128, label: "{n} sends held by proposed quiet hours", reason: "No sends 21:00–08:00 JST." },
        { id: "handoff", icon: "handoff", count: 41, label: "{n} priority leads wait for advisor acceptance", reason: "REC-01 reviews the handoff queue." },
      ],
      dropText: "Biggest drop: 93 opted-in leads are still in nurture. REC-01 reviews advisor handoff readiness.",
    },
  };
}

const japanData = makeJapanData();
const datasets = { [JP_ID]: japanData, [IN_ID]: india };

let activeSystemId = JP_ID;

/** Keep the data façade aligned with the project in the current URL. */
function syncSystemDataFromPath(pathname =
  typeof window === "undefined" ? "" : window.location.pathname) {
  const match = pathname.match(/^\/systems\/([^/]+)/);
  const candidate = match?.[1];
  activeSystemId =
    candidate && candidate !== "new" && registrySystems.some((s) => s.id === candidate)
      ? candidate
      : JP_ID;
  return activeSystemId;
}

// Modules that derive constants at import time need the right market before
// the first render, especially on a direct load of /systems/sys-001/....
syncSystemDataFromPath();

function currentData() {
  syncSystemDataFromPath();
  return datasets[activeSystemId] ?? japanData;
}

/** Monitoring cards on a portfolio page show each project's own sample funnel. */
export function monitoringOverviewFor(systemId) {
  return datasets[systemId]?.monitoringOverview ?? japanData.monitoringOverview;
}

/** A stable reference that resolves its contents from the active market. */
function live(name) {
  const target = india[name];
  const handler = {
    get(_target, prop) {
      const value = currentData()[name];
      const resolved = Reflect.get(value, prop, value);
      return typeof resolved === "function" && prop !== "constructor"
        ? resolved.bind(value)
        : resolved;
    },
    set(_target, prop, next) {
      return Reflect.set(currentData()[name], prop, next);
    },
  };
  if (typeof target === "function") {
    handler.apply = (_target, thisArg, args) =>
      Reflect.apply(currentData()[name], thisArg, args);
    handler.construct = (_target, args, newTarget) =>
      Reflect.construct(currentData()[name], args, newTarget);
  }

  return new Proxy(target, handler);
}

/* Sample data used by the current screens. */
export const systems = registrySystems;
export const requirementDetails = live("requirementDetails");
export const dataSources = live("dataSources");
export const boardMembers = live("boardMembers");
export const boardLabels = live("boardLabels");
export const workItemTypes = live("workItemTypes");
export const workItemTypeTone = live("workItemTypeTone");
export const boardColumns = live("boardColumns");
export const boardProject = live("boardProject");
export const boardProjectFor = live("boardProjectFor");
export const boardSprints = live("boardSprints");
export const boardCapacity = live("boardCapacity");
export const boardBacklog = live("boardBacklog");
export const aiTasksFor = live("aiTasksFor");
export const enablerNeeded = live("enablerNeeded");
export const enablerRecords = live("enablerRecords");
/* Plain shared copy and constants. */
