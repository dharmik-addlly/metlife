"""Prepare the 2 December client update from the existing delivery workbook."""
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
import json
import re

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent
PREVIOUS = OUT.parent / '2026-12-01'
STEM = 'AIAE_Development_Status_Gantt_2026-12-02'
OLD_STEM = 'AIAE_Development_Status_Gantt_2026-12-01'
START = datetime(2026, 11, 16)
COLORS = {'Completed': '248364', 'Signed off': '248364', 'In progress': '287CA8',
          'Pending': 'C78517', 'Planned': '8799AC', 'Conditional': '8C68AF'}

wb = load_workbook(PREVIOUS / (OLD_STEM + '.xlsx'))
# ARB approval is waiting for cancelled review sessions to resume.
for sheet in wb:
    for cells in sheet:
        for cell in cells:
            if isinstance(cell.value, str):
                cell.value = cell.value.replace('Calvin is progressing ARB', 'ARB sessions have been cancelled; approval depends on sessions resuming')
for cells in wb['Dependencies'].iter_rows(min_row=2):
    if cells[0].value == 'ARB approval':
        cells[3].value = 'Pending'
        cells[5].value = 'ARB sessions to resume.'
        cells[6].value = 'ARB sessions have been cancelled. Session resumption and approval dates need to be confirmed.'
rows = []
for cells in wb['Progress'].iter_rows(min_row=2):
    name, status, eta, completed, remaining, document = [c.value for c in cells]
    rows.append(dict(name=name, status=status, eta=eta, completed=completed or '',
                     remaining=remaining or '', document=document or '',
                     link=cells[5].hyperlink.target if cells[5].hyperlink else '', pic='Addlly'))

updates = {
    'AIAE platform foundation': (
        'Development database and backend setup completed. Authentication, project/version APIs, storage and durable workflow execution implemented.',
        'Continue UI integration for sign-in, project creation and intake; validate persistence, restart behaviour and hosted setup.'),
    'Requirements-to-code workflow': (
        'Backend requirements-to-code stages implemented; Data Solution Design and Interactive Prototype UI updated. Context Management Agent and LangGraph nodes, transitions and state management refined.',
        'Continue UI creation and backend integration; connect remaining sample/session-based screens and validate the complete requirements-to-code workflow.'),
    'Development checks + Japan-reference validation': (
        'Test Cases UI updated. Iterative workflow testing, bug fixes and re-testing completed to improve execution stability. Backend checks and result APIs implemented.',
        'Connect real execution history and results; complete platform and Japan-reference end-to-end validation with synthetic data and capture evidence.'),
}
for r in rows:
    if r['name'] in updates:
        r['completed'], r['remaining'] = updates[r['name']]
    r['pic'] = {
        'BRD review + scope': 'Agnisha',
        'PRD review + sign-off': 'Priscilla',
        'MetLife services + access': 'Calvin / Bhagath / Pritesh / Yash',
        'AIAE handover': 'Addlly + MetLife',
        'Bangladesh localized simulation': 'Addlly + Bangladesh business stakeholders',
    }.get(r['name'], 'Addlly')

new_task = dict(name='Technical dependency list creation', status='In progress', eta='To confirm',
    pic='Addlly', completed='Initial inventory of SSO, repository, Azure, libraries and CLI requirements compiled.',
    remaining='Finalize the dependency list with required access, owners, delivery dates and blockers; confirm with Bhagath / Pritesh / Yash.',
    document='Add link', link='https://example.com/documents/technical-dependencies')
rows.insert(next(i for i, r in enumerate(rows) if r['name']=='MetLife services + access'), new_task)

old_gantt = wb['Gantt']
windows = {r[0]: (r[2], r[3]) for r in old_gantt.iter_rows(min_row=4, values_only=True)
           if isinstance(r[2], datetime)}
windows[new_task['name']] = (None, None)
notes = [r[0] for r in old_gantt.iter_rows(min_row=4, values_only=True)
         if r[0] and not r[1]]
notes = [n.replace('Integrated build and runtime validation remain pending. Build checks and full end-to-end tests have not been rerun for this update.',
                  'Iterative workflow testing, bug fixes and re-testing completed. Full integrated platform and Japan-reference validation remain pending.')
          .replace('PRD is signed off; its actual sign-off date has not been supplied.', 'PRD signed off on 23 November 2026.') for n in notes]

def style_sheet(ws, widths):
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    for row in ws:
        for c in row:
            c.font = Font(name='Calibri', size=11, color='173B53')
            c.alignment = Alignment(vertical='top', wrap_text=True)

