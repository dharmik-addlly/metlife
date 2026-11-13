"""Check the reconciled scope, canonical registers and editorial preservation."""
from collections import defaultdict
from pathlib import Path
import json
from bs4 import BeautifulSoup
from document_consistency import AUDIT, OMITTED, VERSIONS
OUT=Path(__file__).resolve().parents[1]

def read(name):return BeautifulSoup((OUT/name).read_text(),'html.parser')
def text(node):return ' '.join(node.get_text(' ',strip=True).split())

def verify():
 master=read('AIAE_Master_Sign_Off.html');checks={}
 checks['single_scope_register']=len(master.select('[data-scope-feature="Chatbots and conversational AI"]'))==1 and master.find(id='PRD-scope') is None
 checks['single_operating_profile']=master.find(id='SAD-LIMITS') is None and master.find(id='TDD-PROFILE') is not None
 manifest=json.loads((OUT/'source_manifest.json').read_text())
 checks['part_versions']=all(manifest['documents'][kind]['version']==version for kind,version in VERSIONS.items())
 # Every omitted page must have identical unique content in its canonical copy.
 for kind,aliases in OMITTED.items():
  source=read(manifest['documents'][kind]['file']+'.html')
  for old,canonical in aliases.items():
   checks['preserved_'+old]=text(source.find(id=old).select_one('.content'))==text(master.find(id=canonical).select_one('.content'))
 duplicates=defaultdict(list)
 for page in master.select('main>.page'):
  for paragraph in page.select('.content p'):
   value=text(paragraph)
   if len(value)>150:duplicates[value].append(page['id'])
 repeated=[{'pages':ids,'text':value} for value,ids in duplicates.items() if len(set(ids))>1]
 checks['no_repeated_long_paragraphs']=not repeated
 prohibited=['No live POC inference.','Each build or generated-POC execution uses a dedicated AKS Job','Writable storage is removed after evidence upload.','Delete working volumes, short-lived credentials','AIAE records actual consumption against that baseline','Local accounts are approved only','Core and Light identify the approved MetIQ model route','QA, UAT, all remaining testing','Additional markets require separate scope.']
 document_text=text(master)
 checks['stale_conflicting_wording_removed']=not any(value in document_text for value in prohibited)
 required={
  'TDD-SANDBOX':['reviewer-facing POC','owner approval','persistent volumes','review window'],
  'TDD-COST-CONTROL':['MetLife performs budgeting','exports technical consumption','timesheet'],
  'TDD-EVALUATION':['blocked/not_run to untested'],
  'TDD-DELIVERY-ADAPTERS':['Sandbox CI/CD is required','optional automations off'],
  'TDD-SUPPORT':['independent use','expiry alone'],
  'OOS-PRD-scope':['Approved platform-service APIs remain permitted','No live scoring or propensity API calls'],
 }
 for id,phrases in required.items():
  actual=text(master.find(id=id)).casefold();checks[id+'_boundaries']=all(value.casefold() in actual for value in phrases)
 checks['unique_page_content']=len({text(page.select_one('.content')) for page in master.select('main>.page')})==len(master.select('main>.page'))
 report={**AUDIT,'verification':{'checks':checks,'repeated_paragraphs':repeated,'master_pages':len(master.select('main>.page')),'review_limit':'Automated checks cover recorded conflict patterns, preserved canonical content, versions and duplicate paragraphs; scope and ownership wording also received manual review.'}}
 (OUT/'AIAE_Consistency_Review.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 failures=[key for key,passed in checks.items() if not passed]
 print(json.dumps({'checks':len(checks),'failures':failures,'repeated_paragraphs':repeated,'pages':report['verification']['master_pages']},indent=2))
 if failures:raise SystemExit(1)
if __name__=='__main__':verify()
