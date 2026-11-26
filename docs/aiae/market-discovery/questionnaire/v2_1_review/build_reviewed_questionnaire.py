"""Apply the agreed client review; create a full questionnaire and a first-wave copy."""
from pathlib import Path
from copy import deepcopy
import hashlib
import json
import re
import textwrap

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
DEST = HERE.parent
SOURCE = Path(r"C:\Users\mallickramtirth\Downloads\MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v2.0_REVIEWED AG.xlsx")
MASTER = DEST / "MetLife_Cross_Market_Lead_Generation_Management_Questionnaire_v2.1.xlsx"
FIRST = DEST / "MetLife_Cross_Market_Lead_Management_First_Wave_v2.1.xlsx"
SOURCE_HASH = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
FIRST_IDS = ['NEW-01','NEW-02','MH-01','MH-04','MH-20','MH-38','NEW-03','NEW-04','NEW-05','NEW-06','MH-33','MH-35']
fields = ['id','category','topic','question','why','respondent','format','guidance','today','needed']
source = load_workbook(SOURCE)
items = {}
order = {}
for sheet in ['Must Have','Good To Have']:
    order[sheet] = []
    for row in source[sheet].iter_rows(min_row=5, values_only=True):
        if row[0] and re.fullmatch(r'(?:MH|GH|NEW)-\d{2}', str(row[0])):
            item = dict(zip(fields, row[:10]))
            item['sheet'] = sheet
            items[item['id']] = item
            order[sheet].append(item['id'])
assert len(items) == 69 and all(x in items for x in FIRST_IDS)
original = deepcopy(items)


def edit(qid, **changes):
    items[qid].update(changes)


edit('NEW-01',
     question='What are the three main business problems you want to address, who is affected, and which measures would show improvement?',
     why='Establishes market priorities and distinguishes desired business value from initial validation criteria.',
     format='Up to three ranked problems; affected users/process; desired improvement; success measure; what the initial validation should demonstrate.',
     guidance='Examples: slow follow-up, leads going cold, or limited visibility after handoff. Keep baseline numbers in NEW-06. Describe desired improvements without treating them as approved delivery commitments.')
edit('NEW-02',
     question='Who sponsors and coordinates this initiative, when would the market prefer discovery and validation, and what approvals, people or adoption barriers could affect readiness?',
     format='Sponsor; delivery/change lead; preferred discovery/validation window; team availability (indicative is fine); approvals and lead times; competing programmes/freezes; main adoption barrier; owner and next step.',
     guidance='Use Ready / At risk / Not started / Unknown. Include business, technology and approval owners. Record a production go-live aspiration separately as uncommitted. A brief adoption assessment is enough now; detailed training and incentive impacts follow later.')
edit('MH-01',
     question='Using the capability grid below, which business activities and populations should the agreed initial validation represent, and which are future requests or not applicable?',
     why='Defines the proposed validation coverage within the approved delivery boundary and separates it from future rollout requests.',
     format='For each capability/population: current use; proposed initial validation / future request / not applicable; required behaviour; owner; unresolved decision.',
     guidance='Capability grid:\n- Lead intake and identity\n- Qualification and prioritisation\n- Allocation and advisor handoff\n- Lead nurturing\n- Existing-customer journeys\n- Outcome capture and reporting\nPopulation grid: products; prospect/customer types; segments; distribution routes; geographic areas.\nAIAE will reconcile preferences against approved scope. The current POC is simulated development validation; production rollout and live contact are separate decisions. D2C intake/routing, chatbot creation and campaign operation are excluded from current delivery.')
edit('MH-03',
     question='After reviewing the baseline journey in MH-20 and controls in MH-36, what are the three main differences or constraints that could stop or delay the agreed validation?',
     format='Baseline stage/control; actual difference or constraint; impact; proposed treatment; owner; next action and date.',
     guidance='Complete as the final discovery summary. Distinguish current facts from preferences and unknowns. Treatments to agree with AIAE: standard, local configuration, material exception or not ready. Include material vendor restrictions, system replacements or approval dependencies; use GH-01 for non-blocking future ideas.')
