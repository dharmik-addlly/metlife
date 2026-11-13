"""Publish the supplied library reference with repository-derived declaration status."""
from collections import Counter
from html import escape
from pathlib import Path
import json
import re
import tomllib

from content import p, table, note

OUT = Path(__file__).resolve().parents[1]
BACKEND = OUT.parents[3] / 'aiae_development/backend'
REFERENCE = OUT / 'references/AIAE_Backend_Library_Reference.json'
ROWS = json.loads(REFERENCE.read_text())['libraries']
project = tomllib.loads((BACKEND / 'pyproject.toml').read_text())
lock = tomllib.loads((BACKEND / 'uv.lock').read_text())

def name(value):
 return re.sub(r'[-_.]+', '-', re.split(r'[\[<>=!~; ]', value, 1)[0]).lower()

runtime = {name(v): v for v in project['project']['dependencies']}
dev = {name(v): v for v in project['dependency-groups']['dev']}
locked = {name(v['name']): v['version'] for v in lock['package']}
assert len(ROWS) == len({r['id'] for r in ROWS}) == len({name(r['package']) for r in ROWS}) == 36
assert set(runtime) | set(dev) <= {name(r['package']) for r in ROWS}, 'Add newly declared backend packages to the reference.'

def status(row):
 if row['id'] == 'BE-06': return 'Required · pending'
 key = name(row['package'])
 return 'Runtime' if key in runtime else 'Development' if key in dev else 'Indirect · used' if key == 'pydantic' else 'Indirect' if key in locked else 'Proposed'

COUNTS = dict(Counter(status(r) for r in ROWS))
PURPOSE = {
 'BE-06': 'Routes model requests through MetIQ to approved deployments. Adapter, access and endpoint qualification remain pending.',
 'BE-08': 'Stores workflow checkpoints in AIAE’s PostgreSQL database so a run can pause and resume.',
 'BE-18': 'Supports HTTP API tests. Declare it for runtime use if integration code later imports it.',
 'LIB-01': 'Builds syntax trees for repository analysis. Proposed for code understanding; not yet declared.',
 'LIB-02': 'Supplies language grammars for Tree-sitter. Qualify the selected grammars and any downloads for the approved environment.',
 'LIB-04': 'Identifies likely binary files before text decoding. This is a file-reading aid, not a document-security check.',
 'LIB-05': 'Estimates text encoding before decoding. Present indirectly; repository-scanning use is proposed.',
 'LIB-07': 'Already imported for API models, settings and structured agent outputs. Make the dependency explicit when maintaining the package manifest.',
 'LIB-14': 'Supports bounded retry and backoff. Present indirectly; explicit service-retry use needs agreed limits and duplicate-action handling.',
 'LIB-15': 'Inspects processes and supports child-process termination. Pair it with OS/container limits; it is not a complete execution sandbox.',
 'LIB-16': 'Represents files, symbols and dependencies as a graph for proposed impact analysis. Use only where that analysis is needed.',
 'LIB-17': 'Queries definitions, references and symbols through language servers. Qualify the servers and their binaries as well as this client.',
 'LIB-21': 'Reads Python version and dependency specifiers. Present indirectly; application use is not established by the lockfile.',
 'LIB-22': 'Watches filesystem changes. Present indirectly; incremental repository indexing is optional and is not implemented by adding the library.',
}

PAGES = []
def register_table(rows, purposes, status_for):
 cells = []
 for row in rows:
  if row['id'] == 'BE-06':
   cells.append(('<b>MetIQ API adapter</b><br><small>BE-06 · Model gateway</small>', escape(purposes['BE-06']), escape(status_for(row)), '<a href="04_AIAE_Technical_Details.html#TDD-MODEL">Contract</a>'))
   continue
  package = escape(row['package'])
  cells.append((f'<b>{package}</b><br><small>{escape(row["id"])} · {escape(row["capability"])}</small>',
                escape(purposes.get(row['id'], row['purpose'])), escape(status_for(row)),
                f'<a href="{escape(row["official_source"], quote=True)}" aria-label="Official source for {package}">Source</a>'))
 return '<div class="library-register">' + table(['Package / service', 'Purpose in AIAE', 'Status', 'Reference'], cells) + '</div>'

