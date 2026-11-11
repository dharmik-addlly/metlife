"""Build focused audience documents and retain the complete original in references."""
from pathlib import Path
from copy import deepcopy
from html import escape
import ast, base64, hashlib, json, re, shutil, sys
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from content import DOCS, PAGES, FEATURES, BUSINESS, add, p, table, note, flow
from brief import PAGES as BRIEF_PAGES
PAGES.update(BRIEF_PAGES)
from product import GROUPS as PRODUCT_GROUPS, FEATURE_STAGE, FEATURE_PAGE, TOC_ENTRIES as PRODUCT_TOC
from extensions import PAGES as EXTENSION_PAGES
for key,page in EXTENSION_PAGES.items():PAGES[key].insert(1,page)
PRODUCT_FEATURES=[(FEATURE_PAGE[row[0]],*row) for key,heading,rows in PRODUCT_GROUPS for row in rows]

OUT=Path(__file__).resolve().parents[1]
ROOT=OUT.parents[3]
BASE=ROOT/'docs/aiae/blueprint/V0.1'
SOURCE=BASE/'AIAE_Regional_Platform_Blueprint_V0.1.html'
source=BeautifulSoup(SOURCE.read_text(),'html.parser')
originals=source.select('main#document > section.page')
assert len(originals)==151

# Keep relevant architecture and technical detail in their main documents.
# Full business/product detail and source front matter remain in the original reference.
groups={
 'PRD': [8,9,10,14,*range(15,25),31,32,33,50,51],
 'BRD': [6,7,11,12,13,65,66,67,68,69,70,72,77,78,79,80,81,82,83,126,127,129,133,139,140,141,142],
 'SAD': [*range(25,31),*range(35,40),42,46,52,56,57,58,62,63,71,73,74,75,76,128,134,135,136,137,138,147,148],
}
assigned=sum(groups.values(),[])
assert len(assigned)==len(set(assigned))
groups['TDD']=[n for n in range(6,149) if n not in assigned]
assert sorted(sum(groups.values(),[]))==list(range(6,149))
groups['PRD']=[]
groups['BRD']=[]

