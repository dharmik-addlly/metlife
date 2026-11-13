"""Document core POC workflow tables from static declarations, without running the app."""
import ast
import hashlib
import json
import re
from html import escape

GROUPS = [
    ('project', 'Projects and requirements', ['systems', 'system_versions', 'work_items']),
    ('context', 'Conversations and source files', ['conversations', 'messages', 'artifacts', 'artifact_objects']),
    ('execution', 'Requests and agent work', ['agent_runs', 'agent_run_events', 'executions']),
    ('delivery', 'Code, checks and handover', ['code_runs', 'code_check_results', 'delivery_candidates']),
]
CORE_TABLES = {name for _, _, names in GROUPS for name in names}


def value(node):
    """Preserve expressions as source text; never evaluate executable model code."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return ast.unparse(node)


def constraint(node):
    return {'kind': ast.unparse(node.func), 'arguments': [value(a) for a in node.args],
            'options': {k.arg: value(k.value) for k in node.keywords},
            'declaration': ast.unparse(node)}


def read_core_schema(root):
    tables = []
    for path in sorted((root / 'aiae_development/backend/model/database/v1').glob('*.py')):
        for node in ast.parse(path.read_text()).body:
            if not isinstance(node, ast.ClassDef):
                continue
            assignments = {n.targets[0].id: n.value for n in node.body
                           if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
            name = assignments.get('__tablename__')
            if not isinstance(name, ast.Constant) or name.value not in CORE_TABLES:
                continue
            doc = ast.get_docstring(node) or ''
            purpose = doc.split('\n\n')[0]
            descriptions = {m[0]: ' '.join(m[1].split()) for m in re.findall(
                r'^    (\w+): (.*(?:\n        .*)*)', doc, re.M)}
            columns = []
            for field, call in assignments.items():
                if not isinstance(call, ast.Call) or ast.unparse(call.func) != 'Column':
                    continue
                kw = {k.arg: ast.unparse(k.value) for k in call.keywords}
                primary = kw.get('primary_key') == 'True'
                fks = [constraint(a) for a in call.args[1:]
                       if isinstance(a, ast.Call) and ast.unparse(a.func) == 'ForeignKey']
                assert field in descriptions, f'Missing source description: {name.value}.{field}'
                columns.append({'name': field, 'type': ast.unparse(call.args[0]),
                    'description': descriptions[field], 'primary_key': primary,
                    'nullable': kw.get('nullable', 'False' if primary else 'True') == 'True',
                    'default': kw.get('default'), 'server_default': kw.get('server_default'),
                    'onupdate': kw.get('onupdate'), 'unique': kw.get('unique') == 'True',
                    'index': kw.get('index') == 'True',
                    'foreign_keys': [f['arguments'][0] for f in fks], 'foreign_key_details': fks,
                    'declaration': ast.unparse(call), 'line': call.lineno})
            args = assignments.get('__table_args__')
            rules = [constraint(c) for c in args.elts if isinstance(c, ast.Call)] if args else []
            tables.append({'table': name.value, 'class': node.name, 'purpose': purpose,
                'source': str(path.relative_to(root)), 'line': node.lineno,
                'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'columns': columns, 'constraints': ast.unparse(args) if args else '',
                'constraint_details': rules})
    assert {t['table'] for t in tables} == CORE_TABLES
    return tables


def rule_text(rule):
    args, options = rule['arguments'], rule['options']
    kind = rule['kind']
    if kind == 'ForeignKeyConstraint':
        return ' + '.join(args[0]) + ' → ' + ' + '.join(args[1])
    if kind == 'CheckConstraint':
        return str(args[0])
    if kind == 'Index':
        text = ('Unique index: ' if options.get('unique') else 'Index: ') + ' + '.join(map(str, args[1:]))
        if options.get('postgresql_where'):
            text += ' · Where: ' + str(options['postgresql_where'])
        return text
    return 'Unique combination: ' + ' + '.join(map(str, args))


def write_schema_reference(root, out):
    tables = read_core_schema(root)
    by_name = {t['table']: t for t in tables}
    migration = root / 'aiae_development/backend/alembic/versions/20261111_17_consolidate_execution_records.py'
    snapshot = {'basis': 'Selected core POC workflow tables from static ORM declarations; not a minimal deployment schema or a live database inspection.',
        'documented_table_count': len(tables),
        'declared_column_count': sum(len(t['columns']) for t in tables),
        'reviewed_migration': '20261111_17',
        'migration_sha256': hashlib.sha256(migration.read_bytes()).hexdigest(),
        'groups': [{'id': i, 'title': title, 'tables': names} for i, title, names in GROUPS],
        'tables': tables}
    destination = out / 'references'
    destination.mkdir(exist_ok=True)
    (destination / 'AIAE_Database_Schema.json').write_text(json.dumps(snapshot, indent=2) + '\n')

    def target(ref):
        table = ref.split('.')[0]
        return f'<a href="#{table}">{escape(ref)}</a>' if table in CORE_TABLES else escape(ref) + ' <small>(supporting table)</small>'

    sections = []
    for gid, title, names in GROUPS:
        content = f'<section id="{gid}" class="schema-group"><h2>{escape(title)}</h2>'
        for name in names:
            t = by_name[name]
            rows = []
            for c in t['columns']:
                rules = ['Null allowed' if c['nullable'] else 'Required']
                if c['default'] is not None: rules.append('ORM default: ' + c['default'])
                if c['server_default'] is not None: rules.append('DB default: ' + c['server_default'])
                if c['onupdate'] is not None: rules.append('ORM update: ' + c['onupdate'])
                if c['unique']: rules.append('Unique')
                if c['index']: rules.append('Indexed')
                refs = list(c['foreign_keys'])
                composite = []
                for rule in t['constraint_details']:
                    if rule['kind'] == 'ForeignKeyConstraint' and c['name'] in rule['arguments'][0]:
                        i = rule['arguments'][0].index(c['name'])
                        ref = rule['arguments'][1][i]
                        composite.append(ref)
                reference = '<br/>'.join(target(r) for r in dict.fromkeys(refs + composite)) or '—'
                if composite: reference += '<small>Part of a composite key; see relationship rules.</small>'
                key = '<em>PK</em>' if c['primary_key'] else ''
                rows.append(f'<tr><th scope="row"><code>{escape(c["name"])}</code>{key}<small>{escape(c["type"])}</small></th>'
                    f'<td>{escape(c["description"])}</td><td>{"<br/>".join(escape(r) for r in rules)}</td><td>{reference}</td></tr>')
            def rule_list(kinds):
                selected = [r for r in t['constraint_details'] if r['kind'] in kinds]
                return '<ul class="rules">' + ''.join(f'<li><span>{escape(rule_text(r))}</span><small>{escape(str(r["options"].get("name") or (r["arguments"][0] if r["kind"] == "Index" else "")))}</small></li>' for r in selected) + '</ul>' if selected else '<p>No additional rules declared.</p>'
            content += f'<details class="entity-record" id="{name}"><summary><span><b>{name}</b><small>{escape(t["purpose"])}</small></span><em>{len(t["columns"])} fields</em></summary><div class="entity-body">'
            content += '<div class="table-wrap"><table><thead><tr><th>Field / declared type</th><th>Purpose</th><th>Required / default</th><th>Reference</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'
            content += '<div class="rule-grid"><div><h3>Relationships and uniqueness</h3>' + rule_list(['ForeignKeyConstraint', 'UniqueConstraint']) + '</div><div><h3>Validation and indexes</h3>' + rule_list(['CheckConstraint', 'Index']) + '</div></div>'
            content += f'<p class="source">Source: {escape(t["source"])}:{t["line"]}<br/>SHA-256: <code>{t["source_sha256"]}</code></p></div></details>'
        sections.append(content + '</section>')
    nav = ''.join('<details open><summary>'+title+'</summary>'+''.join(f'<a href="#{n}">{n}</a>' for n in names)+'</details>' for _,title,names in GROUPS)
    style = (out / 'source/schema_reference.css').read_text()
    html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AIAE · Core database schema</title><style>'+style+'</style></head><body>'
    html += '<header><p class="eyebrow">AIAE · SOLUTION ARCHITECTURE</p><h1>Core database schema</h1><p>The tables behind a POC request: requirements, source files, agent work, code checks and handover.</p><a href="../03_AIAE_Solution_Architecture.html#SAD-04">← Solution Architecture</a> <span>·</span> <a href="AIAE_Database_Schema.json">Download field definitions</a></header>'
    html += '<div class="layout"><aside aria-label="Schema navigation">'+nav+'</aside><main>'
    html += '<div class="scope-note"><b>Focused on the current POC workflow</b><p>This reference explains the core business and engineering records. Identity/access, operational support and framework-managed tables are not expanded here. Existing foreign keys to those tables still apply. Retained fields such as live_version_id do not add production delivery to the current POC scope.</p><p>AIAE uses PostgreSQL. Each generated POC has its own schema and may use SQLite when approved.</p></div>'
    html += '<div class="reading-guide"><p><b>How to read</b> PK = primary key. Required = NOT NULL. ORM defaults run through application inserts; DB defaults are database-side. Composite keys must be checked together. GUID() maps to PostgreSQL UUID; types are shown as declared in the application model.</p><p><b>Source status</b> Field purposes, types and rules come from current model declarations. Migration 20261111_17 was reviewed; this is not a live database inspection or a proposal to remove supporting tables.</p></div>'
    html += '<div class="toolbar"><label for="schema-search">Find a table or field<input id="schema-search" type="search" placeholder="For example: checkpoint_id" autocomplete="off"></label><button type="button" id="expand">Expand all</button><button type="button" id="collapse">Collapse all</button></div><p id="search-status" class="search-status" role="status">Select a table to see its fields and rules.</p>'
    html += ''.join(sections) + '</main></div><script>'
    html += """
