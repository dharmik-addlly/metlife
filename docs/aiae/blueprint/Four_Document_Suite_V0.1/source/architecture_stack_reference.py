"""Complete, concise Name/Purpose tables from the blueprint's tool inventories.

This is a reference inventory, not a declaration that proposed tools are installed.
Runtime contracts, approvals and detailed sources remain in Technical Design.
"""
from copy import deepcopy
from html import escape
from bs4 import BeautifulSoup

BACKEND = [
('alembic','Create and apply database migrations.'),
('asyncpg','Connect asynchronously to PostgreSQL.'),
('email-validator','Validate and normalise email addresses.'),
('fastapi','Provide APIs and validate requests.'),
('defusedxml','Parse XML with unsafe features disabled.'),
('MetIQ API adapter','Access approved models through the agreed MetIQ contract.'),
('langgraph','Coordinate resumable agent workflows.'),
('langgraph-checkpoint-postgres','Save workflow checkpoints in PostgreSQL.'),
('openpyxl','Read and write XLSX workbooks.'),
('psycopg[binary]','Support PostgreSQL utilities and checkpoint operations.'),
('pydantic-settings','Load and validate environment settings.'),
('python-docx','Extract content from Word documents.'),
('python-multipart','Receive uploaded files and form data.'),
('python-pptx','Extract content from PowerPoint presentations.'),
('sqlalchemy[asyncio]','Manage asynchronous database queries and transactions.'),
('uvicorn[standard]','Run the FastAPI application server.'),
('xlrd','Read legacy XLS workbooks.'),
('httpx','Make approved HTTP requests and API checks.'),
('ruff','Lint and format Python code.'),
('pypdf','Extract text and metadata from PDFs.'),
('tree-sitter','Parse code into syntax trees.'),
('tree-sitter-language-pack','Supply parsers for supported source languages.'),
('pathspec','Apply repository ignore rules.'),
('binaryornot','Detect binary files before text extraction.'),
('charset-normalizer','Detect text encoding before decoding files.'),
('unidiff','Parse changed files, lines and diff hunks.'),
('pydantic','Validate API and structured agent data.'),
('jsonschema','Validate JSON against declared schemas.'),
('tenacity','Apply bounded retries and backoff.'),
('psutil','Inspect and stop process trees.'),
('networkx','Represent code and configuration dependencies.'),
('multilspy','Use language servers for code navigation.'),
('tomlkit','Edit TOML while preserving formatting.'),
('ruamel.yaml','Edit YAML while preserving comments and structure.'),
('packaging','Check Python package versions and constraints.'),
('watchfiles','Detect file changes for an optional repository index.'),
]
FRONTEND = [
('@heroicons/react','Display React SVG icons.'),
('@monaco-editor/react','Embed Monaco in React.'),
('@tailwindcss/vite','Connect Tailwind styling to Vite.'),
('@xyflow/react','Display workflow, data-flow and ER diagrams.'),
('diff','Calculate text and code differences.'),
('monaco-editor','Display and edit code in the browser.'),
('react','Build interface components and manage state.'),
('react-dom','Render React components in the browser.'),
('react-router-dom','Navigate workspaces, projects and stages.'),
('recharts','Chart POC progress and check results.'),
('tailwindcss','Generate interface styles.'),
('@eslint/js','Supply standard JavaScript lint rules.'),
('@types/react','Provide React type declarations.'),
('@types/react-dom','Provide React DOM type declarations.'),
('@vitejs/plugin-react','Enable React builds and development refresh.'),
('eslint','Check JavaScript and React code.'),
('eslint-plugin-react-hooks','Check React Hook usage.'),
('eslint-plugin-react-refresh','Check exports used by development refresh.'),
('globals','Define recognised JavaScript and browser globals.'),
('vite','Run the frontend server and build bundles.'),
('@tanstack/react-query','Load, cache and refresh backend data.'),
('zod','Validate API and stream payloads.'),
('@microsoft/fetch-event-source','Read authenticated, reconnectable event streams.'),
('react-markdown','Render Markdown through React components.'),
('remark-gfm','Support Markdown tables and task lists.'),
('rehype-sanitize','Restrict rendered agent content to allowed HTML.'),
('react-hook-form','Manage clarification and configuration forms.'),
('@hookform/resolvers','Connect schema validation to forms.'),
('vitest','Run frontend unit and component tests.'),
('@testing-library/react','Test user-visible component behaviour.'),
('@testing-library/user-event','Simulate keyboard, pointer and form actions.'),
('@testing-library/jest-dom','Assert expected DOM behaviour in tests.'),
('@playwright/test','Test complete journeys in a browser.'),
('eslint-plugin-jsx-a11y','Find common accessibility issues in code.'),
('axe-core','Check browser accessibility automatically.'),
('msw','Mock API and stream responses in tests.'),
('typescript','Check types if adopted for the frontend.'),
]
INFRASTRUCTURE = [
('Azure Kubernetes Service (AKS)','Host the AIAE workspace, API and workers.'),
('Isolated AKS jobs','Build and test generated POCs with restricted resources.'),
('Azure VNet and private endpoints','Control network access; ingress, DNS and TLS require agreement.'),
('Azure Database for PostgreSQL · Flexible Server','Store platform data, run history and workflow checkpoints.'),
('Azure Blob Storage','Store source files, generated artifacts and handover packages.'),
('Azure Key Vault','Keep secrets and certificates outside application code.'),
('Azure Service Bus','Optional queue; decision pending. Current commands use PostgreSQL.'),
('MetIQ','Provide access to approved model deployments.'),
('LangSmith','Development tracing/evaluation if approved; hosting and data access are pending.'),
('Azure Monitor · Application Insights / Log Analytics','Collect development logs and metrics; production monitoring is excluded.'),
('Two approved Git repositories','Separate application source from infrastructure templates.'),
('Azure DevOps Pipelines','Run controlled builds, checks and development deployment.'),
('JFrog Artifactory','Supply approved build dependencies and packages.'),
('Azure Container Registry (ACR)','Store versioned platform and generated-POC images.'),
]
CLI = [
('git','Manage worktrees, branches, commits and diffs.'),
('rg (Ripgrep)','Search code, configuration and documents.'),
('python3.14','Run backend services, migrations and checks; confirm the approved interpreter.'),
('uv','Install locked Python dependencies and run commands.'),
('node','Run the frontend build toolchain.'),
('npm','Install locked frontend dependencies and run declared scripts.'),
('docker / buildx','Build and run container images through approved tooling.'),
('terraform','Validate and plan infrastructure; MetLife controls apply operations.'),
('az','Run permitted Azure operations through authorised pipelines.'),
('Repository-declared toolchain','Run the target project’s approved compiler, build and tests.'),
]


