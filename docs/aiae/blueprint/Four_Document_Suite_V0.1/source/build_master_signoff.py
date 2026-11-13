"""Combine the published HTML documents without rebuilding their content.

Run with the suite's Python environment (BeautifulSoup is required).
The original files are read only. The master uses continuous page numbering across all parts and appendices.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from html import escape
from master_v24_design import apply_v24_design
from master_visual_consistency import apply_visual_consistency
from brd_clarity import apply_brd_clarity
from prd_clarity import apply_prd_clarity
from clean_blueprint import apply_clean_layout
from part_glossaries import add_part_glossaries
from integrate_master_parts import integrate_parts, update_navigation
from master_contents import build_contents, add_overview_pages
from pathlib import Path
import base64
import json
import mimetypes
import re

from bs4 import BeautifulSoup
from document_consistency import OMITTED, AUDIT
from japan_capability_matrix import PAGES as JAPAN_PAGES, SOURCE_PATHS as JAPAN_SOURCES
from master_gap_resolution import PAGES as RESOLUTION_PAGES, GAPS
from japan_poc_scope import apply_japan_scope

MASTER_VERSION = '0.2'
# Omit the seven tracker-disposition pages removed from the master by request.
RESOLUTION_PAGES = [row for row in RESOLUTION_PAGES if not row[0].startswith('RES-REGISTER-')]


OUT = Path(__file__).resolve().parents[1]
NAME = 'AIAE_Master_Sign_Off'
DOCUMENTS = [
    ('BRD', '02_AIAE_Business_Requirements.html', 'Business Requirements', 'Agnisha'),
    ('PRD', '01_AIAE_Product_Requirements.html', 'Product Requirements', 'Priscilla'),
    ('SAD', '03_AIAE_Solution_Architecture.html', 'Solution Architecture and Infrastructure', 'Calvin'),
    ('TDD', '04_AIAE_Technical_Details.html', 'Technical Design', 'Bhagat'),
    ('INFRA', 'AIAE_Infrastructure_Requirements.html', 'Infrastructure Requirements', 'Calvin'),
    ('OOS', 'AIAE_Out_of_Scope.html', 'Out-of-Scope Register', 'Priscilla'),
]

MASTER_CSS = '''
html body #document>:is([id^="JAPAN-capabilities-"],[id^="RES-"]) .completion-table{width:100%;table-layout:fixed}
html body #document>:is([id^="JAPAN-capabilities-"],[id^="RES-"]) .completion-table :is(th,td){font-size:9.5pt!important;line-height:1.4!important;padding:2.5mm!important;vertical-align:top;overflow-wrap:anywhere}
html body #document>:is([id^="JAPAN-capabilities-"],[id^="RES-"]) .completion-table tr>:first-child{width:30%!important}
html body #document>:is([id^="JAPAN-capabilities-"],[id^="RES-"]) .completion-table tr>:nth-child(2){width:70%!important}
html body #document>.master-page .suite-copy>h1{font-size:29pt!important;line-height:1.15!important;margin:0 0 7mm!important;padding-bottom:4mm;border-bottom:1mm solid #168a87}
html body #document>.master-page .master-eyebrow{font-size:9pt!important;font-weight:700;color:#087abd;letter-spacing:.08em;text-transform:uppercase;margin:0 0 4mm!important}
html body #document>.master-page .master-lead{font-size:12pt!important;line-height:1.5!important;color:#345a70;margin-bottom:7mm!important}
html body #document>.master-page .master-approvals{width:100%;table-layout:fixed;border-collapse:collapse;margin:7mm 0!important;font-size:10pt!important}
html body #document>.master-page .master-approvals :is(th,td){padding:6mm 3mm!important;vertical-align:top;line-height:1.5!important;text-align:left;overflow-wrap:anywhere}
html body #document>.master-page .master-approvals th{background:#103f59;color:white;font-size:9pt!important}
html body #document>.master-page .master-approvals tbody th{background:#edf6fa;color:#103f59;font-size:10pt!important}
html body #document>.master-page .master-approvals td{border-bottom:1px solid #cbdde5;background:#f5f9fb;color:#345a70}
html body #document>.master-page .master-approvals a{color:inherit;text-decoration:none}
html body #document>.master-page .master-note{border-left:1mm solid #168a87;background:#f0f7f7;padding:4mm 5mm;margin:6mm 0}
html body #document>.master-page .master-note p{margin:0!important;font-size:10pt!important;line-height:1.5!important}
html body #document>.master-page .master-links{display:flex;gap:6mm;flex-wrap:wrap;margin-top:7mm;font-size:10pt}
html body #document>.master-page .master-toc{display:grid;gap:3mm;margin:5mm 0}
html body #document>.master-page .master-toc>a{display:grid;grid-template-columns:10mm 1fr;gap:4mm;background:#edf6fa;border-left:1mm solid #087abd;padding:4mm 5mm;text-decoration:none;color:#103f59;break-inside:avoid}
html body #document>#MASTER-contents .master-toc{gap:2mm}
html body #document>#MASTER-contents .master-toc>a{padding-top:3mm;padding-bottom:3mm}
html body #document>.master-page .master-toc>a:nth-child(even){background:#edf7f4;border-color:#168a87}
html body #document>.master-page .master-toc strong{font-size:15pt;color:#087abd;line-height:1.3}
html body #document>.master-page .master-toc h2{font-size:12pt!important;line-height:1.3!important;margin:0 0 1.5mm!important}
html body #document>.master-page .master-toc p{font-size:9.5pt!important;line-height:1.4!important;margin:0!important;color:#486779}
html body #document>.master-page .master-toc small{display:block;font-size:8.5pt!important;margin-top:1.5mm;color:#345a70}
html body #document>.page .pf{display:flex!important;justify-content:center!important;text-align:center!important}
html body #document>#MASTER-cover .publication-type h2{font-size:27pt!important;line-height:1.2!important}
html body #document>#MASTER-cover .publication-purpose{font-size:12pt!important;line-height:1.5!important}
html body #document>#MASTER-cover .publication-path ol{grid-template-columns:1fr 1fr!important;gap:5mm!important}
html body #document>#MASTER-cover .publication-path li:after{display:none!important}
html body #document>#MASTER-cover .publication-path li>b{font-size:12pt!important;line-height:1.35!important}
html body #document>#MASTER-cover .publication-path li>small{font-size:10pt!important}
@media screen{
 html body #document>.master-page{height:auto!important;min-height:0!important;overflow:visible!important}
 html body #document>.master-page .pf{position:static!important;margin-top:10mm!important}
}
@media screen and (max-width:650px){
 html body #document>.master-page .master-approvals :is(tbody,tr,th,td){display:block;width:auto!important}
 html body #document>.master-page .master-approvals thead{display:none}
 html body #document>.master-page .master-approvals tr{margin-bottom:16px}
 html body #document>.master-page .master-approvals td{display:grid;grid-template-columns:1fr 1fr;gap:12px;padding:10px 12px!important}
 html body #document>.master-page .master-approvals td:before{content:attr(data-label);font-weight:600}
 html body #document>.master-page .master-approvals tbody th{padding:12px!important}
 html body #document>.master-page .suite-copy>h1{font-size:25px!important}
 html body #document>.master-page .master-toc>a{grid-template-columns:28px 1fr;padding:14px;gap:12px}
 html body #document>#MASTER-cover .publication-path ol{grid-template-columns:1fr!important}
}
'''


def digest(value):
    return sha256(value.encode()).hexdigest()


def fragment(html):
    return BeautifulSoup(html, 'html.parser')


def new_page(page_id, eyebrow, title, body):
    return fragment(f'''<section class="page regional-edition suite-page master-page" id="{page_id}">
      <header class="ph"><i class="logo a"></i><span>AIAE · Master sign-off document</span><i class="logo m"></i></header>
      <div class="content suite-copy"><p class="master-eyebrow">{eyebrow}</p><h1>{title}</h1>{body}</div>
      <footer class="pf"><span>Master V{MASTER_VERSION}</span><a href="#MASTER-contents">Master contents</a><span class="page-number"></span></footer>
    </section>''').section


def build():
    sources = {key: fragment((OUT / filename).read_text()) for key, filename, _, _ in DOCUMENTS}
    pages = {key: source.select('main > section.page') for key, source in sources.items()}
    filenames = {filename: key for key, filename, _, _ in DOCUMENTS}
    renames = {key: {'suite-contents': key + '-contents'} for key in sources}
    renames['OOS'].update({page['id']: 'OOS-' + page['id'] for page in pages['OOS']})
    for key, aliases in OMITTED.items():
        renames[key].update(aliases)
    versions = {}
    for key, _, _, _ in DOCUMENTS[:4]:
        versions[key] = MASTER_VERSION

    # Preserve the existing CSS cascade. Only duplicate document anchors change.
    def css_ids(css):
        css = css.replace('#suite-contents', ':is(#BRD-contents,#PRD-contents,#SAD-contents,#TDD-contents)')
        for old, new in renames['OOS'].items():
            if old != 'suite-contents':
                css = re.sub(re.escape('#' + old) + r'(?![\w-])', f':is(#{old},#{new})', css)
        return css

    master = fragment(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width, initial-scale=1"/><title>AIAE · Master Sign-Off Document · V{MASTER_VERSION}</title></head><body><main id="document"></main></body></html>')
    # Keep the late completion overrides after each document's own styles.
    # Hoisting them ahead of the technical styles changes table column widths.
    common = [style for style in sources['BRD'].select('head > style')
              if style.get('id') != 'blueprint-completion-style']
    for style in common:
        clone = deepcopy(style)
        clone.string = css_ids(style.get_text())
        master.head.append(clone)
    common_css = [style.get_text() for style in common]
    for key, source in sources.items():
        for style in source.select('head > style'):
            if style.get_text() in common_css:
                continue
            clone = master.new_tag('style')
            # Scoped additions keep architecture/technical rules off other parts.
            scoped_css = re.sub(r'\bhtml\b', 'html:where(:scope)', css_ids(style.get_text()))
            clone.string = f'@scope (html) to (section.page:not([data-source="{key}"])) {{\n{scoped_css}\n}}'
            master.head.append(clone)
    style = master.new_tag('style', id='master-signoff-style')
    style.string = MASTER_CSS
    master.head.append(style)
    editorial_style = master.new_tag('style', id='master-editorial-style')
    editorial_style.string = (OUT / 'source/master_editorial.css').read_text()
    master.head.append(editorial_style)

    cover = deepcopy(pages['BRD'][0])
    cover['id'] = 'MASTER-cover'
    cover.attrs.pop('data-page', None)
    cover['class'].append('master-page')
    cover.select_one('.publication-type h2').string = 'Master Sign-Off Document'
    cover.select_one('.publication-purpose').string = 'Business Requirements, Product Requirements, Solution Architecture and Infrastructure, and Technical Design, with one sign-off page for all four parts.'
    cover.select_one('.publication-path > p').string = 'Four parts · Four owners · One sign-off document'
    path = cover.select_one('.publication-path ol')
    path.clear()
    for n, (key, _, title, owner) in enumerate(DOCUMENTS[:4], 1):
        path.append(fragment(f'<li><span>{n:02}</span><b>{title}</b><small>{owner}</small></li>'))
    cover.select('.publication-meta b')[0].string = MASTER_VERSION
    cover.select('.publication-meta b')[1].string = '12 November 2026'
    cover.select_one('.pf > span').string = 'Master V' + MASTER_VERSION
    cover.select_one('.pf a')['href'] = '#MASTER-signoff'
    cover.select_one('.pf a').string = 'Sign-off'
    cover.select_one('.page-number').string = 'Master cover'
    master.main.append(cover)

    rows = ''
    for key, _, title, owner in DOCUMENTS[:4]:
        first_id = pages[key][0]['id']
        rows += f'<tr id="{key}-signoff"><th scope="row"><a href="#{first_id}">{title}</a></th><td data-label="Owner">{owner}</td><td data-label="Version">{escape(versions[key])}</td><td data-label="Decision">Not recorded</td><td data-label="Sign-off date">Not recorded</td></tr>'
    approvals = f'''<p class="master-lead">Record each owner’s decision and sign-off date for the version listed below.</p>
    <table class="master-approvals" aria-label="Sign-off for all four parts">
      <colgroup><col style="width:34%"><col style="width:14%"><col style="width:12%"><col style="width:20%"><col style="width:20%"></colgroup>
      <thead><tr><th scope="col">Document part</th><th scope="col">Owner</th><th scope="col">Version</th><th scope="col">Decision</th><th scope="col">Sign-off date</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
    <p>Decision: Approved / Not approved.</p>'''
    master.main.append(new_page('MASTER-signoff', 'Approval record', 'Sign-off', approvals))

    toc = '<p class="master-lead">Four document parts and four appendices. <a href="#MASTER-signoff">Sign-off for all four parts →</a></p><nav class="master-toc" aria-label="Master contents">'
    for n, (key, _, title, owner) in enumerate(DOCUMENTS, 1):
        label = f'{n:02}' if n <= 4 else chr(ord('A') + n - 5)
        target = pages[key][0]['id'] if n <= 4 else key + '-appendix'
        detail = f'Owner: {owner} · Part version: {versions[key]}' if n <= 4 else f'Appendix {label} · {len(pages[key])} retained pages'
        toc += f'<a href="#{target}"><strong>{label}</strong><div><h2>{title}</h2><p>{detail}</p></div></a>'
    toc += f'<a href="#RES-START"><strong>D</strong><div><h2>Gap Resolution and Acceptance</h2><p>Appendix D · V{MASTER_VERSION} · Specifications and acceptance</p></div></a>'
    toc += '</nav><div class="master-note"><p>Page numbers run continuously from the cover to the final appendix. <a href="#JAPAN-capabilities-1">Japan POC capability matrix — within Technical Design →</a></p></div>'
    master.main.append(new_page('MASTER-contents', 'Master contents', 'Contents', toc))

    retention = []
    for n, (key, filename, title, owner) in enumerate(DOCUMENTS, 1):
        first_id = renames[key].get(pages[key][0]['id'], pages[key][0]['id'])
        if n > 4:
            label = chr(ord('A') + n - 5)
            note = {'INFRA': 'Supporting infrastructure requirements for Part 3 — Solution Architecture and Infrastructure.', 'OOS': 'One scope register for all four parts. Product Requirements links here for exclusions, delivery boundaries and removal decisions.', 'GLOSSARY': 'Business, governance and engineering terms used across all four document parts.'}[key]
            body = f'<p class="master-lead">{note}</p><div class="master-note"><p>Original wording, diagrams, tables and page layout are retained.</p></div><div class="master-links"><a href="#{first_id}">Read Appendix {label} →</a></div>'
            master.main.append(new_page(key + '-appendix', f'Appendix {label}', title, body))

        for original in pages[key]:
            if original['id'] in OMITTED.get(key, {}):
                continue
            clone = deepcopy(original)
            original_id = original['id']
            clone['data-source'] = key
            clone['data-source-id'] = original_id
            for element in [clone, *clone.select('[id]')]:
                element['id'] = renames[key].get(element['id'], element['id'])
            for link in clone.select('[href]'):
                href = link['href']
                if href.startswith('#'):
                    link['href'] = '#' + renames[key].get(href[1:], href[1:])
                else:
                    path, _, target = href.partition('#')
                    if path in filenames:
                        destination = filenames[path]
                        target = target or pages[destination][0]['id']
                        link['href'] = '#' + renames[destination].get(target, target)
            before = original.select_one('.content').get_text()
            after = clone.select_one('.content').get_text()
            assert before == after, (filename, original_id, 'content changed')
            retention.append({'file': filename, 'source_id': original_id, 'master_id': clone['id'], 'content_sha256': digest(before), 'content_identical': before == after})
            master.main.append(clone)
            if key == 'TDD' and original_id == 'TDD-BUSINESS-CHECKS':
                for page_id, japan_title, content in JAPAN_PAGES:
                    japan_page = new_page(page_id, 'Part 4 · Technical Design · Japan POC reference', japan_title, content)
                    japan_page['data-part'] = 'TDD'
                    japan_page.select_one('.ph span').string = 'Technical Design · Japan POC reference'
                    master.main.append(japan_page)

    for page_id, title, content in RESOLUTION_PAGES:
        master.main.append(new_page(page_id, f'Appendix D · Gap resolution · V{MASTER_VERSION}', title, content))

    # Resolve specification references inside the master, without external HTML links.
    known_ids = {element['id'] for element in master.select('[id]')}
    for page in master.select('[id^="RES-"]'):
        for node in list(page.select_one('.content').find_all(string=True)):
            if node.parent.name == 'a':
                continue
            chunks = re.split(r'\b((?:RES|TDD|SAD|PRD|BRD|GLOSSARY|OOS|MASTER)-[A-Z0-9-]+)\b', str(node))
            if not any(chunk in known_ids for chunk in chunks):
                continue
            for chunk in chunks:
                if chunk in known_ids:
                    link = master.new_tag('a', href='#' + chunk)
                    link.string = chunk
                    node.insert_before(link)
                elif chunk:
                    node.insert_before(chunk)
            node.extract()

    # Apply the agreed edition to included covers; retain historical source references.
    for metadata in master.select('.publication-meta'):
        metadata.select_one('b').string = MASTER_VERSION

    scope_changes = apply_japan_scope(master)

    # Number every page, including covers, sign-off records and appendices.
    master_pages = master.select('main > section.page')
    total = len(master_pages)
    page_numbers = {page['id']: number for number, page in enumerate(master_pages, 1)}
    for page in master_pages:
        number = page_numbers[page['id']]
        page['data-page'] = str(number)
        footer = page.select_one('.pf')
        page_number = footer.select_one('.page-number').extract()
        page_number.string = f'Page {number} of {total}'
        footer.clear()
        footer.append(page_number)

    contents_ranges = []
    for key, _, _, _ in DOCUMENTS:
        for label in master.select(f'[data-source="{key}"] .suite-toc a b'):
            match = re.fullmatch(r'Pages? (\d+)(?:–(\d+))? →', label.get_text())
            assert match, label
            selected = pages[key][int(match[1])-1:int(match[2] or match[1])]
            retained = [page for page in selected if page['id'] not in OMITTED.get(key, {})]
            # An entire omitted group, such as PRD exclusions, points to its
            # single retained appendix copy. Partial groups keep local ranges.
            destinations = retained or selected
            start = page_numbers[renames[key].get(destinations[0]['id'], destinations[0]['id'])]
            end = page_numbers[renames[key].get(destinations[-1]['id'], destinations[-1]['id'])]
            if key == 'TDD' and destinations[-1]['id'] == 'TDD-BUSINESS-CHECKS':
                end = page_numbers[JAPAN_PAGES[-1][0]]
            label.string = f'Pages {start}–{end} →' if start != end else f'Page {start} →'
            contents_ranges.append({'target': label.find_parent('a')['href'], 'start': start, 'end': end})

    for link, (key, _, _, _) in zip(master.select('.master-toc > a'), DOCUMENTS):
        start = page_numbers[link['href'][1:]]
        retained = [page for page in pages[key] if page['id'] not in OMITTED.get(key, {})]
        last_id = renames[key].get(retained[-1]['id'], retained[-1]['id'])
        end = page_numbers[last_id]
        link.select_one('p').append(f' · Pages {start}–{end}')
        contents_ranges.append({'target': link['href'], 'start': start, 'end': end})

    start, end = page_numbers[JAPAN_PAGES[0][0]], page_numbers[JAPAN_PAGES[-1][0]]
    japan_link = master.select_one('#MASTER-contents .master-note a[href="#JAPAN-capabilities-1"]')
    japan_link.string = f'Technical Design: Japan POC capability matrix · Pages {start}–{end} →'
    contents_ranges.append({'target': '#JAPAN-capabilities-1', 'start': start, 'end': end})
    resolution_link = master.select_one('.master-toc > a[href="#RES-START"]')
    start, end = page_numbers[RESOLUTION_PAGES[0][0]], page_numbers[RESOLUTION_PAGES[-1][0]]
    resolution_link.select_one('p').append(f' · Pages {start}–{end}')
    contents_ranges.append({'target': '#RES-START', 'start': start, 'end': end})

    # Record the final text and the explicitly requested contents-label changes.
    for row in retention:
        page = master.find(id=row['master_id'])
        row['master_page'] = page_numbers[page['id']]
        row['master_content_sha256'] = digest(page.select_one('.content').get_text())
        row['content_identical'] = row['content_sha256'] == row['master_content_sha256']
        row['pagination_labels_updated'] = bool(page.select('.suite-toc'))
        row['version_label_updated'] = bool(page.select('.publication-meta'))

    embedded_downloads = set()
    for link in master.select('a[href]'):
        href = link['href']
        path, _, anchor = href.partition('#')
        if path == 'references/AIAE_Database_Schema.html':
            # Retain the source wording and styling without attaching the schema.
            del link['href']
        elif path and not re.match(r'^(?:https?:|mailto:|data:)', path):
            asset = OUT / path
            assert asset.is_file(), path
            assert asset.suffix != '.html', ('Unembedded HTML reference', path)
            mime = mimetypes.guess_type(asset.name)[0] or 'application/octet-stream'
            link['href'] = f'data:{mime};base64,' + base64.b64encode(asset.read_bytes()).decode()
            link['download'] = asset.name
            embedded_downloads.add(path)

    ids = Counter(element['id'] for element in master.select('[id]'))
    assert all(count == 1 for count in ids.values()), [key for key, count in ids.items() if count > 1]
    assert all(link['href'][1:] in ids for link in master.select('a[href^="#"]')), 'Broken internal link'
    target = OUT / (NAME + '.html')
    integrate_parts(master)
    update_navigation(master)
    apply_v24_design(master)
    apply_clean_layout(master)
    add_overview_pages(master)
    add_part_glossaries(master)
    apply_brd_clarity(master)
    apply_prd_clarity(master)
    build_contents(master)
    apply_visual_consistency(master)
    target.write_text(str(master))
    report = {
        'file': target.name,
        'poc_market_scope': {'included': ['Japan'], 'excluded': ['India'], 'changed_sections': scope_changes},
        'source_pages': len(retention),
        'source_pages_before_consolidation': sum(len(value) for value in pages.values()),
        'consolidated_pages': [{'file': filename, 'source_id': source_id, 'canonical_id': canonical}
                               for key, filename, _, _ in DOCUMENTS for source_id, canonical in OMITTED.get(key, {}).items()],
        'consistency_review': {**AUDIT, 'master_version': MASTER_VERSION},
        'gap_resolution': {
            'version': MASTER_VERSION, 'gap_ids': [f'GAP-{number:02}' for number in GAPS],
            'pages': [row[0] for row in RESOLUTION_PAGES],
            'implementation_evidence_claimed': False,
            'scope': 'Master-only specifications; standalone PRD and other source parts unchanged',
        },
        'japan_feature_reference': {
            'scope': 'Part 4 Technical Design in master only; PRD unchanged; static source review, not executed proof',
            'features': 18,
            'pages': [page['id'] for page in master.select('[id^="JAPAN-capabilities-"]')],
            'review_date': '2026-11-12',
            'source_sha256': {name: sha256((OUT.parents[3] / name).read_bytes()).hexdigest() for name in JAPAN_SOURCES},
        },
        'master_pages': len(master.select('main > section.page')),
        'source_page_numbering_preserved': False,
        'continuous_page_numbering': True,
        'contents_ranges': contents_ranges,
        'source_content_preserved_except_pagination': False,
        'source_content_preserved_except_pagination_and_version_labels': False,
        'all_source_content_identical': all(row['content_identical'] for row in retention),
        'sources': {filename: sha256((OUT / filename).read_bytes()).hexdigest() for _, filename, _, _ in DOCUMENTS},
        'embedded_schema_reference': None,
        'embedded_downloads': sorted(embedded_downloads),
        'parts': [{'part': n, 'title': title, 'version': versions[key], 'owner': owner, 'decision': 'Not recorded', 'sign_off_date': 'Not recorded'} for n, (key, _, title, owner) in enumerate(DOCUMENTS[:4], 1)],
        'retention': retention,
    }
    (OUT / (NAME + '_Validation.json')).write_text(json.dumps(report, indent=2))
    print(f'{target.name}: {len(retention)} retained source pages; {report["master_pages"]} total pages.')


if __name__ == '__main__':
    build()
