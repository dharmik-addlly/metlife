"""Build focused audience documents and retain the complete original in references."""
from pathlib import Path
from copy import deepcopy
from html import escape
import ast, base64, hashlib, json, mimetypes, re, shutil, sys
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from content import DOCS, PAGES, FEATURES, BUSINESS, add, p, table, note, flow
from brief import PAGES as BRIEF_PAGES, BUSINESS_REQUIREMENTS, TOC as BUSINESS_TOC, VERSION as BUSINESS_VERSION, COVER_PURPOSE as BUSINESS_COVER_PURPOSE
PAGES.update(BRIEF_PAGES)
from product import GROUPS as PRODUCT_GROUPS, FEATURE_STAGE, FEATURE_PAGE, TOC_ENTRIES as PRODUCT_TOC, TOC as PRODUCT_CONTENTS, VERSION as PRODUCT_VERSION, DELIVERY_STATUSES, FEATURE_DELIVERY_STATUSES, POC_SUCCESS_CRITERIA, scope_treatment, scope_status
from scope import REMOVALS
from platform_requirements import METADATA as PLATFORM_REQUIREMENTS_METADATA
from blueprint_completion import METADATA as BLUEPRINT_COMPLETION_METADATA
from extensions import PAGES as EXTENSION_PAGES
for key,page in EXTENSION_PAGES.items():PAGES[key].insert(1,page)
from architecture import PAGES as ARCHITECTURE_PAGES, TOC as ARCHITECTURE_TOC, VERSION as ARCHITECTURE_VERSION
PAGES['SAD']=ARCHITECTURE_PAGES
from libraries import PAGES as LIBRARY_PAGES, ROWS as LIBRARY_ROWS, COUNTS as LIBRARY_COUNTS, REFERENCE as LIBRARY_REFERENCE
from libraries import FRONTEND_PAGES, FRONTEND_ROWS, FRONTEND_COUNTS, FRONTEND_REFERENCE
from libraries import CLI_PAGES, CLI_ROWS, CLI_REFERENCE
from technical import PAGES as TECHNICAL_PAGES, TOC as TECHNICAL_TOC, VERSION as TECHNICAL_VERSION
PAGES['TDD']=TECHNICAL_PAGES
PRODUCT_FEATURES=[(FEATURE_PAGE[row[0]],*row) for key,heading,rows in PRODUCT_GROUPS for row in rows]

OUT=Path(__file__).resolve().parents[1]
ROOT=OUT.parents[3]
from schema_reference import write_schema_reference
core_schema_snapshot = write_schema_reference(ROOT, OUT)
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
# Earlier architecture sections remain in the complete reference archive.
groups['SAD']=[]
# The original technical baseline is historical; preserve it in the archive.
groups['TDD']=[]

