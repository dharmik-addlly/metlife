"""Preserve available source questions/gaps and add explicit scope classifications."""
from pathlib import Path
from copy import copy
from hashlib import sha256
import json
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/aiae/blueprint/V0.1'
QUESTIONS = ROOT / 'docs/aiae/platform-reference/techstack_agent_summary/AIAE Lead Nurturing Questions Techstack v2.xlsx'
GAPS = ROOT / 'AIAE_Blueprint_v2_Gap_Tracker_v4.xlsx'
REGIONAL = 'Regional / applicable / in-scope'
MARKET = 'Market-dependent / deferred to a later phase'


def dropdown(sheet, column, values):
    rule = DataValidation(type='list', formula1='"' + ','.join(values) + '"', allow_blank=True)
    rule.errorStyle = 'stop'
    rule.showErrorMessage = True
    rule.errorTitle = 'Choose a listed classification'
    rule.error = 'Use one of the two agreed classification values.'
    rule.showDropDown = False
    sheet.add_data_validation(rule)
    rule.add(f'{column}2:{column}1001')


def style(sheet, widths):
    sheet.freeze_panes = 'B2'
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='103F59')
        cell.font = Font(name='Arial', size=10, color='FFFFFF', bold=True)
        cell.alignment = Alignment(vertical='center', wrap_text=True)
    sheet.row_dimensions[1].height = 32
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name='Arial', size=10, color='254B60')
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            if cell.row % 2 == 0:
                cell.fill = PatternFill('solid', fgColor='EDF6FA')
    for col, width in widths.items():
        sheet.column_dimensions[col].width = width
    sheet.auto_filter.ref = sheet.dimensions


source_hashes = {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in [QUESTIONS, GAPS]}
source_questions = load_workbook(QUESTIONS)['Questions and Data']
questions = [(row, source_questions.cell(row, 1).value) for row in range(4, 34)]
assert len(questions) == 30 and all(text for _, text in questions)
book = Workbook()
summary = book.active
summary.title = 'Read first'
summary.append(['Source inventory', 'Finding'])
for row in [
    ('Located source', str(QUESTIONS.relative_to(ROOT))),
    ('Original question identifiers', 'Not supplied. Original order and cell references are preserved; no question IDs have been invented.'),
    ('Questions found', 30), ('Regional / applicable / in-scope', 30), ('Market-dependent / deferred to a later phase', 0),
    ('Scope of this register', '30 questions in Questions and Data, A4:A33. All concern platform delivery, controls or its validation arrangements. This is not claimed to be the missing original approximately 70-question review document.'),
    ('Other evidence', 'The gap workbooks contain 70 gap records and review requests. They have not been relabelled as a separate original question source.'),
    ('Classification meaning', 'Classification identifies the principal topic. It does not approve tools, access, scope additions or implementation, or turn MetLife-led UAT into an AIAE activity.'),
]: summary.append(row)
style(summary, {'A':38, 'B':110})
for n in range(2, summary.max_row + 1): summary.row_dimensions[n].height = 48
sheet = book.create_sheet('Question classification')
sheet.append(['Question ID', 'Original question', 'Classification', 'Classification rationale', 'Source reference', 'Notes'])
for row, text in questions:
    note = 'Original source has no question ID or response. Wording and order preserved.'
    rationale = 'Concerns reusable AIAE platform design, delivery or controls; it can be assessed in an isolated regional POC without live market-system integration.'
    if row in (17, 18, 19):
        rationale = 'Concerns platform and POC test arrangements. AIAE development proof and MetLife-led formal QA/UAT are separate responsibilities; production operation remains excluded.'
    if row == 30:
        rationale = 'Approved platform-service connectivity is an in-scope enabler. Market-system and production connections are excluded; a permitted destination must be explicitly authorized.'
    sheet.append([None, text, REGIONAL, rationale, f'{QUESTIONS.name} | Questions and Data!A{row}', note])
    sheet.row_dimensions[sheet.max_row].height = 108
style(sheet, {'A':16,'B':85,'C':39,'D':70,'E':56,'F':54})
dropdown(sheet, 'C', [REGIONAL, MARKET])
question_out = OUT / 'AIAE_Review_Questions_Classification.xlsx'
book.save(question_out)

