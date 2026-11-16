"""Verify complete source retention, portable links and every generated PDF page."""
from pathlib import Path
from collections import Counter
from html import unescape
from urllib.parse import unquote,urlsplit
import hashlib,json,re,zipfile
from bs4 import BeautifulSoup
import pymupdf
from PIL import Image,ImageDraw

OUT=Path(__file__).resolve().parents[1]
ROOT=OUT.parents[3]
REVIEW=Path('/tmp/aiae-four-doc-review')
manifest=json.loads((OUT/'source_manifest.json').read_text())
source=BeautifulSoup((OUT/'references/original_blueprint/AIAE_Regional_Platform_Blueprint_V0.1.html').read_text(),'html.parser')
docs={k:BeautifulSoup((OUT/(v['file']+'.html')).read_text(),'html.parser') for k,v in manifest['documents'].items()}
cached_soups={str(OUT/(manifest['documents'][k]['file']+'.html')):s for k,s in docs.items()}
def read_soup(path):
 key=str(path)
 if key not in cached_soups:cached_soups[key]=BeautifulSoup(path.read_text(),'html.parser')
 return cached_soups[key]
report={'date':'2026-11-11','issues':[],'documents':{},'source_coverage':[],'visual_review':'Contact sheets and detailed pages generated for review.'}
def norm(el):
 el=BeautifulSoup(str(el),'html.parser')
 for x in el.select('[data-page-ref]'):x.string='PAGE_REFERENCE'
 return re.sub(r'\s+',' ',el.get_text(' ',strip=True)).strip()
for r in manifest['coverage']:
 before=source.find(id=r['source_id']).select_one('.content')
 destination=source if r['document']=='REF' else docs[r['document']]
 after=destination.find(id=r['source_id']).select_one('.content')
 same=norm(before)==norm(after)
 # Navigation page numerals are historical; other body text is identical.
 row={'source_page':r['source_page'],'id':r['source_id'],'document':r['document'],'identical_body_text':same}
 for kind in ['table','svg','img']:
  row[kind+'_counts']=[len(before.select(kind)),len(after.select(kind))]
  if row[kind+'_counts'][0]!=row[kind+'_counts'][1]:report['issues'].append([r['source_id'],kind,'count changed'])
 for kind in ['svg','img']:
  same_assets=[str(x) for x in before.select(kind)]==[str(x) for x in after.select(kind)]
  row[kind+'_unchanged']=same_assets
  if not same_assets:report['issues'].append([r['source_id'],kind,'asset changed'])
 if not same:report['issues'].append([r['source_id'],'body text changed'])
 report['source_coverage'].append(row)