edit('MH-20',format='First wave: per baseline stage, A/B/C/D; main local difference; proposed validation need. Identify missing, merged or skipped stages. Step-level owners, systems and detailed rules follow after scope discussion.')
edit('NEW-03',
     question='Where do agents, advisors and call-centre staff view and update leads today, who owns each tool, and who can authorise changes or integration?',
     format='One row per applicable user group: tool/app; device/access; MetLife/partner/agent ownership; view/update capability; current connection or manual transfer; integration/change authoriser; known constraint.',
     guidance='List actual groups and tools only. Include separate agency/partner systems, personal messaging tools or spreadsheets where used. A description or customer-free screen layout is sufficient; no record extract is requested. Unknown integration capability can be confirmed by the tool owner. Detailed interface contracts follow later.')
edit('MH-17',
     format='Eligible recipient; routing criteria/priority; capacity rule; owner at handoff; receiving tool from NEW-03; tool/control owner; existing-customer ownership; no-match fallback.',
     guidance='Use NEW-03 for where recipients work and who controls the tool. Include location, language, capacity and skills where relevant. Confirm the return-to-sharing-agent rule in MH-06. Use MH-19 for required handoff and feedback content.')
edit('NEW-04',
     question='How do agents report lead progress and final outcomes today, how long do updates take, and how complete is the recorded feedback?',
     why='Identifies the current feedback needed for nurture decisions, outcome visibility, attribution and assessment of prioritisation rules.',
     format='Per route/group: update method; interim and final status/reason codes; expected/typical actual delay; defined handoff cohort and observation window; percentage with a final recorded outcome; monitoring owner; agent-reported versus policy-confirmed result.',
     guidance='Agree one cohort and observation window initially; estimates or "not measured" are valid. State numerator/denominator and distinguish any update from a final outcome. Do not count unknown outcomes as lost. Reference this completeness figure in NEW-06. Describe how conflicting agent/policy results are resolved; required future feedback is specified later in MH-19.')
edit('MH-19',
     question='For the required future process, what information must be handed to the recipient, how is receipt acknowledged, and what progress/outcome feedback must return?',
     format='Handoff; sender/recipient and tool; minimum information; acknowledgement; required returned status/action; feedback timing; reconciliation owner; failure/escalation action.',
     guidance='Use NEW-04 for current practice and NEW-03 for recipient tools. Preserve both forward handoff and return-feedback requirements. Include consent, qualification, next action and relevant engagement history. Use MH-43 for authoritative conversion evidence, MH-45 for dispositions and MH-39/MH-40 for exchanges.')
edit('MH-38',
     question='Which systems and agent tools hold or act on lead, customer, policy, consent and interaction data, and which source is authoritative for each?',
     format='First wave: system/tool; business purpose; MetLife/partner/agent owner; data held; authoritative source; existing connection or manual handoff; known access restriction.',
     guidance='Include the tools agents actually use, referencing NEW-03 rather than duplicating its detail. Name existing systems without assuming a particular CRM or other platform. Identify conflicting sources of truth. API specifications and technical field mappings will be requested in follow-up.')
edit('NEW-05',
     topic='Historical-data and synthetic-test-data readiness',
     question='A. What historical lead-and-outcome information and approved aggregate reports are available?\nB. Who at MetLife will provide the approved synthetic datasets needed for the agreed development, testing and improvement simulation?',
     why='Separates useful historical context from the supplied synthetic fixtures required to build and validate the agreed solution.',
     format='A. System/dataset; period/approximate volume; available fields; lead-outcome linkage and known gaps; available aggregate report/data dictionary; owner.\nB. MetLife owner; dataset/version; schema; scenarios and expected outcomes; development/test/simulation coverage; approval/readiness; delivery date or next action.',
     guidance='Do not attach customer-level historical records or masked production extracts. Little/no history is a valid answer and does not automatically block the POC. MetLife supplies synthetic datasets; Addlly imports, maps, validates and uses them, but does not create them. Confirm whether provision is regional or market-owned; do not assume the responding market must create a new dataset. Existing model outputs are consumed unchanged; model training/tuning is outside current scope. Unknown required fixture details need an owner/date.',
     respondent='MetLife Data Owner (market/regional) + Analytics + Data/IT + Privacy')
