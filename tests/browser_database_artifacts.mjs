import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { createServer as createNetServer } from 'node:net';
import { tmpdir } from 'node:os';
import { basename, extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const chromePath = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const screenshotDir = process.env.AIAE_SCREENSHOT_DIR;
const pages = {
  schema: '03_aiae_database_schema.html',
  er: '04_aiae_database_er_diagram.html',
  blob: '05_aiae_blob_storage_architecture.html'
};
const viewports = [[1440, 1000], [1024, 768], [768, 900], [390, 844], [320, 700]];

if (!existsSync(chromePath)) {
  console.log('SKIP: Chrome not found; set CHROME_PATH to run browser QA.');
  process.exit(0);
}
if (screenshotDir) mkdirSync(screenshotDir, { recursive: true });

const documents = new Map(Object.values(pages).map(file => [file, readFileSync(join(root, file))]));
const listen = server => new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', () => resolve(server.address().port));
});
const close = server => new Promise(resolve => server.close(resolve));
const reservePort = async () => {
  const server = createNetServer();
  const port = await listen(server);
  await close(server);
  return port;
};
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

const webServer = createServer((request, response) => {
  const file = basename(new URL(request.url, 'http://localhost').pathname);
  if (documents.has(file) && extname(file) === '.html') {
    response.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    response.end(documents.get(file));
    return;
  }
  response.writeHead(404);
  response.end('Not found');
});

const webPort = await listen(webServer);
const debugPort = await reservePort();
const profile = mkdtempSync(join(tmpdir(), 'aiae-database-chrome-'));
const chrome = spawn(chromePath, [
  '--headless=new',
  `--remote-debugging-port=${debugPort}`,
  `--user-data-dir=${profile}`,
  '--no-first-run',
  '--disable-gpu',
  'about:blank'
], { stdio: 'ignore' });

