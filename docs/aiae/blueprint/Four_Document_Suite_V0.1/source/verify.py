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
   if not target.is_absolute():continue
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
   elif target.suffix=='.html':
    link.update(kind=pymupdf.LINK_URI,uri=rel.as_posix()+('#'+url.fragment if url.fragment else ''))
   else:link['file']=rel.as_posix()+('#'+url.fragment if url.fragment else '')
   page.update_link(link);portable+=1
 if portable:
  temp=path.with_suffix('.portable.pdf');pdf.save(temp,garbage=4,deflate=True);pdf.close();temp.replace(path);pdf=pymupdf.open(path)
 pages=soup.select('main#document > section.page'); issues=[];links=[]
 if pages[0].get('id')!=k+'-cover' or pages[1].get('id')!='suite-contents':issues.append('Cover / contents order incorrect')
 if len(soup.select('.suite-cover'))!=1 or len(soup.select('.suite-toc'))!=1:issues.append('Expected one cover and one contents page')
 if soup.select('.suite-toolbar'):issues.append('Unwanted navigation toolbar')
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
  if abs(page.rect.width-595.276)>1 or abs(page.rect.height-841.89)>1:issues.append([i+1,'not A4'])
  text=page.get_text()
  if len(text.strip())<60:issues.append([i+1,'no substantial extractable text'])
  if pages[i].select_one('.page-number') and f'Page {i+1} of {len(pdf)}' not in text:issues.append([i+1,'footer missing'])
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
 selected=[i for i,pg in enumerate(pages) if pg.get('id') in ['PRD-01','PRD-04','PRD-05','BRD-02','BRD-03','BRD-04','SAD-03','baseline-9','lifecycle-execution-handoff','TDD-DB3','TDD-API1','baseline-30','baseline-58']]
 for i in selected:pdf[i].get_pixmap(matrix=pymupdf.Matrix(1.4,1.4)).save(REVIEW/f'{k}-detail-{i+1:03}.png')
 report['documents'][k]={'pages':len(pdf),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'issues':issues,'portable_links_rewritten':portable,'contact_sheets':(len(pdf)+11)//12}
 report['issues'] += [[k,x] for x in issues]

stage_numbers=[int(x['data-metlife-stage']) for x in docs['PRD'].select('[data-metlife-stage]')]
feature_names=[x['data-feature'] for x in docs['PRD'].select('[data-feature]')]
if stage_numbers!=list(range(1,12)):report['issues'].append(['MetLife stage sequence',stage_numbers])
if len(feature_names)!=len(set(feature_names)):report['issues'].append('Repeated product feature')
if len(feature_names)!=manifest['feature_count']:report['issues'].append('Feature rows differ from catalogue')
if docs['PRD'].select('main#document > section.page')[2].get('id')!='PRD-summary':report['issues'].append('Executive summary must follow contents')
labels=Counter(x.get_text(strip=True) for x in docs['PRD'].select('.feature-label'))
report['product_features']={'count':sum(labels.values()),'labels':dict(labels),'comparison_rows':manifest['comparison_rows'],'metlife_stages':len(stage_numbers),'unique_features':len(set(feature_names))}
if dict(labels)!=manifest['feature_labels']:report['issues'].append(['Product feature label counts differ',dict(labels)])
if set(labels)!={'Planned','New'}:report['issues'].append(['Unexpected product feature label',dict(labels)])
if sum(labels.values())!=manifest['feature_count']:report['issues'].append('Product feature count differs')
alltext=' '.join(s.get_text(' ',strip=True) for s in docs.values())
profiles=[x for s in docs.values() for x in s.select('.agent-name')]
steps=[x for s in docs.values() for x in s.select('.agent-steps li')]
guide=OUT/'references/original_blueprint/AIAE_Agent_Guardrails_and_Evaluation_Guide.html'
ids=set(re.findall(r'\b(?:D[1-6]|\d{2})-[REJ]\d{2}\b',guide.read_text()))
report['preservation_counts']={'source_pages':len(report['source_coverage']),'main_document_source_pages':sum(r['document']!='REF' for r in report['source_coverage']),'identical_source_bodies':sum(r['identical_body_text'] for r in report['source_coverage']),'agent_profiles':len(profiles),'agent_steps':len(steps),'evaluator_ids':len(ids),'guardrails':sum(f'G{i:02}' in alltext for i in range(1,20)),'recovery_control_ids':sum(f'R{i:02}' in alltext for i in range(1,9))}
for count,expected in [('source_pages',151),('identical_source_bodies',151),('agent_profiles',28),('agent_steps',112),('evaluator_ids',317),('guardrails',19),('recovery_control_ids',8)]:
 if report['preservation_counts'][count]!=expected:report['issues'].append([count,'expected',expected,'actual',report['preservation_counts'][count]])
report['source_integrity']=[]
for path in (OUT/'references/original_blueprint').rglob('*'):
 if not path.is_file():continue
 relative=path.relative_to(OUT/'references/original_blueprint');original=ROOT/'docs/aiae/blueprint/V0.1'/relative
 same=hashlib.sha256(path.read_bytes()).digest()==hashlib.sha256(original.read_bytes()).digest()
 report['source_integrity'].append({'file':str(relative),'unchanged':same})
 if not same:report['issues'].append(['source changed',str(relative)])
(OUT/'validation_report.json').write_text(json.dumps(report,indent=2))
print(json.dumps({'counts':report['preservation_counts'],'pdf_pages':{k:v['pages'] for k,v in report['documents'].items()},'issues':report['issues']},indent=2))
