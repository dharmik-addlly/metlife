"""Client delivery update with post-handover dates TBD."""
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
import json
import re

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent
PREVIOUS = OUT.parent / '2026-12-04'
OLD_STEM = 'AIAE_Development_Status_Gantt_2026-12-04'
STEM = 'AIAE_Development_Status_Gantt_2026-12-11'
START = datetime(2026, 11, 16)
AS_OF = datetime(2026, 12, 11)
COLORS = {'Completed':'248364', 'Signed off':'248364', 'In progress':'287CA8',
          'Pending':'C78517', 'Planned':'8799AC'}
SECOND = 'Second market — to confirm'
PROPOSAL = 'Dates for activities after handover are TBD. They depend on a stable test version, approved access, market inputs and reviewer availability.'
wb = load_workbook(PREVIOUS/(OLD_STEM+'.xlsx'))
rows = []
for cells in wb['Progress'].iter_rows(min_row=2):
    row = dict(zip(['name','status','pic','eta','completed','remaining','document'], [c.value or '' for c in cells]))
    row['link'] = cells[6].hyperlink.target if cells[6].hyperlink else ''
    rows.append(row)
windows = {r[0]:tuple(v if isinstance(v,datetime) else None for v in r[2:4])
           for r in wb['Gantt'].iter_rows(min_row=4,values_only=True) if r[1]}
uat_names = [r[0] for r in wb['Business UAT plan'].iter_rows(min_row=4,values_only=True) if r[0]]
uat_dependencies = {r[0]:r[5] for r in wb['Business UAT plan'].iter_rows(min_row=4,values_only=True) if r[0]}
base_names = [name for name in windows if name not in uat_names]
weekly = json.loads((OUT/'weekly-update.json').read_text(encoding='utf-8'))
for r in rows:
    if r['name'] in weekly['updates']:
        r.update(weekly['updates'][r['name']])
    if r['name'] in uat_dependencies:
        r['dependency'] = uat_dependencies[r['name']]
insert_at = next(i for i,r in enumerate(rows) if r['name']=='Market discovery questionnaire preparation')
for i,task in enumerate(weekly['new_tasks']):
    r = {k:v for k,v in task.items() if k not in ('start','finish')}
    rows.insert(insert_at+i,r)
    windows[r['name']] = tuple(datetime.fromisoformat(task[k]) if task[k] else None for k in ('start','finish'))
    base_names.append(r['name'])
uat_rows = [r for r in rows if r['name'] in uat_names]
dependencies = [list(v) for v in wb['Dependencies'].iter_rows(min_row=2,values_only=True) if v[3]]
for r in dependencies:
    if r[0]=='ARB approval':
        r[1]='Session: 16 Dec 2026; approval: TBD'
        r[2]='TBD'
        r[3]='Pending'
        r[4]='Calvin'
        r[5]='Outcome of the ARB session on 16 December 2026.'
        r[6]='Calvin has the ARB session scheduled for 16 December. Approval and dependent delivery dates need confirmation after the session.'
    if r[0]=='Platform deployment + hosting setup':
        r[6]='Installation and readiness checks remain pending; the 4 December baseline date has passed. Revised delivery date needs confirmation.'

edge=Side(style='thin',color='B8C9D6')
border=Border(left=edge,right=edge,top=edge,bottom=edge)
def sheet_style(ws,widths,header=1):
    for i,width in enumerate(widths,1): ws.column_dimensions[get_column_letter(i)].width=width
    ws.sheet_view.showGridLines=False
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.orientation='landscape'; ws.page_setup.paperSize=ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth=1; ws.page_setup.fitToHeight=0
    merged={r for area in ws.merged_cells.ranges for r in range(area.min_row,area.max_row+1)}
    for row in ws:
        for c in row:
            c.font=Font(name='Calibri',size=11,color='173B53')
            c.alignment=Alignment(vertical='top',wrap_text=True)
            if c.row not in merged: c.border=border
    for c in ws[header]:
        c.fill=PatternFill('solid',fgColor='123E5B'); c.font=Font(name='Calibri',size=11,bold=True,color='FFFFFF')
    ws.print_title_rows=f'{header}:{header}'