let ws;
try {
  let targets;
  for (let attempt = 0; attempt < 100; attempt += 1) {
    try {
      targets = await (await fetch(`http://127.0.0.1:${debugPort}/json`)).json();
      break;
    } catch {
      await sleep(100);
    }
  }
  const target = targets?.find(item => item.type === 'page');
  assert(target?.webSocketDebuggerUrl, 'Chrome page target not found');
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let id = 0;
  const pending = new Map();
  const exceptions = [];
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const request = pending.get(message.id);
      pending.delete(message.id);
      message.error ? request.reject(new Error(message.error.message)) : request.resolve(message.result);
    }
    if (message.method === 'Runtime.exceptionThrown') {
      exceptions.push(message.params.exceptionDetails.exception?.description || message.params.exceptionDetails.text);
    }
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const callId = ++id;
    pending.set(callId, { resolve, reject });
    ws.send(JSON.stringify({ id: callId, method, params }));
  });
  const evaluate = async expression => {
    const response = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (response.exceptionDetails) throw new Error(response.exceptionDetails.exception?.description || response.exceptionDetails.text);
    return response.result.value;
  };
  const load = async (file, width, height, query = '') => {
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width <= 500 });
    await send('Page.navigate', { url: `http://127.0.0.1:${webPort}/${file}${query}` });
    await sleep(450);
  };
  const capture = async name => {
    if (!screenshotDir) return;
    const result = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    writeFileSync(join(screenshotDir, name), Buffer.from(result.data, 'base64'));
  };
  const geometry = () => evaluate(`(() => {
    const controls = [...document.querySelectorAll('button, input, a')].filter(element => {
      const style = getComputedStyle(element);
      return style.display !== 'none' && style.visibility !== 'hidden' && element.getBoundingClientRect().width > 0;
    });
    const clippedInteractiveLabels = controls.filter(element => {
      const style = getComputedStyle(element);
      if (style.overflowX === 'auto' || style.overflowY === 'auto') return false;
      const box = element.getBoundingClientRect();
      const childClipped = [...element.children].filter(child => {
        const childStyle = getComputedStyle(child);
        const childBox = child.getBoundingClientRect();
        return childStyle.display !== 'none' && childStyle.visibility !== 'hidden' && childBox.width > 0 && childBox.height > 0;
      }).some(child => {
        const childBox = child.getBoundingClientRect();
        return childBox.left < box.left - 2 || childBox.right > box.right + 2 || childBox.top < box.top - 2 || childBox.bottom > box.bottom + 2;
      });
      if (element.classList.contains('flow-step')) return childClipped;
      return childClipped || element.scrollWidth > element.clientWidth + 2 || element.scrollHeight > element.clientHeight + 2;
    }).map(element => ({
      id: element.dataset.table || element.dataset.entity || element.dataset.storageNode || element.id || element.textContent.trim().slice(0, 40),
      client: [element.clientWidth, element.clientHeight],
      scroll: [element.scrollWidth, element.scrollHeight]
    }));
    return {
      overflow: document.documentElement.scrollWidth > innerWidth,
      clippedInteractiveLabels,
      bodyHeight: document.body.getBoundingClientRect().height,
      title: document.title
    };
  })()`);

  await send('Page.enable');
  await send('Runtime.enable');

  for (const [pageName, file] of Object.entries(pages)) {
    for (const [width, height] of viewports) {
      await load(file, width, height);
      const result = await geometry();
      assert.equal(result.overflow, false, `${pageName} overflows at ${width}px`);
      assert.deepEqual(result.clippedInteractiveLabels, [], `${pageName} clips controls at ${width}px`);
      assert(result.bodyHeight > 300, `${pageName} rendered nonblank at ${width}px`);
      if (width === 1440) await capture(`${pageName}-desktop.png`);
      if (width === 390) await capture(`${pageName}-mobile.png`);
    }
  }

  await load(pages.schema, 1440, 1000);
  const schemaContracts = await evaluate(`(async () => {
    const failures = [];
    const buttons = [...document.querySelectorAll('[data-table]')];
    for (const button of buttons) {
      button.click();
      await new Promise(resolve => setTimeout(resolve, 0));
      if (!document.getElementById('table-modal').open || !document.getElementById('ddl-output')?.textContent.includes('CREATE TABLE')) failures.push(button.dataset.table);
      document.querySelector('#table-modal .modal-close').click();
    }
    document.getElementById('schema-search').value = 'password';
    document.getElementById('schema-search').dispatchEvent(new Event('input', { bubbles: true }));
    const visibleSearch = [...document.querySelectorAll('[data-table]:not([hidden])')].map(item => item.dataset.table);
    document.getElementById('schema-search').value = '';
    document.getElementById('schema-search').dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('[data-domain="monitoring"]').click();
    const visibleDomains = [...document.querySelectorAll('[data-domain-section]:not([hidden])')].map(item => item.dataset.domainSection);
    document.querySelector('[data-domain="all"]').click();
    return { count: buttons.length, failures, visibleSearch, visibleDomains };
  })()`);
  assert.equal(schemaContracts.count, 57);
  assert.deepEqual(schemaContracts.failures, []);
  assert(schemaContracts.visibleSearch.includes('passwords'));
  assert.deepEqual(schemaContracts.visibleDomains, ['monitoring']);

  await load(pages.schema, 390, 844, '?table=file_versions');
  await capture('schema-mobile-modal.png');
  const schemaDeepLink = await evaluate(`(() => {
    const before = { open: document.getElementById('table-modal').open, title: document.getElementById('modal-title').textContent };
    document.querySelector('#table-modal .modal-close').click();
    return { ...before, after: new URL(location.href).searchParams.get('table') };
  })()`);
  assert.deepEqual(schemaDeepLink, { open: true, title: 'file_versions', after: null });
  await load(pages.schema, 390, 844, '?table=unknown_table');
  assert.equal(await evaluate(`document.getElementById('table-modal').open`), false);

  await load(pages.er, 1440, 1000);
  const erContracts = await evaluate(`(async () => {
    const failures = [];
    const buttons = [...document.querySelectorAll('[data-entity]')];
    for (const button of buttons) {
      button.click();
      await new Promise(resolve => setTimeout(resolve, 0));
      if (!document.getElementById('entity-modal').open) failures.push(button.dataset.entity);
      document.querySelector('#entity-modal .modal-close').click();
    }
    const fieldRows = document.querySelectorAll('[data-field]').length;
    const expectedFields = schemaModel.tables.reduce((total, table) => total + table.fields.length, 0);
    document.getElementById('er-search').value = 'checksum';
    document.getElementById('er-search').dispatchEvent(new Event('input', { bubbles: true }));
    const searchMatches = [...document.querySelectorAll('[data-entity]:not(.dimmed)')].map(card => card.dataset.entity);
    document.getElementById('er-search').value = '';
    document.getElementById('er-search').dispatchEvent(new Event('input', { bubbles: true }));
    const beforeZoom = document.getElementById('zoom-value').textContent;
    document.getElementById('zoom-in').click();
    const afterZoom = document.getElementById('zoom-value').textContent;
    document.getElementById('zoom-reset').click();
    await new Promise(resolve => requestAnimationFrame(() => resolve()));
    const connected = new Set([...document.querySelectorAll('#relationship-layer [data-from]')].flatMap(path => [path.dataset.from, path.dataset.to]));
    const disconnected = [...entityById.values()].filter(entity => !entity.root && !connected.has(entity.id)).map(entity => entity.id);
    return { count: buttons.length, failures, fieldRows, expectedFields, searchMatches, zoomChanged: beforeZoom !== afterZoom, disconnected, paths: document.querySelectorAll('#relationship-layer path').length };
  })()`);
  assert.equal(erContracts.count, 57);
  assert.deepEqual(erContracts.failures, []);
  assert.equal(erContracts.fieldRows, erContracts.expectedFields);
  assert(erContracts.searchMatches.includes('file_versions'));
  assert.equal(erContracts.zoomChanged, true);
  assert.deepEqual(erContracts.disconnected, []);
  assert(erContracts.paths > 40, 'ER renders the connected relationship graph');

  await load(pages.er, 390, 844, '?entity=releases');
  await capture('er-mobile-modal.png');
  const erDeepLink = await evaluate(`(() => {
    const before = { open: document.getElementById('entity-modal').open, title: document.getElementById('entity-title').textContent, fields: document.querySelectorAll('#entity-body tbody tr').length, expectedFields: schemaTableByName.get('releases').fields.length };
    document.querySelector('#entity-modal .modal-close').click();
    return { ...before, after: new URL(location.href).searchParams.get('entity') };
  })()`);
  assert.equal(erDeepLink.open, true);
  assert.equal(erDeepLink.title, 'releases');
  assert.equal(erDeepLink.fields, erDeepLink.expectedFields);
  assert.equal(erDeepLink.after, null);
  await load(pages.er, 390, 844, '?entity=unknown_entity');
  assert.equal(await evaluate(`document.getElementById('entity-modal').open`), false);

  await load(pages.blob, 1440, 1000);
  const blobContracts = await evaluate(`(async () => {
    const flowCounts = {};
    const failures = [];
    for (const tab of document.querySelectorAll('[data-flow]')) {
      tab.click();
      flowCounts[tab.dataset.flow] = document.querySelectorAll('#flow-steps [data-storage-node]').length;
    }
    for (const id of storageNodeById.keys()) {
      openStorageNode(id);
      await new Promise(resolve => setTimeout(resolve, 0));
      if (!document.getElementById('storage-modal').open) failures.push(id);
      document.querySelector('#storage-modal .modal-close').click();
    }
    return { containers: document.querySelectorAll('#container-grid .container').length, flows: [...document.querySelectorAll('[data-flow]')].map(item => item.dataset.flow), flowCounts, failures };
  })()`);
  assert.equal(blobContracts.containers, 4);
  assert.deepEqual(blobContracts.flows, ['upload', 'retrieval', 'evidence', 'deletion']);
  assert(Object.values(blobContracts.flowCounts).every(count => count >= 5));
  assert.deepEqual(blobContracts.failures, []);

  await load(pages.blob, 320, 700);
  const pathFit = await evaluate(`[...document.querySelectorAll('.container code')].filter(code => code.scrollWidth > code.clientWidth + 2).map(code => code.textContent)`);
  assert.deepEqual(pathFit, []);
  await load(pages.blob, 390, 844, '?node=project-content&flow=retrieval');
  await capture('blob-mobile-modal.png');
  const blobDeepLink = await evaluate(`(() => {
    const before = { open: document.getElementById('storage-modal').open, title: document.getElementById('storage-title').textContent, flow: document.querySelector('[data-flow][aria-selected="true"]').dataset.flow };
    document.querySelector('#storage-modal .modal-close').click();
    return { ...before, after: new URL(location.href).searchParams.get('node') };
  })()`);
  assert.deepEqual(blobDeepLink, { open: true, title: 'project-content', flow: 'retrieval', after: null });
  await load(pages.blob, 390, 844, '?node=unknown_node');
  assert.equal(await evaluate(`document.getElementById('storage-modal').open`), false);

  for (const [pageName, file] of Object.entries(pages)) {
    await load(file, 1024, 768);
    const modalContract = pageName === 'schema'
      ? { trigger: '[data-table]', modal: 'table-modal', param: 'table' }
      : pageName === 'er'
        ? { trigger: '[data-entity]', modal: 'entity-modal', param: 'entity' }
        : { trigger: '[data-storage-node]', modal: 'storage-modal', param: 'node' };
    const interaction = await evaluate(`(async () => {
      document.querySelector('${modalContract.trigger}').click();
      const modal = document.getElementById('${modalContract.modal}');
      const opened = modal.open;
      modal.querySelector('.modal-close').focus();
      modal.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }));
      const focusInside = modal.contains(document.activeElement);
      modal.dispatchEvent(new Event('cancel', { bubbles: false, cancelable: true }));
      return { opened, focusInside, closed: !modal.open, param: new URL(location.href).searchParams.get('${modalContract.param}') };
    })()`);
    assert.deepEqual(interaction, { opened: true, focusInside: true, closed: true, param: null }, `${pageName} modal keyboard behavior`);

    if (pageName === 'schema') await evaluate(`filterTables('', 'monitoring')`);
    await send('Emulation.setEmulatedMedia', { media: 'print' });
    const printContract = await evaluate(`(() => ({
      hiddenDomains: [...document.querySelectorAll('.domain-section')].filter(section => getComputedStyle(section).display === 'none').length,
      visibleSections: [...document.querySelectorAll('main > section, .domain-section, #graph-canvas')].filter(section => getComputedStyle(section).display !== 'none').length
    }))()`);
    if (pageName !== 'blob') assert.equal(printContract.hiddenDomains, 0, `${pageName} prints all domains`);
    assert(printContract.visibleSections >= 1, `${pageName} print sections remain visible`);
    await send('Emulation.setEmulatedMedia', { media: 'screen' });
  }

  assert.deepEqual(exceptions, [], 'No runtime exceptions were reported');
  console.log('Browser QA passed: 3 artifacts, 5 viewports, all nodes/modals, deep links, print, and 0 runtime exceptions.');
} finally {
  ws?.close();
  const chromeStopped = new Promise(resolve => chrome.once('exit', resolve));
  chrome.kill('SIGTERM');
  await Promise.race([chromeStopped, sleep(2000)]);
  await close(webServer);
  rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
}
