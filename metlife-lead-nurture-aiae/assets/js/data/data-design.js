/* AIAE Lead Nurturing — data/data-design.js. Owner: package B3.
 * Data stage (S16–S19): content libraries ('jp-newsletter' hero, 'in-common' India), the data slice (defineStageInit),
 * checkpoint hooks (data.sources, data.mapping, data.model, data.approved), jobs (data.match, data.revise) and
 * AIAE.dataDesignModel (pure helpers shared by the page, widgets, hooks and jobs; no DOM).
 * Hero numbers (HERO_SPEC §3): 7 sources, 21 in-scope fields; at data.mapping 18 mapped, 1 conflict (MAP-GENDER),
 * 2 not mapped yet, 1 required target without a source. Field refs are "node.FIELD" (sources) and "entity.field" (targets).
 *
 * Slice: sys.data = { sources:{[id]:{status:'found'|'confirmed',at}}, added:[source], matched, map:{[mapId]:{status,
 *   transform,precedence,by,at}}, extra:[mapping], notNeeded:{[ref]:reason}, required:{[ref]:{how,by,at}},
 *   protection:{[id]:bool}, revision } */
(function () {
  'use strict';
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
      lanes: [{ id: 'src', label: 'Sources' }, { id: 'sys', label: 'Lead nurturing system' }, { id: 'dst', label: 'Destinations' }],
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
            { lane: 'sys', title: 'Send nurture email', body: 'Up to 3 follow-ups · quiet hours 21:00–08:00 JST (proposed)', req: ['REQ-04', 'REQ-07'] },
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
      lanes: [{ id: 'src', label: 'Sources' }, { id: 'sys', label: 'Lead nurturing system' }, { id: 'dst', label: 'Destinations' }],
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
  function sourceList(sys) { return (lib(sys).sources || []).concat((sys.data && sys.data.added) || []); }
  function sourceDef(sys, id) { return sourceList(sys).filter(function (s) { return s.id === id; })[0] || null; }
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
  function knownActor(sys, id) { var p = id && AIAE.person(id), roles = p && p.roles && p.roles[sys.workspaceId] || []; return !!(p && roles.length && !(roles.length === 1 && roles[0] === 'viewer')); }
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
    s.sourceRecords[id] = next; s.sources[id] = { status:'found', at:next.updatedAt }; s.matched = false; sync(sys);
    return { ok:true, record:next };
  }
  function sourceReasons(sys, id) {
    var rec = sourceRecord(sys,id), out = [];
    if (!rec) return ['Source is not in this project.'];
    if (rec.sourceRef && rec.sourceRef !== 'manual') {
      var RM=AIAE.requirementsModel, choice=RM && RM.sourceChoices && RM.sourceChoices(sys).filter(function (s) { return s.id===rec.sourceRef; })[0];
      if (!choice || !choice.eligible) out.push('Linked Context source is held or no longer permitted.');
      else if (rec.sourceVersion && choice.version && rec.sourceVersion!==choice.version) out.push('Linked source version changed; review this record again.');
    }
    if (!rec.ownerId || !knownActor(sys,rec.ownerId)) out.push('Record a known project owner.');
    if ((rec.permittedUse !== 'contract-only' && rec.permittedUse !== 'synthetic-sample') || typeof rec.permissionNote !== 'string' || !rec.permissionNote.trim()) out.push('Record permitted use and its basis.');
    if (rec.file && rec.permittedUse !== 'synthetic-sample') out.push('Supplied local files require explicit permitted synthetic or non-production use.');
    if (!validFields(rec.fields,true)) out.push('Record unique fields with name, type and meaning.');
    if (rec.file && rec.file.kind === 'received' && (!Array.isArray(rec.fields) || !rec.fields.length)) out.push('Workbook received; define its fields manually before review.');
    if (rec.provenance === 'documented reference' && !rec.sourceRef) out.push('Link the approved document source.');
    if ((!rec.sourceVersion || !rec.sourceRef) && (!rec.pending || !knownActor(sys,rec.pending.ownerId) || !rec.pending.action)) out.push('Record a pending owner and action for missing source metadata.');
    return out;
  }
  function currentSourceReview(sys,id) { var rec=sourceRecord(sys,id); return !!(rec && rec.projectId===sys.id && rec.review && rec.review.version===rec.version && knownActor(sys,rec.review.by) && rec.review.at && !sourceReasons(sys,id).length); }
  function sourceReadiness(sys) {
    var out=[], RM=AIAE.requirementsModel;
    if (!RM || !RM.currentCasesApproval || !RM.currentCasesApproval(sys)) out.push('Approve the current Requirements and test cases before Data sources.');
    if (!sourceList(sys).length) out.push('Add at least one source record before mapping.');
    sourceList(sys).forEach(function (src) { var reasons=sourceReasons(sys,src.id); reasons.forEach(function (reason) { out.push(src.name + ': ' + reason); }); if (!reasons.length && !currentSourceReview(sys,src.id)) out.push(src.name + ': review and confirm this version.'); });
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
  /* Effective mappings: library mappings with the system's decisions applied, plus mappings people drew. */
  function mappings(sys, c) {
    c = c || lib(sys);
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
    c = c || lib(sys);
    var s = st(sys);
    var maps = mappings(sys, c);
    var out = {};
    scopeFields(c).forEach(function (ref) {
      var mine = maps.filter(function (m) { return m.from === ref; });
      var worst = null;
      mine.forEach(function (m) { if (!worst || (RANK[m.status] || 0) > (RANK[worst.status] || 0)) worst = m; });
      var state = worst ? (worst.status === 'conflict' ? 'conflict' : 'mapped') : (s.notNeeded[ref] ? 'not-needed' : 'unmapped');
      out[ref] = { state: state, mapping: worst, all: mine };
    });
    return out;
  }
  function requiredOpen(sys, c) {
    c = c || lib(sys);
    var s = st(sys);
    var maps = mappings(sys, c);
    return ((c.map && c.map.required) || []).filter(function (r) { return !s.required[r.field] && !maps.some(function (m) { return m.to === r.field; }); });
  }
  function counts(sys, c) {
    c = c || lib(sys);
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
    n.protectionChecked = (c.protection || []).filter(function (p) { return !!s.protection[p.id]; }).length;
    n.matched = !!s.matched;
    n.done = n.matched && n.unmapped === 0 && n.conflicts === 0 && n.requiredOpen === 0;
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
      L.setMilestone(sys, 'data', p[0], a && a.status === 'approved' ? 1 : 0);
    });
  }
  function who() { var s = AIAE.store && AIAE.store.get(); return (s && s.session && s.session.userId) || 'p-priya'; }
  /* ---- mutators (call inside a store commit or a hook) */
  function setMap(sys, id, patch) { var s = st(sys); s.map[id] = Object.assign({}, s.map[id] || {}, patch); }
  function accept(sys, id, opts) {
    opts = opts || {};
    var s = st(sys);
    var ex = s.extra.filter(function (m) { return m.id === id; })[0];
    if (ex) { ex.status = 'confirmed'; ex.by = opts.by || who(); ex.at = opts.at || Date.now(); }
    else setMap(sys, id, { status: 'confirmed', by: opts.by || who(), at: opts.at || Date.now() });
    sync(sys);
  }
  function acceptHigh(sys, opts) {
    var ids = mappings(sys).filter(function (m) { return m.status === 'suggested' && (m.confidence || 0) >= 90; }).map(function (m) { return m.id; });
    ids.forEach(function (id) { setMap(sys, id, { status: 'confirmed', by: (opts && opts.by) || who(), at: (opts && opts.at) || Date.now() }); });
    sync(sys);
    return ids;
  }
  function remove(sys, id) {
    var s = st(sys);
    var ex = s.extra.filter(function (m) { return m.id === id; })[0];
    if (ex) s.extra = s.extra.filter(function (m) { return m.id !== id; });
    else setMap(sys, id, { status: 'removed', by: who(), at: Date.now() });
    sync(sys);
  }
  function restore(sys, id) { var s = st(sys); if (s.map[id]) delete s.map[id]; sync(sys); }
  function changeTransform(sys, id, tId) {
    var s = st(sys);
    var ex = s.extra.filter(function (m) { return m.id === id; })[0];
    if (ex) { ex.via = tId ? [tId] : []; ex.status = 'confirmed'; }
    else setMap(sys, id, { transform: tId || null, status: 'confirmed', by: who(), at: Date.now() });
    sync(sys);
  }
  function resolveConflict(sys, id, precedence, opts) {
    var c = lib(sys);
    var m = ((c.map && c.map.mappings) || []).filter(function (x) { return x.id === id; })[0];
    var t = (opts && opts.at) || Date.now();
    var by = (opts && opts.by) || who();
    setMap(sys, id, { status: 'confirmed', precedence: precedence || (m && m.precedence && m.precedence[0].value) || null, by: by, at: t, resolved: true });
    if (m && m.conflictWith) setMap(sys, m.conflictWith, { status: 'confirmed', by: by, at: t });
    sync(sys);
  }
  function connect(sys, fromRef, toRef, opts) {
    var s = st(sys);
    var exists = mappings(sys).some(function (m) { return m.from === fromRef && m.to === toRef; });
    if (exists) return null;
    var max = 0;
    s.extra.forEach(function (x) { var k = Number(String(x.id).replace(/\D/g, '')); if (k > max) max = k; });
    var id = 'MAP-USER-' + String(max + 1).padStart(2, '0');
    var r = splitRef(fromRef);
    var m = { id: id, from: fromRef, to: toRef, via: (opts && opts.via) || [], status: 'confirmed', origin: 'user', by: (opts && opts.by) || who(), at: (opts && opts.at) || Date.now(), confidence: null, rationale: 'Drawn by you.', usedIn: [] };
    var un = ((lib(sys).map || {}).unmapped || []).filter(function (u) { return u.field === fromRef; })[0];
    if (un && un.suggest === toRef) m.rationale = 'Matches AIAE’s suggestion (' + un.confidence + '%).';
    s.extra.push(m);
    delete s.notNeeded[fromRef];
    if (r.node) { /* a required target that now has a source */ if (s.required[toRef]) delete s.required[toRef]; }
    sync(sys);
    return m;
  }
  function markNotNeeded(sys, ref, reason) { var s = st(sys); s.notNeeded[ref] = reason || 'Not needed in Version 1'; sync(sys); }
  function undoNotNeeded(sys, ref) { var s = st(sys); delete s.notNeeded[ref]; sync(sys); }
  function decideRequired(sys, ref, how, opts) { var s = st(sys); s.required[ref] = { how: how || 'rule', by: (opts && opts.by) || who(), at: (opts && opts.at) || Date.now() }; sync(sys); }
  function undoRequired(sys, ref) { var s = st(sys); delete s.required[ref]; sync(sys); }
  function confirmSource(sys, id, opts) {
    opts = opts || {}; var by=opts.by, reasons=sourceReasons(sys,id);
    var rec=sourceRecord(sys,id);
    if (!rec || rec.projectId!==sys.id || opts.projectId!==sys.id || Number(opts.version)!==rec.version) reasons.unshift('The source changed. Review its current project version.');
    var RM=AIAE.requirementsModel;
    if (!RM || !RM.currentCasesApproval || !RM.currentCasesApproval(sys)) reasons.unshift('Approve the current Requirements and test cases first.');
    if (!knownActor(sys,by)) reasons.unshift('A known project reviewer must confirm this source.');
    if (reasons.length) return {ok:false,reasons:reasons};
    var s=st(sys);
    if (!s.sourceRecords[id]) s.sourceRecords[id]=U.clone(rec);
    s.sourceRecords[id].review={by:by,at:opts.at || Date.now(),version:rec.version,sourceRef:rec.sourceRef};
    s.sources[id]={status:'confirmed',at:s.sourceRecords[id].review.at,by:by,version:rec.version}; sync(sys);
    return {ok:true,review:s.sourceRecords[id].review};
  }
  function unconfirmSource(sys, id, opts) { var s=st(sys), rec=s.sourceRecords[id]; opts=opts || {}; if (!rec || !rec.review || opts.projectId!==sys.id || Number(opts.version)!==rec.version || !knownActor(sys,opts.by)) return false; rec.history=rec.history || []; rec.history.push({version:rec.version,review:U.clone(rec.review)}); rec.review=null; s.sources[id]={status:'found',at:Date.now()}; sync(sys); return true; }
  function confirmAll() { return {ok:false,reasons:['Review each source individually.']}; }
  function addSource(sys, src) {
    if (!src || !knownActor(sys,src.by)) return null;
    var s = st(sys);
    var id = 'src-added-' + (s.added.length + 1);
    var rec = Object.assign({ id: id, direction: 'in', icon: 'database', fieldCount: 0, at: Date.now(), by: who() }, src, { id: id, status:'needs-review', fieldCount:0, added:true });
    s.added.push(rec);
    sync(sys);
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
  function approveDesign(sys, id, by, at) {
    var art = AIAE.lifecycle.artifact(sys, id);
    if (!art) return null;
    art.status = 'approved'; art.approvedBy = by || who(); art.approvedAt = at || Date.now();
    sync(sys);
    return art;
  }
  function reopenDesign(sys, id) {
    var art = AIAE.lifecycle.artifact(sys, id);
    if (!art || art.status !== 'approved') return null;
    art.status = 'draft'; art.approvedBy = null; art.approvedAt = null; art.updatedAt = Date.now();
    sync(sys);
    return art;
  }
  function designApproved(sys, id) { var a = AIAE.lifecycle.artifact(sys, id); return !!(a && a.status === 'approved'); }
  function artModel(sys, patch) {
    return AIAE.lifecycle.upsertArtifact(sys, Object.assign({ id: 'art-database-design', kind: 'database-design', title: 'ER diagram', stage: 'data', version: (sys.revision && sys.revision.working) || 1, href: href(sys, 'model'), builtFrom: ['art-data-mapping', 'art-requirements'] }, patch || {}));
  }
  /* Applies the library's decisions that turn data.mapping into data.model (idempotent). */
  function completeMapping(sys, c, t, by) {
    c = c || lib(sys);
    var s = st(sys);
    s.matched = true;
    mappings(sys, c).forEach(function (m) { if (m.status === 'conflict') resolveConflict(sys, m.id, null, { at: t, by: by }); });
    ((c.map && c.map.unmapped) || []).forEach(function (u) {
      var fs = fieldStates(sys, c)[u.field];
      if (fs && fs.state === 'unmapped' && u.suggest) connect(sys, u.field, u.suggest, { at: t, by: by });
    });
    ((c.map && c.map.required) || []).forEach(function (r) { if (requiredOpen(sys, c).some(function (x) { return x.field === r.field; })) decideRequired(sys, r.field, 'rule', { at: t, by: by }); });
    sync(sys);
  }

  AIAE.dataDesignModel = {
    lib: lib, state: st, splitRef: splitRef, nodeOf: nodeOf, entityOf: entityOf, sourceField: sourceField, targetField: targetField,
    transformOf: transformOf, compatible: compatible, scopeFields: scopeFields, mappings: mappings, byId: byId, fieldStates: fieldStates,
    requiredOpen: requiredOpen, counts: counts, sync: sync, accept: accept, acceptHigh: acceptHigh, remove: remove, restore: restore,
    changeTransform: changeTransform, resolveConflict: resolveConflict, connect: connect, markNotNeeded: markNotNeeded, undoNotNeeded: undoNotNeeded,
    decideRequired: decideRequired, undoRequired: undoRequired, confirmSource: confirmSource, unconfirmSource: unconfirmSource, confirmAll: confirmAll,
    addSource: addSource, sourceList: sourceList, sourceRecord: sourceRecord, saveSource: saveSource, sourceReasons: sourceReasons, sourceReadiness: sourceReadiness, currentSourceReview: currentSourceReview,
    setProtection: setProtection, provenance: provenance, refLabel: refLabel, href: href, artMapping: artMapping, artModel: artModel, artFlow: artFlow, approveDesign: approveDesign, reopenDesign: reopenDesign, designApproved: designApproved,
    completeMapping: completeMapping, TYPE_GROUP: TYPE_GROUP
  };

  /* ================================================================ stage init, checkpoints, jobs */
  AIAE.defineStageInit('data', function () { return freshSlice(); });

  AIAE.onCheckpoint('data.sources', function (sys) { st(sys); sync(sys); });
  AIAE.onCheckpoint('data.mapping', function (sys, content, market, t) {
    var s = st(sys);
    var by = sys.approvers && sys.approvers.dataOwner;
    (content.sources || []).forEach(function (x) { s.sources[x.id] = { status: 'confirmed', at: t, by: by }; });
    s.matched = true;
    artMapping(sys, { status: 'draft', at: t });
    sync(sys);
  });
  AIAE.onCheckpoint('data.model', function (sys, content, market, t) {
    var owner = sys.approvers && sys.approvers.dataOwner;
    completeMapping(sys, content, t, sys.approvers && sys.approvers.businessOwner);
    /* Reaching the ER diagram means the mapping and the data flow were already approved. */
    artMapping(sys, { status: 'approved', approvedBy: owner, approvedAt: t - 2 * 60e3, at: t });
    artFlow(sys, { status: 'approved', approvedBy: owner, approvedAt: t - 60e3, at: t });
    artModel(sys, { status: 'draft', at: t + 1 });
    sync(sys);
  });
  AIAE.onCheckpoint('data.approved', function (sys, content, market, t) {
    var s = st(sys);
    completeMapping(sys, content, t);
    mappings(sys, content).forEach(function (m) { if (m.status === 'suggested') setMap(sys, m.id, { status: 'confirmed', by: sys.approvers && sys.approvers.dataOwner, at: t }); });
    (content.protection || []).forEach(function (p) { s.protection[p.id] = true; });
    var g = sys.gates.data || {};
    var appr = { status: 'approved', approvedBy: g.approvedBy || (sys.approvers && sys.approvers.dataOwner), approvedAt: g.approvedAt || t };
    artMapping(sys, Object.assign({ at: t }, appr));
    artFlow(sys, Object.assign({ at: t }, appr));
    artModel(sys, Object.assign({ at: t + 1 }, appr));
    sync(sys);
  });

  AIAE.defineJob('data.prepare', {
    agent: 'data-mapping', title: 'Preparing data design',
    canStart: function (sys) { var RM=AIAE.requirementsModel; return !!(RM && RM.currentCasesApproval && RM.currentCasesApproval(sys)); },
    signature: function (sys) { var r=sys.requirements || {}, g=sys.gates && sys.gates.testCases || {}; return JSON.stringify([sys.id,r.version,r.cases && r.cases.inputVersion,g.version,g.approvedAt,g.approvedBy]); },
    steps: function (sys, c) {
      return [
        { id: 'requirements', label: 'Reading the approved requirements', ms: 850 },
        { id: 'sources', label: 'Identifying lead sources and destinations', ms: 1050 },
        { id: 'workspace', label: 'Preparing the data source review', ms: 900 }
      ];
    },
    complete: function (sys) {
      var RM=AIAE.requirementsModel;
      if (!RM || !RM.currentCasesApproval || !RM.currentCasesApproval(sys)) { sys.dataPreparationHold={at:Date.now(),reason:'Current test cases approval changed during preparation.'}; return; }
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
    signature: function (sys) { var r=sys.requirements || {}, g=sys.gates && sys.gates.testCases || {}; return JSON.stringify([sys.id,r.version,r.cases && r.cases.inputVersion,g.version,g.approvedAt,sourceList(sys).map(function(src){var rec=sourceRecord(sys,src.id);return [src.id,rec.version,rec.review && rec.review.at];})]); },
    steps: function (sys, c) {
      var n = ((c.map && c.map.nodes) || []).filter(function (x) { return !x.outOfScope; }).length;
      var total = (c.map && c.map.total) || scopeFields(c).length;
      var conf = ((c.map && c.map.mappings) || []).filter(function (m) { return m.status === 'conflict'; }).length;
      return [
        { id: 'read', label: 'Reading the field lists of ' + U.plural(n, 'source'), ms: 1100, detail: 'Schemas, samples and descriptions' },
        { id: 'compare', label: 'Comparing ' + total + ' fields with the lead nurturing data model', ms: 1500, detail: 'Names, formats and sample values' },
        { id: 'codes', label: 'Checking codes and types · ' + U.plural(conf, 'conflict') + ' found', ms: 1300, detail: 'Values that mean the same thing' },
        { id: 'gaps', label: 'Listing fields that still need a source', ms: 900, detail: 'Required fields first' }
      ];
    },
    complete: function (sys) { if (sourceReadiness(sys).length) { sys.dataMatchingHold={at:Date.now(),reasons:sourceReadiness(sys)}; return; } delete sys.dataMatchingHold; st(sys).matched = true; artMapping(sys, { status: 'draft' }); sync(sys); }
  });
  AIAE.defineJob('data.flow', {
    agent: 'data-flow', title: 'Tracing lead data flow',
    steps: function (sys, c) {
      return [
        { id: 'ingress', label: 'Analyzing lead ingress channels and payload schemas', ms: 1000, detail: 'Forms, webhooks, and sample files' },
        { id: 'match', label: 'Connecting identity matching and de-duplication gates', ms: 1100, detail: 'Phone and email de-duplication' },
        { id: 'routing', label: 'Wiring multi-channel journey routing & quiet hours', ms: 1200, detail: 'Consent verification before send' },
        { id: 'contracts', label: 'Validating stage input/output contracts for CRM handoff', ms: 900, detail: 'Ready leads to advisor queue' }
      ];
    },
    complete: function (sys) { if (!AIAE.lifecycle.artifact(sys, 'art-data-flow')) artFlow(sys, { status: 'draft' }); sync(sys); }
  });
  AIAE.defineJob('data.model', {
    agent: 'schema', title: 'Generating Entity Relationship Diagram (ERD)',
    steps: function (sys, c) {
      return [
        { id: 'entities', label: 'Compiling canonical entity structures', ms: 1000, detail: 'Lead, Profile, Consent, Event tables' },
        { id: 'relations', label: 'Establishing foreign keys and relational cardinality', ms: 1200, detail: '1:1 and 1:N relations' },
        { id: 'provenance', label: 'Tracing field-level provenance and source linkages', ms: 1100, detail: 'Source-to-target field lineage' },
        { id: 'protection', label: 'Applying MetLife data protection and retention policies', ms: 900, detail: 'PII masking and access control' }
      ];
    },
    complete: function (sys) { sync(sys); }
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
      artModel(sys, { status: 'draft', updatedAt: Date.now() });
      sync(sys);
    }
  });
})();