for name in ['Gantt','Progress','Dependencies','Business UAT plan']: del wb[name]
ws=wb.create_sheet('Gantt',0)
ws.append(['AIAE delivery timeline and two-market business UAT']); ws.merge_cells('A1:K1')
ws.append(['Status: 11 December 2026 | Handover: 1 January 2027 | Japan UAT due: TBD | Second-market UAT / feedback due: TBD']); ws.merge_cells('A2:K2')
ws.append(['Workstream','Current progress','Start','Finish']+[f'W{i+1}\n{START+timedelta(days=i*7):%d %b}' for i in range(7)])
gantt_rows=[r for r in rows if r['name'] in windows]
for r in gantt_rows: ws.append([r['name'],r['status'],*(value or 'TBD' for value in windows[r['name']])]+['']*7)
for note in ['Bars show planned windows, not percentage completion; pending dependencies may affect dates.',PROPOSAL,
             'The 1 January handover remains the development handover. Business UAT and closure follow afterwards.',
             'Second market — to confirm. Both Japan and the selected second market are included in business UAT.',
             'Five working days reserved for fixes after final feedback, followed by two working days for retesting. New scope or unresolved blockers may require revised dates.']:
    ws.append([note]); ws.merge_cells(start_row=ws.max_row,start_column=1,end_row=ws.max_row,end_column=11)
sheet_style(ws,[43,19,18,18]+[11]*7,3)
for i,r in enumerate(gantt_rows,4):
    a,b=windows[r['name']]; ws.row_dimensions[i].height=32
    for c in (3,4): ws.cell(i,c).number_format='dd mmm yyyy'
    for week in range(7):
        first=START+timedelta(days=week*7)
        if a and b and a<=first+timedelta(days=6) and b>=first:
            c=ws.cell(i,week+5); c.fill=PatternFill('solid',fgColor=COLORS[r['status']])
            if a==b: c.value='◆'
        elif week==3: ws.cell(i,week+5).fill=PatternFill('solid',fgColor='EAF4FB')
for i in range(4+len(gantt_rows),ws.max_row+1): ws.row_dimensions[i].height=30
ws.row_dimensions[1].height=28; ws.row_dimensions[2].height=32; ws.row_dimensions[3].height=34
ws.freeze_panes='E4'

ws=wb.create_sheet('Progress',1)
ws.append(['Workstream','Current progress','PIC','ETA','Completed / implemented','Remaining work','Documents'])
for r in rows:
    ws.append([r[k] for k in ['name','status','pic','eta','completed','remaining','document']])
    if r['link']: ws.cell(ws.max_row,7).hyperlink=r['link']
sheet_style(ws,[35,18,28,23,62,67,19]); ws.freeze_panes='E2'; ws.auto_filter.ref=ws.dimensions
for i in range(2,ws.max_row+1):
    ws.row_dimensions[i].height=86
    if ws.cell(i,7).hyperlink: ws.cell(i,7).font=Font(name='Calibri',size=11,color='287CA8',underline='single')
ws=wb.create_sheet('Dependencies',2)
ws.append(['Activity','Start / required by','Finish','Current status','PIC','Dependencies','Next step'])
for r in dependencies: ws.append(r)
sheet_style(ws,[35,21,18,18,28,49,65]); ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
for cells in ws.iter_rows(min_row=2):
    ws.row_dimensions[cells[0].row].height=78
    for c in cells[1:3]: c.number_format='dd mmm yyyy'
ws=wb.create_sheet('Business UAT plan',3)
ws.append(['Two-market business UAT plan - dates TBD']); ws.merge_cells('A1:G1')
ws.append([PROPOSAL]); ws.merge_cells('A2:G2')
ws.append(['Activity','PIC','Start','Due','Status','Dependencies','Outcome'])
for r in uat_rows: ws.append([r['name'],r['pic'],*(value or 'TBD' for value in windows[r['name']]),r['status'],r['dependency'],r['remaining']])
sheet_style(ws,[38,34,18,18,18,65,74],3)
ws.row_dimensions[2].height=34; ws.freeze_panes='C4'
for cells in ws.iter_rows(min_row=4):
    ws.row_dimensions[cells[0].row].height=80
    for c in cells[2:4]: c.number_format='dd mmm yyyy'