groups = [
 ('TDD-LIB1', 'Backend libraries · platform core', ROWS[:10]),
 ('TDD-LIB2', 'Backend libraries · intake and tools', ROWS[10:20]),
 ('TDD-LIB3', 'Backend libraries · code understanding', ROWS[20:28]),
 ('TDD-LIB4', 'Backend libraries · execution and adapters', ROWS[28:]),
]
for anchor, title, rows in groups:
 body = p('Backend package reference. Status describes repository declarations, not installation, MetLife approval or successful integration.')
 body += register_table(rows, PURPOSE, status)
 body += note('Read the status', 'Runtime / Development: declared directly. Indirect: present through other dependencies in uv.lock; this does not establish application use. Proposed: not in the manifest or lockfile. Indirect · used identifies Pydantic, which is imported by the backend.')
 if anchor == 'TDD-LIB1':
  body += p('Model access must follow the approved MetIQ route. MetIQ is a gateway integration; the adapter and its dependencies must be qualified against the supplied API contract.')
 elif anchor == 'TDD-LIB2':
  body += p('BE-20 adds pypdf, which was absent from the supplied table but is declared in the backend. Existing IDs are preserved. AIAE uses PostgreSQL; a generated POC may use SQLite internally if approved for its request.')
 elif anchor == 'TDD-LIB3':
  body += p('Syntax trees support code analysis; they do not prove business correctness. Generated edits still follow the agreed requirements, data model, file ownership and basic checks.')
 else:
  body += p('Select proposed tools only for a confirmed need. Versions, native binaries and package routes must be qualified for the MetLife VDI. Generated POCs use their own approved dependencies; this is the AIAE platform library reference.')
 PAGES.append((anchor, title, body))

FRONTEND = OUT.parents[3] / 'aiae_development/frontend'
FRONTEND_REFERENCE = OUT / 'references/AIAE_Frontend_Library_Reference.json'
FRONTEND_SOURCE_ROWS = json.loads(FRONTEND_REFERENCE.read_text())['libraries']
FRONTEND_ROWS = [r for r in FRONTEND_SOURCE_ROWS if r['id'] not in {'FE-R17', 'FE-R18'}]
frontend_package = json.loads((FRONTEND / 'package.json').read_text())
frontend_lock = json.loads((FRONTEND / 'package-lock.json').read_text())
frontend_declared = frontend_package['dependencies']
frontend_dev = frontend_package['devDependencies']
frontend_locked = {path.split('node_modules/')[-1] for path in frontend_lock['packages'] if 'node_modules/' in path}
assert len(FRONTEND_SOURCE_ROWS) == 39
assert len(FRONTEND_ROWS) == len({r['id'] for r in FRONTEND_ROWS}) == len({r['package'] for r in FRONTEND_ROWS}) == 37
assert set(frontend_declared) | set(frontend_dev) <= {r['package'] for r in FRONTEND_ROWS}, 'Add newly declared frontend packages to the reference.'

def frontend_status(row):
 key = row['package']
 return 'Declared' if key in frontend_declared else 'Development' if key in frontend_dev else 'Indirect' if key in frontend_locked else 'Proposed'

FRONTEND_COUNTS = dict(Counter(frontend_status(r) for r in FRONTEND_ROWS))
FRONTEND_PURPOSE = {
 'FE-01': 'Provides React SVG icons for actions and navigation. The interface supplies accessible names for meaningful controls.',
 'FE-04': 'Renders the agreed ER diagrams, data flows and workflow designs. This does not add system-architecture generation to the POC.',
 'FE-05': 'Calculates text differences for the interface to present during requirements and code review.',
 'FE-10': 'Renders charts for POC run progress and agreed results.',
 'FE-R02': 'Proposed validation of API and stream payloads before use in the UI. Present indirectly; application validation with Zod is not established.',
 'FE-R03': 'Supports server-sent events with request headers, POST bodies and reconnect control. The application must still apply its run and event-recovery contract.',
 'FE-R04': 'Renders agent Markdown as React components. Keep raw HTML disabled and review the enabled plugins and URL handling.',
 'FE-R06': 'Filters the HTML syntax tree against a configured allowlist as part of the proposed content-rendering pipeline.',
 'FE-R07': 'Manages clarification and project-configuration forms with efficient field updates.',
 'FE-R09': 'Runs frontend unit and component checks through the Vite toolchain when added and configured.',
 'FE-R13': 'Runs browser checks for agreed POC journeys. Formal QA/UAT remains MetLife’s responsibility after handover.',
 'FE-R15': 'Runs automated accessibility checks in the browser or tests, alongside human review of the selected journeys.',
 'FE-R19': 'Proposed compile-time checks for API models, stream events and component properties. The current frontend uses JavaScript/JSX.',
}
FRONTEND_PAGES = []
frontend_groups = [
 ('TDD-FE1', 'Frontend libraries · interface', FRONTEND_ROWS[:10]),
 ('TDD-FE2', 'Frontend libraries · build and lint', FRONTEND_ROWS[10:20]),
 ('TDD-FE3', 'Frontend libraries · data and content', FRONTEND_ROWS[20:30]),
 ('TDD-FE4', 'Frontend libraries · testing and types', FRONTEND_ROWS[30:]),
]
for anchor, title, rows in frontend_groups:
 body = p('Frontend package reference. Status describes package.json and package-lock.json, not installation, MetLife approval or completed functionality.')
 body += register_table(rows, FRONTEND_PURPOSE, frontend_status)
 body += note('Read the status', 'Declared: listed under dependencies, including any build-time tools. Development: listed under devDependencies. Indirect: present only through another package. Proposed: not in the manifest or lockfile; select only for an agreed need.')
 if anchor == 'TDD-FE1':
  body += p('The interface supports the agreed POC workflow: requirements, screens, data design, code review and progress. Diagram and chart libraries do not expand the product’s functional scope.')
 elif anchor == 'TDD-FE2':
  body += p('Use the lockfile for resolved package versions. Type-declaration packages support editors; they do not establish that the application has been migrated to TypeScript.')
 elif anchor == 'TDD-FE3':
  body += p('Agent content and events remain untrusted inputs. Validate their structure and project/run association before display; reconnecting must not duplicate a submitted action.')
 else:
  body += p('Testing packages support agreed POC checks. MetLife owns formal QA/UAT and the remaining testing after handover. TypeScript remains a proposed choice; it is not part of the current JavaScript/JSX implementation.')
 FRONTEND_PAGES.append((anchor, title, body))