def hsh(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def norm(s):return re.sub(r'\s+',' ',s).strip()
def balanced(items,limit):
 count=(len(items)+limit-1)//limit
 size,extra=divmod(len(items),count);offset=0
 for i in range(count):
  take=size+(i<extra);yield items[offset:offset+take];offset+=take
def title(pg):
 el=pg.select_one('.content h1,.content h2')
 return norm(el.get_text(' ',strip=True)) if el else 'Cover'

# Preserve the byte-exact input bundle, including its different HTML/PDF editions.
archive=OUT/'references/original_blueprint'
if not archive.exists():
 shutil.copytree(BASE,archive,ignore=shutil.ignore_patterns('*.zip'))
for name in ['Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx','Market_Validation_Approach_v0.6_5th Nov_AG.docx','Market_Validation_Request_v0.6_5th Nov_AG.docx']:
 shutil.copy2(ROOT/name,OUT/'references'/name)
shutil.copytree(BASE/'assets',OUT/'assets',dirs_exist_ok=True)

comparison=OUT/'references/AIAE_Capability_Comparison_6_Nov_2026.txt'

# Enumerate actual schema and routes, without importing or starting the application.
db=ROOT/'aiae_development/backend/model/database/v1'
schema=[]
for file in sorted(db.glob('*.py')):
 for cl in ast.parse(file.read_text()).body:
  if not isinstance(cl,ast.ClassDef):continue
  name=None;cols=[]
  for node in cl.body:
   if isinstance(node,ast.Assign):
    ids=[n.id for n in node.targets if isinstance(n,ast.Name)]
    if '__tablename__' in ids:name=ast.literal_eval(node.value)
    elif isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='Column':cols+=ids
  if name:schema.append((name,file.name,cols))
assert len(schema)==37
for i,chunk in enumerate(balanced(schema,6),1):
 add('TDD',f'TDD-DB{i}',f'10.{i} Application table inventory',p('Static model inventory, 11 November 2026. Field lists describe the application models; constraints and migrations remain the schema authority. Some tables support planned workflow only.')+table(['Table and model','Declared fields'],[[f'<code>{a}</code><br/>{b}',', '.join(c)] for a,b,c in chunk]))

api=ROOT/'aiae_development/backend/core/v1/api'
bp=ast.parse((ROOT/'aiae_development/backend/core/fastapi_blueprint.py').read_text())
router_modules={}
for n in bp.body:
 if isinstance(n,ast.ImportFrom):
  for alias in n.names:
   if alias.name=='router':router_modules[alias.asname]=n.module
prefixes={}
for n in ast.walk(bp):
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='include_router':
  for kw in n.keywords:
   if kw.arg=='prefix':prefixes[router_modules[n.args[0].id]]=ast.literal_eval(kw.value)
routes=[]
for module,prefix in prefixes.items():
 file=ROOT/'aiae_development/backend'/Path(module.replace('.','/')).with_suffix('.py')
 for fun in ast.parse(file.read_text()).body:
  if not isinstance(fun,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
  for dec in fun.decorator_list:
   if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr in ['get','post','patch','put','delete']:
    path='/api/v1'+prefix+ast.literal_eval(dec.args[0]); desc=(ast.get_docstring(fun) or fun.name).split('\n')[0]
    routes.append((dec.func.attr.upper(),path,desc,file.name))
for i,chunk in enumerate(balanced(routes,10),1):
 add('TDD',f'TDD-API{i}',f'11.{i} Current API inventory',p('Paths below come from registered router prefixes and decorators in the current source. Model classes alone do not create endpoints. The separate /health-check route is process liveness only.')+table(['Method and path','Purpose'],[[f'<b>{a}</b><br/><code>{b}</code>',c] for a,b,c,d in chunk]))

# Retain every Asia BRD capability, with the original assumed priority.
from docx import Document
brd=Document(ROOT/'Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx')
capability_rows=[]
for t in brd.tables:
 if len(t.columns)==6 and 'Required capability' in t.cell(0,1).text:
  capability_rows=[[c.text for c in r.cells] for r in t.rows[1:]]
assert len(capability_rows)==16
styles='\n'.join(str(x) for x in source.select('style'))
# Embedded style/font/image resources preserve the source's approved visual language.
styles+= '<style>'+ (Path(__file__).parent/'suite.css').read_text()+'</style>'

owner={originals[n-1]['id']:k for k,nums in groups.items() for n in nums}

def make_page(id,heading,body,k,kind=''):
 return BeautifulSoup(f'<section class="page regional-edition suite-page {kind}" id="{id}"><header class="ph"><i class="logo a"></i><span>{DOCS[k][1]} · Review draft</span><i class="logo m"></i></header><div class="content suite-copy"><p class="suite-kicker">AIAE · {k} · 11 November 2026</p><h1>{heading}</h1>{body}</div><footer class="pf"><span>{k} · Suite V0.1</span><a href="#suite-contents">Contents</a><span class="page-number"></span></footer></section>','html.parser').section

def cover(k):
 name=DOCS[k][1]
 purpose={
  'PRD':'AIAE platform capabilities and MetLife’s lead-management requirements for POC development.',
  'BRD':'Business requirements, the existing process and AIAE’s role in POC delivery.',
  'SAD':'The architecture connecting business requirements, AIAE and the generated POCs.',
  'TDD':'Implementation contracts, controls and verification for the platform and its POCs.',
 }[k]
 page=make_page(f'{k}-cover','','',k,'suite-cover')
 page.select_one('.ph span').clear()
 content=page.select_one('.content')
 content.clear()
 content['class']=['content','publication-cover']
 content.append(BeautifulSoup(f'''
  <div class="publication-hero">
   <p class="publication-kicker">AI-first Adaptive Engineering</p>
   <h1>AIAE <span>Lead Management</span></h1>
  </div>
  <div class="publication-type"><h2>{name}</h2></div>
  <p class="publication-purpose">{purpose}</p>
  <div class="publication-path">
   <p>From requirements to a POC or draft approach</p>
   <ol>
    <li><span>01</span><b>Business<br/>requirements</b><small>Process, rules and permitted data</small></li>
    <li><span>02</span><b>AIAE<br/>platform</b><small>Understand, design, build and test</small></li>
    <li><span>03</span><b>POC or<br/>draft approach</b><small>MetLife reviews and takes over</small></li>
   </ol>
  </div>
  <div class="publication-meta">
   <div><span>Version</span><b>0.1</b></div>
   <div><span>Date</span><b>11 November<br/>2026</b></div>
   <div><span>Prepared by</span><b>Addlly AI</b></div>
   <div><span>Prepared for</span><b>MetLife Asia</b></div>
  </div>''','html.parser'))
 page.select_one('.pf > span').string='Draft for review · V0.1'
 return page

documents={}; cloned=[]
for k in DOCS:
 pages=[cover(k),make_page('suite-contents','Contents','',k)]
 for id,t,b in PAGES[k]:
  if k in ['SAD','TDD']:
   if id==f'{k}-02':continue
   t=re.sub(r'^\d+(?:\.\d+)*\s+', '', t)
   if id==f'{k}-01':
    t='Architecture overview' if k=='SAD' else 'Implementation overview'
    body=BeautifulSoup(b,'html.parser')
    # Remove instructions about how to read the former expanded edition.
    for para in body.find_all('p',recursive=False):
     if para.get_text().startswith('The following audience-specific'):para.decompose()
    box=body.select_one('.suite-note')
    if box:box.replace_with(BeautifulSoup(note('POC delivery boundaries','AIAE creates POCs only within MetLife’s lead-management functional boundaries, using MetLife-approved technology. Available approved tools support POC build and testing; missing tools lead to a draft approach with gaps, dependencies and next steps. MetLife owns further development, production readiness, live integrations, deployment, maintenance and operations after handover. The PRD defines the required features; retained V0.1 detail records the earlier design baseline.'),'html.parser'))
    b=str(body)
  pages.append(make_page(id,t,b,k,'brief-page brd-page' if k=='BRD' else 'brief-page' if k=='PRD' else ''))
 for n in groups[k]:
  orig=originals[n-1]; copy=deepcopy(orig)
  before=norm(orig.select_one('.content').get_text(' ',strip=True))
  copy['data-source-page']=str(n); copy['class']=copy.get('class',[])+['retained-page']
  for script in copy.select('script,style'):
   if script.find_parent('svg') is None:script.decompose()
  ph=copy.select_one('.ph span')
  if ph:ph.string=DOCS[k][1]+' · V0.1 design baseline'
  for footer in copy.select('.pf'):footer.decompose()
  copy.append(BeautifulSoup(f'<footer class="pf"><span>{k} · Suite V0.1</span><a href="#suite-contents">Contents</a><span class="page-number"></span></footer>','html.parser').footer)
  pages.append(copy)
  cloned.append({'source_page':n,'source_id':orig['id'],'title':title(orig),'document':k,'source_text_sha256':hashlib.sha256(before.encode()).hexdigest(),'retained_text_sha256':hashlib.sha256(norm(copy.select_one('.content').get_text(' ',strip=True)).encode()).hexdigest()})
 documents[k]=pages

# One contents page in each document; long technical sections are grouped.
toc_groups={
 'SAD':[
  ('baseline-9','Regional architecture, deployment and isolation'),
  ('agent-handoffs-detail','Application lifecycle and execution environments'),
  ('baseline-17','Platform data, integrations and enterprise access'),
  ('role-permission-matrix-detail','Roles, ownership and technical readiness'),
  ('gap-data','Privacy, audit, retention and enterprise readiness'),
 ],
 'TDD':[
  ('TDD-DB1','Application table inventory'),('TDD-API1','Current API inventory'),
  ('baseline-13','Task execution, recovery and operating controls'),
  ('azure-boards','Delivery tools, runtime guardrails and evaluation'),
  ('baseline-29','Agent specifications'),('baseline-58','Guardrail requirements'),
  ('baseline-60','Change and recovery scenarios'),('baseline-63','Validation cases'),
  ('readiness-agentops','Toolchain, agent approvals and task budgets'),
 ],
}
toc_entries={}
for k,pages in documents.items():
 entries=[(pg['id'],title(pg)) for pg in pages if pg['id'].startswith(k+'-') and pg['id']!=k+'-cover' and '-DB' not in pg['id'] and '-API' not in pg['id']]
 toc_entries[k]=PRODUCT_TOC if k=='PRD' else entries+toc_groups.get(k,[])

# Final pagination and link rewriting happen after all pages have been allocated.
locations={}
for k,pages in documents.items():
 for idx,page in enumerate(pages,1):
  page['data-page']=str(idx)
  for tag in [page,*page.select('[id]')]:locations.setdefault(tag.get('id'),(k,idx,page.get('id')))
  num=page.select_one('.page-number')
  if num:num.string=f'Page {idx} of {len(pages)}'

archive_html='references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.html'
source_locations={tag.get('id'):(n,orig['id']) for n,orig in enumerate(originals,1) for tag in [orig,*orig.select('[id]')]}
coverage=[]
for n,orig in enumerate(originals,1):
 k=owner.get(orig['id'],'REF')
 num=locations[orig['id']][1] if k!='REF' else n
 href=(DOCS[k][0]+'.html' if k!='REF' else archive_html)+'#'+orig['id']
 coverage.append({'source_page':n,'source_id':orig['id'],'title':title(orig),'document':k,'page':num,'html':href,'treatment':'Main document; original body retained' if k!='REF' else 'Complete original retained in references'})
cover_by_id={x['source_id']:x for x in coverage}

for k,pages in documents.items():
 local={x.get('id') for page in pages for x in [page,*page.select('[id]')]}
 toc=next(x for x in pages if x['id']=='suite-contents')
 markup='<nav class="suite-toc">'
 for target,label in toc_entries[k]:
  num=locations[target][1]
  markup+=f'<a href="#{target}"><span>{escape(label)}</span><b>{num}</b></a>'
 markup+='</nav>'
 toc.select_one('.content').append(BeautifulSoup(markup,'html.parser'))
 for page in pages:
  for a in page.select('a[href]'):
   href=a['href']
   if href.startswith('#'):
    target=href[1:]
    if target not in local and target in locations:
     dest,_,_=locations[target]; a['href']=DOCS[dest][0]+'.html#'+target
    elif target not in local and target in source_locations:a['href']=archive_html+'#'+target
    elif target not in local:raise ValueError('Unknown anchor: '+target)
   elif not re.match(r'^(?:https?:|mailto:|data:|javascript:)',href):
    if href.startswith(('references/','assets/')) and (OUT/href.split('#')[0]).exists():continue
    if href.startswith('AIAE_Coverage') or (OUT/href.split('#')[0]).exists():continue
    a['href']='references/original_blueprint/'+href
  # Original dynamic page references now point to current suite destinations.
  for tag in page.select('[data-page-ref]'):
   target=tag['data-page-ref']
   if target in locations:
    dest,num,_=locations[target];tag.string=f'{dest} p.{num}'
   elif target in source_locations:tag.string=f'Reference p.{source_locations[target][0]}'
 html='<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AIAE Lead Management · '+DOCS[k][1]+' · Suite V0.1</title>'+styles+'</head><body><main id="document">'+''.join(str(pg) for pg in pages)+'</main></body></html>'
 (OUT/(DOCS[k][0]+'.html')).write_text(html)

# Cross-document traceability is machine-readable and reviewable in a workbook.
wb=Workbook(); ws=wb.active;ws.title='Blueprint Coverage'
ws.append(['Original HTML page','Original anchor','Original heading','Document','New page','Disposition','Link'])
for r in coverage:
 ws.append([r['source_page'],r['source_id'],r['title'],r['document'],r['page'],r['treatment'],r['html']]);ws.cell(ws.max_row,7).hyperlink=r['html']
ws=wb.create_sheet('Product Features');ws.append(['Feature ID','Product section','Feature','Label','Required behavior','Source reference','MetLife stage / platform'])
for i,(section,name,label,behavior,reference) in enumerate(PRODUCT_FEATURES,1):ws.append([f'F-{i:02}',section,name,label,behavior,reference,FEATURE_STAGE[name]])
ws=wb.create_sheet('Comparison Coverage');ws.append(['Comparison ref','Product features','Labels','Source extent'])
comparison_refs=[f'{n}{letter}' for n,letters in [(1,'ab'),(2,'abcdefg'),(3,'ab'),(4,'abcd'),(5,'ab'),(6,'abcd'),(7,'abc'),(8,'abcd'),(9,'abc'),(10,'ab'),(11,'a')] for letter in letters]
def mentioned_refs(reference):
 result=[]
 if 'comparison' not in reference.lower():return result
 for n,letter,end_n,end_letter in re.findall(r'(\d+)([a-z])(?:[–-](\d+)?([a-z]))?',reference):
  if end_letter and (not end_n or end_n==n):result.extend(n+chr(c) for c in range(ord(letter),ord(end_letter)+1))
  else:result.append(n+letter)
 return result
for ref in comparison_refs:
 matches=[(f'F-{i:02} '+name,label) for i,(_,name,label,_,reference) in enumerate(PRODUCT_FEATURES,1) if ref in mentioned_refs(reference)]
 assert matches,ref
 ws.append([ref,'; '.join(name for name,label in matches),', '.join(sorted({label for name,label in matches})),'Partial row in supplied text; completed from BRD' if ref=='11a' else 'Supplied comparison'])
ws=wb.create_sheet('Business Requirements');ws.append(['ID','Business requirement','Required outcome','Product sections'])
business_table=BeautifulSoup(next(body for id,heading,body in BRIEF_PAGES['BRD'] if id=='BRD-04'),'html.parser').select_one('table')
business_rows=[[cell.get_text(' ',strip=True) for cell in row.select('td')] for row in business_table.select('tbody tr')]
product_mapping=['PRD-01','PRD-03–04, PRD-06','PRD-02–03, PRD-05','PRD-04–05','PRD-01, PRD-02–06','PRD-01','PRD-01, PRD-03–06','PRD-01','PRD-01']
assert len(business_rows)==len(product_mapping)
for i,(row,mapping) in enumerate(zip(business_rows,product_mapping),1):ws.append([f'BR-{i:02}',*row,mapping])
ws=wb.create_sheet('Asia BRD Coverage');ws.append(['Source section','Subject','Suite destination','Interpretation'])
subjects=['Purpose and objective','Scope boundaries','Design principles','Lead entry and identification','Eleven-stage workflow','New and existing journeys','Capability inventory','Suggested AI role','Human gates and guardrails','Data and integrations','Measures and KPIs','Validation questions','Dependencies and risks','Roles and responsibilities','Phasing and next steps']
destinations=['BRD-01, BRD-04','BRD-05; PRD-02–06','BRD-04, SAD-06','BRD-02, PRD-03','BRD-02; PRD-02–06','BRD-02, PRD-06','PRD-02–06; Regional Capabilities worksheet','BRD-03; PRD-04–06','BRD-03–05; PRD-01, PRD-03–04','SAD-NEW, SAD-04, SAD-07, TDD-NEW','BRD-05, PRD-06','BRD-05; original validation request','BRD-05; original blueprint decisions and risks','BRD-03, BRD-05; original BRD roles','BRD-05; original blueprint milestones']
for i,(a,b) in enumerate(zip(subjects,destinations),1):ws.append([i,a,b,'Draft assumptions / proposed requirements; market confirmation remains open'])
ws=wb.create_sheet('Regional Capabilities');ws.append(['Stage','Required capability','Purpose','Inputs','Output','Assumed priority'])
for r in capability_rows:ws.append(r)
ws=wb.create_sheet('API Inventory');ws.append(['Method','Path','Purpose','Source module'])
for r in routes:ws.append(r)
ws=wb.create_sheet('Schema Inventory');ws.append(['Table','Source model','Fields'])
for a,b,c in schema:ws.append([a,b,', '.join(c)])
for ws in wb:
 ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
 for c in ws[1]:c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='103F59')
 for row in ws.iter_rows(min_row=2):
  for c in row:c.alignment=Alignment(vertical='top',wrap_text=True)
 for col in ws.columns:
  width=min(65,max(16,max(len(str(c.value or '')) for c in col[:40])*.65))
  ws.column_dimensions[col[0].column_letter].width=width
 wb.active=0
wb.save(OUT/'AIAE_Coverage_and_Traceability.xlsx')

manifest={'date':'2026-11-11','suite_version':'0.1','product_title':'AIAE Lead Management','structure':'One cover, one contents page, main content','editorial_revision':'Concise business requirements and delivery flow; lead-management-only POCs using MetLife-approved tools, with draft approaches for tool gaps; feature details in PRD; full source preserved in references','stage_feature_definitions':{'Planned':'Features already planned for validation through the Japan POC.','New':'Additional features introduced in Agnisha’s BRD.'},'delivery_boundary':'AIAE creates POCs only within MetLife lead-management functional boundaries using MetLife-approved technology. Available approved tools enable build and test; missing tools lead to draft approaches with gaps, dependencies and next steps. MetLife owns further development, production readiness, live integrations, deployment, maintenance and operations after handover.','source_html_pages':151,'source_pdf_pages':150,'documents':{k:{'file':v[0],'title':v[1],'pages':len(documents[k]),'retained_detail_pages':len(groups[k])} for k,v in DOCS.items()},'coverage':coverage,'content_preservation':cloned,'schema_count':len(schema),'route_count':len(routes),'metlife_stage_count':11,'feature_count':len(PRODUCT_FEATURES),'feature_labels':{label:sum(row[2]==label for row in PRODUCT_FEATURES) for label in ['Planned','New']},'comparison_rows':len(comparison_refs),'business_requirement_count':len(business_rows),'regional_capability_count':16,'source_files':[]}
paths=[SOURCE,BASE/'AIAE_Regional_Platform_Blueprint_V0.1.pdf',ROOT/'Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx',ROOT/'Market_Validation_Approach_v0.6_5th Nov_AG.docx',ROOT/'Market_Validation_Request_v0.6_5th Nov_AG.docx']
paths += list((ROOT/'aiae_development/backend/model/database/v1').glob('*.py'))
paths += [ROOT/'aiae_development/backend/README.md',ROOT/'aiae_development/backend/core/v1/services/auth/auth_service.py',ROOT/'aiae_development/backend/pyproject.toml',ROOT/'aiae_development/frontend/package.json',ROOT/'aiae_development/backend/docs/local-code-change-pilot.md',ROOT/'aiae_development/backend/model/api/v1/agent_run.py',ROOT/'aiae_development/backend/core/fastapi_blueprint.py']
for path in paths:manifest['source_files'].append({'path':str(path.relative_to(ROOT)),'sha256':hsh(path)})
manifest['source_files'].append({'path':'references/'+comparison.name,'sha256':hsh(comparison),'note':'Supplied text ends partway through row 11a; underlying mapping workbook not supplied.'})
assert all(r['source_text_sha256']==r['retained_text_sha256'] for r in cloned)
(OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2))