def heading(ws, row):
    for c in ws[row]:
        c.fill = PatternFill('solid', fgColor='123E5B')
        c.font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')

del wb['Progress']
ws = wb.create_sheet('Progress', 1)
ws.append(['Workstream','Current progress','PIC','ETA','Completed / implemented','Remaining work','Documents'])
for r in rows:
    ws.append([r[k] for k in ['name','status','pic','eta','completed','remaining','document']])
    if r['link']: ws.cell(ws.max_row, 7).hyperlink = r['link']
style_sheet(ws, [35,18,28,23,62,67,19])
heading(ws, 1)
for i in range(2, ws.max_row+1):
    ws.row_dimensions[i].height = 86
    if ws.cell(i,7).hyperlink:
        ws.cell(i,7).font = Font(name='Calibri', size=11, color='287CA8', underline='single')
ws.freeze_panes = 'E2'
ws.auto_filter.ref = ws.dimensions
ws.print_title_rows = '1:1'

del wb['Gantt']
ws = wb.create_sheet('Gantt', 0)
ws.append(['AIAE delivery timeline']); ws.merge_cells('A1:L1')
ws.append(['Development started: 16 November 2026 | Status: 2 December 2026 | Planned handover: 1 January 2027']); ws.merge_cells('A2:L2')
ws.append(['Workstream','Current progress','Planned start','Planned finish'] + [f'W{i+1}\n{START+timedelta(days=i*7):%d %b}' for i in range(8)])
for r in rows:
    a,b = windows[r['name']]
    ws.append([r['name'], r['status'], a or 'To confirm', b or 'To confirm'] + ['']*8)
for n in notes:
    ws.append([n]); ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=12)
style_sheet(ws, [42,20,19,19]+[11]*8); heading(ws,3)
ws['A1'].font = Font(name='Calibri',size=20,bold=True,color='123E5B')
for i,r in enumerate(rows,4):
    a,b = windows[r['name']]
    ws.row_dimensions[i].height = 34
    for c in (3,4): ws.cell(i,c).number_format = 'dd mmm yyyy'
    for week in range(8):
        first = START+timedelta(days=week*7)
        if a and a <= first+timedelta(days=6) and b >= first:
            ws.cell(i,week+5).fill = PatternFill('solid',fgColor=COLORS[r['status']])
            if a==b: ws.cell(i,week+5,'◆')
        elif week==2: ws.cell(i,week+5).fill = PatternFill('solid',fgColor='EAF4FB')
for i in range(4+len(rows),ws.max_row+1): ws.row_dimensions[i].height=30
ws.row_dimensions[2].height=26; ws.row_dimensions[3].height=32
ws.freeze_panes='E4'; ws.print_area=ws.dimensions
wb.save(OUT/(STEM+'.xlsx'))

def esc(value): return escape(str(value or ''))
def period(a,b):
    if not a or not b: return 'To confirm'
    return f'{a:%d %b %Y}' if a==b else f'{a:%d %b} – {b:%d %b %Y}'
def footer(n): return f'<footer>AIAE delivery update · 2 December 2026<span>{n} / 4</span></footer></section>'

previous_html = (PREVIOUS/(OLD_STEM+'.html')).read_text(encoding='utf-8')
css = re.search(r'<style>(.*?)</style>',previous_html,re.S).group(1)
css += '\n.progress{font-size:11px;line-height:1.4}.progress td{padding:5px 6px}.progress th{padding:7px 6px}@media print{.progress td{padding:5px 6px}}'
p=['<section><div class="kicker">AIAE · CLIENT DEVELOPMENT UPDATE</div><h1>Delivery timeline</h1><div class="metrics"><div><small>Development started</small><b>16 November 2026</b></div><div><small>Status as of</small><b>2 December 2026 · Week 3</b></div><div><small>Planned handover</small><b>1 January 2027</b></div></div>']
p.append('<div class="legend">'+''.join(f'<span><i style="background:#{c}"></i>{s}</span>' for s,c in COLORS.items() if s!='Signed off')+'<span>Shaded column marks the current week</span></div>')
p.append('<table class="gantt"><tr><th style="width:25%">Workstream</th><th style="width:12%">Current progress</th><th style="width:19%">Planned window</th>'+''.join(f'<th>W{i+1}<br>{START+timedelta(days=i*7):%d %b}</th>' for i in range(8))+'</tr>')
for r in rows:
    a,b=windows[r['name']]
    p.append(f'<tr><td>{esc(r["name"])}</td><td>{r["status"]}</td><td>{period(a,b)}</td>')
    for week in range(8):
        first=START+timedelta(days=week*7)
        bar=f'<span class="bar" style="background:#{COLORS[r["status"]]}">{"◆" if a==b else "&nbsp;"}</span>' if a and a<=first+timedelta(days=6) and b>=first else ''
        p.append(f'<td class="week {"current" if week==2 else ""}">{bar}</td>')
    p.append('</tr>')
