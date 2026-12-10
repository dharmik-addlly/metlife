// Replay the approved Japan sample through the same controls an operator uses.
(() => {
  const element = selector => {
    const target = [...document.querySelectorAll(selector)].find(el => el.checkVisibility());
    if (!target || target.disabled) throw new Error('Unavailable control');
    return target;
  };
  const click = selector => element(selector).click();
  const fill = (selector, value) => {
    const input = element(selector);
    input.value = value;
    input.dispatchEvent(new Event('input', {bubbles: true}));
  };
  const go = screen => window.prototypePreview.navigate(screen);
  const op = name => click('[data-op="' + name + '"]');
  const localized = (en, ja) => ({en, ja});
  const step = (heading, headingJa, hint, hintJa, target, run) => ({
    title: localized(heading, headingJa), hint: localized(hint, hintJa), target, run
  });
  function findLead(id) {
    go('SCR-002');
    click('[data-op="lead"][data-id="' + id + '"]');
  }
  function quoteJourney(scenario, id) {
    return {title: localized(scenario + ' · Quote follow-up (' + id + ')', scenario + ' · 見積後のフォロー（' + id + '）'), steps: [
      step('Open the quote', '見積リードを開く', 'Check the journey and contact permission for ' + id + '.', id + ' のジャーニーと連絡許諾を確認します。', '#lead-profile', () => findLead(id)),
      step('Review the first email · G1', '初回メールの確認 · G1', 'Inspect the subject and body prepared for this quote.', 'この見積リードに作成された件名と本文を確認します。', '[data-field=subject]', () => click('#review-lead')),
      step('Approve the email and inspect the record', 'メールを承認して履歴を確認', 'The lead history shows the approved copy and simulated delivery.', '履歴に承認したメールと模擬送信の結果が記録されます。', '#lead-history', () => op('approve'))
    ]};
  }
  const openProfile = step('Find the lead', 'リードを確認', 'JP-R201 has a consultation request. Check its journey and contact permission.', 'JP-R201 の相談依頼、ジャーニー、連絡許諾を確認します。', '#lead-profile', () => {
    findLead('JP-R201');
  });
  const intent = step('Review consultation intent · G2', '相談意向の確認 · G2', 'The reviewer confirms the lead wants to proceed. The next review depends on whether an email address is available.', '相談を進める意向を確認します。メールアドレスの有無により次のレビューが決まります。', '#decision-fields', () => {
    click('#review-lead');
    fill('[data-field=intent]', 'proceed');
  });
  const draft = step('Inspect the email · G1', 'メール案の確認 · G1', 'Read the Japanese subject and body for email 1 before deciding.', 'メール1通目の件名と本文を読み、承認または差し戻しを判断します。', '[data-field=subject]', () => {
    op('approve'); click('#review-lead');
  });
  window.prototypeTour = {journeys: [
    {title: localized('Draft revision and sales handoff', 'メール案の修正と営業引継ぎ'), steps: [
      openProfile, intent, draft,
      step('Try returning a draft without a reason', '理由を入力せずに差し戻す', 'The form asks for a reason. The draft stays open and the message is unsent.', '理由の入力を求められます。メール案は開いたままで、送信されません。', '#decision-error', () => op('reject')),
      step('Give a reason and retry', '理由を入力して再試行', 'The reviewer requests a callback clarification. Reopening the draft keeps the same email number.', '折り返し連絡の明記を依頼し、同じ通番のメール案を再度開きます。', '#decision-fields', () => {
        fill('[data-field=notes]', '折り返し連絡の予定を明記してください。');
        op('reject'); click('#review-lead');
      }),
      step('Approve the revised email', '修正したメール案を承認', 'The lead history records the revised subject and one simulated send. The sales decision is separate.', '更新した件名と模擬送信1件が履歴に残ります。営業引継ぎは別途判断します。', '#lead-history', () => {
        fill('[data-field=subject]', 'ご相談の折り返し連絡について');
        op('approve');
      }),
      step('Accept the sales handoff · G4', '営業引継ぎの承認 · G4', 'One handoff is accepted. It still needs an advisor.', '引継ぎ1件を承認しました。営業担当者の割り当てはこれからです。', '#advisor', () => {
        click('#review-lead'); op('approve');
      }),
      step('Assign the advisor and complete the handoff', '担当者を割り当てて引継ぎを完了', 'The history records assignment and completion as separate actions.', '履歴で担当者の割り当てと引継ぎ完了を個別に確認します。', '#lead-history', () => {
        fill('#advisor', '担当 A'); op('assign'); op('complete');
      }),
      step('Reconcile the result', '結果を照合', 'Analytics should show one simulated send, zero scheduled messages, and one handoff.', '模擬送信1件、送信待ち0件、引継ぎ1件であることを確認します。', '#analytics-metrics', () => {
        go('SCR-005');
        const counts = [...element('#analytics-metrics').querySelectorAll('dd')].map(el => el.textContent);
        if (counts.join(',') !== '1,0,1') throw new Error('Counts do not reconcile');
      })
    ]},
    {title: localized('Quiet hours and consent withdrawal', '夜間保留と同意撤回'), steps: [
      openProfile, intent, draft,
      step('Hold at 23:00 JST', '日本時間23時に送信を保留', 'Approval during quiet hours schedules the sample message. It has not been sent.', '夜間の承認により模擬メールは送信待ちになります。', '[data-op=run-due]', () => {
        element('#scenario-settings').open = true;
        fill('#sample-time', '23:00'); op('approve');
      }),
      step('Withdraw permission and retry the scheduled message', '同意撤回後に送信待ちを再確認', 'The follow-up check blocks contact. Inspect the reason in the lead history.', '再確認時に連絡がブロックされます。理由をリード履歴で確認します。', '#lead-history', () => {
        op('withdraw'); op('run-due');
      }),
      step('Check the audit trail', '操作履歴を確認', 'Filter activity to JP-R201 to see the hold, withdrawal and blocked attempt for the same lead.', 'JP-R201 で絞り込み、同じリードの保留、同意撤回、送信停止の記録を確認します。', '#activity-table', () => {
        go('SCR-006'); fill('#activity-query', 'JP-R201');
      })
    ]},
    {title: localized('S4 · Re-engage a dormant lead', 'S4 · 休眠リードへの再アプローチ'), steps: [
      step('Inspect the revival candidate', '再アプローチ候補を確認', 'Open JP-Q104 and inspect its current review.', 'JP-Q104 を開き、保留中のレビューを確認します。', '#lead-profile', () => findLead('JP-Q104')),
      step('Review re-engagement · G3', '再アプローチの判断 · G3', 'Decide whether to resume contact before drafting the email.', 'メール案の審査に進む前に、フォローを再開するか判断します。', '#decision-title', () => click('#review-lead')),
      step('Review the new draft · G1', '新しいメール案を確認 · G1', 'Approving re-engagement opens a separate review of the email copy.', '再アプローチの承認後、別のレビューでメールの内容を確認します。', '[data-field=subject]', () => { op('approve'); click('#review-lead'); }),
      step('Verify the follow-up history', 'フォロー履歴を確認', 'Inspect the sequence from re-engagement approval to simulated delivery.', '再アプローチの承認から模擬送信までを履歴で確認します。', '#lead-history', () => op('approve'))
    ]},
    {title: localized('S7 · Sales handoff without email', 'S7 · メールを介さない営業引継ぎ'), steps: [
      step('Inspect the seminar lead', 'セミナーのリードを確認', 'JP-R202 has a phone number and no email address.', 'JP-R202 には電話番号があり、メールアドレスは未登録です。', '#lead-profile', () => findLead('JP-R202')),
      intent,
      step('Review the direct handoff · G4', '営業への直接引継ぎを確認 · G4', 'Confirmed intent leads directly to a sales review. No email draft is created.', '相談意向の確認後は、メール案を作成せずに営業引継ぎのレビューへ進みます。', '#decision-title', () => { op('approve'); click('#review-lead'); }),
      step('Verify one handoff and zero emails', '引継ぎ1件、メール0件を確認', 'Accept the handoff and check the three counts in Analytics.', '引継ぎを承認し、分析画面で3つの件数を確認します。', '#analytics-metrics', () => {
        op('approve'); go('SCR-005');
        if ([...element('#analytics-metrics').querySelectorAll('dd')].map(el => el.textContent).join(',') !== '0,0,1') throw new Error('Handoff counts do not reconcile');
      })
    ]},
    quoteJourney('S1', 'JP-Q101'), quoteJourney('S2', 'JP-Q102'),
    quoteJourney('S3', 'JP-Q103'), quoteJourney('S5', 'JP-Q105')
  ]};
})();