edit('NEW-06',
     question='For one agreed reporting period, what measured values or best estimates are available for lead volume, first-contact time, contact rate and lead-to-policy conversion?',
     why='Establishes an indicative business baseline and measurement gaps. Unavailable history does not automatically prevent simulated validation.',
     format='Metric; value or "not measured"; reporting period; source; calculation/denominator; measured/estimated; owner. Reference NEW-04 for final-outcome completeness instead of recalculating it.',
     guidance='Use a recent representative period; 6–12 months or source breakdowns are optional if readily available. Keep business baseline figures separate from test-run results. Missing values need a measurement owner/next step. Any later claim of business improvement requires an agreed comparable baseline; detailed definitions follow in MH-46.')
edit('NEW-07',
     question='Who owns adoption of the proposed lead process, what barriers are expected, and which existing incentive or working practices affect lead ownership, action or outcome updates?',
     why='Identifies operational rules that affect design and the owners needed for adoption planning.',
     format='User group; change/training owner; relevant workflow or incentive rule; adoption barrier; mitigation; readiness/next step. Detailed training plan only when available.',
     guidance='NEW-02 captures an initial readiness summary. Here describe only non-confidential incentive effects; compensation amounts are not requested. Rules affecting routing, ownership or required feedback must be resolved before the affected design. Detailed training schedules and optional adoption enhancements can follow later.')
edit('MH-33',
     question='What known legal, privacy, partner or internal-policy restrictions could prevent the proposed validation, permitted contact scenarios, integrations or data use?',
     format='First wave: restriction or unknown; affected activity/data/channel; permitted purpose; data-location/cross-border constraint; approval owner; next action/date. Follow-up: approved requirement/control details.',
     guidance='Include known prohibited channels, consent/contact restrictions and approval dependencies. Confirm no live contact is authorised by this questionnaire. This is an initial screen; detailed channel, consent and suppression rules are collected in follow-up. Compliance/Privacy should confirm uncertain answers. Do not include customer data.')
edit('MH-35',
     format='First wave: proposed AI/automation use; allowed/prohibited/conditional/unknown; governing policy if known; required review; owner and next action. Detailed controls follow once scope is agreed.',
     guidance='Identify approval blockers for simulated customer interactions, prioritisation and content. Existing model scores remain unchanged; new model creation/training/tuning is outside current scope. Required human approvals remain applicable. Unknown policy status needs a responsible reviewer; it is not permission.')
edit('MH-43',
     question='What event proves conversion for each journey/product, where is it recorded, and which source is authoritative when agent-reported and policy-system outcomes disagree?',
     format='Journey/product; conversion event; agent report/policy confirmation; authoritative source; conflict/unmatched-case treatment; status/timestamp; lead/customer/policy/source linkage.',
     guidance='Baseline definition for confirmation: policy sold means a policy issued or a sale completed and accepted. Distinguish quote/application from sale. Reference NEW-04 for current feedback and MH-40 for exchanged fields. In POC validation, label supplied/mock outcomes and retain their test-data origin.')
edit('MH-45',guidance='Use NEW-04 for current final-outcome completeness and missing-outcome frequency; do not ask for the same figures again. Define required rejection, cancellation, unreachable, duplicate, expired and late/unmatched dispositions here. Unknown does not mean lost. Reference MH-25 for recontact rules.')
edit('MH-46',guidance='Use NEW-06 and NEW-04 for current baseline values and outcome completeness. Define required calculations, reporting periods and acceptance criteria here. Keep simulated business outcomes separate from test execution counts. Historical detail and aspirational improvements remain optional in GH-09.')
edit('GH-09',guidance='Use NEW-06 for the initial baseline and NEW-04 for outcome completeness. This optional question collects additional history, source comparisons and aspirational targets, without repeating the first-wave figures. Separate business aspirations from agreed validation criteria.')
edit('MH-50',
     question='Which non-production environments, approved synthetic datasets, test identities and access approvals are ready for integration and validation?',
     format='Environment/interface; dataset/version from NEW-05; scenario/expected-result coverage; access and approval owner; readiness date; missing dependency and resolution.',
     guidance='Follow up on NEW-05: MetLife supplies synthetic data for development, testing and improvement simulation; Addlly does not generate it. Record unavailable interfaces as mocked or untested as appropriate. No production records or credentials may be supplied as fixtures; masking alone does not authorise their use.')

