"""Client-facing development update, using the confirmed 16 November start."""
from datetime import date, timedelta
from pathlib import Path
from html import escape
import json
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OUT=Path(__file__).resolve().parent
START=date(2026,11,16)
FINISH=date(2027,1,1)
AS_OF=date(2026,11,30)
CURRENT_WEEK=(AS_OF-START).days//7+1
STEM='AIAE_Development_Status_Gantt_2026-11-30'

# Workstream, planned first/last week, progress, completed work, remaining work.
ROWS=[('BRD review + scope', 1, 1, 'Signed off', 'BRD sign-off received on 27 November 2026.', 'No further sign-off pending for the current BRD.'), ('PRD review + sign-off', 1, 1, 'Signed off', 'PRD signed off by Priscilla.', 'No further sign-off pending for the current PRD.'), ('AIAE platform prototype', 1, 1, 'Completed', 'Prototype completed as of 25 November 2026, including application screens, navigation, editors and stage views.', 'None for the completed prototype.'), ('MetLife services + access', 1, 3, 'Pending', 'VDI setup completed; development environment ready. Calvin is progressing ARB.', 'CAF cloud infrastructure, MetIQ project API access and database/resource access depend on ARB approval. Remaining technical readiness needs confirmation.'), ('AIAE platform foundation', 2, 3, 'In progress', 'Backend authentication, project/version APIs, database migrations, file storage and durable workflow execution implemented.', 'Connect sign-in, project creation and intake screens to real services; validate persistence and restart behaviour.'), ('Requirements-to-code workflow', 3, 4, 'In progress', 'Backend requirements, data design, planning and prototype generation implemented; architecture and dataset APIs added. Planning page has API calls.', 'Replace sample/session-based screens with saved backend data. Connect the active prototype page and validate the full workflow.'), ('Generated POC build', 4, 6, 'In progress', 'Backend code generation, container execution, protected checks, repair and build-download APIs implemented.', 'Connect Build screens to real candidates, execution and results; generate and validate the agreed POC.'), ('Guardrails + evaluators', 4, 6, 'In progress', 'Backend input/version checks, protected test artifacts, restricted execution and verification controls implemented.', 'Run integrated security, access, invalid-input, failure and recovery checks.'), ('Configured reviews + returned results', 3, 6, 'In progress', 'Backend version-bound decisions, reviewer checks and stage gates implemented; review screens exist.', 'Replace session-only review state with persisted decisions and verify stale or unauthorised actions are blocked.'), ('Development checks + evidence', 5, 6, 'In progress', 'Backend build checks, final regression result APIs and automated test suites implemented; Test screens contain sample results.', 'Connect real execution and result history, replace timed demonstrations and run integrated platform/POC checks.'), ('Controlled change + corrections', 6, 7, 'In progress', 'Backend code-change pilot supports plan review, file checks, bounded edits and diff review.', 'Connect the UI to real change runs; integrate the pilot with the governed workflow and verify preservation of human edits.'), ('Regression + KT + handover pack', 6, 7, 'In progress', 'Setup guidance and backend handover archive/preview APIs implemented, including test evidence and draft business UAT sheets.', 'Complete end-to-end regression, receiving-team setup, knowledge transfer and final platform/POC handover packages.'), ('AIAE handover', 7, 7, 'Planned', 'Handover target and required deliverables defined.', 'Confirm readiness and receipt of verified packages, results and outstanding items.')]
# Activity, baseline start/end offsets, status, owner, dependencies, next step.
DEPS=[
    ('ARB approval',0,0,'In progress','Calvin','None identified','Final ARB approval and revised delivery date need to be confirmed.'),
    ('Database + resource access',7,7,'Pending','Bhagath / Yash','Depends on ARB approval.','Access provisioning and revised delivery date need to be confirmed.'),
    ('VDI setup',7,7,'Completed','Bhagath / Yash','None outstanding','Development environment ready.'),
    ('CAF — cloud infrastructure',None,None,'Pending','Bhagath / Yash','Depends on ARB approval.','Provisioning scope and delivery date need to be confirmed.'),
    ('MetIQ — project API access',7,7,'Pending','Bhagath / Yash','Depends on ARB approval.','API access and revised delivery date need to be confirmed.'),
    ('Platform deployment + hosting setup',7,18,'Pending','Addlly + Bhagath / Yash','CAF infrastructure; database and required service access','Installation and readiness checks pending; feasibility of 4 December target needs confirmation.'),
    ('Development hosting ready',18,18,'Pending','Bhagath / Yash','CAF provisioning and platform deployment','Hosted platform startup and readiness need to be confirmed.'),
    ('Generated POC deployment',42,44,'Planned','Addlly + Bhagath / Yash','POC build completion; hosting and service access ready','Deployment planned for 28–30 December, subject to readiness.'),
    ('Deployment verification',45,46,'Planned','Addlly + Bhagath / Yash','Generated POC deployment','Startup, access, migrations and smoke-test verification before handover.')
]
NOTES=['BRD review and PRD sign-off are tracked separately. PRD is signed off by Priscilla; BRD sign-off was received on 27 November 2026.', 'Development progress reflects current application implementation. Existing screens and backend code do not establish completed end-to-end integration.', 'VDI setup is completed; the development environment is ready. CAF cloud infrastructure and MetIQ project API access are pending and depend on ARB approval. Calvin is progressing ARB; database/resource access also depends on ARB approval. Bhagath/Yash are responsible for MetLife access and infrastructure readiness.', 'Integrated build and runtime validation remain pending. Build checks and full end-to-end tests have not been rerun for this update.', 'Bars show planned windows, not actual completion dates or percentage estimates. PRD is signed off; its actual sign-off date has not been supplied. BRD sign-off was received on 27 November 2026.', 'The 1 January 2027 handover target depends on pending approvals/access, integration, regression and year-end availability. Formal MetLife QA/UAT and acceptance follow separately.']
COLORS={'Final review pending': 'C78517', 'In progress': '287CA8', 'Pending': 'C78517', 'Planned': '8799AC', 'Signed off': '248364', 'Completed': '248364'}
TECH=[('Readiness and version reconciliation', '26 Nov 2026', 'Addlly lead', 'To complete', 'Reconcile the 109-item inventory with current application packages; identify missing access, conditional selections and owners. Confirm commitments with Bhagath/Yash.'), ('AIAE sign-in and roles', '26 Nov 2026', 'Addlly + MetLife', 'Approach to confirm', 'AIAE authentication is separate from company GitHub SSO. Confirm user roles and the sign-in approach; direct Entra/MSAL applies only if selected.'), ('Company GitHub SSO', '30 Nov 2026', 'Bhagath / Yash*', 'Availability to confirm', 'Identity/GitHub administrators to confirm account type, organisation policy and Microsoft Entra SSO. Company GitHub access does not grant AIAE administrator rights.'), ('GitHub App and repo access', '27 Nov 2026', 'Bhagath / Yash*', 'Availability to confirm', 'Organisation-owner approval, registered App, selected repositories and development branch; scoped repo permissions and server-side credential delivery. Live access depends on SSO.'), ('GitHub callbacks and connection', '30 Nov 2026', 'Addlly + MetLife', 'Integration pending', 'Same-site UI/API HTTPS, callback/webhook URLs and signatures; verify repo listing, branch binding and denied/revoked access. Local Git/source ZIP remains a fallback.'), ('CAF — cloud infrastructure', '30 Nov 2026', 'Bhagath / Yash*', 'Pending', 'Depends on ARB approval. Approved subscription, resource group, region and quota; AKS frontend/API/worker, ACR pinned images and trusted-worker persistent disk provisioned.'), ('Isolated build/test environment', '30 Nov 2026', 'Bhagath / Yash*', 'Availability to confirm', 'Dedicated runner pool/namespace and disposable sandboxed Jobs. Generated code needs restricted network/filesystem access, no platform secrets and no Docker socket.'), ('Database and artifact storage', '30 Nov 2026', 'Bhagath / Yash*', 'Pending', 'PostgreSQL and Blob resources/access available; direct runner database access blocked. Addlly to complete and verify the Blob adapter and storage integration.'), ('Secrets, network and HTTPS', '30 Nov 2026', 'Bhagath / Yash*', 'Availability to confirm', 'Key Vault, Workload Identity, VNet/private rules, DNS/TLS and ingress available; scoped model, registry and GitHub routes. No platform identity in generated-code Jobs.'), ('MetIQ — project API access', '30 Nov 2026', 'Bhagath / Yash*', 'Pending', 'Depends on ARB approval. Approved endpoint, authentication, model route and quota need confirmation. The current model adapter uses Vertex/Gemini; MetIQ compatibility and integration need verification.'), ('Libraries and package access', '27 Nov 2026', 'Addlly + MetLife', 'Approval to confirm', 'Approve selected versions and registry access for backend, analysis, frontend and supporting libraries. Reconcile pyjwt, pwdlib, Redux Toolkit, react-redux and axios; conditional packages are not automatic requirements.'), ('Core development CLI (P0)', '27 Nov 2026', 'Bhagath / Yash*', 'Availability to confirm', 'Git, rg, Python 3.14.7, uv, Node, npm and Docker/buildx available in the appropriate trusted build/worker environment; Addlly to verify locked installation and build commands.'), ('Deployment CLI (P1)', '30 Nov 2026', 'Bhagath / Yash*', 'Availability to confirm', 'az and kubectl available to scoped operators/pipelines; Terraform only if selected. Generated-code Jobs receive no cluster credentials.'), ('Generated-project toolchains', '30 Nov 2026', 'Addlly + MetLife', 'Selection pending', 'Qualify selected language/runtime, compiler, package manager, lint and test tools inside isolated runners. Language servers apply where the selected analysis scope requires them.'), ('Observability and recovery', '04 Dec 2026', 'Addlly + MetLife', 'Pending', 'Monitor/Log Analytics, redaction and retention configured; database, artifact and workspace backup/restore verified with scoped deployment access.'), ('Integrated hosting readiness', '04 Dec 2026', 'Addlly + MetLife', 'Planned', 'Verify startup, migrations, access, storage, model calls, runner isolation and recovery after preceding dependencies are ready. Missing items need an owner and recovery date.')]

