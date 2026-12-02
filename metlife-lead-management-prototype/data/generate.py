"""Rebuild the Japan test dataset from the four immutable synthetic source workbooks.

Run: python data/generate.py [--check]
Requires openpyxl. No network, models, random values or current-clock dependencies.
"""
from __future__ import annotations

import argparse
import collections
import copy
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent
AS_OF = '2026-12-01T10:00:00+09:00'
VERSION = 'japan-lead-management-2026-12-01-v1'
FILES = ['TYecQuoteMst', 'TConsultReq', 'TSeminarConsultReq', 'AdobeAnalytics']
DISCLOSURE = 'Product terms, eligibility and exclusions apply. No guaranteed result.'
DEMO_NAMES = (
    'Ai Onoda', 'Asami Sonobe', 'Etsuko Matsu', 'Keiko Jozuka', 'Yuriko Kabata', 'Yu Kobayashi',
    'Rina Shiromoto', 'Mina Arai', 'Haruka Ito', 'Hiro Sato', 'Aya Mori', 'Naoki Suzuki',
    'Miho Kato', 'Ren Watanabe', 'Yui Nakamura', 'Akira Yamada', 'Mai Hayashi', 'Shin Yamamoto',
    'Nana Abe', 'Yuki Ikeda', 'Kaori Fujita', 'Kei Shimizu', 'Sora Endo', 'Jun Ogawa',
    'Ami Matsuda', 'Ryo Kimura',
)
PREFECTURES = {
    '北海道': 'Hokkaido', '青森県': 'Aomori', '岩手県': 'Iwate', '宮城県': 'Miyagi',
    '秋田県': 'Akita', '山形県': 'Yamagata', '福島県': 'Fukushima', '茨城県': 'Ibaraki',
    '栃木県': 'Tochigi', '群馬県': 'Gunma', '埼玉県': 'Saitama', '千葉県': 'Chiba',
    '東京都': 'Tokyo', '神奈川県': 'Kanagawa', '新潟県': 'Niigata', '富山県': 'Toyama',
    '石川県': 'Ishikawa', '福井県': 'Fukui', '山梨県': 'Yamanashi', '長野県': 'Nagano',
    '岐阜県': 'Gifu', '静岡県': 'Shizuoka', '愛知県': 'Aichi', '三重県': 'Mie',
    '滋賀県': 'Shiga', '京都府': 'Kyoto', '大阪府': 'Osaka', '兵庫県': 'Hyogo',
    '奈良県': 'Nara', '和歌山県': 'Wakayama', '鳥取県': 'Tottori', '島根県': 'Shimane',
    '岡山県': 'Okayama', '広島県': 'Hiroshima', '山口県': 'Yamaguchi', '徳島県': 'Tokushima',
    '香川県': 'Kagawa', '愛媛県': 'Ehime', '高知県': 'Kochi', '福岡県': 'Fukuoka',
    '佐賀県': 'Saga', '長崎県': 'Nagasaki', '熊本県': 'Kumamoto', '大分県': 'Oita',
    '宮崎県': 'Miyazaki', '鹿児島県': 'Kagoshima', '沖縄県': 'Okinawa',
}
MEMO_ENGLISH = {
    '現在の収入や将来設計を踏まえた提案を期待しています': 'I would like options that fit my current income and future plans.',
    '複数の商品を比較しながら説明してもらえると助かります': 'Please explain how several products compare.',
    '無理のないプランがあれば比較検討したいと考えています': 'I would like to compare affordable plans.',
    '具体的な金額感や保障期間についても詳しく知りたいです': 'I would like more detail on costs and coverage periods.',
    '専門用語は噛み砕いて説明してもらえるとありがたいです': 'Please explain technical terms in plain language.',
    '至急ではありませんが近いうちに説明を受けたいです': 'This is not urgent, but I would like an explanation soon.',
    '可能であれば今週中に案内をお願いします': 'Please send me information this week if possible.',
    '理由としては家族への影響が挙げられます': 'I am concerned about the impact on my family.',
    '特に医療保険に関心があります': 'I am particularly interested in medical insurance.',
    '理由としては契約内容の分かりにくさが挙げられます': 'I find the policy terms difficult to understand.',
    '現在加入中の保険内容について再確認したく相談を希望しています': 'I would like to review my current insurance coverage with an advisor.',
    '特にがん保険に関心があります': 'I am particularly interested in cancer insurance.',
    '将来の生活設計を考える中で保険の見直しが必要だと感じました': 'Planning for the future made me want to review my insurance.',
    '医療費や老後資金への不安が高まり専門家の意見を聞きたいです': 'I am concerned about medical expenses and retirement savings and would like professional advice.',
    '理由としては保険料の負担が挙げられます': 'I am concerned about the cost of premiums.',
    '時間に余裕はありますが前向きに検討しています': 'I have time and am seriously considering my options.',
    '特に生命保険に関心があります': 'I am particularly interested in life insurance.',
    '最近家族構成に変化があり保障内容が気になっています': 'My family circumstances recently changed, and I would like to review my coverage.',
    'できれば早めに連絡を希望します': 'Please contact me soon if possible.',
    '周囲の勧めもあり保険全体を整理したいと考えています': 'People close to me recommended reviewing my overall insurance coverage.',
    '理由としては将来的なリスクが挙げられます': 'I am concerned about future risks.',
    '理由としては保障範囲の不足が挙げられます': 'I am concerned about gaps in my coverage.',
    '今月中に一度相談できると助かります': 'I would appreciate a consultation this month.',
    '特に学資保険に関心があります': 'I am particularly interested in education insurance.',
    '特に収入保障保険に関心があります': 'I am particularly interested in income protection insurance.',
    '特に終身保険に関心があります': 'I am particularly interested in whole life insurance.',
    '特に介護保険に関心があります': 'I am particularly interested in long-term care insurance.',
    '自分の生活状況について相談したいです': 'I would like to discuss my circumstances.',
    '近いうちに相談を希望します': 'I would like a consultation soon.',
    'セミナー参加をきっかけに保険の見直しを考えています': 'Attending the seminar prompted me to review my insurance.',
    '話を聞いて将来の備えが気になりました': 'The session made me think about preparing for the future.',
    '資料を見て保険の必要性を感じました': 'Reading the materials made me consider my insurance needs.',
    '将来のリスクについて相談したいです': 'I would like to discuss future risks.',
    '急ぎではありませんが検討中です': 'I am considering my options and am in no rush.',
    '保障額について相談したいです': 'I would like to discuss coverage amounts.',
    '説明会で聞いた内容について改めて確認したいです': 'I would like to confirm what was covered in the briefing.',
    '時間がある際に案内をお願いします': 'Please send me information when convenient.',
    'まずは話を聞きたいです': 'I would like to hear more first.',
    '現在の契約内容について相談したいです': 'I would like to discuss my current policy.',
    '特に家族向けの保障に関心があります': 'I am particularly interested in coverage for my family.',
    '可能であれば早めに相談したいです': 'I would like a consultation as soon as possible.',
    '特に老後の保障に関心があります': 'I am particularly interested in retirement protection.',
    '無理のない内容か確認したいです': 'I would like to check whether the plan is affordable.',
    'セミナー後、自分に合う保険か相談したくなりました': 'After the seminar, I would like advice about which insurance fits my needs.',
    '保険料の負担について相談したいです': 'I would like to discuss premium affordability.',
    '特に保険全体の設計に関心があります': 'I am particularly interested in planning my overall coverage.',
    'いくつかの選択肢を比較したいです': 'I would like to compare several options.',
    'セミナー内容を踏まえた説明を希望します': 'I would like an explanation that builds on the seminar.',
    '基本的な点から説明してほしいです': 'Please start with the basics.',
}


