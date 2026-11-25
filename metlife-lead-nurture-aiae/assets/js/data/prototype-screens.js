/* AIAE Lead Nurturing — data/prototype-screens.js. Owner: package B4.
 * Content for the generated HTML prototype (prototype.html + widgets/prototype-player.js): screens, copy (EN/JA for Japan,
 * EN/HI for India), sample leads (fictional names, sample data) and the seeded versions v1/v2 (HERO_SPEC §4).
 * Stored under content stage 'design' → prototype. Registration only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  var SCREENS = [
    { key: 'signup', group: 'Customer', label: 'Newsletter & quote sign-up', icon: 'smartphone' },
    { key: 'preferences', group: 'Customer', label: 'Email preferences & consent', icon: 'shield-check' },
    { key: 'thanks', group: 'Customer', label: 'Thank you', icon: 'check-circle' },
    { key: 'advisor-signin', group: 'Advisor', label: 'Sign in with MetLife SSO', icon: 'login' },
    { key: 'lead-queue', group: 'Advisor', label: 'Lead queue', icon: 'list' },
    { key: 'lead-profile', group: 'Advisor', label: 'Lead profile', icon: 'user' },
    { key: 'nurture-timeline', group: 'Advisor', label: 'Lead Management System timeline', icon: 'clock' },
    { key: 'handoff', group: 'Advisor', label: 'Advisor handoff', icon: 'hand-off' },
    { key: 'campaign-dashboard', group: 'Manager', label: 'Campaign dashboard', icon: 'chart-bar' }
  ];

  var JP = {
    langs: [{ key: 'ja', label: '日本語' }, { key: 'en', label: 'English' }],
    defaultLang: 'ja',
    appName: { ja: 'メットライフ生命 ニュースレター', en: 'MetLife Newsletter' },
    url: 'preview.aiae.local/jp-newsletter',
    planText: 'I\'ll change 2 screens:',
    copy: {
      ja: {
        signupTitle: 'ニュースレター登録・お見積もり', signupLead: '保険とお金の情報を毎月お届けします。1分で登録できます。',
        name: 'お名前', email: 'メールアドレス', q3: 'ご検討状況', q3opts: ['情報収集中', '具体的に検討中', '見直しを検討中'],
        q4: '最近のライフイベント', q4opts: ['結婚', '出産', '住宅購入', '特になし'], q5: '資産形成への関心', q5opts: ['とてもある', '少しある', 'まだない'],
        consentV1: 'メールマガジンの配信に同意します。',
        consentV2: 'メットライフ生命からのニュースレターと、ご回答に合わせたご案内をメールで受け取ることに同意します。配信はいつでも停止できます。',
        consentShort: 'ニュースレターをメールで受け取る（いつでも停止できます）',
        submit: '登録する', prefsTitle: 'メール配信の設定', prefsLead: '受け取るメールを選べます。',
        prefNews: '月刊ニュースレター', prefGuide: 'ご回答に合わせたご案内（最大3通）', prefLine: 'LINEでの受け取り', future: '今後対応予定',
        quiet: '21:00〜08:00（日本時間）はメールを送りません。', save: '設定を保存', thanksTitle: 'ご登録ありがとうございます',
        thanksBody: '確認メールをお送りしました。初回のニュースレターは明日お届けします。', thanksExtra: 'ご登録いただき、誠にありがとうございます。担当者一同、心より感謝申し上げます。',
        back: 'トップへ戻る', required: '必須'
      },
      en: {
        signupTitle: 'Newsletter & quote sign-up', signupLead: 'Monthly insurance and money tips. Takes one minute.',
        name: 'Name', email: 'Email address', q3: 'Where are you in your decision?', q3opts: ['Just looking', 'Actively considering', 'Reviewing my cover'],
        q4: 'Recent life event', q4opts: ['Marriage', 'New baby', 'New home', 'None'], q5: 'Interest in building savings', q5opts: ['Very interested', 'Somewhat', 'Not yet'],
        consentV1: 'I agree to receive the email newsletter.',
        consentV2: 'I agree to receive the MetLife newsletter and guidance matched to my answers by email. I can stop these emails at any time.',
        consentShort: 'Send me the newsletter by email (stop any time)',
        submit: 'Sign up', prefsTitle: 'Email preferences', prefsLead: 'Choose which emails you receive.',
        prefNews: 'Monthly newsletter', prefGuide: 'Guidance matched to your answers (up to 3 emails)', prefLine: 'Receive by LINE', future: 'Coming later',
        quiet: 'We never send emails between 21:00 and 08:00 JST.', save: 'Save preferences', thanksTitle: 'Thank you for signing up',
        thanksBody: 'We have sent a confirmation email. Your first newsletter arrives tomorrow.', thanksExtra: 'Thank you for joining. The whole team is grateful for your trust.',
        back: 'Back to home', required: 'Required'
      }
    },
    leads: [
      { id: 'L-1042', name: '佐藤 結衣', latin: 'Sato Yui', score: 86, journey: 'Email newsletter subscriber', date: '2026/10/04', email: 'yui.sato@example.jp', phone: '090-0000-1234', ans: 'Actively considering · New baby · Very interested', events: ['Clicked "Education savings" email (+20)', 'Clicked "Term life basics" email (+20)', 'Visited the consultation page (+30)', 'Opened 3 newsletters (+16)'], consult: true },
      { id: 'L-1037', name: '田中 健', latin: 'Tanaka Ken', score: 72, journey: 'Brochure requester', date: '2026/10/05', email: 'ken.tanaka@example.jp', phone: '080-0000-5678', ans: 'Reviewing my cover · New home · Somewhat', events: ['Clicked "Mortgage and cover" email (+20)', 'Opened 4 emails (+22)', 'Visited the consultation page (+30)'], consult: false },
      { id: 'L-1029', name: '鈴木 美咲', latin: 'Suzuki Misaki', score: 64, journey: 'Seminar applicant', date: '2026/10/05', email: 'misaki.suzuki@example.jp', phone: '070-0000-9012', ans: 'Just looking · Marriage · Very interested', events: ['Registered for a seminar (+40)', 'Opened 4 emails (+24)'], consult: false },
      { id: 'L-1018', name: '高橋 陽菜', latin: 'Takahashi Hina', score: 41, journey: 'OLB applicant', date: '2026/10/03', email: 'hina.takahashi@example.jp', phone: '090-0000-3456', ans: 'Just looking · None · Somewhat', events: ['Opened 5 emails (+25)', 'Clicked newsletter link (+16)'], consult: false }
    ],
    funnel: [['Captured', 1240], ['Opted in', 930], ['In the lead management system', 860], ['Priority 80+', 112], ['Handed to advisors', 96]],
    versions: [
      { v: 1, title: 'First draft from the approved design', summary: 'First draft from the approved design', features: [], changes: [] },
      { v: 2, title: 'Advisor queue sorted by priority score · Clearer consent wording on the sign-up form (Japanese and English)',
        summary: 'Queue sorted by priority score · Clearer consent wording',
        request: 'Advisors should see the queue sorted by priority score, and the consent wording on the sign-up form should be clearer in Japanese and English.',
        features: ['queueByScore', 'clearConsent'],
        changes: [
          { screen: 'lead-queue', screenLabel: 'Lead queue', note: 'Sorted by priority score (rule-based), with a score chip on every row.', before: 'Sorted by sign-up date, no score shown', after: 'Highest priority score first, score chip per lead' },
          { screen: 'signup', screenLabel: 'Newsletter & quote sign-up', note: 'Consent wording says exactly which emails are sent and that they can be stopped at any time.', before: '"I agree to receive the email newsletter."', after: 'Names the newsletter and the guidance emails, and says they can stop any time' }
        ] }
    ]
  };

  var IN = {
    langs: [{ key: 'en', label: 'English' }, { key: 'hi', label: 'हिन्दी' }],
    defaultLang: 'en',
    appName: { en: 'MetLife India', hi: 'मेटलाइफ़ इंडिया' },
    url: 'preview.aiae.local/in-pilot',
    planText: 'I\'ll change 2 screens:',
    copy: {
      en: {
        signupTitle: 'Get a call back about your cover', signupLead: 'Tell us a little about you. We reply in your preferred language.',
        name: 'Full name', email: 'Email address', q3: 'What are you looking for?', q3opts: ['Term cover', 'Savings plan', 'Not sure yet'],
        q4: 'Recent life event', q4opts: ['Marriage', 'New baby', 'New job', 'None'], q5: 'Preferred language', q5opts: ['English', 'Hindi'],
        consentV1: 'I agree to be contacted.',
        consentV2: 'Contact me by: Email · SMS · WhatsApp (template messages). I can opt out of each channel at any time.',
        consentShort: 'Contact me on my chosen channels (opt out any time)',
        submit: 'Request a call back', prefsTitle: 'Contact preferences', prefsLead: 'Choose how we contact you.',
        prefNews: 'Email', prefGuide: 'SMS', prefLine: 'WhatsApp template messages', future: '',
        quiet: 'We only contact you between 09:00 and 21:00 IST.', save: 'Save preferences', thanksTitle: 'Thank you',
        thanksBody: 'We have received your request. Expect a message within one working day.', thanksExtra: 'Thank you for trusting MetLife.',
        back: 'Back to home', required: 'Required', waTitle: 'WhatsApp template preview',
        waBody: 'Hello {name}, thank you for your interest in MetLife. Reply STOP to opt out.'
      },
      hi: {
        signupTitle: 'अपने कवर के बारे में कॉल बैक पाएं', signupLead: 'अपने बारे में थोड़ा बताएं। हम आपकी पसंदीदा भाषा में जवाब देंगे।',
        name: 'पूरा नाम', email: 'ईमेल पता', q3: 'आप क्या ढूंढ रहे हैं?', q3opts: ['टर्म कवर', 'बचत योजना', 'अभी तय नहीं'],
        q4: 'हाल की जीवन घटना', q4opts: ['विवाह', 'नया शिशु', 'नई नौकरी', 'कोई नहीं'], q5: 'पसंदीदा भाषा', q5opts: ['अंग्रेज़ी', 'हिन्दी'],
        consentV1: 'मैं संपर्क किए जाने के लिए सहमत हूं।',
        consentV2: 'मुझसे संपर्क करें: ईमेल · SMS · WhatsApp (टेम्पलेट संदेश)। मैं किसी भी समय हर चैनल से बाहर निकल सकता/सकती हूं।',
        consentShort: 'मेरे चुने हुए चैनलों पर संपर्क करें',
        submit: 'कॉल बैक का अनुरोध करें', prefsTitle: 'संपर्क प्राथमिकताएं', prefsLead: 'चुनें कि हम आपसे कैसे संपर्क करें।',
        prefNews: 'ईमेल', prefGuide: 'SMS', prefLine: 'WhatsApp टेम्पलेट संदेश', future: '',
        quiet: 'हम केवल 09:00 से 21:00 IST के बीच संपर्क करते हैं।', save: 'सहेजें', thanksTitle: 'धन्यवाद',
        thanksBody: 'आपका अनुरोध मिल गया है। एक कार्य दिवस के भीतर संदेश की अपेक्षा करें।', thanksExtra: 'मेटलाइफ़ पर भरोसा करने के लिए धन्यवाद।',
        back: 'होम पर वापस', required: 'आवश्यक', waTitle: 'WhatsApp टेम्पलेट पूर्वावलोकन',
        waBody: 'नमस्ते {name}, मेटलाइफ़ में रुचि के लिए धन्यवाद। बाहर निकलने के लिए STOP लिखें।'
      }
    },
    leads: [
      { id: 'L-2210', name: 'Riya Kapoor', latin: 'Riya Kapoor', score: 84, journey: 'Life event', date: '2026/10/04', email: 'riya.k@example.in', phone: '+91 90000 01234', ans: 'Term cover · New baby · Hindi', events: ['Replied to WhatsApp template (+30)', 'Clicked email link (+20)', 'Completed the form (+34)'], consult: true },
      { id: 'L-2204', name: 'Aditya Nair', latin: 'Aditya Nair', score: 70, journey: 'Young professional', date: '2026/10/05', email: 'aditya.n@example.in', phone: '+91 90000 05678', ans: 'Savings plan · New job · English', events: ['Clicked SMS link (+20)', 'Opened 3 emails (+18)', 'Completed the form (+32)'], consult: false },
      { id: 'L-2197', name: 'Meera Joshi', latin: 'Meera Joshi', score: 58, journey: 'Senior', date: '2026/10/05', email: 'meera.j@example.in', phone: '+91 90000 09012', ans: 'Term cover · None · Hindi', events: ['Opened 4 emails (+24)', 'Clicked email link (+20)'], consult: false },
      { id: 'L-2181', name: 'Karan Malhotra', latin: 'Karan Malhotra', score: 36, journey: 'Dormant revival', date: '2026/10/02', email: 'karan.m@example.in', phone: '+91 90000 03456', ans: 'Not sure yet · None · English', events: ['Opened revival email (+16)'], consult: false }
    ],
    funnel: [['Captured', 640], ['Consent given', 512], ['In the lead management system', 470], ['Priority 80+', 58], ['Handed to sales', 49]],
    versions: [
      { v: 1, title: 'First draft from the approved design', summary: 'First draft from the approved design', features: [], changes: [] },
      { v: 2, title: 'Sales queue sorted by priority score · Clearer per-channel consent (English and Hindi)', summary: 'Queue sorted by priority score · Clearer consent',
        request: 'Sort the sales queue by priority score and make the per-channel consent clearer in English and Hindi.',
        features: ['queueByScore', 'clearConsent'],
        changes: [
          { screen: 'lead-queue', screenLabel: 'Lead queue', note: 'Sorted by priority score (rule-based), with a score chip on every row.', before: 'Sorted by date', after: 'Highest priority score first' },
          { screen: 'signup', screenLabel: 'Lead form', note: 'Consent lists each channel and says each can be stopped.', before: 'One generic consent box', after: 'Email, SMS and WhatsApp named, opt out per channel' }
        ] }
    ]
  };

  var CHIPS = {
    jp: ['Add a Japanese thank-you message', 'Show the priority score on queue cards', 'Make the consent step shorter'],
    in: ['Add a Hindi thank-you message', 'Show the priority score on queue cards', 'Make the consent step shorter']
  };
  JP.screens = SCREENS; IN.screens = SCREENS;
  JP.chips = CHIPS.jp; IN.chips = CHIPS.in;
  AIAE.defineContent('jp-newsletter', 'design', { prototype: JP });
  AIAE.defineContent('in-common', 'design', { prototype: IN });
})();

/* ---------------------------------------------------------------------------------------------------------------------
 * AIAE.protoApp — sample data for the full generated product (prototype.html): "MetLife India Lead Nurturing" (IN) and
 * the Japan newsletter nurturing app (JP, email only). Fictional people, sample numbers. `since` = version that adds it.
 * Read by pages/prototype.js, which copies it into in-memory state per system + version. Registration only, no DOM. */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  function step(type, title, extra) { return Object.assign({ type: type, title: title }, extra || {}); }
  function flow(trigger, msgs, handoff) {
    var s = [step('trigger', trigger), step('consent', 'Consent and DND check', { note: 'Skip channels without consent. Skip SMS and calls for numbers on the DND list.' })];
    msgs.forEach(function (m) {
      if (m.wait) s.push(step('wait', 'Wait ' + m.wait, { wait: m.wait }));
      s.push(step('message', m.title, { channel: m.channel, template: m.template }));
    });
    s.push(step('priority', 'Priority check', { note: 'Score at or above the threshold, or a call-back request, goes to sales.' }));
    s.push(step('handoff', handoff || 'Hand off to sales', { note: 'Creates a task in the Salesforce queue with the handoff summary.' }));
    return s.map(function (x, i) { x.id = 's' + (i + 1); return x; });
  }

  var IN = {
    product: 'MetLife India Lead Management System', short: 'Lead Management System', org: 'PNB MetLife', tz: 'IST',
    url: 'leads.metlife-india.example', channels: ['WhatsApp', 'SMS', 'Email'],
    langs: [{ key: 'en', label: 'English' }, { key: 'hi', label: 'Hindi' }],
    user: { name: 'Kavya Iyer', role: 'Marketing operations', initials: 'KI' },
    advisor: { name: 'Rahul Verma', role: 'Sales advisor · Mumbai' },
    totals: { leads: 2480, consented: 1870, nurture: 1720, handed: 188, converted: 61 },
    workflows: [
      { id: 'young', name: 'Young professional', audience: 'Age 22–32, first job or new job', trigger: 'Lead form: "New job" or age under 32', active: true, since: 1, leads: 640, handed: 41, conv: 7.8,
        steps: flow('Lead form submitted · young professional', [{ title: 'Welcome message', channel: 'WhatsApp', template: 'yp-welcome' }, { wait: '2 days', title: 'Approved external quote link', channel: 'Email', template: 'yp-calc' }, { wait: '3 days', title: 'Reminder', channel: 'SMS', template: 'gen-reminder' }]) },
      { id: 'life', name: 'Life event', audience: 'Marriage, new baby or new home', trigger: 'Survey answer: life event in the last 6 months', active: true, since: 1, leads: 410, handed: 52, conv: 12.4,
        steps: flow('Survey answer · life event', [{ title: 'Congratulations message', channel: 'WhatsApp', template: 'le-congrats' }, { wait: '1 day', title: 'Cover guide', channel: 'Email', template: 'le-guide' }, { wait: '4 days', title: 'Call-back offer', channel: 'WhatsApp', template: 'le-callback' }]) },
      { id: 'senior', name: 'Senior customer', audience: 'Age 55+, retirement and health', trigger: 'Lead form: age 55 or older', active: true, since: 2, leads: 230, handed: 14, conv: 6.1,
        steps: flow('Lead form submitted · age 55+', [{ title: 'Retirement guide', channel: 'Email', template: 'sr-guide' }, { wait: '3 days', title: 'Call-back offer', channel: 'SMS', template: 'gen-reminder' }], 'Hand off to senior desk') },
      { id: 'dormant', name: 'Dormant revival', audience: 'No reply for 90 days', trigger: 'No open or reply for 90 days', active: true, since: 2, leads: 520, handed: 9, conv: 1.7,
        steps: flow('No activity for 90 days', [{ title: 'Re-consent and offer', channel: 'Email', template: 'dr-revival' }, { wait: '7 days', title: 'Last reminder', channel: 'WhatsApp', template: 'dr-last' }]) },
      { id: 'buyer', name: 'Active buyer', audience: 'Started a quote but did not finish', trigger: 'Quote started, not finished in 24 hours', active: true, since: 1, leads: 310, handed: 38, conv: 18.2,
        steps: flow('Quote not finished in 24 hours', [{ title: 'Quote saved reminder', channel: 'WhatsApp', template: 'ab-quote' }, { wait: '1 day', title: 'Help offer', channel: 'Email', template: 'ab-help' }]) },
      { id: 'f2f', name: 'Face-to-face consultation', audience: 'Asked to meet an advisor', trigger: 'Branch visit requested', active: true, since: 1, leads: 120, handed: 21, conv: 22.5,
        steps: flow('Branch visit requested', [{ title: 'Request received', channel: 'WhatsApp', template: 'ff-confirm' }, { wait: '1 day', title: 'Visit reminder', channel: 'SMS', template: 'gen-reminder' }], 'Hand off to branch advisor') },
      { id: 'web', name: 'Web-to-call', audience: 'Pressed "Call me back" on the website', trigger: '"Call me back" button pressed', active: false, since: 1, leads: 250, handed: 13, conv: 24.0,
        steps: flow('"Call me back" pressed', [{ title: 'Call-back confirmation', channel: 'SMS', template: 'wc-confirm' }]) }
    ],
    templates: [
      { id: 'yp-welcome', name: 'Young professional welcome', channel: 'WhatsApp', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Hi {name}, learn more about term cover here: [approved link]. Reply STOP to opt out.' },
      { id: 'yp-calc', name: 'External quote link', channel: 'Email', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Subject: Explore your cover options\nHi {name}, use the approved external quote experience: [approved external link]' },
      { id: 'gen-reminder', name: 'General reminder', channel: 'SMS', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Hi {name}, would you like an approved call-back? Reply 1. STOP to opt out.' },
      { id: 'le-congrats', name: 'Life event congratulations', channel: 'WhatsApp', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Congratulations, {name}. Reply 1 to request an approved call-back.' },
      { id: 'le-guide', name: 'Life event cover guide', channel: 'Email', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Subject: A guide for your family\nHi {name}, here is an approved information link: [approved link]' },
      { id: 'le-callback', name: 'Call-back offer', channel: 'WhatsApp', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Hi {name}, would a call with an advisor help? Reply 1 to request one.' },
      { id: 'ab-quote', name: 'Quote saved reminder', channel: 'WhatsApp', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Hi {name}, your quote is saved: [approved external link]. Reply 1 for help.' },
      { id: 'ab-help', name: 'Quote help offer', channel: 'Email', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Subject: Need help with your quote?\nHi {name}, request support here: [approved external link]' },
      { id: 'ff-confirm', name: 'Branch visit received', channel: 'WhatsApp', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Hi {name}, we received your request to meet an advisor in {city}. Timing follows the approved process.' },
      { id: 'wc-confirm', name: 'Call-back request received', channel: 'SMS', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: thanks {name}. Your call-back request was received. Timing is confirmed after queue acceptance.' },
      { id: 'sr-guide', name: 'Retirement guide', channel: 'Email', lang: 'en', status: 'Sample · approval required', since: 2, body: 'Sample only: Subject: Planning for retirement\nNamaste {name}, here is an approved information link: [approved link]' },
      { id: 'dr-revival', name: 'Revival and re-consent', channel: 'Email', lang: 'en', status: 'Sample · approval required', since: 2, body: 'Sample only: Subject: Do you still want to hear from us?\nHi {name}, confirm your preference here: [approved link]' },
      { id: 'dr-last', name: 'Revival last reminder', channel: 'WhatsApp', lang: 'en', status: 'Pending approval', since: 2, body: 'Hi {name}, this is our last message unless you reply. Reply 1 to stay in touch.' },
      { id: 'yp-welcome-hi', name: 'Young professional welcome', channel: 'WhatsApp', lang: 'hi', status: 'Sample · approval required', since: 3, body: 'नमस्ते {name}, स्वीकृत जानकारी यहाँ देखें: [approved external link]। बाहर निकलने के लिए STOP लिखें।' },
      { id: 'le-congrats-hi', name: 'Life event congratulations', channel: 'WhatsApp', lang: 'hi', status: 'Sample · approval required', since: 3, body: 'नमूना: बधाई हो, {name}! कॉल बैक का अनुरोध करने के लिए 1 लिखें।' },
      { id: 'ab-quote-hi', name: 'Quote saved reminder', channel: 'WhatsApp', lang: 'hi', status: 'Sample · approval required', since: 3, body: 'नमूना: नमस्ते {name}, आपका कोटेशन सेव है: [approved external link]। मदद के लिए 1 लिखें।' },
      { id: 'ff-confirm-hi', name: 'Branch visit received', channel: 'WhatsApp', lang: 'hi', status: 'Sample · approval required', since: 3, body: 'नमूना: नमस्ते {name}, {city} में मिलने का अनुरोध मिला है। समय स्वीकृत प्रक्रिया के अनुसार तय होगा।' },
      { id: 'gen-reminder-hi', name: 'General reminder', channel: 'SMS', lang: 'hi', status: 'Pending approval', since: 3, body: 'पीएनबी मेटलाइफ़: नमस्ते {name}, कवर के बारे में सोच रहे हैं? कॉल बैक के लिए 1 लिखें। बाहर निकलने के लिए STOP।' }
    ],
    leads: [
      { id: 'L-3105', name: 'Riya Kapoor', city: 'Mumbai', age: 29, wf: 'web', stage: 'Ready for sales', channel: 'WhatsApp', lang: 'Hindi', score: 88, callback: true, consent: { WhatsApp: true, SMS: true, Email: true }, dnd: false,
        reasons: [['Pressed "Call me back"', 40], ['Replied 1 to WhatsApp template', 30], ['Completed the form', 18]], survey: [['Looking for', 'Term life'], ['Life event', 'New baby'], ['Preferred language', 'Hindi'], ['Best time to call', 'Today 11:30 IST']],
        timeline: [['WhatsApp', 'out', 'Welcome message sent in Hindi', '4 Oct · 10:05'], ['WhatsApp', 'in', 'Replied "1" (call back)', '4 Oct · 10:21'], ['SMS', 'out', 'Call-back confirmation sent', '4 Oct · 10:22'], ['Email', 'out', 'Cover guide opened, link clicked', '5 Oct · 09:30']] },
      { id: 'L-3098', name: 'Aditya Nair', city: 'Bengaluru', age: 27, wf: 'buyer', stage: 'Ready for sales', channel: 'Email', lang: 'English', score: 82, callback: false, consent: { WhatsApp: true, SMS: false, Email: true }, dnd: false,
        reasons: [['Started a premium quote', 35], ['Clicked quote reminder email', 25], ['Opened 3 emails', 22]], survey: [['Looking for', 'Term life'], ['Life event', 'New job'], ['Preferred language', 'English']],
        timeline: [['WhatsApp', 'out', 'Quote saved reminder delivered', '3 Oct · 18:40'], ['Email', 'out', 'Help offer opened, link clicked', '4 Oct · 19:02'], ['Email', 'out', 'Quote reminder opened', '5 Oct · 09:12']] },
      { id: 'L-3087', name: 'Sneha Patil', city: 'Pune', age: 31, wf: 'life', stage: 'In the lead management system', channel: 'WhatsApp', lang: 'English', score: 74, callback: false, consent: { WhatsApp: true, SMS: true, Email: true }, dnd: false,
        reasons: [['Replied to WhatsApp template', 30], ['Completed the survey', 24], ['Clicked life-event email', 20]], survey: [['Looking for', 'Health cover'], ['Life event', 'Marriage'], ['Preferred language', 'English']],
        timeline: [['WhatsApp', 'out', 'Congratulations message delivered', '2 Oct · 12:10'], ['WhatsApp', 'in', 'Replied "Thanks, tell me more"', '2 Oct · 13:44'], ['Email', 'out', 'Cover guide opened', '3 Oct · 09:15']] },
      { id: 'L-3072', name: 'Farhan Qureshi', city: 'Pune', age: 44, wf: 'f2f', stage: 'Handed off', channel: 'SMS', lang: 'Hindi', score: 66, callback: true, consent: { WhatsApp: true, SMS: true, Email: false }, dnd: false,
        reasons: [['Asked for a branch visit', 40], ['Opened 2 emails', 16], ['Opened confirmation SMS', 10]], survey: [['Looking for', 'Retirement'], ['Branch', 'Pune, FC Road'], ['Preferred language', 'Hindi']],
        timeline: [['WhatsApp', 'out', 'Branch visit request received', '1 Oct · 16:00'], ['SMS', 'out', 'Visit reminder delivered', '2 Oct · 10:00'], ['System', 'out', 'Handed off to branch advisor', '2 Oct · 10:05']] },
      { id: 'L-3061', name: 'Karan Malhotra', city: 'Delhi', age: 26, wf: 'young', stage: 'In the lead management system', channel: 'Email', lang: 'English', score: 48, callback: false, consent: { WhatsApp: false, SMS: true, Email: true }, dnd: true,
        reasons: [['Opened 4 emails', 24], ['Clicked calculator link', 24]], survey: [['Looking for', 'Term life'], ['Life event', 'New job'], ['Preferred language', 'English']],
        timeline: [['Email', 'out', 'Premium calculator email opened', '30 Sep · 09:40'], ['SMS', 'skip', 'Reminder not sent: number is on the DND list', '3 Oct · 09:00']] },
      { id: 'L-3054', name: 'Meera Joshi', city: 'Ahmedabad', age: 61, wf: 'senior', stage: 'In the lead management system', channel: 'Email', lang: 'Hindi', score: 58, callback: false, consent: { WhatsApp: false, SMS: true, Email: true }, dnd: false, since: 2,
        reasons: [['Opened retirement guide', 20], ['Clicked health cover link', 20], ['Completed the form', 18]], survey: [['Looking for', 'Retirement and health'], ['Preferred language', 'Hindi']],
        timeline: [['Email', 'out', 'Retirement guide opened', '2 Oct · 10:30']] },
      { id: 'L-2990', name: 'Vikram Rao', city: 'Hyderabad', age: 38, wf: 'dormant', stage: 'In the lead management system', channel: 'Email', lang: 'English', score: 22, callback: false, consent: { WhatsApp: true, SMS: false, Email: true }, dnd: false, since: 2,
        reasons: [['Opened revival email', 12], ['Clicked "keep updates"', 10]], survey: [['Looking for', 'Not sure yet']],
        timeline: [['Email', 'out', 'Revival and re-consent email opened', '1 Oct · 11:00']] },
      { id: 'L-3112', name: 'Ananya Singh', city: 'Lucknow', age: 24, wf: 'young', stage: 'New', channel: 'WhatsApp', lang: 'Hindi', score: 18, callback: false, consent: { WhatsApp: true, SMS: true, Email: true }, dnd: false,
        reasons: [['Completed the form', 18]], survey: [['Looking for', 'Not sure yet'], ['Preferred language', 'Hindi']],
        timeline: [['WhatsApp', 'held', 'Welcome message held until 09:00 IST (form sent at 22:40)', '5 Oct · 22:40']] },
      { id: 'L-3020', name: 'Arjun Mehta', city: 'Chennai', age: 35, wf: 'life', stage: 'Paused', channel: 'Email', lang: 'English', score: 40, callback: false, consent: { WhatsApp: false, SMS: false, Email: true }, dnd: false,
        reasons: [['Completed the survey', 24], ['Opened 2 emails', 16]], survey: [['Looking for', 'Health cover'], ['Life event', 'New home']],
        timeline: [['Email', 'out', 'Cover guide opened', '28 Sep · 09:20'], ['System', 'out', 'Follow-ups in the lead management system paused by Kavya Iyer: customer asked for a break', '29 Sep · 12:00']] },
      { id: 'L-2975', name: 'Pooja Desai', city: 'Surat', age: 33, wf: 'buyer', stage: 'Opted out', channel: 'SMS', lang: 'English', score: 30, callback: false, consent: { WhatsApp: false, SMS: false, Email: false }, dnd: true,
        reasons: [['Started a premium quote', 35], ['Replied STOP', -5]], survey: [['Looking for', 'Term life']],
        timeline: [['SMS', 'in', 'Replied STOP: all channels stopped', '27 Sep · 14:12']] }
    ],
    rules: { start: '09:00', end: '21:00', maxFollow: 4, threshold: 80, queue: 'Salesforce · IN_Lead_Nurture queue', dnd: true, reconsent: 180, quietSunday: false },
    providers: [['WhatsApp', 'WhatsApp Business API', 'Connected', 'Template messages only'], ['SMS', 'SMS gateway (DLT registered)', 'Connected', 'DND list checked before each send'], ['Email', 'Email service', 'Connected', 'Unsubscribe link in every email'], ['Salesforce', 'Salesforce Sales Cloud', 'Connected', 'Creates a task per handoff']],
    users: [['Kavya Iyer', 'Marketing operations', 'Admin'], ['Rahul Verma', 'Sales advisor · Mumbai', 'Advisor'], ['Sunita Rao', 'Compliance', 'Approver'], ['Imran Shaikh', 'Branch manager · Pune', 'Advisor'], ['Neha Gupta', 'Marketing', 'Editor']],
    channelStats: [['WhatsApp', 9420, 96, 41], ['SMS', 6110, 91, 12], ['Email', 14200, 98, 23]],
    langStats: [['English', 1490, 6.9], ['Hindi', 990, 8.4]],
    history: [
      { v: 1, title: 'First version', at: '28 Sep 2026', items: ['5 workflows: young professional, life event, active buyer, face-to-face consultation, web-to-call', 'Consent and DND check before every message', 'Contact window 09:00–21:00 IST', 'Handoff to the Salesforce queue at priority 80'] },
      { v: 2, title: 'Senior and dormant workflows', at: '2 Oct 2026', items: ['New workflow: Senior customer (age 55+), handed to the senior desk', 'New workflow: Dormant revival (no activity for 90 days) with a re-consent email', 'Two new English templates for these workflows'] },
      { v: 3, title: 'Hindi templates', at: '5 Oct 2026', items: ['Hindi versions of 5 templates (4 WhatsApp approved, 1 SMS pending approval)', 'Hindi-speaking leads get the Hindi template when one is approved', 'Templates screen filters by language'] }
    ]
  };

  var JP = {
    product: 'MetLife Japan Newsletter Lead Management System', short: 'Newsletter Lead Management System', org: 'MetLife Japan', tz: 'JST',
    url: 'newsletter.metlife-japan.example', channels: ['Email'],
    langs: [{ key: 'ja', label: 'Japanese' }, { key: 'en', label: 'English' }],
    user: { name: 'Haruka Tanaka', role: 'Marketing operations', initials: 'HT' },
    advisor: { name: 'Kenji Mori', role: 'Advisor · Tokyo' },
    totals: { leads: 640, consented: 512, nurture: 470, handed: 49, converted: 14 },
    workflows: [
      { id: 'welcome', name: 'Newsletter welcome', audience: 'New newsletter sign-ups', trigger: 'Newsletter sign-up', active: true, since: 1, leads: 300, handed: 12, conv: 4.0,
        steps: flow('Newsletter sign-up', [{ title: 'Welcome email', channel: 'Email', template: 'jp-welcome' }, { wait: '3 days', title: 'Monthly newsletter', channel: 'Email', template: 'jp-news' }], 'Hand off to advisor') },
      { id: 'life', name: 'Life event', audience: 'Marriage, birth or new home', trigger: 'Survey answer: life event', active: true, since: 1, leads: 160, handed: 21, conv: 13.1,
        steps: flow('Survey answer · life event', [{ title: 'Life event guide', channel: 'Email', template: 'jp-life' }, { wait: '4 days', title: 'Consultation offer', channel: 'Email', template: 'jp-consult' }], 'Hand off to advisor') },
      { id: 'quote', name: 'Quote follow-up', audience: 'Asked for a quote', trigger: 'Quote request', active: true, since: 1, leads: 120, handed: 14, conv: 11.7,
        steps: flow('Quote request', [{ title: 'Quote follow-up', channel: 'Email', template: 'jp-consult' }], 'Hand off to advisor') },
      { id: 'dormant', name: 'Dormant revival', audience: 'No opens for 90 days', trigger: 'No opens for 90 days', active: true, since: 2, leads: 60, handed: 2, conv: 3.3,
        steps: flow('No opens for 90 days', [{ title: 'Revival email', channel: 'Email', template: 'jp-news' }], 'Hand off to advisor') }
    ],
    templates: [
      { id: 'jp-welcome', name: 'Welcome email', channel: 'Email', lang: 'ja', status: 'Sample · approval required', since: 1, body: '件名：ご登録ありがとうございます\n{name} 様、これは承認前のサンプル文面です。' },
      { id: 'jp-news', name: 'Monthly newsletter', channel: 'Email', lang: 'ja', status: 'Sample · approval required', since: 1, body: '件名：今月のお金と保険のヒント\n{name} 様、承認済みリンクはこちらです：[approved link]' },
      { id: 'jp-life', name: 'Life event guide', channel: 'Email', lang: 'ja', status: 'Sample · approval required', since: 1, body: '件名：新しい生活のための保障ガイド\n{name} 様、承認済み情報はこちらです：[approved link]' },
      { id: 'jp-consult', name: 'Consultation offer', channel: 'Email', lang: 'ja', status: 'Pending approval', since: 1, body: '件名：無料相談のご案内\n{name} 様、担当者が保障の見直しをお手伝いします：[link]' },
      { id: 'jp-welcome-en', name: 'Welcome email', channel: 'Email', lang: 'en', status: 'Sample · approval required', since: 1, body: 'Sample only: Subject: Thank you for signing up\nDear {name}, this wording requires approval before use.' }
    ],
    leads: [
      { id: 'Q-26014', name: '佐藤 結衣', city: 'Tokyo', age: 33, wf: 'life', stage: 'Ready for sales', channel: 'Email', lang: 'Japanese', score: 84, callback: true, consent: { Email: true }, dnd: false,
        reasons: [['Asked for a consultation', 40], ['Clicked life event guide', 24], ['Completed the survey', 20]], survey: [['検討状況', '具体的に検討中'], ['ライフイベント', '出産']],
        timeline: [['Email', 'out', 'Life event guide opened, link clicked', '3 Oct · 09:10'], ['Email', 'out', 'Consultation offer opened', '4 Oct · 12:30']] },
      { id: 'Q-26011', name: '鈴木 健太', city: 'Osaka', age: 41, wf: 'quote', stage: 'In the lead management system', channel: 'Email', lang: 'Japanese', score: 62, callback: false, consent: { Email: true }, dnd: false,
        reasons: [['Opened 4 emails', 32], ['Asked for a quote', 30]], survey: [['検討状況', '見直しを検討中']],
        timeline: [['Email', 'out', 'Quote follow-up opened', '2 Oct · 08:30']] },
      { id: 'Q-26007', name: '高橋 美咲', city: 'Yokohama', age: 28, wf: 'welcome', stage: 'New', channel: 'Email', lang: 'Japanese', score: 36, callback: false, consent: { Email: true }, dnd: false,
        reasons: [['Completed the form', 24], ['Opened welcome email', 12]], survey: [['検討状況', '情報収集中']],
        timeline: [['Email', 'held', 'Newsletter held until 08:00 JST (signed up at 23:10)', '1 Oct · 23:10']] },
      { id: 'Q-25980', name: '伊藤 翔', city: 'Nagoya', age: 37, wf: 'dormant', stage: 'In the lead management system', channel: 'Email', lang: 'Japanese', score: 14, callback: false, consent: { Email: true }, dnd: false, since: 2,
        reasons: [['Opened revival email', 14]], survey: [['検討状況', '情報収集中']],
        timeline: [['Email', 'out', 'Revival email opened', '30 Sep · 10:00']] }
    ],
    rules: { start: '08:00', end: '21:00', maxFollow: 3, threshold: 80, queue: 'Salesforce · JP_Advisor queue', dnd: false, reconsent: 365, quietSunday: true },
    providers: [['Email', 'Email service', 'Connected', 'Unsubscribe link in every email'], ['Salesforce', 'Salesforce Sales Cloud', 'Connected', 'Creates a task per handoff']],
    users: [['Haruka Tanaka', 'Marketing operations', 'Admin'], ['Kenji Mori', 'Advisor · Tokyo', 'Advisor'], ['Aiko Yamada', 'Compliance', 'Approver']],
    channelStats: [['Email', 5200, 98, 21]],
    langStats: [['Japanese', 610, 4.5], ['English', 30, 3.3]],
    history: [
      { v: 1, title: 'First version', at: '20 Sep 2026', items: ['3 email workflows: newsletter welcome, life event, quote follow-up', 'No emails 21:00–08:00 JST', 'Handoff to the advisor queue at priority 80'] },
      { v: 2, title: 'Dormant revival workflow', at: '26 Sep 2026', items: ['New workflow: Dormant revival (no opens for 90 days)', 'Lead list sorted by priority score'] }
    ]
  };

  AIAE.protoApp = { IN: IN, JP: JP };
})();
