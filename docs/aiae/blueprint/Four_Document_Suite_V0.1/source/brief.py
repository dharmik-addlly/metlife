"""Business requirements and process; product features remain in the PRD."""
from content import p, table
from product import PAGES as PRODUCT_PAGES


PAGES = {
 'BRD': [
  ('BRD-01', 'Business requirements and current process',
   '<div class="brd-intro"><span class="brd-eyebrow">What MetLife needs</span>'
   + p('Give every lead a clear next action, an accountable owner and a recorded outcome.')
   + '</div>'
   + p('MetLife needs a consistent way to manage leads across markets, with agreed local differences. AIAE will create proof-of-concept (POC) applications only within MetLife’s lead-management functional boundaries, using MetLife-approved technology.')
   + '<h2 id="BRD-02">The business journey</h2>'
     '<ol class="brd-journey">'
     '<li><span>01</span><b>Attract and identify</b><p>Generate interest, receive enquiries and establish who the customer is.</p></li>'
     '<li><span>02</span><b>Engage and advise</b><p>Agree who follows up, understand the customer’s needs and guide the next step.</p></li>'
     '<li><span>03</span><b>Record and continue</b><p>Record the outcome, continue permitted follow-up and learn from results.</p></li>'
     '</ol>'
   + '<h2>Current process to confirm</h2>'
   + table(['Area', 'Starting assumptions from the regional BRD'], [
    ('Information', 'Lead and customer information comes from several sources. Teams may need to check records and resolve unclear identities.'),
    ('Follow-up', 'Assignment and follow-up depend on local rules, channels and team practices. New prospects and existing customers may follow different journeys.'),
    ('Reporting', 'Teams may combine information from several systems to understand progress, conversion and continued engagement.'),
   ])
   + '<aside class="brd-context"><b>Confirm with each market</b>'
   + p('These are starting assumptions, not confirmed local processes. Market owners must confirm the actual steps, systems, data, owners and important differences before POC development.')
   + '</aside>'
   + '<p class="brd-source">Business reference: Agnisha Ghosh’s Asia Lead Management BRD v0.6.</p>'),

  ('BRD-04', 'Business requirements',
   p('The agreed process must meet the following business needs. MetLife confirms the rules and expected outcomes for each POC.')
   + table(['Business requirement', 'Required outcome'], [
    ('A shared understanding', 'Business and delivery teams work from the same agreed process, assumptions, exceptions and decisions.'),
    ('Clear lead and customer treatment', 'Use consistent information and resolve missing or duplicate records. Keep unknown identities, new prospects and existing customers distinct.'),
    ('Permitted, relevant contact', 'Use customer information only for an agreed purpose. Respect permission, contact preferences and timing rules; stop contact when permission is withdrawn.'),
    ('Accountable ownership', 'Make the next action, responsible person and response time clear. Respect agent-led and direct customer relationships, and avoid competing follow-up.'),
    ('Market fit', 'Use a common regional process with confirmed local differences in language, customer journeys, data and business rules.'),
    ('Human decisions and approvals', 'Business owners approve rules and changes. Insurance advice, suitability, underwriting and other regulated decisions remain with authorised people.'),
    ('Clear evidence and outcomes', 'Use agreed definitions for lead status and outcomes. Show which rule or decision led to each result, including exceptions and failures.'),
    ('A usable handover', 'MetLife can review the agreed POC, understand its limitations and take ownership of further development.'),
    ('MetLife-approved technology', 'Use only MetLife-approved technology and tools. Build where the required tools are available; otherwise provide a draft approach for the affected work.'),
   ])
   + '<p class="brd-cross-reference">Detailed features by business stage are listed in the <a href="01_AIAE_Product_Requirements.html#PRD-summary">Product Requirements document</a>.</p>'),

  ('BRD-03', 'How AIAE will work',
   p('MetLife’s business requirements define what AIAE needs to create and demonstrate. Every POC stays within MetLife’s lead-management functional boundaries and uses its approved technology stack.')
   + '<ol class="brd-delivery">'
     '<li><span class="brd-step-number">01</span><div><span class="brd-owner metlife">MetLife</span><h2>Agree the POC</h2><p>Select the journey, confirm the business rules and permitted sample data, and agree what a successful demonstration must show.</p></div></li>'
     '<li><span class="brd-step-number">02</span><div><span class="brd-owner joint">AIAE + MetLife</span><h2>Confirm the approved tools</h2><p>Resolve missing requirements. Confirm which MetLife-approved tools are needed and available for the agreed work.</p></div></li>'
     '</ol>'
   + '<div class="brd-tech-paths">'
     '<article><span class="brd-eyebrow">Required tools available</span><h2>Build and test the POC</h2><p>AIAE creates the agreed workflows using the approved stack, sample data and simulated connections. It demonstrates results and records known limitations.</p></article>'
     '<article><span class="brd-eyebrow">Required tool unavailable</span><h2>Prepare a draft approach</h2><p>For the affected work, AIAE documents the gap, proposed approach, dependencies and next steps for MetLife’s review.</p></article>'
     '</div>'
   + '<div class="brd-handoff"><b>03 · Review and hand over</b><p>MetLife reviews the completed POC work and any draft approach documents. AIAE clearly identifies what was built, what was tested and what remains proposed.</p></div>'),

  ('BRD-05', 'Handover and success measures',
   '<div class="brd-ownership">'
     '<article class="brd-aiae"><span class="brd-eyebrow">AIAE delivers</span><h2>POC or draft approach</h2><ul><li>POC code, setup guides and test results for completed work</li><li>A draft approach where required tools are unavailable</li><li>Known limitations and open items</li></ul></article>'
     '<article class="brd-metlife"><span class="brd-eyebrow">MetLife owns after handover</span><h2>Further delivery</h2><ul><li>Further development and live integrations</li><li>Production readiness, testing and deployment</li><li>Maintenance, support and operations</li></ul></article>'
     '</div>'
   + p('AIAE’s delivery ends with handover of the POC and any draft approach documents. MetLife’s business and receiving teams review the package and confirm acceptance.')
   + '<h2>How the POC will be judged</h2>'
   + table(['Success measure', 'Evidence to review'], [
    ('The agreed process works', 'Sample cases show the expected action, owner and outcome, including exceptions such as withdrawn permission or an unclear identity.'),
    ('Decisions are clear', 'Reviewers can connect the business rule, the result and any human decision to the same POC version.'),
    ('Delivery value is measurable', 'Compare time, effort, rework, quality and cost against an agreed baseline.'),
    ('MetLife can take ownership', 'The receiving team can set up completed POC work and review draft approaches. Tool gaps, dependencies and next steps are clear.'),
   ])
   + '<aside class="brd-context"><b>Business results after rollout</b>'
   + p('MetLife will measure lead quality, response time, conversion and continued customer engagement after rollout. POC results demonstrate behaviour with sample data; they do not establish live sales improvement.')
   + '</aside>'
   + '<p class="brd-source">Before work starts, MetLife confirms the POC boundaries, approved stack, available tools, sample data, reviewers, receiving team, success measures and delivery dates.</p>'),
 ],
 'PRD': PRODUCT_PAGES,
}
