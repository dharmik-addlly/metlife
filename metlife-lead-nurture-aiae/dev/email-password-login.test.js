const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');

function smoke(expression, pages, port) {
  const run = spawnSync(process.execPath, [
    'dev/smoke.js', '--fresh', '--port', String(port), '--wait', '650',
    '--eval', expression, ...pages
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', timeout: 60000, maxBuffer: 8 * 1024 * 1024 });
  assert.equal(run.status, 0, run.stdout + run.stderr);
  return JSON.parse(run.stdout);
}

test('email/password login validates credentials, selects identities and signs out without saving passwords', () => {
  const reports = smoke(`(async () => {
    AIAE.store.commit('Prepare sign-in check', state => { state.session.signedIn = false; state.session.signedOut = false; });
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const routes = [];
    AIAE.nav.go = (page, params) => routes.push({page, params});
    const form = () => document.querySelector('form[data-form="p-index-login"]');
    const initial = {
      email: form().elements.email.type,
      password: form().elements.password.type,
      required: form().elements.email.required && form().elements.password.required,
      autocomplete: [form().elements.email.autocomplete, form().elements.password.autocomplete],
      sso: /SSO|single sign-on/i.test(document.querySelector('#app').textContent),
      bypass: !!document.querySelector('[data-action="p-index-account"], [data-action="p-index-sso"]')
    };
    const submit = (email, password) => {
      form().elements.email.value = email;
      form().elements.password.value = password;
      form().requestSubmit();
    };
    submit('', '');
    const emptyBlocked = !AIAE.store.get().session.signedIn && routes.length === 0;
    submit('bad-email', 'Demo123!');
    const malformedBlocked = !AIAE.store.get().session.signedIn && routes.length === 0;
    submit('aiko.tanaka@example.com', 'wrong-password');
    const wrongBlocked = !AIAE.store.get().session.signedIn && routes.length === 0;
    const error = document.querySelector('#p-index-login-error');
    const errorVisible = !error.hidden && getComputedStyle(error).display !== 'none';
    const errorText = error.textContent;
    const passwordCleared = form().elements.password.value === '';
    submit('unknown@example.com', 'Demo123!');
    const unknownBlocked = !AIAE.store.get().session.signedIn && routes.length === 0;
    submit('AIKO.TANAKA@EXAMPLE.COM', 'Demo123!');
    const busy = !!document.querySelector('[role="status"]') && !form();
    await wait(1400);
    const standard = {...AIAE.store.get().session};
    AIAE.runAction('p-index-signout');
    await wait(60);
    const signedOut = !AIAE.store.get().session.signedIn && !!form();
    submit('ishaan.verma@example.com', 'Demo123!');
    await wait(1400);
    const admin = {...AIAE.store.get().session};
    const destination = new URL(AIAE.nav.href('systems', {ws: admin.workspaceId}), location.href);
    const leavesPreview = !AIAE.preview && !destination.searchParams.has('preview') && !destination.searchParams.has('tour');
    const savedAdmin = JSON.parse(localStorage.getItem(AIAE.store.key)).session.userId;
    AIAE.runAction('p-index-signout');
    await wait(60);
    submit('akira.watanabe@example.com', 'Demo123!');
    await wait(1400);
    const market = {...AIAE.store.get().session};
    const passwordsStored = /Demo123!|wrong-password/.test(JSON.stringify(AIAE.store.get()) + JSON.stringify(localStorage) + window.name);
    return {initial, emptyBlocked, malformedBlocked, wrongBlocked, unknownBlocked,
      errorVisible, errorText, passwordCleared, busy, standard: {signedIn: standard.signedIn, userId: standard.userId},
      signedOut, admin: {signedIn: admin.signedIn, userId: admin.userId},
      market: {signedIn:market.signedIn,userId:market.userId}, routes, passwordsStored, leavesPreview, savedAdmin};
  })()`, ['index.html?coach=0',
    'index.html?view=sign-in&firstrun=1&tsys=jp-newsletter&tour=0&coach=0',
    'index.html?view=sign-in&tour=0&preview=1&freeze=1&coach=0'], 9571);
  for (const report of reports) {
    assert.deepEqual(report.errors, []);
    const result = report.eval;
    assert.deepEqual(result.initial, {email: 'email', password: 'password', required: true,
      autocomplete: ['username', 'current-password'], sso: false, bypass: false});
    for (const key of ['emptyBlocked', 'malformedBlocked', 'wrongBlocked', 'unknownBlocked', 'errorVisible', 'passwordCleared', 'busy', 'signedOut']) {
      assert.equal(result[key], true, key);
    }
    assert.match(result.errorText, /Invalid email or password/);
    assert.deepEqual(result.standard, {signedIn: true, userId: 'u-aiko'});
    assert.deepEqual(result.admin, {signedIn: true, userId: 'p-admin'});
    assert.deepEqual(result.market, {signedIn:true,userId:'p-jp-admin'});
    assert.deepEqual(result.routes.map(route => route.page), ['systems', 'systems', 'systems']);
    assert.deepEqual(result.routes.map(route=>route.params.ws),['ws-jp-digital-sales','all','ws-jp-digital-sales']);
    assert.equal(result.passwordsStored, false);
    assert.equal(result.leavesPreview, true);
    assert.equal(result.savedAdmin, 'p-admin');
  }
});

test('login states and tour resolve their controls to the email/password form', () => {
  const reports = smoke(`(() => ({
    form: !!document.querySelector('form[data-form="p-index-login"]'),
    tour: !!document.querySelector('[data-tour="login-form"]'),
    sso: /SSO|single sign-on/i.test(document.querySelector('#app').textContent),
    retry: !!document.querySelector('[data-action="p-index-retry"]')
  }))()`, ['index.html?sim=expired', 'index.html?sim=error', 'index.html?sim=not-provisioned',
    'index.html?sim=redirecting', 'index.html?tour=2&demo=1'], 9572);
  for (const report of reports) {
    assert.deepEqual(report.errors, []);
    assert.equal(report.eval.sso, false);
  }
  assert.equal(reports[0].eval.retry, true);
  assert.equal(reports[1].eval.retry, true);
  assert.equal(reports[2].eval.form, false);
  assert.equal(reports[3].eval.form, false);
  assert.equal(reports[4].eval.tour, true);
});
