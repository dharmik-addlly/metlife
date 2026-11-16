"""Publish the standalone PRD from the current master, keeping one content source."""
from copy import deepcopy
from pathlib import Path
from bs4 import BeautifulSoup
from master_contents import page_number_map

ROOT=Path(__file__).resolve().parent.parent


def sync_product_requirements(master_path=ROOT/'AIAE_Master_Sign_Off.html',output_path=ROOT/'01_AIAE_Product_Requirements.html'):
    master=BeautifulSoup(master_path.read_text(),'html.parser')
    standalone=BeautifulSoup('<!DOCTYPE html><html lang="en"><head></head><body><main id="document"></main></body></html>','html.parser')
    standalone.head.replace_with(deepcopy(master.head))
    if standalone.title:standalone.title.string='AIAE Lead Management POC · Product Requirements · V0.2'
    standalone.body.attrs=deepcopy(master.body.attrs)
    standalone.main.attrs=deepcopy(master.main.attrs)
    for page in master.select('main > section.page[data-part-code="2"]'):
        copied=deepcopy(page);standalone.main.append(copied)
        if page['id']=='PRD-SCOPE-BOUNDARIES':
            decisions=deepcopy(master.find(id='OOS-PRD-removals'))
            decisions['data-part-code']='2';decisions['data-part-label']='Product Requirements'
            decisions['data-prd-group']='PRD-REGIONAL-PLATFORM';decisions['data-toc-detail']='true'
            header=decisions.select_one('.ph span')
            if header:header.string='Product Requirements · Decision records'
            kicker=decisions.select_one('.blueprint-page-kicker')
            if kicker:kicker.string='Product requirements / Product decisions'
            standalone.main.append(decisions)
    # Preserve earlier standalone bookmarks without repeating their sections.
    aliases={
        'suite-contents':'PRD-contents',
        'PRD-platform-scope':'PRD-SCOPE-BOUNDARIES',
        'PRD-scope':'PRD-SCOPE-BOUNDARIES',
        'PRD-business-scope':'PRD-SCOPE-EXCLUSIONS',
        'PRD-removals':'OOS-PRD-removals',
    }
    for alias,target in aliases.items():
        if standalone.find(id=alias) is None:
            marker=standalone.new_tag('span',attrs={'id':alias,'class':'ps-alias'})
            standalone.find(id=target).select_one('.content').append(marker)
    # Product requirements are complete here. Cross-part business/technical
    # references are either mapped to the local criterion or named as a source.
    for link in list(standalone.select('a[href^="#"]')):
        target=link['href'][1:]
        if target=='MASTER-contents':
            link['href']='#PRD-contents'
            if 'Blueprint contents' in link.get_text():link.string='PRD contents'
        elif target=='BRD-JAPAN-VALIDATION':
            link['href']='#PRD-SUCCESS';link.string='Validation criteria →'
        elif target=='OOS-PRD-business-scope':link['href']='#PRD-SCOPE-EXCLUSIONS'
        elif target=='TDD-PROFILE':link.replace_with('the agreed Technical Design profile')
    # A single local contents table; all values come from the exported order.
    pages=standalone.select('main > section.page')
    numbers=page_number_map(standalone)
    for i,page in enumerate(pages,1):
        page['data-page']=str(i)
        footer=page.select_one('.pf');footer.clear()
        span=standalone.new_tag('span',attrs={'class':'page-number'});span.string=f'Page {i} of {len(pages)}';footer.append(span)
    for ref in standalone.select('.ref-page'):ref.string=str(numbers[ref['data-target']])
    contents=standalone.find(id='PRD-contents')
    intro=contents.select_one('.v24-toc-intro')
    if intro:intro.string='Product Requirements'
    for note in list(contents.select('.v24-full-contents')):note.decompose()
    broken=[a['href'] for a in standalone.select('a[href^="#"]') if standalone.find(id=a['href'][1:]) is None]
    ids=[node['id'] for node in standalone.select('[id]')]
    if broken or len(ids)!=len(set(ids)):raise ValueError({'broken':broken,'duplicate_ids':len(ids)-len(set(ids))})
    output_path.write_text(str(standalone))
    counts=({'requirements':len(standalone.select('[data-requirement-id]'))} if standalone.select_one('[data-prd-redesign]')
            else {'feature_records':len(standalone.select('tr[data-feature]'))})
    return {'output':str(output_path),'pages':len(pages),**counts}


if __name__=='__main__':
    print(sync_product_requirements())