wb.save(OUT/(STEM+'.xlsx'))

def esc(value): return escape(str(value or ''))
def period(a,b):
    if not a or not b: return 'TBD'
    return f'{a:%d %b %Y}' if a==b else f'{a:%d %b} – {b:%d %b %Y}'
def footer(n): return f'<footer>AIAE delivery update · 11 December 2026<span>{n} / 7</span></footer></section>'
def timeline(items,first,count):
    if count == 0:
        result = ['<table><tr><th style="width:30%">Activity</th><th style="width:30%">PIC</th><th>Start</th><th>Due</th><th>Status</th></tr>']
        for r in items:
            result.append(f'<tr><td>{esc(r["name"])}</td><td>{esc(r["pic"])}</td><td>TBD</td><td>TBD</td><td>{r["status"]}</td></tr>')
        result.append('</table>')
        return ''.join(result)
    result=['<table class="gantt"><tr><th style="width:28%">Workstream</th><th style="width:12%">Status</th><th style="width:19%">Window / due date</th>']
    result += [f'<th>{first+timedelta(days=i*7):%d %b}</th>' for i in range(count)]
    result.append('</tr>')
    for r in items:
        a,b=windows[r['name']]
        result.append(f'<tr><td>{esc(r["name"])}</td><td>{r["status"]}</td><td>{period(a,b)}</td>')
        for i in range(count):
            w=first+timedelta(days=i*7)
            bar=f'<span class="bar" style="background:#{COLORS[r["status"]]}">{"◆" if a==b else "&nbsp;"}</span>' if a and b and a<=w+timedelta(days=6) and b>=w else ''
            result.append(f'<td class="week {"current" if w<=AS_OF<=w+timedelta(days=6) else ""}">{bar}</td>')
        result.append('</tr>')
    result.append('</table>'); return ''.join(result)

old_html=(PREVIOUS/(OLD_STEM+'.html')).read_text(encoding='utf-8')
css=re.search(r'<style>(.*?)</style>',old_html,re.S).group(1)
css+='\n.uat-summary{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:16px 0}.uat-summary div{padding:12px;background:#eaf4fb}.uat-summary b{display:block;font-size:17px}.uat-summary small{display:block}.deps{font-size:10px}.deps td{padding:4px 5px}'
css+='\n@media print{.gantt td,.gantt .week{padding-top:2px;padding-bottom:2px}}'
p=['<section><div class="kicker">AIAE · CLIENT DEVELOPMENT UPDATE</div><h1>Delivery timeline</h1><div class="metrics"><div><small>Development started</small><b>16 November 2026</b></div><div><small>Status as of</small><b>11 December 2026 · Week 4</b></div><div><small>Development handover</small><b>1 January 2027</b></div></div>']
p.append('<div class="legend">'+''.join(f'<span><i style="background:#{v}"></i>{"Signed off / completed" if k=="Completed" else k}</span>' for k,v in COLORS.items() if k!='Signed off')+'<span>Shaded column: current week</span></div>')
p.append(timeline([r for r in rows if r['name'] in base_names],START,7))
p.append('<div class="summary"><div><b>Latest development progress</b><p>Data Design, Solution Design and Test Cases integrated. Settings, search, action monitoring and token visibility added. Lead Management Prototype and responses to Priscilla’s questions prepared.</p></div><div><b>Business UAT after handover</b><p>Japan and second-market UAT, feedback, bug fixes and retesting follow handover. All dates TBD.</p></div></div><p class="note">Bars show planned windows, not percentage completion. New completed items are recorded for 7–11 December. Past ETAs for unfinished work need confirmation; dates after handover remain TBD.</p>'+footer(1))
p.append('<section><div class="kicker">BUSINESS UAT · JAPAN + ONE OTHER MARKET</div><h1>Business UAT and market feedback</h1><p class="subtitle">Both markets test the AIAE system after the 1 January development handover. Second market — to confirm.</p><div class="uat-summary"><div><small>Japan UAT + feedback due</small><b>TBD</b></div><div><small>Second-market UAT + feedback due</small><b>TBD</b></div><div><small>Bug fixes / retesting</small><b>TBD</b></div></div>')
p.append(timeline(uat_rows,START,0))
p.append('<h2>Preparation and review</h2><ul><li>Reusable UAT checklist: 15 December. Proposed second-market selection and named reviewers: 18 December; usable market inputs: 31 December.</li><li>Japan UAT readiness and second-market preparation dates after handover: TBD.</li><li>Findings logged and triaged daily during UAT. Five working days reserved after final feedback for fixes, then two working days for retesting.</li><li>Business UAT closure: TBD, subject to retest evidence and agreed treatment of remaining defects.</li></ul><p class="note">'+PROPOSAL+' The 1 January development handover is unchanged.</p>'+footer(2))
for page,subset in enumerate([rows[:7],rows[7:14],rows[14:21],rows[21:]],3):
    p.append(f'<section><div class="kicker">PROGRESS AND REMAINING WORK</div><h1>Delivery progress{" — continued" if page>3 else ""}</h1><p class="subtitle">Status as of 11 December 2026 · Dates for activities after handover are TBD.</p><table class="progress"><tr><th style="width:19%">Workstream / status</th><th style="width:13%">PIC</th><th style="width:10%">ETA</th><th style="width:25%">Completed / implemented</th><th style="width:25%">Remaining work</th><th style="width:8%">Documents</th></tr>')
    for r in subset:
        link=f'<a href="{esc(r["link"])}">{esc(r["document"])}</a>' if r['link'] else esc(r['document'])
        p.append(f'<tr><td><b>{esc(r["name"])}</b><br><small>{r["status"]}</small></td><td>{esc(r["pic"])}</td><td>{esc(r["eta"])}</td><td>{esc(r["completed"])}</td><td>{esc(r["remaining"])}</td><td>{link}</td></tr>')
    p.append('</table><p class="note">Team PICs are shown where individual ownership needs confirmation. UI feedback, notifications, build testing and recovery validation continue. Past ETAs for unfinished work need confirmation.</p>'+footer(page))