INVENTORY=json.loads((OUT/'technical-inventory.json').read_text(encoding='utf-8'))

def window(r):
    if r[0]=='AIAE handover': return FINISH,FINISH
    return START+timedelta(days=(r[1]-1)*7),START+timedelta(days=(r[2]-1)*7+4)
def period(a,b): return f'{a:%d %b %Y}' if a==b else f'{a:%d %b} – {b:%d %b %Y}'

def eta(r):
    if r[0]=='BRD review + scope': return '27 Nov 2026'
    if r[0]=='PRD review + sign-off': return '23 Nov 2026'
    if r[0]=='AIAE platform prototype': return '25 Nov 2026'
    return f'{window(r)[1]:%d %b %Y}'

def document_link(i):
    return f'https://example.com/documents/aiae-{i:02d}'

def dependency_window(a,b,status):
    if a is None or b is None: return 'To confirm'
    value=period(START+timedelta(days=a),START+timedelta(days=b))
    if START+timedelta(days=b)<AS_OF and status!='Completed':
        value+=' (revised date to confirm)'
    return value

def setup(ws,widths):
    for i,w in enumerate(widths,1): ws.column_dimensions[get_column_letter(i)].width=w
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.orientation='landscape'; ws.page_setup.paperSize=ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth=1; ws.page_setup.fitToHeight=1
    ws.sheet_view.showGridLines=False
    for row in ws:
        for c in row: c.font=Font(name='Calibri',size=11,color='173B53'); c.alignment=Alignment(vertical='top',wrap_text=True)
