"""Publish Technical Design with connected process flows and BRD/PRD styling.

Existing requirements, contracts, reference inventories and evidence caveats are
retained from the frozen current master. No historic full-suite regeneration.
"""
from copy import deepcopy
from pathlib import Path
from html import escape
import json
import re
from bs4 import BeautifulSoup
from master_contents import build_contents, page_number_map
from part_cover_design import refine_cover, install_cover_style
from document_link_cleanup import remove_reference_strips
from blueprint_reference_language import clean_blueprint_references

ROOT=Path(__file__).resolve().parent.parent
SOURCE=Path(__file__).resolve().parent


def fragment(value):return BeautifulSoup(value,'html.parser')


def flow_from_table(table):
    """Preserve each cell, placing the transition/exit rule below its output."""
    headers=[c.get_text(' ',strip=True) for c in table.select('thead th')]
    flow=fragment('<ol class="td-process"></ol>').ol
    for n,row in enumerate(table.select('tbody > tr'),1):
        cells=row.find_all(['td','th'],recursive=False)
        match=re.match(r'^(\d+)\s*·',cells[0].get_text(' ',strip=True))
        step_number=int(match.group(1)) if match else n
        step=fragment('<li><span class="td-step-number">'+f'{step_number:02d}'+'</span><div><h2></h2><div class="td-step-body"></div></div></li>').li
        step.h2.append(fragment(cells[0].decode_contents()))
        if step.h2.string:
            step.h2.string=re.sub(r'^\d+\s*·\s*','',step.h2.string)
        body=step.select_one('.td-step-body')
        for i,cell in enumerate(cells[1:],1):
            if len(cells)>2:body.append(fragment('<b class="td-field-label">'+escape(headers[i])+'</b>'))
            body.append(fragment('<p>'+cell.decode_contents()+'</p>'))
        flow.append(step)
    table.replace_with(flow)



def split_table_page(pages, pid, new_id, title, cut):
    original=pages[pid];table=original.select_one('table')
    new=deepcopy(original);new['id']=new_id
    c=new.select_one('.content');c.clear();c.append(fragment('<h1>'+escape(title)+'</h1>'))
    intro=original.select_one('.content > h1 + p')
    if intro:c.append(deepcopy(intro))
    other=deepcopy(table)
    for row in list(other.select('tbody > tr'))[:cut]:row.decompose()
    for row in list(table.select('tbody > tr'))[cut:]:row.decompose()
    c.append(other)
    # Keep guidance with the closing half instead of repeating it.
    for node in list(table.next_siblings):c.append(node.extract())
    pages[new_id]=new


def split_trailing(pages,pid,new_id,title,selector):
    original=pages[pid];new=deepcopy(original);new['id']=new_id
    c=new.select_one('.content');c.clear();c.append(fragment('<h1>'+escape(title)+'</h1>'))
    selected=original.select_one(selector)
    assert selected,(pid,selector)
    tail=list(selected.next_siblings)
    c.append(selected.extract())
    for node in tail:c.append(node.extract())
    pages[new_id]=new


def normalise(page,chapter,number):
    page['data-part-code']='4';page['data-part-label']='Technical Design'
    page['data-technical-chapter']=f'{number:02d}'
    if page['id']=='TDD-cover':return
    page['class']=[c for c in page.get('class',[]) if c not in ['blueprint-compact-page','blueprint-airy-table']]+['td-page']
    content=page.select_one('.content')
    for p in list(content.select('.blueprint-page-kicker,.master-eyebrow')):p.decompose()
    content.insert(0,fragment('<p class="td-kicker">Technical design / '+f'{number:02d}'+' · '+escape(chapter)+'</p>'))
    remove_reference_strips(page)
    for table in content.select('table'):
        headers=table.select('thead th')
        # Keep comparative fields together, without narrow multi-column prose.
        if len(headers)>2 and page['id']!='TDD-GANTT':
            labels=[h.get_text(' ',strip=True) for h in headers]
            for row in table.select('tbody > tr'):
                cells=row.find_all(['td','th'],recursive=False)
                if len(cells)!=len(headers):continue
                second=cells[1]
                for i,cell in enumerate(cells[2:],2):
                    second.append(fragment('<div class="td-secondary-field"><b>'+escape(labels[i])+'</b> '+cell.decode_contents()+'</div>'));cell.decompose()
            headers[1].string=labels[1]
            for h in headers[2:]:h.decompose()
        table['class']=list(table.get('class',[]))+['td-table']
        for th in table.select('thead th'):th['scope']='col'
        for row in table.select('tbody > tr'):
            first=row.find(['td','th'],recursive=False)
            if first:first.name='th';first['scope']='row'
    # Replace machine IDs in visible cross-references; retain their explanation.
    for a in list(content.select('a[href^="#"]')):
        target=a['href'][1:]
        if a.get_text(strip=True)==target:a['data-readable-reference']=target
    # Remove duplicated stage strip: the connected handoff map now carries it.
    if page['id']=='TDD-STAGE-CONTRACT':
        path=page.select_one('.tech-path')
        if path:path.decompose()


