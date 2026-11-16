"""Keep product sections with explicit phases, scope, feature status and checks."""
from pathlib import Path
from bs4 import BeautifulSoup

GROUPS = [
    ('PRD-summary', 'Product overview', []),
    ('PRD-REGIONAL-PLATFORM', 'In scope · previously planned', ['PRD-NEW-REQUIREMENTS', 'PRD-SCOPE-EXCLUSIONS', 'PRD-SCOPE-BOUNDARIES', 'PRD-01']),
    ('PRD-DISCOVERY', 'Detailed platform requirements', ['PRD-CONTEXT-PACKAGE', 'PRD-WORKSPACE', 'PRD-PLATFORM-JOURNEYS', 'RES-DISCOVERY', 'PRD-LANGUAGE-ACCESS', 'PRD-BASELINE-DECISIONS', 'RES-ACCEPTANCE']),
    ('PRD-02', 'POC capabilities across MetLife’s stages', ['PRD-03', 'PRD-04', 'PRD-06']),
    ('PRD-INTEGRATION', 'Approved API integration', []),
    ('PRD-GENERATED-CODE', 'Code changes and review', ['PRD-PLATFORM-CHANGE']),
    ('PRD-HANDOVER', 'Deployment and handover', ['RES-REUSE']),
    ('PRD-IMPROVEMENT', 'Improvement simulation after handover', ['PRD-CHANGE-COVERAGE']),
    ('PRD-glossary', 'Glossary and feature statuses', ['PRD-status']),
]

def order_prd(soup):
    anchor=soup.find(id='PRD-cover')
    if anchor is None:return
    for number,(start,title,details) in enumerate(GROUPS,1):
        for pid in [start,*details]:
            page=soup.find(id=pid)
            if page is None:continue
            anchor.insert_after(page.extract())
            anchor=page
            page['data-prd-group']=start
            if pid==start:
                page['data-section']=str(number)
                if pid=='PRD-REGIONAL-PLATFORM':
                    page['data-toc-summary']='Planned POC features · New POC requirements · Out of scope · Future after POC'
                page.attrs.pop('data-toc-detail',None)
                h1=page.select_one('.content h1')
                if h1:h1.string=title
            else:
                page.attrs.pop('data-section',None)
                page['data-toc-detail']='true'

