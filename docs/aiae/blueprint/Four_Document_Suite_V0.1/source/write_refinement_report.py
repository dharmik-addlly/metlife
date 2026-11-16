"""Write the review outcome without treating document edits as acceptance evidence."""
from pathlib import Path
from html import escape
from hashlib import sha256
import json

SUITE=Path(__file__).resolve().parents[1]
OUT=SUITE/'Final_V0.2'
NAME='AIAE_Master_Blueprint_V0.2_Refined'
validation=json.loads((OUT/'review/Publication_Regression.json').read_text())
pages=json.loads((OUT/'review/Final_Validation.json').read_text())['pagination']['page_map']
number={p['id']:p['page'] for p in pages}
def link(id,label):
    return f'<a href="{NAME}.html#{id}">{label} · p. {number[id]}</a>'
def table(headers,rows):
    return '<table><thead><tr>'+''.join(f'<th>{x}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{x}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table>'

ratings=[
 ('Business alignment',8.0,9.0,'Full journey retained; the confirmed Japan-only POC boundary is explicit. Japan baseline validation remains an owner decision.'),
 ('Scope clarity',8.0,9.2,'Factory, generated application, mocked POC and later production boundaries are explicit.'),
 ('Functional completeness',7.5,8.7,'Discovery, changes, reviews, failure paths and handover are specified. Executed feature evidence remains outstanding.'),
 ('Architecture and technical accuracy',6.5,8.8,'State, schema, concurrency, storage and sandbox statements corrected; deployment qualification remains pending.'),
 ('Integration and data flow',7.0,8.9,'Contract fields, mock flows, ownership and failure outcomes clarified; actual endpoints and routes are unconfirmed.'),
 ('Security and governance',7.0,8.6,'Proposals separated from enforced controls. Named local authorities and control tests remain necessary.'),
 ('Explanation clarity',7.0,9.0,'Clearer evidence language, component responsibilities and current/target distinctions.'),
 ('Redundancy control',6.0,8.5,'Seven overlapping sections consolidated and detail relocated; necessary traceability and scope reminders remain.'),
 ('Tables and diagrams',7.0,8.8,'Readable feature tables, explained data flow and validated links; dense engineering references still require close reading.'),
 ('Visual design and consistency',7.0,9.0,'Consistent type, colour, covers, contents and footers; complete rendered layout review performed.'),
 ('Stakeholder readiness',6.5,8.0,'Ready for structured review. Not a signed baseline, implementation certificate or UAT acceptance.'),
]
initial=round(sum(r[1] for r in ratings)/len(ratings),1)
final=round(sum(r[2] for r in ratings)/len(ratings),1)
issues=[
 ('High','Evidence and readiness','Removed the unsupported “development has not started” claim. Distinguished source declarations, proposed design, implementation evidence and acceptance.',link('MASTER-reading-guide','Evidence hierarchy')),
 ('High','State and data contracts','Separated command states from workflow phases; mapped conceptual records to inspected physical names and left migrations subject to qualification.',link('TDD-UI','Command and workflow states')+'<br>'+link('TDD-SCHEMA','Data model')),
 ('High','Concurrency and storage','Corrected filesystem transaction claims, worker fencing and SQLite WAL/backup wording.',link('TDD-06','Repository writes')+'<br>'+link('TDD-SCHEMA-3','POC database')),
 ('High','Runtime, security and model routes','Corrected PID-limit enforcement. Marked numeric targets, authentication, alerts and model deployments as proposed or pending.',link('TDD-SANDBOX','Sandbox')+'<br>'+link('SAD-MODELS','Model routes')),
 ('High','Accountable owner and funding','Made the unresolved EA/application technical owner and POC funding route explicit. Did not invent an assignee or resolution.',link('RES-REGIONAL','Architecture ownership and funding')),
 ('High','Confirmed POC market boundary','India-specific discovery, hosting, privacy, language and portability requirements removed. Delivery is AIAE Lead Management POC, validated by using AIAE to generate the Japan POC. Regional rollout and other-market/use-case exercises are excluded.',link('OOS-PRD-scope','Market exclusion')),
 ('Medium','Duplication and navigation','Consolidated seven overlapping sections, moved technical material into Technical Design, and rebuilt section indexes and cross-references.',link('MASTER-contents','Contents')),
 ('Medium','Contents and overview','Reduced the front contents to six main entries. Moved detailed navigation into each part, with exact headings and calculated page numbers. Clarified the two overview pages with concrete inputs, generated outputs, 58-case evidence, simulation and timing requirements, stage responsibilities and the pre-UAT agreement.',link('MASTER-contents','Complete contents')),
 ('Medium','BRD clarity and reading flow','Simplified the BRD with channel and decision tables, assessment cards, a before-build / POC / later-improvement comparison and explicit handover checks. Rebuilt the business overview as a connected problem-to-outcome, journey and BRD-to-PRD-to-AIAE flow; removed its source note as requested. Retained owners, evidence, controls and scope boundaries; handover choices are Approved or Not approved.',link('BRD-CHANNELS','Business journey and evidence')),
 ('Medium','Part-specific glossaries','Added one short term-and-meaning page inside each of the four parts. Linked them from their respective part contents; no shared glossary appendix.',link('BRD-glossary','Business glossary')+'<br>'+link('PRD-glossary','Product glossary')+'<br>'+link('SAD-glossary','Architecture glossary')+'<br>'+link('TDD-glossary','Technical glossary')),
 ('Medium','Presentation','Converted all 73 PRD features to clean tables, kept each status and acceptance requirement, simplified repeated explanations, added compact process flows and lightened table/card decoration. Preserved readable type and split the long exclusions table.',link('PRD-03','Feature table')),
]
decisions=[
 ('Accountability and funding','Calvin / Priscilla coordinate with MetLife','Name the application technical owner and confirm the POC DPC/funding route. Tech Connect records escalation to Piyush, not closure.','Before dependent environment activation'),
 ('Japan baseline and UAT','Agnisha / Priscilla, with MetLife QA','Approve cleaned requirements, all 58 original case IDs, applicability, expected results and permitted differences. Confirm simulation acceptance and time-to-build Yes/No.','Before affected build and UAT'),
 ('Feature scope and removals','Priscilla / Agnisha','Resolve Pending decision features; record business-owner agreement to the three product removals. A product decision is not evidence of business agreement.','Before affected scope is baselined'),
 ('Hosting and approved services','Calvin, with named MetLife service owners','Confirm the Japan POC topology, approved hosting, versions, endpoint/request/response contracts, MetIQ deployments, permissions and quotas.','Before dependent activation'),
 ('Engineering proposals and tests','Bhagat coordinates Engineering / QA','Approve state/schema changes, authentication, runtime profiles and numeric targets; supply implementation, isolation, cancellation, recovery and regression evidence.','Before readiness is claimed'),
 ('Data and market controls','Named Data / Compliance / Records authorities to be assigned','Confirm consent, language packs, applicable score-band version, permitted fields and retention/hold decisions.','Before fixture use or retention policy activation'),
 ('Delivery and independent operation','Delivery / receiving MetLife team','Confirm staffing, review targets, costs, support terms and the independent operator; demonstrate clean setup, restore and handover.','Before receipt and readiness decisions'),
 ('Four document approvals','Agnisha · Priscilla · Calvin · Bhagat','Record a decision and sign-off date against each V0.2 part. All four remain “Not recorded”.','At the actual owner review'),
]
rows=[(r[0],f'{r[1]:.1f}',f'{r[2]:.1f}',r[3]) for r in ratings]
body=f'''<header><p class="eyebrow">AIAE Lead Management · V0.2 · 12 November 2026</p>
<h1>Refinement review and remaining decisions</h1>
<p class="lead">The separate refined edition is ready for stakeholder review. The active master has also been updated to the user-confirmed Japan-only POC scope. The refinement build preserves that updated source. Overall documentation rating: <strong>{initial:.1f} → {final:.1f} / 10</strong>.</p></header>
<nav><a href="{NAME}.html">Refined HTML</a><a href="{NAME}.pdf">Final PDF</a><a href="Issue_and_Change_Register.csv">Full change register · CSV</a><a href="#decisions">Outstanding decisions</a><a href="#ratings">Ratings</a></nav>
<aside>The document is not signed off and does not establish that the platform is implemented, qualified or accepted. No application test, live integration, deployment or Japan UAT result was fabricated. This review changed documentation only.</aside>
<h2>Issue and change summary</h2>
<p>Twenty-four content changes and one publication-wide design/validation entry are recorded in the CSV. “High” describes the original documentation risk; the corrections below address it in the publication, not by asserting operational proof.</p>
{table(['Severity','Area','Correction','Location'],issues)}
<p>Technical checks used official <a href="https://kubernetes.io/docs/concepts/policy/pid-limiting/">Kubernetes PID-limit guidance</a>, <a href="https://www.sqlite.org/wal.html">SQLite WAL guidance</a> and <a href="https://www.postgresql.org/docs/current/sql-select.html">PostgreSQL row-locking guidance</a>. These support the runtime and concurrency corrections; they do not verify this deployment.</p>
<h2 id="decisions">Genuine outstanding decisions</h2>
<p>No dates, approvals, test outcomes or owner agreements are filled in without evidence. The named people below coordinate decisions; they are not substitutes for MetLife’s technical, data or approval authorities.</p>
{table(['Decision','Coordinator / authority','Required closure','Due gate'],decisions)}
<h2>Review and validation evidence</h2>
<p>The diagnostic and content passes covered the complete source master and relevant business, product, architecture, technical, stakeholder evidence. India material reviewed previously has been removed from the current scope following the user’s explicit confirmation. The architecture pass checked selected repository declarations against the prose. The design pass was followed by PDF rendering, visual inspection, correction and a clean rebuild.</p>
<p>The final review applied business-stakeholder, principal-architect and engineering-lead perspectives separately. This was one assistant’s review, not three independent human approvals. The stakeholder perspective checked outcomes and decisions; the architect perspective checked boundaries and controls; the engineering perspective checked contracts, failure handling and the proof required to proceed.</p>
{table(['Check','Result'],[
 ('Updated source preserved','SHA-256 matches the scope-updated source captured before refinement.'),
 ('Page and link integrity',f'{validation["pdf_pages"]} PDF pages; continuous page 1–{validation["pdf_pages"]} footers; {validation["exact_section_index_entries"]} verified page references and {validation["pdf_link_annotations"]} PDF link annotations. No broken HTML anchors or duplicate IDs.'),
 ('Scope preservation','All 73 feature records retain their original delivery status and POC-inclusion attribute. All 18 Japan capabilities remain in Technical Design. The seven previously removed tracker pages are absent.'),
 ('Layout and resources','No detected content/footer overlap, horizontal overflow, missing images or browser errors. Screen, print and 390/700 px responsive layouts checked.'),
 ('Visual inspection','The complete master received a visual review during refinement. The V2.4 design adaptation received a complete contact-sheet layout review, with detailed checks of covers, sign-off, tables and architecture. Final index and dense-table spacing were rechecked; all current pages were rasterized and checked for layout and numbering. Text and raster hashes are retained; differences from the preceding export reflect the design edits, not an equivalence claim.'),
 ('Approval integrity','All four versions remain 0.2. Every decision and sign-off date remains unrecorded.'),
 ('Operational limit','No MetLife environment, credentials, live API or deployed database was accessed. No application-level tests or UAT were executed for this documentation task.'),
])}
<p>Reproduction: run <code>refine_master.py</code>, <code>render_refined_master.cjs</code>, then <code>review_refined_master.py</code> from the suite’s source folder, using the documented local Python packages and Chromium/Playwright. Re-run the review only after visually checking changed pages. Machine evidence is retained in <code>review/Final_Validation.json</code> and <code>review/Publication_Regression.json</code>.</p>
<h2 id="ratings">Strict quality ratings</h2>
<p>Scores are editorial judgements, not measured acceptance results. Initial scores assess the source master; final scores assess the refined publication. The overall score is the equally weighted mean, rounded to one decimal. Ten out of ten is not justified while important baseline, ownership and qualification evidence remains unresolved.</p>
{table(['Dimension','Initial','Final','Reason / remaining limit'],rows)}
<h2>Evidence reviewed</h2>
<p>The master blueprint and its four document parts; Asia Lead Management BRD v0.6; Market Validation Approach and Request; the reconciled v4 gap tracker; 11 November Tech Connect minutes; the existing Japan capability inventory; API, schema and library references; selected backend models/configuration and package manifests. Historical or draft material was used as attributed evidence, not silently treated as a new approved scope.</p>
<p>The tracker’s legacy “implemented” entries are not accepted as execution proof. Documentation closure, implementation qualification and stakeholder acceptance remain separate.</p>
<footer>Review edition · Original source SHA-256 <code>{validation['source_sha256']}</code></footer>'''
style='''*{box-sizing:border-box}body{margin:0;background:#edf2f6;color:#173b50;font:15px/1.55 Arial,sans-serif}main{max-width:1200px;margin:32px auto;background:white;padding:48px;border-top:7px solid #007bb5}header{border-bottom:1px solid #d6e1e8;padding-bottom:22px}h1{font-size:34px;line-height:1.2;margin:10px 0 18px}h2{font-size:23px;margin-top:34px}.eyebrow{color:#087c7a;letter-spacing:.08em;text-transform:uppercase;font-size:12px;font-weight:bold}.lead{font-size:18px}nav{display:flex;gap:18px;flex-wrap:wrap;padding:20px 0}a{color:#007bb5}aside{padding:18px 22px;border-left:4px solid #b3842a;background:#fff8eb}table{border-collapse:collapse;width:100%;font-size:13px;table-layout:fixed}th{text-align:left;background:#173b50;color:white}th,td{padding:11px 12px;border-bottom:1px solid #d6e1e8;vertical-align:top;overflow-wrap:anywhere}tr:nth-child(even) td{background:#f2f7fa}td:first-child{font-weight:bold}table th:first-child{width:15%}footer{border-top:1px solid #d6e1e8;margin-top:30px;padding-top:20px;color:#526a79;font-size:12px;overflow-wrap:anywhere}code{font-size:.88em} @media(max-width:750px){main{padding:20px;margin:0}table{font-size:12px}th,td{padding:8px}h1{font-size:28px}}@media print{body{background:white}main{margin:0;padding:0;max-width:none;border:0}h2{break-after:avoid}tr{break-inside:avoid}a{color:inherit}nav{display:none}@page{size:A4 landscape;margin:18mm}}'''
(OUT/'Refinement_Review_and_Decisions.html').write_text('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE V0.2 · Refinement review and decisions</title><style>'+style+'</style></head><body><main>'+body+'</main></body></html>')
(OUT/'review/Quality_Ratings.json').write_text(json.dumps({'scale':10,'initial_overall':initial,'final_overall':final,'dimensions':[dict(zip(['dimension','initial','final','rationale'],r)) for r in ratings]},indent=2))
print(f'Review report written. Overall {initial:.1f} → {final:.1f}/10.')