index='<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>AIAE Lead Management · Document Suite</title><style>body{font:16px/1.6 Arial,sans-serif;color:#103f59;max-width:1160px;margin:50px auto;padding:0 24px;background:#f4f8fb}h1{font-size:34px}a{color:#087abd}.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}.card{padding:24px;background:white;border-top:5px solid #087abd;border-radius:6px}.card:nth-child(even){border-color:#168a87}table{width:100%;border-collapse:collapse;background:white}td,th{text-align:left;border-bottom:1px solid #cbdde7;padding:9px}th{background:#103f59;color:white}input{padding:12px;width:96%;margin:18px 0}.small{font-size:14px;color:#486779}</style><h1>AIAE Lead Management</h1><p>11 November 2026 · Suite V0.1 · Draft for stakeholder review</p><p>Each document contains one cover, one contents page and its main content. The BRD explains business requirements, the current process, delivery and handover. AIAE creates POCs only within MetLife’s lead-management functional boundaries using approved technology. Available tools enable build and test; missing tools lead to a draft approach. MetLife owns delivery and operations after handover. The PRD maps features to MetLife’s eleven business stages: Planned identifies earlier Japan POC validation plans, and New identifies additions from Agnisha’s BRD. Architecture and technical documents include the expanded-scope design needs and the earlier design baseline. The full original blueprint remains in the reference folder.</p><div class="grid">'
for k,(file,t,sub,aud) in DOCS.items():index+=f'<article class="card"><h2>{t}</h2><p>{sub}</p><p>{len(documents[k])} pages · <a href="{file}.pdf">PDF</a> · <a href="{file}.html">HTML</a></p></article>'
index+='</div><p><a href="AIAE_Coverage_and_Traceability.xlsx">Coverage and traceability workbook</a> · <a href="references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.html">Complete original HTML</a> · <a href="references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.pdf">Complete original PDF</a></p><h2 id="coverage">Every original blueprint page</h2><p class="small">All 151 original HTML sections remain in the complete reference copy. The table links to architecture or technical content where retained in the main documents, and otherwise to that reference. REF means the original reference. The 150-page published PDF is also preserved unchanged.</p><input placeholder="Find a section, agent, control or original page" oninput="for(const r of document.querySelectorAll(\'tbody tr\')) r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())"><table><thead><tr><th>Source page</th><th>Original section</th><th>Destination</th></tr></thead><tbody>'
for r in coverage:index+=f'<tr><td>{r["source_page"]}</td><td>{escape(r["title"])}</td><td><a href="{r["html"]}">{r["document"]} p.{r["page"]}</a></td></tr>'
index+='</tbody></table><p>Source copies, the complete evaluator guide, gap trackers and validation references are in <a href="references/original_blueprint/">the reference folder</a>. Publication checks are recorded in validation_report.json.</p></html>'
(OUT/'index.html').write_text(index)
print(json.dumps({k:len(v) for k,v in documents.items()}));print('Preserved',len(cloned),'substantive body hashes; complete source coverage',len(coverage))
