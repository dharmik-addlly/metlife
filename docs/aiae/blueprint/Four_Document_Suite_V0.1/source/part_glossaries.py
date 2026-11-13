"""Short, part-specific reading aids; no shared glossary appendix."""
from copy import deepcopy
from pathlib import Path
from html import escape
from bs4 import BeautifulSoup

GLOSSARIES=[
 ('BRD-glossary','1','Business Requirements','Business glossary','PRD-cover',[
  ('Lead','A prospective sales opportunity recorded for follow-up.'),
  ('Lead management','The journey from traffic and lead capture through qualification, follow-up and a recorded sale or non-sale outcome.'),
  ('New customer','A prospect who does not yet have an established customer relationship.'),
  ('Existing customer','A customer with an established relationship, whose data may be used only for permitted purposes.'),
  ('Agent-led channel','Lead intake and follow-up involving a human insurance agent or advisor.'),
  ('Japan baseline','The agreed Japan requirements, reference behaviour and test cases used to assess the generated application.'),
  ('Business gap','A difference between current practice and the required business outcome, assessed before build.'),
  ('POC · Proof of concept','A controlled demonstration used to validate feasibility and agreed behaviour; it does not establish production readiness.'),
  ('UAT · User acceptance testing','MetLife-led review of the generated result against agreed business expectations and the existing 58 Japan cases.')]),
 ('PRD-glossary','2','Product Requirements','Product glossary','SAD-cover',[
  ('Delivery status','A feature’s recorded scope or delivery position. The delivery-status definitions specify the evidence needed for each label.'),
  ('Acceptance criteria','Agreed, observable results used to decide whether a requirement has been met.'),
  ('Context package','Editable requirements, workflows, rules, controls, integrations and implementation plans used to guide generation.'),
  ('Workflow','An ordered set of tasks, rules and review points for a project.'),
  ('Human gate','A configured review, approval or escalation point. Optional settings cannot waive mandatory MetLife controls.'),
  ('Configuration','Agreed settings and business rules used to adapt the generated application.'),
  ('Code-difference review','A comparison showing added, changed and deleted code between a baseline and a proposed version.'),
  ('Simulation','Controlled replay using Japan test data to assess proposed business-process changes; it is not platform self-improvement.'),
  ('Handover','Transfer of source code, configuration, documentation and operating knowledge so MetLife can operate the delivered POC independently.')]),
 ('SAD-glossary','3','Solution Architecture and Infrastructure','Architecture glossary','TDD-cover',[
  ('API · Application programming interface','An agreed interface through which systems exchange requests and responses.'),
  ('API contract','The endpoint, method, request and response formats, authentication and error behaviour required for an integration.'),
  ('Mock integration','A simulated service that returns agreed test responses without connecting to a live business system.'),
  ('Sandbox','The approved development environment used to build, deploy and validate the POC.'),
  ('Platform runtime','The services and execution environment that run AIAE itself.'),
  ('Generated-application runtime','The separate environment that runs the Japan application produced by AIAE.'),
  ('Workspace','An access boundary for authorised projects, users and data.'),
  ('Data isolation','Separation of records, credentials and permissions between the platform, generated application and projects.'),
  ('Deployment','Installation of an identified application version in the controlled development environment.')]),
 ('TDD-glossary','4','Technical Design','Technical glossary','INFRA-appendix',[
  ('Agent','A specialised task in the shared engineering workflow, with defined inputs, outputs, tools and authority.'),
  ('Run','A durable record of a submitted command, its state and execution progress.'),
  ('Artifact','A source or generated output tracked through metadata; its stored file is identified separately.'),
  ('Checkpoint','Saved workflow state used to pause, resume or recover execution.'),
  ('Commit SHA','The identifier of an exact source-code revision in the repository.'),
  ('Candidate','The exact code, configuration and check references proposed for review or handover.'),
  ('Idempotency','Handling repeated submissions without creating duplicate operations or side effects.'),
  ('Schema','The defined fields, data types, relationships and validation rules for stored or exchanged data.'),
  ('Migration','A versioned change to a database schema.'),
  ('Contract test','A check that request and response behaviour matches the agreed interface.'),
  ('Regression test','A check that previously expected behaviour still works after a change.'),
  ('CI/CD','Continuous integration and delivery: automated build, checks and controlled deployment of an approved version.')])]

def add_part_glossaries(soup):
    for id,code,part,title,before,rows in GLOSSARIES:
        page=soup.find(id=id)
        if not page:
            page=deepcopy(soup.find(id='MASTER-signoff'))
            page['id']=id
            for attr in ('data-master-contents','data-source','data-source-id','data-section','data-continuation-of'):page.attrs.pop(attr,None)
        page['class']=['page','suite-page','part-glossary-page','clean-reading-page']
        page['data-part-code']=code;page['data-part-label']=part
        page.select_one('.ph span').string=part+' · Terminology'
        c=page.select_one('.content');c.clear()
        html=f'<h1>{title}</h1><p class="part-glossary-intro">Key terms used in {escape(part)}.</p><table class="part-glossary-table"><thead><tr><th scope="col">Term</th><th scope="col">Meaning here</th></tr></thead><tbody>'
        html+=''.join(f'<tr><th scope="row">{escape(term)}</th><td>{escape(meaning)}</td></tr>' for term,meaning in rows)
        html+='</tbody></table>'
        if code=='2':html+='<p class="part-glossary-link"><a href="#PRD-status">Delivery-status definitions →</a></p>'
        c.append(BeautifulSoup(html,'html.parser'))
        soup.find(id=before).insert_before(page.extract())
    prior=soup.find('style',id='part-glossary-style')
    if prior:prior.decompose()
    style=soup.new_tag('style',id='part-glossary-style');style.string=Path(__file__).with_suffix('.css').read_text();soup.head.append(style)