p.append('<section><div class="kicker">DEPENDENCIES AND READINESS</div><h1>MetLife dependencies and delivery dates</h1><p class="subtitle">Calvin has the ARB session scheduled for 16 December 2026. Approval remains pending; dependent delivery dates need confirmation.</p><table class="deps"><tr><th style="width:18%">Activity</th><th style="width:13%">PIC</th><th style="width:16%">Window / required by</th><th style="width:10%">Status</th><th style="width:19%">Dependencies</th><th style="width:24%">Next step</th></tr>')
for name,a,b,status,pic,dependency,next_step in dependencies:
    dates=period(a,b) if isinstance(a,datetime) else a
    if isinstance(b,datetime) and b<AS_OF and status not in ('Completed','Signed off'): dates+=' (revised date to confirm)'
    p.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in [name,pic,dates,status,dependency,next_step])+'</tr>')
p.append('</table><p class="note">Pre-handover readiness dates remain proposed; dates for activities after handover are TBD. Dependency statuses need updated confirmation; pending access may affect delivery and UAT readiness. Addlly coordinates follow-up with MetLife and both markets.</p>'+footer(7))
html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE Delivery and Business UAT Update · 11 December 2026</title><style>'+css+'</style></head><body>'+ '\n'.join(p)+'</body></html>'
(OUT/(STEM+'.html')).write_text(html,encoding='utf-8')
(OUT/'status-data.json').write_text(json.dumps({'as_of':'2026-12-11','handover':'2027-01-01','second_market':SECOND,'uat_dates':'TBD','workstreams':rows,'windows':windows},default=lambda v:v.isoformat(),indent=2),encoding='utf-8')
assert len(rows)==28 and len(gantt_rows)==27 and len(uat_rows)==7
assert html.count('<section>')==7 and 'Bangladesh' not in html
assert all(r['pic'] for r in rows)
assert windows['AIAE handover'][1]==datetime(2027,1,1)
assert all(windows[r['name']]==(None,None) and r['eta']=='TBD' for r in uat_rows)
assert windows['Second-market test preparation']==(None,None)
assert html.count('<a href=')==sum(bool(r['link']) for r in rows)
print('Created 11 December weekly report; completed integrations mapped, new deliverables tracked, post-handover dates TBD.')
