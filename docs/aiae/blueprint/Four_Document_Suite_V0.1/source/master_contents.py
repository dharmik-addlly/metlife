"""Build V2.4-style contents directly from the master's current section order."""
from copy import deepcopy
from html import escape
from pathlib import Path
from bs4 import BeautifulSoup

PARTS = [('BRD-cover','1','Business Requirements'),('PRD-cover','2','Product Requirements'),('SAD-cover','3','Solution Architecture and Infrastructure'),('TDD-cover','4','Technical Design'),('INFRA-appendix','A','Infrastructure Requirements'),('OOS-appendix','B','Out-of-Scope Register')]

def fragment(html):
    return BeautifulSoup(html,'html.parser')

def build_contents(soup):
    """Six main entries up front; complete section navigation inside each part."""
    root=soup.find(id='MASTER-contents')
    template=deepcopy(root)
    for old in list(soup.select('section[data-master-contents="true"], section[data-part-contents="true"], section[id*="-section-index-"]')):
        if old.get('data-reference-prd') == 'true' or old.get('data-custom-contents') == 'true':continue
        if old is not root:old.decompose()
    for cid,code,title in PARTS:
        old=soup.find(id=cid.split('-')[0]+'-contents')
        if old and old.get('data-reference-prd') != 'true' and old.get('data-custom-contents') != 'true':old.decompose()
    for a in soup.select('a[href*="-section-index-"]'):
        a['href']='#MASTER-contents';a.string='Blueprint contents →'
    groups=[];current=None;starts={x[0]:x for x in PARTS}
    for page in soup.select('main > section.page'):
        if page['id'] in starts:
            cid,code,title=starts[page['id']];current=[cid,code,title,[]];groups.append(current)
        elif current is not None and not page.get('data-continuation-of') and page.get('data-toc-detail') != 'true':
            current[3].append(page)
    root['class']=['page','suite-page','master-page','v24-contents-page','v24-local-contents']
    root['data-master-contents']='true';root['data-part-code']='0';root['data-part-label']='Front matter'
    content=root.select_one('.content');content.clear()
    content.append(fragment('<h1>Contents</h1><p class="v24-toc-intro">AIAE Lead Management POC</p>'))
    nav=soup.new_tag('nav',attrs={'class':'v24-toc-grid toc-single-column','aria-label':'Blueprint parts'})
    column=soup.new_tag('div',attrs={'class':'v24-toc-column'})
    column.append(fragment('<div class="toc-column-label"><span>Section</span><span>Page</span></div>'))
    for cid,code,title,entries in groups:
        label=('Part '+code.zfill(2) if code.isdigit() else 'Appendix '+code)+' · '+title
        column.append(fragment(f'<a class="v24-toc-row" href="#{cid}"><span class="v24-toc-label">{escape(label)}</span><span class="v24-toc-dots" aria-hidden="true"></span><b class="ref-page" data-target="{cid}"></b></a>'))
        anchor=soup.find(id=cid)
        if anchor.get('data-reference-prd') == 'true' or anchor.get('data-custom-contents') == 'true':continue
        # At most 22 entries per column; short indexes use one spacious column.
        for offset in range(0,len(entries),44):
            node=deepcopy(template);index=offset//44
            node['id']=cid.split('-')[0]+'-contents'+(f'-{index+1}' if index else '')
            node['class']=['page','suite-page','v24-contents-page','v24-local-contents']
            for attr in ('data-master-contents','data-section','data-source','data-source-id'):
                node.attrs.pop(attr,None)
            node['data-part-contents']='true';node['data-part-code']=code;node['data-part-label']=title
            c=node.select_one('.content');c.clear()
            c.append(fragment('<h1>Contents'+(' · continued' if index else '')+'</h1>'))
            c.append(fragment(f'<p class="v24-toc-intro">{escape(title)}</p>'))
            batch=entries[offset:offset+44];split=(len(batch)+1)//2
            grid=soup.new_tag('nav',attrs={'class':'v24-toc-grid','aria-label':title+' contents'})
            columns=(batch,) if len(batch)<=16 else (batch[:split],batch[split:])
            if len(columns)==1:grid['class']='v24-toc-grid toc-single-column'
            for col in columns:
                html='<div class="v24-toc-column"><div class="toc-column-label"><span>Section</span><span>Page</span></div>'
                for entry in col:
                    heading=entry.select_one('h1').get_text(' ',strip=True)
                    section=entry.get('data-section','')
                    label=(section+' · ' if section else '')+heading
                    detail=entry.get('data-toc-summary','')
                    subline=f'<small style="display:block;font-size:.72em;font-weight:400;line-height:1.5">{escape(detail)}</small>' if detail else ''
                    html+=f'<a class="v24-toc-row" href="#{entry["id"]}"><span class="v24-toc-label">{escape(label)}{subline}</span><span class="v24-toc-dots" aria-hidden="true"></span><b class="ref-page" data-target="{entry["id"]}"></b></a>'
                grid.append(fragment(html+'</div>'))
            c.append(grid)
            c.append(fragment('<p class="v24-full-contents"><a href="#MASTER-contents">← Blueprint contents</a></p>'))
            header=node.select_one('.ph span')
            if header:header.string='AIAE · '+title
            anchor.insert_after(node);anchor=node
    nav.append(column)
    content.append(nav)
    old=soup.find('style',id='master-contents-style')
    if old:old.decompose()
    style=soup.new_tag('style',id='master-contents-style');style.string=Path(__file__).with_name('master_contents.css').read_text();soup.head.append(style)
    update_contents_numbers(soup)

