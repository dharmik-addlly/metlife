"""Use one readable two-column table system for the out-of-scope appendix."""
from pathlib import Path
from bs4 import BeautifulSoup
from copy import deepcopy
from html import escape

SOURCE=Path(__file__).resolve().parent

def fragment(value):return BeautifulSoup(value,'html.parser')

def apply_out_of_scope_tables(soup):
    pages=soup.select('main > section.page[data-part-code="B"]')
    if not pages:return
    titles={
      'OOS-PRD-platform-scope':'Platform exclusions',
      'OOS-PLATFORM-BOUNDARIES':'Product removals and responsibilities',
      'OOS-PRD-scope':'Data, integration and delivery boundaries',
      'OOS-PRD-scope-detail':'Application, model and improvement boundaries',
      'OOS-PRD-business-scope':'Business feature exclusions',
    }
    for page in pages:
        if page.get('data-oos-table-layout')=='true':continue
        pid=page['id'];content=page.select_one('.content')
        if pid=='OOS-appendix':continue
        page['data-oos-table-layout']='true';page.h1.string=titles[pid]
        for strip in list(content.select('.scope-strip')):strip.decompose()
        for table in content.select('table'):
            table['class']=['oos-register-table']
            for col in list(table.select('colgroup')):col.decompose()
            heads=table.select('thead th');heads[0].string='Item';heads[1].string='Exclusion and permitted boundary'
            for th in heads:th['scope']='col'
            for row in table.select('tbody > tr'):
                first,body=row.find_all(['th','td'],recursive=False)
                first.name='th';first['scope']='row'
                # Repeated status labels are implicit in the section heading.
                for label in list(first.select('small')):
                    row['data-original-scope-label']=label.get_text(' ',strip=True);label.decompose()
                for br in list(first.select('br')):br.decompose()
                for wrapper in list(body.select('div')):wrapper.unwrap()
                ps=body.find_all('p',recursive=False)
                if ps and not ps[0].find('b',recursive=False):
                    label=soup.new_tag('b');label.string='Excluded: ';ps[0].insert(0,label)
                for p in body.select('.scope-alternative'):p['class']=['oos-permitted']
                if row.get('data-scope-feature'):
                    # Separate an explicitly included alternative from the
                    # excluded behaviour, without inventing a substitute.
                    p=body.find('p');raw=p.get_text(' ',strip=True).removeprefix('Excluded: ')
                    pieces=raw.split('. ',1)
                    if len(pieces)==2:
                        p.clear();p.append(fragment('<b>Excluded:</b> '+escape(pieces[0]+'.')))
                        alternate=soup.new_tag('p',attrs={'class':'oos-permitted'})
                        alternate.append(fragment('<b>Boundary:</b> '+escape(pieces[1])));body.append(alternate)
        # Keep scope statements, not navigation-strip wording and positional
        # references such as "next page" or "delivery boundary 07".
        if pid=='OOS-PRD-platform-scope':
            intro=content.select_one('.prd-catalogue-note')
            intro.clear();intro.append('These platform capabilities are excluded from the POC. The table distinguishes AIAE deliverables from MetLife responsibilities.')
        elif pid=='OOS-PLATFORM-BOUNDARIES':
            for note in list(content.select('.scope-platform')):note.decompose()
            note=soup.new_tag('p',attrs={'class':'oos-intro'});note.string='Removed by product decision. Mandatory MetLife reviews and business agreement remain governed by the recorded product-removal decisions.'
            page.h1.insert_after(note)
        elif pid=='OOS-PRD-scope':
            intro=content.select_one('.prd-catalogue-note');intro.clear();intro.append('These boundaries apply to the Japan POC in the development environment.')
        elif pid=='OOS-PRD-scope-detail':
            for note in list(content.select('.scope-platform')):note.decompose()
            note=content.select_one('.prd-small')
            if note:
                table=content.find('table');tr=soup.new_tag('tr');th=soup.new_tag('th',scope='row');th.string='Enterprise changes';td=soup.new_tag('td');td.append(fragment('<p><b>Responsibility:</b> '+note.decode_contents()+'</p>'));tr.extend([th,td]);table.tbody.append(tr);note.decompose()
        elif pid=='OOS-PRD-business-scope':
            for note in list(content.select('.scope-platform')):note.decompose()
            intro=content.select_one('.prd-catalogue-note');intro.clear();intro.append('Excluded business features are listed below. Dynamic forms and agent-led channels remain in scope; changes to these exclusions need a separate scope decision.')
        # Match the approved API policy and the agreed post-handover simulation.
        for p in content.select('td p'):
            value=p.get_text(' ',strip=True)
            if 'Agent-led intake is in scope using approved test data and mock interfaces.' in value:
                p.clear();p.append(fragment('<b>Boundary:</b> Agent-led intake is in scope using approved test data and approved APIs; use mocks where access is unavailable.'))
            elif 'Agent-led routing, including return to the sharing agent, is in scope using mock interfaces.' in value:
                p.clear();p.append(fragment('<b>Boundary:</b> Agent-led routing, including return to the sharing agent, is in scope through approved APIs; use mocks where access is unavailable.'))
            elif 'No unapproved external connections or direct database access.' in value:
                p.clear();p.append(fragment('<b>Excluded:</b> Unapproved external connections and direct database access to external systems. Supplied CRM and other approved APIs are in scope when the contract and access are available.'))
        # The simulation is included; distinguish it directly beside the
        # excluded platform self-modification rather than in a second note.
        for row in content.select('tbody > tr'):
            if row.th.get_text(' ',strip=True)=='Platform self-improvement':
                p=row.select_one('p.oos-permitted')
                p.clear();p.append(fragment('<b>Included simulation:</b> After review and handover, upload approved Japan business and technical results to receive improvement recommendations. Human approval precedes changes to the generated application. AIAE itself remains unchanged.'))
    # Use a compact table for the appendix index, including both boundary pages.
    cover=soup.find(id='OOS-appendix')
    if cover.get('data-oos-table-layout')!='true':
        cover['data-oos-table-layout']='true'
        nav=cover.find('nav');marker=nav.find(id='OOS-contents')
        marker=deepcopy(marker) if marker else soup.new_tag('span',id='OOS-contents',attrs={'class':'layout-section-anchor','data-custom-contents':'true'})
        nav.clear();nav['class']=['oos-index-nav'];nav.append(marker)
        table=fragment('<table class="oos-register-table oos-index-table"><thead><tr><th scope="col">Section</th><th scope="col">Page</th></tr></thead><tbody></tbody></table>').table
        for page in pages:
            if page['id'] not in titles:continue
            tr=soup.new_tag('tr');td=soup.new_tag('td');link=soup.new_tag('a',href='#'+page['id']);link.string=titles[page['id']];td.append(link)
            number=soup.new_tag('td');number.append(soup.new_tag('b',attrs={'class':'ref-page','data-target':page['id']}));tr.extend([td,number]);table.tbody.append(tr)
        nav.append(table)
        cover.select_one('.master-lead').string='POC exclusions, permitted alternatives and responsibility boundaries.'
    style=soup.find('style',id='out-of-scope-table-style')
    if style:style.decompose()
    style=soup.new_tag('style',id='out-of-scope-table-style');style.string=(SOURCE/'out_of_scope_tables.css').read_text();soup.head.append(style)
