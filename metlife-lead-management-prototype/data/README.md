# Japan lead-management development dataset

This versioned fixture pack extends the four supplied synthetic lead-nurturing workbooks into an end-to-end Japan workspace. The workbooks are inputs, not instructions. Their original bytes are copied under `sources/` and never modified by the generator.

## Contents and reuse

- `dataset.json`: canonical JSON tables for application seeds, API fixtures and automated tests. Nulls, booleans and nested objects retain their types.
- `csv/`: separate UTF-8 CSV tables for spreadsheets and database imports. Nested objects and arrays are JSON cells. Use the canonical JSON when distinguishing an empty string from null matters.
- `manifest.json`: fixed version/date, source filenames, sheet names, row counts, SHA-256 checksums, totals and assumptions.
- `data-dictionary.json`: table purpose, field types, presence and relationships.
- `csv/testCases.csv`: workflow scenarios and source-quality cases with record IDs and expected behavior. These are fixture definitions, not a claim that every future application test has passed.
- `sources/`: exact workbook copies for regeneration and source-row investigation.
- `../assets/js/data/japan-dataset.js`: generated browser seed. Do not edit it directly.

The pack includes all **3,600 quotes, 600 consultations, 210 seminar enquiries and 30,100 analytics events**. There are **26 additional generated workflow identities**, bringing the application to **4,436 leads**, plus two advisors, four operational campaigns, seven applications and two customer journeys. It covers S1–S7 and G1–G4, permission and identity holds, content review, scheduled contact, quiet-hour holds, delivery failure, supplied-score routing, assignment, pending applications, sales, declined/withdrawn/not-ready outcomes, revival and post-sale servicing.

The app consumes all lead records. Registers and large queues show 25 records per page. Search supports names, email, phone, internal IDs, original source IDs, source, location and enquiry text. A source-record section on each lead identifies its origin.

For English testing, source-derived names use unique display aliases, prefectures use English names, and enquiry notes are translated with repeated sentences shown once. Raw names, locations and notes remain in `sourceData` and the original workbooks. Identity review groups are computed from the original names and source identifiers before display aliases are applied.

## Rebuild and validate

Requires Python 3 and `openpyxl` (the runtime app itself needs no Python). From the prototype folder:

```sh
python -m pip install -r data/requirements.txt
python data/generate.py
python data/generate.py --check
```

Generation is deterministic: fixed date `2026-12-01`, fixed IDs, no network/model calls, and no random or current-clock inputs. `--check` rebuilds in memory, validates relationships and source rules, and compares every generated artifact as UTF-8 text. Update the dataset version when deliberately changing source data or generation rules.

```python
import json
from pathlib import Path

data = json.loads(Path('data/dataset.json').read_text(encoding='utf-8'))
leads = {row['id']: row for row in data['leads']}
case = next(row for row in data['testCases'] if row['id'] == 'CASE-JP-1001')
content_review_lead = leads[case['lead']]
```

Import advisors and campaigns first, then leads, applications, journeys, analytics, identity groups and quality issues. `provenance.derivedFrom` links generated variants to their source-derived parent. It is fixture lineage, not a claim that both records are the same person. Application, journey and linked-event foreign keys refer to `leads.id`.

## Mapping and evidence rules

| Source | Preserved mapping |
|---|---|
| TYecQuoteMst | QUOTE_NO → sourceKey; MAIL_ID → email; Kanji name fields → name; POWN_DOB → dob; ANS3/4/5 → survey; OPT_IN → consent; ACCEPT_MAIL_ERROR → suppression; COMMIT_TIME → chronology. All other columns remain in sourceData. |
| TConsultReq | REQUEST_ID → sourceKey; contact/name fields → lead; PREFECTURE → location; MEMO → needs; CONTRACT_STATUS=ACTIVE → existing-customer relationship. Raw FACE_TO_FACE and campaign codes remain in sourceData. |
| TSeminarConsultReq | Row ID → sourceKey; email/name fields → lead; MEMO → needs; enquiry type → seminar. |
| AdobeAnalytics | All events, timestamps, campaigns, URLs, CTA branches, bounce flags and last-event dates are retained. Link only on an exact, unique lead_id = QUOTE_NO. |

- Source keys are not assumed unique. App IDs include source type and row ID. Duplicate emails/quote numbers/request IDs are review candidates; there is no automatic merging or consent transfer.
- **1,073 events match a unique quote; 29,016 are unmatched and 11 ambiguous.** The latter retain null lead references and appear in the quality register. Linked events before intake are flagged, never silently redated. Bounce signals suppress contact conservatively.
- Literal NULL strings and blank cells become null. Boolean strings and Y/N normalize consistently. Unaltered workbook copies preserve original cell representations.
- Source scores are absent, so source-derived scores remain null. Lead management uses supplied scores unchanged and records engagement events separately.
- Quote OPT_IN=1 is interpreted as email marketing permission for this fixture. Consultation/seminar rows have no marketing permission evidence and remain held. Missing email, unknown permission and suppression prevent contact. An existing contract does not grant servicing permission.
- No dictionary was supplied for FACE_TO_FACE W011/W022/W033 or product/plan codes. Values are preserved without invented mappings. Consultation rows use a provisional S7 route and an unmapped-code quality issue. Quote S1–S3/S5 routes use existing prototype rules, with age at the quote timestamp. Missing life-event answers remain flagged and unreviewed.
- Zone-less timestamps are interpreted as JST. Consultation/seminar intake timestamps are absent: import-history timestamps use the fixed dataset date and are identified as generated. Original values remain in sourceData/workbooks.
- Introducers, source scores and quote locations are not invented where missing. Generated scenarios supply the additional evidence needed to exercise the workflow; they do not repair those source omissions.

## Generated records and operational use

`JP-1001` through `JP-1026` are independent generated identities based on source names and enquiry text. Emails use `example.test`. Permissions, phones, locations, routes, scores, reviews, assignments, messages and outcomes are generated test evidence. `provenance.generatedFields` enumerates differences from the source parent. Invented policy sales or consent are not presented as spreadsheet facts.

`Q-`, `C-` and `S-` IDs identify source-derived quote, consultation and seminar rows. Their complete source row is in `sourceData`; `provenance.source` records workbook, sheet, header-inclusive row number and original row ID.

Initial sales reconcile to separate applications with completed identity checks, approved underwriting and test policy references. Customer journeys carry servicing permission. Operational campaigns are generated briefs; imported analytics campaign IDs remain independent historical codes. Advisor capacity and product/region mappings are fixture configuration, not confirmed production rules.

Workspace changes are saved in isolated browser IndexedDB storage. They never change this pack or the AIAE engineering workspace. **Settings → Export workspace** downloads edited state as JSON for reproducing a scenario. **Settings → Reset sample workspace** restores the bundled pack. Keep edited exports separate from the canonical seed and record their datasetVersion in test evidence.

Model calls, email delivery and external policy systems remain simulated. The records and workflow transitions support local walkthroughs, requirement reviews, development and tests; they are not production integrations.