def apply_prd_clarity(soup):
    """Remove repeated reading notes; keep all 73 feature records and unique checks."""
    # The reviewed PRD has its own consolidated requirements and publisher.
    # Legacy presentation passes must not recreate the superseded registers.
    if soup.select_one('section[data-prd-redesign="true"]'):
        return
    # Replace the old platform overview with the post-POC scope page. Its seven
    # original feature records belong in the planned scope table, not a repeat.
    planned=soup.find(id='PRD-REGIONAL-PLATFORM')
    overview=soup.find(id='PRD-01')
    if planned and overview:
        target=planned.select_one('table.ps-feature-table tbody')
        if target:
            for record in list(overview.select('tr[data-feature]')):
                target.append(record.extract())
    order_prd(soup)
    for page in soup.select('main > section.page[data-part-code="2"]'):
        if page.get('data-prd-group'):
            page['class']=list(dict.fromkeys(page.get('class',[])+['prd-clear']))
        for p in list(page.select('.prd-catalogue-note')):
            words=p.get_text(' ',strip=True)
            if words.startswith('Delivery status and evidence requirements') or words.startswith('Continued. Definitions and evidence rules'):
                p.decompose()
            elif page['id'] in {'PRD-03','PRD-04','PRD-06'} and words.startswith('One delivery status per feature.'):
                p.decompose()
        if page['id']=='PRD-02':
            for p in page.select('.prd-catalogue-note'):
                if p.get_text(' ',strip=True).startswith('One delivery status per feature.'):
                    p.string='Selected demonstrations use approved Japan test data and mock interfaces.'
        for table in page.select('table.clean-requirements-table'):
            table['class']=list(dict.fromkeys(table.get('class',[])+['prd-clear-table']))
            for header in table.select('thead th'):
                if header.get_text(' ',strip=True)=='Delivery status':header.string='Status'
                elif header.get_text(' ',strip=True)=='Required behaviour':header.string='POC behaviour / boundary'
                elif header.get_text(' ',strip=True)=='Requirement / acceptance':header.string='Requirement and check'
            for row in table.select('tbody tr[data-feature]'):
                status=row.get('data-delivery-status')
                if status=='Out of scope':
                    row['class']=list(dict.fromkeys(row.get('class',[])+['prd-excluded-row']))
                    for para in row.select('td.clean-requirement p'):
                        if para.get_text().startswith('Not included: '):
                            para.string=para.get_text()[14:]
                elif status=='Pending decision':
                    row['class']=list(dict.fromkeys(row.get('class',[])+['prd-pending-row']))
            for label in table.select('p.prd-acceptance b'):
                if label.get_text(' ',strip=True)=='Acceptance example:':label.string='Check:'
    summary=soup.find(id='PRD-summary')
    if summary:
        for node in list(summary.select('.prd-small, .prd-handover')):node.decompose()
    platform=soup.find(id='PRD-01')
    if platform:
        for node in list(platform.select('.prd-shared-labels')):node.decompose()
    status=soup.find(id='PRD-status')
    if status:
        for node in list(status.select('.prd-handover-checks')):node.decompose()
        note=status.select_one('.prd-scope-note p')
        if note:note.string='No feature is recorded as demonstrated or allocated to later production without the required evidence and decision.'
        small=status.select_one('.prd-small')
        if small:
            small.clear()
            small.append(BeautifulSoup('Priscilla records product decisions; Agnisha records business agreement. <a href="#OOS-PRD-removals">Removal decisions →</a>','html.parser'))
    # The parent platform rows state intent and status. Their detailed acceptance
    # appears on the success, discovery, change and lead-journey pages.
    parent=soup.find(id='PRD-REGIONAL-PLATFORM')
    if parent:
        intro=parent.select_one('.prd-catalogue-note')
        if intro:intro.string='AIAE builds the Japan lead-management POC from agreed requirements. Other markets and business use cases are outside this delivery.'
        summaries={
            'AIAE Lead Management POC':'AIAE captures, plans, generates, checks and revises the Japan lead-management application. The working result has a usable interface and runs in the controlled development sandbox.',
            'Foundation of Proven JP Lead Nurturing':'Use the owner-confirmed Japan reference behaviours, governance controls and agent patterns. Record approved differences. Unrelated existing applications connect only through approved APIs.',
            'Japan POC configuration and revision':'Configure agreed Japan workflows, data and business controls; revise an existing generated version for an approved rule change while preserving the baseline and unaffected work.',
        }
        for row in parent.select('tr[data-feature]'):
            name=row.get('data-feature')
            if name not in summaries:continue
            cell=row.select_one('td.clean-requirement')
            if not cell:continue
            cell.clear();para=soup.new_tag('p');para.string=summaries[name];cell.append(para)
    # Scope and evidence are recorded once on the detailed pages. Parent feature
    # statuses remain in their own rows, with a concise statement of intent.
    for pid,names in {
        'PRD-CONTEXT-PACKAGE':{'Requirements Discovery':'Capture Japan interviews and questionnaire responses, their owners, evidence and open questions in a reviewed, versioned baseline.'},
        'PRD-PLATFORM-CHANGE':{'Continuous Learning':'After review and handover, analyse approved uploaded Japan business and technical results and return evidence-linked business-process recommendations ranked by impact, effort and cost. MetLife decides; only an approved change updates the generated solution. AIAE platform self-improvement is excluded.'},
        'PRD-PLATFORM-OPERATIONS':{'Platform Ownership & Knowledge Transfer':'Transfer both platform and generated-solution source, configuration, documentation, access and operating knowledge to named MetLife owners for independent operation.'},
    }.items():
        page=soup.find(id=pid)
        if not page:continue
        for row in page.select('tr[data-feature]'):
            text=names.get(row.get('data-feature'))
            if not text:continue
            cell=row.select_one('td.clean-requirement')
            if cell:
                cell.clear();para=soup.new_tag('p');para.string=text;cell.append(para)
    discovery=soup.find(id='PRD-DISCOVERY')
    if discovery:
        for row in discovery.select('tr[data-feature="Market questionnaire support"]'):
            for paragraph in row.select('.prd-acceptance'):
                for node in list(paragraph.find_all(string=True)):
                    if 'two market questionnaires' in str(node):
                        node.replace_with(str(node).replace('two market questionnaires','two versions of the Japan questionnaire'))
    quality=soup.find(id='RES-DISCOVERY')
    if quality:
        for row in quality.select('tbody tr'):
            cells=row.find_all(['th','td'],recursive=False)
            if cells and cells[0].get_text(' ',strip=True)=='Extend a market':
                cells[0].string='Future markets · out of scope'
                if len(cells)>1:cells[1].string='Additional markets are outside this Japan POC. A separately agreed market needs approved language, identifiers, formats, rules and positive/negative fixtures. Unsupported locale packs stay disabled until Data, Compliance and language reviewers approve them.'
    style=soup.find('style',id='prd-clarity-style')
    if style:style.decompose()
    style=soup.new_tag('style',id='prd-clarity-style')
    style.string=Path(__file__).with_suffix('.css').read_text()
    soup.head.append(style)
    from prd_scope_tables import apply_prd_scope_tables
    apply_prd_scope_tables(soup)
    order_prd(soup)
    from prd_visual_layout import apply_prd_visual_layout
    apply_prd_visual_layout(soup)
