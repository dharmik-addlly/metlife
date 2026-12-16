/* AIAE Lead Management — data/data-design.js. Owner: package B3.
 * Data stage (S16–S19): content libraries ('jp-newsletter' hero, 'in-common' India), the data slice (defineStageInit),
 * checkpoint hooks (data.sources, data.mapping, data.model, data.approved), jobs (data.match, data.revise) and
 * AIAE.dataDesignModel (pure helpers shared by the page, widgets, hooks and jobs; no DOM).
 * Hero numbers (HERO_SPEC §3): 7 sources, 21 in-scope fields; at data.mapping 18 mapped, 1 conflict (MAP-GENDER),
 * 2 not mapped yet, 1 required target without a source. Field refs are "node.FIELD" (sources) and "entity.field" (targets).
 *
 * Slice: sys.data = { sources:{[id]:{status:'found'|'confirmed',at}}, added:[source], matched, map:{[mapId]:{status,
 *   transform,precedence,by,at}}, extra:[mapping], notNeeded:{[ref]:reason}, required:{[ref]:{how,by,at}},
 *   protection:{[id]:bool}, revision,
 *   mapping:{versions:[],currentId,reviews:[]}, flowContracts:{versions:[],currentId,reviews:[]},
 *   modelContracts:{versions:[],currentId,reviews:[]} } */
