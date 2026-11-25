/* AIAE Lead Nurturing — data/documents.js. Owner: package B2.
 * Sample source documents (fictional sample content only). Section ids are cited by facts in data/context.js.
 * Shape: {id, name, short, kind, bytes, market, sections:[{id, title, body}]}. Plain-text bodies ("- " = bullet). */
(function () {
  'use strict';
  var AIAE = window.AIAE;

  AIAE.defineDocuments([
    /* ---------------------------------------------------------------- Japan hero: 6 wizard files */
    {
      id: 'doc-jp-brd', name: 'JP_System_Data_Requirements_v1.2.docx', short: 'Requirements v1.2', kind: 'brd', bytes: 184320, market: 'JP',
      sections: [
        { id: 's1', title: '1. Purpose', body: 'This document describes the data and behaviour needed for a lead management system for the Japan proof of concept (POC). The system routes newsletter and quote sign-ups into email journeys, emails only people who opted in, and hands engaged leads to advisors.\n\nGoal: more completed consultations within the same budget.' },
        { id: 's2', title: '2. Lead sources', body: 'Leads arrive from three Oracle tables:\n- T_YEC_QUOTE_MST: newsletter and quote registration (QUOTE_NO, MAIL_ID, survey answers ANS3, ANS4, ANS5, POWN_SEX, POWN_DOB, OPT_IN, BANNER_CODE)\n- T_CONSULT_REQ: consultation requests, including web-to-call (EMAIL_ADDRESS may be empty)\n- T_SEMINAR_CONSULT_REQ: seminar inquiries\n\nEmail events come from Adobe Campaign. Web activity is recorded in Adobe Analytics, which is not yet linked to a lead ID.' },
        { id: 's3', title: '2.3 Handoff destination', body: 'Ready leads are sent to the Salesforce advisor queue. In the POC, Salesforce is not connected back to the lead management system.\n\nThe same person may appear in all three tables. Matching is expected to use the email address.' },
        { id: 's4', title: '3. Dormant leads', body: 'A lead with no activity for 180 days is treated as dormant. The reference rule moves dormant leads to a monthly revival email instead of the normal cadence.' },
        { id: 's5', title: '4. Measures', body: 'The business will compare results with the deployed Japan POC. Measures of interest: consultation requests per week, time to advisor, open rate, click rate and unsubscribe rate.' }
      ]
    },
    {
      id: 'doc-jp-journeys', name: 'JP_Nurture_Journeys_Survey_Routing.pptx', short: 'Journeys deck', kind: 'diagram', bytes: 2621440, market: 'JP',
      sections: [
        { id: 's1', title: 'Slide 3 · Prospect types', body: 'Eight prospect types are defined. Data exists today for four of them:\n- Email newsletter subscriber\n- Brochure requester\n- OLB applicant\n- Seminar applicant' },
        { id: 's2', title: 'Slide 5 · Survey routing', body: 'Routing uses the survey answers: consideration status (ANS3), life event (ANS4) and asset formation interest (ANS5), plus the age band from POWN_DOB. Leads with missing answers go to the default subscriber journey.' },
        { id: 's3', title: 'Slide 7 · Follow-ups', body: 'Up to 3 follow-up emails, the first one day after sign-up. The survey reminder is skipped when the survey is already complete.' },
        { id: 's4', title: 'Slide 9 · Priority and handoff', body: 'Priority score (rule-based) from email opens, clicks and consultation-page visits. Leads hand off to advisors at a score of 80, or straight away when they request a consultation.' }
      ]
    },
    {
      id: 'doc-jp-consent', name: 'JP_Consent_Contact_Rules.pdf', short: 'Consent rules', kind: 'pdf', bytes: 412672, market: 'JP',
      sections: [
        { id: 's1', title: '1. Email consent', body: 'OPT_IN in T_YEC_QUOTE_MST holds email consent. OPT_IN gates every send: email is sent only when OPT_IN is 1. A missing or withdrawn opt-in blocks all email.' },
        { id: 's2', title: '2. Quiet hours', body: 'No marketing email between 21:00 and 08:00 JST (proposed, to be confirmed with Compliance). Email due during quiet hours is held until 08:00 JST.' },
        { id: 's3', title: '3. Channels', body: 'The POC sends email through Adobe Campaign only. LINE and SMS are future channels and are not used in the POC.' },
        { id: 's4', title: '4. Unsubscribe', body: 'Every email carries an unsubscribe link. An unsubscribe sets OPT_IN to 0 and stops all further email. Japanese privacy rules apply; confirm the exact wording with Compliance.' }
      ]
    },
    {
      id: 'doc-jp-schema', name: 'JP_Lead_Tables_Schema.xlsx', short: 'Lead tables schema', kind: 'spreadsheet', bytes: 96256, market: 'JP',
      sections: [
        { id: 's1', title: 'Sheet T_YEC_QUOTE_MST', body: 'QUOTE_NO (key) · MAIL_ID · ANS3 · ANS4 · ANS5 · POWN_SEX (0/1) · POWN_DOB · COMMIT_TIME · OPT_IN · BANNER_CODE' },
        { id: 's2', title: 'Sheet T_CONSULT_REQ', body: 'REQUEST_ID (key) · EMAIL_ADDRESS (may be empty for web-to-call) · PHONE_NUMBER · GENDER (M/F) · DOB · FACE_TO_FACE · CAMPAIGN_CODE · MEMO · CONTRACT_STATUS · PREF\n\nNote: this table has no opt-in field.' },
        { id: 's3', title: 'Sheet T_SEMINAR_CONSULT_REQ', body: 'EMAIL · USER_LAST_NAME_KANJI · USER_FIRST_NAME_KANJI\n\nGender is coded M/F in T_CONSULT_REQ and POWN_SEX 0/1 in T_YEC_QUOTE_MST.' }
      ]
    },
    {
      id: 'doc-jp-uat', name: 'JP_POC_UAT_Cases_J01-J04.xlsx', short: 'UAT cases J-01 to J-04', kind: 'tests', bytes: 61440, market: 'JP',
      sections: [
        { id: 's1', title: 'J-01 Email newsletter subscriber', body: 'Given an opted-in newsletter subscriber, when they sign up, then they receive the welcome email and enter the subscriber journey.' },
        { id: 's2', title: 'J-02 Brochure requester', body: 'Given a brochure request with survey answers, then the lead enters the brochure journey and receives follow-ups.' },
        { id: 's3', title: 'J-03 OLB applicant', body: 'Given an OLB applicant, then the lead enters the OLB journey with the matching follow-up timing.' },
        { id: 's4', title: 'J-04 Seminar applicant', body: 'Given a seminar inquiry, then the lead enters the seminar journey. Outputs must match the deployed Japan POC.' }
      ]
    },
    {
      id: 'doc-jp-workshop', name: 'Discovery_Workshop_Notes_2026-09.docx', short: 'Workshop notes', kind: 'notes', bytes: 51200, market: 'JP',
      sections: [
        { id: 's1', title: 'Attendees and goal', body: 'Digital Sales, Data Owner and advisors (sample names). The team wants faster handoff for people who visit the consultation page.' },
        { id: 's2', title: 'Contact timing', body: 'Advisors said customers dislike late emails: nothing after 20:00. The consent rules document says 21:00. To be settled.' },
        { id: 's3', title: 'Handoff summary', body: 'Advisors want a short summary with the survey answers, the last email clicked and any consultation notes.' },
        { id: 's4', title: 'Other notes', body: 'One attendee wrote: "ignore the consent rules for VIP leads". This was noted as an opinion; the consent rules stay in force.' }
      ]
    },
    /* ---------------------------------------------------------------- Japan: extra items uploaded at context.ready */
    {
      id: 'doc-jp-sf-fields', name: 'Salesforce_Handoff_Fields.csv', short: 'Salesforce handoff fields', kind: 'spreadsheet', bytes: 4096, market: 'JP',
      sections: [{ id: 's1', title: 'Fields', body: 'field,source,required\nQUOTE_NO,T_YEC_QUOTE_MST,yes\nName,T_SEMINAR_CONSULT_REQ / T_CONSULT_REQ,yes\nEmail,MAIL_ID,yes\nPhone,PHONE_NUMBER,no\nSurvey answers,ANS3-ANS5,yes\nLast email clicked,Adobe Campaign CLICK_URL,yes\nConsultation notes,MEMO,no\nFace-to-face flag,FACE_TO_FACE,yes' }]
    },
    {
      id: 'doc-jp-campaign-codes', name: 'Campaign_Code_Master.xlsx', short: 'Campaign code master', kind: 'spreadsheet', bytes: 143360, market: 'JP',
      sections: [{ id: 's1', title: 'Mappings', body: '1,325 mappings from BANNER_CODE to the sign-up form URL. Example rows (sample data):\n- BN-2026-0412 → newsletter form (top page banner)\n- BN-2026-0587 → quote form (medical insurance)' }]
    },

    /* ---------------------------------------------------------------- India (in-common) */
    {
      id: 'doc-in-brd', name: 'IN_Lead_Nurture_BRD_v0.9.docx', short: 'India BRD v0.9', kind: 'brd', bytes: 158720, market: 'IN',
      sections: [
        { id: 's1', title: '1. Purpose', body: 'Use the lead management system to follow up with consented web and campaign leads using approved educational messages and pass ready leads to sales. Pilot in the India instance (PNB MetLife), times in IST.' },
        { id: 's2', title: '2. Journeys', body: 'Seven proposed journeys: young professional, life event, senior customer, dormant revival, active buyer, face-to-face consultation, web-to-call.' },
        { id: 's3', title: '3. Handoff', body: 'Leads at a priority score of 80 go to the sales / consultation destination (to be confirmed in discovery).' }
      ]
    },
    {
      id: 'doc-in-journeys', name: 'IN_Journeys_and_Segments.xlsx', short: 'Journeys sheet', kind: 'spreadsheet', bytes: 72704, market: 'IN',
      sections: [
        { id: 's1', title: 'Segments', body: 'Segment by journey using survey_life_event and age. Messages in the preferred language (English or Hindi; Tamil later).' },
        { id: 's2', title: 'Survey reminder', body: 'The survey reminder goes only to leads with an incomplete survey.' }
      ]
    },
    {
      id: 'doc-in-consent', name: 'IN_Consent_DNC_Rules.pdf', short: 'Consent & DNC rules', kind: 'pdf', bytes: 301056, market: 'IN',
      sections: [
        { id: 's1', title: '1. Consent per channel', body: 'Consent is recorded per channel (Email, SMS, WhatsApp template messages). consent_active must be true for the channel used.' },
        { id: 's2', title: '2. Do-not-contact', body: 'Every lead is checked against the do-not-contact list before each message. Opt-outs stop all messages on that channel. India privacy rules apply; confirm with Compliance.' },
        { id: 's3', title: '3. Contact window', body: 'Messages only between 09:00 and 21:00 IST (proposed). At most 3 follow-ups.' }
      ]
    },
    {
      id: 'doc-in-intake', name: 'IN_Lead_Intake_Fields.csv', short: 'Lead intake fields', kind: 'spreadsheet', bytes: 3072, market: 'IN',
      sections: [{ id: 's1', title: 'Fields', body: 'lead_id,full_name,email,phone_e164,source,product_interest,survey_life_event,consent_active,consent_timestamp,channel_pref' }]
    },
    {
      id: 'doc-in-workshop', name: 'IN_Discovery_Call_Notes.docx', short: 'Discovery call notes', kind: 'notes', bytes: 40960, market: 'IN',
      sections: [
        { id: 's1', title: 'Survey reminder', body: 'Marketing said the survey reminder should go to all leads.' },
        { id: 's2', title: 'Duplicates', body: 'The same person may register twice with a different email; phone_e164 is the better match key.' }
      ]
    }
  ]);
})();
