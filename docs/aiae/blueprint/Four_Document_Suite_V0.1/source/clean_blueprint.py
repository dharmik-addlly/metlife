"""A quieter reading layout; preserve feature identities, statuses and acceptance details."""
from pathlib import Path
from copy import deepcopy
from html import escape
from bs4 import BeautifulSoup

def frag(text):return BeautifulSoup(text,'html.parser')

def make_table(headers):
    return frag('<table class="clean-requirements-table"><thead><tr>'+''.join(f'<th scope="col">{h}</th>' for h in headers)+'</tr></thead><tbody></tbody></table>').table

def flow(labels):
    return '<ol class="clean-process">'+''.join(f'<li><b>{i:02}</b><span>{escape(label)}</span></li>' for i,label in enumerate(labels,1))+'</ol>'

def apply_clean_layout(soup):
    for p in soup.select('main > section.page'):
        if not p.get('data-master-contents') and 'suite-cover' not in p.get('class',[]):
            p['class']=list(dict.fromkeys(p.get('class',[])+['clean-reading-page']))
    for page in soup.select('main > section.page[data-part-code="2"]:not(.part-glossary-page)'):
        page['class']=list(dict.fromkeys(page.get('class',[])+['clean-prd-page']))
        for group in list(page.select('.prd-platform-grid, .prd-additional-features, .prd-feature-list')):
            cards=group.select('article[data-feature]')
            if not cards:continue
            table=make_table(['Feature','Delivery status','Requirement / acceptance'])
            for card in cards:
                tr=soup.new_tag('tr',attrs={k:v for k,v in card.attrs.items() if k.startswith('data-') or k=='id'})
                name=soup.new_tag('th',scope='row');name.string=card['data-feature'];tr.append(name)
                status=soup.new_tag('td',attrs={'class':'clean-status'});status.string=card['data-delivery-status'];tr.append(status)
                detail=soup.new_tag('td',attrs={'class':'clean-requirement'})
                for child in list(card.children):
                    if getattr(child,'name',None) and child.name!='header':detail.append(child.extract())
                tr.append(detail);table.tbody.append(tr)
            group.replace_with(table)
        # One table per stage catalogue; stage headings stay as section anchors.
        groups=page.select('.prd-stage-section')
        if groups and all(g.select_one('table') for g in groups):
            table=make_table(['Feature','Delivery status','Required behaviour'])
            for group in groups:
                tr=soup.new_tag('tr',attrs={'class':'clean-stage-row','id':group['id']});th=soup.new_tag('th',colspan='3',scope='rowgroup');th.string=group.h2.get_text(' ',strip=True);tr.append(th);table.tbody.append(tr)
                for row in list(group.select('tbody tr')):table.tbody.append(row.extract())
            groups[0].insert_before(table)
            for group in groups:group.decompose()
            for svg in page.select_one('.content').find_all('svg',recursive=False):svg.decompose()
        for table in page.select('table'):
            table['class']=list(dict.fromkeys(table.get('class',[])+['clean-requirements-table']))
            if len(table.select('tbody tr'))>=9:table['class'].append('clean-dense-table')
        for intro in page.select('.prd-catalogue-note'):
            if intro.get_text(strip=True)=='New requirements for POC development. Demonstration and acceptance evidence must be recorded before delivery is claimed.':
                intro.clear();intro.append(frag('<a href="#PRD-status">Delivery status and evidence requirements →</a>'))
    status=soup.select_one('#PRD-status .prd-status-definitions')
    if status:
        table=make_table(['Delivery status','Meaning / evidence'])
        for card in status.select('article'):
            table.tbody.append(frag(f'<tr><th scope="row">{escape(card.h3.get_text())}</th><td>{escape(card.p.get_text())}</td></tr>').tr)
        status.replace_with(table)
    # Preserve the nested data-model requirements as an uncluttered list within its row.
    for grid in soup.select('.clean-requirement .prd-data-design'):
        ul=soup.new_tag('ul',attrs={'class':'clean-detail-list'})
        for item in grid.find_all('div',recursive=False):
            li=soup.new_tag('li');li.append(frag('<strong>'+escape(item.b.get_text())+':</strong> '+escape(item.p.get_text())));ul.append(li)
        grid.replace_with(ul)
    # Long descriptions get more width; each feature still has its own explicit status.
    for table in soup.select('.clean-prd-page .clean-requirements-table'):
        rows=table.select('tbody tr[data-feature]')
        if 0<len(rows)<=3 and table.select_one('td.clean-status'):
            table.thead.tr.clear();table.thead.tr.append(frag('<th scope="col">Feature / status</th><th scope="col">Requirement / acceptance</th>'))
            for row in rows:
                status=row.select_one('td.clean-status');heading=row.select_one('th')
                name=heading.get_text(' ',strip=True);heading.clear();heading.append(frag('<span class="clean-feature-name">'+escape(name)+'</span><span class="clean-status-label">'+escape(status.get_text())+'</span>'));status.decompose()
    # Shorten repeated explanatory copy, without changing the decision/evidence boundary.
    status_page=soup.find(id='PRD-status')
    if status_page:
        for p in status_page.select('.prd-scope-note p'):
            if p.get_text().startswith('The supplied suite describes pre-development work.'):
                p.string='This document contains no accepted feature-level demonstration record or agreed later-production allocation. Assign either status only when supported by evidence.'
    if status_page:
        meanings={
          'Demonstrated in the POC':'Working behaviour shown against agreed examples, with dated test or demonstration evidence and stated limits.',
          'Designed for later production use':'Agreed later-production design; neither implementation nor proof in this POC.',
          'Previously planned':'An earlier plan or blueprint baseline; neither completed delivery nor a new commitment.',
          'New requirement':'An addition accepted for the current POC. Demonstration is still required.',
          'Removed by product decision':'Recorded removal of proposed functionality. Keep decision owner, reason, business agreement and impact.',
          'Out of scope':'Excluded from current delivery; does not establish an earlier commitment or removal decision.',
          'Pending decision':'Inclusion, acceptance or delivery treatment still needs an explicit decision.'}
        for row in status_page.select('table tbody tr'):
            if row.th and row.th.get_text() in meanings:row.td.string=meanings[row.th.get_text()]
        small=status_page.select_one('.prd-small')
        if small:
            small.clear();small.append(frag('Priscilla records product decisions; Agnisha records business agreement. Demonstrated status requires dated evidence. Parent and detailed requirements retain separate origins and statuses. <a href="#OOS-PRD-removals">Removal decisions →</a>'))
    for p in soup.select('#PRD-01 .prd-shared-labels'):
        p.clear();p.append(frag('Seven core features remain included. <a href="#PRD-status">Delivery status does not establish completion.</a>'))
    # Replace repeated scope paragraphs with a compact example and the same constraints.
    discovery=soup.find(id='PRD-DISCOVERY')
    if discovery:
        for note in discovery.select('.prd-scope-note'):
            if note.h2 and note.h2.get_text()=='Before build':
                note.clear();note.append(frag('<h2>Before build</h2>'+flow(['Questionnaire','Stakeholder interview','Current-state evidence','Initial gap assessment','Business review','Versioned requirements'])+'<p>Initial assessment defines what to build. Later improvement evaluates an existing solution.</p>'))
    improvement=soup.find(id='PRD-IMPROVEMENT')
    if improvement:
        for note in improvement.select('.prd-scope-note'):
            if note.h2 and note.h2.get_text()=='Example simulation':
                note.clear();note.append(frag('<h2>Example simulation</h2>'+flow(['Upload approved Japan business results','Upload matching technical test results','AIAE recommends a reminder-rule change','MetLife accepts or rejects the recommendation','If approved, AIAE generates candidate v2','Replay fixtures and compare v1 with v2'])+'<p>Record the supporting results, overdue actions, routing, consent checks and regressions.</p>'))
    workspace=soup.find(id='PRD-WORKSPACE')
    if workspace:
        for note in workspace.select('.prd-scope-note'):
            if note.h2 and note.h2.get_text()=='Illustrative Japan project examples':
                note.clear();note.append(frag('<h2>Japan project isolation</h2><div class="clean-comparison"><div><b>Japan project A</b><p>Foundation journey: baseline v1 → approved change → candidate v2.</p></div><div><b>Japan project B</b><p>Separate project: files, permissions and results stay unchanged.</p></div></div><p>Record expected differences and regression results to verify isolation and version handling.</p>'))
    integration=soup.find(id='PRD-INTEGRATION')
    if integration:
        for note in integration.select('.prd-scope-note'):
            if note.h2 and note.h2.get_text()=='Example: lead-status API':
                note.h2.string='Contract readiness'
                note.p.string='Resolve missing payloads and authentication before generation; an endpoint alone is insufficient. Test missing-record, denied-access and timeout responses. Scoring fixtures are supplied model outputs: no score calculation, model training or live calls.'
    summary=soup.find(id='PRD-summary')
    if summary:
        cards=summary.select('article')
        if len(cards)==2 and cards[0].b and cards[0].b.get_text()=='Approved tools available':
            parent=cards[0].parent;table=make_table(['Tool availability','Delivery response'])
            for card in cards:table.tbody.append(frag(f'<tr><th scope="row">{escape(card.b.get_text())}</th><td>{escape(card.p.get_text())}</td></tr>').tr)
            parent.replace_with(table)
    # The same exclusions are easier to compare as rows than as separate boxes.
    for group in list(soup.select('[id^="OOS-"] .scope-compact')):
        cards=group.select('article')
        if not cards:continue
        table=make_table(['Boundary','Exclusion / permitted alternative'])
        for card in cards:
            if not card.h3:continue
            tr=soup.new_tag('tr',attrs={k:v for k,v in card.attrs.items() if k.startswith('data-') or k=='id'})
            tr.append(frag('<th scope="row">'+escape(card.h3.get_text())+'</th>').th)
            td=soup.new_tag('td')
            for child in list(card.children):
                if getattr(child,'name',None) and child.name!='h3':td.append(child.extract())
            tr.append(td);table.tbody.append(tr)
        group.replace_with(table)
    for row in soup.select('[id^="OOS-"] .clean-requirements-table tbody tr'):
        if not row.th or not row.td:continue
        for heading in list(row.td.select('h3')):
            if heading.get_text(' ',strip=True)==row.th.get_text(' ',strip=True):heading.decompose()
        for badge in list(row.td.find_all('span',recursive=False)):
            if badge.get_text(strip=True).isdigit():badge.decompose()
    success=soup.select_one('#PRD-SUCCESS .prd-catalogue-note')
    if success:success.string='Agree these criteria before UAT. Validate AIAE by generating the Japan POC; record actual results against the agreed baseline.'
    for table in soup.select('.clean-requirements-table'):
        if table.thead and len(table.thead.select('th'))==2:
            table['class']=list(dict.fromkeys(table.get('class',[])+['clean-two-col']))
    # Give the long exclusion register enough space without reducing its type size.
    page=soup.find(id='OOS-PRD-scope')
    if page and not soup.find(id='OOS-PRD-scope-detail'):
        table=page.select_one('.clean-requirements-table');rows=table.select('tbody tr') if table else []
        if len(rows)>6:
            tail=deepcopy(page);tail['id']='OOS-PRD-scope-detail';tail['data-continuation-of']='OOS-PRD-scope'
            c=tail.select_one('.content');c.clear();c.append(frag('<h1>Out of scope: delivery boundaries · continued</h1>'))
            other=deepcopy(table);other.tbody.clear()
            for row in list(rows[4:]):other.tbody.append(row.extract())
            c.append(other)
            for node in list(table.find_next_siblings()):c.append(node.extract())
            page.insert_after(tail)
    prior=soup.find('style',id='clean-blueprint-style')
    if prior:prior.decompose()
    style=soup.new_tag('style',id='clean-blueprint-style');style.string=Path(__file__).with_suffix('.css').read_text();soup.head.append(style)