def split_change_review(pages):
    page=pages['TDD-CHANGE-REVIEW'];page.h1.string='Frontend code-difference review'
    simulation=deepcopy(page);simulation['id']='TDD-IMPROVEMENT-FLOW'
    c=simulation.select_one('.content');c.clear()
    c.append(fragment('<h1>After handover · simulated improvement</h1><p>Upload approved Japan business and technical results after review and handover. AIAE returns recommendations for the generated application; a person decides whether to proceed.</p>'))
    rows=page.select('tbody > tr')
    items=[]
    for row in rows[3:]:items.append(row.extract())
    c.append(fragment('<table><thead><tr><th>Step</th><th>Required behaviour and evidence</th></tr></thead><tbody></tbody></table>'))
    for row in items:c.tbody.append(row)
    c.select_one('tbody').clear()
    steps=[
      ('Upload and validate','After review and handover, accept approved versioned Japan business and technical result packs for the candidate. Validate source, schema and version; flag gaps.'),
      ('Return a recommendation','Return evidence-linked recommendations for human decision.'),
      ('Approve and replay','Only an approved change creates a new generated candidate, code diff and replay on the same fixtures; retain regressions and untested cases.'),
      ('Decide and preserve',items[1].find_all(['td','th'],recursive=False)[1].decode_contents())]
    for title,body in steps:c.tbody.append(fragment('<tr><th>'+title+'</th><td>'+body+'</td></tr>'))
    cards=page.select('.alignment-cards > article')
    japan=cards[1].extract();newcards=fragment('<div class="tech-cards td-single-card"></div>').div;newcards.append(japan);c.append(newcards)
    note=page.select_one('.alignment-note')
    if note:c.append(note.extract())
    pages[simulation['id']]=simulation


def export_standalone(master):
    doc=BeautifulSoup('<!DOCTYPE html><html lang="en"><head></head><body><main id="document"></main></body></html>','html.parser')
    doc.head.replace_with(deepcopy(master.head));doc.body.attrs=deepcopy(master.body.attrs);doc.main.attrs=deepcopy(master.main.attrs)
    doc.title.string='AIAE Lead Management POC · Technical Design · V0.2'
    for p in master.select('main > section.page[data-part-code="4"]'):doc.main.append(deepcopy(p))
    for a in list(doc.select('a[href^="#"]')):
        if doc.find(id=a['href'][1:]) is None:a.unwrap()
    for p in list(doc.select('.v24-full-contents')):p.decompose()
    pages=doc.select('main > section.page');numbers=page_number_map(doc)
    for i,p in enumerate(pages,1):
        p['data-page']=str(i);p.select_one('.pf').clear();p.select_one('.pf').append(fragment(f'<span class="page-number">Page {i} of {len(pages)}</span>'))
    for ref in doc.select('.ref-page'):ref.string=str(numbers[ref['data-target']])
    (ROOT/'04_AIAE_Technical_Details.html').write_text(str(doc))
    return len(pages)


