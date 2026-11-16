"""Apply reviewed wording and continue to build the master separately."""
from copy import deepcopy
from pathlib import Path
import json,shutil,tempfile
from bs4 import BeautifulSoup
from document_consistency import VERSIONS,PATCHES,FULL_PAGES,CONTINUATIONS,revise_body,AUDIT
OUT=Path(__file__).resolve().parents[1]

def main():
 backup=Path(tempfile.mkdtemp(prefix='aiae-before-consistency-'))
 names=['01_AIAE_Product_Requirements','02_AIAE_Business_Requirements','03_AIAE_Solution_Architecture','04_AIAE_Technical_Details','AIAE_Master_Sign_Off','AIAE_Out_of_Scope','AIAE_Infrastructure_Requirements']
 for path in OUT.iterdir():
  if path.is_file() and path.suffix in {'.html','.pdf','.json'}:shutil.copy2(path,backup/path.name)
 for name in names:
  if name=='AIAE_Master_Sign_Off':continue
  path=OUT/(name+'.html');soup=BeautifulSoup(path.read_text(),'html.parser')
  for page in soup.select('main>.page'):
   id=page['id'];content=page.select_one('.content')
   if id in FULL_PAGES:
    title,html=FULL_PAGES[id];content.clear()
    heading=soup.new_tag('h1');heading.string=title;content.append(heading);content.append(BeautifulSoup(html,'html.parser'))
   if id in PATCHES or id in CONTINUATIONS or id=='PRD-status':content.replace_with(BeautifulSoup(revise_body(id,str(content)),'html.parser'))
  if name[:2] in ['01','02','03','04']:
   kind={'01':'PRD','02':'BRD','03':'SAD','04':'TDD'}[name[:2]]
   soup.find(id=kind+'-cover').select('.publication-meta b')[0].string=VERSIONS[kind]
   soup.title.string=soup.title.string.rsplit('· V',1)[0]+'· V'+VERSIONS[kind]
   for label in soup.select('.pf>span:not(.page-number)'):label.string=kind+' · V'+VERSIONS[kind]
  if name=='AIAE_Out_of_Scope':
   for label in soup.select('.pf>span:not(.page-number)'):label.string='Scope · V'+VERSIONS['PRD']
  path.write_text(str(soup))
 manifest=json.loads((OUT/'source_manifest.json').read_text())
 for kind,version in VERSIONS.items():manifest['documents'][kind]['version']=version
 manifest['platform_requirements']['version']=VERSIONS['PRD']
 manifest['business_requirements_scope']['version']=VERSIONS['BRD']
 manifest['poc_design_alignment']['version']=VERSIONS['SAD']
 manifest['document_consistency']=AUDIT
 (OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
 (OUT/'AIAE_Consistency_Review.json').write_text(json.dumps(AUDIT,indent=2,ensure_ascii=False))
 print('Updated wording and document versions. Snapshot:',backup)
if __name__=='__main__':main()