# Make the shared package self-contained and consistent with approved POC data/model boundaries.
edit('MH-16',guidance='Examples: existing scoring, lead insights and content-generation tools. Describe dependencies and current practice. Coaching/role-play and model development are outside current delivery; mention them only as background. Optional historical results belong in GH-06; policy limits in MH-35.')
edit('MH-21',guidance='Baseline definitions to confirm or correct: lead = interested person/organisation with contact details; new prospect = not an existing customer; existing customer = in-force/recently lapsed policyholder. Define contactable, qualified, converted, closed and dormant locally. Conversion evidence is detailed in MH-43.')
edit('MH-31',guidance='State the required permission check before each contact and any expiry, withdrawal or suppression rule. Confirm or correct the baseline assumption that permission is rechecked before every send. POC checks use simulated contact only. Use MH-32 for enforcement and stop propagation.')
edit('MH-14',guidance='Distinguish approved business priority/status rules from existing model scores. Identify the supplied batch output or approved endpoint and permitted score use; supplied scores stay unchanged. Specify missing/stale/disputed-result treatment and reviewer. No model creation, training, tuning or recalibration is included.')
edit('MH-36',format='One row per gate: A/B/C/D today; required validation control; trigger; mandatory/optional; approver/deputy; escalation; evidence; authorised change. Only optional gates may be disabled.')
edit('MH-06',guidance='Confirm the agreed return-to-sharing-agent rule, agent identifier and consent continuity. Describe missing IDs or agent changes. Use MH-11 for duplicates and MH-17 for allocation. For current POC validation, use permitted test records and approved APIs or mocks.')
edit('MH-07',guidance='D2C intake/routing is excluded from current POC delivery. Complete only as future-market context when relevant; it is not a prerequisite for current validation. Any proposed inclusion requires a separate scope decision. Do not assume AIAE makes policy decisions.')
edit('MH-04',guidance='Inventory actual sources, such as organic, paid, agent-led or app/portal enquiries, and identify their owners. Separate current-market sources from proposed validation inputs. D2C, non-digital or other sources may be context without being in delivery scope. Detailed intake requirements follow later.')
edit('MH-26',guidance='Examples: email, SMS, phone, messaging apps, push or advisor contact. Record current availability separately from the agreed simulated validation. Live customer communication is outside the current POC; required test connections or mocks are detailed in MH-39.')
edit('MH-49',guidance='For current scope, distinguish development support and independent MetLife handover from future production operations. Production release, monitoring and maintenance require separate delivery decisions. Business reports are specified in MH-46.')
for item in items.values():
    for key in ['format','guidance','question']:
        value = item[key] or ''
        for old,new in [('masked payload','synthetic example payload'),('masked examples','approved synthetic examples'),('masked match/non-match examples','synthetic match/non-match examples'),('Three masked','Three synthetic'),('three masked','three synthetic'),('synthetic/masked','approved synthetic'),('masked timelines','synthetic or non-record-level illustrative timelines'),('masked example','synthetic example')]:
            value = value.replace(old,new)
        item[key] = value
edit('GH-07',guidance='Provide a narrative, customer-free process diagram or synthetic illustrative timeline. Do not attach real customer-level histories or masked production screenshots. Historical illustrations are optional and separate from the required acceptance fixtures in MH-51.')

# MH-02 is retained as an editable market/contact block, not repeated as a question.
del items['MH-02']
order['Must Have'] = FIRST_IDS + [x for x in order['Must Have'] if x not in FIRST_IDS and x not in ['MH-02','MH-03']] + ['MH-03']
assert len(order['Must Have']) == 58
assert not any('the Request' in str(v) or "Request's" in str(v) or 'Request definitions' in str(v) for q in items.values() for v in q.values())

