"""Short infrastructure list: component, named tool and reason for using it."""
from content import p, table


def tool(name, url):
    return f'<a href="{url}">{name}</a>'


AZURE = 'https://learn.microsoft.com/en-us/azure/'
OPENAI = 'https://developers.openai.com/api/docs/models'
CLAUDE = 'https://platform.claude.com/docs/en/models/overview'

def component_table(groups):
    body = ''
    for number, (title, rows) in enumerate(groups, 1):
        body += f'<tbody><tr class="infra-group"><th colspan="3" scope="rowgroup"><span>{number:02}</span>{title}</th></tr>'
        body += ''.join('<tr class="infra-component">'+''.join(f'<td>{cell}</td>' for cell in row)+'</tr>' for row in rows)
        body += '</tbody>'
    return '<table class="suite-table infra-components"><colgroup><col/><col/><col/></colgroup><thead><tr><th scope="col">Component</th><th scope="col">Tool / service</th><th scope="col">Why needed</th></tr></thead>'+body+'</table>'


PAGES = [
    ('INFRA-AIAE', 'AIAE infrastructure components',
     p('Infrastructure for AIAE and generated POCs. MetLife confirms the services and provisions the resources.')
     + component_table([
         ('Hosting and execution', [
             ('Application hosting', tool('Azure Kubernetes Service (AKS)', AZURE+'aks/what-is-aks'),
              'Runs the workspace, API and agent workers.'),
             ('Build and test execution', 'Isolated jobs on AKS',
              'Runs generated code with CPU, memory and network limits; no access to platform secrets.'),
             ('Application network', tool('Azure VNet + private endpoints', AZURE+'private-link/private-endpoint-overview')+'<small>Approved ingress, DNS and HTTPS</small>',
              'Provides the application entry point and permitted service connections. Ingress choice is pending.'),
         ]),
         ('Data and secrets', [
             ('Platform database', tool('Azure Database for PostgreSQL', AZURE+'postgresql/overview')+'<small>Flexible Server</small>',
              'Stores project records, run history and workflow checkpoints.'),
             ('File storage', tool('Azure Blob Storage', AZURE+'storage/blobs/storage-blobs-introduction'),
              'Stores source documents, generated files and handover packages.'),
             ('Secrets', tool('Azure Key Vault', AZURE+'key-vault/general/overview'),
              'Stores keys, credentials and certificates outside application code.'),
             ('Background queue', tool('Azure Service Bus', AZURE+'service-bus-messaging/service-bus-messaging-overview')+'<small>Optional · decision pending</small>',
              'Optional worker queue. The current workflow uses PostgreSQL; confirm before provisioning.'),
         ]),
         ('AI and monitoring', [
             ('AI model access', 'MetIQ',
              'Provides approved models for requirements, planning, coding and review.'),
             ('AI tracing and evaluation', tool('LangSmith', 'https://docs.langchain.com/langsmith/observability')+'<small>Hosting choice pending</small>',
              'Traces agent steps and model outputs to diagnose errors and evaluate quality.'),
             ('Application monitoring', tool('Azure Monitor', AZURE+'azure-monitor/fundamentals/overview')+'<small>Application Insights + Log Analytics</small>',
              'Collects service logs and metrics; alerts the team to failures.'),
         ]),
         ('Code and delivery', [
             ('Source repositories', 'Two approved Git repositories',
              'Stores application code and infrastructure templates in separate repositories.'),
             ('Build and packages', 'Azure DevOps Pipelines<br/>JFrog Artifactory',
              'Builds and checks code using approved dependencies and pipeline workers.'),
             ('Container images', tool('Azure Container Registry (ACR)', AZURE+'container-registry/container-registry-intro'),
              'Stores versioned images for AIAE and generated POCs.'),
         ]),
     ])
     +'<p class="infra-caption"><b>Application stack:</b> React/Vite · FastAPI · LangGraph · Python/uv · Node/npm.</p>'),

    ('INFRA-POC', 'Generated POCs and MetIQ models',
     p('AIAE uses PostgreSQL. Each generated POC has its own database; SQLite is permitted when approved for the request.')
     +'<h2><span class="infra-section-number">01</span>Generated POC components</h2>'
     + table(['Component', 'Tool / service', 'Why needed'], [
         ('Application runtime', 'Restricted workload on AKS',
          'Runs the generated screens, API and rules separately from AIAE.'),
         ('POC database', 'SQLite, if approved<br/>'+tool('Azure Disk persistent volume', AZURE+'aks/create-volume-azure-disk'),
          'Retains test records across restarts for a single-instance POC.'),
         ('POC file storage', tool('Azure Blob Storage', AZURE+'storage/blobs/storage-blobs-introduction'),
          'Stores uploads and outputs in a separate permitted storage area.'),
         ('AI feature, when needed', 'MetIQ · separate POC access',
          'Enables an AI feature only when required by the business request.'),
     ])
     +'<p class="infra-caption"><b>Shared services:</b> POCs may share approved AKS, ACR, Key Vault and monitoring services, with separate workloads, secrets and storage. MetLife confirms this arrangement. Use approved test data and mock market interfaces.</p>'
     +'<h2><span class="infra-section-number">02</span>Models to request through MetIQ</h2>'
     + table(['Purpose', 'Model options', 'Use in AIAE'], [
         ('Core engineering<small>Start with one model</small>', tool('GPT-6.1 Sol', OPENAI)+'<br/>or '+tool('Claude Sonnet 5.5', CLAUDE),
          'Clarify requirements, prepare data models, plan work, generate code and write tests.'),
         ('Complex work<small>Optional</small>', tool('GPT-6 Astra', OPENAI)+'<br/>or '+tool('Claude Opus 5.5', CLAUDE),
          'Resolve difficult defects and complex changes when the core model is insufficient.'),
         ('Small tasks<small>Optional</small>', tool('GPT-6 Luna', OPENAI)+'<br/>or '+tool('Claude Haiku 5.5', CLAUDE),
          'Extract fields, classify documents and summarise content.'),
     ])
     +'<aside class="infra-decisions" aria-label="Pending MetLife decisions"><h2>MetLife to confirm before provisioning</h2><dl>'
     +'<div><dt>Capacity and recovery</dt><dd>Region, compute and storage sizes, backup and restore targets for PostgreSQL, Blob Storage and POC disks.</dd></div>'
     +'<div><dt>LangSmith hosting</dt><dd>Existing approved service or new installation; region, permitted trace content and retention. A new self-hosted service needs its own infrastructure estimate.</dd></div>'
     +'<div><dt>MetIQ access</dt><dd>One qualified core model, deployment ID, endpoint, access and usage limits. Public model availability does not confirm MetIQ availability.</dd></div>'
     +'</dl></aside>'
     +'<p class="infra-source">Model purposes are proposed for AIAE. Official model references checked 11 November 2026.</p>'),
]