def make_stack_pages(pages, soup, make_page):
    # Guard against silently dropping a package from the detailed reference.
    for ids,records in [(['TDD-LIB1','TDD-LIB2','TDD-LIB3','TDD-LIB4'],BACKEND),(['TDD-FE1','TDD-FE2','TDD-FE3','TDD-FE4'],FRONTEND),(['TDD-CLI1','TDD-CLI-BUILD','TDD-CLI2'],CLI)]:
        expected=[]
        for pid in ids:
            for row in soup.find(id=pid).select('tbody > tr'):
                first=row.find(['th','td'],recursive=False)
                expected.append(first.find('b').get_text(' ',strip=True))
        assert set(expected)=={name for name,_ in records},(set(expected)-{n for n,_ in records},{n for n,_ in records}-set(expected))
    specs=[
      ('SAD-CLI','Technology stack and CLI tools','Backend · API, data and agents',BACKEND[:12]),
      ('SAD-STACK','Technology stack · Backend','Documents, APIs and code understanding',BACKEND[12:24]),
      ('SAD-STACK-CODE','Technology stack · Backend','Validation, controlled changes and execution',BACKEND[24:]),
      ('SAD-FRONTEND','Technology stack · Frontend','Workspace, diagrams and styling',FRONTEND[:13]),
      ('SAD-FRONTEND-DATA','Technology stack · Frontend','Build, data and agent content',FRONTEND[13:26]),
      ('SAD-FRONTEND-TESTS','Technology stack · Frontend','Forms, testing and accessibility',FRONTEND[26:]),
      ('SAD-STACK-INFRA','Technology stack · Infrastructure','MetLife-managed development environment',INFRASTRUCTURE),
      ('SAD-STACK-CLI','Technology stack · CLI tools','Development, build and authorised pipeline commands',CLI),
    ]
    template=deepcopy(pages['SAD-CLI'])
    for pid,title,subtitle,rows in specs:
        note=('Reference inventory: declared and proposed tools. Confirm approved versions, compatibility and access before use.' if pid=='SAD-CLI' else '')
        if pid=='SAD-STACK-INFRA':note='MetLife provisions development resources; production deployment and monitoring are excluded.'
        if pid=='SAD-STACK-CLI':note='Use approved installations and locked dependencies. MetLife retains protected merges and enterprise deployment authority.'
        body='<h2>'+escape(subtitle)+'</h2>'
        if note:body+='<p>'+escape(note)+'</p>'
        body+='<table><thead><tr><th>Name</th><th>Purpose</th></tr></thead><tbody>'
        body+=''.join('<tr><th>'+escape(name)+'</th><td>'+escape(purpose)+'</td></tr>' for name,purpose in rows)
        body+='</tbody></table>'
        pages[pid]=make_page(template,pid,title,body)
        pages[pid]['class']=list(pages[pid].get('class',[]))+['sa-stack-reference']
    return [x[0] for x in specs]
