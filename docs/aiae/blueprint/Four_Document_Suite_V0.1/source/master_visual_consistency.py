"""Keep the master blueprint's V2.4 visual system consistent across parts."""
from pathlib import Path

COMPACT_PAGES = {
    'PRD-SUCCESS', 'PRD-IMPROVEMENT', 'SAD-01', 'SAD-04', 'SAD-VERSIONS',
    'TDD-SUMMARY', 'TDD-04', 'TDD-SCHEMA', 'TDD-06', 'TDD-CHANGE-REVIEW',
    'TDD-MODEL', 'TDD-SANDBOX', 'TDD-THREATS', 'RES-JAPAN', 'TDD-RECOVERY',
    'TDD-RETENTION', 'TDD-RETENTION-CLASSES', 'TDD-REGIONAL-HANDOVER',
    'TDD-SCENARIOS-1', 'TDD-SCENARIOS-3', 'INFRA-AIAE', 'INFRA-POC',
}


def apply_visual_consistency(soup):
    document = soup.find(id='document')
    if document is None:
        return
    parts = {
        'BRD-cover': '01 / Business Requirements',
        'PRD-cover': '02 / Product Requirements',
        'SAD-cover': '03 / Solution Architecture',
        'TDD-cover': '04 / Technical Design',
        'INFRA-appendix': 'Appendix A / Infrastructure Requirements',
        'OOS-appendix': 'Appendix B / Out-of-Scope Register',
    }
    part = None
    for page in document.select(':scope > .page'):
        part = parts.get(page.get('id'), part)
        if 'suite-cover' in page.get('class', []):
            continue
        header = page.select_one('.ph span')
        if header is None:
            continue
        if part:
            header.string = part + (' · Contents' if 'v24-contents-page' in page.get('class', []) else ' · Review draft')
        if not part or 'v24-contents-page' in page.get('class', []):
            continue
        content = page.select_one('.content')
        if content is None or content.find('h1', recursive=False) is None:
            continue
        if content.select_one(':scope > :is(.bc-kicker,.master-eyebrow,.executive-eyebrow,.blueprint-page-kicker)'):
            continue
        kicker = soup.new_tag('p', attrs={'class': 'blueprint-page-kicker'})
        kicker.string = part
        content.insert(0, kicker)
    for page in document.select(':scope > .page.clean-reading-page'):
        classes = page.get('class', [])
        if page.get('id') in {'PRD-SUCCESS', 'SAD-01', 'TDD-SUMMARY', 'TDD-SANDBOX', 'INFRA-AIAE'}:
            if 'blueprint-open-layout' in classes:
                classes.remove('blueprint-open-layout')
                page['class'] = classes
            continue
        if 'brd-clarity' in classes or 'part-glossary-page' in classes:
            continue
        content = page.select_one('.content')
        if content is None or content.find('h1', recursive=False) is None:
            continue
        if content.select_one(':scope > table, :scope > .blueprint-detail table'):
            if 'blueprint-open-layout' not in classes:
                classes.append('blueprint-open-layout')
                page['class'] = classes
    for page in document.select(':scope > .page.clean-reading-page'):
        content = page.select_one('.content')
        if content is None or 'part-glossary-page' in page.get('class', []):
            continue
        tables = content.find_all('table')
        if len(tables) != 1 or len(content.get_text(' ', strip=True)) >= 1800:
            continue
        rows = tables[0].select('tbody tr')
        columns = max((len(row.find_all(['td', 'th'], recursive=False)) for row in tables[0].select('tr')), default=0)
        if len(rows) <= 6 and columns <= 2 and 'blueprint-airy-table' not in page.get('class', []):
            page['class'] = page.get('class', []) + ['blueprint-airy-table']
    for page in document.select(':scope > .v24-contents-page'):
        if page.get('id') == 'MASTER-contents':
            continue
        rows = page.select('.v24-toc-row')
        if len(rows) <= 8 and 'blueprint-short-contents' not in page.get('class', []):
            page['class'] = page.get('class', []) + ['blueprint-short-contents']
    # Use the actual overview components throughout the body, rather than only
    # matching their colours. Covers and contents retain their navigation roles.
    for page in document.select(':scope > .page'):
        classes = page.get('class', [])
        template = ('cover' if 'suite-cover' in classes else
                    'contents' if 'v24-contents-page' in classes else
                    'overview' if 'specific-overview' in classes else
                    'diagram' if page.select_one('.content > svg,.content > figure') else
                    'reference' if page.select_one('.content table') else 'story')
        page['data-design-template'] = template
        if 'blueprint-unified-page' not in classes:
            page['class'] = classes + ['blueprint-unified-page']
        if page.get('id') in COMPACT_PAGES:
            page['class'] = [c for c in page.get('class', []) if c != 'blueprint-airy-table']
            if 'blueprint-compact-page' not in page.get('class', []):
                page['class'].append('blueprint-compact-page')
        if template in {'cover', 'contents', 'overview'}:
            continue
        content = page.select_one('.content')
        if content is None:
            continue
        for index, heading in enumerate(content.select(':scope > h2,:scope > .blueprint-detail > h2'), 1):
            if 'blueprint-section-heading' not in heading.get('class', []):
                heading['class'] = heading.get('class', []) + ['blueprint-section-heading']
            if not heading.select_one('.blueprint-section-index'):
                badge = soup.new_tag('span', attrs={'class': 'blueprint-section-index', 'aria-hidden': 'true'})
                badge.string = f'{index:02}'
                heading.insert(0, badge)
        for card in content.select('.bc-cards > article,.bc-tiles > article,.bc-steps > div,.bc-flow > li,.bc-journey-lanes > article,.bc-comparison > article,.bc-stage-stack > article,.bc-value-scorecard > article,.tech-cards > article,.sad-cards > article,.alignment-cards > article,.sad-schema-card,.scope-business-grid > article,.prd-removal-register > article'):
            if 'blueprint-content-card' not in card.get('class', []):
                card['class'] = card.get('class', []) + ['blueprint-content-card']
        for group in content.select('.bc-cards,.bc-tiles,.bc-steps,.bc-flow,.bc-journey-lanes,.bc-comparison,.bc-stage-stack,.bc-value-scorecard,.tech-cards,.sad-cards,.alignment-cards,.sad-schema-cards,.scope-business-grid,.prd-removal-register'):
            if 'blueprint-card-group' not in group.get('class', []):
                group['class'] = group.get('class', []) + ['blueprint-card-group']
    old = soup.find('style', id='master-visual-consistency')
    if old:
        old.decompose()
    style = soup.new_tag('style', id='master-visual-consistency')
    style.string = Path(__file__).with_name('master_visual_consistency.css').read_text()
    soup.head.append(style)