const records = [...document.querySelectorAll('.entity-record')];
const groups = [...document.querySelectorAll('.schema-group')];
const search = document.querySelector('#schema-search');
const status = document.querySelector('#search-status');
function filter() {
  const query = search.value.trim().toLowerCase();
  for (const record of records) {
    record.hidden = Boolean(query) && !record.textContent.toLowerCase().includes(query);
    record.open = Boolean(query) && !record.hidden;
  }
  for (const group of groups) group.hidden = ![...group.querySelectorAll('.entity-record')].some(r => !r.hidden);
  status.textContent = query ? records.filter(r => !r.hidden).length + ' matching tables.' : 'Select a table to see its fields and rules.';
}
function reveal() {
  const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (!target) return;
  search.value = ''; filter();
  const record = target.closest('.entity-record');
  if (record) record.open = true;
  target.scrollIntoView({block:'start'});
}
search.addEventListener('input', filter);
document.querySelector('#expand').onclick = () => records.forEach(r => { if (!r.hidden) r.open = true; });
document.querySelector('#collapse').onclick = () => records.forEach(r => { r.open = false; });
document.querySelectorAll('a[href^="#"]').forEach(link => link.addEventListener('click', () => setTimeout(reveal, 0)));
window.addEventListener('hashchange', reveal); reveal();
let printState;
window.addEventListener('beforeprint', () => {printState = records.map(r => r.open); records.forEach(r => r.open = true);});
window.addEventListener('afterprint', () => records.forEach((r, i) => r.open = printState[i]));
"""
    html += '</script></body></html>'
    (destination / 'AIAE_Database_Schema.html').write_text(html)
    return snapshot