# Principal dependencies are reviewed by meaning. Mixed records retain their
# reusable platform part in the blueprint; classification does not rewrite them.
market = {
    1:'Live outcome detection, feed latency and customer-signal ingestion require an authorized market source. Synthetic proposal tests remain in scope.',
    4:'Live customer experimentation, holdout populations and business effect require separate market authorization and an approved measurement plan.',
    7:'Production promotion, live release and operational verification are outside the current POC; candidate development testing is retained.',
    11:'Historical/live outcome replay and effect measurement require approved market data. Synthetic proposal-quality testing does not establish live improvement.',
    12:'The requested Oracle, web-form and campaign connectors and their mappings are market integrations. Current interfaces are mocks.',
    21:'Market compliance-rule implementation and message-template decisions require local owners. Platform review and enforcement mechanisms remain in scope.',
    23:'Language/locale packs for additional Asian markets require their own sources, reviewers and scope. The current validation uses the approved Japan pack.',
    27:'Business-outcome data sources, mappings, latency and attribution require market-owned feeds and a separately approved study.',
    30:'Live segment-disparity measurement requires permitted populations, attributes and market review. Platform safety checks still apply to synthetic cases.',
    31:'Local data-classification and retention values require market Data/Privacy decisions. Reusable controls and record-class templates remain platform concerns.',
    40:'A third-market onboarding demonstration is additional market scope. The reusable isolation pattern is retained as design.',
    42:'The requested local pilot benefit targets depend on a market implementation that is excluded. Japan-reference and platform engineering measures replace those current-phase commitments.',
    48:'Real-market outcome improvement and next-market activation require separate scope; the current schedule targets platform and Japan POC handoff.',
    51:'Live business analysis thresholds and attribution depend on the authorized outcome-study baseline and data. Synthetic demonstrations retain an inconclusive result.',
    54:'Additional national/local identifier packs need market-owned definitions and validation. The platform detector mechanism and approved Japan synthetic pack remain in scope.',
    57:'Post-release business effect requires market data, authorization and observation time. Current tests demonstrate only synthetic proposal quality.',
}
book = load_workbook(GAPS)
sheet = book['Gap Tracker']
original_columns = sheet.max_column
assert original_columns == 13
sheet.cell(1, 14, 'Classification')
sheet.cell(1, 15, 'Classification rationale (V0.1)')
counts = {'AIAE': 0, 'Regional Dependency': 0}
for row in range(2, 72):
    number = int(sheet.cell(row, 1).value.split('-')[1])
    value = 'Regional Dependency' if number in market else 'AIAE'
    rationale = market.get(number, 'Principal topic is reusable platform architecture, engineering workflow, controls, evidence or delivery governance. Market examples remain source history; additional integrations, agents or live operations are not automatically included in V0.1.')
    for col, text in [(14, value), (15, rationale)]:
        cell = sheet.cell(row, col, text)
        cell.font = Font(name='Arial', size=10, color='103F59')
        cell.alignment = Alignment(vertical='top', wrap_text=True)
        cell.fill = PatternFill('solid', fgColor='EDF6FA')
    counts[value] += 1
sheet.column_dimensions['N'].width = 26
sheet.column_dimensions['O'].width = 78
for col in (14,15):
    sheet.cell(1,col)._style = copy(sheet.cell(1,13)._style)
sheet.freeze_panes = 'C2'
sheet.auto_filter.ref = 'A1:O71'
dropdown(sheet, 'N', ['AIAE', 'Regional Dependency'])
readme = book.create_sheet('V0.1 classification', 0)
readme.append(['Record', 'Meaning'])
for row in [
    ('Source', GAPS.name), ('Original gap records preserved',70),
    ('AIAE', counts['AIAE']), ('Regional Dependency', counts['Regional Dependency']),
    ('Original content', 'All original worksheets, fields, record order, wording, formulas and historical statuses are retained. Existing market-specific records are deliberately preserved.'),
    ('Historical closure status', 'CLOSED / IMPLEMENTED and v4.0 references are original source values. They do not certify V0.1 implementation or acceptance. The blueprint readiness register is the current publication evidence statement.'),
    ('Classification meaning', 'AIAE means the principal gap concerns reusable platform behavior. Regional Dependency means its principal implementation or validation needs market decisions, data, systems or rollout. Neither value grants scope or access.'),
]:readme.append(row)
style(readme, {'A':36, 'B':115})
for row in range(2,readme.max_row+1):readme.row_dimensions[row].height=48
gap_out=OUT/'AIAE_Gap_Tracker_V0.1.xlsx'
book.save(gap_out)

# Reload the actual files and compare every original cell, including formulas.
copy_book=load_workbook(gap_out)
original=load_workbook(GAPS)
checked=0
for name in original.sheetnames:
    for row in original[name]:
        for cell in row:
            assert copy_book[name][cell.coordinate].value == cell.value, (name,cell.coordinate)
            checked += 1
copied_questions=load_workbook(question_out)['Question classification']
assert [copied_questions.cell(n,2).value for n in range(2,32)] == [text for _,text in questions]
for p, name, column, values in [(question_out,'Question classification','C',[REGIONAL,MARKET]),(gap_out,'Gap Tracker','N',['AIAE','Regional Dependency'])]:
    saved=load_workbook(p)[name]
    rule=next(v for v in saved.data_validations.dataValidation if f'{column}2:{column}1001' in str(v.sqref))
    assert rule.type=='list' and rule.errorStyle=='stop' and rule.showErrorMessage and not rule.showDropDown
    assert rule.formula1=='"'+','.join(values)+'"'
assert all(sha256((ROOT/p).read_bytes()).hexdigest()==digest for p,digest in source_hashes.items())
report={'status':'passed','source_hashes':source_hashes,'question_count':30,'question_classifications':{REGIONAL:30,MARKET:0},'gap_count':70,'gap_classifications':counts,'original_cells_compared':checked,'question_wording_and_order_preserved':True,'gap_values_and_formulas_preserved':True,'dropdowns':'Native list validation, stop on invalid entry, existing rows through row 1001; XML/configuration verified by reopening, not an Excel UI interaction.','limitation':'Separate original approximately 70-question review source not located; 30 available platform questions classified without creating substitutes.'}
(OUT/'register_validation.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='source_hashes'},indent=2))
