/* AIAE Lead Management — widgets/prototype-player.js. Owner: package B4.
 * Renders the generated lead management app (the 9 HERO_SPEC screens) for prototype.html, plus SVG wireframe thumbnails
 * for the design studio. The app has its own MetLife-branded styling (prefix pp-, styles in css/pages/prototype.css).
 *   AIAE.widgets.prototype.render(el, P, opts)   → fills el with the screen (P = AIAE.content(sys,'design').prototype)
 *   AIAE.widgets.prototype.screen(P, key, opts)  → SafeHTML
 *   AIAE.widgets.prototype.thumb(key, opts)      → SafeHTML <svg> wireframe (opts.features, opts.label)
 * opts: { lang, features:[...], market, v, changedIn:{screenKey:v}, custom, state:{lead, submitted, handedOff} }
 * Controls carry data-action pp-go (data-screen), pp-lead (data-lead), pp-handoff, form data-form="pp-signup"/"pp-prefs";
 * the prototype page handles them. */
(function () {
  'use strict';
  var AIAE = window.AIAE;
  var U = AIAE.util;
  var h = U.html, raw = U.raw;
  var W = AIAE.widgets = AIAE.widgets || {};
  function icon(n, o) { return AIAE.ui && AIAE.ui.icon ? AIAE.ui.icon(n, o) : raw(''); }
  function has(o, f) { return (o.features || []).indexOf(f) !== -1; }
  function go(screen, label, cls, extra) {
    return h`<button type="button" class="${'pp-btn ' + (cls || 'pp-btn--primary')}" data-action="pp-go" data-screen="${screen}"${raw(extra || '')}>${label}</button>`;
  }
  function marker(o, key) {
    var v = o.changedIn && o.changedIn[key];
    return v ? h`<div class="pp-changed">${icon('sparkles', { size: 14 })}<span>Changed in v${v}${o.custom && o.customScreen === key ? ': ' + o.custom : ''}</span></div>` : '';
  }
  function brand(P, o, sub) {
    var lang = o.lang;
    return h`<header class="pp-top"><span class="pp-logo" aria-hidden="true"><svg viewBox="0 0 34 36"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg></span><span class="pp-top__name">${P.appName[lang] || P.appName.en}</span>${sub ? h`<span class="pp-top__sub">${sub}</span>` : ''}</header>`;
  }
  function advisorTop(P, o, active) {
    var items = [['lead-queue', 'Lead queue'], ['nurture-timeline', 'Lead Management timeline'], ['campaign-dashboard', 'Dashboard']];
    return h`<header class="pp-top pp-top--advisor"><span class="pp-logo" aria-hidden="true"><svg viewBox="0 0 34 36"><path fill="#0090DA" d="M3 2c10 0 17 12 17 23v9H3z"/><path fill="#A4CE4E" d="M31 2c-10 0-17 12-17 23v9h17z"/></svg></span><span class="pp-top__name">${o.market === 'IN' ? 'Sales workspace' : 'Advisor workspace'}</span>
      ${AIAE.ui.tabs({className: 'pp-tabs', label: 'App sections', active: active, action: 'pp-go', items: items.map(function (it) {
        return {key: it[0], label: it[1], data: {screen: it[0]}};
      })})}
      <span class="pp-user">${o.market === 'IN' ? 'Sales · Mumbai' : 'Advisor · Tokyo'}</span></header>`;
  }
  function choice(name, label, opts) {
    return h`<fieldset class="pp-field"><legend class="pp-label">${label}</legend><div class="pp-chips">${opts.map(function (x, i) {
      return h`<label class="pp-chip"><input type="radio" name="${name}" value="${i}"${raw(i === 0 ? ' checked' : '')}><span>${x}</span></label>`;
    })}</div></fieldset>`;
  }
  function sortedLeads(P, o) {
    var list = (P.leads || []).slice();
    if (has(o, 'queueByScore')) list.sort(function (a, b) { return b.score - a.score; });
    else list.sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : 0; });
    return list;
  }
  function leadOf(P, o) {
    var id = o.state && o.state.lead;
    return (P.leads || []).filter(function (l) { return l.id === id; })[0] || sortedLeads(P, o)[0];
  }
  function scoreChip(score) {
    var tone = score >= 80 ? 'hot' : score >= 60 ? 'warm' : 'cool';
    return h`<span class="pp-score" data-tone="${tone}"><span class="pp-score__n">${score}</span><span class="pp-score__l">priority</span></span>`;
  }

  var SCREENS = {
    signup: function (P, o) {
      var c = P.copy[o.lang] || P.copy.en;
      var consent = has(o, 'shortConsent') ? c.consentShort : (has(o, 'clearConsent') ? c.consentV2 : c.consentV1);
      return h`${brand(P, o)}<div class="pp-page pp-page--narrow">${marker(o, 'signup')}
        <form class="pp-card" data-form="pp-signup">
          <h1 class="pp-h1">${c.signupTitle}</h1><p class="pp-lead">${c.signupLead}</p>
          <div class="pp-grid2"><label class="pp-field"><span class="pp-label">${c.name} <em>${c.required}</em></span><input class="pp-input" name="name" required value="${o.market === 'IN' ? 'Riya Kapoor' : '佐藤 結衣'}" autocomplete="off"></label>
          <label class="pp-field"><span class="pp-label">${c.email} <em>${c.required}</em></span><input class="pp-input" name="email" type="email" required value="${o.market === 'IN' ? 'riya.k@example.in' : 'yui.sato@example.jp'}" autocomplete="off"></label></div>
          ${choice('q3', c.q3, c.q3opts)}${has(o, 'shortConsent') ? '' : choice('q4', c.q4, c.q4opts)}${choice('q5', c.q5, c.q5opts)}
          <label class="${'pp-consent' + (has(o, 'clearConsent') || has(o, 'shortConsent') ? ' is-clear' : '')}"><input type="checkbox" name="consent" value="1" required><span>${consent}</span></label>
          <p class="c-field-error" id="pp-signup-error" role="alert"></p>
          <button type="submit" class="pp-btn pp-btn--primary pp-btn--block">${c.submit}</button>
          <p class="pp-fine">${icon('lock', { size: 12 })}<span>${c.quiet}</span></p>
        </form></div>`;
    },
    preferences: function (P, o) {
      var c = P.copy[o.lang] || P.copy.en;
      var india = o.market === 'IN';
      var rows = india ? [[c.prefNews, true, false], [c.prefGuide, true, false], [c.prefLine, true, false]] : [[c.prefNews, true, false], [c.prefGuide, true, false], [c.prefLine, false, true]];
      return h`${brand(P, o)}<div class="pp-page pp-page--narrow">${marker(o, 'preferences')}
        <form class="pp-card" data-form="pp-prefs" novalidate><h1 class="pp-h1">${c.prefsTitle}</h1><p class="pp-lead">${c.prefsLead}</p>
          <ul class="pp-prefs">${rows.map(function (r, i) {
            return h`<li class="${'pp-pref' + (r[2] ? ' is-future' : '')}"><span>${r[0]}${r[2] ? h` <span class="pp-tag">${c.future}</span>` : ''}</span><label class="pp-switch"><input type="checkbox" name="${'p' + i}"${raw(r[1] ? ' checked' : '')}${raw(r[2] ? ' disabled' : '')}><span class="pp-switch__ui" aria-hidden="true"></span><span class="pp-sr">${r[0]}</span></label></li>`;
          })}</ul>
          ${india ? h`<div class="pp-wa"><span class="pp-wa__title">${icon('chat', { size: 14 })}${c.waTitle}</span><p class="pp-wa__bubble">${String(c.waBody).replace('{name}', 'Riya')}</p></div>` : ''}
          <p class="pp-note">${icon('clock', { size: 14 })}<span>${c.quiet}</span></p>
          <button type="submit" class="pp-btn pp-btn--primary pp-btn--block">${c.save}</button></form></div>`;
    },
    thanks: function (P, o) {
      var c = P.copy[o.lang] || P.copy.en;
      return h`${brand(P, o)}<div class="pp-page pp-page--narrow">${marker(o, 'thanks')}<div class="pp-card pp-card--center">
        <span class="pp-done" aria-hidden="true">${icon('check', { size: 32 })}</span><h1 class="pp-h1">${c.thanksTitle}</h1><p class="pp-lead">${c.thanksBody}</p>
        ${has(o, 'thanksMessage') ? h`<p class="pp-thanks-extra" lang="${o.market === 'IN' ? 'hi' : 'ja'}">${(P.copy[o.market === 'IN' ? 'hi' : 'ja'] || c).thanksExtra}</p>` : ''}
        <div class="pp-row">${go('preferences', c.prefsTitle, 'pp-btn--secondary')}${go('signup', c.back, 'pp-btn--ghost')}</div></div></div>`;
    },
    'advisor-signin': function (P, o) {
      return h`<div class="pp-signin"><div class="pp-card pp-card--center pp-card--signin">${brand(P, { lang: 'en' }, null)}
        <h1 class="pp-h1">${o.market === 'IN' ? 'Sales workspace' : 'Advisor workspace'}</h1><p class="pp-lead">Sign in to see your leads.</p>
        <form data-form="pp-signin"><label class="pp-field"><span class="pp-label">Email address</span><input class="pp-input" type="email" name="email" autocomplete="username" required placeholder="advisor@example.test"></label><label class="pp-field"><span class="pp-label">Password</span><input class="pp-input" type="password" name="password" autocomplete="current-password" required></label><p class="c-field-error" id="pp-signin-error" role="alert"></p><button type="submit" class="pp-btn pp-btn--primary pp-btn--block">Sign in</button><details class="pp-fine"><summary>Demo credentials</summary><p>advisor@example.test · Demo123!</p></details></form></div></div>`;
    },
    'lead-queue': function (P, o) {
      var list = sortedLeads(P, o);
      var byScore = has(o, 'queueByScore');
      return h`${advisorTop(P, o, 'lead-queue')}<div class="pp-page">${marker(o, 'lead-queue')}
        <div class="pp-headrow"><div><h1 class="pp-h1">My leads</h1><p class="pp-lead">${byScore ? 'Sorted by priority score (rule-based), highest first.' : 'Sorted by sign-up date, newest first.'}</p></div><span class="pp-pill">${list.length} leads · sample data</span></div>
        <div class="pp-list" role="list">${list.map(function (l) {
          return h`<button type="button" class="pp-leadrow" role="listitem" data-action="pp-lead" data-lead="${l.id}">
            <span class="pp-avatar" aria-hidden="true">${l.name.charAt(0)}</span>
            <span class="pp-leadrow__main"><span class="pp-leadrow__name">${l.name}${l.latin !== l.name ? h` <span class="pp-muted">${l.latin}</span>` : ''}</span><span class="pp-leadrow__meta">${l.journey} · signed up ${l.date}</span>
            ${has(o, 'scoreDetail') ? h`<span class="pp-leadrow__why">${icon('target', { size: 12 })}${l.events[0]}</span>` : ''}</span>
            ${l.consult ? h`<span class="pp-tag pp-tag--blue">Consultation request</span>` : ''}
            ${byScore || has(o, 'scoreDetail') ? scoreChip(l.score) : ''}${icon('chevron-right', { size: 16 })}</button>`;
        })}</div></div>`;
    },
    'lead-profile': function (P, o) {
      var l = leadOf(P, o);
      var fields = o.market === 'IN' ? [['lead_id', l.id], ['Name', l.name], ['Phone', l.phone], ['Email', l.email], ['Workflow', l.journey], ['Preferred language', l.lang || 'English'], ['Preferred call time', l.callTime || '—'], ['Consent', 'Email · SMS · WhatsApp']] : [['QUOTE_NO', l.id.replace('L-', 'Q-26')], ['Name', l.name], ['Email', l.email], ['Phone', l.phone], ['Survey answers', l.ans], ['Last email clicked', (l.events.filter(function (e) { return /Clicked/.test(e); })[0] || '—').replace(/ \(\+\d+\)/, '')], ['Consultation notes', l.consult ? 'Asked about education savings' : '—'], ['Face-to-face', l.consult ? 'Yes' : 'No']];
      return h`${advisorTop(P, o, 'lead-queue')}<div class="pp-page">${marker(o, 'lead-profile')}
        <button type="button" class="pp-back" data-action="pp-go" data-screen="lead-queue">${icon('arrow-left', { size: 14 })}All leads</button>
        <div class="pp-headrow"><div><h1 class="pp-h1">${l.name} <span class="pp-muted">${l.latin !== l.name ? l.latin : ''}</span></h1><p class="pp-lead">${l.journey} · signed up ${l.date}</p></div>${scoreChip(l.score)}</div>
        <div class="pp-cols"><section class="pp-card"><h2 class="pp-h2">Why this priority score</h2><p class="pp-muted">Rule-based. Each change lists the event that caused it.</p>
          <ol class="pp-events">${l.events.map(function (e) { return h`<li>${icon('check-circle', { size: 14 })}<span>${e}</span></li>`; })}</ol>
          <p class="pp-note">${l.score >= 80 ? 'Ready for handoff: score is 80 or more.' : (l.consult ? 'Consultation request: goes to an advisor whatever the score.' : 'Below 80: stays in lead management.')}</p></section>
        <section class="pp-card"><h2 class="pp-h2">Handoff summary</h2><dl class="pp-dl">${fields.map(function (f) { return h`<dt>${f[0]}</dt><dd>${f[1]}</dd>`; })}</dl>
          <div class="pp-row">${go('nurture-timeline', 'View lead management timeline', 'pp-btn--secondary')}${go('handoff', o.market === 'IN' ? 'Hand off to sales' : 'Hand off to advisor', 'pp-btn--primary')}</div></section></div></div>`;
    },
    'nurture-timeline': function (P, o) {
      var l = leadOf(P, o);
      var IN = o.market === 'IN';
      var tz = IN ? 'IST' : 'JST';
      var items = IN ? [
        ['sent', 'Welcome WhatsApp template', '4 Oct · 10:05 IST', 'Sent in Hindi (preferred language)'],
        ['sent', 'Follow-up 1 · Email', '5 Oct · 09:30 IST', 'Opened, link clicked'],
        ['held', 'Follow-up 2 · SMS', 'Due 5 Oct · 22:10 IST', 'Held until 09:00 IST (outside the contact window)'],
        ['planned', 'Follow-up 3 · Email', '7 Oct · 10:00 IST', 'Planned'],
        ['stop', 'No 4th follow-up', '', 'Limit is 3 follow-ups']
      ] : [
        ['sent', 'Welcome email', '4 Oct · 10:12 JST', 'Opened · consent OPT_IN = 1 checked'],
        ['sent', 'Follow-up 1 · Education savings', '5 Oct · 10:12 JST', 'First follow-up after 1 day · clicked'],
        ['held', 'Follow-up 2 · Term life basics', 'Due 5 Oct · 22:30 JST', 'Held until 08:00 JST (quiet hours 21:00–08:00)'],
        ['planned', 'Follow-up 3 · Consultation invitation', '8 Oct · 08:00 JST', 'Planned'],
        ['stop', 'No 4th follow-up', '', 'Limit is 3 follow-ups']
      ];
      return h`${advisorTop(P, o, 'nurture-timeline')}<div class="pp-page">${marker(o, 'nurture-timeline')}
        <div class="pp-headrow"><div><h1 class="pp-h1">Lead Management timeline</h1><p class="pp-lead">${l.name} · ${l.journey}</p></div><span class="pp-pill">${IN ? 'Contact window 09:00–21:00 IST' : 'Quiet hours 21:00–08:00 ' + tz}</span></div>
        <ol class="pp-timeline">${items.map(function (it) {
          return h`<li class="pp-tl" data-kind="${it[0]}"><span class="pp-tl__dot" aria-hidden="true">${icon(it[0] === 'sent' ? 'check' : it[0] === 'held' ? 'pause' : it[0] === 'stop' ? 'x' : 'clock', { size: 12 })}</span><div><span class="pp-tl__title">${it[1]}</span><span class="pp-tl__meta">${it[2] ? it[2] + ' · ' : ''}${it[3]}</span></div>${it[0] === 'held' ? h`<span class="pp-tag pp-tag--amber">Held</span>` : ''}</li>`;
        })}</ol></div>`;
    },
    handoff: function (P, o) {
      var l = leadOf(P, o);
      var done = o.state && o.state.handedOff === l.id;
      var dest = o.market === 'IN' ? 'Salesforce sales queue' : 'Salesforce advisor queue';
      return h`${advisorTop(P, o, 'lead-queue')}<div class="pp-page pp-page--narrow">${marker(o, 'handoff')}
        <div class="pp-card">${done ? h`<div class="pp-card--center"><span class="pp-done" aria-hidden="true">${icon('check', { size: 32 })}</span><h1 class="pp-h1">Sent to the ${dest}</h1><p class="pp-lead">${l.name} will appear in the queue within 5 minutes with all 8 summary fields. The decision is recorded with its rule and version.</p><div class="pp-row">${go('lead-queue', 'Back to my leads', 'pp-btn--secondary')}</div></div>`
          : h`<h1 class="pp-h1">Confirm handoff</h1><p class="pp-lead">${l.name} · priority score ${l.score}${l.consult ? ' · consultation request' : ''}</p>
            <ul class="pp-check"><li>${icon('check-circle', { size: 14 })}Consent checked (opted in)</li><li>${icon('check-circle', { size: 14 })}All 8 summary fields filled</li><li>${icon('check-circle', { size: 14 })}Destination: ${dest}</li></ul>
            <div class="pp-row">${go('lead-profile', 'Cancel', 'pp-btn--ghost')}<button type="button" class="pp-btn pp-btn--primary" data-action="pp-handoff" data-lead="${l.id}">Confirm handoff</button></div>`}</div></div>`;
    },
    'message-templates': function (P, o) {
      var list = P.templates || [];
      return h`${advisorTop(P, o, 'campaign-dashboard')}<div class="pp-page">${marker(o, 'message-templates')}
        <div class="pp-headrow"><div><h1 class="pp-h1">WhatsApp and SMS templates</h1><p class="pp-lead">One approved template per workflow, in English and Hindi. WhatsApp sends template messages only.</p></div><span class="pp-pill">${list.length} workflows</span></div>
        <div class="pp-tpls">${list.map(function (t) {
          return h`<section class="pp-card pp-tpl"><header class="pp-tpl__head"><h2 class="pp-h2">${t.workflow}</h2><span class="pp-tag${t.channel === 'WhatsApp' ? ' pp-tag--green' : ' pp-tag--blue'}">${t.channel}</span></header>
            <div class="pp-tpl__langs"><div class="pp-wa"><span class="pp-wa__title">${icon('chat', { size: 14 })}English</span><p class="pp-wa__bubble">${String(t.en).replace('{name}', 'Riya').replace('{city}', 'Pune')}</p></div>
            ${t.hi ? h`<div class="pp-wa"><span class="pp-wa__title">${icon('chat', { size: 14 })}हिन्दी</span><p class="pp-wa__bubble" lang="hi">${String(t.hi).replace('{name}', 'रिया').replace('{city}', 'पुणे')}</p></div>` : h`<div class="pp-wa pp-wa--missing"><span class="pp-wa__title">${icon('alert-circle', { size: 14 })}हिन्दी</span><p class="pp-muted">${t.hiNote || 'Not approved'} · placeholder wording until Compliance approves</p></div>`}</div></section>`;
        })}</div></div>`;
    },
    'campaign-dashboard': function (P, o) {
      var f = P.funnel || [];
      var max = f.length ? f[0][1] : 1;
      return h`${advisorTop(P, o, 'campaign-dashboard')}<div class="pp-page">${marker(o, 'campaign-dashboard')}
        <div class="pp-headrow"><div><h1 class="pp-h1">Campaign dashboard</h1><p class="pp-lead">Last 30 days · counts only, no personal data</p></div><span class="pp-pill">Sample data</span></div>
        <div class="pp-kpis">${[['Opt-in rate', Math.round(f[1][1] / f[0][1] * 100) + '%'], ['Handed off', String(f[4][1])], ['Unsubscribe rate', '0.9%']].map(function (k) { return h`<div class="pp-kpi"><span>${k[0]}</span><strong>${k[1]}</strong></div>`; })}</div>
        <section class="pp-card"><h2 class="pp-h2">Funnel</h2><ol class="pp-funnel">${f.map(function (s) {
          return h`<li><span class="pp-funnel__label">${s[0]}</span><span class="pp-funnel__bar"><span style="--w:${Math.max(4, Math.round(s[1] / max * 100))}%"></span></span><span class="pp-funnel__n">${s[1].toLocaleString('en-US')}</span></li>`;
        })}</ol></section></div>`;
    }
  };

  function screen(P, key, o) {
    o = o || {};
    var fn = SCREENS[key] || SCREENS.signup;
    return fn(P, o);
  }
  function render(el, P, o) { if (el) el.innerHTML = String(screen(P, (o && o.screen) || 'signup', o)); }

  /* SVG wireframe thumbnails (no app CSS needed). */
  function thumb(key, o) {
    o = o || {};
    var f = o.features || [];
    var s = '<rect x="0" y="0" width="160" height="100" rx="6" class="t-bg"/><rect x="0" y="0" width="160" height="14" rx="6" class="t-bar"/><rect x="6" y="5" width="6" height="5" class="t-ml"/><rect x="16" y="5" width="34" height="4" rx="2" class="t-line"/>';
    if (key === 'lead-queue') {
      for (var i = 0; i < 4; i++) {
        var y = 22 + i * 18;
        s += '<rect x="8" y="' + y + '" width="144" height="14" rx="3" class="t-card"/><circle cx="16" cy="' + (y + 7) + '" r="4" class="t-dot"/><rect x="24" y="' + (y + 4) + '" width="' + (60 - i * 6) + '" height="3" rx="1.5" class="t-text"/><rect x="24" y="' + (y + 9) + '" width="40" height="2" rx="1" class="t-line"/>';
        if (f.indexOf('queueByScore') !== -1) s += '<rect x="128" y="' + (y + 3) + '" width="18" height="8" rx="4" class="' + (i === 0 ? 't-hot' : 't-warm') + '"/>';
      }
    } else if (key === 'signup') {
      s += '<rect x="30" y="20" width="100" height="74" rx="4" class="t-card"/><rect x="38" y="27" width="56" height="5" rx="2" class="t-text"/>';
      for (var j = 0; j < 3; j++) s += '<rect x="38" y="' + (38 + j * 10) + '" width="84" height="6" rx="2" class="t-input"/>';
      s += '<rect x="38" y="70" width="6" height="6" rx="1" class="' + (f.indexOf('clearConsent') !== -1 ? 't-hot' : 't-input') + '"/><rect x="47" y="71" width="' + (f.indexOf('clearConsent') !== -1 ? 72 : 40) + '" height="3" rx="1.5" class="t-line"/><rect x="38" y="81" width="84" height="8" rx="3" class="t-btn"/>';
    } else if (key === 'campaign-dashboard') {
      [100, 76, 70, 18, 14].forEach(function (w, k) { s += '<rect x="12" y="' + (24 + k * 14) + '" width="' + (w * 1.3) + '" height="8" rx="2" class="t-btn"/>'; });
    } else {
      s += '<rect x="10" y="22" width="80" height="6" rx="2" class="t-text"/><rect x="10" y="34" width="66" height="58" rx="3" class="t-card"/><rect x="84" y="34" width="66" height="58" rx="3" class="t-card"/><rect x="16" y="42" width="50" height="3" rx="1.5" class="t-line"/><rect x="90" y="42" width="40" height="3" rx="1.5" class="t-line"/><rect x="92" y="80" width="50" height="7" rx="3" class="t-btn"/>';
    }
    return raw('<svg class="p-thumb" viewBox="0 0 160 100" role="img" aria-label="' + U.esc(o.label || 'Screen preview') + '">' + s + '</svg>');
  }

  W.prototype = { render: render, screen: screen, thumb: thumb, screens: function (P) { return (P && P.screens) || []; } };
})();
