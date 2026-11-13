"""Keep blueprint prose readable; internal catalogue keys stay in HTML metadata."""
import re
from bs4 import BeautifulSoup

DOC_ID=re.compile(r'\b(?:PRD|TDD|SAD|BRD|RES)-[A-Z0-9][A-Z0-9-]*\b')
CONTROL_NAMES={
 'G01':'Input checks','G02':'Unsafe instructions','G03':'Sensitive data','G04':'Data separation',
 'G05':'Source grounding','G06':'Agent permissions','G07':'Tool actions','G08':'Human reviews',
 'G09':'Scope and version controls','G10':'Design checks','G11':'Output completeness',
 'G12':'Code and package checks','G13':'Protected branches','G14':'Runtime isolation',
 'G15':'Infrastructure access','G16':'Execution limits','G17':'Result traceability',
 'G18':'Action history','G19':'Platform self-improvement exclusion',
}


def replace_paragraph(doc,pid,prefix,text):
    page=doc.find(id=pid)
    if not page:return
    for p in page.select('.content p'):
        if p.get_text(' ',strip=True).startswith(prefix):p.clear();p.append(text);return


def clean_blueprint_references(doc):
    # The stage table describes checks directly, with no external group lookup.
    page=doc.find(id='SAD-EVALUATOR-STAGES')
    if page:
        for t in page.select('table'):
            headers=t.select('thead th')
            if len(headers)==3 and 'catalog' in headers[-1].get_text().lower():
                headers[-1].decompose()
                for row in t.select('tbody tr'):row.find_all(['td','th'],recursive=False)[-1].decompose()
            else:
                for label in list(t.select('.sa-inline-label')):
                    if 'catalog' in label.get_text().lower():
                        for sibling in list(label.next_siblings):sibling.extract()
                        label.decompose()
                for h in t.select('thead th'):
                    if 'catalog' in h.get_text().lower():h.string='Required verification'
    replace_paragraph(doc,'RES-CAPABILITIES','Use the Japan inventory.','Use Japan’s feature inventory. Agree runtime contracts, configuration, rules and expected cases before build. Additional agreed capabilities are new and in scope.')
    replace_paragraph(doc,'SAD-EVALUATORS','An evaluator checks','An evaluator checks one defined output or behaviour and records the result.')
    replace_paragraph(doc,'SAD-EVALUATOR-STAGES','Select the checks needed','Select the checks needed for the request. Agree expected results before running generated code.')
    replace_paragraph(doc,'RES-SAFETY','Use the existing','Verify the platform and generated-application guardrails below. Use the shared operating profile for numeric execution limits.')
    replace_paragraph(doc,'RES-JAPAN','Extend J0/J1','Use the Japan capability matrix and inspected lead_nurturing source to define the validation baseline. Local code is a reference snapshot, not approved Japan policy or proof of successful execution.')
    replace_paragraph(doc,'TDD-BENCHMARK','Ten reproducible','Ten reproducible repository tasks qualify engineering capability separately from the Japan business baseline and the 58-case UAT review. QA approves protected expected results before generation.')

    replace_paragraph(doc,'TDD-CHANGE-CASES','V0.1 H-','Use these change cases within the current lead-management scope. Agree applicable rules and expected outcomes; record a reason for any omitted case.')
    replace_paragraph(doc,'TDD-SIMULATION-CASES','V0.1 O-','Use approved Japan fixtures and simulated outcomes, not live market results. AIAE identifies a pattern, supporting evidence and likely cause; weak evidence is inconclusive.')
    # The simulation boundary already has its own section and control row.
    page=doc.find(id='SAD-GUARDRAILS-HANDOVER')
    if page:
        for card in list(page.select('article')):
            if card.get_text(' ',strip=True).startswith('Blueprint distinction'):card.decompose()
    # In the traceability register, the verification text is useful; the list of
    # internal HTML section keys is not. Keep the behaviour without that lookup.
    for page in doc.select('section[id^="TDD-TRACE-PLATFORM-"]'):
        for table in page.select('table'):
            for h in table.select('thead th'):
                if h.get_text(strip=True)=='Technical sections':h.string='Verification and handover evidence'
            for row in table.select('tbody tr'):
                cells=row.find_all(['td','th'],recursive=False)
                if len(cells)<2:continue
                first=cells[0];text=first.get_text(' ',strip=True)
                if ' · PRD-' in text:
                    first['data-requirement-source']=text.split(' · ',1)[1]
                    first.clear();first.append(text.split(' · PRD-',1)[0])
                body=cells[1];detail=body.select_one('.td-secondary-field')
                if detail and DOC_ID.search(body.get_text(' ',strip=True)):
                    proof=BeautifulSoup(str(detail),'html.parser').select_one('.td-secondary-field')
                    label=proof.find('b',recursive=False)
                    if label:label.decompose()
                    text=proof.get_text(' ',strip=True)
                    body['data-technical-sections']=' '.join(DOC_ID.findall(body.get_text(' ',strip=True)))
                    body.clear();body.append(text)

    # Descriptive labels replace catalogue IDs; IDs remain available to tooling.
    for page in doc.select('main > section.page'):
        pid=page.get('id','')
        for row in page.select('.content tbody tr'):
            cells=row.find_all(['td','th'],recursive=False)
            if not cells:continue
            first=cells[0];label=first.get_text(' ',strip=True)
            match=re.match(r'^([GR]\d{2})\s*·\s*(.+)$',label)
            if match and pid.startswith('SAD-'):
                row['data-control-id']=match.group(1);first.clear();first.append(match.group(2))
            if pid=='SAD-EVALUATORS' and label in ['R · Rule','E · Execution','J · Model judge']:
                first.string={'R · Rule':'Rule checks','E · Execution':'Execution checks','J · Model judge':'Model judge'}[label]
            if pid=='RES-SAFETY':
                group=re.match(r'^([GR]\d{2}[–-][GR]\d{2})\s*·\s*(.+)$',label)
                if group:row['data-control-group']=group.group(1);first.clear();first.append(group.group(2).replace('/',' and ').capitalize())
            # Named benchmark/replay tasks retain their names; only keys move.
            match=re.match(r'^([BO]-\d{2})\s*·\s*(.+)$',label)
            if match:row['data-case-id']=match.group(1);first.clear();first.append(match.group(2).capitalize())
            if pid.startswith(('TDD-CHANGE-CASES','TDD-SIMULATION-CASES')) and re.fullmatch(r'[HO]-\d{2}',label) and len(cells)==2:
                detail=cells[1].select_one('.td-secondary-field')
                if detail:
                    title=' '.join(str(n).strip() for n in cells[1].contents if not getattr(n,'name',None)).strip()
                    if title:
                        row['data-case-id']=label;first.clear();first.append(title)
                        proof=BeautifulSoup(str(detail),'html.parser').select_one('.td-secondary-field')
                        b=proof.find('b',recursive=False)
                        if b:b.decompose()
                        cells[1].clear();cells[1].append(proof.get_text(' ',strip=True))
            if pid.startswith('TDD-CHANGE-CASES'):
                heads=page.select('thead th')
                if len(heads)==2:heads[0].string='Change request';heads[1].string='Expected behaviour'
            if pid.startswith('TDD-SIMULATION-CASES'):
                heads=page.select('thead th')
                if len(heads)==2:heads[0].string='Observed pattern';heads[1].string='Expected proposal'
            if pid.startswith('TDD-RISKS'):
                match=re.match(r'^(R\d+)\s*·\s*(.+)$',label)
                if match:row['data-risk-id']=match.group(1);first.clear();first.append(match.group(2))
        for small in page.select('.content small'):
            text=small.get_text(' ',strip=True)
            match=re.match(r'^((?:BE|LIB|FE(?:-R)?|CLI)-?\d{2})\s*·\s*(.+)$',text)
            if match:small['data-reference-id']=match.group(1);small.clear();small.append(match.group(2))

    page=doc.find(id='RES-TESTS')
    if page:
        for row in page.select('tbody tr'):
            c=row.find(['th','td'],recursive=False)
            if c.get_text(strip=True).startswith('F8 / F9'):c.string='Japan rule and connector changes'
            elif c.get_text(strip=True).startswith('F10 / F11 / F12'):c.string='Workflow upgrades and simulation safety'
    # Resolve remaining document keys to meaningful headings without adding links.
    def heading(match):
        target=doc.find(id=match.group(0))
        if target:
            page=target if target.name=='section' else target.find_parent('section',class_='page')
            if page and page.h1:return page.h1.get_text(' ',strip=True)
        return {'PRD-BASELINE-DECISIONS':'the product qualification criteria','TDD-TRACE':'the product verification map'}.get(match.group(0),'the agreed requirements')

    replacements={
      'F8: revise':'Revise','F9: add':'Add','F10: upgrade':'Upgrade','F11: reject':'Reject','F12: promote':'Promote',
      'Exercise Acceptance and validation evidence workload':'Exercise the agreed acceptance workload',
      'Use the isolated build and test runtime isolation, current gateway policy and the shared operating profile.':'Enforce build/test isolation, gateway policy and the shared operating profile.',
      'Apply the proposed qualification target in PRD-BASELINE-DECISIONS; record its approval before execution. Engineering + QA agree targets before execution and record qualification separately; no results are asserted.':'Engineering and QA agree qualification targets before execution, record approval and report qualification separately; no results are asserted.',
      'Apply the proposed qualification target in Purpose and scope; record its approval before execution. Engineering + QA agree targets before execution and record qualification separately; no results are asserted.':'Engineering and QA agree qualification targets before execution, record approval and report qualification separately; no results are asserted.',
      'Reject excluded chatbot/scoring/live-connection requests.':'Reject chatbots, new model creation/training and unapproved connections.',
      'Do not build a regional master schema from the whole catalogue. Use only the entities and fields needed by the agreed request.':'Use only the entities and fields needed by the agreed request; do not build a regional master schema.',
      'rather than bypassing the catalogue.':'rather than bypassing the agreed product scope.',
      'Automatic hold catalogue':'Automatic hold triggers',
      'P01–P10 are new and in scope.':'The additional agreed capabilities are new requirements and in scope.',
      '; use R01–R08.':'.',
      'All components inherit R01–R08 and region/project boundaries.':'All components enforce the generated-application guardrails and region/project boundaries.',
      'R01–R08 apply to the selected lead-management demonstration.':'Apply these controls to the selected lead-management demonstration.',
      'TDD-Development environment':'the isolated build and test runtime',
      'Run B-01–B-10 before claiming coding qualification.':'Run the protected coding benchmark before claiming qualification.',
      'Five gates: G1 content review; G2 persona review; G3 revival campaign approval; G4 sales handoff review; G5 near-threshold score review.':'Five gates: content review, persona review, revival campaign approval, sales handoff review and near-threshold score review.',
      'G08 follows':'Human review follows','G16 limits execution; it is not project budgeting.':'Execution limits constrain runs; they are not project budgeting.','G18 records run results':'Run history records results','G19 excludes platform self-improvement.':'Platform self-improvement remains excluded.',
      'G01–G19':'platform guardrails','R01–R08':'generated-application guardrails',
      'J0/J1':'the Japan baseline and qualification decisions',
      'approve J0,':'approve the Japan baseline,',
      'coordinate J0, scope':'coordinate the Japan baseline, scope',
      'the shared development operating profile (TDD-PROFILE)':'the shared development operating profile',
      'G17 is traceability here, not the tracker’s separate coverage-percentage claim.':'',
      'Extends the seven core features in TDD-TRACE.':'These requirements extend the core platform features.',
    }
    for page in doc.select('main > section.page'):
        for node in list(page.select_one('.content').find_all(string=True)):
            if node.find_parent(['svg','script','style','code','pre']):continue
            old=str(node);text=old
            for a,b in replacements.items():text=text.replace(a,b)
            # The clause already names the operating profile; remove its key.
            text=text.replace(' (TDD-PROFILE)','')
            for key,name in CONTROL_NAMES.items():text=re.sub(r'\b'+key+r'\b',name,text)
            text=re.sub(r'\bF(?:8|9|10|11|12):\s*','',text)
            text=DOC_ID.sub(heading,text)
            if text!=old:node.replace_with(text)
    return doc