def heading(ws,n):
    for c in ws[n]: c.fill=PatternFill('solid',fgColor='123E5B'); c.font=Font(name='Calibri',size=11,bold=True,color='FFFFFF')

def workbook():
    wb=Workbook(); ws=wb.active; ws.title='Gantt'
    ws.append(['AIAE delivery timeline']); ws.merge_cells('A1:K1')
    ws.append(['Development started: 16 November 2026 | Status: 30 November 2026 | Planned handover: 1 January 2027']); ws.merge_cells('A2:K2')
    ws.append(['Workstream','Current progress','Planned start','Planned finish']+[f'W{i+1}\n{START+timedelta(days=i*7):%d %b}' for i in range(7)])
    for r in ROWS:
        a,b=window(r); ws.append([r[0],r[3],a,b]+['◆' if r[0]=='AIAE handover' and w==7 else ' ' if r[1]<=w<=r[2] else '' for w in range(1,8)])
    ws.append(['Bars = planned windows, not percentage completion | Green = signed off / completed | Blue = in progress | Amber = pending / final review pending | Grey = planned']); ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=11)
    for n in NOTES: ws.append([n]); ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=11)
    setup(ws,[39,24,17,17]+[12]*7); heading(ws,3)
    ws['A1'].font=Font(size=20,bold=True,color='123E5B'); ws.row_dimensions[1].height=30
    ws.row_dimensions[2].height=25; ws.row_dimensions[3].height=35
    for i,r in enumerate(ROWS,4):
        ws.row_dimensions[i].height=35
        for c in (3,4): ws.cell(i,c).number_format='dd mmm yyyy'
        for w in range(1,8):
            c=ws.cell(i,w+4)
            if r[1]<=w<=r[2]: c.fill=PatternFill('solid',fgColor=COLORS[r[3]])
            elif w==CURRENT_WEEK: c.fill=PatternFill('solid',fgColor='EAF4FB')
    for i in range(4+len(ROWS),ws.max_row+1): ws.row_dimensions[i].height=28
    ws.freeze_panes='E4'; ws.print_area=ws.dimensions
    ws=wb.create_sheet('Progress'); ws.append(['Workstream','Current progress','ETA','Completed / implemented','Remaining work','Documents'])
    for i,r in enumerate(ROWS,1):
        ws.append([r[0],r[3],eta(r),r[4],r[5],'Add link'])
        ws.cell(i+1,6).hyperlink=document_link(i)
    setup(ws,[33,22,25,65,70,14]); heading(ws,1); ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    for i in range(2,len(ROWS)+2):
        ws.row_dimensions[i].height=80
        ws.cell(i,6).font=Font(name='Calibri',size=11,color='287CA8',underline='single')
    ws.append(['Document links are editable placeholders.'])
    ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=6)
    ws=wb.create_sheet('Dependencies')
    ws.append(['Activity','Planned start / required by','Planned finish','Current status','PIC (Person in charge)','Dependencies','Next step'])
    for name,a,b,status,owner,dependencies,next_step in DEPS:
        ws.append([name,START+timedelta(days=a) if a is not None else 'To confirm',START+timedelta(days=b) if b is not None else 'To confirm',status,owner,dependencies,next_step])
    setup(ws,[35,23,18,18,26,49,65]); heading(ws,1); ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    for row in ws.iter_rows(min_row=2):
        for c in row[1:3]: c.number_format='dd mmm yyyy'
        ws.row_dimensions[row[0].row].height=70
    ws.append(['Dates retain the baseline. Past dates for pending items require a revised date; dates for completed items are planned windows, not actual completion dates.'])
    ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=7)
    ws=wb.create_sheet('Technical deadlines')
    ws.append(['Item','Proposed required by','Proposed coordinator','Current status','Required outcome / dependency'])
    for row in TECH: ws.append(row)
    setup(ws,[32,21,24,27,105]); heading(ws,1); ws.freeze_panes='A2'
    ws.auto_filter.ref=ws.dimensions
    for i in range(2,len(TECH)+2): ws.row_dimensions[i].height=75
    ws.page_setup.fitToHeight=0
    ws.print_title_rows='1:1'
    for note in [
        'Proposed targets for confirmation; these dates were not specified in the email and are not agreed commitments.',
        '* Bhagath/Yash are responsible for MetLife access and infrastructure readiness; specialist delivery owners need confirmation. Addlly owns end-to-end readiness tracking, verification and follow-up.',
        'As of 30 Nov: past proposed dates need completion confirmation or revised dates; Addlly to follow up with Bhagath/Yash on outstanding items and delivery impact.',
        'The original dependency dates remain in Dependencies. Proposed dates are retained for tracking; outstanding items and feasibility of the 4 Dec hosting milestone need confirmation.'
    ]:
        ws.append([note]); ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=5)
        ws.cell(ws.max_row,1).alignment=Alignment(wrap_text=True,vertical='top'); ws.row_dimensions[ws.max_row].height=34
    ws=wb.create_sheet('Stack inventory')
    ws.append(['Category','Requirement / package','Purpose','Scope / qualification','Current direct declaration','Proposed target'])
    for row in INVENTORY: ws.append(row)
    setup(ws,[25,40,100,55,58,20]); heading(ws,1); ws.freeze_panes='C2'; ws.auto_filter.ref=ws.dimensions
    ws.page_setup.fitToHeight=0; ws.print_title_rows='1:1'
    for i in range(2,len(INVENTORY)+2): ws.row_dimensions[i].height=65
    wb.save(OUT/(STEM+'.xlsx'))