NAVY, BLUE, TEAL, TEXT = '123850','0875AD','169B9B','263B49'
HEADERS = dict(zip(fields,['Question ID','Category','Topic','Open Question','Why This Matters','Suggested Respondent','Recommended Answer Format','Guidance / Example','Market Response — Today','Market Response — Needed / Proposed']))


def sheet(wb, title, ids, first=False):
    ws = wb.create_sheet(title)
    selected = ['id','question','why','respondent','format','guidance','today','needed'] if first else fields + ['wave']
    widths = [13,65,44,30,60,70,48,48] if first else [13,27,24,61,42,29,58,68,48,48,18]
    last = len(selected)
    accent = TEAL if title == 'Good To Have' else BLUE
    notes = [
        f"MetLife | AIAE Lead Management Discovery | v2.1 | {'Cross-market first wave' if first else title} | {len(ids)} questions",
        'AIAE means AI-First Agent Engineering: a platform used to design, generate and validate configurable business applications. This questionnaire concerns lead-management use cases.',
        'Purpose: understand objectives, current processes, agent tools, feedback, data readiness and constraints before agreeing detailed requirements. First-wave answers guide a focused follow-up discussion.',
        'Complete Today with current facts and Needed / Proposed with requested changes. Short answers, labelled estimates and "unknown" are acceptable. For a gap, identify an owner and next action/date. No detailed technical specifications are needed in the first wave.',
        'Scope: current AIAE POC delivery is simulated validation in development using approved inputs and APIs or mocks. This discovery request does not commit any market to production rollout, live contact or a delivery date.',
        'Data: do not attach customer-level records, masked production extracts or credentials. MetLife supplies approved synthetic datasets for agreed development, testing and improvement simulation; Addlly imports, maps, validates and uses them.',
        'Definitions are included directly; the earlier regional Market Validation Request is not needed. Current-market practice and future requests may be broader than approved POC delivery. New scope requires agreement.',
        'Market profile and contacts (complete once): '+('Market: [enter]' if first else 'Market: [enter]')+' | Coordinator: [enter] | Business/Distribution: [enter] | Digital/Marketing: [enter] | Data/IT: [enter] | Compliance/Privacy: [enter] | Analytics: [enter]',
        ('Return date: [agree with coordinator] | Clarification contact: [enter] | First wave: 12 questions. Required synthetic-fixture gaps need an owner/date; unavailable historical figures do not automatically block the POC.' if first else
         'Return date: [agree with coordinator] | Clarification contact: [enter] | First-wave questions appear first and are labelled. Follow-up detail is needed before affected build/validation; optional historical information is not a build prerequisite.'),
    ]
    for rowno, text in enumerate(notes,1):
        ws.merge_cells(start_row=rowno,start_column=1,end_row=rowno,end_column=last)
        c = ws.cell(rowno,1,text)
        c.font = Font(name='Calibri',size=15 if rowno==1 else 11,bold=rowno==1,color='FFFFFF' if rowno==1 else TEXT)
        c.fill = PatternFill('solid',fgColor=NAVY if rowno==1 else 'FFF4D6' if rowno in [8,9] else 'E9F2F7')
        c.alignment = Alignment(wrap_text=True,vertical='center')
        ws.row_dimensions[rowno].height = 30 if rowno==1 else 33
    for col,key in enumerate(selected,1):
        c=ws.cell(10,col,HEADERS.get(key,'Response Wave'))
        c.font=Font(name='Calibri',size=11,bold=True,color='FFFFFF')
        c.fill=PatternFill('solid',fgColor=accent)
        c.alignment=Alignment(wrap_text=True,vertical='center')
    ws.row_dimensions[10].height=34
    for rowno,qid in enumerate(ids,11):
        item=items[qid]
        maxlines=1
        for col,key in enumerate(selected,1):
            value=('First wave' if qid in FIRST_IDS else 'Optional' if title=='Good To Have' else 'Follow-up') if key=='wave' else item.get(key)
            if first and isinstance(value,str):
                # First-wave copy must not require unavailable later question IDs.
                later=[x for x in set(re.findall(r'\b(?:MH|GH|NEW)-\d{2}\b',value)) if x not in FIRST_IDS]
                for ref in later:
                    value=value.replace(ref,items[ref]['topic']+' (follow-up)')
            c=ws.cell(rowno,col,value)
            c.font=Font(name='Calibri',size=11,color=TEXT,bold=key=='id')
            c.fill=PatternFill('solid',fgColor='FFF4D6' if key in ['today','needed'] else 'E8F6F5' if key=='wave' and qid in FIRST_IDS else 'F4F7F9' if rowno%2==0 else 'FFFFFF')
            c.alignment=Alignment(wrap_text=True,vertical='top')
            c.border=Border(bottom=Side(style='hair',color='D8E4EB'),right=Side(style='hair',color='D8E4EB'))
            n=sum(max(1,len(textwrap.wrap(line,width=max(8,int(widths[col-1]*.82))))) for line in str(value or '').split('\n'))
            maxlines=max(maxlines,n)
        ws.row_dimensions[rowno].height=max(110,maxlines*17+18)
        assert ws.row_dimensions[rowno].height<=409,(qid,maxlines)
    for col,width in enumerate(widths,1):ws.column_dimensions[get_column_letter(col)].width=width
    ws.freeze_panes='C11' if first else 'D11'
    ws.auto_filter.ref=f'A10:{get_column_letter(last)}{ws.max_row}'
    ws.sheet_view.showGridLines=False
    ws.sheet_view.zoomScale=85
    ws.sheet_properties.tabColor=accent
    ws.print_title_rows='1:10'
    ws.print_area=f'A1:{get_column_letter(last)}{ws.max_row}'
    ws.page_setup.orientation='landscape'
    ws.page_setup.paperSize=ws.PAPERSIZE_A3
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.fitToWidth=1
    ws.page_setup.fitToHeight=0
    return ws


