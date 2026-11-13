"""Refine the current Technical Design without restoring historic suite content."""
from pathlib import Path
from copy import deepcopy
from html import escape
import json,re
from bs4 import BeautifulSoup
from master_contents import update_contents_numbers

ROOT=Path(__file__).resolve().parent.parent
SOURCE=Path(__file__).resolve().parent

def html(text):return BeautifulSoup(text,'html.parser')
def text(node):return node.get_text(' ',strip=True)
def alias(soup,id):return soup.new_tag('span',id=id,attrs={'class':'layout-section-anchor'})
def content(page,title,body):
    c=page.select_one('.content');c.clear();c.append(html('<h1>'+escape(title)+'</h1>'+body));page['class']=list(dict.fromkeys(page.get('class',[])+['td-editorial-page']))
    return c

def refine():
    path=ROOT/'AIAE_Master_Sign_Off.html';s=BeautifulSoup(path.read_text(),'html.parser')
    if s.find(id='technical-editorial-style'):raise RuntimeError('This refinement has already been applied; edit the current document rather than reapplying.')
    before=[p['id'] for p in s.select('main > section.page[data-part-code="4"]')]
    pages={p['id']:p for p in s.select('main > section.page[data-part-code="4"]')}
    report={'before_technical_pages':len(pages),'consolidations':[],'sequence':[]}
    # Purpose is stated once. The original label definitions join the glossary.
    definitions=[deepcopy(r) for r in pages['TDD-01'].select('tbody > tr')]
    glossary=pages['TDD-glossary'];glossary['class']=list(dict.fromkeys(glossary.get('class',[])+['td-editorial-page']))
    glossary.select_one('table')['class']+=['te-glossary-table']
    # The former purpose bookmark follows the consolidated purpose page.
    glossary.select_one('tbody').extend(definitions)
    pages['TDD-01'].decompose();del pages['TDD-01']
    content(pages['TDD-SUMMARY'],'Purpose and delivery scope','''
<p class="te-lead">Build AIAE and validate it by generating a comparable Japan lead-management POC from cleaned, agreed Japan requirements.</p>
<div class="te-outcomes"><article><small>Engineering platform</small><h2>AIAE Lead Management POC</h2><p>A governed workspace for discovery, design, planning, code generation, development checks and named human review.</p></article><article><small>Validation application</small><h2>Generated Japan POC</h2><p>A runnable application with a usable interface, traceable requirements and actual check results for MetLife to review.</p></article></div>
<h2>From approved inputs to an identified handover</h2>
<ol class="te-path"><li><b>01 · Agree</b>Requirements, permitted sources and expected results.</li><li><b>02 · Generate</b>Versioned designs, application code and configuration.</li><li><b>03 · Check</b>Run development checks against the exact application version.</li><li><b>04 · Hand over</b>Transfer code, setup instructions, results and known limits.</li></ol>
<table class="td-table suite-table"><thead><tr><th>Responsibility</th><th>Delivery boundary</th></tr></thead><tbody>
<tr><th>AIAE</th><td>Clarify the approved request, design and generate the application, preserve versions and perform development checks.</td></tr>
<tr><th>MetLife</th><td>Supply business inputs, approved technology and required review processes. Own formal QA/UAT, acceptance and delivery after handover.</td></tr>
</tbody></table><aside class="te-boundary"><b>Scope control.</b> The BRD defines business needs; the PRD defines delivery scope and status. Technical Design implements that scope. Design proposals and unresolved inputs require confirmation before related work proceeds; planned checks are not evidence of completed delivery.</aside>
''')
    pages['TDD-SUMMARY'].h1.insert_after(alias(s,'TDD-01'))
    report['consolidations'].append({'from':['TDD-SUMMARY','TDD-01'],'into':['TDD-SUMMARY','TDD-glossary'],'reason':'One purpose statement; design-status definitions retained in the glossary.'})
    # Combine agent responsibility, actual stage output and release gate into
    # one six-stage flow. Each step appears once, on one of two readable pages.
    agent_steps=pages['TDD-AGENT-MAP'].select('ol > li')
    contract_steps=pages['TDD-STAGE-CONTRACT'].select('ol > li')+pages['TDD-STAGE-BUILD-HANDOVER'].select('ol > li')
    controls=[
      'Bind source hashes before model calls. Unsafe or unreadable input holds affected work.',
      'Business answers resolve missing rules; agents cannot invent approval.',
      'Validate schema and technology before generation.',
      'Tool permissions apply on every call; conflicting human edits stop the write.',
      'Repairs produce a new POC build; rerun affected checks. An AI review cannot substitute for execution.',
      'MetLife receives the package and owns formal QA/UAT and subsequent delivery.'
    ]
    output=[]
    for i,(role,contract) in enumerate(zip(agent_steps,contract_steps)):
        body=contract.select_one('.td-step-body');paras=body.find_all('p',recursive=False)
        role_name=text(role.p.b);inputs=text(role.p).split('→')[0].replace(role_name,'',1).strip()
        stage=text(contract.h2);li=html(f'<li><span class="te-step-number">{i+1:02d}</span><div><h2>{escape(stage)}</h2><p class="te-role">{escape(role_name)}</p><p><b>Input:</b> {escape(inputs.removeprefix("Read "))}.</p><p><b>Output:</b> {paras[0].decode_contents()}</p><p class="te-gate"><b>Release condition:</b> {paras[1].decode_contents()}</p><p class="te-control">{escape(controls[i])}</p></div></li>').li
        if i==3:li.find('div',recursive=False).insert(0,alias(s,'TDD-STAGE-BUILD-HANDOVER'))
        output.append(li)
    for pid,title,start,end in [('TDD-AGENT-MAP','Delivery workflow · context to plan',0,3),('TDD-STAGE-CONTRACT','Delivery workflow · build to handover',3,6)]:
        c=content(pages[pid],title,'<p>Each stage uses current, permitted inputs and releases only the work whose checks and required decisions are complete.</p>')
        flow=s.new_tag('ol',attrs={'class':'te-stage-flow'});flow.extend(output[start:end]);c.append(flow)
        if start==0:c.append(html('<aside class="te-boundary"><b>Human approval at required stages.</b> Hold affected work until the named reviewer approves the exact output version. Required MetLife reviews cannot be disabled.</aside>'))
        else:c.append(html('<aside class="te-boundary"><b>Shared execution boundary.</b> All roles use the same workflow service. Agents cannot change their services, models or controls. Missing information pauses related work; failed checks return to the responsible stage.</aside>'))
    # Preserve inactive-role scope once in the detailed agent reference, with
    # names rather than catalogue numbers.
    matrix=pages['TDD-SUMMARY'].select_one('.content')
    matrix.append(html('<p class="te-reference-note">Architecture, Architecture Review, Technical Monitoring and Business Performance are inactive reference roles. Automated architecture workflows and platform self-improvement are excluded; these roles have no active execution flow.</p>'))
    pages['TDD-STAGE-BUILD-HANDOVER'].decompose();del pages['TDD-STAGE-BUILD-HANDOVER']
    report['consolidations'].append({'from':['TDD-AGENT-MAP','TDD-STAGE-CONTRACT','TDD-STAGE-BUILD-HANDOVER'],'into':['TDD-AGENT-MAP','TDD-STAGE-CONTRACT'],'reason':'Responsibilities, inputs, outputs and release conditions now form one six-stage flow.'})
    pages['TDD-04'].h1.string='Source intake, requirements and expected cases'
    pages['TDD-CONTROL-FLOW'].h1.string='Controls applied at every stage'
    pages['TDD-SETUP-READINESS'].h1.string='Implementation readiness and prerequisites'
    pages['RES-TRIGGERS'].h1.string='Automatic holds and recovery conditions'
    # Platform requirement traceability is omitted by product decision.
    trace_ids=[f'TDD-TRACE-PLATFORM-{i}' for i in range(1,6)]
    for pid in trace_ids:
        if pid in pages:pages[pid].decompose();del pages[pid]
    newpages=[]
    report['removed_platform_traceability']=trace_ids
    # Keep source links on package names instead of a repeated Reference/Source
    # line under every description.
    links=0
    for p in pages.values():
        for row in p.select('.library-register tbody tr'):
            detail=row.select_one('.td-secondary-field');name=row.select_one('th b')
            if not detail or not name:continue
            link=detail.find('a')
            if link:
                a=s.new_tag('a',href=link['href']);a.extend([x.extract() for x in list(name.contents)]);name.append(a);links+=1
            detail.decompose()
    report['library_links_consolidated']=links
    # Existing balanced pages are kept intact; move whole sections, never
    # separate continuation fragments from their preceding topic.
    old_chapters={}
    for p in pages.values():
        if p.get('data-technical-chapter'):old_chapters.setdefault(p['data-technical-chapter'],[]).append(p)
    workflow_order=['TDD-AGENT-MAP','TDD-STAGE-CONTRACT','TDD-04','TDD-STAGE-RULES','TDD-CONTROL-FLOW','TDD-REVIEWS','RES-REVIEWS','TDD-ORCHESTRATION','TDD-HOLD-ROUTING','RES-PAUSE','RES-TRIGGERS','RES-UPGRADES']
    chapters=[
      ('Purpose and implementation boundaries',[pages['TDD-SUMMARY'],pages['TDD-NEW']]),
      ('Delivery workflow and human approvals',[pages[x] for x in workflow_order]),
      ('Data model, storage and integrity',old_chapters['03']),
      ('Workspace, APIs and run lifecycle',old_chapters['04']),
      ('Application generation and code review',old_chapters['05']),
      ('Models, APIs and tools',old_chapters['06']),
      ('Access and security',[pages['RES-PERSONAS']]+old_chapters['07']),
      ('Development deployment and operation',old_chapters['09']),
      ('Quality checks and Japan validation',old_chapters['08']),
      ('Delivery readiness and handover',[pages['TDD-SETUP-READINESS']]+old_chapters['10']),
      ('Post-handover improvement simulation',old_chapters['11']),
      ('Agent flows and change scenarios',old_chapters['12']),
      ('Verification, technical reference and glossary',[pages['TDD-TRACE']]+newpages+[p for p in old_chapters['13'] if p['id']!='TDD-TRACE' and p not in newpages]),
    ]
    ordered=[p for _,part in chapters for p in part];assert len({p['id'] for p in ordered})==len(ordered)
    expected=set(pages)-{'TDD-cover','TDD-contents'};assert {p['id'] for p in ordered}==expected,expected-{p['id'] for p in ordered}
    anchor=pages['TDD-contents']
    for n,(title,part) in enumerate(chapters,1):
        for p in part:
            p['data-technical-chapter']=f'{n:02d}'
            for kicker in list(p.select('.content > .td-kicker')):kicker.decompose()
            p.select_one('.content').insert(0,html(f'<p class="td-kicker">Technical design / {n:02d} · {escape(title)}</p>'))
            if 'layout-flow' in p.get('class',[]):p.h1.string=title+(' · continued' if p is not part[0] else '')
            anchor.insert_after(p.extract());anchor=p
        report['sequence'].append({'chapter':n,'title':title,'first':part[0]['id'],'last':part[-1]['id'],'pages':len(part)})
    # Contents ranges use physical first/last pages, so continuation fragments
    # cannot disappear from a displayed range.
    toc=pages['TDD-contents'];c=toc.select_one('.content');c.clear()
    c.append(html('<h1>Contents</h1><p class="v24-toc-intro">Technical Design</p><nav class="v24-toc-grid toc-single-column" aria-label="Technical Design contents"><div class="v24-toc-column"><div class="toc-column-label"><span>Section</span><span>Pages</span></div></div></nav>'))
    col=c.select_one('.v24-toc-column')
    for n,(title,part) in enumerate(chapters,1):
        first,last=part[0]['id'],part[-1]['id']
        col.append(html(f'<a class="v24-toc-row" href="#{first}"><span class="v24-toc-label"><span class="td-toc-index">{n:02d}</span>{escape(title)}</span><span class="v24-toc-dots" aria-hidden="true"></span><b class="td-toc-range"><span class="ref-page" data-target="{first}"></span><span aria-hidden="true">–</span><span class="ref-page" data-target="{last}"></span></b></a>'))
    for ident in ['TDD-contents-2','TDD-contents-3']:c.append(alias(s,ident))
    c.append(html('<p class="v24-full-contents"><a href="#MASTER-contents">← Blueprint contents</a></p>'))
    style=s.new_tag('style',id='technical-editorial-style');style.string=(SOURCE/'technical_editorial.css').read_text();s.head.append(style)
    update_contents_numbers(s);path.write_text(str(s))
    report['after_technical_pages']=len(s.select('main > section.page[data-part-code="4"]'))
    (ROOT/'AIAE_Technical_Sequence_Refinement.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':refine()
