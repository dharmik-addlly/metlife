"""Verify master-only specifications, tracker mappings, history and scope boundaries."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
from bs4 import BeautifulSoup
from openpyxl import load_workbook
from master_gap_resolution import GAPS, PAGES, status
from build_master_signoff import MASTER_VERSION

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parents[3]

def main():
    master = BeautifulSoup((OUT/'AIAE_Master_Sign_Off.html').read_text(), 'html.parser')
    tracker = load_workbook(ROOT/'AIAE_Blueprint_v2_Gap_Tracker_v4.xlsx')
    checks = {}
    checks['all_70_ids_mapped'] = set(GAPS) == set(range(1, 71))
    checks['all_supplement_pages_present'] = all(master.find(id=key) for key, _, _ in PAGES)
    checks['all_gap_references_resolve'] = all(master.find(id=key) for row in GAPS.values() for key in row[1].split())
    for row in list(tracker['Gap Tracker'].values)[1:]:
        number = int(row[0].split('-')[1])
        checks[f'tracker_{number:02}'] = row[10] == status(number) and all(key in row[11] for key in GAPS[number][1].split())
    checks['correct_severity_counts'] = Counter(row[2] for row in list(tracker['Gap Tracker'].values)[1:]) == Counter(Critical=12, High=33, Medium=24, Low=1)
    checks['legacy_history_present'] = all(name in tracker for name in ['Original v4 Gap Tracker','Original v4 Summary','Original v4 Context'])
    checks['no_current_implemented_claim'] = not any('CLOSED / IMPLEMENTED' in str(cell.value) for sheet in ['Gap Tracker','Summary','Master Review'] for row in tracker[sheet] for cell in row)
    checks['four_signoffs_remain_pending'] = len(master.select('.master-approvals tbody tr')) == 4 and all('Not recorded' in row.get_text() for row in master.select('.master-approvals tbody tr'))
    checks['japan_matrix_18_features'] = sum(len(page.select('tbody tr')) for page in master.select('[id^="JAPAN-capabilities-"]')) == 18
    page_ids = [page['id'] for page in master.select('main>.page')]
    checks['japan_matrix_within_technical_design'] = all(
        page_ids.index('TDD-BUSINESS-CHECKS') < page_ids.index(f'JAPAN-capabilities-{number}') < page_ids.index('TDD-INFRA')
        for number in [1, 2, 3])
    checks['japan_not_separate_appendix'] = master.select_one('.master-toc>a[href="#JAPAN-capabilities-1"]') is None
    required = {
        'RES-JAPAN': ['58', 'untested', 'not been supplied', 'score computation'],
        'RES-PAUSE': ['/pause', '/resume', '409', '403', 'source'],
        'RES-SIMULATION': ['inconclusive', 'human', 'live', 'protected'],
        'RES-OUTCOMES': ['received_at', 'occurred_at', '409', 'causation'],
        'RES-DECISIONS': ['pending', 'not recorded', 'before', 'evidence'],
        'RES-UPGRADES': ['schema_version', '100', 'engineers', 'excluded'],
        'RES-OPERATIONS': ['development sandbox', 'production', 'not included'],
    }
    for key, phrases in required.items():
        text = master.find(id=key).get_text(' ', strip=True).lower()
        checks[key] = all(value.lower() in text for value in phrases)
    paragraphs = defaultdict(list)
    for page in master.select('main>.page'):
        for node in page.select('.content p'):
            text = ' '.join(node.get_text(' ', strip=True).split())
            if len(text) > 150:
                paragraphs[text].append(page['id'])
    duplicates = {text: ids for text, ids in paragraphs.items() if len(set(ids)) > 1}
    checks['no_repeated_long_paragraphs'] = not duplicates
    backup_location = Path('/tmp/aiae-gap-backup-location.txt')
    if backup_location.exists():
        backup = Path(backup_location.read_text())
        hashes = json.loads((backup/'source_hashes.json').read_text())
        checks['all_standalone_html_unchanged'] = all(sha256(Path(name).read_bytes()).hexdigest() == digest for name, digest in hashes.items())
        old = BeautifulSoup((backup/'AIAE_Master_Sign_Off.html').read_text(), 'html.parser')
        # Relocation changes contents ranges and the Japan section label only.
        def normalized_content(page):
            content = BeautifulSoup(str(page.select_one('.content')), 'html.parser')
            for label in content.select('.suite-toc a b'):
                label.string = 'Page range'
            if page['id'].startswith('JAPAN-'):
                for label in content.select('.master-eyebrow'):
                    label.decompose()
            return content.get_text(' ', strip=True)
        checks['all_original_content_preserved'] = all(
            normalized_content(master.find(id=page['id'])) == normalized_content(page)
            for page in old.select('main>.page') if page.get('data-source') or page['id'].startswith('JAPAN-'))
        original = load_workbook(backup/'AIAE_Blueprint_v2_Gap_Tracker_v4.xlsx')
        checks['archived_original_claims_preserved'] = list(original['Gap Tracker'].values) == list(tracker['Original v4 Gap Tracker'].values)
    report = {'master_version': MASTER_VERSION, 'supplement_version': '0.1', 'review_date': '2026-11-12',
              'master_pages': len(master.select('main>.page')), 'gap_count': len(GAPS),
              'checks': checks, 'duplicate_paragraphs': duplicates,
              'execution_evidence_claimed': False,
              'remaining': 'Actual owner assignments, approvals, service details, benchmark/UAT and deployment/handover evidence.'}
    (OUT/'AIAE_Gap_Resolution_Validation.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    failures = [key for key, value in checks.items() if not value]
    print(json.dumps({'checks': len(checks), 'failures': failures, 'pages': report['master_pages'], 'duplicate_paragraphs': duplicates}, indent=2))
    if failures:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