p.append('</table><div class="summary"><div><b>Latest development progress</b><p>Development database/backend setup completed. Data Solution Design, Test Cases and Interactive Prototype UI updated. Context Management and workflow orchestration refined; iterative testing and fixes completed.</p></div><div><b>Pending priorities</b><p>Continue UI integration and end-to-end validation. Finalize the technical dependency list and confirm MetLife access and infrastructure dates.</p></div></div><p class="note">Bars show planned windows, not percentage completion; pending dependencies may affect the handover target. The Bangladesh simulation remains conditional on usable local inputs. The technical dependency list schedule needs confirmation.</p>'+footer(1))

for page, subset in enumerate([rows[:9],rows[9:]],2):
    p.append(f'<section><div class="kicker">PROGRESS AND REMAINING WORK</div><h1>Delivery progress{" — continued" if page==3 else ""}</h1><p class="subtitle">Status as of 2 December 2026 · ETAs follow the delivery schedule. Conditional dates are provisional.</p><table class="progress"><tr><th style="width:19%">Workstream / status</th><th style="width:13%">PIC</th><th style="width:10%">ETA</th><th style="width:25%">Completed / implemented</th><th style="width:25%">Remaining work</th><th style="width:8%">Documents</th></tr>')
    for r in subset:
        link=f'<a href="{esc(r["link"])}">{esc(r["document"])}</a>' if r['link'] else esc(r['document'])
        p.append(f'<tr><td><b>{esc(r["name"])}</b><br><small>{r["status"]}</small></td><td>{esc(r["pic"])}</td><td>{esc(r["eta"])}</td><td>{esc(r["completed"])}</td><td>{esc(r["remaining"])}</td><td>{link}</td></tr>')
    p.append('</table><p class="note">Team PICs are shown where individual ownership needs confirmation. Iterative workflow checks are completed; full integrated platform and Japan-reference validation remain pending.</p>'+footer(page))

p.append('<section><div class="kicker">DEPENDENCIES AND DEPLOYMENT</div><h1>MetLife dependencies and delivery dates</h1><p class="subtitle">VDI setup is completed. CAF, MetIQ and database/resource access remain pending and depend on ARB approval.</p><table><tr><th style="width:18%">Activity</th><th style="width:13%">PIC</th><th style="width:16%">Planned window / required by</th><th style="width:10%">Current status</th><th style="width:19%">Dependencies</th><th style="width:24%">Next step</th></tr>')
for values in wb['Dependencies'].iter_rows(min_row=2,values_only=True):
    name,a,b,status,pic,dependency,next_step=values
    if not status: continue
    dates=period(a,b) if isinstance(a,datetime) else str(a)
    if isinstance(b,datetime) and b<datetime(2026,12,2) and status not in ('Completed','Signed off'):
        dates+=' (revised date to confirm)'
    p.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in [name,pic,dates,status,dependency,next_step])+'</tr>')
p.append('</table><p class="note">Development database/backend setup does not establish MetLife database or resource access. Outstanding MetLife delivery dates need confirmation; Addlly coordinates readiness and follow-up.</p><h2>Schedule considerations</h2><ul><li>The 1 January 2027 handover depends on approvals, access, integration, regression and year-end availability.</li><li>The 4–8 January Bangladesh simulation remains provisional. Regional development and Japan-reference validation proceed independently.</li></ul>'+footer(4))
html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE Development Update · 2 December 2026</title><style>'+css+'</style></head><body>'+ '\n'.join(p)+'</body></html>'
(OUT/(STEM+'.html')).write_text(html,encoding='utf-8')
(OUT/'status-data.json').write_text(json.dumps({'as_of':'2026-12-02','workstreams':rows},indent=2),encoding='utf-8')
assert len(rows)==17 and html.count('<section>')==4
assert all(r['pic'] for r in rows)
assert next(r for r in rows if r['name']=='AIAE platform prototype')['status']=='Completed'
assert next(r for r in rows if r['name']=='PRD review + sign-off')['eta']=='23 Nov 2026'
assert 'aiae_development' not in html and 'code freeze' not in html
assert html.count('<a href=')==sum(bool(r['link']) for r in rows)
print('Updated 17 workstreams; PIC populated; existing document links and delivery dates preserved.')