CLI_REFERENCE = OUT / 'references/AIAE_CLI_Tool_Reference.json'
CLI_ROWS = json.loads(CLI_REFERENCE.read_text())['tools']
assert len(CLI_ROWS) == len({r['id'] for r in CLI_ROWS}) == 10
CLI_PURPOSE = {
 'CLI-01': 'Create worktrees and branches, inspect diffs, record commits and prepare PR branches. Git alone does not submit or approve a PR.',
 'CLI-03': 'Run the backend, migrations, utilities and backend checks. Match the interpreter to the agreed project version.',
 'CLI-04': 'Install the locked Python environment and run backend commands. Use uv sync --locked through the approved package route.',
 'CLI-06': 'Install dependencies with npm ci and run the declared build/lint scripts. Run test scripts only when configured.',
 'CLI-07': 'Build the identified candidate using pinned dependencies and base images. Local container use needs approved VDI access.',
 'CLI-12': 'Format, validate and plan the infrastructure configuration. Only authorised MetLife pipelines apply enterprise changes; AIAE agents have no apply/destroy authority.',
 'CLI-13': 'Run permitted Azure operations in dedicated pipeline stages. MetLife configures workload identity federation and restricted permissions; it is not assumed available.',
 'CLI-14': 'Use the compiler, package manager, formatter, linter and tests declared in the selected repository. Approve its image and dependencies before execution.',
}
def cli_table(rows):
 cells=[]
 for row in rows:
  source=f'<a href="{escape(row["official_source"],quote=True)}">Official source</a>' if row['official_source'] else 'Repository manifests and tool documentation'
  cells.append((f'<b>{escape(row["command"])}</b><br><small>{escape(row["id"])} · {escape(row["capability"])}</small>',
                escape(row['requirement']),
                f'<b>Runs in:</b> {escape(row["execution_location"])}<br>{escape(CLI_PURPOSE.get(row["id"],row["purpose"]))}<br>{source}'))
 return '<div class="cli-register">'+table(['Command / capability','Requirement','Execution location and purpose'],cells)+'</div>'

CLI_PAGES = [
 ('TDD-CLI1','Required CLI tools · development and builds',
  p('These are external commands used by workers and build jobs. P0 identifies required development/build tools; installation and MetLife approval still need verification.')
  +cli_table(CLI_ROWS[:7])
  +note('Confirm the interpreter before setup','The supplied command is python3.14; the backend currently declares ==3.14.7. Reconcile that exact pin with an available, MetLife-approved interpreter before creating the environment.')
  +p('The approved VDI can run local development and container builds before pipeline enablement. Pin CLI versions and use approved package/image sources. Git worktrees separate files; they do not provide a security sandbox.')),
 ('TDD-CLI2','Required CLI tools · pipeline and project tasks',
  p('P1 tools apply to the selected infrastructure or Azure pipeline task. Generated projects add only their own agreed toolchain.')
  +cli_table(CLI_ROWS[7:])
  +table(['Execution boundary','Who does what'],[
   ('AIAE development','Prepare permitted code or templates and run allowed checks. Do not run enterprise apply/destroy operations from the API, worker or generated POC.'),
   ('MetLife pipeline','Review the plan, use the approved workload identity and execute authorised enterprise changes. Return the result and reference to the project.'),
   ('Generated POC','Use separate project files, permitted test data and its approved runtime. Keep platform and infrastructure credentials unavailable to generated code.')])
  +note('Readiness result to record','For each required tool: agreed version, execution location, owner, package source and a permitted-command check. Missing tools remain pending; AIAE provides a draft approach for dependent work.')
  +p('The table specifies ten tools/tool groups supplied for this POC. It does not establish that pipelines are configured or that enterprise changes have been authorised.')),
]
