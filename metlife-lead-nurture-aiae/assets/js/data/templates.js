/* AIAE Lead Nurturing — data/templates.js. Owner: package B2.
 * Wizard templates (AIAE.defineTemplate). The wizard reads: market, systemType (one of the 5 type cards), name/shortName,
 * sources (setup data-source ids), channels (channel ids), scenarios, products, handoff (destination id), goal, kpis and
 * docs ({checklistItemId: docId}) to prefill the starting-documents checklist. model.templateSpine() builds the system
 * spine from the matching seed (same id) or from the spine fields below. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var JP_FLOW = [
    { id: 'capture', label: 'Newsletter / quote sign-up' }, { id: 'consent', label: 'Consent check (OPT_IN)' },
    { id: 'routing', label: 'Journey routing' }, { id: 'nurture', label: 'Email-based lead management system' },
    { id: 'priority', label: 'Priority score' }, { id: 'handoff', label: 'Advisor handoff' }
  ];
  var JP_DOCS = {
    brd: 'doc-jp-brd', journeys: 'doc-jp-journeys', consent: 'doc-jp-consent', fields: 'doc-jp-schema',
    tests: 'doc-jp-uat', notes: 'doc-jp-workshop'
  };
  var IN_DOCS = {
    brd: 'doc-in-brd', journeys: 'doc-in-journeys', consent: 'doc-in-consent', fields: 'doc-in-intake', notes: 'doc-in-workshop'
  };

  /* ---------------------------------------------------------------- Japan */
  AIAE.defineTemplate({
    id: 'jp-newsletter', market: 'JP', workspaceId: 'ws-jp-digital-sales', hero: true,
    title: 'Newsletter & quote subscriber lead management system', summary: 'Route newsletter and quote sign-ups into email journeys and hand engaged leads to advisors.',
    systemType: 'subscriber', name: 'Japan Newsletter Subscriber Lead Management System with Consultation Handoff', shortName: 'Newsletter → Consultation',
    sourceIds: ['quote', 'consult', 'seminar', 'campaign', 'analytics', 'salesforce'], channelIds: ['email'],
    scenarios: ['Email newsletter subscriber', 'Brochure requester', 'OLB applicant', 'Seminar applicant'],
    products: ['Medical insurance', 'Savings / asset formation'], handoffId: 'salesforce',
    goal: 'More completed consultations within the same budget', kpis: ['Consultation requests per week', 'Time to advisor', 'Match the deployed Japan POC'],
    docs: JP_DOCS, flow: JP_FLOW, contentRef: 'jp-newsletter'
  });
  AIAE.defineTemplate({
    id: 'jp-consultation', market: 'JP', workspaceId: 'ws-jp-digital-sales',
    title: 'Consultation & web-to-call fast-track', summary: 'Move consultation and web-to-call requests to advisors quickly with a complete summary.',
    systemType: 'fasttrack', name: 'Japan Consultation Request Fast-Track', shortName: 'Consultation Fast-Track',
    description: 'Moves consultation and web-to-call requests to advisors quickly with a complete handoff summary.',
    sourceIds: ['consult', 'campaign', 'salesforce'], channelIds: ['email'], scenarios: ['Face-to-face consultation', 'Web-to-call'],
    products: ['Medical insurance', 'Term life'], handoffId: 'salesforce', goal: 'Faster handoff to advisors', kpis: ['Time to advisor'],
    docs: { brd: 'doc-jp-brd', consent: 'doc-jp-consent', fields: 'doc-jp-schema' }, contentRef: 'jp-newsletter',
    journeys: ['Face-to-face consultation', 'Web-to-call'], languages: ['Japanese'],
    flow: [{ id: 'capture', label: 'Consultation request' }, { id: 'consent', label: 'Consent check' }, { id: 'complete', label: 'Completeness check' }, { id: 'priority', label: 'Priority + assignment' }, { id: 'handoff', label: 'Advisor handoff' }]
  });
  AIAE.defineTemplate({
    id: 'jp-seminar', market: 'JP', workspaceId: 'ws-jp-digital-sales',
    title: 'Seminar & event follow-up', summary: 'Follow up brochure requesters and seminar applicants and pass ready leads to advisors.',
    systemType: 'seminar', name: 'Japan Brochure & Seminar Applicant Follow-up', shortName: 'Brochure & Seminar Follow-up',
    sourceIds: ['quote', 'seminar', 'campaign'], channelIds: ['email'], scenarios: ['Brochure requester', 'Seminar applicant'],
    products: ['Medical insurance', 'Retirement'], handoffId: 'queue', goal: 'More completed consultations within the same budget', kpis: ['Consultation requests per week'],
    docs: { brd: 'doc-jp-brd', journeys: 'doc-jp-journeys', consent: 'doc-jp-consent' }, contentRef: 'jp-newsletter'
  });

  /* ---------------------------------------------------------------- India */
  /* HERO (FEEDBACK_ROUND3): one India Lead Nurturing System; the seven journeys are workflows inside it (selectable
   * in the setup step). The three older India templates below are hidden and kept only as content references. */
  AIAE.defineTemplate({
    id: 'in-lead-nurturing', market: 'IN', workspaceId: 'ws-in-digital-marketing', hero: true,
    title: 'India Lead Management System', summary: 'One system for web and campaign leads, with workflows for every journey: young professional to web-to-call.',
    systemType: 'lead-nurturing', name: 'India Lead Management System', shortName: 'India Lead Management System',
    sourceIds: ['web', 'consentdb', 'campaign', 'smsprovider', 'salesforce'], channelIds: ['email', 'sms', 'whatsapp'],
    scenarios: ['Young professional', 'Life event', 'Senior customer', 'Dormant revival', 'Active buyer', 'Face-to-face consultation', 'Web-to-call'],
    products: ['Term life', 'Medical / health insurance', 'Retirement'], handoffId: 'salesforce',
    goal: 'More qualified leads reach sales, faster, within the contact rules', kpis: ['Survey completion', 'Time to sales', 'Proposed call-back target; confirm in discovery', 'Unsubscribe rate'],
    docs: { brd: 'doc-inl-brd', journeys: 'doc-inl-workflows', consent: 'doc-inl-consent', fields: 'doc-inl-fields', templates: 'doc-inl-templates', notes: 'doc-inl-workshop' },
    contentRef: 'in-lead-nurturing'
  });

  AIAE.defineTemplate({
    id: 'in-yp-lifeevent', market: 'IN', workspaceId: 'ws-in-digital-marketing', hidden: true,
    title: 'Young professional & life event lead management system', summary: 'Use the lead management system to follow up with consented web leads using approved messages and pass ready leads to sales.',
    systemType: 'capture', name: 'India Young Professional & Life Event Lead Management System', shortName: 'Young Professional & Life Event',
    sourceIds: ['web', 'consentdb', 'campaign', 'smsprovider', 'salesforce'], channelIds: ['email', 'sms'],
    scenarios: ['Young professional', 'Life event'], products: ['Term life', 'Medical / health insurance'], handoffId: 'sales',
    goal: 'Higher survey completion', kpis: ['Survey completion', 'Time to sales'], docs: IN_DOCS, contentRef: 'in-common'
  });
  AIAE.defineTemplate({
    id: 'in-web2call', market: 'IN', workspaceId: 'ws-in-digital-marketing', hidden: true,
    title: 'Web-to-call & face-to-face fast-track', summary: 'Move active buyers and call-back requests to sales with a complete record.',
    systemType: 'fasttrack', name: 'India Web-to-Call & Face-to-Face Fast-Track', shortName: 'Web-to-Call Fast-Track',
    sourceIds: ['web', 'consentdb', 'salesforce'], channelIds: ['email', 'sms'], scenarios: ['Active buyer', 'Web-to-call', 'Face-to-face consultation'],
    products: ['Term life', 'Retirement'], handoffId: 'sales', goal: 'Faster handoff to advisors / sales', kpis: ['Time to sales'],
    docs: { brd: 'doc-in-brd', consent: 'doc-in-consent', fields: 'doc-in-intake' }, contentRef: 'in-common'
  });
  AIAE.defineTemplate({
    id: 'in-senior-dormant', market: 'IN', workspaceId: 'ws-in-digital-marketing', hidden: true,
    title: 'Senior customer & dormant lead revival', summary: 'Re-engage quiet leads with consent rechecked before every message.',
    systemType: 'dormant', name: 'India Senior Customer & Dormant Lead Revival', shortName: 'Senior & Dormant Revival',
    sourceIds: ['web', 'consentdb', 'campaign', 'smsprovider', 'salesforce'], channelIds: ['email', 'sms', 'whatsapp'],
    scenarios: ['Senior customer', 'Dormant revival'], products: ['Retirement', 'Medical / health insurance'], handoffId: 'sales',
    goal: 'Re-engage dormant leads', kpis: ['Reply rate', 'Unsubscribe rate'], docs: { brd: 'doc-in-brd', consent: 'doc-in-consent', journeys: 'doc-in-journeys' }, contentRef: 'in-common'
  });
})();
