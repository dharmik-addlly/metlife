"""Apply the user's confirmed Japan-only POC boundary to a master document."""
import re
from lead_management_focus import apply_lead_management_focus

REPLACEMENTS = {
 'Japan, Korea, China, India and Bangladesh': 'Japan, Korea, China and Bangladesh',
 'Japan and India portability tests are included. Further market delivery and new regional installations require separate decisions.': 'Japan is the sole POC market. Further market validation, delivery and regional installations require separate scope decisions.',
 'September baseline, Japan/India portability, context packages, human gates, simulation, API integration and generated-code updates.': 'Platform baseline, Japan POC validation, context packages, human gates, simulation, API integration and generated-code updates.',
 'generate and revise lead-management solutions and stress-test portability against Japan and India.': 'generate and revise lead-management solutions for the Japan POC. Regional reuse remains a platform design objective; other-market validation is outside this POC.',
 'Run Japan and India lead-management scenarios using a shared platform baseline and separate market packages; identify common assets and local extensions.': 'Run the approved Japan lead-management scenarios and identify reusable platform assets. Validation in another market requires separately approved scope.',
 'Stress-test the common platform against both Japan and India, varying workflows, data, technology and compliance requirements. Keep each market’s configuration and data separate. Demonstrate supported differences in the development sandbox and record unsupported differences, dependencies and required extensions; no live regional rollout is implied.': 'Design the common platform to accommodate market-specific workflows, data, technology and compliance requirements, with separate configurations and data. This POC validates the Japan requirements in the development sandbox. Cross-market portability demonstrations and regional rollout require separately approved scope.',
 'Agree Japan/India scenarios before testing. Vary workflow, data schema, approved technology/API contract and compliance rule; record passed, failed and untested checks for each market.': 'Agree the Japan scenarios, expected results and permitted differences before testing. Record passed, failed and untested checks; do not claim cross-market portability from Japan-only results.',
 'Deploy and validate the platform within MetLife-managed infrastructure, including India-hosted environments where required.': 'Deploy and validate the Japan POC within the approved MetLife-managed development environment.',
 'Agree the Japan and India stress-test cases, expected results, environment and evidence owners before demonstration. The existing 58-case Japan UAT pack remains intact; India portability checks are a separate validation set.': 'Agree the Japan cases, expected results, environment and evidence owners before demonstration. The existing 58-case Japan UAT pack remains intact. Cross-market portability testing is outside this POC.',
 'Other languages need their own market-approved pack; India stress testing does not silently authorise a new language.': 'Other languages need their own market-approved pack and separately agreed validation scope.',
 'Stress-test the common platform against Japan and India using locally confirmed scenarios; separate configurations and data.': 'Use the approved Japan scenarios to validate project, workflow and version separation; keep configurations and data isolated. Validation in another market requires separate scope.',
 'Stress-test separate Japan and India projects with different workflows, data, technology and compliance rules. Record expected/actual results; a change in one must not affect the other.': 'Use separate projects for approved Japan workflows and versions. Record expected/actual results; a change in one project must not affect the other. This demonstrates project isolation, not cross-market portability.',
 'Japan: run the foundation journey and compare candidate v2 with v1. India: stress-test a locally confirmed workflow, input schema, API contract and consent rule against the same platform baseline. Agree expected differences, record results and keep both markets’ data separate. This is POC portability validation, not a claim about current market practice or live rollout.': 'Japan: run the foundation journey and compare candidate v2 with v1. Keep a second Japan project isolated while reviewing an approved change in the first. Record expected differences and regression results. The workspace design supports future market packages; no additional market demonstration or live rollout is included.',
 'Japan/India portability is included; further market delivery requires separate scope.': 'Japan is the sole POC market; further market validation and delivery require separate scope.',
 'Japan and India fixtures remain separate.': 'Japan fixture sets remain separated by project and version.',
 'Trace Japan foundation to protected cases; stress-test Japan/India workflow, data, technology and compliance differences with isolated packages.': 'Trace the Japan foundation to protected cases and approved workflow, data, technology and compliance requirements. Verify isolated project packages; cross-market validation requires separate scope.',
 'MetLife-managed dev hosting, including India where agreed; clean install, run, modify, recover and knowledge-transfer receipt.': 'Approved MetLife-managed development hosting for the Japan POC; clean install, run, modify, recover and knowledge-transfer receipt.',
 ' India needs its own locally approved pack.': '',
 'No unagreed market delivery or live rollout. Japan/India sandbox portability tests are included.': 'Japan is the sole POC market. India discovery, localisation, hosting validation and portability tests are out of scope.',
 'Japan is the sole POC market. India-specific discovery, localisation, hosting validation and portability testing are out of scope. Other-market delivery and live rollout require separate scope approval.': 'Japan is the sole POC market. India discovery, localisation, hosting validation and portability tests are out of scope.',
 'Japan/India portability is included; new regional installations need separate activation approval.': 'Additional-market validation and new regional installations require separate scope and activation approval.',
 'India measures are a portability/engineering assessment; no live market conversion target is introduced.': 'Japan POC measures do not establish cross-market portability or live market conversion uplift.',
 'India agent-led routing with supplied scores → existing scoped feature. India live scoring call → mock adapter now, live connection separately. Bangladesh chatbot → excluded; route to a separate custom build or future scope decision. Unknown request → Priscilla/Agnisha decision, never automatic inclusion.': 'Japan agent-led routing with supplied scores → existing scoped feature. A live scoring call → excluded; use the approved mock contract in this POC. Chatbots → excluded; require a separate scope decision. A new-market request → separate Priscilla/Agnisha scope decision, never automatic inclusion.',
 'For Japan and India list each required feature’s route, endpoint alias, availability test, quota and fallback.': 'For the Japan POC, list each required feature’s route, endpoint alias, availability test, quota and fallback.',
 'Japan / India retention': 'Japan retention',
 'Both use the seven classes in': 'Use the seven classes in',
 'Extend planned checks with Japan/India portability, one minor end-to-end generated-code change, simulation, ten-task benchmark and selected security/load/restore cases.': 'Extend planned Japan checks with one minor end-to-end generated-code change, simulation, ten-task benchmark and selected security/load/restore cases.',
 'approved Japan fixtures; Japan/India portability; supplied scores;': 'approved Japan fixtures; Japan-only POC validation; supplied scores;',
 'Illustrative market examples': 'Illustrative Japan project examples',
}

