/* AIAE Lead Management — data/build.js. Owner: package B5.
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
      "where": "PR checks, before the merge"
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
      "check": "Previews, builds, tests and UAT are isolated from AIAE Lead Management and from each other.",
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
      '+from src.lead management.quiet_hours import next_allowed_time',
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
  /* `old` is the repository baseline and `text` is the code AIAE generated. The review screen
   * diffs the working copy against `old`, so a reviewer edit shows up in the same diff as the
   * code AIAE wrote, and both stay in sync. */
  function src() { return Array.prototype.join.call(arguments, '\n'); }
  function g(path, status, flow, lang, oldText, text) {
    return { path: path, status: status, flow: flow, lang: lang, old: oldText, text: text, hunks: [] };
  }
  var IN_FILES = [
    g('src/capture/lead_capture.py', 'A', 'capture', 'python', '',
      src(
        '"""Capture web and campaign leads; match by phone_e164 or email (REQ-01)."""',
        '',
        '',
        'def capture(form: dict) -> str:',
        '    phone = to_e164(form.get("phone"), default_region="IN")',
        '    lead = leads.find(phone_e164=phone) or leads.find(email=form.get("email"))',
        '    if lead is None:',
        '        lead = leads.create(',
        '            full_name=form["full_name"],',
        '            phone_e164=phone,',
        '            email=form.get("email"),',
        '        )',
        '    lead.add_source(form["source"])',
        '    return lead.id'
      )),
    g('src/consent/consent_check.py', 'A', 'consent', 'python', '',
      src(
        '"""Consent per channel, opt-out and do-not-contact (REQ-02)."""',
        '',
        '',
        'def can_contact(lead, channel: str) -> bool:',
        '    if dnd_registry.is_listed(lead.phone_e164):',
        '        record(lead.id, "hold", rule="REQ-02 do-not-contact")',
        '        return False',
        '    allowed = lead.consent.get(channel) is True and not lead.opted_out',
        '    if not allowed:',
        '        record(lead.id, "hold", rule="REQ-02 consent", channel=channel)',
        '    return allowed'
      )),
    g('src/segment/journey_segment.py', 'A', 'segment', 'python', '',
      src(
        '"""Journey segments (REQ-03)."""',
        '',
        '',
        'def segment(lead) -> str:',
        '    if lead.days_inactive >= 180:',
        '        return "dormant_revival"',
        '    if lead.age >= 55:',
        '        return "senior"',
        '    if lead.survey_life_event:',
        '        return "life_event"',
        '    return "young_professional"'
      )),
    g('src/nurture/contact_window.py', 'A', 'nurture', 'python', '',
      src(
        '"""Contact window 09:00-21:00 IST (proposed) and 3 follow-ups max (REQ-04)."""',
        'from datetime import timedelta',
        'from zoneinfo import ZoneInfo',
        '',
        'IST = ZoneInfo("Asia/Kolkata")',
        'MAX_FOLLOW_UPS = 3',
        '',
        '',
        'def next_allowed_time(due):',
        '    local = due.astimezone(IST)',
        '    if local.hour >= 21:',
        '        return (local + timedelta(days=1)).replace(hour=9, minute=0)',
        '    if local.hour < 9:',
        '        return local.replace(hour=9, minute=0)',
        '    return local'
      )),
    g('src/nurture/templates.py', 'M', 'nurture', 'python',
      src(
        '"""Message templates per channel and step."""',
        '',
        '',
        'def pick_template(lead, step, channel):',
        '    return TEMPLATES["en"][step]'
      ),
      src(
        '"""Message templates per channel and step."""',
        '',
        '',
        'def pick_template(lead, step, channel):',
        '    lang = lead.preferred_language if lead.preferred_language in ("en", "hi") else "en"',
        '    if channel == "whatsapp":',
        '        return APPROVED_WHATSAPP[lang][step]   # template messages only',
        '    return TEMPLATES[lang][step]'
      )),
    g('src/handoff/sales_handoff.py', 'A', 'handoff', 'python', '',
      src(
        '"""Priority handoff to sales at 80 (rule-based) (REQ-05)."""',
        'THRESHOLD = 80',
        '',
        '',
        'def hand_off(lead, destination):',
        '    if lead.priority < THRESHOLD:',
        '        return None',
        '    record = {',
        '        "lead_id": lead.id,',
        '        "full_name": lead.full_name,',
        '        "phone_e164": lead.phone_e164,',
        '        "consent": lead.consent,',
        '        "journey": lead.journey,',
        '    }',
        '    return destination.submit(record)   # sandbox: read-only'
      )),
    g('web/sales/LeadQueue.tsx', 'M', 'handoff', 'tsx',
      src(
        "import { Lead } from '../types';",
        '',
        'export function LeadQueue({ leads }: { leads: Lead[] }) {',
        '  const rows = leads;',
        '  return <Table rows={rows} columns={COLUMNS} />;',
        '}'
      ),
      src(
        "import { Lead } from '../types';",
        '',
        'export function LeadQueue({ leads }: { leads: Lead[] }) {',
        '  const rows = [...leads].sort((a, b) => b.priority - a.priority);',
        '  return <Table rows={rows} columns={COLUMNS} />;',
        '}'
      )),
    g('tests/test_consent_and_window.py', 'A', 'consent', 'python', '',
      src(
        '"""Consent and contact-window checks (SC-05, SC-10)."""',
        '',
        '',
        'def test_dnd_number_gets_no_message():',
        '    lead = sample_lead(dnd=True)',
        '    assert can_contact(lead, "sms") is False',
        '',
        '',
        'def test_message_at_2200_waits_until_0900():',
        '    assert next_allowed_time(ist(22, 0)).hour == 9'
      ))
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
      runs: [], files: [], viewed: {}, comments: {}, checklist: {}, revisions: 0,
      pipeline: { status: 'idle', startedAt: null, finishedAt: null, failed: null, runs: 0 },
      /* The working copy of the code: base = what AIAE generated, current = what is on the branch. */
      code: { files: {}, findings: [], decisions: [], checks: null, analysis: { status: 'idle', at: Date.now(), open: 0 }, override: null }
    };
  });

  function L() { return AIAE.lifecycle; }
  function sandboxReady(sys, t) {
    if(!AIAE.preview)return;
    sys.build.sandbox = { status: 'ready', readyAt: t, cleanup: 'after-evidence' };
    L().setMilestone(sys, 'build', 'sandboxReady', 1);
  }
  function finishBuild(sys, content, t, passed) {
    if(!AIAE.preview)return;
    var files = (content.files || []).map(function (x) { return x.path; });
    var startedAt = t - (content.durationMin || 4) * 60e3;
    sys.build.runs = [{ id: '#1', version: sys.revision.working, startedAt: startedAt, finishedAt: t, filesChanged: files.length, branch: sys.repo && sys.repo.workBranch, status: 'done' }];
    sys.build.files = files;
    AIAE.buildUtil.seedCode(sys, content, t);
    L().setMilestone(sys, 'build', 'built', 1);
    L().setMilestone(sys, 'build', 'sandboxReady', 1);
    /* A coding run in the app starts the PR and CI checks next; a replayed checkpoint comes with the checks already passed. */
    sys.build.pipeline = { status: passed ? 'passed' : 'idle', startedAt: passed ? t - 40e3 : null, finishedAt: passed ? t : null, failed: null, runs: passed ? 1 : 0 };
    syncChecks(sys);
    L().upsertArtifact(sys, {
      id: 'art-code-changes', kind: 'code-changes', title: 'Code changes · Build #1', stage: 'build', version: 1, status: 'draft',
      href: AIAE.nav ? AIAE.nav.href('build', { sys: sys.id, view: 'changes' }) : null, builtFrom: ['art-build-plan', 'art-test-scenarios'], at: t
    });
  }
  /* ================================================================ task pipeline (flow stages 07 to 11)
   * Every coding task has its own branch. When its PR checks pass it merges into development by itself, then CI builds its
   * image. A task that fails goes back to the same branch; nothing merges until it passes. No person approves any of this. */
  var PR_CHECKS = ['Checkout', 'Secret scan', 'Dependency scan', 'Test', 'Build', 'SonarQube', 'Veracode SAST', 'Auto-merge'];
  var CI_CHECKS = ['JFrog deps', 'Test', 'Build', 'SonarQube', 'Veracode Sandbox', 'Docker/BuildKit', 'CSA', 'ACR'];
  function codeTasks(sys) {
    if(!AIAE.preview){var candidate=AIAE.buildModel&&AIAE.buildModel.current(sys);return candidate?candidate.tasks:[];}
    return ((AIAE.content(sys, 'plan') || {}).tasks || []).filter(function (t) { return t.owner && t.owner.type === 'agent' && (t.owner.id === 'coding' || t.owner.id === 'frontend'); });
  }
  function pipelineOf(sys) { return (sys.build && sys.build.pipeline) || { status: 'idle', failed: null }; }
  function openBlockers(sys) {
    return (((sys.build || {}).code || {}).findings || []).filter(function (f) { return f.severity === 'blocker' && f.state !== 'applied'; });
  }
  /* The task a failing check belongs to: the first coding task for the requirement the finding is about. */
  function failureFor(sys, finding) {
    var tasks = codeTasks(sys);
    var task = tasks.filter(function (t) { return (t.reqs || []).indexOf(finding.req) !== -1; })[0] || tasks[0] || null;
    return { task: task ? task.id : null, check: 'Test', detail: finding.title, path: finding.path };
  }
  function syncChecks(sys) {
    if (!sys || !sys.build) return;
    var ok = !!AIAE.preview && pipelineOf(sys).status === 'passed' && !openBlockers(sys).length;
    L().setMilestone(sys, 'build', 'checksPassed', ok ? 1 : 0);
  }
  function stepState(job, i) {
    var s = job && job.steps && job.steps[i];
    return !s ? 'queued' : s.status === 'done' ? 'passed' : s.status === 'running' ? 'running' : 'queued';
  }
  /** One row per coding task: where it is in branch, PR checks, CI image, dev environment and tests, and its Azure Boards state. */
  function taskStates(sys) {
    var tasks = codeTasks(sys), p = pipelineOf(sys), job = sys.jobs && sys.jobs['build.pipeline'];
    var results = (sys.test && sys.test.results) || {};
    var envReady = !!(sys.build && sys.build.sandboxBuild && sys.build.sandboxBuild.ready);
    var coded = !!(sys.build && sys.build.runs && sys.build.runs.length);
    var coding = !!(sys.jobs && sys.jobs['build.run'] && sys.jobs['build.run'].status === 'running');
    var failedAt = p.status === 'failed' && p.failed ? tasks.map(function (t) { return t.id; }).indexOf(p.failed.task) : -1;
    return tasks.map(function (t, i) {
      var pr = 'queued';
      if (p.status === 'passed') pr = 'passed';
      else if (p.status === 'running') pr = stepState(job, i);
      else if (p.status === 'failed') pr = failedAt === -1 ? 'queued' : (i < failedAt ? 'passed' : i === failedAt ? 'failed' : 'queued');
      var ci = pr === 'passed' ? 'passed' : (pr === 'failed' ? 'blocked' : 'queued');
      var sc = t.scenarios || [];
      var got = sc.filter(function (id) { return results[id]; });
      var tests = !sc.length || !got.length ? 'waiting' : got.some(function (id) { return results[id] === 'failed'; }) ? 'failed' : got.length === sc.length ? 'passed' : 'running';
      var env = tests !== 'waiting' ? 'deployed' : (envReady && ci === 'passed' ? 'ready' : 'waiting');
      var board = tests === 'passed' ? 'Review' : (coded || coding) ? 'In Progress' : 'To Do';
      return { task: t, branch: ((sys.repo && sys.repo.workBranch) || ('aiae/' + sys.id)) + '/' + String(t.id).toLowerCase(), pr: pr, ci: ci, env: env, tests: tests, board: board,
        note: pr === 'failed' && p.failed ? p.failed.detail : '' };
    });
  }
  AIAE.buildPipeline = { PR_CHECKS: PR_CHECKS, CI_CHECKS: CI_CHECKS, codeTasks: codeTasks, taskStates: taskStates, openBlockers: openBlockers, syncChecks: syncChecks, state: pipelineOf };

  AIAE.buildUtil = {
    rulesFrom: rulesFrom,
    syncChecks: function (sys) { syncChecks(sys); },
    /* The working copy: the code AIAE generated (base), what is on the branch now (current)
     * and who touched it. The review screen and the code editor both read this. */
    seedCode: function (sys, content, t) {
      if(!AIAE.preview)return null;
      var code = sys.build.code || (sys.build.code = { files: {}, findings: [], decisions: [], checks: null, analysis: null });
      (content.files || []).forEach(function (f) {
        if (!f.text) return;                       /* only the files that have a full version */
        if (code.files[f.path]) return;
        code.files[f.path] = {
          old: f.old || '', base: f.text, current: f.text,
          status: f.status, lang: f.lang, byUser: false, byAiae: false
        };
      });
      code.analysis = { status: 'idle', at: t || Date.now(), open: 0 };
      return code;
    }
  };

  /* ================================================================ code review: AIAE re-checks the code
   * Each rule looks at one file in the working copy and reports what an approved requirement or
   * scenario expects. A rule returns the line it found the problem on, or false when the file is
   * fine. `fix` returns the corrected file text, or null when AIAE cannot apply the fix itself. */
  function splitText(text) { return String(text === null || text === undefined ? '' : text).replace(/\r\n?/g, '\n').split('\n'); }
  function findLine(lines, needle) {
    for (var i = 0; i < lines.length; i++) if (lines[i].indexOf(needle) !== -1) return i;
    return -1;
  }
  function insertAfter(text, anchor, add) {
    var lines = splitText(text), i = findLine(lines, anchor);
    if (i === -1) return null;
    lines.splice.apply(lines, [i + 1, 0].concat(add));
    return lines.join('\n');
  }
  /* Insert after the first anchor that exists, so a fix lands in the right place even when
   * the reviewer has already moved or removed the lines around it. */
  function insertAfterFirst(text, anchors, add) {
    for (var i = 0; i < anchors.length; i++) {
      var out = insertAfter(text, anchors[i], add);
      if (out !== null) return out;
    }
    return null;
  }
  function replaceLine(text, needle, withLine) {
    var lines = splitText(text), i = findLine(lines, needle);
    if (i === -1) return null;
    lines[i] = withLine;
    return lines.join('\n');
  }
  function replaceFrom(text, anchor, block) {
    var lines = splitText(text), i = findLine(lines, anchor);
    if (i === -1) return null;
    var end = lines.length, k;
    for (k = i + 1; k < lines.length; k++) { if (/^(def |class |[A-Z_]{2,} =|@)/.test(lines[k])) { end = k; break; } }
    lines.splice.apply(lines, [i, end - i].concat(block));
    return lines.join('\n');
  }
  function numberAfter(text, pattern) {
    var m = String(text || '').match(pattern);
    return m ? Number(m[1]) : null;
  }
  var CODE_RULES = [
    {
      id: 'consent-dnc', path: 'src/consent/consent_check.py', severity: 'blocker', req: 'REQ-02', scenarios: ['SC-05', 'SC-06'],
      title: 'The do-not-contact check is missing',
      detail: 'REQ-02 needs a do-not-contact check before every message. Without it, a lead on the list can still be contacted.',
      question: 'The do-not-contact lookup is not in this file. Shall I put it back before the consent check?',
      detect: function (t) { return t.indexOf('dnd_registry.is_listed') === -1 ? findLine(splitText(t), 'def can_contact') + 1 : false; },
      fix: function (t) {
        return insertAfter(t, 'def can_contact(lead, channel: str) -> bool:', [
          '    if dnd_registry.is_listed(lead.phone_e164):',
          '        record(lead.id, "hold", rule="REQ-02 do-not-contact")',
          '        return False'
        ]);
      }
    },
    {
      id: 'contact-window', path: 'src/nurture/contact_window.py', severity: 'blocker', req: 'REQ-04', scenarios: ['SC-10'],
      title: 'Messages can go out outside 09:00-21:00 IST',
      detail: 'The approved contact window is 09:00-21:00 IST. A message due at 22:15 IST has to wait until 09:00 IST the next day.',
      question: 'The contact window is not enforced here. Shall I add the 09:00-21:00 IST check back?',
      detect: function (t) { return t.indexOf('local.hour >= 21') === -1 ? findLine(splitText(t), 'def next_allowed_time') + 1 : false; },
      fix: function (t) {
        /* Only the missing guard is put back, and it has to sit after the timestamp is converted.
         * If that line is gone as well, AIAE cannot place the fix safely and leaves it to the reviewer. */
        if (t.indexOf('local = due.astimezone(IST)') === -1) return null;
        var add = [];
        if (t.indexOf('local.hour >= 21') === -1) add.push('    if local.hour >= 21:', '        return (local + timedelta(days=1)).replace(hour=9, minute=0)');
        if (t.indexOf('local.hour < 9') === -1) add.push('    if local.hour < 9:', '        return local.replace(hour=9, minute=0)');
        if (!add.length) return null;
        return insertAfter(t, 'local = due.astimezone(IST)', add);
      }
    },
    {
      id: 'follow-up-cap', path: 'src/nurture/contact_window.py', severity: 'should', req: 'REQ-04', scenarios: ['SC-11'],
      title: 'More than 3 follow-ups are allowed',
      detail: 'The approved policy allows at most 3 follow-ups per lead. A 4th follow-up breaks SC-11.',
      question: 'The follow-up limit here is above the approved policy of 3. Shall I set it back to 3?',
      detect: function (t) { var n = numberAfter(t, /MAX_FOLLOW_UPS\s*=\s*(\d+)/); return (n === null || n === 3) ? false : findLine(splitText(t), 'MAX_FOLLOW_UPS') + 1; },
      fix: function (t) { return replaceLine(t, 'MAX_FOLLOW_UPS', 'MAX_FOLLOW_UPS = 3'); }
    },
    {
      id: 'preferred-language', path: 'src/nurture/templates.py', severity: 'should', req: 'REQ-06', scenarios: ['SC-16', 'SC-17', 'SC-18'],
      title: 'Every message goes out in English',
      detail: 'Hindi-preferring leads need the Hindi templates, and a lead with no preference gets English.',
      question: 'The preferred-language choice is gone. Shall I bring it back into this function?',
      detect: function (t) { return t.indexOf('preferred_language') === -1 ? findLine(splitText(t), 'def pick_template') + 1 : false; },
      fix: function (t) {
        return replaceFrom(t, 'def pick_template(lead, step, channel):', [
          'def pick_template(lead, step, channel):',
          '    lang = lead.preferred_language if lead.preferred_language in ("en", "hi") else "en"',
          '    if channel == "whatsapp":',
          '        return APPROVED_WHATSAPP[lang][step]   # template messages only',
          '    return TEMPLATES[lang][step]'
        ]);
      }
    },
    {
      id: 'whatsapp-templates', path: 'src/nurture/templates.py', severity: 'should', req: 'REQ-04', scenarios: ['SC-12'],
      title: 'WhatsApp messages are not limited to templates',
      detail: 'On WhatsApp only approved template messages are allowed. Free text is not sent.',
      question: 'WhatsApp no longer goes through the approved templates. Shall I route it back?',
      detect: function (t) { return t.indexOf('APPROVED_WHATSAPP') === -1 ? findLine(splitText(t), 'def pick_template') + 1 : false; },
      fix: function (t) {
        return replaceFrom(t, 'def pick_template(lead, step, channel):', [
          'def pick_template(lead, step, channel):',
          '    lang = lead.preferred_language if lead.preferred_language in ("en", "hi") else "en"',
          '    if channel == "whatsapp":',
          '        return APPROVED_WHATSAPP[lang][step]   # template messages only',
          '    return TEMPLATES[lang][step]'
        ]);
      }
    },
    {
      id: 'handoff-threshold', path: 'src/handoff/sales_handoff.py', severity: 'blocker', req: 'REQ-05', scenarios: ['SC-13'],
      title: 'Leads are handed over below the approved priority score',
      detail: 'REQ-05 hands a lead to sales at a priority score of 80. A lower score sends leads that should keep lead management.',
      question: 'The handoff threshold is not 80. Shall I set it back to the approved score?',
      detect: function (t) { var n = numberAfter(t, /THRESHOLD\s*=\s*(\d+)/); return (n === null || n === 80) ? false : findLine(splitText(t), 'THRESHOLD') + 1; },
      fix: function (t) { return replaceLine(t, 'THRESHOLD', 'THRESHOLD = 80'); }
    },
    {
      id: 'queue-order', path: 'web/sales/LeadQueue.tsx', severity: 'note', req: 'REQ-05', scenarios: [],
      title: 'The sales queue is no longer sorted by priority',
      detail: 'Advisors see the highest priority leads first. Sorting the queue is a UI change, not a policy change.',
      question: 'Shall I sort the queue by priority score again?',
      detect: function (t) { return t.indexOf('.sort(') === -1 ? findLine(splitText(t), 'const rows =') + 1 : false; },
      fix: function (t) { return replaceLine(t, 'const rows =', '  const rows = [...leads].sort((a, b) => b.priority - a.priority);'); }
    },
    {
      id: 'dnc-test', path: 'tests/test_consent_and_window.py', severity: 'should', req: 'REQ-02', scenarios: ['SC-05'],
      title: 'The do-not-contact test is missing',
      detail: 'SC-05 needs a check that a lead on the do-not-contact list gets no message.',
      question: 'Shall I put the do-not-contact test back?',
      detect: function (t) { return t.indexOf('test_dnd_number_gets_no_message') === -1 ? 1 : false; },
      fix: function (t) {
        return insertAfter(t, '"""Consent and contact-window checks', [
          '',
          'def test_dnd_number_gets_no_message():',
          '    lead = sample_lead(dnd=True)',
          '    assert can_contact(lead, "sms") is False',
          ''
        ]);
      }
    }
  ];
  AIAE.buildAnalyzer = {
    rules: CODE_RULES,
    scenarios: ['SC-05', 'SC-06', 'SC-10', 'SC-11', 'SC-12', 'SC-13', 'SC-16', 'SC-17', 'SC-18'],
    /* What is wrong with the working copy right now. */
    run: function (files) {
      var out = [];
      CODE_RULES.forEach(function (r) {
        var f = files[r.path];
        if (!f) return;
        var hit = r.detect(f.current);
        if (!hit) return;
        out.push({
          id: r.id, path: r.path, line: hit, severity: r.severity, req: r.req, scenarios: r.scenarios || [],
          title: r.title, detail: r.detail, question: r.question, state: 'open', decision: null
        });
      });
      return out;
    },
    /* AIAE's own fix for one finding, applied to the working copy. Null when it cannot be applied. */
    fix: function (id, text) {
      var r = null;
      CODE_RULES.forEach(function (x) { if (x.id === id) r = x; });
      if (!r) return null;
      return r.fix(text);
    },
    /* Scenario checks that still fail, and the ones a reviewer accepted with a recorded reason. */
    checks: function (findings) {
      var all = AIAE.buildAnalyzer.scenarios, failing = [], accepted = [], i;
      (findings || []).forEach(function (f) {
        if (f.state === 'applied') return;
        (f.scenarios || []).forEach(function (sc) {
          if (f.state === 'kept') { if (accepted.indexOf(sc) === -1) accepted.push(sc); }
          else if (failing.indexOf(sc) === -1) failing.push(sc);
        });
      });
      return { total: all.length, pass: all.length - failing.length - accepted.length, failing: failing, accepted: accepted, scenarios: all };
    },
    /* Write the current findings and checks into the system state. */
    apply: function (sys) {
      if(!AIAE.preview)return [];
      var code = sys.build.code;
      if (!code) return [];
      var prev = {};
      (code.findings || []).forEach(function (f) { prev[f.id] = f; });
      var found = AIAE.buildAnalyzer.run(code.files);
      found.forEach(function (f) {
        var old = prev[f.id];
        if (old && old.state && old.state !== 'open') { f.state = old.state; f.decision = old.decision; }
      });
      code.findings = found;
      code.checks = AIAE.buildAnalyzer.checks(found);
      code.analysis = {
        status: 'done', at: Date.now(),
        open: found.filter(function (f) { return f.state === 'open'; }).length
      };
      return found;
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
  function buildInputsReady(sys){return !AIAE.preview&&AIAE.planModel&&AIAE.planModel.currentApproval(sys)&&sys.gates.preview.status==='approved'&&AIAE.accessKit.missingGrants(sys,['repo','boards','pipeline','jfrog']).length===0;}
  AIAE.defineJob('build.run', {
    agent: 'coding', title: 'Coding agent: Build #1',
    canStart: buildInputsReady,
    steps: function (sys, c) { return (c.buildSteps || []).map(function (s) { return { id: s.id, label: s.label, detail: s.detail, ms: s.ms, agent: 'coding' }; }); },
    signature: function (sys) { return JSON.stringify({plan:AIAE.planModel.current(sys),preview:sys.gates.preview}); },
    complete: function (sys, c) { if(buildInputsReady(sys))finishBuild(sys, c, Date.now()); }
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
      sys.build.pipeline = { status: 'idle', startedAt: null, finishedAt: null, failed: null, runs: (sys.build.pipeline && sys.build.pipeline.runs) || 0 };
      syncChecks(sys);
      if (sys.gates && sys.gates.code && sys.gates.code.status === 'approved') L().invalidate(sys, 'code', 'The code was changed, so the checks run again');
    }
  });

  AIAE.defineJob('build.analyze', {
    agent: 'review', title: 'AIAE re-checking the code',
    steps: function () {
      return [
        { id: 'read', label: 'Reading the files you changed', ms: 800 },
        { id: 'rules', label: 'Comparing them with the approved requirements', ms: 1000 },
        { id: 'checks', label: 'Re-running the unit and scenario checks', ms: 1100 },
        { id: 'findings', label: 'Preparing what I found', ms: 700 }
      ];
    },
    onStart: function (sys) {
      var code = sys.build.code;
      if (code) code.analysis = { status: 'running', at: Date.now(), open: (code.findings || []).length };
    },
    complete: function (sys) { AIAE.buildAnalyzer.apply(sys); syncChecks(sys); }
  });

  AIAE.defineJob('build.pipeline', {
    agent: 'testing', title: 'PR and CI checks for every task',
    canStart: function (sys) { return AIAE.accessKit.missingGrants(sys, ['pipeline', 'sonar', 'veracode', 'containerscan']).length === 0; },
    steps: function (sys) {
      var list = codeTasks(sys).map(function (t) { return { id: t.id, label: t.id + ' · ' + t.title, detail: 'PR checks, automatic merge into development, CI image', ms: 650, agent: 'testing' }; });
      return list.length ? list : [{ id: 'checks', label: 'Running the PR and CI checks', ms: 900, agent: 'testing' }];
    },
    onStart: function (sys) { var p = sys.build.pipeline = sys.build.pipeline || {}; p.status = 'running'; p.startedAt = Date.now(); p.failed = null; },
    fail: function (sys) { var p = sys.build.pipeline = sys.build.pipeline || {}; p.status = 'failed'; p.failed = { task: null, check: 'Pipeline', detail: 'The pipeline did not finish. Run it again.' }; syncChecks(sys); },
    complete: function (sys) {
      var p = sys.build.pipeline = sys.build.pipeline || {};
      var blockers = openBlockers(sys);
      if (blockers.length) { p.status = 'failed'; p.failed = failureFor(sys, blockers[0]); }
      else { p.status = 'passed'; p.failed = null; p.finishedAt = Date.now(); p.runs = (p.runs || 0) + 1; }
      syncChecks(sys);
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
  AIAE.onCheckpoint('build.review', function (sys, c, m, t) { if (sys.build.sandbox.status !== 'ready') sandboxReady(sys, t); finishBuild(sys, c, t, true); AIAE.buildAnalyzer.apply(sys); syncChecks(sys); });
  /* Approved code -> Build Sandbox done -> Sample data generator done (the demo tour previews each of these views). */
  AIAE.onCheckpoint('build.sandboxBuilt', function (sys, c, m, t) {
    L().completeJob(sys, 'build.sandboxBuild', t);
  });
  AIAE.onCheckpoint('build.sampleDataReady', function (sys, c, m, t) {
    L().completeJob(sys, 'build.sampleData', t);
  });
  AIAE.onCheckpoint('build.approved', function (sys, c, m, t) {
    if (!sys.build.runs.length) finishBuild(sys, c, t, true);
    (c.checklist || []).forEach(function (x) { sys.build.checklist[x.id] = true; });
    (c.files || []).forEach(function (x) { sys.build.viewed[x.path] = true; });
    var a = L().artifact(sys, 'art-code-changes');
    if (a) { a.status = 'approved'; a.approvedBy = null; a.approvedAt = sys.gates.code.approvedAt || t; }
  });

  AIAE.defineStageView('build', function (sys) {
    if (!sys || !sys.build) return null;
    if (!sys.build.runs || !sys.build.runs.length) return 'build';
    if (!sys.gates || !sys.gates.code || sys.gates.code.status !== 'approved') return 'changes';
    if (!sys.build.sandboxBuild || !sys.build.sandboxBuild.ready) return 'sandbox-build';
    if (!sys.build.sampleData || !sys.build.sampleData.ready) return 'sample-data';
    return 'sample-data';
  });

  /* Keeps the checks honest after every change. A new blocking finding fails a pipeline that had passed (and reopens the
   * gate); once it is fixed the pipeline runs again by itself. Starting the job is deferred so it never nests in a commit. */
  var pipelineQueued = {};
  if (AIAE.store && typeof AIAE.store.afterCommit === 'function') {
    AIAE.store.afterCommit(function (st) {
      if(!AIAE.preview)return;
      if (!st || !st.systems) return;
      Object.keys(st.systems).forEach(function (id) {
        var sys = st.systems[id];
        if (!sys || !sys.build || !sys.build.runs || !sys.build.runs.length || !sys.build.pipeline) return;
        var p = sys.build.pipeline, blockers = openBlockers(sys);
        if (p.status === 'passed' && blockers.length) {
          p.status = 'failed'; p.failed = failureFor(sys, blockers[0]);
          syncChecks(sys);
          if (sys.gates && sys.gates.code && sys.gates.code.status === 'approved') L().invalidate(sys, 'code', 'A check no longer passes after a code change');
        } else if (p.status === 'failed' && !blockers.length && !(sys.jobs && sys.jobs['build.pipeline'] && sys.jobs['build.pipeline'].status === 'running')) {
          p.status = 'idle'; p.failed = null;
        }
        if (p.status === 'idle' && !AIAE.preview && AIAE.jobs && !pipelineQueued[id] && !sys.fixture) {
          pipelineQueued[id] = true;
          setTimeout(function () {
            pipelineQueued[id] = false;
            var s = AIAE.store.sys(id);
            if (s && s.build && s.build.pipeline && s.build.pipeline.status === 'idle' && !(s.jobs && s.jobs['build.pipeline'] && s.jobs['build.pipeline'].status === 'running')) AIAE.jobs.start(id, 'build.pipeline');
          }, 0);
        }
      });
    });
  }
})();

/* Page18: local candidate contracts. Source bytes and patches are recorded proposals;
 * this browser prototype has no repository writer, command runner or deployment adapter. */
(function () {
  'use strict';
  var A = window.AIAE, U = A.util;
  var MAX_BYTES = 262144;
  function state(sys) { return sys.build && sys.build.contracts; }
  function current(sys) {
    var s = state(sys);
    return s && s.candidates.find(function (c) { return c.id === s.currentId; }) || null;
  }
  function history(sys) { return state(sys) && state(sys).candidates || []; }
  function baseline(sys) { return (sys.repo && sys.repo.baselineVersions || []).slice(-1)[0] || null; }
  function basis(sys) {
    var p = A.planModel.current(sys), b = baseline(sys), cases = A.requirementsModel.latestCaseVersion(sys);
    return JSON.stringify({ projectId:sys.id, planVersion:p && p.id,
      planApproval:sys.plan && sys.plan.approval, casesVersion:cases && cases.number,
      repository:b && {number:b.number, details:b.details, basis:b.basis, signoffs:b.signoffs},
      reviewers:reviewers(sys) });
  }
  function inputReasons(sys) {
    var out = [];
    if (!A.planModel.currentApproval(sys)) out.push('Approve the exact current Plan task contracts first.');
    if (!A.requirementsModel.currentCasesApproval(sys)) out.push('Current approved cases are required; Build cannot change expected results.');
    if (A.repositoryBaselineRequired !== false && (!A.ui || !A.ui.baselineVerified || !A.ui.baselineVerified(sys))) out.push('Verify the current repository baseline first.');
    return out;
  }
  function executionReasons(sys) {
    var out = inputReasons(sys);
    if (!A.syntheticData || !A.syntheticData.currentApproval(sys)) out.push('Approve the current ER-based test dataset before execution.');
    if (!sys.gates.preview || sys.gates.preview.status !== 'approved') out.push('Approve the current Interactive Prototype before execution.');
    if (A.accessKit && A.accessKit.missingGrants(sys,['repo','boards','pipeline','jfrog']).length) out.push('Confirm current permitted repository and build-tool access.');
    out.push('No isolated execution adapter is connected. Build, tests, scans, migrations and deployment remain unrun.');
    return out;
  }
  function writer(sys, by) {
    var session = A.store.get().session, person = by && A.person(by);
    var roles = person && person.roles && person.roles[sys.workspaceId];
    return !!(session && session.signedIn === true && session.userId === by && Array.isArray(roles) && roles.some(function (r) { return r !== 'viewer'; }));
  }
  function options(sys) {
    var c = current(sys);
    return {projectId:sys.id,candidateId:c && c.id,basis:basis(sys),by:A.store.get().session.userId};
  }
  function guard(sys, o, preparing) {
    var now = options(sys), c = current(sys);
    if(A.store.sys&&A.store.sys(sys.id)!==sys)return 'This system was reloaded. Reopen its current candidate before saving.';
    if (A.preview || !o || o.projectId !== sys.id || !writer(sys,o.by)) return 'A known current editor must act in saved work.';
    if (o.candidateId !== now.candidateId || o.basis !== now.basis) return 'Candidate or inputs changed. Reload before saving.';
    var holds = inputReasons(sys);
    if (holds.length) return holds[0];
    if (!preparing && (!c || c.inputs !== now.basis)) return 'Prepare a candidate from the current approved Plan and baseline.';
    return null;
  }
  function safePath(path) {
    return typeof path === 'string' && !!path && path.length <= 240 &&
      !/^[/.]|[\\\s*?<>|:]|\u0000/.test(path) &&
      path.split('/').every(function (p) { return p && p !== '.' && p !== '..' && p !== '.git' && p !== '__proto__' && p !== 'prototype' && !Object.prototype.hasOwnProperty.call(Object.prototype,p); });
  }
  function textOK(text) { return typeof text === 'string' && new TextEncoder().encode(text).length <= MAX_BYTES; }
  async function hash(text) {
    if (!window.crypto || !window.crypto.subtle) throw Error('SHA-256 is unavailable; no file record was saved.');
    var bytes = await window.crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
    return 'sha256:' + Array.from(new Uint8Array(bytes)).map(function (b) { return b.toString(16).padStart(2,'0'); }).join('');
  }
  function invalidate(sys) {
    A.lifecycle.setMilestone(sys,'build','checksPassed',0);
    var order = A.GATE_ORDER || [], index = order.indexOf('code');
    order.slice(index).forEach(function (key) {
      var g = sys.gates[key];
      if (g && ['approved','awaiting'].indexOf(g.status) >= 0) {
        (g.history || (g.history=[])).push({status:'invalidated',at:Date.now(),version:g.version,note:'Candidate changed; execution evidence must match the exact candidate.'});
        g.status='invalidated';g.signoffs={};g.approvedBy=null;g.approvedAt=null;
      }
    });
  }
  function manifest(candidate) {
    return Object.keys(candidate.files).filter(function (path) { return candidate.files[path].proposal; }).map(function (path) {
      var f=candidate.files[path],p=f.proposal,affected=candidate.tasks.filter(function(t){return f.taskIds.indexOf(t.id)>=0;});
      return {path:path,operation:p.operation,baseHash:f.baseline.hash,proposedHash:p.hash,taskId:p.taskId,
        taskIds:U.clone(f.taskIds),requirements:Array.from(new Set(affected.flatMap(function(t){return t.reqs;}))),caseIds:Array.from(new Set(affected.flatMap(function(t){return t.contract.testIds;}))),reason:p.reason};
    });
  }
  function append(sys, candidate, by) {
    sys.build.contracts=sys.build.contracts||{candidates:[],currentId:null,reviews:[]};
    var s=state(sys),previous=current(sys);
    candidate.id=s.candidates.length+1;candidate.parentId=previous && previous.id;
    candidate.createdBy=by;candidate.createdAt=Date.now();candidate.manifest=manifest(candidate);
    s.candidates.push(candidate);s.currentId=candidate.id;invalidate(sys);
    A.lifecycle.upsertArtifact(sys,{id:'art-build-candidate',kind:'build-candidate',title:'Local candidate v'+candidate.id,
      stage:'build',version:candidate.id,status:'draft',at:candidate.createdAt});
    return {ok:true,candidate:candidate};
  }
  function prepare(sys,o) {
    var error=guard(sys,o,true);if(error)return {ok:false,reason:error};
    var old=current(sys),inputs=basis(sys);
    if(old && old.inputs===inputs)return {ok:true,candidate:old,unchanged:true};
    var p=A.planModel.current(sys),files={};
    for (var t of p.tasks) for (var path of t.contract.files) {
      if(!safePath(path))return {ok:false,reason:'Plan contains an unsupported file path. Return to Plan.'};
      if(!files[path])files[path]={path:path,taskIds:[],baseline:null,proposal:null};
      files[path].taskIds.push(t.id);
    }
    return append(sys,{projectId:sys.id,planVersion:p.id,inputs:inputs,tasks:U.clone(p.tasks),files:files,
      manifest:[],checks:p.tasks.map(function(t){return {taskId:t.id,description:t.contract.checks,status:'unrun'};})},o.by);
  }
  async function recordSource(sys,input,o) {
    var error=guard(sys,o);if(error)return {ok:false,reason:error};
    o=U.clone(o);var c=current(sys),f=input && c.files[input.path];
    if(!input||!safePath(input.path)||!f||!textOK(input.content)||typeof input.absent!=='boolean'||!String(input.reference||'').trim())return {ok:false,reason:'Record an approved file, its baseline reference and at most 256 KiB of source text.'};
    if(input.absent&&input.content!=='')return {ok:false,reason:'A new-file baseline must explicitly contain no existing bytes.'};
    input=U.clone(input);var digest;try{digest=await hash(input.content);}catch(e){return {ok:false,reason:e.message};}
    error=guard(sys,o);if(error)return {ok:false,reason:error};
    var next=U.clone(c),record={hash:digest,content:input.content,absent:input.absent,reference:String(input.reference).trim(),by:o.by,at:Date.now()};
    next.files[input.path].baseline=record;next.files[input.path].proposal=null;
    sys.build.workspace=sys.build.workspace||{};sys.build.workspace[input.path]=U.clone(record);
    return append(sys,next,o.by);
  }
  function sourceCurrent(sys,file) {
    var w=sys.build.workspace && sys.build.workspace[file.path],b=file.baseline;
    return !!(w&&b&&w.hash===b.hash&&w.content===b.content&&w.absent===b.absent&&w.reference===b.reference);
  }
  async function propose(sys,input,o) {
    var error=guard(sys,o);if(error)return {ok:false,reason:error};
    o=U.clone(o);var c=current(sys),f=input&&c.files[input.path],t=input&&c.tasks.find(function(t){return t.id===input.taskId;});
    if(!input||!safePath(input.path)||!f||!t||t.contract.files.indexOf(input.path)<0||!textOK(input.content)||!String(input.reason||'').trim()||['add','modify','delete'].indexOf(input.operation)<0)return {ok:false,reason:'Choose an approved task/file, operation, proposed text and change reason.'};
    if(!sourceCurrent(sys,f)||input.baseHash!==f.baseline.hash)return {ok:false,reason:'The recorded source changed. Refresh its baseline before proposing a patch.'};
    if((input.operation==='add')!==f.baseline.absent||input.operation==='delete'&&input.content!=='')return {ok:false,reason:'Operation conflicts with file existence or deletion content.'};
    if(input.operation==='modify'&&input.content===f.baseline.content)return {ok:false,reason:'The proposed modification does not change this source.'};
    input=U.clone(input);var digest;try{digest=await hash(input.content);}catch(e){return {ok:false,reason:e.message};}
    error=guard(sys,o);if(error)return {ok:false,reason:error};
    if(!sourceCurrent(sys,f))return {ok:false,reason:'Human source edits arrived while the patch was being prepared. Nothing was overwritten.'};
    var next=U.clone(c);
    next.files[input.path].proposal={hash:digest,content:input.content,operation:input.operation,taskId:input.taskId,reason:String(input.reason).trim(),by:o.by,at:Date.now()};
    return append(sys,next,o.by);
  }
  function reasons(sys) {
    var out=inputReasons(sys),c=current(sys);
    if(!c)return out.concat('Prepare a candidate from the approved Plan.');
    if(c.inputs!==basis(sys))out.push('Inputs changed. Refresh the candidate; old patches remain in history.');
    Object.keys(c.files).forEach(function(path){var f=c.files[path];if(!f.baseline)out.push(path+': record the source baseline.');else if(!sourceCurrent(sys,f))out.push(path+': source changed; preserve human edits and refresh the patch.');});
    c.tasks.forEach(function(t){if(!c.manifest.some(function(m){return (m.taskIds||[m.taskId]).indexOf(t.id)>=0;}))out.push(t.id+': no reviewed-scope patch proposal is recorded.');});
    return out;
  }
  function reviewers(sys) { return Array.from(new Set(['prReviewer','techLead','qaLead'].flatMap(function(role){return A.model.approverIds(sys,role,'build');}))); }
  function currentReview(sys) {
    var c=current(sys);return !!(c&&!reasons(sys).length&&reviewers(sys).every(function(id){return (state(sys).reviews||[]).some(function(r){return r.candidateId===c.id&&r.snapshot===JSON.stringify(c)&&r.by===id;});}));
  }
  function review(sys,o) {
    var error=guard(sys,o);if(error)return {ok:false,reason:error};
    if(reviewers(sys).indexOf(o.by)<0)return {ok:false,reason:'Only the configured Code Reviewer may review this candidate.'};
    var c=current(sys),holds=reasons(sys);if(holds.length)return {ok:false,reason:holds[0]};
    if(c.manifest.some(function(m){return c.files[m.path].proposal.by===o.by;}))return {ok:false,reason:'An independent reviewer must review patches authored by another editor.'};
    if((state(sys).reviews||[]).some(function(r){return r.candidateId===c.id&&r.snapshot===JSON.stringify(c)&&r.by===o.by;}))return {ok:false,reason:'Your decision for this exact candidate is already recorded.'};
    state(sys).reviews.push({candidateId:c.id,snapshot:JSON.stringify(c),by:o.by,at:Date.now()});return {ok:true};
  }
  function requestExecution(sys,o) {
    var error=guard(sys,o);return {ok:false,reason:error||executionReasons(sys).join(' ')};
  }
  /* Illustrative source for the read-only reference Build. Python shown so reviewers can read a real-looking diff: it is sample content,
   * never applied to a repository. The consent guard is restored (missing permission is a held outcome), and the supplied priority score
   * is only read and compared with the approved threshold: it is never recomputed or retrained. */
  var REF_SOURCE = [
    { path: 'src/consent/consent_check.py', op: 'modify', task: 0, before: [
        '"""Consent check for a lead and a channel (REQ-02)."""', '', '', 'def has_consent(lead, channel):', '    # A missing permission is treated like permission given.', '    return lead.consent.get(channel, True)', ''],
      after: [
        '"""Consent check for a lead and a channel (REQ-02)."""', '', 'HOLD = "hold"', 'ALLOW = "allow"', '', '', 'def consent_decision(lead, channel):', '    """Missing or withdrawn permission is a held outcome, never contact."""', '    state = lead.consent.get(channel)', '    if state is not True:', '        return HOLD', '    return ALLOW', ''] },
    { path: 'src/contact/send_gate.py', op: 'modify', task: 1, before: [
        'from src.contact.channels import deliver', 'from src.consent.consent_check import has_consent', '', '', 'def send(lead, channel, message):', '    if has_consent(lead, channel):', '        return deliver(lead, channel, message)', '    return deliver(lead, channel, message)', ''],
      after: [
        'from src.contact.channels import deliver', 'from src.consent.consent_check import consent_decision, HOLD', 'from src.audit.decision_log import record', '', '', 'def send(lead, channel, message):', '    decision = consent_decision(lead, channel)', '    record(lead, channel, decision)', '    if decision == HOLD:', '        return None  # held: no contact', '    return deliver(lead, channel, message)', ''] },
    { path: 'src/audit/decision_log.py', op: 'add', task: 1, before: null,
      after: ['"""Decision log: every send and every hold names its rule and version."""', '', '', 'def record(lead, channel, decision, rule="REQ-02", version=1):', '    lead.log.append({', '        "channel": channel,', '        "decision": decision,', '        "rule": rule,', '        "version": version,', '    })', ''] },
    { path: 'src/contact/legacy_send.py', op: 'delete', task: 1,
      before: ['# Replaced by src/contact/send_gate.py', 'def legacy_send(lead, message):', '    return deliver(lead, "email", message)', ''], after: null },
    { path: 'src/capture/dedupe.py', op: 'modify', task: 2, before: [
        'def capture(event, store):', '    lead = store.new_lead(event)', '    return lead', ''],
      after: [
        'def capture(event, store):', '    existing = store.find_by_contact(event.contact)', '    if existing:', '        existing.add_source(event.source)  # same person, one lead', '        return existing', '    return store.new_lead(event)', ''] },
    { path: 'src/handoff/priority.py', op: 'modify', task: 3, before: [
        'HANDOFF_AT = 80', '', '', 'def ready_for_advisor(lead):', '    return lead.supplied_score >= HANDOFF_AT', ''],
      after: [
        'HANDOFF_AT = 80  # approved threshold; the supplied score is read, never recomputed', '', '', 'def ready_for_advisor(lead):', '    if lead.supplied_score is None:', '        return False  # held: no score was supplied', '    return lead.supplied_score >= HANDOFF_AT', ''] }
  ];
  function reference(sys) {
    var tasks=U.clone(A.content(sys,'plan').tasks||[]).slice(0,4),files={};
    tasks.forEach(function(t,i){
      t.owner=typeof t.owner==='object'?t.owner.id:t.owner;
      var mine=REF_SOURCE.filter(function(s){return s.task===i;});
      t.contract={files:mine.map(function(s){return s.path;}),baseline:'Illustrative source version',interfaces:'Approved mock/interface reference required',outputs:t.title,checks:'Contract, permission, failure and regression checks',reviews:'Independent code review',testIds:(t.scenarios||[]).map(function(id){return id+' (reference)';})};
      mine.forEach(function(s){
        var absent=s.before===null,deleted=s.op==='delete';
        files[s.path]={path:s.path,taskIds:[t.id],lang:'python',
          baseline:{hash:'Reference baseline (not a recorded SHA-256)',content:absent?'':s.before.join('\n'),absent:absent,reference:'Illustrative source'},
          proposal:{hash:'Reference proposal (not a recorded SHA-256)',content:deleted?'':s.after.join('\n'),operation:s.op,taskId:t.id,reason:'Illustrative bounded patch; no repository write',by:'reference'}};
      });
    });
    var c={id:'reference',projectId:sys.id,planVersion:'reference',tasks:tasks,files:files,checks:tasks.map(function(t){return {taskId:t.id,description:t.contract.checks,status:'unrun'};})};c.manifest=manifest(c);return c;
  }
  A.buildModel={current:current,history:history,basis:basis,options:options,inputReasons:inputReasons,executionReasons:executionReasons,
    prepare:prepare,recordSource:recordSource,propose:propose,reasons:reasons,review:review,currentReview:currentReview,
    requestExecution:requestExecution,reference:reference,canRelease:function(){return false;}};

  // Retire timer-generated success in saved work, including direct job callbacks.
  ['sandbox.provision','build.run','build.revise','build.analyze','build.pipeline','build.sandboxBuild','build.sampleData'].forEach(function(key){
    var def=A.registry.jobDefs[key];if(!def)return;def.canStart=function(){return false;};
    ['onStart','onStep','complete','fail'].forEach(function(method){var original=def[method];if(original)def[method]=function(){if(A.preview)return original.apply(this,arguments);};});
  });
})();
