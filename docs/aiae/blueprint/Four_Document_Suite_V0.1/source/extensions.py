"""Design implications of the revised BRD feature scope; not built integrations."""
from content import p, table, flow

PAGES={
 'SAD':('SAD-NEW','Architecture for the expanded feature set',
  p('MetLife’s business requirements define the lead-management functions each POC must demonstrate. These proposed components guide design within those functional boundaries, using MetLife-approved technology.')
  + flow([('Channels and business systems','Web, app, campaigns, advisors, CRM and policy systems.'),('Lead-management services','Identity, permission, scoring, routing, engagement and outcomes.'),('Human decisions and evidence','Approvals, exceptions, attribution and business reporting.')])
  + table(['Capability group','Required architecture'],[
   ('Campaigns and dynamic capture','Campaign planning and content services; approved publishing connectors; budget and schedule controls; web/app capture and visitor events.'),
   ('Lead and consent records','Channel adapters, validation and identity matching; an authoritative permission history; separate unresolved and confirmed customer states.'),
   ('Intent, scoring and priority','A signal-driven decision service with versioned rules/models, approved input data, visible confidence and human escalation.'),
   ('Routing and advisor ownership','A journey state machine, agent-link ownership, advisor directory/capacity, assignment records and response timers.'),
   ('Engagement and advisor support','Content review, channel delivery adapters, send-time permission checks, briefing and coaching tools with advisor oversight.'),
   ('Conversion and customer lifecycle','CRM, application, policy and servicing interfaces; permitted outcome events; nurture/revival and existing-customer journeys.'),
   ('Attribution and operational reporting','Consistent event identifiers and timestamps across source, lead, assignment, contact, application and outcome; decision and approval history.'),
  ])
  + p('AIAE builds and tests with available approved tools, sample data and mock market interfaces. For unavailable tools, it provides a draft approach describing the gap, dependencies and next steps. MetLife takes over after handover.')),
 'TDD':('TDD-NEW','Contracts for the expanded feature set',
  p('These proposed contracts guide POC development within MetLife’s agreed lead-management boundaries. Code inventories and earlier pilot specifications do not establish implementation of these capabilities.')
  + table(['Area','Contract and verification needed'],[
   ('Campaigns and capture','Campaign/version, channel, audience, approval, budget, schedule and source IDs; capture schema and visitor events. Verify unapproved publication and budget-limit handling.'),
   ('Identity and consent','Lead/customer ID, match confidence, consent purpose/channel, source, effective time and withdrawal history. Verify uncertain matches and withdrawal before queued contact.'),
   ('Scoring and next action','Input-event ID/time, allowed data, rule/model version, score, tier, confidence and reason. Verify signal updates, replay, stale events and human escalation.'),
   ('Routing and response time','Journey state, source/agent owner, advisor eligibility/capacity, assignment time and response deadline. Verify conflicting assignment, reassignment and overdue escalation.'),
   ('Messages and advisor tools','Content version, review decision, channel, scheduled/send times and provider receipt; briefing sources and coaching history. Verify permission, review gates and duplicate-send protection.'),
   ('Conversion and customer lifecycle','Application/status, outcome/reason, policy and servicing event contracts with permitted fields. Verify stalled cases, late outcomes and separation of dormant prospects from lapsed customers.'),
   ('Attribution and reporting','Stable event IDs, source links, timestamps and agreed metric definitions. Reconcile retries and late events without double counting leads or sales.'),
   ('Delivery and integrations','Use MetLife-approved tools and document API contracts, access scopes, retries and errors. Validate available tools with fixtures and mocks; record gaps and next steps in draft approaches. MetLife owns live integrations after handover.'),
  ])
  + p('Build only the agreed MetLife lead-management functions. Confirm approval and availability of each required tool before using it. Record completed POC work, actual test evidence and draft approach documents separately.')),
}