STYLE = '''<style>
html body #document>section.infra-page .suite-copy>h1{margin:0 0 3.5mm!important;font-size:22pt!important;line-height:1.15!important;letter-spacing:-.5pt!important}
html body #document>section.infra-page .suite-copy>p{font-size:10pt!important;line-height:1.45!important;margin:0 0 4mm!important}
html body #document>section.infra-page .suite-copy h2{display:flex;align-items:center;gap:2.5mm;font-size:12.5pt!important;line-height:1.3!important;margin:5mm 0 2.5mm!important}
html body #document>section.infra-page .infra-section-number{font-size:9pt;letter-spacing:.5pt;color:#167d82;min-width:6mm}
html body #document>section.infra-page .suite-copy table{table-layout:fixed;width:100%!important;border-collapse:collapse;font-size:9.5pt!important;line-height:1.35!important;margin:2.5mm 0 3mm!important}
html body #document>section.infra-page .suite-copy table thead th{padding:2.2mm 2.4mm!important;background:#103f59!important;color:white!important;font-size:9pt!important;line-height:1.3!important;text-align:left!important}
html body #document>section.infra-page .suite-copy table td{font-size:9.5pt!important;padding:2.1mm 2.4mm!important;vertical-align:top!important;line-height:1.35!important;overflow-wrap:break-word!important;text-align:left!important;background:white!important;border-bottom:1px solid #d8e5ec!important}
html body #document>section.infra-page .suite-copy table.infra-components td{padding:1.75mm 2.4mm!important}
html body #document>section.infra-page .suite-copy table col:nth-child(1),html body #document>section.infra-page .suite-copy table thead th:nth-child(1){width:23%!important}
html body #document>section.infra-page .suite-copy table col:nth-child(2),html body #document>section.infra-page .suite-copy table thead th:nth-child(2){width:32%!important}
html body #document>section.infra-page .suite-copy table col:nth-child(3),html body #document>section.infra-page .suite-copy table thead th:nth-child(3){width:45%!important}
html body #document>section.infra-page .suite-copy table td:first-child{font-weight:650;color:#103f59}
html body #document>section.infra-page .suite-copy table tbody tr:nth-child(even) td{background:#f7fafc!important}
html body #document>section.infra-page .suite-copy table td a{color:#09699b;text-decoration:none;border-bottom:1px solid #aacbd9}
html body #document>section.infra-page .suite-copy table td small{display:block;font-size:8pt!important;line-height:1.35!important;letter-spacing:0!important;text-transform:none!important;font-weight:400!important;color:#496777!important;margin-top:.8mm}
html body #document>section.infra-page .suite-copy table .infra-group th{padding:1.8mm 2.4mm!important;background:#e9f3f5!important;color:#164c5e!important;font-size:9pt!important;font-weight:700!important;text-align:left!important;border-bottom:1px solid #cbdfe5!important}
html body #document>section.infra-page .suite-copy table .infra-group span{display:inline-block;min-width:7mm;font-size:8pt!important;color:#167d82!important;letter-spacing:.5pt}
html body #document>section.infra-page .suite-copy .infra-group{break-after:avoid}
html body #document>section.infra-page .suite-copy>p.infra-caption{font-size:9pt!important;line-height:1.4!important;color:#496777!important;margin:2.5mm 0!important}
html body #document>section.infra-page .infra-decisions{background:#f0f7f7;border:1px solid #c9e0e1;border-left:3px solid #167d82;padding:3mm 4mm;margin-top:4mm;break-inside:avoid}
html body #document>section.infra-page .infra-decisions h2{font-size:10.5pt!important;margin:0 0 2mm!important}
html body #document>section.infra-page .infra-decisions dl{margin:0}
html body #document>section.infra-page .infra-decisions dl>div{display:grid;grid-template-columns:36mm 1fr;gap:3mm;padding:1.7mm 0;border-top:1px solid #d4e4e5}
html body #document>section.infra-page .infra-decisions dt,html body #document>section.infra-page .infra-decisions dd{font-size:9pt!important;line-height:1.4!important;margin:0}
html body #document>section.infra-page .infra-decisions dt{font-weight:650;color:#164c5e}
html body #document>section.infra-page .suite-copy>p.infra-source{font-size:8pt!important;color:#496777!important;line-height:1.4!important;margin:2.5mm 0 0!important}
@media screen and (max-width:700px){
html,body{padding:0!important;margin:0!important}
html body #document{padding:0!important;margin:0!important}
html body #document>section.infra-page{width:100%!important;height:auto!important;min-height:0!important;max-height:none!important;overflow:visible!important;margin:0 0 5mm!important;padding:22mm 5mm 9mm!important}
html body #document>section.infra-page .ph{left:5mm!important;right:5mm!important}
html body #document>section.infra-page .pf{position:static!important;margin-top:7mm}
html body #document>section.infra-page .suite-copy>h1{font-size:21pt!important}
html body #document>section.infra-page .suite-copy table td{font-size:9pt!important;padding:1.5mm!important}
html body #document>section.infra-page .suite-copy table col:nth-child(1),html body #document>section.infra-page .suite-copy table thead th:nth-child(1){width:26%!important}
html body #document>section.infra-page .suite-copy table col:nth-child(2),html body #document>section.infra-page .suite-copy table thead th:nth-child(2){width:34%!important}
html body #document>section.infra-page .suite-copy table col:nth-child(3),html body #document>section.infra-page .suite-copy table thead th:nth-child(3){width:40%!important}
html body #document>section.infra-page .infra-decisions dl>div{grid-template-columns:1fr;gap:1mm}
}
</style>'''



def write_infrastructure(out, styles, make_page):
    pages = []
    for number, (id, title, body) in enumerate(PAGES, 1):
        page = make_page(id, title, body, 'PRD', 'brief-page prd-page infra-page')
        page['data-page'] = str(number)
        page.select_one('.ph span').string = 'Infrastructure requirements · Review draft'
        page.select_one('.pf > span').string = 'Infrastructure · Suite V0.1'
        page.select_one('.pf a').decompose()
        page.select_one('.page-number').string = f'Page {number} of {len(PAGES)}'
        pages.append(str(page))
    (out / 'AIAE_Infrastructure_Requirements.html').write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>AIAE and generated POCs · Infrastructure requirements</title>'
        + styles + STYLE + '</head><body><main id="document">' +
        ''.join(pages) + '</main></body></html>')

# Keep service wording aligned with the current POC scope.
from document_consistency import apply_pages
PAGES = apply_pages(PAGES)
