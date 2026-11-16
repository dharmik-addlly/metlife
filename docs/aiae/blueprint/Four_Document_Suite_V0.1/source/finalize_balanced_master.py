"""Finish the measured master layout and synchronize its standalone documents.

Run master_layout_balance.cjs, then master_content_flow.cjs, then this file.
The master is the layout authority; do not rebuild it from historic suite sources.
"""
from pathlib import Path
from copy import deepcopy
from bs4 import BeautifulSoup
from master_contents import update_contents_numbers, page_number_map
from refine_solution_architecture import export_standalone as export_architecture
from refine_technical_design import export_standalone as export_technical
from sync_product_requirements import sync_product_requirements
ROOT=Path(__file__).resolve().parent.parent

def finish():
    path=ROOT/'AIAE_Master_Sign_Off.html';soup=BeautifulSoup(path.read_text(),'html.parser')
    # Product decision: omit the platform-requirement traceability register.
    # Its current two pages replace the former five-page version.
    removed_ids={'TDD-VERIFICATION-1','TDD-VERIFICATION-2'} | {f'TDD-TRACE-PLATFORM-{n}' for n in range(1,6)}
    for page in list(soup.select('main > section.page')):
        if page.get('id') in removed_ids:page.decompose()
    for pid in ['INFRA-AIAE','INFRA-POC']:
        p=soup.find(id=pid)
        for cols in p.select('colgroup'):cols.decompose()
    # Exclusion cards repeat the same labels and use uneven heights. Present
    # their unchanged content in a stable feature/boundary table instead.
    for pid in ['OOS-PRD-platform-scope','OOS-PRD-business-scope']:
        p=soup.find(id=pid);grid=p.select_one('.scope-business-grid')
        if not grid:continue
        table=soup.new_tag('table',attrs={'class':'suite-table layout-exclusions-table'})
        header=BeautifulSoup('<thead><tr><th>Feature</th><th>Exclusion and delivery boundary</th></tr></thead>','html.parser').thead
        table.append(header);body=soup.new_tag('tbody');table.append(body)
        for card in grid.find_all('article',recursive=False):
            row=soup.new_tag('tr',attrs={k:v for k,v in card.attrs.items() if k.startswith('data-')});name=soup.new_tag('th',scope='row');value=soup.new_tag('td')
            heading=card.find(['h2','h3']);name.append(heading.get_text(' ',strip=True));heading.decompose()
            label=card.find('span',recursive=False)
            if label:small=soup.new_tag('small');small.string=label.get_text(' ',strip=True);name.append(soup.new_tag('br'));name.append(small);label.decompose()
            for child in list(card.contents):value.append(child.extract())
            row.append(name);row.append(value);body.append(row)
        grid.replace_with(table)
    def continuation(source, ident, title):
        page=deepcopy(source);page['id']=ident
        for node in page.select('[id]'):node.attrs.pop('id',None)
        content=page.select_one('.content');content.clear()
        kicker=source.select_one('.blueprint-page-kicker')
        if kicker:content.append(deepcopy(kicker))
        h=soup.new_tag('h1');h.string=title;content.append(h)
        source.insert_after(page)
        return page
    infra=soup.find(id='INFRA-AIAE')
    if soup.find(id='INFRA-OPERATING') is None:
        page=continuation(infra,'INFRA-OPERATING','AI services, code and delivery')
        original=infra.select_one('table');table=deepcopy(original)
        for tb in table.select('tbody'):tb.decompose()
        for tb in list(original.select('tbody'))[2:]:table.append(tb.extract())
        page.select_one('.content').append(table)
        for item in list(original.find_next_siblings()):page.select_one('.content').append(item.extract())
    poc=soup.find(id='INFRA-POC')
    if soup.find(id='INFRA-MODELS') is None:
        page=continuation(poc,'INFRA-MODELS','MetIQ models and provisioning decisions')
        heading=poc.select('.blueprint-section-heading')[1]
        for item in [heading]+list(heading.find_next_siblings()):page.select_one('.content').append(item.extract())
        poc.h1.string='Generated POC infrastructure'
    scope=soup.find(id='OOS-PRD-platform-scope')
    if soup.find(id='OOS-PLATFORM-BOUNDARIES') is None:
        page=continuation(scope,'OOS-PLATFORM-BOUNDARIES','Product removals and ownership boundaries')
        original=scope.select_one('table');table=deepcopy(original);table.tbody.clear()
        for row in list(original.tbody.find_all('tr',recursive=False))[3:]:table.tbody.append(row.extract())
        page.select_one('.content').append(table)
        for item in list(original.find_next_siblings()):page.select_one('.content').append(item.extract())
        scope.h1.string='Platform exclusions'
    # Add the new appendix topics to the embedded indexes.
    for cover_id, items in [('INFRA-appendix',[('INFRA-OPERATING','AI services, code and delivery'),('INFRA-MODELS','MetIQ models and provisioning decisions')]),('OOS-appendix',[('OOS-PLATFORM-BOUNDARIES','Product removals and ownership boundaries')])]:
        cover=soup.find(id=cover_id);nav=cover.select_one('nav');column=nav.select_one('.v24-toc-column') or nav
        for target,label in items:
            if nav.select_one(f'a[href="#{target}"]'):continue
            row=soup.new_tag('a',href='#'+target,attrs={'class':'v24-toc-row'})
            span=soup.new_tag('span',attrs={'class':'v24-toc-label'});span.string=label
            dots=soup.new_tag('span',attrs={'class':'v24-toc-dots','aria-hidden':'true'})
            ref=soup.new_tag('b',attrs={'class':'ref-page','data-target':target})
            row.extend([span,dots,ref]);column.append(row)
        # Order entries as they appear in the document.
        numbers=page_number_map(soup)
        for row in sorted(nav.select('a.v24-toc-row'),key=lambda a:numbers[a['href'][1:]]):column.append(row.extract())
        for row in nav.select('a[href="#INFRA-POC"] .v24-toc-label'):row.string='Generated POC infrastructure'
    for anchor in soup.select('.layout-section-anchor[id$="-contents"]'):anchor['data-custom-contents']='true'
    # Correct an existing doubled editorial word, without changing the schedule.
    for node in list(soup.find_all(string=lambda t:t and 'Planned Planned AIAE' in t)):
        node.replace_with(str(node).replace('Planned Planned AIAE','Planned AIAE'))
    from out_of_scope_tables import apply_out_of_scope_tables
    apply_out_of_scope_tables(soup)
    update_contents_numbers(soup)
    style=soup.find('style',id='master-layout-balance-style');style.string=Path(__file__).with_name('master_layout_balance.css').read_text()
    path.write_text(str(soup))
    export_architecture(soup);export_technical(soup);sync_product_requirements()
    for code,filename,title in [('1','02_AIAE_Business_Requirements.html','Business Requirements'),('A','AIAE_Infrastructure_Requirements.html','Infrastructure Requirements'),('B','AIAE_Out_of_Scope.html','Out-of-Scope Register')]:
        doc=BeautifulSoup('<!DOCTYPE html><html lang="en"><head></head><body><main id="document"></main></body></html>','html.parser')
        doc.head.replace_with(deepcopy(soup.head));doc.body.attrs=deepcopy(soup.body.attrs);doc.main.attrs=deepcopy(soup.main.attrs)
        doc.title.string='AIAE Lead Management POC · '+title+' · V0.2'
        for p in soup.select(f'main > section.page[data-part-code="{code}"]'):doc.main.append(deepcopy(p))
        for a in list(doc.select('a[href^="#"]')):
            if doc.find(id=a['href'][1:]) is None:a.unwrap()
        for p in list(doc.select('.v24-full-contents')):p.decompose()
        update_contents_numbers(doc);(ROOT/filename).write_text(str(doc))
    return len(soup.select('main > section.page'))
if __name__=='__main__':print('Published balanced master:',finish(),'pages')