def hsh(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def norm(s):return re.sub(r'\s+',' ',s).strip()
def embed_image_elements(html):
 """Make rendered images portable while keeping download links to source assets."""
 soup=BeautifulSoup(html,'html.parser');embedded=[]
 for tag in soup.find_all(['img','source','image']):
  attributes=['src'] if tag.name in {'img','source'} else ['href','xlink:href']
  for attribute in attributes:
   reference=tag.get(attribute,'')
   if not reference or reference.startswith(('data:','http:','https:','#')):continue
   target=(OUT/reference.split('#',1)[0]).resolve()
   try:target.relative_to(OUT.resolve())
   except ValueError:continue
   if not target.is_file():continue
   media_type=mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
   tag[attribute]=f'data:{media_type};base64,'+base64.b64encode(target.read_bytes()).decode('ascii')
   embedded.append(reference)
 return str(soup),embedded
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
# A searchable register keeps endpoint detail out of the printed reading flow.
route_data=[dict(zip(['method','path','purpose','source_module'],row)) for row in routes]
(OUT/'references/AIAE_API_Inventory.json').write_text(json.dumps({'basis':'Registered source routes; not runtime verification','routes':route_data},indent=2))
route_rows=''.join('<tr>'+''.join('<td>'+escape(str(cell))+'</td>' for cell in row)+'</tr>' for row in routes)
api_html='''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE · Registered API inventory</title><style>body{font:16px/1.5 Arial,sans-serif;color:#103f59;max-width:1180px;margin:32px auto;padding:0 20px}h1{font-size:30px}table{width:100%;border-collapse:collapse}th,td{text-align:left;border-bottom:1px solid #cbdde7;padding:12px;vertical-align:top;overflow-wrap:anywhere}th{background:#103f59;color:white}tr:nth-child(even){background:#f3f8fa}label{display:block;margin:20px 0}input{padding:10px;max-width:90%;width:440px}a{color:#087abd}.scroll{overflow-x:auto}table{min-width:700px}</style></head><body><p><a href="../04_AIAE_Technical_Details.html#TDD-API">Technical Details</a></p><h1>Registered API inventory</h1><p>31 routes derived from router prefixes and decorators in the current source. This includes existing records that do not establish completed features. The separate /health-check endpoint is process liveness only.</p><label>Filter routes <input type="search" oninput="for(const row of document.querySelectorAll('tbody tr'))row.hidden=!row.textContent.toLowerCase().includes(this.value.toLowerCase())"></label><div class="scroll"><table><thead><tr><th>Method</th><th>Path</th><th>Purpose</th><th>Source module</th></tr></thead><tbody>'''+route_rows+'''</tbody></table></div><p>Source: backend/core/fastapi_blueprint.py and registered API modules. Static snapshot; target-environment operation remains unverified.</p></body></html>'''
(OUT/'references/AIAE_API_Inventory.html').write_text(api_html.replace('31 routes',str(len(routes))+' routes'))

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
 kicker='' if k in ['BRD','PRD','SAD','TDD'] else f'<p class="suite-kicker">AIAE · {k} · 11 November 2026</p>'
 version=f'V{BUSINESS_VERSION}' if k=='BRD' else f'V{PRODUCT_VERSION}' if k=='PRD' else f'V{ARCHITECTURE_VERSION}' if k=='SAD' else f'V{TECHNICAL_VERSION}' if k=='TDD' else 'Suite V0.1'
 return BeautifulSoup(f'<section class="page regional-edition suite-page {kind}" id="{id}"><header class="ph"><i class="logo a"></i><span>{DOCS[k][1]} · Review draft</span><i class="logo m"></i></header><div class="content suite-copy">{kicker}<h1>{heading}</h1>{body}</div><footer class="pf"><span>{k} · {version}</span><a href="#suite-contents">Contents</a><span class="page-number"></span></footer></section>','html.parser').section

def cover(k):
 name=DOCS[k][1]
 purpose={
  'PRD':'The platform outputs, POC features and delivery boundaries for MetLife’s lead-management requirements.',
  'BRD':BUSINESS_COVER_PURPOSE,
  'SAD':'Solution architecture for the AIAE platform and the lead-management POCs it generates.',
  'TDD':'Pre-development technical design for the AIAE platform and the POCs it will generate.',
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
 if k in ['PRD','SAD','TDD']:
  page.select_one('.publication-hero h1 span').string='Lead Management'
  path=page.select_one('.publication-path')
  path.select_one('p').string='From a business-team request to an application prototype'
  for item,label,detail in zip(path.select('li'),['Business request','AIAE platform','POC handover'],['The need and expected result','Design, generate and check','MetLife owns the remaining delivery']):
   item.select_one('b').string=label
   item.select_one('small').string=detail
  if k in ['SAD','TDD']:
   path.select_one('p').string='Business requirements, POC development and handover'
 if k=='PRD':
  page.select('.publication-meta b')[0].string=PRODUCT_VERSION
  page.select('.publication-meta b')[1].string='12 November 2026'
  page.select_one('.pf > span').string=f'Draft for review · V{PRODUCT_VERSION}'
 if k in ['SAD','TDD']:
  page.select('.publication-meta b')[0].string=ARCHITECTURE_VERSION if k=='SAD' else TECHNICAL_VERSION
  page.select('.publication-meta b')[1].string='12 November 2026'
  page.select_one('.pf > span').string=f'Draft for review · V{ARCHITECTURE_VERSION if k=="SAD" else TECHNICAL_VERSION}'
 if k=='BRD':
  page.select('.publication-meta b')[0].string=BUSINESS_VERSION
  page.select('.publication-meta b')[1].string='12 November 2026'
  page.select_one('.pf > span').string=f'Draft for review · V{BUSINESS_VERSION}'
  path=page.select_one('.publication-path')
  path.select_one('p').string='Understand the journey. Assess current practice. Agree the business need.'
  items=path.select('li')
  for item,label,detail in zip(items,['Full business journey','Market assessment','Agreed priorities'],['Traffic to lead to sale and continued customer relationships','Current state, regional differences and evidence','Validated gaps, owners and expected outcomes']):
   item.select_one('b').string=label
   item.select_one('small').string=detail
 return page

documents={}; cloned=[]
for k in DOCS:
 pages=[cover(k),make_page('suite-contents','Contents','',k)]
 for id,t,b in PAGES[k]:
  pages.append(make_page(id,t,b,k,'brief-page brd-page brd-business-page' if k=='BRD' and id not in ['BRD-01','BRD-04','BRD-05'] else 'brief-page brd-page' if k=='BRD' else 'brief-page prd-page' if k=='PRD' else 'brief-page sad-page' if k=='SAD' else 'brief-page tdd-page' if k=='TDD' else ''))
  if 'alignment-table' in b or 'alignment-cards' in b:pages[-1]['class'].append('delivery-alignment-page')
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
 if k in ['SAD','TDD']:
  for page in pages:
   for child in page.select('.pf > :not(.page-number)'):child.decompose()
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
embedded_images={}
for k,pages in documents.items():
 library_titles={'TDD-LIB1':'Backend library reference','TDD-FE1':'Frontend library reference','TDD-CLI1':'Required CLI tools'}
 entries=[(pg['id'], library_titles.get(pg['id'],title(pg))) for pg in pages if pg['id'].startswith(k+'-') and pg['id']!=k+'-cover' and '-DB' not in pg['id'] and '-API' not in pg['id'] and (not pg['id'].startswith(('TDD-LIB','TDD-FE','TDD-CLI')) or pg['id'] in library_titles)]
 toc_entries[k]=PRODUCT_TOC if k=='PRD' else entries+toc_groups.get(k,[])
 if k=='SAD':toc_entries[k]=[(id,title) for id,title,desc,end in ARCHITECTURE_TOC]
 if k=='TDD':toc_entries[k]=[(id,title) for id,title,desc,end in TECHNICAL_TOC]
 if k=='BRD':
  toc_entries[k]=[(id,title) for id,title,desc,end in BUSINESS_TOC]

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
 if k=='TDD':toc['class'].append('tdd-contents')
 if k in ['BRD','PRD','SAD','TDD']:
  toc['class'].append('brd-contents')
  if k=='PRD':toc['class'].append('prd-contents')
  if k=='SAD':toc['class'].append('sad-contents')
  if k=='BRD':toc['class'].append('brd-expanded-contents')
  intro='Business needs across the complete customer journey, evidence of current practice and the gaps to agree before build.' if k=='BRD' else 'See the AIAE platform features, the capabilities available for business requests, and the current delivery limits.'
  if k=='SAD':intro='The current POC design, from an agreed business request to MetLife handover.'
  if k=='TDD':intro='Planned components, agent flows, technical contracts, development checks and MetLife handover.'
  toc.select_one('.content').append(BeautifulSoup(f'<p class="brd-toc-intro">{intro}</p>','html.parser'))
 markup='<nav class="suite-toc">'
 for index,(target,label) in enumerate(toc_entries[k],1):
  num=locations[target][1]
  if k in ['BRD','PRD','SAD','TDD']:
   _,_,description,end=(BUSINESS_TOC if k=='BRD' else PRODUCT_CONTENTS if k=='PRD' else ARCHITECTURE_TOC if k=='SAD' else TECHNICAL_TOC)[index-1]
   last=locations[end][1]
   page_label=f'Pages {num}–{last}' if num!=last else f'Page {num}'
   markup+=f'<a href="#{target}"><span class="brd-toc-number">{index:02}</span><div><h2>{escape(label)}</h2><p>{description}</p><b>{page_label} →</b></div></a>'
   continue
  if k in ['BRD','PRD']:
   descriptions=['Current-process assumptions and the 11 stages that define AIAE’s functional scope.','How a business-team request becomes a POC within this scope, using approved tools.','What MetLife receives, who reviews it and how acceptance and results are measured.'] if k=='BRD' else ['What AIAE will deliver and what MetLife takes forward.','Seven features covering requirements, screens, data design, code, checks and handover.','Select capabilities for an agreed business request. Scope labels show delivery limits.','AIAE platform exclusions, delivery boundaries and excluded business features.']
   page_label=('Pages 3–4' if index==1 else f'Page {num}') if k=='BRD' else (f'Pages {locations["PRD-02"][1]}–{locations["PRD-platform-scope"][1]-1}' if index==3 else f'Pages {num}–{locations["PRD-business-scope"][1]}' if index==4 else f'Page {num}')
   markup+=f'<a href="#{target}"><span class="brd-toc-number">{index:02}</span><div><h2>{escape(label)}</h2><p>{descriptions[index-1]}</p><b>{page_label} →</b></div></a>'
  else:markup+=f'<a href="#{target}"><span>{escape(label)}</span><b>{num}</b></a>'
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
    if href.split('#')[0] in {'AIAE_Blueprint_Implementation_Update.html','references/AIAE_Implementation_Register.html','references/AIAE_TDD_Contract_Pack.json'}:continue
    if href.startswith(('references/','assets/')) and (OUT/href.split('#')[0]).exists():continue
    if href.startswith('AIAE_Coverage') or (OUT/href.split('#')[0]).exists():continue
    a['href']='references/original_blueprint/'+href
  # Original dynamic page references now point to current suite destinations.
  for tag in page.select('[data-page-ref]'):
   target=tag['data-page-ref']
   if target in locations:
    dest,num,_=locations[target];tag.string=f'{dest} p.{num}'
   elif target in source_locations:tag.string=f'Reference p.{source_locations[target][0]}'
 document_styles=styles
 if k=='SAD':
  next(page for page in pages if page['id']=='SAD-DIAGRAM')['class'].append('land')
  document_styles+='<style>'+(Path(__file__).parent/'landscape.css').read_text()+'</style>'
 if k=='TDD':document_styles+='<style>'+(Path(__file__).parent/'technical.css').read_text()+'</style>'
 edition=f'V{BUSINESS_VERSION}' if k=='BRD' else f'V{PRODUCT_VERSION}' if k=='PRD' else f'V{ARCHITECTURE_VERSION}' if k=='SAD' else f'V{TECHNICAL_VERSION}' if k=='TDD' else 'Suite V0.1'
 html='<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AIAE Lead Management · '+DOCS[k][1]+' · '+edition+'</title>'+document_styles+'</head><body><main id="document">'+''.join(str(pg) for pg in pages)+'</main></body></html>'
 html,embedded_images[k]=embed_image_elements(html)
 (OUT/(DOCS[k][0]+'.html')).write_text(html)

# Standalone scope document contains only scope content pages.
scope_doc=BeautifulSoup((OUT/'01_AIAE_Product_Requirements.html').read_text(),'html.parser')
scope_doc.title.string='AIAE Lead Management · Out of scope'
for page in list(scope_doc.select('main#document > section.page')):
 if page.get('id') not in {'PRD-scope','PRD-business-scope','PRD-platform-scope','PRD-removals'}:page.decompose()
for link in scope_doc.select('a[href="#suite-contents"]'):link.decompose()
scope_pages=scope_doc.select('main#document > section.page')
for n,page in enumerate(scope_pages,1):
 page['data-page']=str(n)
 page.select_one('.page-number').string=f'Page {n} of {len(scope_pages)}'
 page.select_one('.ph span').string='Out of scope · Review draft'
 page.select_one('.pf > span').string=f'Scope · V{PRODUCT_VERSION}'
(OUT/'AIAE_Out_of_Scope.html').write_text(str(scope_doc))

from infrastructure import write_infrastructure
write_infrastructure(OUT, styles, make_page)

# Cross-document traceability is machine-readable and reviewable in a workbook.
wb=Workbook(); ws=wb.active;ws.title='Blueprint Coverage'
ws.append(['Original HTML page','Original anchor','Original heading','Document','New page','Disposition','Link'])
for r in coverage:
 ws.append([r['source_page'],r['source_id'],r['title'],r['document'],r['page'],r['treatment'],r['html']]);ws.cell(ws.max_row,7).hyperlink=r['html']
ws=wb.create_sheet('Product Features');ws.append(['Feature ID','Product section','Feature','Requirement origin (historical)','Required behavior','Source reference','MetLife stage / platform','Delivery status','Initial POC treatment'])
for i,(section,name,label,behavior,reference) in enumerate(PRODUCT_FEATURES,1):ws.append([f'F-{i:02}',section,name,label,behavior,reference,FEATURE_STAGE[name],scope_status(name)[0],scope_treatment(name)])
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
ws=wb.create_sheet('Business Requirements');ws.append(['ID','Business requirement','Required behaviour','Process example','Product sections'])
business_rows=BUSINESS_REQUIREMENTS
for i,row in enumerate(business_rows,1):ws.append([f'BR-{i:02}',*row])
ws=wb.create_sheet('Asia BRD Coverage');ws.append(['Source section','Subject','Suite destination','Interpretation'])
subjects=['Purpose and objective','Scope boundaries','Design principles','Lead entry and identification','Eleven-stage workflow','New and existing journeys','Capability inventory','Suggested AI role','Human gates and guardrails','Data and integrations','Measures and KPIs','Validation questions','Dependencies and risks','Roles and responsibilities','Phasing and next steps']
destinations=['BRD-01, BRD-04', 'BRD-01, BRD-03; PRD-platform-scope, PRD-scope', 'BRD-REVIEWS, BRD-JOURNEYS', 'BRD-CHANNELS, BRD-JOURNEYS', 'BRD-04; PRD-02–06', 'BRD-JOURNEYS; PRD-06', 'PRD-02–06; Regional Capabilities worksheet', 'BRD-03; PRD-01', 'BRD-REVIEWS', 'BRD-ASSESSMENT, BRD-REGIONAL; SAD-04', 'BRD-CHANNELS, BRD-05', 'BRD-ASSESSMENT, BRD-REGIONAL', 'BRD-03, BRD-ASSESSMENT', 'BRD-REVIEWS, BRD-05', 'BRD-03, BRD-IMPROVEMENT, BRD-05']
for i,(a,b) in enumerate(zip(subjects,destinations),1):ws.append([i,a,b,'Draft assumptions / proposed requirements; market confirmation remains open'])
ws=wb.create_sheet('Regional Capabilities');ws.append(['Stage','Required capability','Purpose','Inputs','Output','Assumed priority'])
for r in capability_rows:ws.append(r)
ws=wb.create_sheet('API Inventory');ws.append(['Method','Path','Purpose','Source module'])
for r in routes:ws.append(r)
ws=wb.create_sheet('Schema Inventory');ws.append(['Table','Source model','Fields'])
for a,b,c in schema:ws.append([a,b,', '.join(c)])
ws=wb.create_sheet('Product Removals');ws.append(['Feature','Delivery status','Decision maker','Decision date','Reason','Business-owner agreement','Impact','Source'])
for row in REMOVALS:ws.append([row['feature'],'Removed by product decision',row['decision_maker'],row['date'],row['reason'],row['business_agreement'],row['impact'],'Tech Connect, 11 November 2026, sections 2 and 6'])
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
manifest['poc_design_alignment']={'version':ARCHITECTURE_VERSION,'environment':'Sandbox is the controlled development environment; sandbox deployment only.','external_systems':'Approved API contracts with explicit endpoint, request and response; mock POC connections only. External databases use data-service APIs; scoring uses supplied fixture scores.','excluded':['Live business-system integration','Production deployment','Production monitoring','Platform self-improvement','Direct import of unrelated existing applications'],'flows':['Frontend code-difference review','Human-reviewed business-process improvement simulation using Japan test data'],'regional_separation':'Regional installations and workspace/project access boundaries separate data, secrets, execution state, logs and backups.','handover':'Independent MetLife build, operation, review, change and restore exercise in the development sandbox.'}
manifest['documents']['SAD']['version']=ARCHITECTURE_VERSION
manifest['documents']['TDD']['version']=TECHNICAL_VERSION
manifest['documents']['PRD']['version']=PRODUCT_VERSION
manifest['platform_requirements']=PLATFORM_REQUIREMENTS_METADATA
manifest['blueprint_completion']=BLUEPRINT_COMPLETION_METADATA
manifest['poc_success']={'reference':'01_AIAE_Product_Requirements.html#PRD-SUCCESS','uat_case_count':58,'result_states':['Passed','Failed','Untested'],'agreement_required':'Before UAT starts','agreement_status':'Not recorded','time_to_build_comparison':'Decision required before UAT; not recorded','criteria':[{'criterion':title,'required_evidence':detail} for title,detail in POC_SUCCESS_CRITERIA]}
manifest['delivery_status_definitions']=DELIVERY_STATUSES
manifest['product_removals']=REMOVALS
manifest['documents']['BRD']['version']=BUSINESS_VERSION
manifest['business_requirements_scope']={'version':BUSINESS_VERSION,'journey':'Traffic to lead to sale, non-converted leads and existing customers','assessment':['Market current state','Comparison with regional MetLife practices','Initial gap analysis before build'],'later_improvement':'MetLife-led after rollout; separate business request and approval; no AIAE self-improvement','product_features':'PRD','assessment_status':'Requirements for assessment; no validated market findings are asserted.'}
paths=[SOURCE,BASE/'AIAE_Regional_Platform_Blueprint_V0.1.pdf',ROOT/'Asia_Lead_Management_BRD_v0.6_5th Nov_AG.docx',ROOT/'Market_Validation_Approach_v0.6_5th Nov_AG.docx',ROOT/'Market_Validation_Request_v0.6_5th Nov_AG.docx']
paths += list((ROOT/'aiae_development/backend/model/database/v1').glob('*.py'))
paths += [ROOT/'aiae_development/backend/README.md',ROOT/'aiae_development/backend/core/v1/services/auth/auth_service.py',ROOT/'aiae_development/backend/pyproject.toml',ROOT/'aiae_development/frontend/package.json',ROOT/'aiae_development/backend/docs/local-code-change-pilot.md',ROOT/'aiae_development/backend/model/api/v1/agent_run.py',ROOT/'aiae_development/backend/core/fastapi_blueprint.py']
for path in paths:manifest['source_files'].append({'path':str(path.relative_to(ROOT)),'sha256':hsh(path)})
manifest['source_files'].append({'path':'references/'+comparison.name,'sha256':hsh(comparison),'note':'Supplied text ends partway through row 11a; underlying mapping workbook not supplied.'})
meeting=OUT/'references/Tech_Connect_2026-11-11_Summary.txt'
manifest['source_files'].append({'path':str(meeting.relative_to(OUT)),'sha256':hsh(meeting),'note':'User-supplied Copilot meeting summary; used for current POC scope direction.'})
manifest['product_scope_direction']={'source':str(meeting.relative_to(OUT)),'current_boundary':'Latest user scope instructions take precedence over earlier exclusions: audience targeting, campaign planning, content creation, compliance/privacy review, dynamic forms and agent-led intake/routing are included for POC development; chatbots and conversational AI are excluded. Test-data, mock-interface and production limits remain.','focus':'Requirements ingestion, screens and workflow, approved data sources, ER diagrams, POC data flows, field mappings, application generation, necessary database code/migrations, basic POC checks and handover.','user_scope_clarification':{'included':['Approved data sources','ER diagrams','POC data flows','Source-to-database field mappings'],'not_included':['System architecture generation','Approvals and evidence platform feature','AIAE self-improvement','SSO integration in the current POC build','Enterprise environment provisioning','ARB workflow and approval','Budget and time management'],'combined_feature':'Testing and handover'},'phase_limits':['Approved test fixtures; no production data or credentials','Mock market interfaces; no live integration','Japan foundation plus Japan/India portability stress tests and included BRD capabilities; further market delivery needs separate scope','Supplied scores only; no score calculation, updates or model work','No autonomous platform changes or regional sharing/rollout'],'business_inclusions':['Audience segmentation and targeting','Campaign planning and briefs','Campaign content creation','Campaign compliance and privacy review','Dynamic forms','Agent-led channel','Agent-led routing'],'business_exclusions':['Chatbots and conversational AI','Campaign activation, operational controls, traffic routing and optimisation','D2C channels','Advisor coaching and role-play','Win/loss analytics'],'metlife_processes':['ARB workflow','Budget/time management','QA and UAT after POC handover','Enterprise changes, production readiness and operations'],'catalogue_note':'Every feature has one delivery status from the seven PRD definitions. Previous plans and accepted new requirements do not assert completed delivery. Unagreed additions are Pending decision. Product removals record decision maker, reason, business agreement and impact.','scope_document':'AIAE_Out_of_Scope.html'}
manifest['product_scope_direction']['new_product_requirements']={
 'source':'User-requested PRD additions, 12 November 2026',
 'pages':['PRD-DISCOVERY','PRD-WORKSPACE','PRD-HANDOVER','PRD-IMPROVEMENT','PRD-INTEGRATION'],
 'delivery_status':'New requirement',
 'existing_application_boundary':'Unrelated existing applications cannot be imported directly. Connect through an approved API.',
 'integration_boundary':'Generate API integration code and test against mocks; no live POC connections.',
 'improvement_boundary':'Separate simulated continuous-learning POC demonstration for business-process improvement using approved Japan test data and human review; platform self-improvement remains excluded.',
 'handover':'MetLife can operate the platform and generated POCs independently using the handed-over package and approved services.'}

manifest['catalogue_delivery_statuses']={status:sum(scope_status(row[1])[0]==status for row in PRODUCT_FEATURES) for status in DELIVERY_STATUSES}
manifest['feature_delivery_statuses']={status:list(FEATURE_DELIVERY_STATUSES.values()).count(status) for status in DELIVERY_STATUSES}
manifest['total_feature_count']=len(FEATURE_DELIVERY_STATUSES)
manifest['database_boundary']={'platform':'AIAE uses PostgreSQL.','generated_poc':'A generated POC can use SQLite internally when it is within the approved technology choices for that request.','isolation':'Separate POC database location and file permissions or server credentials; no platform database access.'}
manifest['architecture_contract_sections']={'interfaces':['SAD-SERVICE-CONTRACTS'],'request_lifecycle':['SAD-RUNTIME','SAD-RUN-STATES'],'platform_schema':['SAD-DB-CORE','SAD-DB-RUNS','SAD-DB-FIELDS','SAD-DB-RUN-FIELDS','SAD-DATA-INTEGRITY'],'execution_boundary':'SAD-SANDBOX','versions_and_code_ownership':'SAD-VERSIONS','operating_limits':'SAD-LIMITS','readiness_summary':'SAD-01','regional_deployment':'SAD-REGIONAL','unconfirmed_limits':'Proposed local profile; final values and enforcement remain pending. Repository defaults are not approved commitments.'}
manifest['architecture_schema_reference']={'html':'references/AIAE_Database_Schema.html','json':'references/AIAE_Database_Schema.json','basis':'Static ORM declarations, not live database introspection','documented_tables':core_schema_snapshot['documented_table_count'],'declared_columns':core_schema_snapshot['declared_column_count'],'scope':'Core POC workflow tables; supporting and framework tables are not expanded','reviewed_migration':'20261111_17'}
manifest['metiq_model_selection']={'sections':['SAD-MODELS'],'status':'Recommended candidates; MetIQ availability, deployment IDs and approval unconfirmed','core':['gpt-6.1-sol','claude-sonnet-5-5'],'complex_optional':['gpt-6-astra','claude-opus-5-5'],'light_optional':['gpt-6-luna','claude-haiku-5-5'],'minimum':'One qualified core model; additional families/tiers only when needed','sources':['https://developers.openai.com/api/docs/models','https://platform.claude.com/docs/en/models/overview'],'reference_date':'2026-11-11'}
manifest['backend_libraries']={'count':len(LIBRARY_ROWS),'status_counts':LIBRARY_COUNTS,'reference':'references/'+LIBRARY_REFERENCE.name,'architecture_summary':'SAD-STACK','technical_register':'TDD-LIB1','status_basis':'Backend pyproject.toml, uv.lock and source import review; not installation or enterprise approval.'}
manifest['source_files'].append({'path':str(LIBRARY_REFERENCE.relative_to(OUT)),'sha256':hsh(LIBRARY_REFERENCE),'note':'Supplied 35-library table plus pypdf, which is declared in the backend.'})
manifest['frontend_libraries']={'count':len(FRONTEND_ROWS),'source_count':39,'excluded_ids':['FE-R17','FE-R18'],'status_counts':FRONTEND_COUNTS,'reference':'references/'+FRONTEND_REFERENCE.name,'architecture_summary':'SAD-FRONTEND','technical_register':'TDD-FE1','status_basis':'Frontend package.json and package-lock.json; not installation, enterprise approval or verified functionality.'}
manifest['cli_tools']={'count':len(CLI_ROWS),'reference':'references/'+CLI_REFERENCE.name,'architecture_summary':'SAD-CLI','technical_register':'TDD-CLI1','status':'Required tool reference; VDI versions, installation and pipeline access not verified.','execution_boundary':'AIAE prepares permitted templates and checks; authorised MetLife pipelines perform enterprise changes.'}
manifest['documents']['SAD'].update(orientation='mixed',landscape_pages=['SAD-DIAGRAM'])
manifest['source_files'].append({'path':str(CLI_REFERENCE.relative_to(OUT)),'sha256':hsh(CLI_REFERENCE),'note':'Current ten-entry CLI table supplied by the user; original IDs and official links retained.'})
manifest['poc_review_model']={'design':'POC admin selects checkpoints and assigns actual project reviewers; responsibilities do not require separate people or a mandatory review at every stage.','enterprise_process':'MetLife owns required controls, submissions, checks and decisions. AIAE supplies versioned files, records returned results and makes agreed corrections.','checkpoint_contract':['Checkpoint and timing','Reviewer and submission owner','Receiving team/process','Required files and versions','Returned result and findings','Conditions for continuing'],'continuation':'Optional review settings cannot disable required MetLife controls. A local approval alone cannot complete an external process.','implementation_status':'Designed; configuration, assignment and returned-result handling require verification.'}
manifest['source_files'].append({'path':str(FRONTEND_REFERENCE.relative_to(OUT)),'sha256':hsh(FRONTEND_REFERENCE),'note':'Original supplied table retained; current frontend register omits FE-R17 and FE-R18 as requested.'})
for dependency_file in ['package.json','package-lock.json']:
 dependency_path=ROOT/'aiae_development/frontend'/dependency_file
 manifest['source_files'].append({'path':str(dependency_path.relative_to(ROOT)),'sha256':hsh(dependency_path),'note':'Declaration and lockfile basis for frontend library status.'})
minutes=OUT/'references/Tech_Connect_2026-11-11_Detailed_Minutes.txt'
manifest['source_files'].append({'path':str(minutes.relative_to(OUT)),'sha256':hsh(minutes),'note':'User-supplied detailed call recap. Reviewer responsibilities and open ownership/funding dependencies; not evidence of completed sign-off.'})
manifest['call_context']={'reference':str(minutes.relative_to(OUT)),'review_owners':{'business':'Agnisha Ghosh','product':'Priscilla Huang','solution':'Bhagath Irukulla','architecture':'Calvin Kan'},'pending':['Technical / EA owner','DPC / funding route','Scope reconciliation and review conditions'],'current_scope':'Explicit user-confirmed PRD inclusions and exclusions remain the working basis; traffic-generation alignment remains open in the call notes.','current_phase_term':'POC','target':'December-end target; delivery plan and dependencies still require confirmation.'}
new_comparison=OUT/'references/AIAE_Capability_Comparison_Supplied.txt'
manifest['source_files'].append({'path':str(new_comparison.relative_to(OUT)),'sha256':hsh(new_comparison),'note':'User-supplied capability comparison; incomplete at row 11a. Current phase exclusions govern where earlier scope differs.'})

assert all(r['source_text_sha256']==r['retained_text_sha256'] for r in cloned)
manifest['infrastructure_brief']={'file':'AIAE_Infrastructure_Requirements.html','pages':2,'cover':False,'contents':False,'sections':['AIAE infrastructure components','Generated POC components','MetIQ model purposes']}
manifest['technical_guide']={'sections':len(TECHNICAL_PAGES),'contents_groups':len(TECHNICAL_TOC),'historical_pages_in_main':0,'original_sections_preserved':151,'api_register':'references/AIAE_API_Inventory.html','scope_basis':['Current BRD','Current PRD','Current Solution Architecture'],'implementation_status':'Development has not started. All described capabilities are planned design requirements.'}
manifest['embedded_images']={k:{'count':len(paths),'sources':paths} for k,paths in embedded_images.items()}
(OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2))

index='<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>AIAE Lead Management · Document Suite</title><style>body{font:16px/1.6 Arial,sans-serif;color:#103f59;max-width:1160px;margin:50px auto;padding:0 24px;background:#f4f8fb}h1{font-size:34px}a{color:#087abd}.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}.card{padding:24px;background:white;border-top:5px solid #087abd;border-radius:6px}.card:nth-child(even){border-color:#168a87}table{width:100%;border-collapse:collapse;background:white}td,th{text-align:left;border-bottom:1px solid #cbdde7;padding:9px}th{background:#103f59;color:white}input{padding:12px;width:96%;margin:18px 0}.small{font-size:14px;color:#486779}</style><h1>AIAE Lead Management</h1><p>11 November 2026 · Suite V0.1 · Draft for stakeholder review</p><p>Each document contains one cover, one contents page and its main content. The BRD explains business requirements, the current process, delivery and handover. AIAE creates POCs only within MetLife’s lead-management functional boundaries using approved technology. Available tools enable build and test; missing tools lead to a draft approach. MetLife owns delivery and operations after handover. The PRD maps features to MetLife’s eleven business stages: Each feature has one delivery status; product removals include decision ownership, reasons, business agreement and impact. Architecture and Technical Details describe the current design and implementation contracts. Earlier design sections remain historical references. The full original blueprint remains in the reference folder.</p><div class="grid">'
for k,(file,t,sub,aud) in DOCS.items():index+=f'<article class="card"><h2>{t}</h2><p>{sub}</p><p>{len(documents[k])} pages · <a href="{file}.pdf">PDF</a> · <a href="{file}.html">HTML</a></p></article>'
index+='</div><p><a href="AIAE_Out_of_Scope.html">Current POC · Out of scope</a> · <a href="AIAE_Infrastructure_Requirements.html">Infrastructure requirements · AIAE and generated POCs</a></p><p><a href="AIAE_Coverage_and_Traceability.xlsx">Coverage and traceability workbook</a> · <a href="references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.html">Complete original HTML</a> · <a href="references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.pdf">Complete original PDF</a></p><h2 id="coverage">Every original blueprint page</h2><p class="small">All 151 original HTML sections remain in the complete reference copy. The table links to the complete historical reference. Current implementation guidance is in Technical Details and Solution Architecture. REF means the original reference. The 150-page published PDF is also preserved unchanged.</p><input placeholder="Find a section, agent, control or original page" oninput="for(const r of document.querySelectorAll(\'tbody tr\')) r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())"><table><thead><tr><th>Source page</th><th>Original section</th><th>Destination</th></tr></thead><tbody>'
for r in coverage:index+=f'<tr><td>{r["source_page"]}</td><td>{escape(r["title"])}</td><td><a href="{r["html"]}">{r["document"]} p.{r["page"]}</a></td></tr>'
index+='</tbody></table><p>Source copies, the complete evaluator guide, gap trackers and validation references are in <a href="references/original_blueprint/">the reference folder</a>. Publication checks are recorded in validation_report.json.</p></html>'
index=index.replace('<input placeholder=', '<p><a href="04_AIAE_Technical_Details.html#TDD-DECISIONS">Technical decisions</a> · <a href="04_AIAE_Technical_Details.html#TDD-AGENT-MAP">Agent flows</a> · <a href="04_AIAE_Technical_Details.html#TDD-PENDING">Delivery readiness</a></p><input placeholder=')
(OUT/'index.html').write_text(index)
print(json.dumps({k:len(v) for k,v in documents.items()}));print('Preserved',len(cloned),'substantive body hashes; complete source coverage',len(coverage))

# Current implementation supplement; historical Blueprint remains unchanged.
from technical_contracts import write_contracts
from technical_review import write_review
write_contracts(OUT)
write_review(ROOT, OUT)

manifest['technical_design_review']={'scope_authority':'BRD and PRD take precedence over Blueprint and Solution Architecture conflicts','agent_flows':'04_AIAE_Technical_Details.html#TDD-AGENT-MAP','pending_work':'04_AIAE_Technical_Details.html#TDD-PENDING','implementation_register':'references/AIAE_Implementation_Register.json','proposed_contracts':'references/AIAE_TDD_Contract_Pack.json','handover_date':'2026-12-31','status':'Pre-development design; development has not started. Decisions, dependencies and verification are planned.'}
(OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