def page_number_map(soup):
    """Resolve both page IDs and retained section anchors to physical pages."""
    result={}
    for number,page in enumerate(soup.select('main > section.page'),1):
        result[page['id']]=number
        for node in page.select('[id]'):result[node['id']]=number
    return result


def update_contents_numbers(soup):
    pages=soup.select('main > section.page');numbers=page_number_map(soup)
    for i,p in enumerate(pages):
        p['data-page']=str(i+1)
        p.select_one('.pf').clear();p.select_one('.pf').append(fragment(f'<span class="page-number">Page {i+1} of {len(pages)}</span>'))
    for b in soup.select('.ref-page'):b.string=str(numbers[b['data-target']])

def add_overview_pages(soup):
    """Summarise the existing Japan-only scope without changing acceptance authority."""
    bodies=[('MASTER-executive-overview','Executive summary', '''
<p class="executive-eyebrow">AIAE LEAD MANAGEMENT POC · JAPAN VALIDATION</p>
<h2 class="executive-subhead"><span>01</span> What AIAE is</h2>
<div class="executive-definition"><div class="executive-identity"><small>AIAE</small><strong>AI-First Adaptive Engineering</strong><span>Governed engineering platform</span></div><div class="executive-definition-copy"><strong>AIAE turns approved requirements into a reviewable, development-tested application candidate.</strong><p>It coordinates discovery, planning, generation, checks and named human review. This POC tests those capabilities by recreating Japan lead management.</p></div></div>
<div class="executive-pair"><article><small>PLATFORM BEING VALIDATED</small><h3>AIAE Lead Management POC</h3><p>Generate and revise the application from agreed Japan requirements.</p></article><article><small>VALIDATION OUTPUT</small><h3>Japan lead-management POC</h3><p>A usable candidate compared with the existing Japan POC and its 58 UAT cases.</p></article></div>
<h2 class="executive-subhead"><span>02</span> Japan validation sequence</h2>
<div class="executive-steps"><article><small>BASELINE</small><b>01</b><h3>Agree the input</h3><p>MetLife supplies cleaned Japan requirements, permitted test data, the 58 cases and approved API formats.</p></article><article><small>GENERATE</small><b>02</b><h3>Build the candidate</h3><p>AIAE provides a usable interface, code, automated checks and a development-sandbox deployment using mock APIs.</p></article><article><small>REVIEW</small><b>03</b><h3>Compare the result</h3><p>MetLife reviews the exact version against the Japan baseline and records passed, failed and untested cases.</p></article></div>
<div class="executive-outcome"><strong>Executive outcome</strong><p>Determine whether AIAE can generate a comparable Japan POC. After review and handover, AIAE can simulate improvement recommendations from uploaded business and technical results; the platform does not improve itself.</p></div>'''),
('MASTER-responsibility-overview','AIAE stages and improvement', '''
<p class="executive-eyebrow">AIAE LEAD MANAGEMENT POC · JAPAN VALIDATION</p>
<h2 class="executive-subhead"><span>03</span> AIAE delivery · requirements to handover</h2>
<div class="executive-agreement"><strong>Agree before UAT</strong><p>Expected results, permitted differences, pass thresholds, simulation criteria and whether build time will be measured against the Japan POC.</p></div>
<div class="aiae-stage-grid"><article><b>01</b><h3>Requirements</h3><p>Agree cleaned Japan needs, 58 UAT cases, permitted data and API contracts.</p></article><article><b>02</b><h3>Design</h3><p>Define journeys, interface, data mappings, controls and human review gates.</p></article><article><b>03</b><h3>Plan</h3><p>Agree tasks, dependencies, sandbox deployment and checks before generation.</p></article><article><b>04</b><h3>Build</h3><p>Generate and revise the application; deploy to the dev sandbox with mock APIs.</p></article><article><b>05</b><h3>Test &amp; review</h3><p>Run unit/automated checks; MetLife logs pass/fail/untested across 58 cases and decides.</p></article><article><b>06</b><h3>Handover</h3><p>Transfer versioned code, setup and evidence so MetLife can run and change the POC.</p></article></div>
<p class="executive-human-approval"><strong>Human approval at required stages:</strong> AIAE pauses affected work until the named reviewer approves.</p>
<h2 class="executive-subhead"><span>04</span> After handover · simulated improvement</h2>
<p class="executive-lead">After review and handover, MetLife uploads approved business outcomes and technical test results to the AIAE POC. AIAE returns evidence-linked recommendations for the generated Japan application.</p>
<div class="improvement-flow"><article><b>01</b><h3>Upload</h3><p>Supply versioned Japan business and technical result packs.</p></article><article><b>02</b><h3>Assess</h3><p>Compare results with the agreed baseline; flag missing or inconclusive evidence.</p></article><article><b>03</b><h3>Recommend</h3><p>Show proposed process or code changes with reasons, impact, effort and cost.</p></article><article><b>04</b><h3>Review</h3><p>MetLife accepts or rejects each recommendation; only approved changes are rechecked.</p></article></div>
<div class="improvement-boundary"><strong>Simulation boundary</strong><p>Use approved Japan non-production results and test data, not live market outcomes. Recommendations do not change AIAE agents, models or guardrails automatically.</p></div>
<div class="executive-outcome"><strong>Delivery boundary</strong><p>Japan only. Development sandbox and mock business APIs; no live integration, production monitoring or production release.</p></div>''')]
    anchor=soup.find(id='BRD-cover')
    for id,title,body in bodies:
        node=soup.find(id=id)
        if node is None:node=deepcopy(soup.find(id='MASTER-contents'))
        node['id']=id
        node['class']=['page','suite-page','master-page','v24-overview-page','specific-overview']
        for attr in ('data-master-contents','data-source','data-source-id','data-section'):node.attrs.pop(attr,None)
        node['data-part-code']='0';node['data-part-label']='Front matter'
        node.select_one('.content').clear();node.select_one('.content').append(fragment(f'<h1>{title}</h1>'+body))
        eyebrow=node.select_one('.executive-eyebrow')
        if eyebrow:node.select_one('.content').insert(0,eyebrow.extract())
        node.select_one('.ph span').string='AIAE · Executive overview'
        anchor.insert_before(node)