def apply_japan_scope(soup):
    changed=set()
    for link in list(soup.select('a[href="#BRD-INDIA-EVIDENCE"]')):
        link.decompose()
    evidence=soup.find(id='BRD-INDIA-EVIDENCE')
    if evidence:
        evidence.decompose();changed.add('BRD-INDIA-EVIDENCE (removed)')
    for row in list(soup.select('tbody tr')):
        cell=row.find(['td','th'])
        if cell and cell.get_text(' ',strip=True) in ('India language matrix','India privacy pack','India portability'):
            changed.add(row.find_parent('section')['id']);row.decompose()
    for node in list(soup.main.find_all(string=True)):
        if node.parent.name in ('style','script'):continue
        old=str(node);new=old
        for before,after in REPLACEMENTS.items():new=new.replace(before,after)
        if old!=new:
            page=node.find_parent('section')
            if page:changed.add(page.get('id',''))
            node.replace_with(new)
    changed.update(apply_lead_management_focus(soup))
    # All remaining India references must be the explicit exclusion, never a requirement.
    for node in soup.main.find_all(string=re.compile('india',re.I)):
        if node.parent.name in ('style','script'):continue
        page=node.find_parent('section')
        assert page and page.get('id','').startswith('OOS-PRD-scope'), str(node)
        assert 'out of scope' in str(node).lower(), str(node)
    return sorted(changed)