def publish():
    path=ROOT/'AIAE_Master_Sign_Off.html';master=BeautifulSoup(path.read_text(),'html.parser')
    baseline=BeautifulSoup((SOURCE/'technical_design_baseline.html').read_text(),'html.parser')
    pages={p['id']:deepcopy(p) for p in baseline.select('section.page') if not p['id'].startswith('TDD-contents')}
    # Correct repeated words, without changing scope or adding decisions.
    for p in pages.values():
        for node in list(p.find_all(string=True)):
            if node.find_parent(['script','style']):continue
            text=str(node).replace('POC POC build','POC build').replace('Development environment means development environment; production','Production').replace('Automated architecture and improvement workflows are excluded.','Automated architecture workflows and platform self-improvement are excluded.').replace('The table below shows the handoff between stages.','The connected steps show each stage’s output and release condition.')
            if text!=str(node):node.replace_with(text)
    for pid,title in {
        'TDD-PERMISSIONS':'Business and design workspace permissions',
        'TDD-PERMISSIONS-2':'Service and administration workspace permissions',
        'RES-OCASES':'Replay acceptance · contact and classification',
        'TDD-CLI1':'Required CLI tools · repository and backend',
    }.items():pages[pid].h1.string=title
    split_change_review(pages)
    # Spread dense contracts across focused pages, retaining full-size body type.
    splits=[
      ('TDD-ORCHESTRATION','TDD-HOLD-ROUTING','Workflow holds, routing and cancellation',6),
      ('TDD-SCHEMA','TDD-SCHEMA-EXECUTION','Execution, review and evidence records',4),
      ('TDD-MOCK-APIS','TDD-MOCK-API-RESULTS','Mock scores, availability and failure checks',2),
      ('TDD-SANDBOX','TDD-EXECUTION-LIFECYCLE','Build runtime · resources and cleanup',4),
      ('TDD-PERMISSIONS','TDD-ENGINEERING-PERMISSIONS','Engineering and QA workspace permissions',2),
      ('TDD-THREATS','TDD-THREATS-EXECUTION','Execution and evidence security controls',5),
      ('RES-JAPAN','TDD-JAPAN-UAT','Japan language, comparability and UAT cases',3),
      ('TDD-BENCHMARK','TDD-BENCHMARK-RECOVERY','Coding qualification · change and recovery',5),
      ('TDD-PROFILE','TDD-PROFILE-RECOVERY','Operating limits · resources and recovery',4),
      ('TDD-RETENTION-CLASSES','TDD-RETENTION-EVIDENCE','Retention of evidence, traces and backups',3),
      ('RES-DATA','TDD-DATA-LIFECYCLE','Japan privacy activation and lifecycle proof',3),
      ('RES-DELIVERY','TDD-DELIVERY-EXIT','Final regression, transfer and readiness',3),
      ('TDD-DEPENDENCIES','TDD-DEPENDENCIES-RUNTIME','Runtime and workflow prerequisites',4),
      ('TDD-DEPENDENCIES-DELIVERY','TDD-DEPENDENCIES-OPERATING','Operating and recovery prerequisites',4),
      ('RES-OCASES','TDD-REPLAY-CASES-2','Replay acceptance · revival and diagnostics',4),
      ('TDD-SIMULATION-CASES','TDD-SIMULATION-CASES-2','Simulation cases · handoff and diagnostics',4),
      ('TDD-CHANGE-CASES','TDD-CHANGE-CASES-2','Change cases · integration and regression',4),
      ('TDD-CLI1','TDD-CLI-BUILD','Frontend and container build tools',4),
    ]
    for item in splits:split_table_page(pages,*item)
    split_trailing(pages,'TDD-SUMMARY','TDD-SETUP-READINESS','Implementation prerequisites and readiness','.tech-summary-deployment')
    split_trailing(pages,'TDD-MODEL','TDD-MODEL-QUALIFICATION','MetIQ model qualification and checks','.content > table:nth-of-type(2)')
    split_trailing(pages,'TDD-EXTERNAL-CONTRACT','TDD-API-BOUNDARIES','API integration boundaries and verification','.alignment-cards')

    groups=[
      ('Purpose and implementation boundaries',['TDD-SUMMARY','TDD-01','TDD-NEW','RES-PERSONAS']),
      ('Workflow and human checkpoints',['TDD-AGENT-MAP','TDD-ORCHESTRATION','TDD-CONTROL-FLOW','TDD-REVIEWS','RES-REVIEWS','TDD-04','TDD-STAGE-CONTRACT','TDD-STAGE-RULES','RES-UPGRADES','RES-PAUSE','RES-TRIGGERS']),
      ('Data design, storage and integrity',['TDD-DATA','TDD-SCHEMA','TDD-SCHEMA-2','TDD-SCHEMA-3','TDD-05','TDD-FILES']),
      ('Workspace, APIs and run lifecycle',['TDD-07','TDD-API','TDD-API-SCHEMA','TDD-UI','TDD-EVENTS','TDD-ERRORS']),
      ('Application generation and code review',['TDD-CODE-CONTRACT','TDD-GENERATION','TDD-06','TDD-CHANGE-REVIEW']),
      ('Models, external APIs and tools',['TDD-MODEL','RES-MODELS','RES-AI-PLAN','TDD-DELIVERY-ADAPTERS','TDD-EXTERNAL-CONTRACT','RES-CONNECTORS','RES-OUTCOMES','TDD-MOCK-APIS','TDD-TOOL-CONTRACT','TDD-SANDBOX']),
      ('Access, responsibilities and security',['TDD-08','TDD-AUTHZ','TDD-PERMISSIONS','TDD-PERMISSIONS-2','RES-ROLES','TDD-THREATS']),
      ('Quality checks and Japan validation',['TDD-EVALUATION','TDD-BUSINESS-CHECKS','JAPAN-capabilities-1','JAPAN-capabilities-2','JAPAN-capabilities-3','RES-JAPAN','RES-METRICS','TDD-CHECKS','TDD-CHECKS-2','TDD-CHECKS-3','RES-SAFETY','RES-TESTS','TDD-BENCHMARK']),
      ('Development deployment and operation',['TDD-INFRA','TDD-RELEASE','TDD-PROFILE','TDD-COST','TDD-COST-CONTROL','TDD-RECOVERY','TDD-RETENTION','TDD-PRIVACY-PACKS','TDD-RETENTION-CLASSES','RES-DATA','TDD-OBS','TDD-OPS','RES-STACK','RES-OPERATIONS','RES-HARNESS']),
      ('Delivery readiness and handover',['TDD-MILESTONES','TDD-MILESTONES-2','RES-DELIVERY','TDD-GANTT','TDD-DECISIONS','RES-DECISIONS','TDD-DEPENDENCIES','TDD-DEPENDENCIES-DELIVERY','RES-DEPENDENCIES','TDD-DEPENDENCIES-INPUTS','TDD-PENDING','TDD-RISKS-1','TDD-RISKS-2','TDD-09','TDD-SUPPORT','TDD-REGIONAL-HANDOVER']),
      ('Post-handover improvement simulation',['TDD-IMPROVEMENT-FLOW','RES-SIMULATION','RES-OCASES','TDD-SIMULATION-CASES']),
      ('Agent flows and change scenarios',['TDD-AGENT-MATRIX-1','TDD-AGENT-MATRIX-2','TDD-AGENT-MATRIX-3','TDD-AGENT-MATRIX-4','TDD-AGENTS-CONTEXT','TDD-AGENTS-PLAN','TDD-AGENTS-CASES','TDD-AGENTS-DESIGN','TDD-AGENTS-BUILD','TDD-AGENTS-DATA','TDD-AGENTS-TOOLS','TDD-AGENTS-REVIEW','TDD-AGENTS-QUALITY','TDD-AGENTS-CONTRACTS','TDD-AGENTS-RUNTIME','TDD-AGENTS-HANDOVER','TDD-SCENARIOS-1','TDD-SCENARIOS-2','TDD-SCENARIOS-3','TDD-CHANGE-CASES']),
      ('Traceability, library reference and glossary',['TDD-TRACE','TDD-TRACE-PLATFORM-1','TDD-TRACE-PLATFORM-2','TDD-TRACE-PLATFORM-3','TDD-TRACE-PLATFORM-4','TDD-TRACE-PLATFORM-5','TDD-LIB1','TDD-LIB2','TDD-LIB3','TDD-LIB4','TDD-FE1','TDD-FE2','TDD-FE3','TDD-FE4','TDD-CLI1','TDD-CLI2','TDD-glossary'])]
    additions={pid:new_id for pid,new_id,_,_ in splits}
    additions.update({'TDD-SUMMARY':'TDD-SETUP-READINESS','TDD-MODEL':'TDD-MODEL-QUALIFICATION','TDD-EXTERNAL-CONTRACT':'TDD-API-BOUNDARIES'})
    for _,ids in groups:
        for pid,new_id in additions.items():
            if pid in ids:ids.insert(ids.index(pid)+1,new_id)
    order=['TDD-cover','TDD-contents']
    sequential={'TDD-STAGE-CONTRACT','TDD-CHANGE-REVIEW','TDD-IMPROVEMENT-FLOW','RES-SIMULATION','TDD-RELEASE','TDD-REGIONAL-HANDOVER'}
    # Convert actual processes, keeping conditional states and field contracts as tables.
    split_table_page(pages,'TDD-STAGE-CONTRACT','TDD-STAGE-BUILD-HANDOVER','Stage handoffs · build to handover',3)
    pages['TDD-STAGE-CONTRACT'].h1.string='Stage handoffs · context to plan'
    for _,ids in groups:
        if 'TDD-STAGE-CONTRACT' in ids:ids.insert(ids.index('TDD-STAGE-CONTRACT')+1,'TDD-STAGE-BUILD-HANDOVER')
    sequential.add('TDD-STAGE-BUILD-HANDOVER')
    for pid in sequential:
        for t in list(pages[pid].select('table')):flow_from_table(t)
    # The workflow overview itself becomes a connected stage map.
    p=pages['TDD-AGENT-MAP'];cards=p.select_one('.tech-cards');flow=fragment('<ol class="td-process td-stage-map"></ol>').ol
    for n,card in enumerate(cards.select('article'),1):
        title=card.h2.extract();meta=card.find(['small','span'])
        step=fragment('<li><span class="td-step-number">'+f'{n:02d}'+'</span><div></div></li>').li
        if meta:step.div.append(meta.extract())
        step.div.append(title)
        for child in list(card.children):step.div.append(child.extract())
        flow.append(step)
    cards.replace_with(flow)
    cover=pages['TDD-cover'];cover['data-custom-contents']='true';refine_cover(cover,'Bhagat')
    cover.select_one('.publication-purpose').string='Implementation contracts, engineering flows and checks for AIAE and the generated Japan POC.'
    for num,(title,ids) in enumerate(groups,1):
        for pid in ids:normalise(pages[pid],title,num)
        order.extend(ids)
    assert set(order)-{'TDD-contents'}==set(pages),'A Technical Design page was omitted or repeated'
    toc=deepcopy(master.find(id='SAD-contents'));toc['id']='TDD-contents';toc['data-part-code']='4';toc['data-part-label']='Technical Design';toc['data-custom-contents']='true'
    toc['class']=[c for c in toc.get('class',[]) if c!='sa-page']+['td-page']
    toc.select_one('.ph span').string='AIAE · Technical Design';c=toc.select_one('.content');c.clear();entries=''
    for num,(title,ids) in enumerate(groups,1):
        refs='<span class="ref-page" data-target="'+ids[0]+'"></span>'
        if len(ids)>1:refs+='<span aria-hidden="true">–</span><span class="ref-page" data-target="'+ids[-1]+'"></span>'
        entries+='<a class="v24-toc-row" href="#'+ids[0]+'"><span class="v24-toc-label"><span class="td-toc-index">'+f'{num:02d}'+'</span>'+escape(title)+'</span><span class="v24-toc-dots" aria-hidden="true"></span><b class="td-toc-range">'+refs+'</b></a>'
    c.append(fragment('<h1>Contents</h1><p class="v24-toc-intro">Technical Design</p><nav class="v24-toc-grid toc-single-column" aria-label="Technical Design contents"><div class="v24-toc-column"><div class="toc-column-label"><span>Section</span><span>Page</span></div>'+entries+'</div></nav><p class="v24-full-contents"><a href="#MASTER-contents">← Blueprint contents</a></p>'))
    # Keep existing bookmarks to the former long contents pages.
    c.append(fragment('<span id="TDD-contents-2" class="td-alias"></span><span id="TDD-contents-3" class="td-alias"></span>'))
    pages['TDD-contents']=toc
    old=list(master.select('main > section.page[data-part-code="4"]'));anchor=old[0]
    for pid in order:anchor.insert_before(pages[pid])
    for p in old:p.extract()
    for a in master.select('[data-readable-reference]'):
        target=master.find(id=a['data-readable-reference']);container=target if target and target.name=='section' else target.find_parent('section',class_='page') if target else None
        if container and container.h1:a.string=container.h1.get_text(' ',strip=True)
        a.attrs.pop('data-readable-reference',None)
    style=master.find(id='technical-design-visual-style')
    if style:style.decompose()
    style=master.new_tag('style',id='technical-design-visual-style');style.string=(SOURCE/'technical_design_visual.css').read_text();master.head.append(style)
    install_cover_style(master);build_contents(master)
    ids=[n['id'] for n in master.select('[id]')];assert len(ids)==len(set(ids)),'Duplicate IDs'
    assert not [a['href'] for a in master.select('a[href^="#"]') if not master.find(id=a['href'][1:])]
    clean_blueprint_references(master)
    path.write_text(str(master));count=export_standalone(master)
    from refine_solution_architecture import export_standalone as export_architecture
    export_architecture(master)
    from sync_product_requirements import sync_product_requirements
    sync_product_requirements()
    review=ROOT/'AIAE_PRD_Review_Traceability.json'
    if review.exists():
        data=json.loads(review.read_text());data['master_pages']=len(master.select('main > section.page'));review.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'technical_pages':count,'master_pages':len(master.select('main > section.page')),'chapters':len(groups),'process_maps':len(master.select('[data-part-code="4"] .td-process'))},indent=2))

if __name__=='__main__':publish()