for k,soup in docs.items():
 meta=manifest['documents'][k];path=OUT/(meta['file']+'.pdf');pdf=pymupdf.open(path)
 portable=0
 for page in pdf:
  for link in page.get_links():
   if not link.get('file'):continue
   url=urlsplit(unquote(link['file']));target=Path(url.path)
   if not target.is_absolute():
    if target.suffix=='.pdf' or link['kind']!=pymupdf.LINK_GOTOR:continue
    target=OUT/target
   rel=target.relative_to(OUT);companion=target.with_suffix('.pdf')
   if target.parent==OUT and target.suffix=='.html' and companion.is_file():
    dest=0
    if url.fragment:
     tree=read_soup(target);found=tree.find(id=unquote(url.fragment))
     if found:
      section=found if 'page' in found.get('class',[]) else found.find_parent('section',class_='page')
      source_pages=tree.select('main#document > section.page')
      if section in source_pages:dest=source_pages.index(section)
    link.update(kind=pymupdf.LINK_GOTOR,file=companion.relative_to(OUT).as_posix(),page=dest,to=pymupdf.Point(0,0),zoom=0)
   elif target.suffix!='.pdf':
    link.update(kind=pymupdf.LINK_URI,uri=rel.as_posix()+('#'+url.fragment if url.fragment else ''))
   else:link['file']=rel.as_posix()+('#'+url.fragment if url.fragment else '')
   page.update_link(link);portable+=1
 if portable:
  temp=path.with_suffix('.portable.pdf');pdf.save(temp,garbage=4,deflate=True);pdf.close();temp.replace(path);pdf=pymupdf.open(path)
 pages=soup.select('main#document > section.page'); issues=[];links=[]
 if pages[0].get('id')!=k+'-cover' or pages[1].get('id')!='suite-contents':issues.append('Cover / contents order incorrect')
 if len(soup.select('.suite-cover'))!=1 or len(soup.select('.suite-toc'))!=1:issues.append('Expected one cover and one contents page')
 if soup.select('.suite-toolbar'):issues.append('Unwanted navigation toolbar')
 for image in soup.select('img[src],source[src],image[href],image[xlink\\:href]'):
  reference=image.get('src') or image.get('href') or image.get('xlink:href') or ''
  if not reference.startswith('data:image/'):issues.append('Rendered image is not embedded: '+reference)
 embedded_count=sum(1 for image in soup.select('img[src],source[src],image[href],image[xlink\\:href]') if (image.get('src') or image.get('href') or image.get('xlink:href') or '').startswith('data:image/'))
 expected_embedded=manifest.get('embedded_images',{}).get(k,{}).get('count',0)
 if embedded_count!=expected_embedded:issues.append(['Embedded image count differs',embedded_count,expected_embedded])
 if len(pdf)!=len(pages):issues.append('HTML/PDF count differs')
 for a in soup.select('a[href]'):
  h=unquote(a['href'])
  if re.match(r'^(?:https?:|mailto:|javascript:|data:)',h):continue
  f,sep,anchor=h.partition('#');target=OUT/f if f else OUT/(meta['file']+'.html')
  if not target.exists():issues.append('Missing link '+h);continue
  if anchor and target.suffix=='.html':
   target_soup=soup if not f else read_soup(target)
   if not target_soup.find(id=anchor):issues.append('Missing cross-document anchor '+h)
 for i,page in enumerate(pdf):
  expected_size=(841.89,595.276) if pages[i].get('id') in meta.get('landscape_pages',[]) else (595.276,841.89)
  if any(abs(actual-expected)>1 for actual,expected in zip((page.rect.width,page.rect.height),expected_size)):issues.append([i+1,'incorrect A4 orientation'])
  text=page.get_text()
  if len(text.strip())<60:issues.append([i+1,'no substantial extractable text'])
  number=pages[i].select_one('.page-number')
  if not number:issues.append([i+1,'page-number placeholder missing'])
  elif number.get_text(' ',strip=True)!=f'Page {i+1} of {len(pdf)}':issues.append([i+1,'HTML page number incorrect'])
  elif f'Page {i+1} of {len(pdf)}' not in text:issues.append([i+1,'PDF page number missing'])
  for b in page.get_text('blocks'):
   if b[0]<-1 or b[1]<-1 or b[2]>page.rect.width+1 or b[3]>page.rect.height+1:issues.append([i+1,'text outside page',b[:4]])
  for link in page.get_links():
   uri=link.get('uri','')
   if uri and not re.match(r'^(?:https?:|mailto:|data:)',uri):
    url=urlsplit(unquote(uri));target=OUT/url.path
    if url.scheme or Path(url.path).is_absolute():issues.append([i+1,'nonportable reference URI',uri])
    if not target.exists():issues.append([i+1,'missing reference URI',uri])
    elif url.fragment and target.suffix=='.html' and not read_soup(target).find(id=url.fragment):issues.append([i+1,'missing reference anchor',uri])
   if link.get('file'):
    target=Path(urlsplit(unquote(link['file'])).path)
    if target.is_absolute():issues.append([i+1,'nonportable PDF link'])
    if not (OUT/target).exists():issues.append([i+1,'missing PDF companion',str(target)])
    if link['kind']==pymupdf.LINK_GOTOR:
     other=pymupdf.open(OUT/target)
     if not 0<=link.get('page',-1)<len(other):issues.append([i+1,'invalid companion page'])
     other.close()
 # All-page contact sheets preserve a visual record; detailed previews are selected below.
 for start in range(0,len(pdf),12):
  sheet=Image.new('RGB',(1480,1620),'#dce6eb');draw=ImageDraw.Draw(sheet)
  for j in range(12):
   n=start+j
   if n>=len(pdf):break
   pm=pdf[n].get_pixmap(matrix=pymupdf.Matrix(.55,.55),alpha=False)
   im=Image.frombytes('RGB',[pm.width,pm.height],pm.samples);im.thumbnail((350,495))
   x=(j%4)*370+10;y=(j//4)*540+28;sheet.paste(im,(x,y));draw.text((x,y-18),f'{k} PAGE {n+1}',fill='#103f59')
  sheet.save(REVIEW/f'{k}-contact-{start//12+1:02}.jpg',quality=90)
 selected=[i for i,pg in enumerate(pages) if pg.get('id') in ['PRD-01','PRD-04','PRD-05','BRD-02','BRD-03','BRD-04','SAD-DIAGRAM','baseline-9','lifecycle-execution-handoff','TDD-DB3','TDD-API1','baseline-30','baseline-58']]
 for i in selected:pdf[i].get_pixmap(matrix=pymupdf.Matrix(1.4,1.4)).save(REVIEW/f'{k}-detail-{i+1:03}.png')
 report['documents'][k]={'pages':len(pdf),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'issues':issues,'portable_links_rewritten':portable,'embedded_images':embedded_count,'contact_sheets':(len(pdf)+11)//12}
 report['issues'] += [[k,x] for x in issues]

# Resolve register destinations by anchor; the TDD keeps libraries in its appendix.
tdd_pages=docs['TDD'].select('main#document > section.page')
for anchor in ['TDD-LIB1','TDD-FE1','TDD-CLI1']:
 if sum(page.get('id')==anchor for page in tdd_pages)!=1:report['issues'].append(['TDD','Missing or repeated register anchor',anchor])
sad_pdf=pymupdf.open(OUT/(manifest['documents']['SAD']['file']+'.pdf'))
for page_index,section in enumerate(docs['SAD'].select('main#document > section.page')):
 for a in section.select('a[href^="04_AIAE_Technical_Details.html#"]'):
  anchor=a['href'].split('#',1)[1];target=docs['TDD'].find(id=anchor)
  target_page=target if 'page' in target.get('class',[]) else target.find_parent('section',class_='page')
  expected=tdd_pages.index(target_page)
  if not any(x.get('file')=='04_AIAE_Technical_Details.pdf' and x.get('page')==expected for x in sad_pdf[page_index].get_links()):report['issues'].append(['SAD','Stale TDD PDF destination',anchor,expected+1])
sad_pdf.close()
if docs['TDD'].select('.retained-page'):report['issues'].append(['TDD','Historical scope must remain in the reference archive'])
api_inventory=json.loads((OUT/'references/AIAE_API_Inventory.json').read_text())['routes']
if len(api_inventory)!=manifest['route_count']:report['issues'].append(['TDD','API reference count differs from source inventory'])
for field,reference,excluded in [('libraries','AIAE_Backend_Library_Reference.json',set()),('libraries','AIAE_Frontend_Library_Reference.json',{'FE-R17','FE-R18'}),('tools','AIAE_CLI_Tool_Reference.json',set())]:
 for row in json.loads((OUT/'references'/reference).read_text())[field]:
  if row['id'] not in excluded and not re.search(r'\b'+re.escape(row['id'])+r'\b',docs['TDD'].get_text(' ',strip=True)):report['issues'].append(['TDD','Missing register item',row['id']])

stage_numbers=[int(x['data-metlife-stage']) for x in docs['PRD'].select('[data-metlife-stage]')]
feature_names=[x['data-feature'] for x in docs['PRD'].select('[data-feature]')]
if stage_numbers!=list(range(1,12)):report['issues'].append(['MetLife stage sequence',stage_numbers])
if len(feature_names)!=len(set(feature_names)):report['issues'].append('Repeated product feature')
if len(feature_names)!=manifest['feature_count']:report['issues'].append('Feature rows differ from catalogue')
if docs['PRD'].select('main#document > section.page')[2].get('id')!='PRD-summary':report['issues'].append('Executive summary must follow contents')
labels=Counter(x['data-origin'] for x in docs['PRD'].select('[data-feature]'))
report['product_features']={'count':sum(labels.values()),'labels':dict(labels),'comparison_rows':manifest['comparison_rows'],'metlife_stages':len(stage_numbers),'unique_features':len(set(feature_names))}
if dict(labels)!=manifest['feature_labels']:report['issues'].append(['Product feature label counts differ',dict(labels)])
if set(labels)!={'Planned','New'}:report['issues'].append(['Unexpected product feature label',dict(labels)])
if sum(labels.values())!=manifest['feature_count']:report['issues'].append('Product feature count differs')
alltext=source.get_text(' ',strip=True)
# Historical role profiles are preserved in the byte-checked source archive, not current scope.
profiles=source.select('.agent-name')
steps=source.select('.agent-steps li')
guide=OUT/'references/original_blueprint/AIAE_Agent_Guardrails_and_Evaluation_Guide.html'
ids=set(re.findall(r'\b(?:D[1-6]|\d{2})-[REJ]\d{2}\b',guide.read_text()))
report['preservation_counts']={'source_pages':len(report['source_coverage']),'main_document_source_pages':sum(r['document']!='REF' for r in report['source_coverage']),'identical_source_bodies':sum(r['identical_body_text'] for r in report['source_coverage']),'agent_profiles':len(profiles),'agent_steps':len(steps),'evaluator_ids':len(ids),'guardrails':sum(f'G{i:02}' in alltext for i in range(1,20)),'recovery_control_ids':sum(f'R{i:02}' in alltext for i in range(1,9))}
for count,expected in [('source_pages',151),('identical_source_bodies',151),('agent_profiles',28),('agent_steps',112),('evaluator_ids',317),('guardrails',19),('recovery_control_ids',8)]:
 if report['preservation_counts'][count]!=expected:report['issues'].append([count,'expected',expected,'actual',report['preservation_counts'][count]])
report['preservation_basis']='Historical source archive; main documents contain current-scope guidance. Agent/evaluator/control counts describe preserved reference material, not active features.'
report['source_integrity']=[]
for path in (OUT/'references/original_blueprint').rglob('*'):
 if not path.is_file():continue
 relative=path.relative_to(OUT/'references/original_blueprint');original=ROOT/'docs/aiae/blueprint/V0.1'/relative
 same=hashlib.sha256(path.read_bytes()).digest()==hashlib.sha256(original.read_bytes()).digest()
 report['source_integrity'].append({'file':str(relative),'unchanged':same})
 if not same:report['issues'].append(['source changed',str(relative)])
# Validate current implementation supplement and typed design register.
implementation=json.loads((OUT/'references/AIAE_Implementation_Register.json').read_text())
for field,prefix,count,removed in [('dependencies','DEP-',21,{'DEP-19'}),('decisions','TD-',18,{'TD-17'}),('checks','V-',22,{'V-18'})]:
 actual=[r['id'] for r in implementation[field]]
 if len(actual)!=count-len(removed) or set(actual)!=({prefix+f'{i:02}' for i in range(1,count+1)}-removed):report['issues'].append(['implementation register',field,'IDs/count mismatch'])
 for row in implementation[field]:
  if not docs['TDD'].find(id=row['section']):report['issues'].append(['implementation register','missing section',row['section']])
if {r['source_page'] for r in implementation['blueprint_coverage']}!=set(range(1,152)):report['issues'].append(['implementation register','source coverage incomplete'])
for attribute,expected in [('data-decision-id',{f'TD-{i:02}' for i in range(1,19)}-{'TD-17'}),('data-check-id',{f'V-{i:02}' for i in range(1,23)}-{'V-18'}),('data-agent-id',{f'{i:02}' for i in range(1,29)}-{'08','10','27','28'}),('data-scenario-id',{f'S{i}' for i in range(1,7)})]:
 values=[x[attribute] for x in docs['TDD'].select('['+attribute+']')]
 if set(values)!=expected or len(values)!=len(expected):report['issues'].append(['TDD','Consolidated register missing or repeated entries',attribute])
for card in docs['TDD'].select('.tech-flow-card'):
 if len(card.select('.tech-flow-sequence > li'))!=4:report['issues'].append(['TDD','Incomplete agent/scenario flow',card.get('data-agent-id',card.get('data-scenario-id'))])
 if card.select('a'):report['issues'].append(['TDD','Agent/scenario flow must be self-contained'])
for heading in docs['TDD'].select('h1,h2'):
 if any(x in heading.get_text() for x in ['Strict technical assessment','Blueprint coverage','Monitoring, alerts and incident handling']):report['issues'].append(['TDD','Removed editorial page still present'])
if not docs['TDD'].find(id='TDD-PENDING'):report['issues'].append(['TDD','Missing pending handover summary'])
for row in implementation['blueprint_coverage']:
 if not docs['TDD'].find(id=row['technical_section']):report['issues'].append(['implementation register','Missing coverage destination',row['technical_section']])
reader_text=docs['TDD'].get_text(' ',strip=True)
if 'Development has not started.' not in reader_text:report['issues'].append(['TDD','Missing pre-development status'])
if re.search(r'\bquestions?\b',reader_text,re.I):report['issues'].append(['TDD','Question wording remains in reader text'])
for obsolete in ['Code baseline and remaining work','Observed in code','Observed:','current code limits','Present in source','listed in a manifest','Already imported','pyproject.toml pins']:
 if obsolete.lower() in reader_text.lower():report['issues'].append(['TDD','Obsolete implementation claim',obsolete])
if implementation.get('development_status')!='Not started' or implementation.get('code_evidence'):report['issues'].append(['TDD','Implementation register must reflect pre-development status'])
if re.search(r'\b(?:TD|DEP|V|A)-\d{2}\b',docs['TDD'].get_text()):report['issues'].append(['TDD','Internal reference codes visible in reader text'])
if 'Source basis:' in docs['TDD'].get_text() or 'Read interface' in docs['TDD'].get_text():report['issues'].append(['TDD','Unwanted source or endpoint detail'])
if docs['TDD'].select('.pf a,.pf span:not(.page-number)'):report['issues'].append(['TDD','Unwanted footer navigation'])
for anchor in ['TDD-MILESTONES','TDD-GANTT']:
 if '31 December 2026' not in docs['TDD'].find(id=anchor).get_text(' ',strip=True):report['issues'].append(['TDD','Missing handover date',anchor])
for row in implementation['code_evidence']:
 if hashlib.sha256((ROOT/row['path']).read_bytes()).hexdigest()!=row['sha256']:report['issues'].append(['implementation register','stale code evidence',row['path']])
# No copied substantial paragraph/table-cell explanations from Solution Architecture.
sad_blocks={re.sub(r'\s+',' ',x.get_text(' ',strip=True)) for x in docs['SAD'].select('.content p,.content td')}
duplicated=[]
for x in docs['TDD'].select('.content p,.content td'):
 text=re.sub(r'\s+',' ',x.get_text(' ',strip=True))
 if len(text.split())>=20 and text in sad_blocks:duplicated.append(text)
if duplicated:report['issues'].append(['TDD','Substantial copied SAD prose',duplicated])
for name in ['AIAE_Blueprint_Implementation_Update.html','references/AIAE_Implementation_Register.html']:
 path=OUT/name;tree=read_soup(path)
 ids=[x['id'] for x in tree.select('[id]')]
 if len(ids)!=len(set(ids)):report['issues'].append([name,'duplicate IDs'])
 for a in tree.select('a[href]'):
  href=a['href']
  if re.match(r'^(https?:|mailto:)',href):continue
  target_file,_,anchor=href.partition('#');target=(path.parent/target_file).resolve() if target_file else path
  if not target.exists():report['issues'].append([name,'missing target',href])
  elif anchor and target.suffix=='.html' and not read_soup(target).find(id=anchor):report['issues'].append([name,'missing anchor',href])
# Keep Blueprint supplement PDF links portable and resolve TDD chapter destinations.
update_path=OUT/'AIAE_Blueprint_Implementation_Update.pdf'
update_pdf=pymupdf.open(update_path);rewritten=0
for page in update_pdf:
 for link in page.get_links():
  if not link.get('file'):continue
  url=urlsplit(unquote(link['file']));target=Path(url.path)
  if not target.is_absolute():continue
  relative=target.relative_to(OUT);companion=target.with_suffix('.pdf')
  if target.suffix=='.html' and companion.is_file():
   dest=0
   if url.fragment:
    tree=read_soup(target);node=tree.find(id=url.fragment)
    if node:
     section=node if 'page' in node.get('class',[]) else node.find_parent('section',class_='page')
     if section:dest=tree.select('section.page').index(section)
   link.update(kind=pymupdf.LINK_GOTOR,file=companion.relative_to(OUT).as_posix(),page=dest,to=pymupdf.Point(0,0),zoom=0)
  else:link.update(kind=pymupdf.LINK_URI,uri=relative.as_posix()+('#'+url.fragment if url.fragment else ''))
  page.update_link(link);rewritten+=1
if rewritten:
 temp=update_path.with_suffix('.portable.pdf');update_pdf.save(temp,garbage=4,deflate=True);update_pdf.close();temp.replace(update_path);update_pdf=pymupdf.open(update_path)
if len(update_pdf)!=1:report['issues'].append(['Legacy Blueprint entry point','Expected one navigation page',len(update_pdf)])
for i,page in enumerate(update_pdf):
 if page.rect.width>page.rect.height:report['issues'].append(['Blueprint update',i+1,'Unexpected landscape'])
 for block in page.get_text('blocks'):
  if block[0]<-1 or block[1]<-1 or block[2]>page.rect.width+1 or block[3]>page.rect.height+1:report['issues'].append(['Blueprint update',i+1,'text outside page'])
report['technical_completion_review']={'tdd_pages':len(tdd_pages),'blueprint_update_pages':len(update_pdf),'proposed_decisions':17,'open_dependencies':20,'verification_specs':21,'historical_sections_dispositioned':151,'substantial_copied_SAD_blocks':len(duplicated),'runtime_verification':'Not performed','agent_flows':24,'worked_scenarios':6,'editorial_assessment_removed':True}
update_pdf.close()

(OUT/'validation_report.json').write_text(json.dumps(report,indent=2))
print(json.dumps({'counts':report['preservation_counts'],'pdf_pages':{k:v['pages'] for k,v in report['documents'].items()},'issues':report['issues']},indent=2))