def english_memo(memo):
    sentences = dict.fromkeys(part.strip() for part in memo.split('。') if part.strip())
    return ' '.join(MEMO_ENGLISH.get(sentence, sentence) for sentence in sentences)


def clean(value):
    if value is None or str(value).strip().upper() in ('', 'NULL'):
        return None
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value.strip() if isinstance(value, str) else value


def flag(value):
    if value is None:
        return None
    if str(value).lower() in ('true', 'y', '1', 'yes'):
        return True
    if str(value).lower() in ('false', 'n', '0', 'no'):
        return False
    return None


def timestamp(value):
    if not value:
        return None
    # Source timestamps carry no zone. JST is an explicit test-dataset assumption.
    return dt.datetime.fromisoformat(str(value)).replace(tzinfo=dt.timezone(dt.timedelta(hours=9))).isoformat()


def age_at(dob, at):
    if not dob:
        return None
    birth, day = dt.date.fromisoformat(str(dob)[:10]), dt.date.fromisoformat(str(at)[:10])
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def read_sources():
    sources, manifest = {}, []
    for name in FILES:
        file = ROOT / 'sources' / (name + '.xlsx')
        book = openpyxl.load_workbook(file, read_only=True, data_only=True)
        sheet = book.active
        rows = sheet.iter_rows(values_only=True)
        columns = list(next(rows))
        sources[name] = [dict(zip(columns, map(clean, row))) for row in rows]
        manifest.append(dict(file=file.name, sheet=sheet.title, rows=len(sources[name]), columns=columns,
                             sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
        book.close()
    return sources, manifest


def source_lead(name, row, index):
    quote, consult = name == 'TYecQuoteMst', name == 'TConsultReq'
    at = timestamp(row.get('COMMIT_TIME')) or AS_OF
    dob = row.get('POWN_DOB' if quote else 'DOB')
    age = age_at(dob, at)
    event = flag(row.get('ANS4'))
    scenario = ('S5' if row['ANS3'] in ('A', 'B') else 'S2' if event else 'S1' if age < 35 else 'S3') if quote else 'S7'
    name_fields = ('POWN_KLNM', 'POWN_KFNM') if quote else ('LAST_NAME_KANJI', 'FIRST_NAME_KANJI') if consult else ('USER_LAST_NAME_KANJI', 'USER_FIRST_NAME_KANJI')
    email = row.get('MAIL_ID' if quote else 'EMAIL_ADDRESS' if consult else 'EMAIL')
    ref = dict(workbook=name + '.xlsx', sheet='sheet1', row=index + 2, sourceId=str(row['id']))
    identity_key = row.get('QUOTE_NO' if quote else 'REQUEST_ID') or str(row['id'])
    consent = row.get('OPT_IN') == 1 if quote else False
    issues = []
    if not email:
        issues.append('missing_email')
    if not quote:
        issues += ['missing_marketing_permission', 'missing_intake_timestamp']
    if consult:
        issues.append('unmapped_consultation_code')
    if quote and event is None and row['ANS3'] == 'C':
        issues.append('missing_life_event_answer')
    suppressed = bool(row.get('ACCEPT_MAIL_ERROR'))
    if suppressed:
        issues.append('mail_error_flag')
    ident = ('Q' if quote else 'C' if consult else 'S') + '-' + str(row['id']).zfill(6)
    return dict(id=ident, name=' '.join(str(row.get(k) or '') for k in name_fields).strip(), latin=identity_key,
                email=email or '', phone=row.get('PHONE_NUMBER') or '', dob=str(dob)[:10] if dob else None,
                location=row.get('PREFECTURE') or 'Not supplied', language='English',
                product=row.get('PRODUCT_CODE') or 'Not supplied', source='Quote form' if quote else 'Consultation form' if consult else 'Seminar',
                referral='Not supplied', owner='Japan Digital Sales', relationship='Existing customer' if row.get('CONTRACT_STATUS') == 'ACTIVE' else 'New prospect',
                identity=True, consultationConsent=False, consent=consent, purposes=['marketing'] if consent else [],
                consentAt=at if quote else None, consentSource=(f'TYecQuoteMst row {index + 2}: OPT_IN={row["OPT_IN"]}' if quote else 'Not supplied'),
                suppressed=suppressed, scenario=scenario, personaConfidence=None, personaReviewed=False,
                score=None, scoreSource='Not supplied in source workbooks', scoreDate=None,
                stage='Consent hold' if not consent or not email or suppressed else 'Awaiting score',
                needs=row.get('MEMO') or 'Quote enquiry; product ' + str(row.get('PRODUCT_CODE')) + ', plan ' + str(row.get('PLAN_CODE')) + '.',
                enquiryType='quote' if quote else 'consultation_unmapped' if consult else 'seminar',
                survey=dict(ans3=row.get('ANS3'), ans4='Yes' if event else 'No' if event is False else None,
                            ans5=flag(row.get('ANS5')), age=age),
                sent=0, messages=[], events=[], history=[dict(at=at, agent='A0', text=f'Imported {name} row {index + 2}; source identifier {identity_key}.')],
                advisor=None, firstContact=None, deadline=None, reason='', reviewNote='',
                provenance=dict(kind='source-derived', source=ref, generatedFields=['owner', 'language'] + ([] if quote else ['history.at'])),
                sourceData=row, qualityIssues=issues, sourceKey=identity_key)


def generated_variants(base):
    """Distinct, traceable scenario identities; never overwrite source permissions or outcomes."""
    definitions = [
        ('S2', 'Content review', .86, 'Tokyo', 'Newsletter'),
        ('S5', 'Handoff review', .92, 'Tokyo', 'Quote form'),
        ('S1', 'Consent hold', .64, 'Osaka', 'Consultation form'),
        ('S4', 'Dormant', .41, 'Tokyo', 'Newsletter'),
        ('S6', 'Advisor assigned', .88, 'Osaka', 'Consultation form'),
        ('S3', 'Persona review', .73, 'Tokyo', 'Newsletter'),
        ('S7', 'Awaiting score', None, 'Osaka', 'Seminar'),
        ('S2', 'Identity review', .86, 'Tokyo', 'Advisor referral'),
        ('S3', 'Customer', .81, 'Tokyo', 'Newsletter'),
        ('S1', 'Scheduled', .43, 'Tokyo', 'Quote form'),
        ('S2', 'Held', .58, 'Osaka', 'Newsletter'),
        ('S3', 'Delivery failed', .62, 'Tokyo', 'Quote form'),
        ('S5', 'Contacted', .75, 'Tokyo', 'Quote form'),
        ('S4', 'Revival review', .45, 'Tokyo', 'Newsletter'),
        ('S7', 'Persona review', .90, 'Osaka', 'Seminar'),
        ('S5', 'Application', .91, 'Tokyo', 'Quote form'),
        ('S5', 'Application', .89, 'Osaka', 'Consultation form'),
        ('S3', 'Declined', .87, 'Tokyo', 'Quote form'),
        ('S2', 'Withdrawn', .84, 'Osaka', 'Newsletter'),
        ('S4', 'Not ready', .83, 'Tokyo', 'Quote form'),
        ('S3', 'Customer', .93, 'Osaka', 'Consultation form'),
        ('S2', 'Contacted', .55, 'Tokyo', 'Newsletter'),
        ('S1', 'Consent hold', .65, 'Osaka', 'Quote form'),
        ('S6', 'Allocation hold', .95, 'Nagoya', 'Consultation form'),
        ('S4', 'Closed', .29, 'Tokyo', 'Newsletter'),
        ('S7', 'Handoff review', None, 'Tokyo', 'Consultation form'),
    ]
    variants, applications, journeys, cases = [], [], [], []
    for i, (scenario, stage, score, location, source) in enumerate(definitions):
        source_prefix = 'C-' if scenario == 'S6' or i == 25 else 'S-' if scenario == 'S7' else 'Q-'
        candidates = [lead for lead in base if lead['id'].startswith(source_prefix)]
        parent = candidates[(i * 7) % len(candidates)]
        lead = copy.deepcopy(parent)
        lead.pop('identityGroups', None)
        ident = 'JP-' + str(1001 + i)
        lead.update(id=ident, name=DEMO_NAMES[i], latin=ident, email=f'journey-{1001+i}@example.test', phone=f'090-0000-{1001+i}',
                    scenario=scenario, stage=stage, score=score, scoreSource='Generated test fixture; not an approved source score',
                    scoreDate=AS_OF, location=location, language='English', product='Life' if i % 2 else 'Savings',
                    source=source, referral='AG-JP-014' if i == 7 else 'AG-JP-002',
                    identity=i != 7, consent=i not in (2, 22, 25), consultationConsent=i == 25,
                    suppressed=i == 22, purposes=['marketing', 'servicing'] if stage == 'Customer' else ['marketing'] if i not in (2, 22, 25) else [],
                    consentAt='2026-11-24T09:00:00+09:00', consentSource='Generated scenario evidence TEST-CONSENT-' + ident,
                    relationship='Existing customer' if stage == 'Customer' else 'Unresolved' if i == 7 else 'New prospect',
                    advisor=None, deadline=None, firstContact=None, personaConfidence=.48 if i == 5 else .92,
                    personaReviewed=stage not in ('Persona review', 'Awaiting score'),
                    survey=dict(ans3='A' if scenario == 'S5' else 'C', ans4='Yes' if scenario == 'S2' else 'No', age=29 if scenario == 'S1' else 45),
                    events=[], messages=[], sent=0, sourceKey=ident,
                    dob='1997-06-15' if scenario == 'S1' else '1981-06-15',
                    enquiryType='face_to_face' if scenario == 'S6' else 'web_to_call' if i == 25 else 'seminar' if scenario == 'S7' else 'quote',
                    reason='Requested follow-up after considering needs and affordability.' if stage in ('Dormant', 'Not ready') else 'Recorded test outcome.' if stage in ('Declined', 'Withdrawn', 'Closed') else '',
                    qualityIssues=[], provenance=dict(kind='generated-scenario', derivedFrom=parent['id'], source=parent['provenance']['source'],
                        generatedFields=['email', 'phone', 'scenario', 'stage', 'score', 'location', 'product', 'consent', 'purposes', 'consentAt', 'consentSource', 'advisor', 'messages', 'events', 'survey', 'history', 'relationship'],
                        note='Independent synthetic identity derived from source name/needs; permissions, scores and lifecycle evidence are generated test fixtures.'))
        lead['history'] = [dict(at='2026-11-24T09:00:00+09:00', agent='A0', text='Enquiry captured; source and introducing agent retained.')]
        if i == 7:
            lead.update(name=variants[0]['name'], email=variants[0]['email'])
        if i == 25:
            lead.update(email='', product='Life')
        if stage in ('Content review', 'Scheduled', 'Held', 'Delivery failed', 'Contacted'):
            status = {'Content review': 'Draft', 'Scheduled': 'Scheduled', 'Held': 'Held', 'Delivery failed': 'Failed'}.get(stage, 'Sent')
            lead['messages'] = [dict(id='MSG-' + ident, subject='Coverage options based on your needs',
                text=f'Hello {lead["name"]}, we can help you review coverage options based on your needs.',
                disclosure=DISCLOSURE, status=status, approved=status != 'Draft', sentAt='2026-11-25T10:00:00+09:00' if status == 'Sent' else None,
                scheduledFor='Next permitted 08:00 JST' if status == 'Held' else 'Today 10:00 JST')]
            lead['sent'] = 1 if status == 'Sent' else 0
            lead['history'].insert(0, dict(at='2026-11-25T10:00:00+09:00', agent='G1' if status != 'Draft' else 'A4 / A5', text='Draft reviewed and approved.' if status != 'Draft' else 'Draft prepared for content review.'))
        if stage in ('Advisor assigned', 'Application', 'Customer', 'Declined', 'Withdrawn', 'Not ready'):
            lead.update(advisor='advisor-tokyo' if location == 'Tokyo' else 'advisor-osaka', deadline='2026-11-26T10:00:00+09:00')
            if stage != 'Advisor assigned':
                lead['firstContact'] = '2026-11-25T11:00:00+09:00'
            lead['history'].insert(0, dict(at='2026-11-25T10:00:00+09:00', agent='G4 / LM1', text='Advisor accepted the handoff after eligibility and permission checks.'))
        if stage in ('Application', 'Customer', 'Declined', 'Withdrawn', 'Not ready'):
            outcome = 'Sale' if stage == 'Customer' else 'Pending' if stage == 'Application' else stage
            app = dict(id='APP-' + str(1001+len(applications)), lead=ident, outcome=outcome,
                       identity='Complete' if outcome != 'Pending' else 'Pending', underwriting='Approved' if outcome == 'Sale' else 'Declined' if outcome == 'Declined' else 'Pending',
                       at='2026-11-26T10:00:00+09:00', updatedAt='2026-11-27T10:00:00+09:00',
                       note='Generated application and outcome evidence for development/testing.', reference='TEST-POL-' + ident if outcome == 'Sale' else 'TEST-OUT-' + ident if outcome != 'Pending' else '',
                       provenance='generated-scenario')
            applications.append(app)
            lead['history'].insert(0, dict(at=app['updatedAt'], agent='LM2', text='Application '+app['id']+': '+outcome+'. Reference: '+app['reference']))
        if stage == 'Customer':
            journeys.append(dict(id='CJ-'+str(len(journeys)+1), lead=ident, kind='Onboarding' if i == 8 else 'Renewal', purpose='servicing',
                note='Confirm policy details and agree the next service contact.', outcome='In progress', at='2026-11-28T10:00:00+09:00', owner=lead['owner'], provenance='generated-scenario'))
        lead['provenance']['generatedFields'] = sorted(k for k in set(parent) | set(lead) if k != 'provenance' and parent.get(k) != lead.get(k))
        variants.append(lead)
        cases.append(dict(id='CASE-'+ident, lead=ident, scenario=scenario, initialStage=stage,
                          expected='No contact until evidenced permission and identity are resolved.' if stage in ('Consent hold','Identity review') else
                          'Human G1 approval required before dispatch.' if stage == 'Content review' else
                          'Hold during configured quiet hours; release requires current permission.' if stage == 'Held' else
                          'Continue permitted follow-up below the handoff threshold and retain the supplied score.' if stage == 'Contacted' else
                          'Record completed identity, approved underwriting and a unique policy reference before Sale.' if stage == 'Application' else
                          'Use the workflow action for this stage; retain source attribution and decision history.',
                          derivedFrom=parent['id'], kind='generated-scenario'))
    return variants, applications, journeys, cases


def build():
    sources, manifest = read_sources()
    leads = [source_lead(name, row, i) for name in FILES[:3] for i, row in enumerate(sources[name])]
    groups, quality = [], []
    for kind, key in [('email', lambda l: l['email'].casefold()), ('quote_number', lambda l: l['sourceKey'] if l['id'].startswith('Q-') else ''),
                      ('request_id', lambda l: l['sourceKey'] if l['id'].startswith('C-') else '')]:
        buckets = collections.defaultdict(list)
        for lead in leads:
            if key(lead):
                buckets[key(lead)].append(lead)
        for value, members in sorted(buckets.items()):
            if len(members) < 2:
                continue
            gid = f'IDENTITY-{len(groups)+1:04d}'
            groups.append(dict(id=gid, keyType=kind, value=value, leads=[l['id'] for l in members],
                               status='Human review required', conflictingNames=len({l['name'] for l in members}) > 1))
            for lead in members:
                lead.update(identity=False, stage='Identity review', relationship='Unresolved')
                lead['qualityIssues'].append('duplicate_' + kind)
                lead.setdefault('identityGroups', []).append(gid)
    quotes = collections.defaultdict(list)
    for lead in leads:
        if lead['id'].startswith('Q-'):
            quotes[lead['sourceKey']].append(lead)
    analytics = []
    for i, row in enumerate(sources['AdobeAnalytics']):
        matches = quotes[row['lead_id']]
        status = 'matched' if len(matches) == 1 else 'ambiguous' if matches else 'unmatched'
        at = timestamp(row['event_timestamp'])
        invalid_time = status == 'matched' and at < timestamp(matches[0]['sourceData']['COMMIT_TIME'])
        event = dict(id='AA-'+str(row['id']), lead=matches[0]['id'] if status == 'matched' else None,
                     sourceLeadId=row['lead_id'], type=row['event_type'], at=at, campaign=row['campaign_id'],
                     clickUrl=row['click_url'], ctaBranch=row['cta_branch'], lastEventDate=row['LAST_EVENT_DATE'],
                     bounced=bool(row['bounce_flag']), linkage=status, beforeIntake=invalid_time,
                     source=dict(workbook='AdobeAnalytics.xlsx', sheet='sheet1', row=i+2, sourceId=str(row['id'])))
        analytics.append(event)
        if status == 'matched':
            lead = matches[0]
            lead['events'].append(dict(id=event['id'], type=event['type'], at=at, campaign=event['campaign'], clickUrl=event['clickUrl'], beforeIntake=invalid_time))
            if invalid_time:
                lead['qualityIssues'].append('analytics_before_intake')
            if event['bounced']:
                lead['suppressed'] = True
                lead['qualityIssues'].append('analytics_bounce')
                if lead['identity']:
                    lead['stage'] = 'Consent hold'
    for lead in leads:
        lead['events'].sort(key=lambda e: e['at'], reverse=True)
        lead['qualityIssues'] = sorted(set(lead['qualityIssues']))
        for issue in lead['qualityIssues']:
            quality.append(dict(entity='lead', id=lead['id'], issue=issue, source=lead['provenance']['source']))
        lead['name'] = f'Sample lead {lead["id"]}'
        location = lead['location'].lstrip('\ufeff')
        lead['location'] = PREFECTURES.get(location, location)
        lead['needs'] = english_memo(lead['needs'])
    for event in analytics:
        if event['linkage'] != 'matched':
            quality.append(dict(entity='analytics', id=event['id'], issue=event['linkage']+'_lead_reference', source=event['source']))
    variants, apps, journeys, cases = generated_variants(leads)
    for issue in sorted({q['issue'] for q in quality}):
        record = next(q for q in quality if q['issue'] == issue)
        cases.append(dict(id='CASE-SOURCE-'+issue.upper(), entity=record['entity'], record=record['id'],
                          initialStage='Source quality check', kind='source-derived',
                          expected='Retain the original row and quality issue; do not infer identity, permission, scores, code meanings or event links.',
                          source=record['source']))
    early = next((e for e in analytics if e['beforeIntake']), None)
    if early:
        cases.append(dict(id='CASE-EVENT-BEFORE-INTAKE', entity='analytics', record=early['id'], kind='source-derived',
                          expected='Retain the source event and timestamp with beforeIntake=true; do not use it to infer current consent or score.'))
    advisors = [dict(id='advisor-tokyo', name='Aiko Tanaka', location='Tokyo', language='English', skills=['Life','Savings'], capacity=30),
                dict(id='advisor-osaka', name='Kenji Sato', location='Osaka', language='English', skills=['Life','Savings'], capacity=30)]
    # Generated operational campaigns remain distinct from imported analytics campaign IDs.
    campaigns = [dict(id='CMP-'+str(i+1), name=name, objective='Consultation requests', product=product, audience=audience,
                     response='Request a consultation', status=status, disclosure=DISCLOSURE, provenance='generated-scenario')
                 for i,(name,product,audience,status) in enumerate([
                     ('Family milestones - Japan','Savings','Newsletter','Draft'),
                     ('Quote follow-up','Life','Quote form','Approved'),
                     ('Consultation needs discovery','Life','Consultation form','Draft'),
                     ('Dormant customer review','Savings','All permitted sources','Draft')])]
    rules = dict(quietStart='21:00', quietEnd='08:00', limit=3, threshold=.8, delivery='success', now='10:00', sla=24, region='Japan', timezone='Asia/Tokyo')
    all_leads = variants + leads
    metadata = dict(version=VERSION, asOf=AS_OF, sources=manifest,
                    counts=dict(sourceLeads=len(leads), generatedLeads=len(variants), leads=len(all_leads), analytics=len(analytics),
                                analyticsLinkage=dict(collections.Counter(e['linkage'] for e in analytics)),
                                analyticsTypes=dict(collections.Counter(e['type'] for e in analytics)),
                                eventsBeforeIntake=sum(e['beforeIntake'] for e in analytics),
                                identityGroups=len(groups), applications=len(apps), journeys=len(journeys)),
                    assumptions=['Source timestamps without a zone are interpreted as JST; original values remain in sourceData/workbooks.',
                     'English testing uses display aliases and translated enquiry notes. Repeated memo sentences are shown once; original names and text remain in sourceData.',
                     'No source score exists. Source-derived scores remain null. Generated scenario scores are explicitly synthetic.',
                     'OPT_IN=1 is treated as source email marketing permission for the test dataset; no permission is copied across records.',
                     'FACE_TO_FACE and product/plan codes have no supplied dictionary. Codes are preserved without invented mappings.',
                     'Consultation and seminar rows have no intake timestamp or marketing opt-in. Import history uses the fixed dataset date; contact remains held.',
                     'Name/email collisions and duplicate business keys are review candidates, never automatic merges.',
                     'Analytics link only on an unambiguous exact QUOTE_NO. Unmatched and ambiguous events are retained without inferred links.',
                     'Generated scenarios are separate identities with .example.test addresses and source lineage; permission, scores, decisions and outcomes are fabricated test evidence.'])
    dataset = dict(metadata=metadata, leads=all_leads, analytics=analytics, identityGroups=groups, qualityIssues=quality,
                   advisors=advisors, campaigns=campaigns, applications=apps, journeys=journeys, testCases=cases, rules=rules)
    validate(dataset)
    return dataset


def validate(data):
    leads = {l['id']:l for l in data['leads']}
    assert len(leads) == len(data['leads'])
    assert data['metadata']['counts']['sourceLeads'] == 4410
    assert len(data['analytics']) == 30100
    advisors = {a['id'] for a in data['advisors']}
    for lead in leads.values():
        assert lead['score'] is None or 0 <= lead['score'] <= 1
        assert lead['advisor'] is None or lead['advisor'] in advisors
        assert lead['scenario'] in ['S'+str(i) for i in range(1,8)]
        if lead['provenance']['kind'] == 'source-derived':
            assert lead['score'] is None
            if not lead['id'].startswith('Q-'):
                assert not lead['consent'] and not lead['consultationConsent']
        else:
            assert lead['provenance']['derivedFrom'] in leads
            assert not lead.get('identityGroups'), 'Independent generated identities must not inherit source match groups'
            assert age_at(lead['dob'], AS_OF) == lead['survey']['age']
    for event in data['analytics']:
        assert (event['lead'] in leads) if event['linkage'] == 'matched' else event['lead'] is None
    for app in data['applications']:
        assert app['lead'] in leads and leads[app['lead']]['advisor'] in advisors
        if app['outcome'] == 'Sale':
            assert app['identity'] == 'Complete' and app['underwriting'] == 'Approved' and app['reference']
    for journey in data['journeys']:
        assert journey['lead'] in leads and journey['purpose'] in leads[journey['lead']]['purposes']
    assert len({a['id'] for a in data['applications']}) == len(data['applications'])


def json_text(value, pretty=False):
    return json.dumps(value, ensure_ascii=False, indent=2 if pretty else None, separators=None if pretty else (',', ':')) + '\n'


def outputs(data):
    runtime = {key:copy.deepcopy(data[key]) for key in ['leads','advisors','campaigns','applications','journeys','rules']}
    runtime.update(datasetVersion=VERSION, schema=3, signedIn=False, account=None,
                   events=sorted([dict(row, lead=lead['id']) for lead in data['leads'][:26] for row in lead['history']], key=lambda row:row['at'], reverse=True),
                   ui=dict(q='',filter='All',lead='JP-1001',tab='overview',theme='light',language='en',pages={}), visited=[])
    runtime['metadata'] = data['metadata']
    output = {ROOT/'dataset.json':json_text(data), ROOT/'manifest.json':json_text(data['metadata'], True),
              ROOT.parent/'assets/js/data/japan-dataset.js':'/* Generated by data/generate.py. Do not hand edit. */\nwindow.AIAE_JAPAN_DATASET = '+json_text(runtime).rstrip()+';\n'}
    descriptions = {
        'leads':'One row per source intake record, plus separate generated workflow scenarios. Nested sourceData preserves all workbook columns.',
        'analytics':'All Adobe rows. lead is null for unmatched or ambiguous QUOTE_NO references; chronology issues remain flagged.',
        'identityGroups':'Candidate matches, including conflicting names. No automated merging or permission inheritance.',
        'qualityIssues':'Source anomaly register. Source row numbers include the workbook header.',
        'advisors':'Generated operational users with skill, region, language and capacity for scenario allocation.',
        'campaigns':'Generated operational briefs. These IDs are independent of analytics campaign codes.',
        'applications':'Generated application records. Sale requires completed identity, approved underwriting and a test policy reference.',
        'journeys':'Generated post-sale servicing journeys with purpose and ownership.',
        'testCases':'Reusable workflow scenarios and representative source-quality cases with expected behavior.'}
    relationships = {
        'leads':{'advisor':'advisors.id (nullable)','provenance.derivedFrom':'leads.id (generated scenarios only)'},
        'analytics':{'lead':'leads.id (nullable; see linkage)'}, 'identityGroups':{'leads[]':'leads.id'},
        'applications':{'lead':'leads.id'}, 'journeys':{'lead':'leads.id'},
        'testCases':{'lead':'leads.id (workflow scenarios)','record':'leads.id or analytics.id (source cases)'}}
    dictionary = dict(version=VERSION, encoding='UTF-8', dateConvention='ISO 8601; timestamps interpreted as Asia/Tokyo',
                      csvConvention='UTF-8 BOM; nested values are JSON strings; empty cells represent null or empty string, so use dataset.json when that distinction matters. Leading formula characters in string cells are escaped with an apostrophe.', tables={})
    for table in ['leads','analytics','identityGroups','qualityIssues','advisors','campaigns','applications','journeys','testCases']:
        rows = data[table]
        columns = list(dict.fromkeys(k for row in rows for k in row))
        dictionary['tables'][table] = dict(description=descriptions[table], rows=len(rows), relationships=relationships.get(table,{}),
            fields={column:dict(types=sorted({type(row.get(column)).__name__ for row in rows}),
                                presentInAllRows=all(column in row for row in rows)) for column in columns})
        stream = io.StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k:json.dumps(v,ensure_ascii=False,separators=(',',':')) if isinstance(v,(dict,list)) else
                             ("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in row.items()})
        output[ROOT/'csv'/(table+'.csv')] = '\ufeff'+stream.getvalue()
    output[ROOT/'data-dictionary.json'] = json_text(dictionary, True)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate relationships and require generated artifacts to match the sources exactly.')
    args = parser.parse_args()
    dataset = build()
    for file, text in outputs(dataset).items():
        if args.check:
            assert file.read_text(encoding='utf-8') == text, 'Regenerate stale output: '+str(file)
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding='utf-8', newline='')
    print(json.dumps(dataset['metadata']['counts'], indent=2))
