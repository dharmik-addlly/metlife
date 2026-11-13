"""Check exact headings, ordered coverage, links and page numbers in both masters."""
from pathlib import Path
import json
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
results={}
for filename in ['AIAE_Master_Sign_Off.html','Final_V0.2/AIAE_Master_Blueprint_V0.2_Refined.html']:
    soup=BeautifulSoup((ROOT/filename).read_text(),'html.parser')
    if filename.startswith('Final_'):
        assert soup.find(id='MASTER-reading-guide'), 'Refined evidence guide must be retained'
        manifest=json.loads((ROOT/'Final_V0.2/review/Refinement_Manifest.json').read_text())
        source=BeautifulSoup((ROOT/'AIAE_Master_Sign_Off.html').read_text(),'html.parser')
        for original in source.select('main > section.page'):
            if original.get('data-master-contents') or original.get('data-part-contents'):continue
            target=manifest['removed_duplicate_sections'].get(original['id'],original['id'])
            assert soup.find(id=target), ('Missing original section', original['id'])
    pages=soup.select('main > section.page');numbers={p['id']:i+1 for i,p in enumerate(pages)}
    from master_contents import PARTS
    master_targets=[a['href'][1:] for a in soup.select('[data-master-contents="true"] .directory-entry')]
    assert master_targets==[p[0] for p in PARTS], master_targets
    assert len(soup.select('[data-master-contents="true"]'))==1
    targets=[];expected=[];current=None
    for p in pages:
        if p['id'] in master_targets:current=p['id'];continue
        if current is None:continue
        if p.get('data-part-contents'):
            local=[a['href'][1:] for a in p.select('.v24-toc-row')]
            assert all(soup.find(id=t).get('data-part-code')==p.get('data-part-code') for t in local)
            targets.extend(local)
        elif not p.get('data-continuation-of'):expected.append(p['id'])
    assert len(targets)==len(set(targets)), 'Duplicate contents entries'
    assert targets==expected, {'missing':set(expected)-set(targets),'unexpected':set(targets)-set(expected)}
    assert not soup.select('.v24-overview-links')
    for a in soup.select('.v24-toc-row'):
        node=soup.find(id=a['href'][1:]);title=node.select_one('h1').get_text(' ',strip=True)
        label=a.select_one('.v24-toc-label').get_text(' ',strip=True)
        assert label in (title,node.get('data-section','')+' · '+title), (label,title)
    for b in soup.select('.ref-page'):
        assert int(b.get_text())==numbers[b['data-target']]
    ids=[n['id'] for n in soup.select('[id]')]
    assert len(ids)==len(set(ids))
    assert all(soup.find(id=a['href'][1:]) for a in soup.select('a[href^="#"]'))
    assert all(p.select_one('.pf').get_text(' ',strip=True)==f'Page {i+1} of {len(pages)}' for i,p in enumerate(pages))
    results[filename]={'pages':len(pages),'contents_pages':len(soup.select('[data-master-contents="true"]')),'sections_indexed':len(targets),'exact_headings':True,'complete_ordered_coverage':True,'page_references_verified':len(soup.select('.ref-page')),'broken_links':0,'duplicate_ids':0}
backup=Path('/tmp/aiae-before-business-journey-20261112/AIAE_Master_Sign_Off.html')
if backup.exists():
    before=BeautifulSoup(backup.read_text(),'html.parser');after=BeautifulSoup((ROOT/'AIAE_Master_Sign_Off.html').read_text(),'html.parser');checked=[]
    for p in before.select('main > section.page'):
        if p.get('data-part-contents') or p.get('data-master-contents') or p['id'] in ('BRD-01','BRD-JAPAN-VALIDATION'):continue
        other=after.find(id=p['id']);assert other
        assert p.select_one('.content').get_text(' ',strip=True).replace('Appendix A · Agent technical matrix','Agent technical matrix')==other.select_one('.content').get_text(' ',strip=True),p['id']
        checked.append(p['id'])
    results['content_preservation']={'unchanged_requirement_and_reference_pages':len(checked),'allowed_changes':'Business overview redesigned with BRD-02 anchor retained; requested source note and two Japan validation closing passages removed'}
(ROOT/'AIAE_Contents_Validation.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results,indent=2))