for path in [MASTER,FIRST]:assert not path.exists(),f'Refusing to overwrite {path}'
master=Workbook();master.remove(master.active)
sheet(master,'Must Have',order['Must Have'])
sheet(master,'Good To Have',order['Good To Have'])
master.save(MASTER)
first=Workbook();first.remove(first.active)
sheet(first,'Initial Discovery',FIRST_IDS,first=True)
first.save(FIRST)

for path,expected in [(MASTER,{'Must Have':58,'Good To Have':10}),(FIRST,{'Initial Discovery':12})]:
    w=load_workbook(path)
    assert w.sheetnames==list(expected)
    present={s.cell(r,1).value for s in w for r in range(11,s.max_row+1)}
    for s in w:
        assert s.max_row-10==expected[s.title]
        assert not any(d.hidden for d in s.row_dimensions.values())
        assert not any(d.hidden for d in s.column_dimensions.values())
        assert not any(c.comment or c.data_type in ['f','e'] for row in s for c in row)
        for row in s:
            for c in row:
                for ref in re.findall(r'\b(?:MH|GH|NEW)-\d{2}\b',str(c.value or '')):
                    assert ref in present,(path.name,c.coordinate,ref)
                assert 'Agnisha Notes' not in str(c.value or '')
                assert 'REVIEW DRAFT' not in str(c.value or '')
    assert 'MetLife supplies' in ' '.join(str(c.value or '') for s in w for row in s for c in row)
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SOURCE_HASH
report={'source':str(SOURCE),'source_sha256':SOURCE_HASH,'full_workbook':str(MASTER),'first_wave_attachment':str(FIRST),'counts':{'Must Have':58,'Good To Have':10,'Initial Discovery':12},'first_wave_ids':FIRST_IDS,'moved_to_introductory_profile':'MH-02','changed_questions':{qid:{key:{'before':original[qid][key],'after':item[key]} for key in fields if original[qid].get(key)!=item.get(key)} for qid,item in items.items() if any(original[qid].get(key)!=item.get(key) for key in fields)}}
(HERE/'change_record.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k!='changed_questions'},indent=2))