(function () {
  'use strict';
  function dataReviewer(sys) { var roles = sys.approvers || {}; return sys.stageApprovers && sys.stageApprovers.data || roles.dataOwner; }
  var AIAE = window.AIAE;
  var U = AIAE.util;
  function cite(docId, label) { return { docId: docId, label: label }; }
  function f(id, label, type, o) { return Object.assign({ id: id, label: label, type: type }, o || {}); }
  function d(v, note) { return { v: v, note: note || '' }; }

  /* ================================================================ Japan hero library */
  AIAE.defineContent('jp-newsletter', 'data', {
    sources: [
      { id: 'src-quote', node: 'quote', name: 'Newsletter / quote registration', system: 'Oracle', table: 'T_YEC_QUOTE_MST', icon: 'database', direction: 'in', owner: 'p-kenji', status: 'schema-from-file', fieldCount: 10, cite: cite('doc-jp-schema', 'JP_Lead_Tables_Schema.xlsx'),
        discovery: { exists: d('yes', 'Oracle table'), access: d('yes', 'Read-only sample'), sample: d('yes', '500 sample rows'), consent: d('yes', 'OPT_IN'), linked: d('yes', 'QUOTE_NO, MAIL_ID') } },
      { id: 'src-consult', node: 'consult', name: 'Consultation requests', system: 'Oracle', table: 'T_CONSULT_REQ', icon: 'database', direction: 'in', owner: 'p-kenji', status: 'schema-from-file', fieldCount: 10, cite: cite('doc-jp-schema', 'JP_Lead_Tables_Schema.xlsx'),
        gap: 'No opt-in field. EMAIL_ADDRESS can be empty for web-to-call.',
        discovery: { exists: d('yes', 'Oracle table'), access: d('yes', 'Read-only sample'), sample: d('yes', 'Sample rows'), consent: d('no', 'No opt-in field'), linked: d('partly', 'EMAIL_ADDRESS can be empty') } },
      { id: 'src-seminar', node: 'seminar', name: 'Seminar inquiries', system: 'Oracle', table: 'T_SEMINAR_CONSULT_REQ', icon: 'database', direction: 'in', owner: 'p-kenji', status: 'schema-from-file', fieldCount: 3, cite: cite('doc-jp-schema', 'JP_Lead_Tables_Schema.xlsx'),
        discovery: { exists: d('yes', 'Oracle table'), access: d('yes', 'Read-only sample'), sample: d('yes', 'Sample rows'), consent: d('no', 'No opt-in field'), linked: d('yes', 'EMAIL') } },
      { id: 'src-campaign', node: 'campaign', name: 'Adobe Campaign email events', system: 'Adobe Campaign', table: 'Delivery and tracking logs', icon: 'mail', direction: 'in', owner: 'p-mei', status: 'described', fieldCount: 7, cite: cite('doc-jp-brd', 'JP_System_Data_Requirements_v1.2.docx'),
        discovery: { exists: d('yes', 'Adobe Campaign'), access: d('pending', 'Test workspace requested'), sample: d('yes', 'Sample events'), consent: d('na'), linked: d('yes', 'By email') } },
      { id: 'src-analytics', node: 'analytics', name: 'Web activity', system: 'Adobe Analytics', table: 'Page events', icon: 'chart-line', direction: 'in', owner: 'p-mei', status: 'described', fieldCount: 3, cite: cite('doc-jp-workshop', 'Discovery_Workshop_Notes_2026-09.docx'),
        gap: 'Not linked to lead IDs: page events only carry SESSION_ID.',
        discovery: { exists: d('yes', 'Adobe Analytics'), access: d('yes', 'Reports only'), sample: d('no', 'No sample yet'), consent: d('na'), linked: d('no', 'SESSION_ID only') } },
      { id: 'src-salesforce', node: null, name: 'Advisor queue', system: 'Salesforce', table: 'Sales / consultation queue', icon: 'hand-off', direction: 'out', owner: 'p-sora', status: 'not-connected', fieldCount: 8, fieldLabel: 'handoff fields', cite: cite('doc-jp-brd', 'JP_System_Data_Requirements_v1.2.docx'),
        gap: 'Handoff destination only. Not connected back in the POC.',
        discovery: { exists: d('yes', 'Salesforce'), access: d('no', 'Not connected back'), sample: d('no', 'Not needed'), consent: d('na'), linked: d('partly', 'QUOTE_NO in the handoff') } },
      { id: 'src-codes', node: null, name: 'Campaign code master', system: 'Reference', table: 'BANNER_CODE → form URL', icon: 'table', direction: 'ref', owner: 'p-mei', status: 'schema-from-file', fieldCount: 2, extra: '1,325 mappings', cite: { label: 'Campaign code master (uploaded)' },
        discovery: { exists: d('yes', 'Reference list'), access: d('yes', 'Uploaded'), sample: d('yes', '1,325 codes'), consent: d('na'), linked: d('na') } }
    ],
    discoveryFacts: [
      { tone: 'warning', icon: 'users', title: 'Data confirmed for 4 of 8 prospect types', body: 'Email newsletter subscriber, Brochure requester, OLB applicant and Seminar applicant have data today. Discovery confirms the other four.' },
      { tone: 'warning', icon: 'link', title: 'Adobe Analytics is not linked to lead IDs', body: 'Page events only carry SESSION_ID, so consultation-page visits can’t raise a priority score yet.' },
      { tone: 'info', icon: 'hand-off', title: 'Salesforce is not connected back', body: 'Handoffs reach the advisor queue, but advisor outcomes are not read back in the POC.' },
      { tone: 'warning', icon: 'shield', title: 'T_CONSULT_REQ has no opt-in field', body: 'Consultation requests have no email consent. Field mapping asks how to treat them.' }
    ],
    knownSystems: ['Oracle table', 'Adobe Campaign', 'Adobe Analytics', 'Salesforce', 'CSV export', 'Other'],
    map: {
      total: 21,
      nodes: [
        { id: 'quote', source: 'src-quote', title: 'Newsletter / quote registration', subtitle: 'Oracle · T_YEC_QUOTE_MST', icon: 'database', fields: [
          f('QUOTE_NO', 'Quote number', 'text', { samples: ['Q2026-018422', 'Q2026-018431', 'Q2026-018440'] }),
          f('MAIL_ID', 'Email address', 'email', { pii: true, samples: ['Yui.Sato@example.jp ', 'ken.tanaka@example.jp', 'MISAKI.SUZUKI@example.jp'] }),
          f('ANS3', 'Consideration status', 'code', { samples: ['1', '2', '3'] }),
          f('ANS4', 'Life event', 'code', { samples: ['marriage', 'child', 'none'] }),
          f('ANS5', 'Asset formation interest', 'code', { samples: ['Y', 'N', 'Y'] }),
          f('POWN_SEX', 'Gender (0/1)', 'code', { pii: true, samples: ['0', '1', '0'] }),
          f('POWN_DOB', 'Date of birth', 'date', { pii: true, samples: ['1991-04-12', '1985-11-03', '1996-07-21'] }),
          f('COMMIT_TIME', 'Sign-up time', 'time', { samples: ['2026-09-14 10:22', '2026-09-15 21:47', '2026-09-16 08:05'] }),
          f('OPT_IN', 'Email opt-in', 'code', { samples: ['1', '0', ''] }),
          f('BANNER_CODE', 'Campaign banner', 'code', { samples: ['BN-0412', 'BN-1190', 'BN-0033'] })
        ] },
        { id: 'consult', source: 'src-consult', title: 'Consultation requests', subtitle: 'Oracle · T_CONSULT_REQ', icon: 'database', more: 5, moreNote: 'REQUEST_ID, DOB, CAMPAIGN_CODE, CONTRACT_STATUS and PREF are not used in Version 1.', fields: [
          f('EMAIL_ADDRESS', 'Email address', 'email', { pii: true, samples: ['ken.tanaka@example.jp', '', 'yui.sato@example.jp'], note: 'Can be empty for web-to-call' }),
          f('PHONE_NUMBER', 'Phone number', 'phone', { pii: true, samples: ['090-1234-5678', '080-2345-6789', '070-3456-7890'] }),
          f('GENDER', 'Gender (M/F)', 'code', { pii: true, samples: ['M', 'F', 'F'] }),
          f('FACE_TO_FACE', 'Face-to-face requested', 'bool', { samples: ['1', '0', '1'] }),
          f('MEMO', 'Consultation notes', 'text', { pii: true, samples: ['Prefers a weekday evening call', 'Asked about medical cover', ''] })
        ] },
        { id: 'seminar', source: 'src-seminar', title: 'Seminar inquiries', subtitle: 'Oracle · T_SEMINAR_CONSULT_REQ', icon: 'database', fields: [
          f('EMAIL', 'Email address', 'email', { pii: true, samples: ['misaki.suzuki@example.jp', 'yui.sato@example.jp', 'k.ito@example.jp'] }),
          f('USER_LAST_NAME_KANJI', 'Family name (kanji)', 'text', { pii: true, samples: ['佐藤', '田中', '鈴木'] }),
          f('USER_FIRST_NAME_KANJI', 'Given name (kanji)', 'text', { pii: true, samples: ['結衣', '健', '美咲'] })
        ] },
        { id: 'campaign', source: 'src-campaign', title: 'Adobe Campaign email events', subtitle: 'Adobe Campaign · tracking logs', icon: 'mail', more: 4, moreNote: 'MESSAGE_ID, DELIVERY_STATUS, BOUNCE and LAST_EVENT_DATE are not used in Version 1.', fields: [
          f('OPEN_TIME', 'Email opened', 'time', { samples: ['2026-09-17 12:04', '2026-09-17 19:32', '2026-09-18 07:58'] }),
          f('CLICK_URL', 'Link clicked', 'url', { samples: ['/consultation', '/medical-cover', '/consultation'] }),
          f('UNSUBSCRIBE', 'Unsubscribed', 'time', { samples: ['', '2026-09-20 09:15', ''] })
        ] },
        { id: 'analytics', source: 'src-analytics', title: 'Web activity', subtitle: 'Adobe Analytics · page events', icon: 'chart-line', outOfScope: true, collapsed: true, note: 'Not linked to lead IDs yet', fields: [
          f('SESSION_ID', 'Web session', 'text'), f('PAGE', 'Page', 'url'), f('EVENT_TIME', 'Event time', 'time')
        ] }
      ],
      transforms: [
        { id: 'T-IDENTITY', title: 'Match identity by email', rule: 'Same email across tables = one lead', kind: 'dedupe', req: 'REQ-01' },
        { id: 'T-GENDER', title: 'Normalise gender', rule: 'M/F and 0/1 → one code (M, F, U)', kind: 'normalise', req: 'REQ-01' },
        { id: 'T-AGE', title: 'Age band from date of birth', rule: 'POWN_DOB → 20s, 30s, 40s, 50s+', kind: 'derive', req: 'REQ-03' },
        { id: 'T-OPTIN', title: 'Opt-in gate', rule: 'Email only when OPT_IN is 1', kind: 'consent-gate', req: 'REQ-02' },
        { id: 'T-ROUTING', title: 'Journey routing', rule: 'ANS3–ANS5 + age → 1 of 4 journeys', kind: 'derive', req: 'REQ-03' },
        { id: 'T-PRIORITY', title: 'Priority rules', rule: 'Opens and clicks raise the score', kind: 'priority', req: 'REQ-05' },
        { id: 'T-CAMPAIGN', title: 'Map campaign code', rule: 'BANNER_CODE → form URL · 1,325 codes', kind: 'map-code', req: 'REQ-01' }
      ],
      targetOrder: ['lead', 'consent', 'journey_assignment', 'email_event', 'priority_score', 'advisor_handoff', 'campaign'],
      mappings: [
        { id: 'MAP-QUOTE-NO', from: 'quote.QUOTE_NO', via: [], to: 'lead.quote_no', status: 'confirmed', confidence: 99, usedIn: ['capture', 'handoff'], rationale: 'Same column name as in the BRD handoff list.', samples: [['Q2026-018422', 'Q2026-018422'], ['Q2026-018431', 'Q2026-018431'], ['Q2026-018440', 'Q2026-018440']] },
        { id: 'MAP-EMAIL', from: 'quote.MAIL_ID', via: ['T-IDENTITY'], to: 'lead.email', status: 'confirmed', confidence: 98, usedIn: ['capture'], rationale: 'Email is the shared key across the three tables (REQ-01).', samples: [['Yui.Sato@example.jp ', 'yui.sato@example.jp'], ['ken.tanaka@example.jp', 'ken.tanaka@example.jp'], ['MISAKI.SUZUKI@example.jp', 'misaki.suzuki@example.jp']], rule: 'Email is personal data: masked in campaign reports.' },
        { id: 'MAP-ANS3', from: 'quote.ANS3', via: ['T-ROUTING'], to: 'journey_assignment.consideration', status: 'suggested', confidence: 94, usedIn: ['routing'], rationale: 'Matched by the survey routing table in the journeys deck.', samples: [['1', 'Considering now'], ['2', 'Within a year'], ['3', 'Just looking']] },
        { id: 'MAP-ANS4', from: 'quote.ANS4', via: ['T-ROUTING'], to: 'journey_assignment.life_event', status: 'suggested', confidence: 93, usedIn: ['routing'], rationale: 'Matched by the survey routing table in the journeys deck.', samples: [['marriage', 'Marriage'], ['child', 'New child'], ['none', 'No life event']] },
        { id: 'MAP-ANS5', from: 'quote.ANS5', via: ['T-ROUTING'], to: 'journey_assignment.asset_interest', status: 'suggested', confidence: 91, usedIn: ['routing'], rationale: 'Matched by the survey routing table in the journeys deck.', samples: [['Y', 'Interested'], ['N', 'Not interested'], ['Y', 'Interested']] },
        { id: 'MAP-SEX', from: 'quote.POWN_SEX', via: ['T-GENDER'], to: 'lead.gender_code', status: 'suggested', confidence: 89, usedIn: ['capture'], rationale: 'The schema comment says 0 = female, 1 = male.', samples: [['0', 'F'], ['1', 'M'], ['0', 'F']], rule: 'Gender is personal data: masked in campaign reports.' },
        { id: 'MAP-DOB', from: 'quote.POWN_DOB', via: ['T-AGE'], to: 'lead.age_band', status: 'confirmed', confidence: 97, usedIn: ['routing'], rationale: 'Age bands come from the routing rules in the journeys deck.', samples: [['1991-04-12', '30s'], ['1985-11-03', '40s'], ['1996-07-21', '20s']], rule: 'Only the age band is used for routing; the date of birth is masked in reports.' },
        { id: 'MAP-COMMIT', from: 'quote.COMMIT_TIME', via: [], to: 'consent.recorded_at', status: 'suggested', confidence: 88, usedIn: ['consent'], rationale: 'The opt-in is given at sign-up, so the sign-up time is when consent was recorded.', samples: [['2026-09-14 10:22', '2026-09-14 10:22 JST'], ['2026-09-15 21:47', '2026-09-15 21:47 JST'], ['2026-09-16 08:05', '2026-09-16 08:05 JST']] },
        { id: 'MAP-OPTIN', from: 'quote.OPT_IN', via: ['T-OPTIN'], to: 'consent.email_opt_in', status: 'confirmed', confidence: 99, usedIn: ['consent'], rationale: 'Named in the consent rules as the email opt-in flag.', samples: [['1', 'Opted in'], ['0', 'Not opted in'], ['', 'Not opted in']], rule: 'Email only when OPT_IN is 1 (REQ-02). Japan rules for marketing email: confirm with Compliance.' },
        { id: 'MAP-BANNER', from: 'quote.BANNER_CODE', via: ['T-CAMPAIGN'], to: 'campaign.banner_code', status: 'suggested', confidence: 96, usedIn: ['capture'], rationale: 'Every BANNER_CODE in the sample appears in the campaign code master.', samples: [['BN-0412', 'Spring medical campaign'], ['BN-1190', 'Asset formation seminar'], ['BN-0033', 'Newsletter footer']] },
        { id: 'MAP-EMAIL-C', from: 'consult.EMAIL_ADDRESS', via: ['T-IDENTITY'], to: 'lead.email', status: 'suggested', confidence: 90, usedIn: ['capture'], rationale: 'Same format as MAIL_ID; empty for some web-to-call requests.', samples: [['ken.tanaka@example.jp', 'ken.tanaka@example.jp'], ['', 'Kept for advisor follow-up by phone'], ['yui.sato@example.jp', 'yui.sato@example.jp']] },
        { id: 'MAP-PHONE', from: 'consult.PHONE_NUMBER', via: [], to: 'lead.phone', status: 'suggested', confidence: 97, usedIn: ['handoff'], rationale: 'Phone format in every sample row.', samples: [['090-1234-5678', '090-1234-5678'], ['080-2345-6789', '080-2345-6789'], ['070-3456-7890', '070-3456-7890']], rule: 'Phone is personal data: only the assigned advisor sees it.' },
        { id: 'MAP-GENDER', from: 'consult.GENDER', via: ['T-GENDER'], to: 'lead.gender_code', status: 'conflict', confidence: 0, usedIn: ['capture'],
          issue: 'GENDER is coded M/F here, but POWN_SEX in T_YEC_QUOTE_MST uses 0/1. Both feed Lead · Gender.', rationale: 'Two sources, one field, different codes.', conflictWith: 'MAP-SEX',
          samples: [['田中 健 · GENDER M', 'M'], ['佐藤 結衣 · POWN_SEX 0', 'F'], ['鈴木 美咲 · POWN_SEX 0 and GENDER F', 'F']],
          codes: [['0 (POWN_SEX)', 'F'], ['1 (POWN_SEX)', 'M'], ['M (GENDER)', 'M'], ['F (GENDER)', 'F'], ['Empty', 'U']],
          precedence: [
            { value: 'recent', label: 'Most recent sign-up wins', help: 'Recommended. Uses whichever table was updated last.' },
            { value: 'consult', label: 'Consultation request wins', help: 'People type it themselves on the consultation form.' },
            { value: 'quote', label: 'Newsletter / quote registration wins', help: 'The oldest and most complete table.' }
          ], rule: 'Gender is personal data: masked in campaign reports.' },
        { id: 'MAP-F2F', from: 'consult.FACE_TO_FACE', via: [], to: 'advisor_handoff.face_to_face', status: 'suggested', confidence: 92, usedIn: ['handoff'], rationale: 'One of the 8 handoff summary fields.', samples: [['1', 'Yes'], ['0', 'No'], ['1', 'Yes']] },
        { id: 'MAP-EMAIL-S', from: 'seminar.EMAIL', via: ['T-IDENTITY'], to: 'lead.email', status: 'suggested', confidence: 95, usedIn: ['capture'], rationale: 'Same format as MAIL_ID.', samples: [['misaki.suzuki@example.jp', 'misaki.suzuki@example.jp'], ['yui.sato@example.jp', 'yui.sato@example.jp (same lead)'], ['k.ito@example.jp', 'k.ito@example.jp']] },
        { id: 'MAP-NAME-L', from: 'seminar.USER_LAST_NAME_KANJI', via: [], to: 'lead.name_kanji', status: 'suggested', confidence: 86, usedIn: ['handoff'], rationale: 'Family and given names join into one name for the handoff.', samples: [['佐藤', '佐藤 結衣'], ['田中', '田中 健'], ['鈴木', '鈴木 美咲']], rule: 'Names are personal data: masked in campaign reports.' },
        { id: 'MAP-NAME-F', from: 'seminar.USER_FIRST_NAME_KANJI', via: [], to: 'lead.name_kanji', status: 'suggested', confidence: 86, usedIn: ['handoff'], rationale: 'Family and given names join into one name for the handoff.', samples: [['結衣', '佐藤 結衣'], ['健', '田中 健'], ['美咲', '鈴木 美咲']], rule: 'Names are personal data: masked in campaign reports.' },
        { id: 'MAP-OPEN', from: 'campaign.OPEN_TIME', via: [], to: 'email_event.opened_at', status: 'confirmed', confidence: 99, usedIn: ['nurture'], rationale: 'Adobe Campaign tracking log.', samples: [['2026-09-17 12:04', '2026-09-17 12:04 JST'], ['2026-09-17 19:32', '2026-09-17 19:32 JST'], ['2026-09-18 07:58', '2026-09-18 07:58 JST']] },
        { id: 'MAP-OPEN-S', from: 'campaign.OPEN_TIME', via: ['T-PRIORITY'], to: 'priority_score.opens', status: 'confirmed', confidence: 95, usedIn: ['priority'], secondary: true, rationale: 'Opens are one of the priority score inputs (REQ-05).', samples: [['3 opens', '+6 points'], ['1 open', '+2 points'], ['0 opens', 'No change']] },
        { id: 'MAP-CLICK', from: 'campaign.CLICK_URL', via: [], to: 'email_event.clicked_url', status: 'confirmed', confidence: 99, usedIn: ['nurture', 'handoff'], rationale: 'Adobe Campaign tracking log. The last link clicked is in the handoff summary.', samples: [['/consultation', '/consultation'], ['/medical-cover', '/medical-cover'], ['/consultation', '/consultation']] },
        { id: 'MAP-CLICK-S', from: 'campaign.CLICK_URL', via: ['T-PRIORITY'], to: 'priority_score.clicks', status: 'confirmed', confidence: 95, usedIn: ['priority'], secondary: true, rationale: 'Clicks are one of the priority score inputs (REQ-05).', samples: [['/consultation', '+25 points'], ['/medical-cover', '+10 points'], ['/consultation', '+25 points']] }
      ],
      unmapped: [
        { field: 'consult.MEMO', suggest: 'advisor_handoff.consultation_notes', confidence: 64, why: 'Free text with no matching column name. It reads like notes for the advisor.' },
        { field: 'campaign.UNSUBSCRIBE', suggest: 'consent.withdrawn_at', confidence: 72, why: 'An unsubscribe may mean the opt-in is withdrawn. REQ-02 says a withdrawn opt-in blocks all email.' }
      ],
      required: [
        { field: 'consent.consult_opt_in', req: 'REQ-02', why: 'T_CONSULT_REQ has no opt-in field, so consultation requests arrive without email consent.', ruleLabel: 'Apply REQ-02: no opt-in, no email', ruleResult: 'Rule: no opt-in, no email (REQ-02)', ask: 'Where does email consent for consultation requests come from?' }
      ]
    },
    entities: [
      { id: 'lead', title: 'Lead', icon: 'user', col: 1, fields: [
        f('lead_id', 'Lead ID', 'id', { pk: true, prov: 'system' }), f('quote_no', 'Quote number', 'text'), f('email', 'Email address', 'email', { pii: true, required: true }),
        f('phone', 'Phone number', 'phone', { pii: true }), f('name_kanji', 'Name (kanji)', 'text', { pii: true }), f('gender_code', 'Gender', 'code', { pii: true }),
        f('birth_date', 'Date of birth', 'date', { pii: true, prov: 'quote.POWN_DOB' }), f('age_band', 'Age band', 'code'),
        f('banner_code', 'Campaign', 'code', { fk: 'campaign.banner_code', prov: 'quote.BANNER_CODE' }), f('created_at', 'Created', 'time', { prov: 'system' })
      ] },
      { id: 'consent', title: 'Consent', icon: 'shield-check', col: 2, fields: [
        f('consent_id', 'Consent ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }), f('channel', 'Channel', 'code', { prov: 'system', provNote: 'Email (LINE and SMS later)' }),
        f('email_opt_in', 'Email opt-in', 'bool', { required: true }), f('consult_opt_in', 'Consultation opt-in', 'bool', { required: true }),
        f('recorded_at', 'Recorded', 'time'), f('withdrawn_at', 'Withdrawn', 'time')
      ] },
      { id: 'journey_assignment', title: 'Journey assignment', icon: 'route', col: 2, fields: [
        f('assignment_id', 'Assignment ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }), f('journey', 'Journey', 'code', { prov: 'derived', provNote: 'Journey routing (REQ-03)' }),
        f('consideration', 'Consideration', 'code'), f('life_event', 'Life event', 'code'), f('asset_interest', 'Asset interest', 'code'), f('rule_version', 'Rule version', 'text', { prov: 'system' })
      ] },
      { id: 'email_event', title: 'Email event', icon: 'mail', col: 2, fields: [
        f('event_id', 'Event ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }),
        f('opened_at', 'Opened', 'time'), f('clicked_url', 'Link clicked', 'url'), f('event_type', 'Event type', 'code', { prov: 'system' })
      ] },
      { id: 'priority_score', title: 'Priority score', icon: 'target', col: 0, fields: [
        f('score_id', 'Score ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }), f('score', 'Score', 'int', { prov: 'derived', provNote: 'Priority rules (REQ-05)' }),
        f('opens', 'Opens', 'int'), f('clicks', 'Clicks', 'int'), f('page_visits', 'Consultation-page visits', 'int', { note: 'Adobe Analytics is not linked to lead IDs yet' }),
        f('reasons', 'Reasons', 'text', { prov: 'derived', provNote: 'Every change lists its events' })
      ] },
      { id: 'advisor_handoff', title: 'Advisor handoff', icon: 'hand-off', col: 0, fields: [
        f('handoff_id', 'Handoff ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }), f('reason', 'Reason', 'code', { prov: 'derived', provNote: 'Priority 80+ or consultation request' }),
        f('face_to_face', 'Face-to-face', 'bool'), f('consultation_notes', 'Consultation notes', 'text', { pii: true }),
        f('queue', 'Advisor queue', 'text', { prov: 'system', provNote: 'Salesforce advisor queue' }), f('sent_at', 'Sent', 'time', { prov: 'system' })
      ] },
      { id: 'campaign', title: 'Campaign', icon: 'megaphone', col: 0, fields: [
        f('banner_code', 'Banner code', 'code', { pk: true }), f('form_url', 'Form URL', 'url', { prov: 'ref', provNote: 'Campaign code master' }), f('name', 'Campaign name', 'text', { prov: 'ref', provNote: 'Campaign code master' })
      ] }
    ],
    relations: [
      { from: 'lead.banner_code', to: 'campaign.banner_code', card: 'many-one', label: 'One campaign brings in many leads' },
      { from: 'consent.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead can have a consent record per channel' },
      { from: 'journey_assignment.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead has one current journey, with its history' },
      { from: 'email_event.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead has many email events' },
      { from: 'priority_score.lead_id', to: 'lead.lead_id', card: 'zero-one', label: 'One lead has at most one current priority score' },
      { from: 'advisor_handoff.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead can be handed to an advisor more than once' }
    ],
    protection: [
      { id: 'PR-1', title: 'Japanese privacy rules', detail: 'Email, phone, name and date of birth are personal data handled under Japan privacy rules (APPI). Sample reference.', icon: 'shield' },
      { id: 'PR-2', title: 'Data stays in the Japan instance', detail: 'Lead records are stored and processed only in the Japan AIAE instance.', icon: 'globe' },
      { id: 'PR-3', title: 'Retention', detail: 'Lead and consent records are kept for 3 years after the last activity (proposed).', icon: 'clock' },
      { id: 'PR-4', title: 'Masking in reports', detail: 'Email, phone, name and gender are masked in campaign reports.', icon: 'eye-off' },
      { id: 'PR-5', title: 'Who sees contact details', detail: 'Only the assigned advisor and the system team see contact details.', icon: 'users' }
    ],
    complianceNote: 'Sample references. Confirm each item with Compliance (Emi Nakamura) before release.',
    flow: {
      lanes: [{ id: 'src', label: 'Sources' }, { id: 'sys', label: 'Lead management system' }, { id: 'dst', label: 'Destinations' }],
      stages: {
        capture: {
          cards: [
            { lane: 'src', title: 'T_YEC_QUOTE_MST', body: 'Newsletter and quote sign-ups', tone: 'data' },
            { lane: 'src', title: 'T_CONSULT_REQ · T_SEMINAR_CONSULT_REQ', body: 'Consultation and seminar requests', tone: 'data' },
            { lane: 'sys', title: 'Capture and de-duplicate', body: 'Same email across the tables = one lead', req: ['REQ-01'] }
          ],
          does: 'Every sign-up becomes a lead. People who sign up in more than one place are matched by email and kept once.',
          reads: ['quote.QUOTE_NO', 'quote.MAIL_ID', 'consult.EMAIL_ADDRESS', 'seminar.EMAIL', 'quote.BANNER_CODE'],
          writes: ['lead.quote_no', 'lead.email', 'lead.gender_code', 'campaign.banner_code'],
          rules: ['Same email = one lead, with every source recorded']
        },
        consent: {
          cards: [{ lane: 'sys', title: 'OPT_IN is 1?', body: 'Opted in → journey routing · Missing or withdrawn → hold, no email', tone: 'decision', req: ['REQ-02'] }],
          does: 'Before anything is sent, the opt-in is checked. No opt-in means no email, ever.',
          reads: ['quote.OPT_IN', 'quote.COMMIT_TIME', 'campaign.UNSUBSCRIBE'],
          writes: ['consent.email_opt_in', 'consent.consult_opt_in', 'consent.recorded_at', 'consent.withdrawn_at'],
          rules: ['Email only when OPT_IN is 1', 'Consultation requests have no opt-in field: no email until consent is captured'],
          edgeLabel: 'Opted in'
        },
        routing: {
          cards: [{ lane: 'sys', title: 'Route to one of 4 journeys', body: 'Survey answers ANS3–ANS5 and age band', req: ['REQ-03'] }],
          does: 'Survey answers and the age band decide which of the four journeys a lead follows.',
          reads: ['quote.ANS3', 'quote.ANS4', 'quote.ANS5', 'quote.POWN_DOB'],
          writes: ['journey_assignment.consideration', 'journey_assignment.life_event', 'journey_assignment.asset_interest', 'lead.age_band'],
          rules: ['Each lead lands in exactly one journey']
        },
        nurture: {
          cards: [
            { lane: 'sys', title: 'Send lead management email', body: 'Up to 3 follow-ups · quiet hours 21:00–08:00 JST (proposed)', req: ['REQ-04', 'REQ-07'] },
            { lane: 'dst', title: 'Adobe Campaign', body: 'Sends the emails · sample data only', tone: 'system' },
            { lane: 'dst', title: 'LINE and SMS', body: 'Future channels for Japan', tone: 'future' }
          ],
          does: 'Approved Japanese emails go out through Adobe Campaign, within quiet hours and the follow-up limit.',
          reads: ['campaign.OPEN_TIME', 'campaign.CLICK_URL'],
          writes: ['email_event.opened_at', 'email_event.clicked_url'],
          rules: ['Quiet hours 21:00–08:00 JST (proposed)', 'At most 3 follow-ups, the first after 1 day', 'Dormant after 180 days: one revival email a month']
        },
        priority: {
          cards: [
            { lane: 'src', title: 'Adobe Campaign events', body: 'Opens and clicks', tone: 'data' },
            { lane: 'src', title: 'Adobe Analytics', body: 'Not linked to lead IDs yet', tone: 'system' },
            { lane: 'sys', title: 'Update the priority score', body: 'Rule-based; every change is explained', req: ['REQ-05'] }
          ],
          does: 'Opens and clicks raise the priority score (rule-based). Each change keeps the events that caused it.',
          reads: ['campaign.OPEN_TIME', 'campaign.CLICK_URL'],
          writes: ['priority_score.opens', 'priority_score.clicks'],
          rules: ['Opens and clicks raise the score', 'Every score change lists its events', 'Consultation-page visits count once Analytics is linked']
        },
        handoff: {
          cards: [
            { lane: 'sys', title: 'Hand off at 80+ or on request', body: '8-field summary for the advisor', req: ['REQ-06'] },
            { lane: 'dst', title: 'Salesforce advisor queue', body: 'Not connected back in the POC', tone: 'system' }
          ],
          does: 'Leads at 80+, or anyone asking for a consultation, go to the advisor queue with an 8-field summary.',
          reads: ['consult.PHONE_NUMBER', 'consult.FACE_TO_FACE', 'consult.MEMO', 'seminar.USER_LAST_NAME_KANJI'],
          writes: ['lead.phone', 'lead.name_kanji', 'advisor_handoff.face_to_face', 'advisor_handoff.consultation_notes'],
          rules: ['Priority 80+ or a consultation request', 'Within 5 minutes, with all 8 fields']
        },
        match: {
          cards: [{ lane: 'sys', title: 'Match to an existing lead', body: 'By email, before any follow-up', req: ['REQ-03'] }],
          does: 'A new inquiry is matched to a lead we already have, so nobody is followed up twice.',
          reads: ['seminar.EMAIL', 'quote.MAIL_ID'], writes: ['lead.email'], rules: ['Same email = one lead']
        }
      },
      everyStep: 'Every send, hold and handoff is logged with its rule and version (REQ-08).'
    },
    whatToCheck: {
      mapping: ['Each line ends at the field you expect.', 'Personal data (lock icon) only goes where it is needed.', 'The conflict and everything under "Not mapped yet" are resolved.'],
      model: ['Every field has a source, a rule or a clear reason.', 'Personal data is limited to what advisors need.', 'Each data protection item is confirmed with Compliance.']
    },
    revision: {
      added: [{ entity: 'advisor_handoff', after: 'face_to_face', field: f('preferred_time', 'Preferred call time', 'text', { prov: 'consult.PREF' }) }],
      changed: [{ entity: 'lead', field: 'age_band', before: 'Age band: 20s, 30s, 40s, 50s+', after: 'Age band: under 30, 30–39, 40–49, 50+' }],
      note: 'Added the preferred call time to the advisor handoff and spelled out the age bands.'
    },
    approvesUnlock: 'Design unlocks: AIAE drafts the architecture and a clickable prototype from this data design.'
  });

  /* ================================================================ India library (HERO_SPEC §12) */
  AIAE.defineContent('in-common', 'data', {
    sources: [
      { id: 'src-web', node: 'web', name: 'Web / campaign lead forms', system: 'Web lead forms', table: 'Lead form submissions', icon: 'globe', direction: 'in', owner: 'p-arjun', status: 'schema-from-file', fieldCount: 10, cite: cite('doc-in-schema', 'Lead form field list'),
        discovery: { exists: d('yes', 'Web forms'), access: d('yes', 'Sample export'), sample: d('yes', '400 sample rows'), consent: d('partly', 'One flag for all channels'), linked: d('yes', 'lead_id') } },
      { id: 'src-prefs', node: 'prefs', name: 'Consent & contact preferences', system: 'Consent store', table: 'Per-channel preferences', icon: 'shield-check', direction: 'in', owner: 'p-arjun', status: 'described', fieldCount: 3, cite: cite('doc-in-consent', 'Consent policy'),
        discovery: { exists: d('yes', 'Consent store'), access: d('pending', 'Access requested'), sample: d('yes', 'Sample rows'), consent: d('yes', 'Per channel'), linked: d('yes', 'lead_id') } },
      { id: 'src-campaign', node: 'campaign', name: 'Adobe Campaign', system: 'Adobe Campaign', table: 'Email tracking logs', icon: 'mail', direction: 'in', owner: 'p-kavya', status: 'described', fieldCount: 3, cite: cite('doc-in-brd', 'India BRD'),
        discovery: { exists: d('yes', 'Adobe Campaign'), access: d('yes', 'Test workspace'), sample: d('yes', 'Sample events'), consent: d('na'), linked: d('yes', 'By email') } },
      { id: 'src-messaging', node: 'messaging', name: 'SMS / WhatsApp provider', system: 'Messaging provider', table: 'Delivery receipts and replies', icon: 'sms', direction: 'in', owner: 'p-kavya', status: 'described', fieldCount: 2, cite: cite('doc-in-brd', 'India BRD'),
        gap: 'Provider confirmed in discovery. WhatsApp uses template messages only.',
        discovery: { exists: d('yes', 'Provider named'), access: d('pending', 'Confirm in discovery'), sample: d('no', 'No sample yet'), consent: d('na'), linked: d('yes', 'phone_e164') } },
      { id: 'src-salesforce', node: null, name: 'Sales destination', system: 'Salesforce', table: 'Sales / consultation queue', icon: 'hand-off', direction: 'out', owner: 'p-ananya', status: 'not-connected', fieldCount: 8, fieldLabel: 'handoff fields', cite: cite('doc-in-brd', 'India BRD'),
        gap: 'Handoff destination. Confirm the queue in discovery.',
        discovery: { exists: d('yes', 'Salesforce'), access: d('no', 'Not connected yet'), sample: d('no', 'Not needed'), consent: d('na'), linked: d('partly', 'lead_id in the handoff') } }
    ],
    discoveryFacts: [
      { tone: 'warning', icon: 'shield', title: 'Forms carry one consent flag for every channel', body: 'consent_active doesn’t say which channels a lead agreed to. The consent store keeps it per channel.' },
      { tone: 'warning', icon: 'sms', title: 'WhatsApp opt-in has no source yet', body: 'No form or store records consent for WhatsApp template messages.' },
      { tone: 'info', icon: 'hand-off', title: 'Sales destination to confirm', body: 'The sales queue for handoffs is confirmed during India discovery.' }
    ],
    knownSystems: ['Web lead forms', 'Adobe Campaign', 'SMS provider', 'WhatsApp provider', 'Salesforce', 'CSV export', 'Other'],
    map: {
      total: 18,
      nodes: [
        { id: 'web', source: 'src-web', title: 'Web / campaign lead forms', subtitle: 'Web lead forms · submissions', icon: 'globe', fields: [
          f('lead_id', 'Lead ID', 'id', { samples: ['IN-L-20931', 'IN-L-20944', 'IN-L-20957'] }),
          f('full_name', 'Full name', 'text', { pii: true, samples: ['Ananya Rao', 'Rahul Verma', 'Meera Pillai'] }),
          f('email', 'Email', 'email', { pii: true, samples: ['ananya.rao@example.in', 'rahul.v@example.in', 'meera.p@example.in'] }),
          f('phone_e164', 'Phone (E.164)', 'phone', { pii: true, samples: ['98201 23456', '+91 99876 54321', '9123456780'] }),
          f('source', 'Campaign source', 'code', { samples: ['term-search', 'health-social', 'term-search'] }),
          f('product_interest', 'Product interest', 'code', { samples: ['Term life', 'Health', 'Term life'] }),
          f('survey_life_event', 'Life event', 'code', { samples: ['new job', 'marriage', 'none'] }),
          f('consent_active', 'Consent (one flag)', 'bool', { samples: ['true', 'true', 'false'] }),
          f('consent_timestamp', 'Consent time', 'time', { samples: ['2026-09-12 11:05', '2026-09-13 18:40', '2026-09-14 09:12'] }),
          f('channel_pref', 'Preferred channel', 'code', { samples: ['WhatsApp', 'Email', 'SMS'] })
        ] },
        { id: 'prefs', source: 'src-prefs', title: 'Consent & contact preferences', subtitle: 'Consent store · per channel', icon: 'shield-check', fields: [
          f('consent_status', 'Consent per channel', 'code', { samples: ['email:yes sms:no', 'email:yes sms:yes', 'email:no sms:no'] }),
          f('dnd_flag', 'Do not contact', 'bool', { samples: ['false', 'false', 'true'] }),
          f('updated_at', 'Last updated', 'time', { samples: ['2026-09-20 10:00', '2026-09-21 14:30', '2026-09-22 08:45'] })
        ] },
        { id: 'campaign', source: 'src-campaign', title: 'Adobe Campaign', subtitle: 'Adobe Campaign · tracking logs', icon: 'mail', fields: [
          f('open_time', 'Email opened', 'time', { samples: ['2026-09-17 12:04', '2026-09-17 19:32', ''] }),
          f('click_url', 'Link clicked', 'url', { samples: ['/term-plans', '/health-cover', ''] }),
          f('unsubscribe', 'Unsubscribed', 'time', { samples: ['', '2026-09-20 09:15', ''] })
        ] },
        { id: 'messaging', source: 'src-messaging', title: 'SMS / WhatsApp provider', subtitle: 'Provider · receipts and replies', icon: 'sms', fields: [
          f('delivery_status', 'Delivery status', 'code', { samples: ['delivered', 'failed', 'delivered'] }),
          f('reply_keyword', 'Reply keyword', 'text', { samples: ['', 'STOP', 'YES'] })
        ] }
      ],
      transforms: [
        { id: 'T-PHONE', title: 'Normalise phone to E.164', rule: 'Add +91 and remove spaces', kind: 'normalise', req: 'REQ-01' },
        { id: 'T-IDENTITY', title: 'Match identity', rule: 'Same phone or email = one lead', kind: 'dedupe', req: 'REQ-01' },
        { id: 'T-CONSENT', title: 'Consent per channel', rule: 'Consent and do-not-contact checked per channel', kind: 'consent-gate', req: 'REQ-02' },
        { id: 'T-SEGMENT', title: 'Segment by journey', rule: 'Survey answers + age → 1 journey', kind: 'derive', req: 'REQ-03' },
        { id: 'T-PRIORITY', title: 'Priority rules', rule: 'Opens, clicks and replies raise the score', kind: 'priority', req: 'REQ-05' },
        { id: 'T-CAMPAIGN', title: 'Map campaign source', rule: 'Source code → campaign', kind: 'map-code', req: 'REQ-01' }
      ],
      targetOrder: ['lead', 'consent', 'journey_assignment', 'message_event', 'priority_score', 'campaign'],
      mappings: [
        { id: 'MAP-LEAD-ID', from: 'web.lead_id', via: [], to: 'lead.lead_id', status: 'confirmed', confidence: 99, usedIn: ['capture'], rationale: 'Same name in the form field list.', samples: [['IN-L-20931', 'IN-L-20931'], ['IN-L-20944', 'IN-L-20944'], ['IN-L-20957', 'IN-L-20957']] },
        { id: 'MAP-NAME', from: 'web.full_name', via: [], to: 'lead.full_name', status: 'confirmed', confidence: 98, usedIn: ['handoff'], rationale: 'Same name in the form field list.', samples: [['Ananya Rao', 'Ananya Rao'], ['Rahul Verma', 'Rahul Verma'], ['Meera Pillai', 'Meera Pillai']], rule: 'Names are personal data: masked in campaign reports.' },
        { id: 'MAP-EMAIL', from: 'web.email', via: ['T-IDENTITY'], to: 'lead.email', status: 'confirmed', confidence: 98, usedIn: ['capture'], rationale: 'One of the two identity keys (REQ-01).', samples: [['ananya.rao@example.in', 'ananya.rao@example.in'], ['rahul.v@example.in', 'rahul.v@example.in'], ['meera.p@example.in', 'meera.p@example.in']] },
        { id: 'MAP-PHONE', from: 'web.phone_e164', via: ['T-PHONE'], to: 'lead.phone_e164', status: 'suggested', confidence: 96, usedIn: ['capture', 'handoff'], rationale: 'Mixed formats in the sample; normalising gives one key.', samples: [['98201 23456', '+919820123456'], ['+91 99876 54321', '+919987654321'], ['9123456780', '+919123456780']], rule: 'Phone is personal data: only sales sees it.' },
        { id: 'MAP-SOURCE', from: 'web.source', via: ['T-CAMPAIGN'], to: 'campaign.source_code', status: 'suggested', confidence: 93, usedIn: ['capture'], rationale: 'Values match campaign names in the BRD.', samples: [['term-search', 'Term life search'], ['health-social', 'Health social'], ['term-search', 'Term life search']] },
        { id: 'MAP-PRODUCT', from: 'web.product_interest', via: [], to: 'lead.product_interest', status: 'suggested', confidence: 91, usedIn: ['handoff'], rationale: 'Same values as the product list.', samples: [['Term life', 'Term life'], ['Health', 'Medical / health insurance'], ['Term life', 'Term life']] },
        { id: 'MAP-LIFE', from: 'web.survey_life_event', via: ['T-SEGMENT'], to: 'journey_assignment.life_event', status: 'suggested', confidence: 94, usedIn: ['routing'], rationale: 'Used by the journey rules.', samples: [['new job', 'Young professional'], ['marriage', 'Life event'], ['none', 'Default journey']] },
        { id: 'MAP-CONSENT', from: 'web.consent_active', via: ['T-CONSENT'], to: 'consent.sms_consent', status: 'conflict', confidence: 0, usedIn: ['consent'],
          issue: 'consent_active is one flag for every channel, but the consent store records SMS consent per channel. Both feed Consent · SMS consent.', rationale: 'Two sources, one field, different meaning.', conflictWith: 'MAP-PREFS',
          samples: [['Ananya Rao · form true, store sms:no', 'No SMS'], ['Rahul Verma · form true, store sms:yes', 'SMS allowed'], ['Meera Pillai · form false', 'No SMS']],
          codes: [['true (form)', 'Only if the store agrees'], ['false (form)', 'No'], ['sms:yes (store)', 'Yes'], ['sms:no (store)', 'No']],
          precedence: [
            { value: 'store', label: 'Consent store wins', help: 'Recommended. It records consent per channel.' },
            { value: 'recent', label: 'Most recent wins', help: 'Uses whichever was updated last.' },
            { value: 'form', label: 'Form wins', help: 'Treats the form flag as consent for every channel.' }
          ], rule: 'Per-channel consent: confirm with Compliance.' },
        { id: 'MAP-CTIME', from: 'web.consent_timestamp', via: [], to: 'consent.recorded_at', status: 'suggested', confidence: 88, usedIn: ['consent'], rationale: 'Consent is given on the form.', samples: [['2026-09-12 11:05', '2026-09-12 11:05 IST'], ['2026-09-13 18:40', '2026-09-13 18:40 IST'], ['2026-09-14 09:12', '2026-09-14 09:12 IST']] },
        { id: 'MAP-CHPREF', from: 'web.channel_pref', via: [], to: 'lead.preferred_channel', status: 'suggested', confidence: 90, usedIn: ['nurture'], rationale: 'Same values as the channel list.', samples: [['WhatsApp', 'WhatsApp'], ['Email', 'Email'], ['SMS', 'SMS']] },
        { id: 'MAP-PREFS', from: 'prefs.consent_status', via: ['T-CONSENT'], to: 'consent.email_consent', status: 'confirmed', confidence: 97, usedIn: ['consent'], rationale: 'Per-channel consent from the consent store.', samples: [['email:yes sms:no', 'Email allowed'], ['email:yes sms:yes', 'Email allowed'], ['email:no sms:no', 'No email']] },
        { id: 'MAP-DND', from: 'prefs.dnd_flag', via: ['T-CONSENT'], to: 'consent.dnd', status: 'confirmed', confidence: 98, usedIn: ['consent'], rationale: 'Do-not-contact is checked before every message (REQ-02).', samples: [['false', 'Can contact'], ['false', 'Can contact'], ['true', 'Do not contact']] },
        { id: 'MAP-OPEN', from: 'campaign.open_time', via: [], to: 'message_event.opened_at', status: 'confirmed', confidence: 99, usedIn: ['nurture'], rationale: 'Adobe Campaign tracking log.', samples: [['2026-09-17 12:04', '2026-09-17 12:04 IST'], ['2026-09-17 19:32', '2026-09-17 19:32 IST'], ['', 'Not opened']] },
        { id: 'MAP-OPEN-S', from: 'campaign.open_time', via: ['T-PRIORITY'], to: 'priority_score.opens', status: 'confirmed', confidence: 95, usedIn: ['priority'], secondary: true, rationale: 'Opens are a priority score input (REQ-05).', samples: [['3 opens', '+6 points'], ['1 open', '+2 points'], ['0 opens', 'No change']] },
        { id: 'MAP-CLICK', from: 'campaign.click_url', via: [], to: 'message_event.clicked_url', status: 'confirmed', confidence: 99, usedIn: ['nurture'], rationale: 'Adobe Campaign tracking log.', samples: [['/term-plans', '/term-plans'], ['/health-cover', '/health-cover'], ['', 'No click']] },
        { id: 'MAP-CLICK-S', from: 'campaign.click_url', via: ['T-PRIORITY'], to: 'priority_score.clicks', status: 'confirmed', confidence: 95, usedIn: ['priority'], secondary: true, rationale: 'Clicks are a priority score input (REQ-05).', samples: [['/term-plans', '+20 points'], ['/health-cover', '+10 points'], ['', 'No change']] },
        { id: 'MAP-UNSUB', from: 'campaign.unsubscribe', via: ['T-CONSENT'], to: 'consent.withdrawn_at', status: 'suggested', confidence: 87, usedIn: ['consent'], rationale: 'An email unsubscribe withdraws email consent.', samples: [['', 'Not withdrawn'], ['2026-09-20 09:15', 'Withdrawn 2026-09-20 09:15 IST'], ['', 'Not withdrawn']] },
        { id: 'MAP-DELIVERY', from: 'messaging.delivery_status', via: [], to: 'message_event.delivery_status', status: 'suggested', confidence: 92, usedIn: ['nurture'], rationale: 'Provider delivery receipts.', samples: [['delivered', 'Delivered'], ['failed', 'Failed'], ['delivered', 'Delivered']] }
      ],
      unmapped: [
        { field: 'prefs.updated_at', suggest: 'consent.recorded_at', confidence: 61, why: 'Both this and consent_timestamp could be the consent time. Pick one or mark it not needed.' },
        { field: 'messaging.reply_keyword', suggest: 'consent.withdrawn_at', confidence: 58, why: 'A STOP reply may withdraw consent. The open question on REQ-02 decides which channels it covers.' }
      ],
      required: [
        { field: 'consent.whatsapp_template_consent', req: 'REQ-02', why: 'No form or store records consent for WhatsApp template messages.', ruleLabel: 'Apply REQ-02: no consent, no WhatsApp message', ruleResult: 'Rule: no consent, no WhatsApp message (REQ-02)', ask: 'Where does consent for WhatsApp template messages come from?' }
      ]
    },
    entities: [
      { id: 'lead', title: 'Lead', icon: 'user', col: 1, fields: [
        f('lead_id', 'Lead ID', 'id', { pk: true }), f('full_name', 'Full name', 'text', { pii: true }), f('email', 'Email', 'email', { pii: true }),
        f('phone_e164', 'Phone (E.164)', 'phone', { pii: true, required: true }), f('product_interest', 'Product interest', 'code'), f('preferred_channel', 'Preferred channel', 'code'),
        f('language', 'Language', 'code', { prov: 'derived', provNote: 'Preferred language (REQ-06)' }), f('source_code', 'Campaign', 'code', { fk: 'campaign.source_code', prov: 'web.source' }), f('created_at', 'Created', 'time', { prov: 'system' })
      ] },
      { id: 'consent', title: 'Consent', icon: 'shield-check', col: 2, fields: [
        f('consent_id', 'Consent ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }),
        f('email_consent', 'Email consent', 'bool', { required: true }), f('sms_consent', 'SMS consent', 'bool', { required: true }), f('whatsapp_template_consent', 'WhatsApp consent', 'bool', { required: true }),
        f('dnd', 'Do not contact', 'bool', { required: true }), f('recorded_at', 'Recorded', 'time'), f('withdrawn_at', 'Withdrawn', 'time')
      ] },
      { id: 'journey_assignment', title: 'Journey assignment', icon: 'route', col: 2, fields: [
        f('assignment_id', 'Assignment ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }),
        f('journey', 'Journey', 'code', { prov: 'derived', provNote: 'Segment by journey (REQ-03)' }), f('life_event', 'Life event', 'code')
      ] },
      { id: 'message_event', title: 'Message event', icon: 'message', col: 2, fields: [
        f('event_id', 'Event ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }), f('channel', 'Channel', 'code', { prov: 'system' }),
        f('opened_at', 'Opened', 'time'), f('clicked_url', 'Link clicked', 'url'), f('delivery_status', 'Delivery status', 'code')
      ] },
      { id: 'priority_score', title: 'Priority score', icon: 'target', col: 0, fields: [
        f('score_id', 'Score ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }), f('score', 'Score', 'int', { prov: 'derived', provNote: 'Priority rules (REQ-05)' }),
        f('opens', 'Opens', 'int'), f('clicks', 'Clicks', 'int'), f('reasons', 'Reasons', 'text', { prov: 'derived', provNote: 'Every change lists its events' })
      ] },
      { id: 'sales_handoff', title: 'Sales handoff', icon: 'hand-off', col: 0, fields: [
        f('handoff_id', 'Handoff ID', 'id', { pk: true, prov: 'system' }), f('lead_id', 'Lead', 'id', { fk: 'lead.lead_id', prov: 'system' }),
        f('summary', 'Handoff summary', 'text', { prov: 'derived', provNote: 'Built from the lead and score' }), f('destination', 'Sales destination', 'text', { prov: 'system' }), f('sent_at', 'Sent', 'time', { prov: 'system' })
      ] },
      { id: 'campaign', title: 'Campaign', icon: 'megaphone', col: 0, fields: [
        f('source_code', 'Source code', 'code', { pk: true }), f('name', 'Campaign name', 'text', { prov: 'ref', provNote: 'Campaign list in the BRD' })
      ] }
    ],
    relations: [
      { from: 'lead.source_code', to: 'campaign.source_code', card: 'many-one', label: 'One campaign brings in many leads' },
      { from: 'consent.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead has a consent record per channel' },
      { from: 'journey_assignment.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead has one current journey, with its history' },
      { from: 'message_event.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead has many message events' },
      { from: 'priority_score.lead_id', to: 'lead.lead_id', card: 'zero-one', label: 'One lead has at most one current priority score' },
      { from: 'sales_handoff.lead_id', to: 'lead.lead_id', card: 'many-one', label: 'One lead can be handed to sales more than once' }
    ],
    protection: [
      { id: 'PR-1', title: 'India data protection rules', detail: 'Personal data is handled under India data protection rules (DPDP Act 2023). Sample reference.', icon: 'shield' },
      { id: 'PR-2', title: 'Data stays in the India instance', detail: 'Lead records are stored and processed only in the India AIAE instance.', icon: 'globe' },
      { id: 'PR-3', title: 'Consent recorded per channel', detail: 'Email, SMS and WhatsApp consent are stored separately, with the time each was given.', icon: 'shield-check' },
      { id: 'PR-4', title: 'Retention', detail: 'Lead and consent records are kept for 3 years after the last activity (proposed).', icon: 'clock' },
      { id: 'PR-5', title: 'Masking in reports', detail: 'Names, emails and phone numbers are masked in campaign reports.', icon: 'eye-off' },
      { id: 'PR-6', title: 'Who sees phone numbers', detail: 'Only the assigned sales person and the system team see phone numbers.', icon: 'users' }
    ],
    complianceNote: 'Sample references. Confirm each item with Compliance (Sanjay Kulkarni) before the pilot.',
    flow: {
      lanes: [{ id: 'src', label: 'Sources' }, { id: 'sys', label: 'Lead management system' }, { id: 'dst', label: 'Destinations' }],
      stages: {
        capture: {
          cards: [{ lane: 'src', title: 'Web / campaign lead forms', body: 'Form submissions', tone: 'data' }, { lane: 'sys', title: 'Capture the lead', body: 'Phone normalised to E.164 (+91)', req: ['REQ-01'] }],
          does: 'Every form submission becomes a lead with a normalised phone number.',
          reads: ['web.lead_id', 'web.full_name', 'web.phone_e164', 'web.source'], writes: ['lead.lead_id', 'lead.full_name', 'lead.phone_e164', 'campaign.source_code'], rules: ['Phone numbers are stored in E.164 (+91)']
        },
        match: {
          cards: [{ lane: 'sys', title: 'Check for duplicates', body: 'Same phone or email = one lead', req: ['REQ-01'] }],
          does: 'Leads with the same phone number or email are kept once.',
          reads: ['web.email', 'web.phone_e164'], writes: ['lead.email'], rules: ['Same phone or email = one lead']
        },
        consent: {
          cards: [{ lane: 'src', title: 'Consent & contact preferences', body: 'Per channel · do-not-contact', tone: 'data' }, { lane: 'sys', title: 'Consent for this channel?', body: 'Yes → continue · No or do-not-contact → no message', tone: 'decision', req: ['REQ-02'] }],
          does: 'Consent and the do-not-contact list are checked per channel before every message.',
          reads: ['web.consent_active', 'prefs.consent_status', 'prefs.dnd_flag', 'campaign.unsubscribe'], writes: ['consent.email_consent', 'consent.sms_consent', 'consent.dnd', 'consent.withdrawn_at'],
          rules: ['No contact without consent for that channel', 'Do-not-contact checked before every message'], edgeLabel: 'Consent given'
        },
        routing: {
          cards: [{ lane: 'sys', title: 'Segment by journey', body: 'Survey answers and age', req: ['REQ-03'] }],
          does: 'Each lead joins one journey based on survey answers and age.',
          reads: ['web.survey_life_event'], writes: ['journey_assignment.life_event'], rules: ['Each lead lands in exactly one journey']
        },
        nurture: {
          cards: [
            { lane: 'sys', title: 'Send approved messages', body: '09:00–21:00 IST (proposed) · up to 3 follow-ups', req: ['REQ-04', 'REQ-06'] },
            { lane: 'dst', title: 'Adobe Campaign', body: 'Email', tone: 'system' },
            { lane: 'dst', title: 'SMS / WhatsApp provider', body: 'Template messages only', tone: 'system' }
          ],
          does: 'Approved templates go out in the lead’s language, inside the contact window.',
          reads: ['web.channel_pref', 'campaign.open_time', 'campaign.click_url', 'messaging.delivery_status'], writes: ['lead.preferred_channel', 'message_event.opened_at', 'message_event.clicked_url', 'message_event.delivery_status'],
          rules: ['Contact window 09:00–21:00 IST (proposed)', 'At most 3 follow-ups', 'WhatsApp: template messages only']
        },
        priority: {
          cards: [{ lane: 'sys', title: 'Update the priority score', body: 'Rule-based; every change is explained', req: ['REQ-05'] }],
          does: 'Opens, clicks and replies raise the priority score (rule-based).',
          reads: ['campaign.open_time', 'campaign.click_url'], writes: ['priority_score.opens', 'priority_score.clicks'], rules: ['Every score change lists its events']
        },
        handoff: {
          cards: [{ lane: 'sys', title: 'Hand off to sales at 80+', body: 'Summary with the score reasons', req: ['REQ-05'] }, { lane: 'dst', title: 'Sales destination', body: 'Confirm in discovery', tone: 'system' }],
          does: 'Leads at 80+ go to sales with a summary and the reasons for their score.',
          reads: ['web.product_interest', 'web.full_name'], writes: ['lead.product_interest'], rules: ['Priority 80+ goes to sales the same day']
        }
      },
      everyStep: 'Every message, hold and handoff is logged with its rule and version.'
    },
    whatToCheck: {
      mapping: ['Each line ends at the field you expect.', 'Consent lands per channel, including WhatsApp.', 'The conflict and everything under "Not mapped yet" are resolved.'],
      model: ['Every field has a source, a rule or a clear reason.', 'Consent is stored per channel with its time.', 'Each data protection item is confirmed with Compliance.']
    },
    revision: {
      added: [{ entity: 'sales_handoff', after: 'summary', field: f('preferred_language', 'Preferred language', 'code', { prov: 'derived', provNote: 'Preferred language (REQ-06)' }) }],
      changed: [{ entity: 'consent', field: 'recorded_at', before: 'Recorded: one time for all channels', after: 'Recorded: a time per channel' }],
      note: 'Added the preferred language to the sales handoff and recorded consent time per channel.'
    },
    approvesUnlock: 'Design unlocks: AIAE drafts the architecture and a clickable prototype from this data design.'
  });

  /* ================================================================ model helpers (pure; no DOM) */
  var TYPE_GROUP = { text: 'text', email: 'text', phone: 'text', url: 'text', code: 'text', id: 'text', time: 'time', date: 'time', bool: 'bool', int: 'num' };
  function lib(sys) { return AIAE.content(sys, 'data'); }
  function freshSlice() { return { sources: {}, sourceRecords: {}, added: [], matched: false, map: {}, extra: [], notNeeded: {}, required: {}, protection: {}, revision: null }; }
  function st(sys) {
    if (!sys.data || typeof sys.data !== 'object' || !sys.data.map) sys.data = Object.assign(freshSlice(), sys.data || {});
    ['sources', 'sourceRecords', 'map', 'notNeeded', 'required', 'protection'].forEach(function (k) { if (!sys.data[k] || typeof sys.data[k] !== 'object') sys.data[k] = {}; });
    if (!Array.isArray(sys.data.added)) sys.data.added = [];
    if (!Array.isArray(sys.data.extra)) sys.data.extra = [];
    return sys.data;
  }
  function allSources(sys) { return (lib(sys).sources || []).concat((sys.data && sys.data.added) || []); }
  function sourceList(sys) { var ids=sys.data && sys.data.selectedSourceIds;return allSources(sys).filter(function(src){return !Array.isArray(ids)||ids.indexOf(src.id)!==-1;}); }
  function sourceDef(sys, id) { return allSources(sys).filter(function (s) { return s.id === id; })[0] || null; }
  function approvedInput(sys, src) {
    var RM = AIAE.requirementsModel, list = RM && RM.sourceChoices ? RM.sourceChoices(sys) : [];
    return list.filter(function (s) { return src && src.cite && s.docId && s.docId === src.cite.docId; })[0] || null;
  }
  function documentedFields(sys, src) {
    var node = src && src.node && nodeOf(lib(sys), src.node);
    return node ? (node.fields || []).map(function (f) { return { name:f.id, type:f.type || 'text', meaning:f.label || '', evidence:'documented reference', required:true }; }) : [];
  }
  function sourceRecord(sys, id) {
    var src = sourceDef(sys, id); if (!src) return null;
    var saved = sys.data && sys.data.sourceRecords && sys.data.sourceRecords[id]; if (saved) return saved;
    var input = approvedInput(sys, src);
    return { id:id, projectId:sys.id, version:0, name:src.name, system:src.system, table:src.table || '', direction:src.direction || 'in', sourceRef:input && input.id || null, sourceVersion:input && input.version || null,
      ownerId:null, permittedUse:null, permissionNote:'', provenance:src.added ? 'manual description' : 'documented reference', fields:src.added ? [] : documentedFields(sys,src),
      preview:[], file:null, pending:null, review:null, history:[] };
  }
  function knownActor(sys, id) { var p = id && AIAE.person(id), roles = p && p.roles && p.roles[sys.workspaceId] || []; return !!(p && (AIAE.prototypeApprovalsOpen || roles.length && !(roles.length === 1 && roles[0] === 'viewer'))); }
  function validFields(fields, complete) {
    if (!Array.isArray(fields) || !fields.length) return false;
    var names = {};
    return fields.every(function (f) {
      if (!f || typeof f.name !== 'string' || typeof f.type !== 'string' || typeof f.meaning !== 'string' || !f.name.trim() || !f.type.trim() || (complete && !f.meaning.trim())) return false;
      var name = f.name.trim().toLowerCase();
      if (names[name]) return false;
      names[name] = true;
      return true;
    });
  }
  function recordSourceVersion(sys, by) {
    var data = st(sys), history = data.sourceVersions || (data.sourceVersions = U.clone(data.sourceApprovals || []));
    var selected = sourceList(sys).map(function (source) { return source.id; });
    var rows = allSources(sys).map(function (source) {
      var row = sourceRecord(sys,source.id);
      return {id:row.id,version:row.version,name:row.name,system:row.system,table:row.table,fields:U.clone(row.fields || [])};
    });
    var last = history.at(-1);
    function signature(sources, ids) { return JSON.stringify([sources.map(function (row) { return [row.id,row.version]; }),ids]); }
    if (!last || signature(last.sources,last.selectedSourceIds) !== signature(rows,selected)) {
      history.push({number:(last?.number || 0)+1,at:Date.now(),by:by,selectedSourceIds:selected,sources:rows});
    }
  }
  function saveSource(sys, id, patch, by, expectedVersion, expectedProject) {
    if (!knownActor(sys, by)) return { ok:false, reason:'Select a known project reviewer.' };
    if (expectedProject !== sys.id) return {ok:false,reason:'This source editor belongs to another project.'};
    var prior = sourceRecord(sys,id); if (!prior || prior.projectId !== sys.id) return { ok:false, reason:'Source is not in this project.' };
    if (expectedVersion !== undefined && Number(expectedVersion) !== prior.version) return {ok:false,reason:'The source changed. Review its current version before saving.'};
    var RM=AIAE.requirementsModel, choices=RM && RM.sourceChoices ? RM.sourceChoices(sys) : [];
    if (patch.sourceRef && patch.sourceRef !== 'manual' && !choices.some(function (choice) { return choice.id===patch.sourceRef && choice.eligible; })) return {ok:false,reason:'Choose a current permitted Context source.'};
    if (patch.ownerId && !knownActor(sys,patch.ownerId)) return {ok:false,reason:'Choose a known project owner.'};
    if (patch.pending && patch.pending.ownerId && !knownActor(sys,patch.pending.ownerId)) return {ok:false,reason:'Choose a known pending-input owner.'};
    if (patch.permittedUse && patch.permittedUse !== 'contract-only' && patch.permittedUse !== 'synthetic-sample') return {ok:false,reason:'Choose a supported permitted use.'};
    if (Object.prototype.hasOwnProperty.call(patch,'fields') && (!Array.isArray(patch.fields) || (patch.fields.length && !validFields(patch.fields)))) return {ok:false,reason:'Record unique fields with name, type and meaning.'};
    var s = st(sys), next = U.clone(prior), old = U.clone(prior); delete old.history;
    next.history = (prior.history || []).concat([old]);
    ['name','system','table','direction','sourceRef','sourceVersion','ownerId','permittedUse','permissionNote','provenance','fields','preview','file','pending'].forEach(function (key) { if (Object.prototype.hasOwnProperty.call(patch,key)) next[key] = U.clone(patch[key]); });
    next.version = prior.version + 1; next.updatedAt = Date.now(); next.updatedBy = by; next.review = null;
    recordSourceVersion(sys,by);
    s.sourceRecords[id] = next; s.sources[id] = { status:'found', at:next.updatedAt }; s.matched = false; sync(sys);
    recordSourceVersion(sys,by);
    return { ok:true, record:next };
  }
  function sourceReasons(sys, id) {
    var rec = sourceRecord(sys,id), out = [];
    if (!rec) return ['Source is not in this project.'];
    if (AIAE.prototypeApprovalsOpen) return out;
    if (rec.sourceRef && rec.sourceRef !== 'manual') {
      var RM=AIAE.requirementsModel, choice=RM && RM.sourceChoices && RM.sourceChoices(sys).filter(function (s) { return s.id===rec.sourceRef; })[0];
      if (!choice || !choice.eligible) out.push('Linked Context source is held or no longer permitted.');
      else if (rec.sourceVersion && choice.version && rec.sourceVersion!==choice.version) out.push('Linked source version changed; review this record again.');
    }
    if (rec.file && rec.permittedUse !== 'synthetic-sample') out.push('Supplied local files require explicit permitted synthetic or non-production use.');
    if (!AIAE.prototypeApprovalsOpen) {
    if (!rec.ownerId || !knownActor(sys,rec.ownerId)) out.push('Record a known project owner.');
    if ((rec.permittedUse !== 'contract-only' && rec.permittedUse !== 'synthetic-sample') || typeof rec.permissionNote !== 'string' || !rec.permissionNote.trim()) out.push('Record permitted use and its basis.');
    if (!validFields(rec.fields,true)) out.push('Record unique fields with name, type and meaning.');
    if (rec.file && rec.file.kind === 'received' && (!Array.isArray(rec.fields) || !rec.fields.length)) out.push('Workbook received; define its fields manually before review.');
    if (rec.provenance === 'documented reference' && !rec.sourceRef) out.push('Link the approved document source.');
    if ((!rec.sourceVersion || !rec.sourceRef) && (!rec.pending || !knownActor(sys,rec.pending.ownerId) || !rec.pending.action)) out.push('Record a pending owner and action for missing source metadata.');
    }
    return out;
  }
  function currentSourceReview(sys,id) { var rec=sourceRecord(sys,id); return !!(rec && rec.projectId===sys.id && rec.review && rec.review.version===rec.version && knownActor(sys,rec.review.by) && rec.review.at && !sourceReasons(sys,id).length); }
  function sourceReadiness(sys, beforeReview) {
    var out=[], RM=AIAE.requirementsModel;
    if (!AIAE.preview && (!RM || !RM.currentRequirementsApproval || !RM.currentRequirementsApproval(sys))) out.push('Approve the current Requirements before Data sources.');
    if (!sourceList(sys).length) out.push('Add at least one source record before mapping.');
    sourceList(sys).forEach(function (src) { var reasons=sourceReasons(sys,src.id); reasons.forEach(function (reason) { out.push(src.name + ': ' + reason); }); if (!beforeReview && !reasons.length && !currentSourceReview(sys,src.id)) out.push(src.name + ': review and confirm this version.'); });
    return out;
  }
  function splitRef(ref) { var i = String(ref).indexOf('.'); return { node: String(ref).slice(0, i), field: String(ref).slice(i + 1) }; }
  function nodeOf(c, id) { return ((c.map && c.map.nodes) || []).filter(function (n) { return n.id === id; })[0] || null; }
  function entityOf(c, id) { return (c.entities || []).filter(function (e) { return e.id === id; })[0] || null; }
  function sourceField(c, ref) { var r = splitRef(ref); var n = nodeOf(c, r.node); return n ? (n.fields || []).filter(function (x) { return x.id === r.field; })[0] || null : null; }
  function targetField(c, ref) { var r = splitRef(ref); var e = entityOf(c, r.node); return e ? (e.fields || []).filter(function (x) { return x.id === r.field; })[0] || null : null; }
  function transformOf(c, id) { return ((c.map && c.map.transforms) || []).filter(function (t) { return t.id === id; })[0] || null; }
  function compatible(c, fromRef, toRef) {
    var a = sourceField(c, fromRef), b = targetField(c, toRef);
    if (!a || !b) return false;
    return (TYPE_GROUP[a.type] || a.type) === (TYPE_GROUP[b.type] || b.type);
  }
  function scopeFields(c) {
    var out = [];
    ((c.map && c.map.nodes) || []).forEach(function (n) { if (n.outOfScope) return; (n.fields || []).forEach(function (x) { out.push(n.id + '.' + x.id); }); });
    return out;
  }
  /* Page 13: immutable, project-local mapping contracts. Reference libraries are proposals only. */
  function mappingStore(sys) { var s=st(sys); if (!s.mapping) s.mapping={versions:[],reviews:[]}; return s.mapping; }
  function mappingVersion(sys, id) { var m=sys.data && sys.data.mapping; return m && m.versions.filter(function(v){return v.id===(id || m.currentId);})[0] || null; }
  function mappingBasis(sys) {
    var r=sys.requirements || {}, g=sys.gates || {};
    var rv=(r.versions || []).slice(-1)[0];
    function approval(key){var gate=g[key] || {};return {version:gate.version,status:gate.status,signoffs:gate.signoffs,approvedBy:gate.approvedBy,approvedAt:gate.approvedAt};}
    return JSON.stringify({project:sys.id,requirements:[r.version,rv && rv.number,rv && rv.at],requirementsApproval:approval('requirements'),dataOwner:dataReviewer(sys),
      sources:sourceList(sys).map(function(src){var rec=U.clone(sourceRecord(sys,src.id));delete rec.history;delete rec.preview;return rec;}),targets:lib(sys).entities,required:lib(sys).map.required,transforms:lib(sys).map.transforms});
  }
  function fieldId(name) { return 'field-' + encodeURIComponent(name).replace(/\./g,'%2E'); }
  function currentMappingContent(sys) {
    var c=U.clone(lib(sys)), original=U.clone(c.map), proposals=[];
    c.sources=sourceList(sys).map(function(src){var rec=sourceRecord(sys,src.id);return Object.assign({},src,{name:rec.name,table:rec.table,system:rec.system});});
    c.map.nodes=sourceList(sys).map(function(src){
      var rec=sourceRecord(sys,src.id), old=nodeOf({map:original},src.node);
      var node={id:src.id,source:src.id,title:rec.name,subtitle:'Source Version '+rec.version+' · '+rec.provenance,icon:src.icon || 'database',fields:rec.fields.map(function(f){return {id:fieldId(f.name),label:f.name,type:f.type,required:!!f.required,meaning:f.meaning,sourceRecord:src.id,sourceVersion:rec.version,sourceField:f.name,sourceRef:rec.sourceRef,sourceOutput:rec.sourceVersion,permittedUse:rec.permittedUse};})};
      (original.mappings || []).forEach(function(m){var sp=splitRef(m.from); if(old && sp.node===old.id && rec.fields.some(function(f){return f.name===sp.field;})) proposals.push({id:m.id,from:src.id+'.'+fieldId(sp.field),to:m.to,via:m.via || [],status:m.status==='conflict' ? 'conflict' : 'suggested',origin:'reference',confidence:null,usedIn:m.usedIn || [],rationale:'Reference proposal; not reviewed or executed.',precedenceOptions:m.precedence || [],issue:m.issue || '',conflictWith:m.conflictWith || null,sourceRecord:src.id,sourceVersion:rec.version,sourceField:sp.field});});
      return node;
    });
    c.map.mappings=proposals;
    c.map.unmapped=[];
    c.map.required=[];
    c.entities.forEach(function(e){e.fields.forEach(function(f){var ref=e.id+'.'+f.id, old=(original.required || []).filter(function(r){return r.field===ref;})[0];if(f.required || old)c.map.required.push({field:ref,why:old ? old.why : 'Required target needs a reviewed source or explicit safe hold.',req:old && old.req});});});
    return c;
  }
  function mappingContent(sys, id) { var v=mappingVersion(sys,id); return v ? U.clone(v.content) : currentMappingContent(sys); }
  function mappingMaps(sys, id) { var v=mappingVersion(sys,id);return U.clone(v ? v.maps : currentMappingContent(sys).map.mappings); }
  function mappingOptions(sys) { var v=mappingVersion(sys), session=AIAE.store && AIAE.store.get().session;return {projectId:sys.id,version:v && v.id,basis:mappingBasis(sys),by:session && session.userId || null}; }
  function mappingGuard(sys, opts, allowStale, allowApproved) {
    opts=opts || {};var v=mappingVersion(sys);
    if (AIAE.preview || opts.projectId!==sys.id || !knownActor(sys,opts.by) || opts.by!==mappingOptions(sys).by) return 'A known project reviewer must act in this saved project.';
    if (opts.version!==(v && v.id) || opts.basis!==mappingBasis(sys)) return 'The mapping or inputs changed. Keep your edits and review the latest version.';
    if (!allowStale && (!v || v.basis!==mappingBasis(sys) || sourceReadiness(sys).length)) return 'Review current sources and explicitly refresh the mapping first.';
    if (!allowApproved && currentMappingApproval(sys)) return 'Create a new draft before changing an approved mapping.';
    return null;
  }
  function publishMapping(sys, draft, by) {
    var store=mappingStore(sys), v=U.clone(draft);
    v.id=store.versions.length+1;v.projectId=sys.id;v.by=by;v.at=Date.now();
    store.versions.push(v);store.currentId=v.id;st(sys).matched=true;st(sys).done=false;
    artMapping(sys,{status:'draft',version:v.id,approvedBy:null,approvedAt:null});sync(sys);
    return {ok:true,version:v};
  }
  function mappingRefreshPreview(sys) {
    var prior=mappingVersion(sys), c=currentMappingContent(sys), maps=c.map.mappings, kept=0, removed=[];
    if(prior) {
      maps=maps.filter(function(m){return !prior.maps.some(function(p){return p.id===m.id;});});
      prior.maps.forEach(function(m){
        var sf=sourceField(c,m.from);
        if(!sf || !targetField(c,m.to)){removed.push(m.id);return;}
        var copy=U.clone(m);copy.sourceVersion=sf.sourceVersion;
        if(prior.basis!==mappingBasis(sys)){copy.status=copy.status==='conflict' ? 'conflict' : 'suggested';delete copy.by;delete copy.at;}
        maps.push(copy);kept++;
      });
    }
    var exclusions={},rules={};
    if(prior){Object.keys(prior.exclusions).forEach(function(ref){if(sourceField(c,ref))exclusions[ref]=Object.assign({},prior.exclusions[ref],{reviewed:prior.basis===mappingBasis(sys) && prior.exclusions[ref].reviewed});});Object.keys(prior.rules).forEach(function(ref){if(targetField(c,ref))rules[ref]=Object.assign({},prior.rules[ref],{reviewed:prior.basis===mappingBasis(sys) && prior.rules[ref].reviewed});});}
    return {basis:mappingBasis(sys),content:c,maps:maps,exclusions:exclusions,rules:rules,kept:kept,removed:removed};
  }
  function refreshMapping(sys, opts, preview) {
    var reason=mappingGuard(sys,opts,true,true);if(reason)return {ok:false,reason:reason};
    if(sourceReadiness(sys).length)return {ok:false,reason:sourceReadiness(sys)[0]};
    if(!preview || preview.basis!==mappingBasis(sys))return {ok:false,reason:'Refresh preview is stale.'};
    /* Recompute; the preview is never trusted as a submitted contract. */
    return publishMapping(sys,mappingRefreshPreview(sys),opts.by);
  }
  function newMappingDraft(sys, opts) {var reason=mappingGuard(sys,opts,false,true);if(reason)return {ok:false,reason:reason};return publishMapping(sys,mappingVersion(sys),opts.by);}
  var CONTRACT_KEYS=['type','precision','unit','allowedValues','required','nulls','empty','defaultValue','format','timezone','conversion','failure','reference','reason'];
  function contractReason(contract) {
    if(!contract || CONTRACT_KEYS.some(function(k){return typeof contract[k]!=='string' || !contract[k].trim() || /^n\/a\s*:?$/i.test(contract[k].trim()) || contract[k].length>4000;}))return 'Complete every contract decision; use “N/A: reason” where it does not apply.';
    return null;
  }
  function mappingDecisionReason(sys, v, item, mode) {
    var c=v.content, sf=sourceField(c,item.from), tf=targetField(c,item.to), reason=contractReason(item.contract);
    if(reason)return reason;
    if(mode==='exclude') {
      if(!sf || sf.required || /consent|opt.?in|(^|_)id$|score/i.test(sf.sourceField))return 'Required, consent, identifier and supplied-score fields cannot be excluded.';
      return null;
    }
    if(!tf)return 'Choose an actual target column.';
    if(item.contract.type!==tf.type)return 'The recorded type must match the selected target column.';
    if(mode==='hold') {
      if(item.contract.nulls!=='hold' || item.contract.empty!=='hold' || item.contract.defaultValue!=='none' || item.contract.conversion!=='hold; no output')return 'A missing required source must retain a safe hold: null/empty hold, default none, conversion hold; no output.';
      return null;
    }
    if(!sf)return 'Choose an actual current source field.';
    if(sf.sourceVersion!==item.sourceVersion || sf.sourceRecord!==item.sourceRecord || sf.sourceField!==item.sourceField)return 'The source field version changed.';
    if(/(^|_)score$/i.test(sf.sourceField) && (item.contract.conversion!=='unchanged' || !/(^|\.)score$/.test(item.to)))return 'Supplied scores must map unchanged to a score column.';
    if(item.status==='conflict' || (item.precedenceOptions && item.precedenceOptions.length && !v.maps.some(function(m){return m.to===item.to && m.from===item.precedence;})))return 'Record the explicit conflict precedence before review.';
    return null;
  }
  function saveMappingDecision(sys, item, mode, opts) {
    if(!item || typeof item!=='object' || Array.isArray(item))return {ok:false,reason:'A mapping decision object is required.'};
    var reason=mappingGuard(sys,opts);if(reason)return {ok:false,reason:reason};
    if(['map','exclude','hold','remove','undo-exclude','undo-hold'].indexOf(mode)<0)return {ok:false,reason:'Unknown mapping action.'};
    var v=U.clone(mappingVersion(sys)), old=v.maps.filter(function(m){return m.id===item.id;})[0], next=U.clone(item);
    if(mode==='remove') {if(!old)return {ok:false,reason:'Unknown mapping ID.'};v.maps=v.maps.filter(function(m){return m.id!==item.id;});}
    else if(mode==='undo-exclude') {if(!v.exclusions[item.from])return {ok:false,reason:'Unknown excluded field.'};delete v.exclusions[item.from];}
    else if(mode==='undo-hold') {if(!v.rules[item.to])return {ok:false,reason:'Unknown target rule.'};delete v.rules[item.to];}
    else {
      if(mode==='map') {
        if(item.id && !old)return {ok:false,reason:'Unknown mapping ID.'};
        var sf=sourceField(v.content,item.from);if(!sf)return {ok:false,reason:'Unknown source field.'};
        next=Object.assign({},old || {},next,{sourceRecord:sf.sourceRecord,sourceVersion:sf.sourceVersion,sourceField:sf.sourceField,status:'confirmed',by:opts.by,at:Date.now(),origin:'user',confidence:null,via:[]});
        if(old && old.status==='conflict' && !(next.precedenceOptions || []).length)return {ok:false,reason:'Conflict options are missing.'};
        if(v.maps.some(function(m){return m.id!==item.id && m.from===item.from && m.to===item.to;}))return {ok:false,reason:'That mapping already exists.'};
      }
      reason=mappingDecisionReason(sys,v,next,mode);if(reason)return {ok:false,reason:reason};
      if((next.contract.pendingOwner || next.contract.pendingAction) && (!knownActor(sys,next.contract.pendingOwner) || !next.contract.pendingAction))return {ok:false,reason:'Record a known pending-input owner ID and an action.'};
      next.by=opts.by;next.at=Date.now();next.reviewed=!(next.contract.pendingOwner || next.contract.pendingAction);if(!next.reviewed && mode==='map')next.status='review';
      if(mode==='map') {
        next.id=old ? old.id : 'MAP-'+encodeURIComponent(next.from)+'-to-'+encodeURIComponent(next.to);
        v.maps=v.maps.filter(function(m){return m.id!==next.id;}).concat([next]);delete v.exclusions[next.from];delete v.rules[next.to];
      } else if(mode==='exclude') {v.exclusions[next.from]=next;v.maps=v.maps.filter(function(m){return m.from!==next.from;});}
      else {if(!v.content.map.required.some(function(r){return r.field===next.to;}))return {ok:false,reason:'This target is not a required-source decision.'};v.rules[next.to]=next;}
    }
    return publishMapping(sys,v,opts.by);
  }
  function mappingReasons(sys, id) {
    var v=mappingVersion(sys,id), out=sourceReadiness(sys).slice();
    if(!v || v.projectId!==sys.id)return out.concat(['Prepare a current mapping version.']);
    if(v.basis!==mappingBasis(sys))out.push('Mapping inputs changed; preview and apply a refresh.');
    scopeFields(v.content).forEach(function(ref){var ex=v.exclusions[ref], maps=v.maps.filter(function(m){return m.from===ref;});
      if(ex){if(!ex.reviewed || !knownActor(sys,ex.by) || mappingDecisionReason(sys,v,ex,'exclude'))out.push(ref+': exclusion needs review.');}
      else if(!maps.length)out.push(ref+': map this field or record a permitted exclusion.');
    });
    v.maps.forEach(function(m){if(m.status!=='confirmed' || !m.reviewed || !knownActor(sys,m.by) || mappingDecisionReason(sys,v,m,'map'))out.push(m.id+': review the mapping and its contract.');});
    v.content.map.required.forEach(function(r){var rule=v.rules[r.field];if(!v.maps.some(function(m){return m.to===r.field && m.status==='confirmed';}) && (!rule || !rule.reviewed || !knownActor(sys,rule.by) || mappingDecisionReason(sys,v,rule,'hold')))out.push(r.field+': required source or safe hold needs review.');});
    /* Multiple sources for one target require an explicit, consistent precedence decision. */
    var targets={};v.maps.forEach(function(m){(targets[m.to] || (targets[m.to]=[])).push(m);});
    Object.keys(targets).forEach(function(ref){var maps=targets[ref];if(maps.length>1 && maps.some(function(m){return !m.precedence || !m.contract || !m.contract.reason || m.precedence!==maps[0].precedence || !maps.some(function(winner){return winner.from===m.precedence;});}))out.push(ref+': conflicting sources need the same explicit precedence and a reason.');});
    return out;
  }
  function currentMappingApproval(sys) {
    var v=mappingVersion(sys), store=sys.data && sys.data.mapping;
    if(!v||!store||!AIAE.prototypeApprovalsOpen&&(v.basis!==mappingBasis(sys)||sourceReadiness(sys).length))return false;
    return store.reviews.some(function(r){
      if(r.version!==v.id||r.projectId!==sys.id||r.basis!==v.basis||!knownActor(sys,r.by)||!r.at)return false;
      if(r.policy==='prototype')return !!(AIAE.prototypeApprovalsOpen&&JSON.stringify(r.snapshot)===JSON.stringify(v));
      return !!((AIAE.prototypeApprovalsOpen&&AIAE.person(r.by)||r.by===dataReviewer(sys))&&!mappingReasons(sys).length);
    });
  }
  function approveMapping(sys, opts) {
    var reason=mappingGuard(sys,opts,AIAE.prototypeApprovalsOpen);if(reason)return {ok:false,reason:reason};
    if(!mappingVersion(sys))return {ok:false,reason:'Prepare the mapping diagram first.'};
    if(!AIAE.prototypeApprovalsOpen && opts.by!==(dataReviewer(sys)))return {ok:false,reason:'Only the configured Data Owner can approve this version.'};
    var reasons=mappingReasons(sys);if(reasons.length&&!AIAE.prototypeApprovalsOpen)return {ok:false,reason:reasons[0]};
    var v=mappingVersion(sys),review={projectId:sys.id,version:v.id,basis:v.basis,by:opts.by,at:Date.now()};
    if(AIAE.prototypeApprovalsOpen){review.policy='prototype';review.snapshot=U.clone(v);review.unresolved=U.clone(reasons);}
    mappingStore(sys).reviews.push(review);
    artMapping(sys,{status:'approved',version:v.id,approvedBy:opts.by,approvedAt:review.at});sync(sys);return {ok:true};
  }

  /* Page14: flow contracts describe intended local behavior; they never execute records. */
  function flowStore(sys) { var s=st(sys);if(!s.flowContracts)s.flowContracts={versions:[],reviews:[]};return s.flowContracts; }
  function flowVersion(sys,id) { var store=sys.data && sys.data.flowContracts;return store && store.versions.filter(function(v){return v.id===(id || store.currentId);})[0] || null; }
  function flowBasis(sys) { var m=mappingVersion(sys), store=sys.data && sys.data.mapping;return JSON.stringify({projectId:sys.id,mappingBasis:mappingBasis(sys),mappingVersion:m && m.id,mappingReviews:store && store.reviews.filter(function(r){return m && r.version===m.id;})}); }
  function flowOptions(sys) { var v=flowVersion(sys), o=mappingOptions(sys);return {projectId:sys.id,version:v && v.id,basis:flowBasis(sys),by:o.by}; }
  function flowGuard(sys,opts,refresh,draft) {
    opts=opts || {};var v=flowVersion(sys);
    if(AIAE.preview || opts.projectId!==sys.id || !knownActor(sys,opts.by) || opts.by!==mappingOptions(sys).by)return 'A known current reviewer must act in this saved record.';
    if(opts.version!==(v && v.id) || opts.basis!==flowBasis(sys))return 'The flow or inputs changed. Keep your edits and review the latest version.';
    if(AIAE.prototypeApprovalsOpen && v)return null;
    if(!currentMappingApproval(sys))return 'Current mapping approval is required.';
    if(!refresh && (!v || v.basis!==flowBasis(sys)))return 'Preview and apply a refresh from the current mapping first.';
    if(!draft && currentFlowApproval(sys))return 'Create a new draft before editing an approved flow.';
    return null;
  }
  function flowLineage(sys) {
    var m=mappingVersion(sys);if(!m)return null;
    var lineage=U.clone({mappingVersion:m.id,maps:m.maps,exclusions:m.exclusions,rules:m.rules,nodes:m.content.map.nodes,entities:m.content.entities,required:m.content.map.required});
    var review=(mappingStore(sys).reviews||[]).find(function(r){return r.version===m.id&&r.policy==='prototype'&&JSON.stringify(r.snapshot)===JSON.stringify(m);});
    if(review&&review.unresolved&&review.unresolved.length){
      lineage.unresolved=U.clone(review.unresolved);
      lineage.required.forEach(function(target){if(!lineage.rules[target.field]&&!lineage.maps.some(function(map){return map.to===target.field&&map.status==='confirmed';}))lineage.rules[target.field]={to:target.field,reviewed:false,contract:{failure:'No output until the missing mapping rule is resolved.',reference:'Unresolved prototype mapping review'}};});
    }
    return lineage;
  }
  function flowStageId(id) { return 'step-'+encodeURIComponent(id).replace(/[!'()*]/g,function(c){return '%'+c.charCodeAt(0).toString(16).toUpperCase();}); }
  function flowProposals(lineage) {
    if(!lineage)return [];
    var held=Object.keys(lineage.rules),blocked=!!(lineage.unresolved&&lineage.unresolved.length), stages=lineage.maps.map(function(m){var con=m.contract||{};return {id:flowStageId(m.id),title:'Mapping to '+m.to,purpose:'',mappingIds:[m.id],holdTargets:[],inputTargets:[],outputTargets:blocked||held.length ? [] : [m.to],dependsOn:[],branches:[],mode:blocked||held.length ? 'hold' : 'process',constraints:'',ruleRefs:con.reference||'',failure:con.failure||'No output; preserve the approved mapping hold.',reason:'',ownerId:null,connection:'none',interfaceRef:'',authorizationRef:'',evidence:'',pendingOwner:'',pendingAction:'',reviewed:false};});
    held.forEach(function(ref){var rule=lineage.rules[ref],con=(rule&&rule.contract)||{};stages.push({id:flowStageId('hold-'+ref),title:'Hold '+ref,purpose:'',mappingIds:[],holdTargets:[ref],inputTargets:[ref],outputTargets:[],dependsOn:[],branches:[],mode:'hold',constraints:'No output; preserve the approved mapping hold.',ruleRefs:con.reference||'',failure:con.failure||'No output; preserve the approved mapping hold.',reason:'',ownerId:null,connection:'none',interfaceRef:'',authorizationRef:'',evidence:'',pendingOwner:'',pendingAction:'',reviewed:false});});
    return stages;
  }
  function flowRefreshPreview(sys) {
    var lineage=flowLineage(sys), prior=flowVersion(sys), proposals=flowProposals(lineage), stages=prior ? U.clone(prior.stages) : [], added=[], obsolete=[];
    if(!lineage)return {basis:flowBasis(sys),lineage:null,stages:stages,added:added,obsolete:obsolete};
    if(!prior)stages=proposals;
    else {
      stages.forEach(function(s){if(prior.basis!==flowBasis(sys)){s.reviewed=false;delete s.by;delete s.at;} (s.mappingIds || []).forEach(function(id){if(!lineage.maps.some(function(m){return m.id===id;}))obsolete.push(id);});(s.holdTargets || []).forEach(function(ref){if(!lineage.rules[ref])obsolete.push('hold:'+ref);});});
      proposals.forEach(function(p){if(!stages.some(function(s){return p.mappingIds.length ? p.mappingIds.every(function(id){return (s.mappingIds || []).indexOf(id)>=0;}) : p.holdTargets.every(function(ref){return (s.holdTargets || []).indexOf(ref)>=0;});})){stages.push(p);added.push(p.id);}});
    }
    return {basis:flowBasis(sys),lineage:lineage,stages:stages,added:added,obsolete:obsolete};
  }
  function publishFlow(sys,draft,by) {
    var store=flowStore(sys), v={projectId:sys.id,id:store.versions.length+1,basis:draft.basis,lineage:U.clone(draft.lineage),stages:U.clone(draft.stages),by:by,at:Date.now()};
    store.versions.push(v);store.currentId=v.id;artFlow(sys,{status:'draft',version:v.id,approvedBy:null,approvedAt:null});sync(sys);return {ok:true,version:v};
  }
  function refreshFlow(sys,opts,preview) { var reason=flowGuard(sys,opts,true,true);if(reason)return {ok:false,reason:reason};if(!preview || preview.basis!==flowBasis(sys))return {ok:false,reason:'The refresh preview is stale.'};return publishFlow(sys,flowRefreshPreview(sys),opts.by); }
  function newFlowDraft(sys,opts) { var reason=flowGuard(sys,opts,false,true);if(reason)return {ok:false,reason:reason};return publishFlow(sys,flowVersion(sys),opts.by); }
  function flowStageHeld(v,stage,path) {
    path=path || [];
    if(Object.keys(v.lineage.rules).length || stage.mode!=='process' || stage.pendingOwner || stage.pendingAction || path.indexOf(stage.id)>=0)return true;
    return stage.dependsOn.some(function(id){var prior=v.stages.filter(function(s){return s.id===id;})[0];return !prior || flowStageHeld(v,prior,path.concat([stage.id]));});
  }
  var FLOW_TEXT=['title','purpose','constraints','ruleRefs','failure','reason'];
  function flowStageReason(sys,v,s) {
    var lineage=v.lineage, stages=v.stages;
    if(!s || typeof s.id!=='string' || !/^[A-Za-z0-9_%.-]+$/.test(s.id) || s.id.length>1500)return 'Use a stable stage ID containing letters, digits, hyphens, dots or encoded identifiers.';
    if(FLOW_TEXT.some(function(k){return typeof s[k]!=='string' || !s[k].trim() || s[k].length>4000;}))return 'Record stage purpose, constraints, rule reference, failure route and decision reason.';
    if(!knownActor(sys,s.ownerId))return 'Record a known stage owner.';
    if(['process','hold','excluded'].indexOf(s.mode)<0)return 'Choose process, hold or excluded.';
    if(['none','documented','mocked','untested','connected-reported'].indexOf(s.connection)<0)return 'Choose a supported connection evidence state.';
    if(['mappingIds','holdTargets','inputTargets','outputTargets','dependsOn','branches'].some(function(k){return !Array.isArray(s[k]) || s[k].length>500;}))return 'Record valid lists for bindings, dependencies and branches.';
    if(['mappingIds','holdTargets','inputTargets','outputTargets','dependsOn'].some(function(k){return s[k].some(function(id){return typeof id!=='string';}) || new Set(s[k]).size!==s[k].length;}))return 'Use unique string identifiers in each binding list.';
    var targets=[];lineage.entities.forEach(function(e){e.fields.forEach(function(f){targets.push(e.id+'.'+f.id);});});
    if(s.mappingIds.some(function(id){return !lineage.maps.some(function(m){return m.id===id;});}))return 'A mapping ID is absent from this version. Repair its binding or remove the stage.';
    if(s.holdTargets.some(function(ref){return !lineage.rules[ref];}))return 'Choose an actual mapping safe-hold target.';
    if(s.inputTargets.some(function(ref){return !lineage.rules[ref] && !lineage.maps.some(function(m){return m.to===ref;});}))return 'An input target needs an approved mapping or explicit safe hold.';
    if(s.inputTargets.concat(s.outputTargets).some(function(ref){return targets.indexOf(ref)<0;}))return 'Choose actual target-column references.';
    if(s.mode==='process' && s.mappingIds.some(function(id){var m=lineage.maps.filter(function(m){return m.id===id;})[0];return s.inputTargets.concat(s.outputTargets).indexOf(m.to)<0;}))return 'Declare where every bound mapping target is consumed or output.';
    if(s.mode==='process' && !s.mappingIds.length)return 'A processing stage needs an approved mapping binding.';
    if(s.mode==='process' && (!s.outputTargets.length || s.outputTargets.some(function(ref){return !s.mappingIds.some(function(id){return lineage.maps.some(function(m){return m.id===id && m.to===ref;});});})))return 'Processing outputs must be bound to this stage’s approved mapping IDs.';
    // ponytail: required source holds block this local flow; scope per-record release only with approved applicability rules.
    if(Object.keys(lineage.rules).length && s.mode==='process')return 'Required mapping inputs remain held. Record a no-output hold until those inputs are resolved.';
    if(s.mode!=='process' && (s.outputTargets.length || s.connection!=='none'))return 'Held or excluded stages produce no normal output or external handoff.';
    if(s.mode==='excluded' && (s.mappingIds.length || s.holdTargets.length))return 'An excluded stage cannot waive an included mapping or required hold.';
    if(s.pendingOwner || s.pendingAction){if(!knownActor(sys,s.pendingOwner) || typeof s.pendingAction!=='string' || !s.pendingAction.trim())return 'Record a known missing-input owner and action.';if(s.mode!=='hold')return 'Missing inputs require a no-output hold.';}
    if(s.connection!=='none' && (['interfaceRef','authorizationRef','evidence'].some(function(k){return typeof s[k]!=='string' || !s[k].trim() || s[k].length>4000;})))return 'Record the interface contract, owner authorization and evidence reference. Connections are not tested here.';
    if(s.connection==='connected-reported' && s.mappingIds.some(function(id){var m=lineage.maps.filter(function(m){return m.id===id;})[0],node=lineage.nodes.filter(function(n){return n.id===m.sourceRecord;})[0],field=node && node.fields.filter(function(f){return f.sourceField===m.sourceField;})[0];return !field || field.permittedUse!=='synthetic-sample';}))return 'Contract-only inputs do not establish permission for a reported connection.';
    if(s.dependsOn.some(function(id){return id===s.id || !stages.some(function(other){return other.id===id && other.mode!=='excluded';});}))return 'Dependencies must identify other included stages.';
    if(s.branches.some(function(b){var target=b && stages.filter(function(t){return t.id===b.to;})[0];return !target || target.id===s.id || target.mode==='excluded' || ['normal','hold'].indexOf(b.kind)<0 || typeof b.when!=='string' || !b.when.trim() || (b.kind==='hold' && target.mode!=='hold') || (b.kind==='normal' && target.mode!=='process') || (s.mode!=='process' && b.kind!=='hold');}))return 'Branches need an existing destination, condition and valid normal/hold route.';
    if(s.mode==='process' && flowStageHeld(v,s))return 'A held dependency cannot release ordinary output.';
    return null;
  }
  function flowGraphReason(stages) {
    var edges=Object.create(null),visiting=Object.create(null),done=Object.create(null);
    stages.forEach(function(s){edges[s.id]=[];});
    stages.forEach(function(s){s.dependsOn.forEach(function(id){if(edges[id])edges[id].push(s.id);});s.branches.forEach(function(b){edges[s.id].push(b.to);});});
    function cycle(id){if(visiting[id])return true;if(done[id])return false;visiting[id]=true;var found=(edges[id] || []).some(cycle);delete visiting[id];done[id]=true;return found;}
    return stages.some(function(s){return cycle(s.id);}) ? 'Dependencies and branches must form a directed graph without cycles.' : null;
  }
  function saveFlowStage(sys,item,opts) {
    var reason=flowGuard(sys,opts);if(reason)return {ok:false,reason:reason};
    if(!item || typeof item!=='object' || Array.isArray(item))return {ok:false,reason:'A stage contract object is required.'};
    var v=U.clone(flowVersion(sys)), next={}, exists=v.stages.some(function(s){return s.id===item.id;});
    ['id','ownerId','mode','mappingIds','holdTargets','inputTargets','outputTargets','dependsOn','branches','connection','interfaceRef','authorizationRef','evidence','pendingOwner','pendingAction'].concat(FLOW_TEXT).forEach(function(k){if(Object.prototype.hasOwnProperty.call(item,k))next[k]=U.clone(item[k]);});
    // Creating or updating an ID is explicit; a stale edit cannot become an unintended insertion.
    if(!!opts.create===exists)return {ok:false,reason:exists ? 'That stage ID already exists.' : 'The edited stage no longer exists.'};
    next.by=opts.by;next.at=Date.now();next.reviewed=!(next.pendingOwner || next.pendingAction);
    v.stages=v.stages.filter(function(s){return s.id!==next.id;}).concat([next]);
    reason=flowStageReason(sys,v,next);if(!reason)reason=flowGraphReason(v.stages);if(reason)return {ok:false,reason:reason};
    return publishFlow(sys,v,opts.by);
  }
  function removeFlowStage(sys,id,opts) {
    var reason=flowGuard(sys,opts);if(reason)return {ok:false,reason:reason};var v=U.clone(flowVersion(sys));
    if(!v.stages.some(function(s){return s.id===id;}))return {ok:false,reason:'Unknown stage ID.'};
    if(v.stages.some(function(s){return s.id!==id && (s.dependsOn.indexOf(id)>=0 || s.branches.some(function(b){return b.to===id;}));}))return {ok:false,reason:'Remove references to this stage before deleting it.'};
    v.stages=v.stages.filter(function(s){return s.id!==id;});return publishFlow(sys,v,opts.by);
  }
  function flowReasons(sys,id) {
    var v=flowVersion(sys,id), out=[];if(!currentMappingApproval(sys))out.push('Current mapping approval is required.');
    if(!v || v.projectId!==sys.id || !v.lineage)return out.concat(['Prepare a current flow contract version.']);
    if(v.basis!==flowBasis(sys))out.push('Mapping or review inputs changed. Preview and apply a refresh.');
    if(!v.stages.length)out.push('Record at least one flow stage.');
    v.stages.forEach(function(s){var reason=flowStageReason(sys,v,s);if(reason)out.push(s.id+': '+reason);if(!s.reviewed || !knownActor(sys,s.by))out.push(s.id+': human contract review is required.');});
    v.lineage.maps.forEach(function(m){if(!v.stages.some(function(s){return s.mode!=='excluded' && s.mappingIds.indexOf(m.id)>=0;}))out.push(m.id+': declare a consuming stage or no-output hold.');});
    Object.keys(v.lineage.rules).forEach(function(ref){if(!v.stages.some(function(s){return s.mode==='hold' && s.holdTargets.indexOf(ref)>=0;}))out.push(ref+': retain an explicit no-output hold stage.');});
    var graph=flowGraphReason(v.stages);if(graph)out.push(graph);return out;
  }
  function currentFlowApproval(sys) {
    var v=flowVersion(sys),store=sys.data&&sys.data.flowContracts;
    if(!v||!store||v.basis!==flowBasis(sys)||!currentMappingApproval(sys))return false;
    return store.reviews.some(function(r){
      if(r.projectId!==sys.id||r.version!==v.id||r.basis!==v.basis||!knownActor(sys,r.by)||!r.at)return false;
      if(r.policy==='prototype')return !!(AIAE.prototypeApprovalsOpen&&JSON.stringify(r.snapshot)===JSON.stringify(v));
      return !!((AIAE.prototypeApprovalsOpen||r.by===dataReviewer(sys))&&!flowReasons(sys).length);
    });
  }
  function approveFlow(sys,opts) {
    if (currentFlowApproval(sys)) return {ok:false,reason:'This Business flow version is already approved.'};
    var reason=flowGuard(sys,opts);if(reason)return {ok:false,reason:reason};if(!AIAE.prototypeApprovalsOpen && opts.by!==(dataReviewer(sys)))return {ok:false,reason:'Only the configured Data Owner may approve this flow version.'};
    var v=flowVersion(sys);
    if(!v||v.basis!==flowBasis(sys)||!currentMappingApproval(sys))return {ok:false,reason:'Refresh the Business flow from the approved Field mapping first.'};
    var reasons=flowReasons(sys);if(reasons.length&&!AIAE.prototypeApprovalsOpen)return {ok:false,reason:reasons[0]};
    var review={projectId:sys.id,version:v.id,basis:v.basis,by:opts.by,at:Date.now()};
    if(AIAE.prototypeApprovalsOpen){review.policy='prototype';review.snapshot=U.clone(v);review.unresolved=U.clone(reasons);}
    flowStore(sys).reviews.push(review);
    artFlow(sys,{status:'approved',version:v.id,approvedBy:opts.by,approvedAt:Date.now()});sync(sys);return {ok:true};
  }

  /* Effective mappings: library mappings with the system's decisions applied, plus mappings people drew. */
  /* Page15: the ER / data model describes the intended schema only. It never runs a migration,
     never executes records and never claims that a protection rule was applied. */
  var MODEL_FIELD_KEYS=['decision','type','key','references','required','nullable','unique','defaultValue','protectionClass','retentionRef','source','reason'];
  var MODEL_RELATION_KEYS=['cardinality','referentialAction','uniqueConstraint','duplicatePolicy','reason'];
  var MODEL_MIGRATION_KEYS=['revision','parentRevision','affected','transformation','constraintChecks','recoveryMethod','destructive','ownerDecision','reason'];
  var MODEL_PROTECTION_KEYS=['decision','reference','note','reason','pendingOwner','pendingAction'];
  var MODEL_DESTRUCTIVE_ACTIONS=['cascade','set null'];
  function modelStore(sys) { var s=st(sys);if(!s.modelContracts)s.modelContracts={versions:[],reviews:[]};return s.modelContracts; }
  function modelVersion(sys,id) { var store=sys.data&&sys.data.modelContracts;return store && store.versions.filter(function(v){return v.id===(id||store.currentId);})[0]||null; }
  /* New schemas are based on Field mapping. Keep validating the versions saved with flow lineage. */
  function basisHash(value) {
    var s=String(value), h=5381;
    for(var i=0;i<s.length;i++)h=((h<<5)+s.charCodeAt(i))|0;
    return (h>>>0).toString(36)+'-'+s.length;
  }
  function modelBasis(sys, legacy) {
    var m=mappingVersion(sys),ms=sys.data&&sys.data.mapping,c=lib(sys);
    function review(store,version){var r=store&&store.reviews&&store.reviews.filter(function(x){return version&&x.version===version;})[0];return r?{by:r.by,at:r.at}:null;}
    var basis={projectId:sys.id,mappingVersion:m&&m.id,mappingBasis:basisHash(mappingBasis(sys)),mappingReview:review(ms,m&&m.id)};
    if(legacy){
      var f=flowVersion(sys);
      Object.assign(basis,{flowVersion:f&&f.id,flowBasis:basisHash(flowBasis(sys)),flowReview:review(sys.data?.flowContracts,f&&f.id)});
    }
    basis.content=basisHash(JSON.stringify({entities:c.entities,relations:c.relations,protection:c.protection}));
    return JSON.stringify(basis);
  }
  function modelInputsCurrent(sys,v) { return !!(v && v.basis===modelBasis(sys,!!v.lineage?.flowVersion)); }
  function modelOptions(sys) { var v=modelVersion(sys),o=flowOptions(sys);return {projectId:sys.id,version:v&&v.id,basis:modelBasis(sys),by:o.by}; }
  function modelGuard(sys,opts,refresh,draft) {
    opts=opts||{};var v=modelVersion(sys);
    if(AIAE.preview||opts.projectId!==sys.id||!knownActor(sys,opts.by)||opts.by!==modelOptions(sys).by)return 'A known current reviewer must act in this saved record.';
    if(opts.version!==(v&&v.id)||opts.basis!==modelBasis(sys))return 'The data model or its inputs changed. Keep your edits and review the latest version.';
    if(!currentMappingApproval(sys))return 'Current Field mapping approval is required.';
    if(!refresh&&!modelInputsCurrent(sys,v))return 'Refresh the ER diagram from the current Field mapping first.';
    if(!draft&&currentModelApproval(sys))return 'Create a new draft before editing an approved data model.';
    return null;
  }
  /* The schema uses the approved mapping and the reference entities. */
  function modelLineage(sys) {
    var m=mappingVersion(sys);
    if(!m)return null;
    var c=lib(sys),maps=m.maps||[],rules=m.rules||{},targets={};
    (c.entities||[]).forEach(function(e){(e.fields||[]).forEach(function(fd){
      targets[e.id+'.'+fd.id]={ref:e.id+'.'+fd.id,entity:e.id,field:fd.id,label:fd.label,type:fd.type,pk:!!fd.pk,fk:fd.fk||'',pii:!!fd.pii,
        origin:fd.prov||'',originNote:fd.provNote||'',status:'proposal',sources:[],mappingIds:[],contract:null,holdReason:''};
    });});
    maps.forEach(function(mp){var t=targets[mp.to];if(!t)return;t.status='reviewed';t.mappingIds.push(mp.id);t.sources.push(mp.from);t.contract=U.clone(mp.contract||null);});
    Object.keys(rules).forEach(function(ref){var t=targets[ref];if(!t)return;t.status='held';t.holdReason=(rules[ref].contract&&rules[ref].contract.failure)||'Safe hold: no output.';});
    return U.clone({mappingVersion:m.id,targets:Object.keys(targets).map(function(k){return targets[k];}),relations:c.relations||[],protection:c.protection||[]});
  }
  function modelOriginText(t) {
    if(t.sources&&t.sources.length)return t.sources.join(', ');
    if(t.origin==='system')return 'Set by the system (reference schema)';
    if(t.origin==='derived')return 'Derived by a rule (reference schema)';
    if(t.origin==='ref')return 'Reference list (reference schema)';
    return '';
  }
  function modelProposals(lineage) {
    if(!lineage)return null;
    var fields={},relations={},protection={};
    lineage.targets.forEach(function(t){
      var contract=t.contract||{},held=t.status==='held';
      fields[t.ref]={ref:t.ref,decision:held?'held':'include',type:contract.type||t.type||'text',key:t.pk?'pk':(t.fk?'fk':'none'),
        references:t.fk||'',required:contract.required==='Required'||t.pk?'yes':'no',nullable:held?'hold':(contract.nulls==='allow'?'yes':'no'),
        unique:t.pk?'yes':'no',defaultValue:held?'none':(contract.defaultValue||'none'),protectionClass:t.pii?'personal':'standard',
        retentionRef:'',source:held?('Safe hold: '+t.holdReason):modelOriginText(t),reason:'',reviewed:false};
    });
    lineage.relations.forEach(function(r){
      var id=r.from+'>'+r.to;
      relations[id]={id:id,from:r.from,to:r.to,cardinality:r.card||'many-one',referentialAction:'no action',uniqueConstraint:'',duplicatePolicy:'',reason:'',reviewed:false};
    });
    (lineage.protection||[]).forEach(function(p){protection[p.id]={id:p.id,title:p.title,detail:p.detail,decision:'confirmed',reference:'',note:'',reason:'',pendingOwner:'',pendingAction:'',reviewed:false};});
    return {fields:fields,relations:relations,migration:{revision:'',parentRevision:'',affected:'',transformation:'',constraintChecks:'',recoveryMethod:'',destructive:'no',ownerDecision:'',reason:''},protection:protection};
  }
  function modelDraft(sys) {
    var lineage=modelLineage(sys),base=modelProposals(lineage),prior=modelVersion(sys),stale=!modelInputsCurrent(sys,prior);
    if(!base)return null;
    var draft={basis:modelBasis(sys),lineage:lineage,fields:{},relations:{},migration:U.clone(base.migration),protection:{}};
    if(prior){
      Object.keys(prior.fields||{}).forEach(function(ref){
        if(!base.fields[ref])return;
        draft.fields[ref]=U.clone(prior.fields[ref]);
        if(stale){draft.fields[ref].reviewed=false;delete draft.fields[ref].by;delete draft.fields[ref].at;}
      });
      Object.keys(prior.relations||{}).forEach(function(id){
        if(!base.relations[id])return;
        draft.relations[id]=U.clone(prior.relations[id]);
        if(stale){draft.relations[id].reviewed=false;delete draft.relations[id].by;delete draft.relations[id].at;}
      });
      Object.keys(prior.protection||{}).forEach(function(id){
        if(!base.protection[id])return;
        draft.protection[id]=U.clone(prior.protection[id]);
        if(stale){draft.protection[id].reviewed=false;delete draft.protection[id].by;delete draft.protection[id].at;}
      });
      if(prior.migration&&!stale)draft.migration=U.clone(prior.migration);
    }
    Object.keys(base.fields).forEach(function(ref){if(!draft.fields[ref])draft.fields[ref]=base.fields[ref];});
    Object.keys(base.relations).forEach(function(id){if(!draft.relations[id])draft.relations[id]=base.relations[id];});
    Object.keys(base.protection).forEach(function(id){if(!draft.protection[id])draft.protection[id]=base.protection[id];});
    draft.added=Object.keys(base.fields).filter(function(ref){return !prior||!prior.fields||!prior.fields[ref];});
    draft.obsolete=prior?Object.keys(prior.fields||{}).filter(function(ref){return !base.fields[ref];}).concat(Object.keys(prior.relations||{}).filter(function(id){return !base.relations[id];})):[];
    return draft;
  }
  function modelRefreshPreview(sys) {
    var draft=modelDraft(sys);
    if(!draft)return {basis:modelBasis(sys),lineage:null,fields:{},relations:{},migration:null,protection:{},added:[],obsolete:[]};
    return draft;
  }
  function publishModel(sys,draft,by) {
    if(!draft||!draft.lineage)return {ok:false,reason:'The current Field mapping version is required.'};
    var store=modelStore(sys);
    var v={id:store.versions.length+1,projectId:sys.id,basis:draft.basis,lineage:U.clone(draft.lineage),
      fields:U.clone(draft.fields||{}),relations:U.clone(draft.relations||{}),migration:U.clone(draft.migration||{}),protection:U.clone(draft.protection||{}),by:by,at:Date.now()};
    store.versions.push(v);store.currentId=v.id;
    artModel(sys,{status:'draft',version:v.id,approvedBy:null,approvedAt:null});sync(sys);
    return {ok:true,version:v};
  }
  function refreshModel(sys,opts,preview) {
    var reason=modelGuard(sys,opts,true,true);if(reason)return {ok:false,reason:reason};
    if(!preview||preview.basis!==modelBasis(sys))return {ok:false,reason:'The refresh preview is stale.'};
    var draft=modelDraft(sys);
    if(!draft)return {ok:false,reason:'The current Field mapping version is required.'};
    return publishModel(sys,draft,opts.by);
  }
  function newModelDraft(sys,opts) { var reason=modelGuard(sys,opts,false,true);if(reason)return {ok:false,reason:reason};var v=U.clone(modelVersion(sys));if(!v)return {ok:false,reason:'Prepare a current data model version first.'};return publishModel(sys,v,opts.by); }
  function modelText(item,keys) {
    var out={};
    keys.forEach(function(k){out[k]=typeof item[k]==='string'?item[k]:'';});
    return out;
  }
  function modelFieldReason(sys,v,item) {
    if(!item||typeof item.ref!=='string'||!item.ref)return 'Choose an actual target column.';
    var t=v.lineage.targets.filter(function(x){return x.ref===item.ref;})[0];
    if(!t)return 'That target column is absent from the current mapping and flow versions.';
    if(MODEL_FIELD_KEYS.filter(function(k){return k!=='references'&&k!=='retentionRef';}).some(function(k){return typeof item[k]!=='string'||!item[k].trim()||item[k].length>4000;}))return 'Complete every field decision.';
    if(['include','not-needed','held'].indexOf(item.decision)<0)return 'Choose include, not needed or held.';
    if(['pk','fk','none'].indexOf(item.key)<0)return 'Choose a key treatment.';
    if(['yes','no'].indexOf(item.required)<0)return 'Record whether the column is required.';
    if(['yes','no','hold'].indexOf(item.nullable)<0)return 'Record the null treatment.';
    if(['yes','no','not applicable'].indexOf(item.unique)<0)return 'Record the unique constraint.';
    if(['personal','standard','sensitive'].indexOf(item.protectionClass)<0)return 'Choose a protection class.';
    if(item.decision==='not-needed')return null;
    if(item.decision==='held'){
      if(item.defaultValue!=='none')return 'A held column produces no output; record no default value.';
      if(item.nullable!=='hold')return 'A held column keeps the safe hold on null and empty values.';
      if(!item.source.trim())return 'Record the safe-hold reference.';
      return null;
    }
    if(!item.source.trim())return 'Record where the value comes from: a source, a rule or the system.';
    if(item.key==='fk'){
      if(!item.references.trim())return 'Record the target column this key links to.';
      if(!v.lineage.targets.some(function(x){return x.ref===item.references;}))return 'The referenced target column does not exist in this version.';
      if(item.references===item.ref)return 'A key cannot reference itself.';
    } else if(item.references.trim())return 'Only a foreign key records a referenced target column.';
    if(item.defaultValue!=='none'&&!item.reason.trim())return 'A default value needs a recorded reason and owner confirmation.';
    if(item.protectionClass!=='standard'&&!item.retentionRef.trim())return 'Personal or sensitive data needs a retention reference.';
    return null;
  }
  function modelRelationReason(sys,v,item) {
    if(!item||typeof item.id!=='string')return 'Choose an actual relationship.';
    if(MODEL_RELATION_KEYS.some(function(k){return typeof item[k]!=='string'||!item[k].trim()||item[k].length>4000;}))return 'Complete every relationship decision.';
    if(!v.lineage.targets.some(function(x){return x.ref===item.from;})||!v.lineage.targets.some(function(x){return x.ref===item.to;}))return 'Both ends of the relationship must be actual target columns.';
    if(['many-one','zero-one','one-one'].indexOf(item.cardinality)<0)return 'Choose a supported cardinality.';
    if(['no action','restrict','cascade','set null'].indexOf(item.referentialAction)<0)return 'Choose a supported referential action.';
    if(item.uniqueConstraint!=='none'&&!v.lineage.targets.some(function(x){return x.ref===item.uniqueConstraint;}))return 'The unique constraint must name an actual target column or “none”.';
    if(/auto|automatically/i.test(item.duplicatePolicy))return 'Duplicate handling cannot be automatic; record the explicit policy.';
    if(/merge/i.test(item.duplicatePolicy)&&!/do not merge|never merge|no merge|not merged/i.test(item.duplicatePolicy))return 'Do not merge uncertain identities without an explicit decision.';
    return null;
  }
  function modelMigrationReason(sys,v,item) {
    if(!item)return 'Record the migration record.';
    if(MODEL_MIGRATION_KEYS.filter(function(k){return k!=='ownerDecision';}).some(function(k){return typeof item[k]!=='string'||!item[k].trim()||item[k].length>4000;}))return 'Record the migration revision, parent revision, affected fields, transformation, constraint checks, recovery method and decision reason.';
    if(['yes','no'].indexOf(item.destructive)<0)return 'Record whether the change is destructive.';
    if(item.destructive==='yes'){
      if(!knownActor(sys,item.ownerDecision))return 'A destructive change needs a named owner decision.';
    } else if(item.ownerDecision&&!knownActor(sys,item.ownerDecision))return 'The owner decision must name a known reviewer.';
    return null;
  }
  function modelProtectionReason(sys,v,item) {
    if(!item)return 'Review this data protection item.';
    if(MODEL_PROTECTION_KEYS.some(function(k){return typeof item[k]!=='string'||item[k].length>4000;}))return 'Complete the protection decision.';
    if(['confirmed','held','not applicable'].indexOf(item.decision)<0)return 'Choose confirmed, held or not applicable.';
    if(item.decision==='confirmed'){
      if(!item.reference.trim())return 'Record the compliance or policy reference for this item.';
      if(!item.note.trim()&&!item.reason.trim())return 'Record how this item is applied to the schema.';
    }
    if(item.decision==='held'){
      if(!knownActor(sys,item.pendingOwner)||!item.pendingAction.trim())return 'A held protection item needs a known owner and action.';
    }
    if(item.decision==='not applicable'&&!item.reason.trim())return 'Record why this item does not apply.';
    return null;
  }
  function saveModelContract(sys,kind,item,opts) {
    var reason=modelGuard(sys,opts);if(reason)return {ok:false,reason:reason};
    if(!item||typeof item!=='object'||Array.isArray(item))return {ok:false,reason:'A contract object is required.'};
    var v=U.clone(modelVersion(sys));if(!v)return {ok:false,reason:'Prepare a current data model version first.'};
    if(kind==='field'){
      var next=modelText(item,MODEL_FIELD_KEYS);next.ref=item.ref;
      reason=modelFieldReason(sys,v,next);if(reason)return {ok:false,reason:reason};
      next.by=opts.by;next.at=Date.now();next.reviewed=true;
      v.fields=v.fields||{};v.fields[next.ref]=next;
    } else if(kind==='relation'){
      var rel=modelText(item,MODEL_RELATION_KEYS);rel.id=item.id;rel.from=item.from;rel.to=item.to;
      reason=modelRelationReason(sys,v,rel);if(reason)return {ok:false,reason:reason};
      rel.by=opts.by;rel.at=Date.now();rel.reviewed=true;
      v.relations=v.relations||{};v.relations[rel.id]=rel;
    } else if(kind==='protection'){
      var p=modelText(item,MODEL_PROTECTION_KEYS);p.id=item.id;p.title=item.title;p.detail=item.detail;
      reason=modelProtectionReason(sys,v,p);if(reason)return {ok:false,reason:reason};
      p.by=opts.by;p.at=Date.now();p.reviewed=!(p.pendingOwner||p.pendingAction);
      v.protection=v.protection||{};v.protection[p.id]=p;
    } else if(kind==='migration'){
      var mig=modelText(item,MODEL_MIGRATION_KEYS);
      reason=modelMigrationReason(sys,v,mig);if(reason)return {ok:false,reason:reason};
      mig.by=opts.by;mig.at=Date.now();mig.reviewed=true;
      v.migration=mig;
    } else return {ok:false,reason:'Unknown contract kind.'};
    return publishModel(sys,v,opts.by);
  }
  /* One visible batch review records each included decision separately; nothing is signed automatically. */
  function saveModelContracts(sys,kind,items,opts) {
    var reason=modelGuard(sys,opts);if(reason)return {ok:false,reason:reason};
    if(!Array.isArray(items)||!items.length)return {ok:false,reason:'Select at least one contract to review.'};
    var v=U.clone(modelVersion(sys));if(!v)return {ok:false,reason:'Prepare a current data model version first.'};
    for(var i=0;i<items.length;i++){
      var item=items[i];
      if(kind==='field'){
        var next=modelText(item,MODEL_FIELD_KEYS);next.ref=item.ref;
        reason=modelFieldReason(sys,v,next);if(reason)return {ok:false,reason:reason};
        next.by=opts.by;next.at=Date.now();next.reviewed=true;
        v.fields=v.fields||{};v.fields[next.ref]=next;
      } else if(kind==='relation'){
        var rel=modelText(item,MODEL_RELATION_KEYS);rel.id=item.id;rel.from=item.from;rel.to=item.to;
        reason=modelRelationReason(sys,v,rel);if(reason)return {ok:false,reason:reason};
        rel.by=opts.by;rel.at=Date.now();rel.reviewed=true;
        v.relations=v.relations||{};v.relations[rel.id]=rel;
      } else return {ok:false,reason:'Unknown contract kind.'};
    }
    return publishModel(sys,v,opts.by);
  }
  function modelReasons(sys,id) {
    var v=modelVersion(sys,id),out=[];
    if(!currentMappingApproval(sys))out.push('Current Field mapping approval is required.');
    if(!v||v.projectId!==sys.id||!v.lineage)return out.concat(['Prepare a current data model version.']);
    if(!modelInputsCurrent(sys,v))out.push('The ER diagram inputs changed. Preview and apply a refresh.');
    v.lineage.targets.forEach(function(t){
      var f=v.fields&&v.fields[t.ref];
      if(!f){out.push(t.ref+': review this target column.');return;}
      if(!f.reviewed||!knownActor(sys,f.by)){out.push(t.ref+': human contract review is required.');return;}
      var reason=modelFieldReason(sys,v,f);if(reason)out.push(t.ref+': '+reason);
    });
    (v.lineage.relations||[]).forEach(function(r){
      var id2=r.from+'>'+r.to,rel=v.relations&&v.relations[id2];
      if(!rel){out.push(id2+': review this relationship.');return;}
      if(!rel.reviewed||!knownActor(sys,rel.by)){out.push(id2+': human contract review is required.');return;}
      var reason=modelRelationReason(sys,v,rel);if(reason)out.push(id2+': '+reason);
    });
    if(!v.migration||!v.migration.reviewed||modelMigrationReason(sys,v,v.migration))out.push('Record the migration revision, parent revision, affected fields, transformation, constraint checks, recovery method and owner decision.');
    (v.lineage.protection||[]).forEach(function(p){
      var item=v.protection&&v.protection[p.id];
      if(!item){out.push(p.id+': review this data protection item.');return;}
      if(!item.reviewed||!knownActor(sys,item.by)){out.push(p.id+': human contract review is required.');return;}
      var reason=modelProtectionReason(sys,v,item);if(reason)out.push(p.id+': '+reason);
    });
    var destructive=Object.keys(v.relations||{}).some(function(id){return MODEL_DESTRUCTIVE_ACTIONS.indexOf(v.relations[id].referentialAction)>=0;});
    if(destructive&&(!v.migration||v.migration.destructive!=='yes'))out.push('A destructive referential action needs a destructive migration record with a named owner decision.');
    return out;
  }
  function currentModelApproval(sys) {
    var v=modelVersion(sys),store=sys.data&&sys.data.modelContracts;
    if(!v||!store||!modelInputsCurrent(sys,v)||!currentMappingApproval(sys))return false;
    return store.reviews.some(function(r){
      if(r.projectId!==sys.id||r.version!==v.id||r.basis!==v.basis||!knownActor(sys,r.by)||!r.at)return false;
      if(r.policy==='prototype')return !!(AIAE.prototypeApprovalsOpen&&JSON.stringify(r.snapshot)===JSON.stringify(v));
      return !!((AIAE.prototypeApprovalsOpen||r.by===dataReviewer(sys))&&!modelReasons(sys).length);
    });
  }
  function approveModel(sys,opts) {
    var reason=modelGuard(sys,opts);if(reason)return {ok:false,reason:reason};
    if(!AIAE.prototypeApprovalsOpen && opts.by!==(dataReviewer(sys)))return {ok:false,reason:'Only the configured Data Owner may approve this data model version.'};
    var reasons=modelReasons(sys);if(reasons.length&&!AIAE.prototypeApprovalsOpen)return {ok:false,reason:reasons[0]};
    var v=modelVersion(sys),review={projectId:sys.id,version:v.id,basis:v.basis,by:opts.by,at:Date.now()};
    if(AIAE.prototypeApprovalsOpen){review.policy='prototype';review.snapshot=U.clone(v);review.unresolved=U.clone(reasons);}
    modelStore(sys).reviews.push(review);
    artModel(sys,{status:'approved',version:v.id,approvedBy:opts.by,approvedAt:Date.now()});sync(sys);return {ok:true};
  }
  /* The whole Data stage sign-off stays a separate human decision. It never approves the schema for someone else. */
  function dataStageSignoff(sys,by,role) {
    if(!currentModelApproval(sys))return {ok:false,reason:'Current ER diagram approval is required before the data design sign-off.'};
    if(!currentFlowApproval(sys))return {ok:false,reason:'Current Business flow approval is required before the data design sign-off.'};
    if(!AIAE.lifecycle||!AIAE.lifecycle.approve)return {ok:false,reason:'The sign-off record is unavailable.'};
    var res=AIAE.lifecycle.approve(sys,'data',{by:by,role:role});
    if(!res||!res.ok)return {ok:false,reason:(res&&res.reason)||'Only a named Data design approver can record this decision.'};
    if(res.approved){
      if(sys.gates&&sys.gates.data)sys.gates.data.status='approved';
      if(AIAE.CHECKPOINTS&&sys.checkpoint&&AIAE.CHECKPOINTS.indexOf(sys.checkpoint)<AIAE.CHECKPOINTS.indexOf('data.approved'))sys.checkpoint='data.approved';
      if(AIAE.milestones&&AIAE.milestones.sync)AIAE.milestones.sync(sys);
      sync(sys);
    }
    return {ok:true,approved:!!res.approved,pending:res.pending||[]};
  }
  function mappings(sys, c) {
    if (mappingVersion(sys)) return mappingMaps(sys);
    c = c || currentMappingContent(sys);
    var s = st(sys);
    var out = [];
    ((c.map && c.map.mappings) || []).forEach(function (m) {
      var o = s.map[m.id] || {};
      var status = o.status || m.status;
      if (status === 'removed') return;
      out.push(Object.assign({}, m, { status: status, via: o.transform ? [o.transform] : (m.via || []), origin: 'ai', by: o.by || null, at: o.at || null, precedence: o.precedence || null, changed: !!o.transform }));
    });
    s.extra.forEach(function (m) { if (m.status !== 'removed') out.push(Object.assign({ via: [], confidence: null, usedIn: [], origin: 'user', samples: null }, m)); });
    return out;
  }
  function byId(sys, id, c) { return mappings(sys, c).filter(function (m) { return m.id === id; })[0] || null; }
  var RANK = { conflict: 3, suggested: 2, review: 2, confirmed: 1 };
  /* Per in-scope source field: 'mapped' | 'conflict' | 'unmapped' | 'not-needed' (+ best mapping). */
  function fieldStates(sys, c) {
    c = c || mappingContent(sys);
    var s = st(sys);
    var maps = mappings(sys, c);
    var out = {};
    scopeFields(c).forEach(function (ref) {
      var mine = maps.filter(function (m) { return m.from === ref; });
      var worst = null;
      mine.forEach(function (m) { if (!worst || (RANK[m.status] || 0) > (RANK[worst.status] || 0)) worst = m; });
      var v=mappingVersion(sys), excluded=v ? v.exclusions[ref] : null;
      var state = worst ? (worst.status === 'conflict' ? 'conflict' : 'mapped') : (excluded ? 'not-needed' : 'unmapped');
      out[ref] = { state: state, mapping: worst, all: mine };
    });
    return out;
  }
  function requiredOpen(sys, c) {
    c=c || mappingContent(sys);var v=mappingVersion(sys), maps=mappingMaps(sys);
    return (c.map.required || []).filter(function(r){return !maps.some(function(m){return m.to===r.field && m.status==='confirmed';}) && !(v && v.rules[r.field] && v.rules[r.field].reviewed);});
  }
  function counts(sys, c) {
    c = mappingContent(sys);
    var s = st(sys);
    var fs = fieldStates(sys, c);
    var refs = Object.keys(fs);
    var n = { scope: refs.length, mapped: 0, conflicts: 0, unmapped: 0, notNeeded: 0, confirmed: 0, suggested: 0, highConf: 0, requiredTotal: ((c.map && c.map.required) || []).length, requiredOpen: 0 };
    refs.forEach(function (r) {
      var x = fs[r];
      if (x.state === 'mapped') n.mapped++;
      else if (x.state === 'conflict') n.conflicts++;
      else if (x.state === 'not-needed') n.notNeeded++;
      else n.unmapped++;
    });
    mappings(sys, c).forEach(function (m) {
      if (m.status === 'confirmed') n.confirmed++;
      if (m.status === 'suggested') { n.suggested++; if ((m.confidence || 0) >= 90) n.highConf++; }
    });
    n.total = n.scope - n.notNeeded;
    n.requiredOpen = requiredOpen(sys, c).length;
    n.sourcesTotal = sourceList(sys).length;
    n.sourcesConfirmed = sourceList(sys).filter(function (x) { return currentSourceReview(sys,x.id); }).length;
    n.protectionTotal = (c.protection || []).length;
    var mv = modelVersion(sys);
    n.protectionChecked = mv ? Object.keys(mv.protection || {}).filter(function (id) { return !!(mv.protection[id] && mv.protection[id].reviewed); }).length : 0;
    n.matched = !!s.matched;
    n.done = !!mappingVersion(sys) && !mappingReasons(sys).length;
    return n;
  }
  function sync(sys) {
    if (!sys || !AIAE.lifecycle) return;
    var c = lib(sys);
    var n = counts(sys, c);
    var L = AIAE.lifecycle;
    L.setMilestone(sys, 'data', 'sourcesConfirmed', n.sourcesTotal ? n.sourcesConfirmed / n.sourcesTotal : 0);
    var denom = n.total + n.requiredTotal;
    L.setMilestone(sys, 'data', 'fieldsMapped', n.matched && denom ? (n.mapped + (n.requiredTotal - n.requiredOpen)) / denom : 0);
    L.setMilestone(sys, 'data', 'conflictsResolved', n.matched && n.conflicts === 0 ? 1 : 0);
    L.setMilestone(sys, 'data', 'protectionChecked', n.protectionTotal ? n.protectionChecked / n.protectionTotal : 0);
    /* The three data designs are approved one by one; each approval is its own artifact status. */
    [['mappingApproved', 'art-data-mapping'], ['flowApproved', 'art-data-flow'], ['erApproved', 'art-database-design']].forEach(function (p) {
      var a = L.artifact(sys, p[1]);
      L.setMilestone(sys, 'data', p[0], p[1]==='art-data-mapping' ? (currentMappingApproval(sys) ? 1 : 0) : p[1]==='art-data-flow' ? (currentFlowApproval(sys) ? 1 : 0) : (currentModelApproval(sys) ? 1 : 0));
    });
  }
  function who() { var s = AIAE.store && AIAE.store.get(); return (s && s.session && s.session.userId) || 'p-priya'; }
  /* ---- mutators (call inside a store commit or a hook) */
  function setMap(sys, id, patch) { var s = st(sys); s.map[id] = Object.assign({}, s.map[id] || {}, patch); }
  function accept(sys, id, opts) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function acceptHigh(sys, opts) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function remove(sys, id) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function restore(sys, id) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function changeTransform(sys, id, tId) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function resolveConflict(sys, id, precedence, opts) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function connect(sys, fromRef, toRef, opts) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function markNotNeeded(sys, ref, reason) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function undoNotNeeded(sys, ref) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function decideRequired(sys, ref, how, opts) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function undoRequired(sys, ref) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function confirmSource(sys, id, opts) {
    opts = opts || {}; var by=opts.by, reasons=sourceReasons(sys,id);
    var rec=sourceRecord(sys,id);
    if (!rec || rec.projectId!==sys.id || opts.projectId!==sys.id || Number(opts.version)!==rec.version) reasons.unshift('The source changed. Review its current project version.');
    var RM=AIAE.requirementsModel;
    if (!RM || !RM.currentRequirementsApproval || !RM.currentRequirementsApproval(sys)) reasons.unshift('Approve the current Requirements first.');
    if (!knownActor(sys,by)) reasons.unshift('A known project reviewer must confirm this source.');
    if (reasons.length) return {ok:false,reasons:reasons};
    var s=st(sys);
    if (!s.sourceRecords[id]) s.sourceRecords[id]=U.clone(rec);
    s.sourceRecords[id].review={by:by,at:opts.at || Date.now(),version:rec.version,sourceRef:rec.sourceRef};
    s.sources[id]={status:'confirmed',at:s.sourceRecords[id].review.at,by:by,version:rec.version}; sync(sys);
    return {ok:true,review:s.sourceRecords[id].review};
  }
  function unconfirmSource(sys, id, opts) { var s=st(sys), rec=s.sourceRecords[id]; opts=opts || {}; if (!rec || !rec.review || opts.projectId!==sys.id || Number(opts.version)!==rec.version || !knownActor(sys,opts.by)) return false; rec.history=rec.history || []; rec.history.push({version:rec.version,review:U.clone(rec.review)}); rec.review=null; s.sources[id]={status:'found',at:Date.now()}; sync(sys); return true; }
  function confirmAll(sys, opts) {
    if (!AIAE.prototypeApprovalsOpen) return {ok:false,reasons:['Review each source individually.']};
    opts=opts||{};
    if (!sys || opts.projectId!==sys.id || opts.basis!==mappingBasis(sys)) return {ok:false,reasons:['The source list changed. Review the current version.']};
    var ids=opts.sourceIds===undefined?sourceList(sys).map(function(src){return src.id;}):opts.sourceIds;
    if(!Array.isArray(ids)||!ids.length||new Set(ids).size!==ids.length||ids.some(function(id){return !sourceDef(sys,id);}))return {ok:false,reasons:['Select at least one source from this project.']};
    var candidate=Object.assign({},sys,{data:Object.assign({},sys.data,{selectedSourceIds:ids})});
    var reasons=sourceReadiness(candidate,true), RM=AIAE.requirementsModel;
    if (!AIAE.prototypeApprovalsOpen && (!RM || !RM.currentRequirementsApproval || !RM.currentRequirementsApproval(sys))) reasons.push('Approve the current Requirements first.');
    if (!knownActor(sys,opts.by)) reasons.push('Sign in to approve these sources.');
    if (reasons.length) return {ok:false,reasons:reasons};
    var sources=sourceList(candidate);
    // Validate every record before recording the single review across the source list.
    if (sources.some(function(src){return sourceRecord(sys,src.id).projectId!==sys.id;})) return {ok:false,reasons:['Review sources from this project only.']};
    var at=Date.now();
    recordSourceVersion(sys,opts.by);
    st(sys).selectedSourceIds=ids.slice();
    sources.forEach(function(src){confirmSource(sys,src.id,{projectId:sys.id,version:sourceRecord(sys,src.id).version,by:opts.by,at:at});});
    var data=st(sys);
    data.sourceApprovals=data.sourceApprovals||[];
    var review={projectId:sys.id,number:data.sourceApprovals.length+1,by:opts.by,at:at,basis:mappingBasis(sys),selectedSourceIds:ids.slice(),sources:sources.map(function(src){return U.clone(sourceRecord(sys,src.id));})};
    data.sourceApprovals.push(review);
    recordSourceVersion(sys,opts.by);
    return {ok:true,review:review};
  }
  function addSource(sys, src) {
    if (!src || !knownActor(sys,src.by)) return null;
    var s = st(sys);
    var id = 'src-added-' + (s.added.length + 1);
    var rec = Object.assign({ id: id, direction: 'in', icon: 'database', fieldCount: 0, at: Date.now(), by: who() }, src, { id: id, status:'needs-review', fieldCount:0, added:true });
    recordSourceVersion(sys,src.by);
    s.added.push(rec);
    sync(sys);
    recordSourceVersion(sys,src.by);
    return rec;
  }
  function setProtection(sys, id, on) { var s = st(sys); s.protection[id] = !!on; sync(sys); }
  /* Where a data-model field gets its value: {kind:'mapped'|'rule'|'derived'|'system'|'ref'|'none', refs:[], note}. */
  function provenance(sys, entityId, fieldId, c) {
    c = c || lib(sys);
    var ref = entityId + '.' + fieldId;
    var fld = targetField(c, ref) || {};
    var maps = mappings(sys, c).filter(function (m) { return m.to === ref; });
    if (maps.length) return { kind: 'mapped', refs: maps.map(function (m) { return m.from; }), statuses: maps.map(function (m) { return m.status; }) };
    var s = st(sys);
    var reqd = ((c.map && c.map.required) || []).filter(function (r) { return r.field === ref; })[0];
    if (reqd && s.required[ref]) return { kind: 'rule', refs: [], note: reqd.ruleResult };
    if (fld.prov === 'system') return { kind: 'system', refs: [], note: fld.provNote || 'Set by the system' };
    if (fld.prov === 'derived') return { kind: 'derived', refs: [], note: fld.provNote || 'Worked out by a rule' };
    if (fld.prov === 'ref') return { kind: 'ref', refs: [], note: fld.provNote || 'Reference list' };
    if (fld.prov) return { kind: 'mapped', refs: [fld.prov], statuses: ['confirmed'] };
    return { kind: 'none', refs: [], note: fld.note || (reqd ? reqd.why : 'No source yet') };
  }
  /* Display label of a source field ref: "T_YEC_QUOTE_MST.MAIL_ID". */
  function refLabel(c, ref) {
    var r = splitRef(ref);
    var n = nodeOf(c, r.node);
    if (n) { var src = (c.sources || []).filter(function (x) { return x.id === n.source; })[0]; return ((src && src.table && /^[A-Z_]+$/.test(src.table)) ? src.table : (src ? src.system : n.title)) + '.' + r.field; }
    var e = entityOf(c, r.node);
    if (e) { var fl = (e.fields || []).filter(function (x) { return x.id === r.field; })[0]; return e.title + ' · ' + (fl ? fl.label : r.field); }
    return ref;
  }
  function href(sys, view) { return 'data.html?sys=' + encodeURIComponent(sys.id) + '&view=' + (view || 'mapping'); }
  function artMapping(sys, patch) {
    return AIAE.lifecycle.upsertArtifact(sys, Object.assign({ id: 'art-data-mapping', kind: 'data-mapping', title: 'Data mapping', stage: 'data', version: (sys.revision && sys.revision.working) || 1, href: href(sys, 'mapping'), builtFrom: ['art-mapping-draft', 'art-source-register', 'art-requirements'] }, patch || {}));
  }
  function artFlow(sys, patch) {
    return AIAE.lifecycle.upsertArtifact(sys, Object.assign({ id: 'art-data-flow', kind: 'data-flow', title: 'Data-flow diagram', stage: 'data', version: (sys.revision && sys.revision.working) || 1, href: href(sys, 'flow'), builtFrom: ['art-data-mapping', 'art-requirements'] }, patch || {}));
  }
  /* Approves one of the three data designs (or sends it back to draft). Call inside a store commit or a hook. */
  function approveDesign(sys, id, by, at, opts) {
    if(id==='art-data-mapping')return approveMapping(sys,opts || {by:by});
    if(id==='art-data-flow')return approveFlow(sys,opts || {by:by});
    if(id==='art-database-design')return approveModel(sys,opts || {by:by});
    var art = AIAE.lifecycle.artifact(sys, id);
    if (!art) return null;
    art.status = 'approved'; art.approvedBy = by || who(); art.approvedAt = at || Date.now();
    sync(sys);
    return art;
  }
  function reopenDesign(sys, id, opts) {
    if(id==='art-data-mapping')return newMappingDraft(sys,opts || {});
    if(id==='art-data-flow')return newFlowDraft(sys,opts || {});
    if(id==='art-database-design')return newModelDraft(sys,opts || {});
    var art = AIAE.lifecycle.artifact(sys, id);
    if (!art || art.status !== 'approved') return null;
    art.status = 'draft'; art.approvedBy = null; art.approvedAt = null; art.updatedAt = Date.now();
    sync(sys);
    return art;
  }
  function designApproved(sys, id) { if(id==='art-data-mapping')return currentMappingApproval(sys);if(id==='art-data-flow')return currentFlowApproval(sys);if(id==='art-database-design')return currentModelApproval(sys);var a = AIAE.lifecycle.artifact(sys, id); return !!(a && a.status === 'approved'); }
  function artModel(sys, patch) {
    return AIAE.lifecycle.upsertArtifact(sys, Object.assign({ id: 'art-database-design', kind: 'database-design', title: 'ER diagram', stage: 'data', version: (sys.revision && sys.revision.working) || 1, href: href(sys, 'model'), builtFrom: ['art-data-mapping', 'art-requirements'] }, patch || {}));
  }
  /* Applies the library's decisions that turn data.mapping into data.model (idempotent). */
  function completeMapping(sys, c, t, by) { return {ok:false,reason:'Use the versioned mapping contract editor.'}; }

  function useVersion(sys,key,version,by) {
    if (key === 'mapping' && version.basis === mappingBasis(sys)) return publishMapping(sys,version,by);
    if (key === 'flow' && version.basis === flowBasis(sys)) return publishFlow(sys,version,by);
    if (key === 'schema' && modelInputsCurrent(sys,version)) return publishModel(sys,version,by);
    return {ok:false,reason:'This version uses different inputs. Review the latest version or request changes to it.'};
  }
  AIAE.dataDesignModel = {
    useVersion: useVersion,
    flowVersion:flowVersion, flowBasis:flowBasis, flowOptions:flowOptions, flowRefreshPreview:flowRefreshPreview, refreshFlow:refreshFlow, newFlowDraft:newFlowDraft, saveFlowStage:saveFlowStage, removeFlowStage:removeFlowStage, flowReasons:flowReasons, flowStageHeld:flowStageHeld, currentFlowApproval:currentFlowApproval, approveFlow:approveFlow, FLOW_TEXT:FLOW_TEXT,
    mappingVersion:mappingVersion, mappingContent:mappingContent, mappingMaps:mappingMaps, mappingBasis:mappingBasis, mappingOptions:mappingOptions, mappingRefreshPreview:mappingRefreshPreview, refreshMapping:refreshMapping, newMappingDraft:newMappingDraft, saveMappingDecision:saveMappingDecision, mappingReasons:mappingReasons, currentMappingApproval:currentMappingApproval, approveMapping:approveMapping, CONTRACT_KEYS:CONTRACT_KEYS,
    modelVersion:modelVersion, modelBasis:modelBasis, modelInputsCurrent:modelInputsCurrent, modelOptions:modelOptions, modelRefreshPreview:modelRefreshPreview, refreshModel:refreshModel, newModelDraft:newModelDraft,
    saveModelContract:saveModelContract, saveModelContracts:saveModelContracts, modelReasons:modelReasons, currentModelApproval:currentModelApproval, approveModel:approveModel, dataStageSignoff:dataStageSignoff,
    MODEL_FIELD_KEYS:MODEL_FIELD_KEYS, MODEL_RELATION_KEYS:MODEL_RELATION_KEYS, MODEL_MIGRATION_KEYS:MODEL_MIGRATION_KEYS, MODEL_PROTECTION_KEYS:MODEL_PROTECTION_KEYS,
    lib: lib, state: st, splitRef: splitRef, nodeOf: nodeOf, entityOf: entityOf, sourceField: sourceField, targetField: targetField,
    transformOf: transformOf, compatible: compatible, scopeFields: scopeFields, mappings: mappings, byId: byId, fieldStates: fieldStates,
    requiredOpen: requiredOpen, counts: counts, sync: sync, accept: accept, acceptHigh: acceptHigh, remove: remove, restore: restore,
    changeTransform: changeTransform, resolveConflict: resolveConflict, connect: connect, markNotNeeded: markNotNeeded, undoNotNeeded: undoNotNeeded,
    decideRequired: decideRequired, undoRequired: undoRequired, confirmSource: confirmSource, unconfirmSource: unconfirmSource, confirmAll: confirmAll,
    addSource: addSource, allSources: allSources, sourceList: sourceList, sourceRecord: sourceRecord, saveSource: saveSource, sourceReasons: sourceReasons, sourceReadiness: sourceReadiness, currentSourceReview: currentSourceReview,
    setProtection: setProtection, provenance: provenance, refLabel: refLabel, href: href, artMapping: artMapping, artModel: artModel, artFlow: artFlow, approveDesign: approveDesign, reopenDesign: reopenDesign, designApproved: designApproved,
    completeMapping: completeMapping, TYPE_GROUP: TYPE_GROUP
  };

  /* ================================================================ stage init, checkpoints, jobs */
  AIAE.defineStageInit('data', function () { return freshSlice(); });

  AIAE.onCheckpoint('data.sources', function (sys) { st(sys); sync(sys); });
  AIAE.onCheckpoint('data.mapping', function (sys, content, market, t) {
    var s = st(sys);
    var by = dataReviewer(sys);
    (content.sources || []).forEach(function (x) { s.sources[x.id] = { status: 'confirmed', at: t, by: by }; });
    s.matched = true;
    artMapping(sys, { status: 'draft', at: t });
    sync(sys);
  });
  AIAE.onCheckpoint('data.model', function (sys, content, market, t) {
    var owner = dataReviewer(sys);
    /* Reaching the ER diagram does not approve anything: each design keeps its own exact-version review. */
    if (currentMappingApproval(sys)) artMapping(sys, { status: 'approved', approvedBy: owner, approvedAt: t - 2 * 60e3, at: t });
    if (currentFlowApproval(sys)) artFlow(sys, { status: 'approved', approvedBy: owner, approvedAt: t - 60e3, at: t });
    artModel(sys, { status: 'draft', version: null, approvedBy: null, approvedAt: null, at: t + 1 });
    sync(sys);
  });
  AIAE.onCheckpoint('data.approved', function (sys, content, market, t) {
    var s = st(sys);
    completeMapping(sys, content, t);
    mappings(sys, content).forEach(function (m) { if (m.status === 'suggested') setMap(sys, m.id, { status: 'confirmed', by: dataReviewer(sys), at: t }); });
    var g = sys.gates.data || {};
    var appr = { status: 'approved', approvedBy: g.approvedBy || (dataReviewer(sys)), approvedAt: g.approvedAt || t };
    /* Each artifact is only marked approved when its own current, exact-version review exists. */
    if (currentMappingApproval(sys)) artMapping(sys, Object.assign({ at: t }, appr));
    if (currentFlowApproval(sys)) artFlow(sys, Object.assign({ at: t }, appr));
    if (currentModelApproval(sys)) artModel(sys, Object.assign({ at: t + 1 }, appr));
    sync(sys);
  });

  AIAE.defineJob('data.prepare', {
    agent: 'data-mapping', title: 'Preparing data design',
    canStart: function (sys) { var RM=AIAE.requirementsModel; return !!(RM && RM.currentRequirementsApproval && RM.currentRequirementsApproval(sys)); },
    signature: function (sys) { var r=sys.requirements || {}, g=sys.gates && sys.gates.requirements || {}; return JSON.stringify([sys.id,r.version,g.version,g.approvedAt,g.approvedBy]); },
    steps: function (sys, c) {
      return [
        { id: 'requirements', label: 'Reading the approved requirements', ms: 850 },
        { id: 'sources', label: 'Identifying lead sources and destinations', ms: 1050 },
        { id: 'workspace', label: 'Preparing the data source review', ms: 900 }
      ];
    },
    complete: function (sys) {
      var RM=AIAE.requirementsModel;
      if (!RM || !RM.currentRequirementsApproval || !RM.currentRequirementsApproval(sys)) { sys.dataPreparationHold={at:Date.now(),reason:'Current requirements approval changed during preparation.'}; return; }
      delete sys.dataPreparationHold;
      st(sys);
      sys.checkpoint = 'data.sources';
      sync(sys);
      AIAE.model.refreshGates(sys);
    }
  });

  AIAE.defineJob('data.match', {
    agent: 'data-mapping', title: 'Matching your fields',
    canStart: function (sys) { return sourceReadiness(sys).length === 0; },
    signature: mappingBasis,
    steps: function (sys) { return [
      {id:'read',label:'Reading reviewed source field lists',ms:900,detail:'Local contract preparation only'},
      {id:'propose',label:'Listing applicable reference proposals',ms:900,detail:'No model call, sample inspection or execution'},
      {id:'review',label:'Preparing individual mapping decisions',ms:900,detail:'Human review required'}
    ]; },
    complete: function (sys) {
      if(sourceReadiness(sys).length){sys.dataMatchingHold={at:Date.now(),reasons:sourceReadiness(sys)};return;}
      delete sys.dataMatchingHold;
      // Append a prototype refresh when inputs change; earlier snapshots remain untouched.
      var current=mappingVersion(sys);
      if(!current||AIAE.prototypeApprovalsOpen&&current.basis!==mappingBasis(sys))publishMapping(sys,mappingRefreshPreview(sys),null);
      sync(sys);
    }
  });
  AIAE.defineJob('data.flow', {
    agent:'data-flow',title:'Preparing local flow contracts',
    canStart:function(sys){return !AIAE.preview && currentMappingApproval(sys);},
    signature:function(sys){var v=flowVersion(sys);return JSON.stringify([flowBasis(sys),v && v.id,currentMappingApproval(sys)]);},
    steps:function(){return [
      {id:'basis',label:'Reading the approved mapping snapshot',ms:900,detail:'Local records only'},
      {id:'lineage',label:'Listing source, rule and target bindings',ms:900,detail:'No remote service or record execution'},
      {id:'holds',label:'Preparing human review and no-output holds',ms:900,detail:'Reference stages remain proposals'}
    ];},
    complete:function(sys){if(!currentMappingApproval(sys))return;var current=flowVersion(sys);if(!current||AIAE.prototypeApprovalsOpen&&current.basis!==flowBasis(sys))publishFlow(sys,flowRefreshPreview(sys),null);sync(sys);}
  });
  AIAE.defineJob('data.model', {
    agent: 'schema', title: 'Preparing the Entity Relationship Diagram (ERD)',
    canStart:function(sys){return !AIAE.preview && currentMappingApproval(sys);},
    signature:function(sys){return modelBasis(sys);},
    steps: function (sys, c) {
      return [
        { id: 'entities', label: 'Listing the canonical entity structures', ms: 1000, detail: 'Reference entity skeleton; no table is created' },
        { id: 'relations', label: 'Listing relationships for review', ms: 1200, detail: 'Cardinality, unique constraints and duplicate policy need a human decision' },
        { id: 'provenance', label: 'Tracing field-level provenance from the approved mapping', ms: 1100, detail: 'Source-to-target field lineage' },
        { id: 'protection', label: 'Preparing the data protection review items', ms: 900, detail: 'Personal data and retention are confirmed by a reviewer' }
      ];
    },
    complete: function (sys) {
      if(!currentMappingApproval(sys))return;
      /* The job prepares a reviewable draft only. It never applies policies, migrations or records. */
      if(!modelInputsCurrent(sys,modelVersion(sys))){var draft=modelDraft(sys);if(draft)publishModel(sys,draft,null);}
      sync(sys);
    }
  });
  AIAE.defineJob('data.revise', {
    agent: 'schema', title: 'Revising the data design',
    steps: function () {
      return [
        { id: 'read', label: 'Reading your change request', ms: 900, detail: 'What should change and why' },
        { id: 'model', label: 'Updating the data model', ms: 1500, detail: 'Fields, keys and relationships' },
        { id: 'trace', label: 'Re-checking where each field comes from', ms: 1200, detail: 'Mappings and rules' },
        { id: 'protect', label: 'Checking the data protection items still hold', ms: 900, detail: 'Personal data and retention' }
      ];
    },
    complete: function (sys, c) {
      var s = st(sys);
      var g = sys.gates.data || {};
      var cr = g.changeRequests ? g.changeRequests[g.changeRequests.length - 1] : null;
      var item = cr && cr.items && cr.items[0] ? cr.items[0] : {};
      s.revision = { at: Date.now(), added: U.clone((c.revision && c.revision.added) || []), changed: U.clone((c.revision && c.revision.changed) || []), note: (c.revision && c.revision.note) || 'Revised from your request.', problem: item.problem || '', outcome: item.outcome || '' };
      /* A revision produces a new reviewable draft; it never re-approves the previous version. */
      if(currentMappingApproval(sys)){var draft=modelDraft(sys);if(draft)publishModel(sys,draft,null);}
      artModel(sys, { status: 'draft', updatedAt: Date.now() });
      sync(sys);
    }
  });
})();
