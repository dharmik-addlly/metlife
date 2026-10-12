/* AIAE Lead Nurturing — data/build.js. Owner: package B5.
 * Build stage: sandbox facts, provisioning, safety rules (guardrails), build steps, the changed files with diff hunks,
 * change cards and the review checklist (JP hero 'jp-newsletter' + India 'in-common'), plus stage init, jobs
 * (sandbox.provision, build.run, build.revise) and checkpoint hooks. Diff lines start with ' ', '+' or '-'. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  AIAE.platformGuardrails = [
    {
      "id": "G01",
      "name": "Input check",
      "check": "File type, size, readable content and required information.",
      "where": "API and Intake"
    },
    {
      "id": "G02",
      "name": "Unsafe instruction check",
      "check": "Treats document and tool content as information, not instructions. Flags attempts to override instructions.",
      "where": "Intake, saved context, tool replies"
    },
    {
      "id": "G03",
      "name": "Sensitive data protection",
      "check": "Removes or blocks secrets and restricted data. Sends data only to approved destinations.",
      "where": "MetIQ, files, logs, AI traces"
    },
    {
      "id": "G04",
      "name": "Region and project separation",
      "check": "Keeps data in its region and project. Removes access when permission ends.",
      "where": "Database, files, context, memory"
    },
    {
      "id": "G05",
      "name": "Source check",
      "check": "Links facts and rules to sources. Marks unsupported details as questions or assumptions.",
      "where": "Intake, Discovery, Data Mapping, Planning"
    },
    {
      "id": "G06",
      "name": "Agent access check",
      "check": "Each agent gets only the tools and data its task needs. Supporting agents cannot add permissions.",
      "where": "API, orchestrator, Tool Broker"
    },
    {
      "id": "G07",
      "name": "Tool action check",
      "check": "Checks the action, its settings and destination, again on every retry.",
      "where": "Tool Broker"
    },
    {
      "id": "G08",
      "name": "Human approval check",
      "check": "Waits for the required human approval of the current version.",
      "where": "All approval points"
    },
    {
      "id": "G09",
      "name": "Scope and version check",
      "check": "Checks plan and settings versions. Scope changes pause affected work, and older work cannot replace newer results.",
      "where": "Orchestrator, before coding and merge"
    },
    {
      "id": "G10",
      "name": "Design check",
      "check": "Checks designs and technology choices against agreed standards.",
      "where": "Architecture, Schema, Architecture Review"
    },
    {
      "id": "G11",
      "name": "Output check",
      "check": "Required fields, results and files are present before a handoff.",
      "where": "Orchestrator, between agents"
    },
    {
      "id": "G12",
      "name": "Code and package check",
      "check": "Code, security, package and image checks pass. AI reviews cannot waive them or weaken tests.",
      "where": "Code Review, before sandbox and merge"
    },
    {
      "id": "G13",
      "name": "Protected main branch",
      "check": "Changes stay on a feature branch. Merging needs passing checks and human approval.",
      "where": "Git and branch rules"
    },
    {
      "id": "G14",
      "name": "Sandbox separation",
      "check": "Previews, builds, tests and UAT are isolated from AIAE Lead Nurturing and from each other.",
      "where": "Previews, build workers, sandboxes"
    },
    {
      "id": "G15",
      "name": "Infrastructure access check",
      "check": "Terraform templates and checks are allowed. Reading cloud details for a plan needs separate permission. Agents cannot apply or destroy infrastructure.",
      "where": "DevOps tools, cloud permissions"
    },
    {
      "id": "G16",
      "name": "Time and cost limits",
      "check": "Limits runtime, retries, model use and resources. Repeated failures go to a person.",
      "where": "Orchestrator, MetIQ, workers"
    },
    {
      "id": "G17",
      "name": "Test evidence check",
      "check": "Links results to the tested code and image. Evidence is saved before cleanup. Missing results or failed cleanup block UAT.",
      "where": "Testing, cleanup, UAT, PR checks"
    },
    {
      "id": "G18",
      "name": "Action history",
      "check": "Records who did what, decisions, approvals, versions and results. Agents cannot alter it. If recording fails, the affected action stops.",
      "where": "Throughout the workflow"
    },
    {
      "id": "G19",
      "name": "Improvement approval check",
      "check": "Monitoring findings stay suggestions until they are planned and approved.",
      "where": "Monitoring, backlog, Planning"
    }
  ];

  function f(path, status, flow, lang, oldStart, newStart, lines, extra) {
    var hunks = Array.isArray(lines[0]) ? lines : [lines];
    var o = { path: path, status: status, flow: flow, lang: lang, hunks: [] };
    var os = oldStart, ns = newStart;
    hunks.forEach(function (ls, i) {
      if (i > 0) { os += 40; ns += 46; }
      o.hunks.push({ oldStart: status === 'A' ? 0 : os, newStart: ns, lines: ls });
    });
    return Object.assign(o, extra || {});
  }

  /* ---------------------------------------------------------------- Japan files (HERO_SPEC §6) */
  var JP_FILES = [
    f('src/capture/signup_ingest.py', 'A', 'capture', 'python', 0, 1, [
      '+"""Sign-up ingest: newsletter, quote, consultation and seminar sign-ups (REQ-01)."""',
      '+from dataclasses import dataclass',
      '+from src.capture.identity_match import match_or_create',
      '+',
      '+SOURCES = ("T_YEC_QUOTE_MST", "T_CONSULT_REQ", "T_SEMINAR_CONSULT_REQ")',
      '+',
      '+@dataclass',
      '+class SignUp:',
      '+    source: str',
      '+    source_id: str',
      '+    email: str | None',
      '+    phone: str | None',
      '+',
      '+def ingest(row: dict, source: str) -> str:',
      '+    signup = SignUp(source, row["id"], row.get("email"), row.get("phone"))',
      '+    if not signup.email:',
      '+        # SC-02: web-to-call requests may have no email; keep them for advisor follow-up',
      '+        return match_or_create(signup, email_allowed=False)',
      '+    return match_or_create(signup)'
    ]),
    f('src/capture/identity_match.py', 'A', 'capture', 'python', 0, 1, [
      '+"""Match the same person across the three lead tables by email (REQ-01)."""',
      '+GENDER_CODES = {"M": "male", "F": "female", "0": "male", "1": "female"}',
      '+',
      '+def normalise_gender(value) -> str | None:',
      '+    # SC-03: GENDER is M/F in T_CONSULT_REQ and POWN_SEX is 0/1 in T_YEC_QUOTE_MST',
      '+    return GENDER_CODES.get(str(value).strip().upper()) if value is not None else None',
      '+',
      '+def match_or_create(signup, email_allowed=True):',
      '+    key = signup.email.lower().strip() if signup.email else None',
      '+    lead = leads.find_by_email(key) if key else None',
      '+    if lead is None:',
      '+        lead = leads.create(email=key, email_allowed=email_allowed)',
      '+    lead.add_source(signup.source, signup.source_id)',
      '+    return lead.id'
    ]),
    f('src/consent/opt_in_gate.py', 'A', 'consent', 'python', 0, 1, [
      '+"""Opt-in gate: every send path calls can_email() first (REQ-02)."""',
      '+from src.audit.decision_log import record',
      '+',
      '+RULE = "REQ-02 opt-in gate"',
      '+',
      '+def can_email(lead) -> bool:',
      '+    opted_in = lead.opt_in == 1 and not lead.opt_in_withdrawn',
      '+    if not opted_in:',
      '+        # SC-05, SC-06: missing, 0 or withdrawn opt-in blocks all email',
      '+        record(lead.id, "hold", rule=RULE, reason="no valid opt-in")',
      '+    return opted_in',
      '+',
      '+def on_withdrawn(lead):',
      '+    lead.opt_in_withdrawn = True',
      '+    lead.cancel_pending_emails()',
      '+    record(lead.id, "cancel", rule=RULE, reason="opt-in withdrawn")'
    ]),
    f('src/routing/journey_router.py', 'A', 'routing', 'python', 0, 1, [
      '+"""Route each lead into exactly one journey (REQ-03)."""',
      '+JOURNEYS = ("newsletter", "brochure", "olb", "seminar")',
      '+',
      '+def age_band(dob) -> str:',
      '+    years = (today() - dob).days // 365',
      '+    return f"{years // 10 * 10}s"',
      '+',
      '+def route(lead) -> str:',
      '+    if lead.has_source("T_SEMINAR_CONSULT_REQ"):',
      '+        return "seminar"                       # SC-09',
      '+    if lead.answers.get("ANS3") == "considering_now":',
      '+        return "olb"',
      '+    if lead.answers.get("ANS4") or lead.answers.get("ANS5"):',
      '+        return "brochure"                      # SC-07 life event / asset formation',
      '+    return "newsletter"                        # SC-08 default when answers are missing'
    ]),
    f('src/nurture/cadence_scheduler.py', 'M', 'nurture', 'python', 18, 18, [[
      ' from src.consent.opt_in_gate import can_email',
      '+from src.nurture.quiet_hours import next_allowed_time',
      ' ',
      '-MAX_FOLLOW_UPS = 5',
      '+MAX_FOLLOW_UPS = 3          # REQ-04 approved policy',
      '+DORMANT_DAYS = 180          # REQ-07 reference rule',
      ' ',
      ' def schedule(lead, email, due_at):',
      '-    queue.add(lead, email, due_at)',
      '+    if not can_email(lead):',
      '+        return None',
      '+    if email.kind == "follow_up" and lead.follow_ups_sent >= MAX_FOLLOW_UPS:',
      '+        record(lead.id, "hold", rule="REQ-04 follow-up cap")   # SC-11',
      '+        return None',
      '+    if email.kind == "survey_reminder" and lead.survey_complete:',
      '+        return None                                            # SC-12',
      '+    return queue.add(lead, email, next_allowed_time(due_at))'
    ], [
      ' def revival_due(lead) -> bool:',
      '-    return False',
      '+    inactive = (now() - lead.last_activity_at).days >= DORMANT_DAYS',
      '+    return inactive and not lead.revival_sent_this_month       # SC-19'
    ]]),
    f('src/nurture/quiet_hours.py', 'A', 'nurture', 'python', 0, 1, [
      '+"""Quiet hours 21:00-08:00 JST (proposed, confirm with Compliance) (REQ-04)."""',
      '+from datetime import datetime, time, timedelta',
      '+from zoneinfo import ZoneInfo',
      '+',
      '+JST = ZoneInfo("Asia/Tokyo")',
      '+QUIET_START = time(21, 0)',
      '+QUIET_END = time(8, 0)',
      '+',
      '+def next_allowed_time(due: datetime) -> datetime:',
      '+    local = due.astimezone(JST)',
      '+    if local.time() >= QUIET_START:',
      '+        local = (local + timedelta(days=1)).replace(hour=8, minute=0)   # SC-10: 22:30 -> 08:00',
      '+    elif local.time() < QUIET_END:',
      '+        local = local.replace(hour=8, minute=0)',
      '+    return local'
    ]),
    f('src/priority/priority_rules.py', 'A', 'priority', 'python', 0, 1, [
      '+"""Priority score (rule-based). Every change lists its events (REQ-05)."""',
      '+POINTS = {"email_open": 2, "email_click": 15, "consultation_page_visit": 25}',
      '+HANDOFF_THRESHOLD = 80',
      '+',
      '+def apply_events(lead, events) -> dict:',
      '+    before = lead.priority',
      '+    used = [e for e in events if e.kind in POINTS]',
      '+    lead.priority = min(100, before + sum(POINTS[e.kind] for e in used))',
      '+    explanation = {"from": before, "to": lead.priority,',
      '+                   "events": [e.kind for e in used], "rule_version": "v1"}',
      '+    lead.score_history.append(explanation)                 # SC-13, SC-15',
      '+    return explanation'
    ]),
    f('src/handoff/salesforce_handoff.py', 'A', 'handoff', 'python', 0, 1, [
      '+"""Hand off ready leads to the Salesforce advisor queue (REQ-06)."""',
      '+from src.priority.priority_rules import HANDOFF_THRESHOLD',
      '+',
      '+SUMMARY_FIELDS = ("QUOTE_NO", "name", "email", "phone", "survey_answers",',
      '+                  "last_email_clicked", "consultation_notes", "face_to_face")',
      '+',
      '+def ready(lead) -> bool:',
      '+    return lead.priority >= HANDOFF_THRESHOLD or lead.requested_consultation   # SC-18',
      '+',
      '+def hand_off(lead, queue):',
      '+    summary = {k: lead.summary_value(k) for k in SUMMARY_FIELDS}             # SC-17',
      '+    queue.submit(summary, sla_minutes=5)   # sandbox: Salesforce is read-only',
      '+    record(lead.id, "handoff", rule="REQ-06 handoff at 80")'
    ]),
    f('src/audit/decision_log.py', 'A', 'audit', 'python', 0, 1, [
      '+"""Decision log: every send, hold and handoff with its rule and version (REQ-08)."""',
      '+import json',
      '+',
      '+def record(lead_id, action, rule, reason=None, version="Version 1"):',
      '+    entry = {"lead": lead_id, "action": action, "rule": rule,',
      '+             "reason": reason, "version": version, "at": now_jst()}',
      '+    # No personal data in logs: lead ID only, never email or phone',
      '+    log_store.append(json.dumps(entry, ensure_ascii=False))'
    ]),
    f('web/advisor/LeadQueue.tsx', 'M', 'handoff', 'tsx', 8, 8, [
      ' export function LeadQueue({ leads }: { leads: Lead[] }) {',
      '-  const rows = leads;',
      '+  // Prototype v2: advisor queue sorted by priority score',
      '+  const rows = [...leads].sort((a, b) => b.priority - a.priority);',
      '   return (',
      '     <table className="queue">',
      '       {rows.map((lead) => (',
      '         <LeadRow key={lead.id} lead={lead}',
      '+          badge={lead.priority >= 80 ? "Ready for advisor" : undefined}',
      '         />',
      '       ))}'
    ]),
    f('web/advisor/LeadProfile.tsx', 'M', 'priority', 'tsx', 21, 21, [
      '   <section aria-label="Priority score">',
      '-    <Score value={lead.priority} />',
      '+    <Score value={lead.priority} label="Priority score (rule-based)" />',
      '+    <ul className="score-history">',
      '+      {lead.scoreHistory.map((s) => (',
      '+        <li key={s.at}>{s.from} → {s.to}: {s.events.join(", ")}</li>',
      '+      ))}',
      '+    </ul>',
      '   </section>'
    ]),
    f('tests/test_journeys_j01_j04.py', 'A', 'audit', 'python', 0, 1, [
      '+"""J-01 to J-04: outputs match the deployed Japan POC (REQ-08)."""',
      '+import pytest',
      '+from tests.fixtures import sample_leads, poc_expected',
      '+',
      '+@pytest.mark.parametrize("case", ["J-01", "J-02", "J-03", "J-04"])',
      '+def test_journey_matches_poc(case):',
      '+    leads = sample_leads(case)',
      '+    decisions = run_journey(leads)',
      '+    assert decisions == poc_expected(case)',
      '+    assert all(d["rule"] and d["version"] for d in decisions)',
      '+',
      '+def test_opt_in_zero_gets_no_email():                  # SC-05',
      '+    lead = sample_leads("opt_in_0")[0]',
      '+    assert schedule(lead, welcome_email(), now()) is None'
    ])
  ];

  var JP_CHANGES = [
    { id: 'chg-capture', flow: 'capture', title: 'Sign-ups from the three Oracle tables are stored once per person', body: 'New ingest reads newsletter, quote, consultation and seminar sign-ups and matches them by email. Consultation requests without an email are kept for advisor follow-up. Gender codes M/F and 0/1 are normalised.', reqs: ['REQ-01'], files: ['src/capture/signup_ingest.py', 'src/capture/identity_match.py'], risk: 'low' },
    { id: 'chg-consent', flow: 'consent', title: 'No email without a valid opt-in', body: 'Every send path now calls the opt-in gate first. OPT_IN 0, missing or withdrawn blocks the email and the decision is logged. Withdrawing cancels pending emails.', reqs: ['REQ-02'], files: ['src/consent/opt_in_gate.py'], risk: 'medium' },
    { id: 'chg-routing', flow: 'routing', title: 'Each lead goes to exactly one journey', body: 'Survey answers and age band choose between the newsletter, brochure, OLB and seminar journeys. Missing answers go to the newsletter journey.', reqs: ['REQ-03'], files: ['src/routing/journey_router.py'], risk: 'low' },
    { id: 'chg-nurture', flow: 'nurture', title: 'Quiet hours, a follow-up cap of 3 and monthly revival', body: 'Email due 21:00–08:00 JST waits until 08:00 JST. The follow-up limit changed from 5 to 3 to match the approved policy. Leads inactive for 180 days get at most one email a month.', reqs: ['REQ-04', 'REQ-07'], files: ['src/nurture/cadence_scheduler.py', 'src/nurture/quiet_hours.py'], risk: 'medium' },
    { id: 'chg-priority', flow: 'priority', title: 'Priority score with an explanation for every change', body: 'Opens, clicks and consultation-page visits add points. The lead profile shows each change and the events behind it.', reqs: ['REQ-05'], files: ['src/priority/priority_rules.py', 'web/advisor/LeadProfile.tsx'], risk: 'low' },
    { id: 'chg-handoff', flow: 'handoff', title: 'Ready leads reach the advisor queue with an 8-field summary', body: 'Leads at 80+ or with a consultation request are handed off within 5 minutes. The advisor queue is sorted by priority score, as in prototype v2.', reqs: ['REQ-06'], files: ['src/handoff/salesforce_handoff.py', 'web/advisor/LeadQueue.tsx'], risk: 'low' },
    { id: 'chg-audit', flow: 'audit', title: 'Every decision is logged and J-01 to J-04 are tested', body: 'The decision log keeps lead ID, rule and version only (no personal data). New tests compare J-01 to J-04 with the deployed Japan POC.', reqs: ['REQ-08'], files: ['src/audit/decision_log.py', 'tests/test_journeys_j01_j04.py'], risk: 'low' }
  ];

  AIAE.defineContent('jp-newsletter', 'build', {
    sandbox: {
      name: 'Test sandbox · Japan', leads: 500, region: 'Japan AIAE instance',
      facts: [
        { icon: 'users', title: '500 sample Japanese leads only', body: 'No real customer data. Names like 佐藤 結衣 are made up.' },
        { icon: 'mail', title: 'Emails are simulated', body: 'Adobe Campaign sends are recorded, never delivered.' },
        { icon: 'database', title: 'Salesforce is read-only', body: 'Handoffs are checked, nothing is written to the advisor queue.' },
        { icon: 'lock', title: 'Only the system team can open it', body: 'Aiko Tanaka, Yuki Mori, Kenji Sato and Daichi Suzuki.' }
      ],
      access: ['u-aiko', 'p-yuki', 'p-kenji', 'p-daichi'],
      config: {
        'sandbox.yaml': ['# Isolated test workload · Japan (sample data only)', 'name: jp-newsletter-sandbox', 'capacity: approved-existing', 'market: JP', 'timezone: Asia/Tokyo', 'data:', '  source: sample_leads_jp_v1', '  leads: 500', 'channels:', '  email: simulated        # Adobe Campaign, no delivery', '  line: future', '  sms: future', 'salesforce:', '  mode: read-only', 'access:', '  group: aiae-jp-newsletter-team', 'cleanup: removed after evidence is saved'],
        'compose.yaml': ['services:', '  nurture-worker:', '    build: .', '    env_file: sandbox.env', '    depends_on: [lead-db]', '  advisor-web:', '    build: ./web', '    ports: ["8080"]', '  lead-db:', '    image: postgres:16', '    volumes: [sample-data:/var/lib/postgresql/data]', 'volumes:', '  sample-data: {}'],
        'sandbox.env': ['APP_ENV=sandbox', 'MARKET=JP', 'TZ=Asia/Tokyo', 'EMAIL_DELIVERY=simulated', 'SALESFORCE_MODE=read-only', 'QUIET_HOURS=21:00-08:00', 'MAX_FOLLOW_UPS=3', 'HANDOFF_THRESHOLD=80', 'OPT_IN_GATE=on']
      }
    },
    provisioning: [
      { id: 'env', label: 'Start isolated test workload', detail: 'Approved existing capacity in the Japan AIAE instance', ms: 1100 },
      { id: 'data', label: 'Load 500 sample leads', detail: 'Shaped like T_YEC_QUOTE_MST, T_CONSULT_REQ and T_SEMINAR_CONSULT_REQ', ms: 1500 },
      { id: 'repo', label: 'Connect branch aiae/jp-newsletter', detail: 'Azure Repos · working branch for this system', ms: 900 },
      { id: 'rules', label: 'Apply safety rules', detail: 'Opt-in gate, follow-up cap, quiet hours, handoff threshold', ms: 1000 },
      { id: 'health', label: 'Health check', detail: 'All services respond; emails simulated; Salesforce read-only', ms: 1200 }
    ],
    repo: { label: 'digital-sales/aiae-jp-newsletter', branch: 'aiae/jp-newsletter' },
    guardrails: {
      tz: 'JST', quietFrom: '21:00', quietTo: '08:00', maxFollowUps: 3, handoff: 80,
      optInLabel: 'Opt-in check before every email', optInBody: 'Email is sent only when OPT_IN is 1. Missing or withdrawn opt-in blocks the email.', optInReq: 'REQ-02', optInScenarios: ['SC-05', 'SC-06'],
      followReq: 'REQ-04', followScenarios: ['SC-11'], quietReq: 'REQ-04', quietScenarios: ['SC-10', 'SC-12'], handoffReq: 'REQ-06', handoffScenarios: ['SC-16', 'SC-18'],
      source: { doc: 'doc-jp-consent', label: 'JP_Consent_Contact_Rules.pdf' },
      channels: [{ label: 'Email', note: 'Simulated (Adobe Campaign)', tier: 'active' }, { label: 'LINE', tier: 'future' }, { label: 'SMS', tier: 'future' }],
      quietNote: 'Proposed. Confirm with Compliance (Emi Nakamura).'
    },
    buildSteps: [
      { id: 'ingest', flow: 'capture', label: 'Sign-up ingest', detail: 'Reading the three Oracle lead tables', ms: 1300 },
      { id: 'identity', flow: 'capture', label: 'Identity match', detail: 'One person per email; gender codes normalised', ms: 1100 },
      { id: 'optin', flow: 'consent', label: 'Opt-in gate', detail: 'Every send path checks OPT_IN', ms: 1200 },
      { id: 'router', flow: 'routing', label: 'Journey router', detail: 'Four journeys from survey answers and age band', ms: 1100 },
      { id: 'cadence', flow: 'nurture', label: 'Cadence scheduler and quiet hours', detail: '21:00–08:00 JST held; 3 follow-ups max', ms: 1500 },
      { id: 'priority', flow: 'priority', label: 'Priority rules', detail: 'Rule-based score with explanations', ms: 1100 },
      { id: 'handoff', flow: 'handoff', label: 'Salesforce handoff', detail: '8-field summary within 5 minutes', ms: 1200 },
      { id: 'log', flow: 'audit', label: 'Decision log', detail: 'Rule and version for every decision', ms: 900 },
      { id: 'screens', flow: 'handoff', label: 'Advisor screens', detail: 'Lead queue and lead profile from prototype v2', ms: 1300 },
      { id: 'tests', flow: 'audit', label: 'Tests', detail: 'J-01 to J-04 and unit checks', ms: 1200 }
    ],
    sandboxBuildSteps: [
      { id: 'create', flow: 'build', label: 'Create sandbox', detail: 'Create isolated test sandbox (no production access)', ms: 1200 },
      { id: 'schema', flow: 'build', label: 'Apply database schema', detail: 'Apply DDL/migrations to isolated schema', ms: 1400 }
    ],
    sampleDataSteps: [
      { id: 'seed', flow: 'build', label: 'Seed sample data', detail: 'Generate and load only made-up records', ms: 1500 },
      { id: 'validate', flow: 'build', label: 'Validate records', detail: 'Referential integrity, constraints, counts', ms: 1000 },
      { id: 'coverage', flow: 'build', label: 'Confirm test coverage', detail: 'Smoke checks and required scenario coverage', ms: 900 },
      { id: 'ready', flow: 'build', label: 'Ready', detail: 'Sandbox ready with sample data', ms: 600 }
    ],
    files: JP_FILES,
    changes: JP_CHANGES,
    checklist: [
      { id: 'chk-optin', text: 'Every send path checks opt-in', detail: 'opt_in_gate.can_email() is called before each queue.add()' },
      { id: 'chk-cap', text: 'Follow-up cap is 3', detail: 'Matches the approved policy in REQ-04' },
      { id: 'chk-pii', text: 'No personal data in logs', detail: 'The decision log stores lead ID, rule and version only' },
      { id: 'chk-tests', text: 'A test for each requirement', detail: '8 of 8 requirements have a test' }
    ],
    durationMin: 4
  });

  /* ---------------------------------------------------------------- India library */
  var IN_FILES = [
    f('src/capture/lead_capture.py', 'A', 'capture', 'python', 0, 1, [
      '+"""Capture web and campaign leads; match by phone_e164 or email (REQ-01)."""',
      '+def capture(form: dict) -> str:',
      '+    phone = to_e164(form.get("phone"), default_region="IN")',
      '+    lead = leads.find(phone_e164=phone) or leads.find(email=form.get("email"))',
      '+    if lead is None:',
      '+        lead = leads.create(full_name=form["full_name"], phone_e164=phone, email=form.get("email"))',
      '+    lead.add_source(form["source"])',
      '+    return lead.id'
    ]),
    f('src/consent/consent_check.py', 'A', 'consent', 'python', 0, 1, [
      '+"""Consent per channel, opt-out and do-not-contact (REQ-02)."""',
      '+def can_contact(lead, channel: str) -> bool:',
      '+    if dnd_registry.is_listed(lead.phone_e164):',
      '+        record(lead.id, "hold", rule="REQ-02 do-not-contact")',
      '+        return False',
      '+    allowed = lead.consent.get(channel) is True and not lead.opted_out',
      '+    if not allowed:',
      '+        record(lead.id, "hold", rule="REQ-02 consent", channel=channel)',
      '+    return allowed'
    ]),
    f('src/segment/journey_segment.py', 'A', 'segment', 'python', 0, 1, [
      '+"""Journey segments (REQ-03)."""',
      '+def segment(lead) -> str:',
      '+    if lead.days_inactive >= 180:',
      '+        return "dormant_revival"',
      '+    if lead.age >= 55:',
      '+        return "senior"',
      '+    if lead.survey_life_event:',
      '+        return "life_event"',
      '+    return "young_professional"'
    ]),
    f('src/nurture/contact_window.py', 'A', 'nurture', 'python', 0, 1, [
      '+"""Contact window 09:00-21:00 IST (proposed) and 3 follow-ups max (REQ-04)."""',
      '+from zoneinfo import ZoneInfo',
      '+IST = ZoneInfo("Asia/Kolkata")',
      '+MAX_FOLLOW_UPS = 3',
      '+',
      '+def next_allowed_time(due):',
      '+    local = due.astimezone(IST)',
      '+    if local.hour >= 21:',
      '+        return (local + timedelta(days=1)).replace(hour=9, minute=0)',
      '+    if local.hour < 9:',
      '+        return local.replace(hour=9, minute=0)',
      '+    return local'
    ]),
    f('src/nurture/templates.py', 'M', 'nurture', 'python', 12, 12, [
      ' def pick_template(lead, step, channel):',
      '-    return TEMPLATES["en"][step]',
      '+    lang = lead.preferred_language if lead.preferred_language in ("en", "hi") else "en"',
      '+    if channel == "whatsapp":',
      '+        return APPROVED_WHATSAPP[lang][step]   # template messages only',
      '+    return TEMPLATES[lang][step]'
    ]),
    f('src/handoff/sales_handoff.py', 'A', 'handoff', 'python', 0, 1, [
      '+"""Priority handoff to sales at 80 (rule-based) (REQ-05)."""',
      '+THRESHOLD = 80',
      '+',
      '+def hand_off(lead, destination):',
      '+    if lead.priority < THRESHOLD:',
      '+        return None',
      '+    record = {"lead_id": lead.id, "full_name": lead.full_name, "phone_e164": lead.phone_e164,',
      '+              "consent": lead.consent, "journey": lead.journey}',
      '+    return destination.submit(record)   # sandbox: read-only'
    ]),
    f('web/sales/LeadQueue.tsx', 'M', 'handoff', 'tsx', 6, 6, [
      ' export function LeadQueue({ leads }: { leads: Lead[] }) {',
      '-  const rows = leads;',
      '+  const rows = [...leads].sort((a, b) => b.priority - a.priority);',
      '   return <Table rows={rows} columns={COLUMNS} />;'
    ]),
    f('tests/test_consent_and_window.py', 'A', 'consent', 'python', 0, 1, [
      '+def test_dnd_number_gets_no_message():',
      '+    lead = sample_lead(dnd=True)',
      '+    assert can_contact(lead, "sms") is False',
      '+',
      '+def test_message_at_2200_waits_until_0900():',
      '+    assert next_allowed_time(ist(22, 0)).hour == 9'
    ])
  ];
  AIAE.defineContent('in-common', 'build', {
    sandbox: {
      name: 'Test sandbox · India', leads: 400, region: 'India AIAE instance (PNB MetLife)',
      facts: [
        { icon: 'users', title: '400 sample Indian leads only', body: 'No real customer data.' },
        { icon: 'mail', title: 'Email, SMS and WhatsApp are simulated', body: 'Messages are recorded, never delivered.' },
        { icon: 'database', title: 'Sales destination is read-only', body: 'Handoffs are checked, nothing is written.' },
        { icon: 'lock', title: 'Only the system team can open it', body: 'Priya Sharma, Neha Iyer, Arjun Mehta and Rohan Gupta.' }
      ],
      access: ['p-priya', 'p-neha', 'p-arjun', 'p-rohan'],
      config: {
        'sandbox.yaml': ['# Isolated test workload · India (sample data only)', 'capacity: approved-existing', 'market: IN', 'timezone: Asia/Kolkata', 'data:', '  source: sample_leads_in_v1', '  leads: 400', 'channels:', '  email: simulated', '  sms: simulated', '  whatsapp: simulated   # template messages only', 'sales_destination:', '  mode: read-only', 'cleanup: removed after evidence is saved'],
        'compose.yaml': ['services:', '  nurture-worker:', '    build: .', '    env_file: sandbox.env', '  sales-web:', '    build: ./web', '  lead-db:', '    image: postgres:16'],
        'sandbox.env': ['APP_ENV=sandbox', 'MARKET=IN', 'TZ=Asia/Kolkata', 'MESSAGE_DELIVERY=simulated', 'CONTACT_WINDOW=09:00-21:00', 'MAX_FOLLOW_UPS=3', 'HANDOFF_THRESHOLD=80', 'DND_CHECK=on']
      }
    },
    provisioning: [
      { id: 'env', label: 'Start isolated test workload', detail: 'Approved existing capacity in the India AIAE instance', ms: 1100 },
      { id: 'data', label: 'Load 400 sample leads', detail: 'Shaped like the web and campaign lead forms', ms: 1500 },
      { id: 'repo', label: 'Connect the AIAE branch', detail: 'Azure Repos', ms: 900 },
      { id: 'rules', label: 'Apply safety rules', detail: 'Consent and do-not-contact, follow-up cap, contact window, handoff threshold', ms: 1000 },
      { id: 'health', label: 'Health check', detail: 'All services respond; messages simulated', ms: 1200 }
    ],
    guardrails: {
      tz: 'IST', quietFrom: '21:00', quietTo: '09:00', maxFollowUps: 3, handoff: 80,
      optInLabel: 'Consent and do-not-contact check before every message', optInBody: 'A message is sent only with consent for that channel, no opt-out and no do-not-contact listing.', optInReq: 'REQ-02', optInScenarios: ['SC-05', 'SC-06'],
      followReq: 'REQ-04', followScenarios: ['SC-11'], quietReq: 'REQ-04', quietScenarios: ['SC-10', 'SC-12'], handoffReq: 'REQ-05', handoffScenarios: ['SC-13', 'SC-14'],
      source: null,
      channels: [{ label: 'Email', note: 'Simulated', tier: 'active' }, { label: 'SMS', note: 'Simulated', tier: 'active' }, { label: 'WhatsApp', note: 'Simulated · template messages only', tier: 'active' }],
      quietNote: 'Contact window 09:00–21:00 IST (proposed). Confirm with Compliance (Sanjay Kulkarni).'
    },
    buildSteps: [
      { id: 'capture', flow: 'capture', label: 'Lead capture', detail: 'Web and campaign forms', ms: 1200 },
      { id: 'dedupe', flow: 'capture', label: 'Duplicate check', detail: 'phone_e164 or email', ms: 1000 },
      { id: 'consent', flow: 'consent', label: 'Consent and do-not-contact', detail: 'Per channel, before every message', ms: 1300 },
      { id: 'segment', flow: 'segment', label: 'Journey segments', detail: 'Four journeys', ms: 1000 },
      { id: 'window', flow: 'nurture', label: 'Contact window and follow-up cap', detail: '09:00–21:00 IST; 3 follow-ups max', ms: 1300 },
      { id: 'language', flow: 'nurture', label: 'Preferred language', detail: 'English or Hindi templates', ms: 1000 },
      { id: 'handoff', flow: 'handoff', label: 'Sales handoff', detail: 'Priority 80, complete record', ms: 1100 },
      { id: 'tests', flow: 'consent', label: 'Tests', detail: 'Consent, window and handoff checks', ms: 1100 }
    ],
    sandboxBuildSteps: [
      { id: 'create', flow: 'build', label: 'Create sandbox', detail: 'Create isolated test sandbox (no production access)', ms: 1200 },
      { id: 'schema', flow: 'build', label: 'Apply database schema', detail: 'Apply DDL/migrations to isolated schema', ms: 1400 }
    ],
    sampleDataSteps: [
      { id: 'seed', flow: 'build', label: 'Seed sample data', detail: 'Generate and load only made-up records', ms: 1500 },
      { id: 'validate', flow: 'build', label: 'Validate records', detail: 'Referential integrity, constraints, counts', ms: 1000 },
      { id: 'coverage', flow: 'build', label: 'Confirm test coverage', detail: 'Smoke checks and required scenario coverage', ms: 900 },
      { id: 'ready', flow: 'build', label: 'Ready', detail: 'Sandbox ready with sample data', ms: 600 }
    ],
    files: IN_FILES,
    changes: [
      { id: 'chg-capture', flow: 'capture', title: 'Each lead is stored once', body: 'Web and campaign leads are matched by phone_e164 or email.', reqs: ['REQ-01'], files: ['src/capture/lead_capture.py'], risk: 'low' },
      { id: 'chg-consent', flow: 'consent', title: 'No message without consent for that channel', body: 'Consent, opt-out and the do-not-contact list are checked before every message, and each block is logged.', reqs: ['REQ-02'], files: ['src/consent/consent_check.py', 'tests/test_consent_and_window.py'], risk: 'medium' },
      { id: 'chg-segment', flow: 'segment', title: 'Leads are placed in one journey', body: 'Young professional, life event, senior or dormant revival.', reqs: ['REQ-03'], files: ['src/segment/journey_segment.py'], risk: 'low' },
      { id: 'chg-nurture', flow: 'nurture', title: 'Messages only 09:00–21:00 IST, in the preferred language', body: 'Messages outside the window wait until 09:00 IST, follow-ups stop at 3, and Hindi-preferring leads get Hindi templates. WhatsApp uses template messages only.', reqs: ['REQ-04', 'REQ-06'], files: ['src/nurture/contact_window.py', 'src/nurture/templates.py'], risk: 'medium' },
      { id: 'chg-handoff', flow: 'handoff', title: 'Ready leads go to sales at priority 80', body: 'A complete handoff record, including consent per channel. The sales queue is sorted by priority score.', reqs: ['REQ-05'], files: ['src/handoff/sales_handoff.py', 'web/sales/LeadQueue.tsx'], risk: 'low' }
    ],
    checklist: [
      { id: 'chk-optin', text: 'Every message checks consent and do-not-contact', detail: 'can_contact() is called before each send' },
      { id: 'chk-cap', text: 'Follow-up cap is 3', detail: 'Matches REQ-04' },
      { id: 'chk-pii', text: 'No personal data in logs', detail: 'Lead ID, rule and version only' },
      { id: 'chk-tests', text: 'A test for each requirement', detail: 'Consent, window and handoff are tested' }
    ],
    durationMin: 4
  });

  /* ================================================================ state */
  function rulesFrom(c) {
    var g = c.guardrails || {};
    return { optIn: true, maxFollowUps: g.maxFollowUps || 3, quietFrom: g.quietFrom || '21:00', quietTo: g.quietTo || '08:00', handoff: g.handoff || 80 };
  }
  AIAE.defineStageInit('build', function (sys, content) {
    var r = rulesFrom(content);
    return {
      sandbox: { status: 'none', readyAt: null },
      sandboxBuild: { status: 'not-started', startedAt: null, finishedAt: null, error: null, ready: false },
      sampleData:    { status: 'not-started', startedAt: null, finishedAt: null, error: null, ready: false },
      rules: r, saved: JSON.parse(JSON.stringify(r)), override: null, changelog: [], demoFailure: null,
      runs: [], files: [], viewed: {}, comments: {}, checklist: {}, revisions: 0
    };
  });

  function L() { return AIAE.lifecycle; }
  function sandboxReady(sys, t) {
    sys.build.sandbox = { status: 'ready', readyAt: t, cleanup: 'after-evidence' };
    L().setMilestone(sys, 'build', 'sandboxReady', 1);
  }
  function finishBuild(sys, content, t) {
    var files = (content.files || []).map(function (x) { return x.path; });
    var startedAt = t - (content.durationMin || 4) * 60e3;
    sys.build.runs = [{ id: '#1', version: sys.revision.working, startedAt: startedAt, finishedAt: t, filesChanged: files.length, branch: sys.repo && sys.repo.workBranch, status: 'done' }];
    sys.build.files = files;
    L().setMilestone(sys, 'build', 'built', 1);
    L().setMilestone(sys, 'build', 'sandboxReady', 1);
    L().setMilestone(sys, 'build', 'reviewChecklist', 1);
    L().upsertArtifact(sys, {
      id: 'art-code-changes', kind: 'code-changes', title: 'Code changes · Build #1', stage: 'build', version: 1, status: 'draft',
      href: AIAE.nav ? AIAE.nav.href('build', { sys: sys.id, view: 'changes' }) : null, builtFrom: ['art-build-plan', 'art-test-scenarios'], at: t
    });
  }
  AIAE.buildUtil = {
    rulesFrom: rulesFrom,
    syncChecklist: function (sys, content) {
      var list = content.checklist || [];
      var done = list.filter(function (c) { return sys.build.checklist[c.id]; }).length;
      L().setMilestone(sys, 'build', 'reviewChecklist', list.length ? done / list.length : 1);
    }
  };

  /* ================================================================ jobs */
  AIAE.defineJob('sandbox.provision', {
    agent: 'sandbox', title: 'Preparing the test sandbox',
    steps: function (sys, c) { return (c.provisioning || []).map(function (s) { return { id: s.id, label: s.label, detail: s.detail, ms: s.ms }; }); },
    onStep: function (sys) { if (sys.build.sandbox.status === 'none') sys.build.sandbox.status = 'provisioning'; },
    fail: function (sys) { sys.build.sandbox.status = 'failed'; },
    complete: function (sys) { sandboxReady(sys, Date.now()); }
  });
  AIAE.defineJob('build.run', {
    agent: 'coding', title: 'Coding agent: Build #1',
    steps: function (sys, c) { return (c.buildSteps || []).map(function (s) { return { id: s.id, label: s.label, detail: s.detail, ms: s.ms, agent: 'coding' }; }); },
    signature: function (sys) { return String(sys.gates.plan.status); },
    complete: function (sys, c) { finishBuild(sys, c, Date.now()); }
  });
  AIAE.defineJob('build.revise', {
    agent: 'coding', title: 'Coding agent: applying your review comments',
    steps: function () {
      return [
        { id: 'read', label: 'Reading your review comments', ms: 900 },
        { id: 'code', label: 'Updating the affected files', ms: 1500 },
        { id: 'tests', label: 'Re-running the unit checks', ms: 1200 },
        { id: 'summary', label: 'Writing the updated summary', ms: 800 }
      ];
    },
    complete: function (sys) {
      sys.build.revisions = (sys.build.revisions || 0) + 1;
      var run = sys.build.runs[0];
      if (run) run.revisedAt = Date.now();
    }
  });

  AIAE.defineJob('build.sandboxBuild', {
    agent: 'sandbox',
    title: 'Build Sandbox',
    steps: function (sys, c) { return (c.sandboxBuildSteps || []).map(function (s){ return { id:s.id, label:s.label, detail:s.detail, ms:s.ms }; }); },
    onStart: function (sys){ sys.build.sandboxBuild = sys.build.sandboxBuild || {}; sys.build.sandboxBuild.status='running'; sys.build.sandboxBuild.startedAt=Date.now(); sys.build.sandboxBuild.error=null; },
    fail: function (sys, err){ sys.build.sandboxBuild.status='failed'; sys.build.sandboxBuild.error=(err&&err.message)||err||'Sandbox build failed'; },
    complete: function (sys){ sys.build.sandboxBuild = sys.build.sandboxBuild || {}; sys.build.sandboxBuild.status='ready'; sys.build.sandboxBuild.ready=true; sys.build.sandboxBuild.finishedAt=Date.now(); }
  });

  AIAE.defineJob('build.sampleData', {
    agent: 'data',
    title: 'Sample data generator',
    steps: function (sys, c) { return (c.sampleDataSteps || []).map(function (s){ return { id:s.id, label:s.label, detail:s.detail, ms:s.ms }; }); },
    onStart: function (sys){ sys.build.sampleData = sys.build.sampleData || {}; sys.build.sampleData.status='running'; sys.build.sampleData.startedAt=Date.now(); sys.build.sampleData.error=null; },
    fail: function (sys, err){ sys.build.sampleData.status='failed'; sys.build.sampleData.error=(err&&err.message)||err||'Sample data generation failed'; },
    complete: function (sys){ sys.build.sampleData = sys.build.sampleData || {}; sys.build.sampleData.status='ready'; sys.build.sampleData.ready=true; sys.build.sampleData.finishedAt=Date.now(); }
  });

  /* ================================================================ checkpoints */
  AIAE.onCheckpoint('build.provisioning', function (sys) { sys.build.sandbox.status = 'provisioning'; });
  AIAE.onCheckpoint('build.sandboxReady', function (sys, c, m, t) { sandboxReady(sys, t); });
  AIAE.onCheckpoint('build.running', function (sys, c, m, t) { if (sys.build.sandbox.status !== 'ready') sandboxReady(sys, t); });
  AIAE.onCheckpoint('build.review', function (sys, c, m, t) { if (sys.build.sandbox.status !== 'ready') sandboxReady(sys, t); finishBuild(sys, c, t); });
  /* Approved code -> Build Sandbox done -> Sample data generator done (the demo tour previews each of these views). */
  AIAE.onCheckpoint('build.sandboxBuilt', function (sys, c, m, t) {
    L().completeJob(sys, 'build.sandboxBuild', t);
  });
  AIAE.onCheckpoint('build.sampleDataReady', function (sys, c, m, t) {
    L().completeJob(sys, 'build.sampleData', t);
  });
  AIAE.onCheckpoint('build.approved', function (sys, c, m, t) {
    if (!sys.build.runs.length) finishBuild(sys, c, t);
    (c.checklist || []).forEach(function (x) { sys.build.checklist[x.id] = true; });
    (c.files || []).forEach(function (x) { sys.build.viewed[x.path] = true; });
    var a = L().artifact(sys, 'art-code-changes');
    if (a) { a.status = 'approved'; a.approvedBy = sys.gates.code.approvedBy; a.approvedAt = sys.gates.code.approvedAt || t; }
  });

  AIAE.defineStageView('build', function (sys) {
    if (!sys || !sys.build) return null;
    var g = sys.gates.code.status;
    if (g === 'approved') return 'changes';
    if (!sys.build.runs || !sys.build.runs.length) return 'build';
    return 'changes';
  });
})();
