"""Generate the modular architecture plate; retain the original reference."""
from pathlib import Path
from html import escape

OUT = Path(__file__).resolve().parents[1]
parts = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="900" viewBox="0 0 1500 900" role="img" aria-labelledby="title desc">
<title id="title">AIAE platform architecture</title>
<desc id="desc">A modular design for lead-management POC delivery. The React workspace communicates with FastAPI and durable run services. A worker and LangGraph coordinate context, requirements, design and planning, build, development checks and handover. Guardrails constrain actions; evaluators check outputs. Selected human checkpoints exchange files and findings with MetLife processes. Shared platform services are PostgreSQL, Azure Blob Storage, MetIQ and Git. Generated applications run in a separate restricted environment with approved SQLite and mock interfaces. MetLife owns formal QA/UAT, acceptance and subsequent operations. Infrastructure choices and controls require verification.</desc>
<defs>
<marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto-start-reverse"><path d="M0 0 L7 3.5 L0 7Z" fill="#087abd"/></marker>
<marker id="review-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto-start-reverse"><path d="M0 0 L7 3.5 L0 7Z" fill="#ab771f"/></marker>
</defs>
<rect width="1500" height="900" fill="white"/>
<style>text{font-family:Arial,sans-serif;fill:#103f59}.title{font-size:34px;font-weight:700}.heading{font-size:25px;font-weight:700}.body{font-size:21px}.small{font-size:20px;fill:#345a70}.label{font-size:20px;font-weight:700;letter-spacing:.5px;fill:#087abd}.step{font-size:21px;font-weight:700}.stage{font-size:20px;font-weight:700}</style>''']

ICONS = {
    'screen': '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4M2 7h20"/>',
    'api': '<rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M16 6.5h2M16 17.5h2"/>',
    'flow': '<rect x="8" y="2" width="8" height="6" rx="1"/><rect x="2" y="16" width="7" height="6" rx="1"/><rect x="15" y="16" width="7" height="6" rx="1"/><path d="M12 8v4M5.5 16v-4h13v4"/>',
    'file': '<path d="M14 2H5v20h14V7zM14 2v5h5M8 12h8M8 16h6"/>',
    'checklist': '<rect x="4" y="3" width="16" height="19" rx="2"/><path d="m7 9 1 1 2-2M12 9h5m-10 6 1 1 2-2M12 15h5"/>',
    'design': '<rect x="2" y="3" width="20" height="18" rx="2"/><path d="M2 8h20M9 8v13M12 12h7M12 16h5"/>',
    'code': '<path d="m8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18"/>',
    'test': '<path d="M9 2h6M10 2v8L4 19q-1 3 2 3h12q3 0 2-3l-6-9V2M7 16h10"/>',
    'package': '<path d="m12 2 10 5v10l-10 5-10-5V7zM2 7l10 5 10-5M12 12v10M7 4.5l10 5V14"/>',
    'shield': '<path d="m12 2 9 4v6c0 5-5 8-9 10-4-2-9-5-9-10V6zM8 12l3 3 5-6"/>',
    'review': '<circle cx="12" cy="7" r="4"/><path d="M4 22v-3a8 8 0 0 1 16 0v3M3 5a3 3 0 0 0 0 6M21 5a3 3 0 0 1 0 6"/>',
    'db': '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0"/>',
    'folder': '<path d="M2 6h8l2 3h10v12H2zM2 6V3h7l3 3h8v3"/>',
    'model': '<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3M9 9h6v6H9z"/>',
    'git': '<circle cx="6" cy="4" r="2"/><circle cx="6" cy="20" r="2"/><circle cx="18" cy="6" r="2"/><path d="M6 6v12M18 8v3c0 4-12 1-12 6"/>',
    'mock': '<rect x="2" y="5" width="7" height="14" rx="2"/><rect x="15" y="5" width="7" height="14" rx="2"/><path d="M9 12h6M5 9h1M18 15h1"/>',
    'cloud': '<path d="M6 19a5 5 0 0 1-1-10 7 7 0 0 1 13-1 5.5 5.5 0 0 1 0 11z"/>',
    'lock': '<rect x="4" y="10" width="16" height="12" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4M12 14v4"/>',
    'monitor': '<path d="M2 20h20M4 16V9m5 7V3m5 13v-5m5 5V6"/>',
}


def text(x, y, value, cls='body'):
    parts.append(f'<text x="{x}" y="{y}" class="{cls}">{escape(value)}</text>')


def rect(x, y, w, h, fill='#edf6fb', stroke='#bdd7e2'):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')


def icon(name, x, y, size=30, color='#087abd'):
    parts.append(f'<g aria-hidden="true" transform="translate({x} {y}) scale({size/24})" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')


def arrow(path, both=False, review=False):
    marker = 'review-arrow' if review else 'arrow'
    color = '#ab771f' if review else '#087abd'
    start = f' marker-start="url(#{marker})"' if both else ''
    parts.append(f'<path d="{path}" stroke="{color}" stroke-width="2.5" fill="none"{start} marker-end="url(#{marker})"/>')


def module(x, y, w, name, title, subtitle):
    rect(x, y, w, 90, '#ffffff')
    icon(name, x+16, y+16)
    text(x+58, y+39, title, 'heading')
    text(x+16, y+72, subtitle, 'small')


text(24, 44, 'AIAE platform architecture', 'title')
text(24, 78, 'Lead-management POC delivery', 'body')
text(1105, 78, 'Design target · verify before use', 'small')

# Platform modules and stage sequence are inside one explicit boundary.
rect(24, 105, 1050, 603, '#f6fafc')
text(44, 134, 'AIAE PLATFORM', 'label')
module(44, 152, 260, 'screen', 'Workspace', 'React · request / review')
module(344, 152, 290, 'api', 'API + run services', 'FastAPI · commands / events')
module(674, 152, 380, 'flow', 'Agent engine', 'Worker + LangGraph')
arrow('M308 197 H340', both=True)
arrow('M638 197 H670', both=True)
rect(34, 258, 1030, 144, '#edf6fb')
text(44, 282, 'ENGINEERING STAGES', 'label')
arrow('M864 242 V254')
for i, (name, title) in enumerate([
    ('file', 'Context'), ('checklist', 'Requirements'), ('design', 'Design / plan'),
    ('code', 'Build'), ('test', 'Dev checks'), ('package', 'Handover'),
]):
    x=44+i*171
    rect(x, 292, 155, 98, '#ffffff')
    icon(name, x+13, 306, 30)
    text(x+121, 330, f'{i+1:02}', 'small')
    text(x+12, 373, title, 'stage')
    if i<5: arrow(f'M{x+157} 342 H{x+168}')

# Controls are cross-cutting functions, not extra deployed services.
for x, glyph, title, detail, fill, stroke in [
    (44, 'shield', 'Guardrails', 'Scope · tools · execution limits', '#fff7e7', '#d5b275'),
    (559, 'checklist', 'Evaluators', 'Rules · execution · model checks', '#edf7f4', '#96c9c0'),
]:
    rect(x, 415, 495, 75, fill, stroke)
    icon(glyph, x+16, 435, 33, '#ab771f' if x==44 else '#168a87')
    text(x+65, 444, title, 'heading')
    text(x+65, 473, detail, 'small')
rect(44, 515, 1010, 65, '#fff7e7', '#d5b275')
icon('review', 60, 532, 31, '#ab771f')
text(105, 544, 'Configured reviews', 'heading')
text(105, 568, 'Selected checkpoints · assigned reviewers', 'small')
text(720, 554, 'Files + results ↔ findings', 'body')

# Shared services are listed once; detailed contracts live on their own page.
text(44, 605, 'SHARED SERVICES', 'label')
for i,(name,title,detail) in enumerate([
    ('db','PostgreSQL','State + command queue'),
    ('folder','Azure Blob','Sources · outputs'),
    ('model','MetIQ','Approved model route'),
    ('git','Git','Code · branches'),
]):
    x=44+i*257
    rect(x, 619, 239, 74, '#ffffff')
    icon(name, x+12, 630, 25, '#168a87')
    text(x+45, 652, title, 'step')
    text(x+12, 678, detail, 'small')

# Generated code has its own runtime and data. Its response returns to the worker.
rect(1118, 105, 358, 350, '#edf7f4', '#96c9c0')
icon('code', 1136, 126, 31, '#168a87')
text(1180, 151, 'GENERATED POC', 'label')
text(1138, 185, 'Restricted build / test runtime', 'small')
for y,glyph,title,detail in [
    (205,'screen','App + API','Selected screens + rules'),
    (279,'db','POC data','Own SQLite, if approved'),
    (353,'mock','Mock interfaces','Test fixtures + events'),
]:
    rect(1136, y, 322, 65, '#ffffff', '#b6d8d1')
    icon(glyph, 1150, y+17, 28, '#168a87')
    text(1190, y+28, title, 'step')
    text(1190, y+53, detail, 'small')
text(1138, 441, 'No platform DB or credentials', 'small')
arrow('M1058 197 H1114', both=True)

rect(1118, 480, 358, 228, '#fff7e7', '#d5b275')
icon('review', 1136, 500, 31, '#ab771f')
text(1180, 524, 'METLIFE', 'label')
for y,label in [(567,'Required process checks'),(612,'Formal QA/UAT + acceptance'),(657,'Later delivery + operations')]:
    parts.append(f'<circle cx="1145" cy="{y-7}" r="4" fill="#ab771f"/>')
    text(1161, y, label, 'body')
arrow('M1058 548 H1114', both=True, review=True)

# Hosting is separated from the logical application modules.
rect(24, 740, 1452, 111, '#edf6fb', '#bdd7e2')
text(44, 770, 'PROPOSED INFRASTRUCTURE · METLIFE-MANAGED', 'label')
for i,(glyph,title,detail) in enumerate([
    ('cloud','AKS','Platform + isolated jobs'),
    ('lock','Key Vault + network','Secrets + allowed routes'),
    ('package','ACR + pipelines','Images + controlled builds'),
    ('monitor','Azure Monitor','Logs + alerts'),
    ('flow','LangSmith','Traces · approval pending'),
]):
    x=44+i*286
    icon(glyph, x, 792, 30)
    text(x+42, 814, title, 'step')
    text(x, 840, detail, 'small')
text(24, 886, 'Arrows show stage flow or request/result exchange. Controls and service connections require implementation and verification.', 'small')
parts.append('</svg>')
(OUT / 'assets/AIAE_Current_Detailed_Architecture.svg').write_text('\n'.join(parts))
print('Updated modular architecture SVG; original reference retained.')
