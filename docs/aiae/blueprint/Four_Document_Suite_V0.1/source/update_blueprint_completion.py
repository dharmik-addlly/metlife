"""Apply the authorised blueprint additions without rebuilding unrelated document content."""
from copy import deepcopy
from html import escape
from pathlib import Path
import json, shutil, tempfile
from bs4 import BeautifulSoup
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
import architecture, brief, product, technical
from blueprint_completion import (VERSIONS, INSERT_AFTER, REPLACEMENTS, METADATA,
 additions, trace_pages, GLOSSARY_PAGES, RISKS)

OUT = Path(__file__).resolve().parents[1]
DOCS = {'BRD':('02_AIAE_Business_Requirements',brief), 'PRD':('01_AIAE_Product_Requirements',product), 'SAD':('03_AIAE_Solution_Architecture',architecture), 'TDD':('04_AIAE_Technical_Details',technical)}

def fragment(text):return BeautifulSoup(text,'html.parser')

def apply():
 backup=Path(tempfile.mkdtemp(prefix='aiae-before-blueprint-completion-'))
 for path in OUT.iterdir():
  if path.is_file() and path.suffix in {'.html','.pdf','.json','.xlsx'}:shutil.copy2(path,backup/path.name)
 manifest=json.loads((OUT/'source_manifest.json').read_text())
 css='/* Restored blueprint detail:'+ (OUT/'source/suite.css').read_text().split('/* Restored blueprint detail:',1)[1]
 index=fragment((OUT/'index.html').read_text())
 for kind,(filename,module) in DOCS.items():
  soup=fragment((OUT/(filename+'.html')).read_text())
  cover=soup.find(id=kind+'-cover');cover.select('.publication-meta b')[0].string=VERSIONS[kind]
  cover.select('.publication-meta b')[1].string='12 November 2026'
  soup.title.string=f'AIAE Lead Management · {manifest["documents"][kind]["title"]} · V{VERSIONS[kind]}'
  prototype=deepcopy(soup.find(id=kind+'-01'))
  extra=additions(kind)
  after=deepcopy(INSERT_AFTER[kind])
  if kind=='TDD':
   traces=trace_pages(product.GROUPS);extra=extra+traces;after['TDD-TRACE']=[row[0] for row in traces]
  extra={id:(title,text) for id,title,text in extra}
  for id in extra:
   old=soup.find(id=id)
   if old:old.decompose()
  for anchor,ids in after.items():
   previous=soup.find(id=anchor)
   assert previous,anchor
   for id in ids:
    page=deepcopy(prototype);page['id']=id
    title,text=extra[id];content=page.select_one('.content');content.clear()
    content.append(fragment('<h1>'+escape(title)+'</h1>'+text));previous.insert_after(page);previous=page
  for id,(title,text) in REPLACEMENTS.items():
   page=soup.find(id=id)
   if page:
    content=page.select_one('.content');content.clear();content.append(fragment('<h1>'+escape(title)+'</h1>'+text))
  sections=soup.select('main>.page');locations={page['id']:i for i,page in enumerate(sections,1)}
  for i,page in enumerate(sections,1):
   page['data-page']=str(i);page.select_one('.page-number').string=f'Page {i} of {len(sections)}'
   label=page.select_one('.pf>span:not(.page-number)')
   if label:label.string=f'{kind} · V{VERSIONS[kind]}'
  toc=soup.find(id='suite-contents').select_one('.suite-toc');toc.clear()
  for i,(start,title,desc,end) in enumerate(module.TOC,1):
   first,last=locations[start],locations[end];label=f'Pages {first}–{last}' if first!=last else f'Page {first}'
   toc.append(fragment(f'<a href="#{start}"><span class="brd-toc-number">{i:02}</span><div><h2>{escape(title)}</h2><p>{escape(desc)}</p><b>{label} →</b></div></a>'))
  style=soup.find(id='blueprint-completion-style')
  if not style:style=soup.new_tag('style',id='blueprint-completion-style');soup.head.append(style)
  style.string=css
  (OUT/(filename+'.html')).write_text(str(soup))
  manifest['documents'][kind].update(version=VERSIONS[kind],pages=len(sections))
  for link in index.select(f'a[href="{filename}.pdf"]'):
   for node in list(link.parent.children):
    if isinstance(node,str) and 'pages' in node:node.replace_with(f'{len(sections)} pages · ')
  if kind=='TDD':
   glossary=deepcopy(soup);glossary.title.string='AIAE Lead Management · Shared glossary · V0.1';glossary.main.clear()
   for i,(id,title,text) in enumerate(GLOSSARY_PAGES,1):
    page=deepcopy(prototype);page['id']=id;page['data-page']=str(i)
    page.select_one('.ph span').string='Shared glossary · Review draft'
    content=page.select_one('.content');content.clear();content.append(fragment('<h1>'+escape(title)+'</h1>'+text))
    for a in page.select('.pf a'):a.decompose()
    page.select_one('.page-number').string=f'Page {i} of {len(GLOSSARY_PAGES)}'
    glossary.main.append(page)
   (OUT/'AIAE_Shared_Glossary.html').write_text(str(glossary))
  print(kind,len(sections),'pages; V'+VERSIONS[kind])
 # Keep the scope appendix version aligned, without changing its wording.
 scope=OUT/'AIAE_Out_of_Scope.html';tree=fragment(scope.read_text())
 for label in tree.select('.pf>span:not(.page-number)'):label.string='Scope · V'+VERSIONS['PRD']
 scope.write_text(str(tree))
 manifest['blueprint_completion']=METADATA
 manifest['platform_requirements']['version']=VERSIONS['PRD']
 manifest['technical_guide']['sections']=manifest['documents']['TDD']['pages']-2
 manifest['business_requirements_scope']['version']=VERSIONS['BRD']
 manifest['poc_design_alignment']['version']=VERSIONS['SAD']
 manifest['shared_glossary']={'file':'AIAE_Shared_Glossary.html','pages':len(GLOSSARY_PAGES),'version':'0.1'}
 (OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
 (OUT/'index.html').write_text(str(index))
 workbook=load_workbook(OUT/'AIAE_Coverage_and_Traceability.xlsx')
 sheets={
  'Platform Verification':(['Requirement','PRD section','Technical sections','Verification'],[]),
  'Delivery Risks':(['ID / risk','Accountable role','Trigger','Response','Named owner','Status','Due date','Evidence'],[list(row)+['Not assigned','Not assessed','Not recorded','Not recorded'] for row in RISKS]),
 }
 from blueprint_completion import TRACE_TARGETS
 for section,_,rows in product.GROUPS:
  if section in TRACE_TARGETS:
   target,proof=TRACE_TARGETS[section]
   sheets['Platform Verification'][1].extend((row[0],section,target,proof) for row in rows)
 for name,(headers,rows) in sheets.items():
  if name in workbook:del workbook[name]
  ws=workbook.create_sheet(name);ws.append(headers)
  for row in rows:ws.append(row)
  ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
  for cell in ws[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='103F59')
  for row in ws:
   for cell in row:cell.alignment=Alignment(vertical='top',wrap_text=True)
  for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=42
 workbook.save(OUT/'AIAE_Coverage_and_Traceability.xlsx')
 print('Snapshot:',backup)

if __name__=='__main__':apply()