def html_report():
    p=['<section><div class="kicker">AIAE · CLIENT DEVELOPMENT UPDATE</div><h1>Delivery timeline</h1><div class="metrics"><div><small>Development started</small><b>16 November 2026</b></div><div><small>Status as of</small><b>30 November 2026 · Week 3</b></div><div><small>Planned handover</small><b>1 January 2027</b></div></div>']
    p.append('<div class="legend"><span><i style="background:#248364"></i>Signed off / completed</span><span><i style="background:#287ca8"></i>In progress</span><span><i style="background:#c78517"></i>Pending / final review pending</span><span><i style="background:#8799ac"></i>Planned</span><span>Shaded column: current week</span></div>')
    p.append('<table class="gantt"><tr><th style="width:25%">Workstream</th><th style="width:15%">Current progress</th><th style="width:18%">Planned window</th>'+''.join(f'<th>W{i+1}<br>{START+timedelta(days=i*7):%d %b}</th>' for i in range(7))+'</tr>')
    for r in ROWS:
        a,b=window(r); p.append(f'<tr><td>{escape(r[0])}</td><td>{r[3]}</td><td>{period(a,b)}</td>')
        for w in range(1,8):
            bar=f'<span class="bar" style="background:#{COLORS[r[3]]}">{"◆" if r[0]=="AIAE handover" else "&nbsp;"}</span>' if r[1]<=w<=r[2] else ''
            p.append(f'<td class="week {"current" if w==CURRENT_WEEK else ""}">{bar}</td>')
        p.append('</tr>')
    p.append('</table><div class="summary"><div><b>Completed / implemented</b><p>BRD signed off on 27 November; PRD signed off by Priscilla. Prototype completed as of 25 November 2026. VDI development environment ready. Backend workflow and generation components implemented.</p></div><div><b>Pending priorities</b><p>Calvin progressing ARB. Addlly to coordinate technical readiness with Bhagath/Yash and complete application integration and validation.</p></div></div><p class="note">Bars show planned windows, not percentage completion; pending dependencies may affect the handover target.</p><footer>Delivery plan: 16 Nov 2026 - 1 Jan 2027<span>1 / 3</span></footer></section>')
    p.append('<section><div class="kicker">PROGRESS AND REMAINING WORK</div><h1>Delivery progress</h1><p class="subtitle">Status as of 30 November 2026 · ETAs follow the delivery schedule.</p><table class="progress"><tr><th style="width:20%">Workstream / status</th><th style="width:12%">ETA</th><th style="width:29%">Completed / implemented</th><th style="width:32%">Remaining work</th><th style="width:7%">Documents</th></tr>')
    for i,r in enumerate(ROWS,1):
        p.append(f'<tr><td><b>{escape(r[0])}</b><br><small>{r[3]}</small></td><td>{eta(r)}</td><td>{escape(r[4])}</td><td>{escape(r[5])}</td><td><a href="{document_link(i)}">Add link</a></td></tr>')
    p.append('</table><p class="note">Target ETAs depend on access, integration and validation. Build and end-to-end checks have not been rerun for this update. Document links are editable placeholders.</p><footer>AIAE delivery update - 30 November 2026<span>2 / 3</span></footer></section>')
    p.append('<section><div class="kicker">DEPENDENCIES AND DEPLOYMENT</div><h1>MetLife dependencies and delivery dates</h1><p class="subtitle">VDI setup is completed. CAF, MetIQ and database/resource access remain pending and depend on ARB approval.</p><table><tr><th style="width:18%">Activity</th><th style="width:13%">PIC<br>(Person in charge)</th><th style="width:16%">Planned window / required by</th><th style="width:10%">Current status</th><th style="width:19%">Dependencies</th><th style="width:24%">Next step</th></tr>')
    for name,a,b,status,owner,dependencies,next_step in DEPS:
        p.append(f'<tr><td><b>{escape(name)}</b></td><td>{escape(owner)}</td><td>{dependency_window(a,b,status)}</td><td><b>{status}</b></td><td>{escape(dependencies)}</td><td>{escape(next_step)}</td></tr>')
    p.append('</table><p class="note">Dates retain the baseline. Past dates for pending items need revised-date confirmation; completed rows show planned windows, not actual completion dates. Addlly coordinates end-to-end readiness and follow-up.</p><h2>Schedule considerations</h2><ul>'+''.join('<li>'+escape(NOTES[i])+'</li>' for i in [2,5])+'</ul><footer>AIAE delivery update - 30 November 2026<span>3 / 3</span></footer></section>')
    css='''*{box-sizing:border-box}body{margin:0;background:#e9eef3;color:#173b53;font:13px/1.4 "Segoe UI",Arial,sans-serif}section{width:1120px;margin:22px auto;padding:30px 36px;background:white;break-after:page}h1{font-size:26px;margin:4px 0 12px}h2{font-size:15px;margin:16px 0 6px}.kicker{color:#287ca8;font-size:10px;font-weight:700;letter-spacing:1.5px}.metrics{display:flex;gap:40px;margin:10px 0 14px}.metrics div{flex:1;border-left:3px solid #287ca8;padding-left:12px}.metrics small{display:block}.metrics b{display:block;font-size:16px;margin-top:2px}.legend{display:flex;flex-wrap:wrap;gap:15px;font-size:10px;margin:12px 0}.legend span{display:flex;gap:5px;align-items:center}.legend i{width:13px;height:9px}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:10.5px;line-height:1.35}th{background:#123e5b;color:white;text-align:left;padding:7px}td{vertical-align:top;padding:7px;border-bottom:1px solid #d7e1e9;overflow-wrap:break-word}.gantt td{vertical-align:middle;padding-top:5px;padding-bottom:5px}.gantt td:first-child{font-weight:600}.gantt .week{padding:5px 2px;border-left:1px solid #e4eaf0}.bar{display:block;min-height:13px;text-align:center}.current{background:#eaf4fb}small{font-size:10px;color:#4c6578}.summary{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:14px;font-size:11px}.summary b{color:#18684d}.summary div:last-child b{color:#236c96}.summary p{margin:4px 0}.note{font-size:10px;color:#4c6578;margin:11px 0}.subtitle{font-size:12px;color:#4c6578;margin:0 0 15px}.progress td{padding:4px 5px}.progress{font-size:10px;line-height:1.3}a{color:#216b94;text-decoration:underline}.technical td{padding:4px 7px}li{font-size:11px;margin:5px 0}ul{padding-left:17px}footer{border-top:1px solid #d7e1e9;margin-top:15px;padding-top:7px;font-size:9px;color:#4c6578;display:flex;justify-content:space-between}@page{size:A4 landscape;margin:8mm}@media print{body{background:white}section{width:auto;margin:0;padding:4mm;break-after:page}section:last-child{break-after:auto}tr{break-inside:avoid}}@media screen and (max-width:1120px){section{width:100%;padding:20px;overflow:auto}table{min-width:850px}}'''
    (OUT/(STEM+'.html')).write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE Development Update · 30 November 2026</title><style>'+css+'</style></head><body>'+''.join(p)+'</body></html>',encoding='utf-8')

