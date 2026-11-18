// Independent browser checks against the exported prototype or isolated real app.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { chromium } = require('/tmp/aiae-prototype-browser/node_modules/playwright');
const root = path.resolve(process.argv[2]);
const mode = process.argv[3] || 'prototype';
const password = 'Correct horse battery staple!';
const results = [], errors = [], requests = [];
async function command(args, input = '') {
  return new Promise((resolve, reject) => {
    const child = spawn('docker', args, { stdio: ['pipe', 'pipe', 'pipe'] });
    let out = '', err = '';
    child.stdout.on('data', value => out += value);
    child.stderr.on('data', value => err += value);
    child.on('error', reject);
    child.on('close', code => code ? reject(Error(err || out)) : resolve(out));
    child.stdin.end(input);
  });
}
const bridge = `import sys,json,io,base64,os
sys.path.insert(0,'/project');os.makedirs('/tmp/data',exist_ok=True)
from app import application
r=json.load(sys.stdin);body=base64.b64decode(r['body']);status=[];headers=[]
env={'REQUEST_METHOD':r['method'],'PATH_INFO':r['path'],'QUERY_STRING':r['query'],
'CONTENT_TYPE':r['contentType'],'CONTENT_LENGTH':str(len(body)),'SERVER_NAME':'auth.test',
'SERVER_PORT':'80','SERVER_PROTOCOL':'HTTP/1.1','wsgi.url_scheme':'http','wsgi.version':(1,0),
'wsgi.input':io.BytesIO(body),'wsgi.errors':sys.stderr,'wsgi.multithread':False,
'wsgi.multiprocess':False,'wsgi.run_once':False}
if r.get('authorization'):env['HTTP_AUTHORIZATION']=r['authorization']
def start(s,h,exc_info=None):status.append(int(s.split()[0]));headers.extend(h)
response=application(env,start)
try:payload=b''.join(response)
finally:
 if hasattr(response,'close'):response.close()
print('AUTH_HTTP='+json.dumps({'status':status[0],'headers':dict(headers),
'body':base64.b64encode(payload).decode()}))`;
async function check(name, fn) {
  try { await fn(); results.push({ name, passed: true }); }
  catch (error) { results.push({ name, passed: false, error: error.message }); }
}
async function click(view, name) {
  const candidates = view.getByRole('link', { name }).or(view.getByRole('button', { name }));
  for (const item of await candidates.all()) if (await item.isVisible()) return item.click();
  throw Error('No visible navigation/action matching ' + name);
}
(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(6000);
  page.on('pageerror', error => errors.push(error.message));
  const name = 'aiae-auth-browser-' + Date.now();
  let container = false, view = page;
  const email = 'browser.' + Date.now() + '@example.com';
  try {
    if (mode === 'application') {
      const metadata = fs.existsSync(path.join(root, 'build.json')) ? 'build.json' : 'preview-metadata.json';
      const bundle = JSON.parse(fs.readFileSync(path.join(root, metadata)));
      const imageId = bundle.checks?.at(-1)?.image_id || bundle.image_id;
      assert.ok(imageId?.startsWith('sha256:'), 'Use a pinned local image for browser QA');
      await command(['run', '-d', '--rm', '--name', name, '--network=none', '--read-only',
        '--memory=512m', '--pids-limit=64', '--cap-drop=ALL', '--security-opt=no-new-privileges',
        '--user=65534:65534', '--tmpfs=/tmp:rw,size=134217728', '--env=AIAE_DATA_DIR=/tmp/data',
        '--env=PYTHONDONTWRITEBYTECODE=1', '--mount', `type=bind,source=${root}/project,target=/project,readonly`,
        '--workdir=/project', imageId, 'python', '-c', 'import time;time.sleep(900)']);
      container = true;
      await page.route('http://auth.test/**', async route => {
        try {
          const request = route.request(), url = new URL(request.url());
          requests.push({ method: request.method(), path: url.pathname });
          const raw = await command(['exec', '-i', name, 'python', '-I', '-c', bridge], JSON.stringify({
            method: request.method(), path: url.pathname, query: url.search.slice(1),
            contentType: request.headers()['content-type'] || '',
            authorization: request.headers().authorization || '',
            body: (request.postDataBuffer() || Buffer.alloc(0)).toString('base64')
          }));
          const line = raw.split('\n').findLast(line => line.startsWith('AUTH_HTTP='));
          const response = JSON.parse(line.slice(10));
          delete response.headers['Content-Length']; delete response.headers['Transfer-Encoding'];
          await route.fulfill({ status: response.status, headers: response.headers,
            body: Buffer.from(response.body, 'base64') });
        } catch (error) { errors.push(error.message); await route.abort(); }
      });
      await page.goto('http://auth.test/signin');
    } else {
      page.on('request', request => { if (/^https?:/.test(request.url())) requests.push(request.url()); });
      await page.setContent('<iframe title="Prototype" sandbox="allow-scripts allow-forms" style="border:0;width:100%;height:95vh"></iframe>');
      await page.locator('iframe').evaluate((frame, html) => frame.srcdoc = html,
        fs.readFileSync(path.join(root, 'prototype.html'), 'utf8'));
      view = page.frameLocator('iframe');
    }
    await view.locator('body').waitFor();
    await check('Sign in has exactly two labeled, correctly typed inputs', async () => {
      assert.equal(await view.locator('input:visible').count(), 2);
      assert.equal(await view.getByLabel(/^email$/i).filter({ visible: true }).getAttribute('type'), 'email');
      assert.equal(await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).getAttribute('type'), 'password');
    });
    await check('No OTP, recovery, social login or unrelated feature controls', async () => {
      const controls = await view.locator('button:visible,a:visible,input:visible').allTextContents();
      assert.ok(!/\botp\b|forgot password|verify email|microsoft|google|github|dashboard|remember me/i.test(controls.join(' ')));
    });
    await check('Password-manager semantics and an accessible live status region exist', async () => {
      const emailInput = view.getByLabel(/^email$/i).filter({ visible: true });
      const passwordInput = view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true });
      assert.match(await emailInput.getAttribute('autocomplete') || '', /email|username/);
      assert.equal(await passwordInput.getAttribute('autocomplete'), 'current-password');
      assert.ok(await view.locator('[role=status],[role=alert],[aria-live]').count());
    });
    await page.screenshot({ path: path.join(root, mode + '-signin-desktop.png'), fullPage: true });
    await check('Navigation opens Sign up with only email and password', async () => {
      await click(view, /create account|sign up/i);
      assert.equal(await view.locator('input:visible').count(), 2);
      await view.getByLabel(/^email$/i).filter({ visible: true }).fill(email);
      await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).fill(password);
    });
    await page.screenshot({ path: path.join(root, mode + '-signup-desktop.png'), fullPage: true });
    await check('Sign up completes and exposes success feedback', async () => {
      if (mode === 'application') {
        const button = await view.getByRole('button', { name: /^create account$|^sign up$/i }).elementHandle();
        let heldRoute;
        let observed;
        const requestHeld = new Promise(resolve => observed = resolve);
        await page.route('http://auth.test/api/auth/signup', route => {
          heldRoute = route;
          observed();
        }, { times: 1 });
        await button.click();
        try {
          await Promise.race([requestHeld, new Promise((_, reject) => setTimeout(() => reject(Error('No real signup request')), 5000))]);
          await check('Submit is disabled while a real signup request remains pending', async () => {
            assert.equal(await button.evaluate(element => element.disabled), true);
          });
        } finally {
          if (heldRoute) await heldRoute.fallback();
        }
      } else await click(view, /^create account$|^sign up$/i);
      await view.getByText(/account (?:successfully )?created|created successfully|successfully registered/i).filter({ visible: true }).first().waitFor();
      assert.match(await view.locator('body').innerText(), /success|created|registered|account ready/i);
    });
    await check('Sign in authenticates the newly created account', async () => {
      await click(view, /sign in$|go to sign in|back to sign in/i);
      await view.getByLabel(/^email$/i).filter({ visible: true }).fill(email);
      await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).fill(password);
      await click(view, /^sign in$/i);
      await view.getByRole('button', { name: /sign out|log out/i }).waitFor();
      assert.match(await view.locator('body').innerText(), /signed in|welcome|authenticated/i);
      assert.ok((await view.locator('body').innerText()).includes(email));
      if (mode === 'application') {
        assert.ok(requests.some(item => item.path === '/api/auth/signin' && item.method === 'POST'));
        assert.ok(requests.some(item => item.path === '/api/auth/me'));
      }
      await page.screenshot({ path: path.join(root, mode + '-authenticated.png'), fullPage: true });
    });
    await check('Sign out returns to the sign-in form', async () => {
      await click(view, /sign out|log out/i);
      assert.equal(await view.locator('input:visible').count(), 2);
    });
    if (mode === 'application') {
      await check('Wrong credentials retain email and expose an accessible error', async () => {
        await view.getByLabel(/^email$/i).filter({ visible: true }).fill(email);
        await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).fill('Wrong password value!');
        await click(view, /^sign in$/i);
        await view.getByRole('button', { name: /^sign in$/i }).waitFor();
        assert.equal(await view.getByLabel(/^email$/i).filter({ visible: true }).inputValue(), email);
        assert.match(await view.locator('body').innerText(), /invalid|incorrect|failed/i);
      });
      await check('Keyboard submission works and browser reload requires sign in again', async () => {
        await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).fill(password);
        await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).press('Enter');
        await view.getByRole('button', { name: /sign out|log out/i }).waitFor();
        assert.match(await view.locator('body').innerText(), /signed in|welcome|authenticated/i);
        await page.reload();
        assert.equal(await view.locator('input:visible').count(), 2);
      });
      await check('Network failure leaves a usable form with an error message', async () => {
        await page.route('http://auth.test/api/auth/signin', route => route.abort(), { times: 1 });
        await view.getByLabel(/^email$/i).filter({ visible: true }).fill(email);
        await view.getByLabel(/^password(?:\s|$)/i).filter({ visible: true }).fill(password);
        await click(view, /^sign in$/i);
        await view.getByRole('button', { name: /^sign in$/i }).waitFor();
        assert.match(await view.locator('body').innerText(), /network|try again|unable|connection|failed/i);
        assert.equal(await view.getByRole('button', { name: /^sign in$/i }).isDisabled(), false);
      });
    }
    await check('Mobile layout has no horizontal overflow', async () => {
      await page.setViewportSize({ width: 360, height: 800 });
      assert.equal(await view.locator('body').evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
    });
    await page.screenshot({ path: path.join(root, mode + '-mobile.png'), fullPage: true });
    await check('No page errors or prototype network activity', async () => {
      assert.deepEqual(errors, []);
      if (mode === 'prototype') assert.deepEqual(requests, []);
    });
    if (mode === 'application') {
      await check('No JWT persisted in browser storage or URLs', async () => {
        assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
        assert.ok(!/eyJ[A-Za-z0-9_-]+\./.test(page.url()));
      });
    }
    fs.writeFileSync(path.join(root, mode + '-browser.json'), JSON.stringify({
      mode, results, errors, requests, passed: results.every(item => item.passed)
    }, null, 2));
    console.log(JSON.stringify(results, null, 2));
    if (results.some(item => !item.passed)) process.exitCode = 1;
  } finally {
    if (container) await command(['rm', '-f', name]);
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
