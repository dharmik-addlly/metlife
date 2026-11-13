"""Reconcile tracker claims with master specifications; archive legacy claims intact."""
from collections import Counter
from pathlib import Path
import json
from bs4 import BeautifulSoup
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from master_gap_resolution import GAPS, status
from build_master_signoff import MASTER_VERSION

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parents[3]
TRACKER = ROOT / 'AIAE_Blueprint_v2_Gap_Tracker_v4.xlsx'

def main():
    workbook = load_workbook(TRACKER)
    for current, archived in [('Gap Tracker', 'Original v4 Gap Tracker'),
                              ('Summary', 'Original v4 Summary'),
                              ('Platform Context', 'Original v4 Context')]:
        if archived not in workbook:
            copy = workbook.copy_worksheet(workbook[current])
            copy.title = archived
    master = BeautifulSoup((OUT / 'AIAE_Master_Sign_Off.html').read_text(), 'html.parser')
    locations = {page['id']: int(page['data-page']) for page in master.select('main > .page')}
    rows = list(workbook['Gap Tracker'].iter_rows(min_row=2))
    assert len(rows) == 70
    severity = Counter(row[2].value for row in rows)
    gap_sheet = workbook['Gap Tracker']
    gap_sheet['D1'] = 'Original blueprint statement (historical reference)'
    gap_sheet['E1'] = 'Original gap (historical request)'
    gap_sheet['J1'] = 'Original ask (reference only; current scope/disposition in K–M)'
    gap_sheet['K1'] = f'Current disposition — master V{MASTER_VERSION}'
    gap_sheet['L1'] = 'Current master sections and pages'
    gap_sheet['M1'] = 'Required closure evidence / owner (not an implementation claim)'
    review_rows = []
    for row in rows:
        number = int(row[0].value.split('-')[1])
        topic, refs, owner, pending = GAPS[number]
        references = '; '.join(f'{key} (p.{locations[key]})' for key in refs.split())
        row[10].value = status(number)
        row[11].value = references
        row[12].value = f'{owner}. {pending}'
        row[10].fill = PatternFill('solid', fgColor='E2EFDA' if number == 60 else 'FFF2CC')
        for cell in row[10:13]:
            cell.alignment = Alignment(wrap_text=True, vertical='top')
        review_rows.append([f'GAP-{number:02}', row[2].value, topic, status(number), references,
                            owner, pending, 'Document inspection only' if number == 60 else 'Not supplied',
                            'Not recorded'])
    gap_sheet.freeze_panes = 'D2'
    gap_sheet.auto_filter.ref = gap_sheet.dimensions
    for col, width in [('K', 45), ('L', 62), ('M', 85)]:
        gap_sheet.column_dimensions[col].width = width

    # Recreate only the current summaries; the original worksheets are retained.
    for name in ['Summary', 'Platform Context', 'Master Review']:
        if name in workbook:
            position = workbook.sheetnames.index(name)
            del workbook[name]
            workbook.create_sheet(name, position)
        else:
            workbook.create_sheet(name)
    summary = workbook['Summary']
    for row in [
        [f'AIAE gap tracker — reconciled to master V{MASTER_VERSION}, Appendix D V0.1'],
        ['Review date', '12 November 2026'],
        ['Interpretation', 'Specifications and scope dispositions are documented; implementation and sign-off are not inferred.'],
        ['Severity', 'Actual gap count'],
        *[[level, severity[level]] for level in ['Critical', 'High', 'Medium', 'Low']],
        ['Total mapped', len(GAPS)],
        [],
        ['Current disposition', 'Count'],
        *[[key, value] for key, value in Counter(status(n) for n in GAPS).items()],
        ['Implementation closures evidenced by this review', 0],
        [],
        ['Still required', 'Actual owner/deputy assignments, scope acknowledgements, approvals, targets, service details and exact-version execution evidence.'],
        ['Legacy history', 'Original v4 Gap Tracker, Original v4 Summary and Original v4 Context preserve prior claims. They do not describe current closure.'],
        ['Current document', 'docs/aiae/blueprint/Four_Document_Suite_V0.1/AIAE_Master_Sign_Off.html'],
    ]:
        summary.append(row)
    context = workbook['Platform Context']
    for row in [
        ['Current master scope — AIAE Lead Management'],
        ['Standalone source parts remain unchanged. The master Technical Design includes Japan reference features; Appendix D adds gap specifications and dispositions.'],
        ['Japan/India portability and Japan business-process simulation use approved fixtures and mocks in the development sandbox.'],
        ['Platform self-improvement, score calculation/training, chatbots, live market connections and production operations remain excluded.'],
        ['Approved platform-service APIs and controlled sandbox CI/CD remain permitted. Additional installations require separate activation approval.'],
        ['Decision and sign-off dates are not recorded. Legacy 100% implemented claims are preserved only in the archived worksheets.'],
    ]:
        context.append(row)
    review = workbook['Master Review']
    review.append(['Gap ID', 'Severity', 'Topic', 'Current disposition', 'Master reference',
                   'Coordinating / responsible role', 'Pending closure', 'Execution evidence', 'Owner acceptance date'])
    for row in review_rows:
        review.append(row)
    review.freeze_panes = 'D2'
    review.auto_filter.ref = review.dimensions
    for sheet in [summary, context, review]:
        for cell in sheet[1]:
            cell.font = Font(color='FFFFFF', bold=True)
            cell.fill = PatternFill('solid', fgColor='103F59')
        for row in sheet:
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical='top')
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = 46
    context.column_dimensions['A'].width = 120
    summary.column_dimensions['A'].width = 65
    summary.column_dimensions['B'].width = 110
    for col, width in [('A', 12), ('B', 12), ('C', 28), ('D', 45), ('E', 58), ('F', 35), ('G', 75), ('H', 28), ('I', 25)]:
        review.column_dimensions[col].width = width
    for row in range(2, review.max_row + 1):
        review.row_dimensions[row].height = 60
    workbook.active = workbook.sheetnames.index('Summary')
    workbook.save(TRACKER)
    print(json.dumps({'tracker': str(TRACKER), 'mapped': len(GAPS), 'severity': dict(severity),
                      'dispositions': dict(Counter(status(n) for n in GAPS))}, indent=2))

if __name__ == '__main__':
    main()