def verify():
    wb=load_workbook(OUT/(STEM+'.xlsx'))
    assert wb.sheetnames==['Gantt','Progress','Dependencies','Technical deadlines','Stack inventory']
    assert wb['Gantt']['C4'].value.date()==START and wb['Gantt'].cell(3+len(ROWS),4).value.date()==FINISH
    dependency_status={r[0]:r[3] for r in DEPS}
    assert all(dependency_status[k]=='Pending' for k in ['Database + resource access','MetIQ \u2014 project API access','CAF \u2014 cloud infrastructure'])
    assert dependency_status['VDI setup']=='Completed'
    assert len(INVENTORY)==114
    assert dependency_status['ARB approval']=='In progress'
    assert next(r for r in ROWS if r[0]=='PRD review + sign-off')[3]=='Signed off'
    text=(OUT/(STEM+'.html')).read_text(encoding='utf-8')
    assert text.count('<section>')==3
    assert 'BRD sign-off received on 27 November 2026.' in text
    assert text.count('href=')==len(ROWS)
    assert wb['Progress'].max_column==6 and wb['Dependencies'].max_column==7
    assert '30 November 2026 · Week 3' in text
    for forbidden in ('Scenario','S1','aiae_development','code freeze','Identity, GitHub and Azure','Tooling, integration and readiness'): assert forbidden not in text,forbidden
    for ws in wb:
        for row in ws:
            for c in row:
                if c.hyperlink: assert c.hyperlink.target.startswith('https://example.com/documents/')
                if isinstance(c.value,str): assert not any(x in c.value for x in ('Scenario','S1','aiae_development'))

if __name__=='__main__':
    workbook(); html_report(); verify()
    (OUT/'status-data.json').write_text(json.dumps({'start':START.isoformat(),'as_of':AS_OF.isoformat(),'planned_handover':FINISH.isoformat(),'workstreams':ROWS,'dependencies':DEPS,'etas':{r[0]:eta(r) for r in ROWS},'technical_targets':TECH,'notes':NOTES},indent=2),encoding='utf-8')
    print('Client Excel and HTML verified: one 16 November start; full delivery scope; development assessed from application code; editable document placeholders; no source references.')
