const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');

test('Japan is the fresh default while saved systems and explicit market links remain available', () => {
  const expression = `(() => {
    const A = window.AIAE;
    if (new URL(location.href).searchParams.has('seedOldSession')) {
      A.store.commit('Simulate an old saved session', state => {
        state.session.workspaceId = 'ws-in-digital-marketing';
        state.session.signedIn = true;
        state.systems['jp-seminar'].page01SavedMarker = true;
      });
      return { seeded: true };
    }
    return {
      workspace: A.ctx().session.workspaceId,
      user: A.ctx().session.userId,
      hero: A.HERO_ID,
      savedSystem: !!A.store.get().systems['jp-seminar'].page01SavedMarker,
      page: A.ctx().pageKey
    };
  })()`;
  const smokePath = path.join(__dirname, 'smoke.js');
  const edgePath = path.join(__dirname, `.smoke-edge-${process.pid}.js`);
  const edgeBinary = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
  const useEdge = process.platform === 'win32' && fs.existsSync(edgeBinary);
  if (useEdge) {
    const edgeSmoke = fs.readFileSync(smokePath, 'utf8')
      .replace('const browserPath = CANDIDATES.find(p => fs.existsSync(p));', `const browserPath = '${edgeBinary}';`)
      .replace("'--allow-file-access-from-files',", "'--allow-file-access-from-files', '--no-sandbox', '--disable-gpu',");
    fs.writeFileSync(edgePath, edgeSmoke);
  }
  let run;
  try { run = spawnSync(process.execPath, [path.join('dev', path.basename(useEdge ? edgePath : smokePath)), '--port', '9337', '--wait', '800', '--fresh', '--eval', expression,
    'systems.html?u=1',
    'systems.html?seedOldSession=1',
    'systems.html',
    'systems.html?u=1&ws=ws-jp-digital-sales',
    'systems.html?u=1&ws=ws-in-digital-marketing',
    'system.html?u=1&sys=jp-newsletter&at=context.questions'
  ], { cwd: path.resolve(__dirname, '..'), encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 }); }
  finally { if (useEdge) fs.rmSync(edgePath, { force: true }); }
  assert.equal(run.status, 0, run.stdout + run.stderr);
  const reports = JSON.parse(run.stdout);
  assert.equal(reports[0].eval.workspace, 'ws-jp-digital-sales', JSON.stringify(reports[0]));
  assert.equal(reports[0].eval.user, 'u-aiko');
  assert.equal(reports[0].eval.hero, 'jp-newsletter');
  assert.equal(reports[1].eval.seeded, true);
  assert.deepEqual(reports.slice(2).map(r => r.eval.workspace), [
    'ws-in-digital-marketing', 'ws-jp-digital-sales', 'ws-in-digital-marketing', 'ws-jp-digital-sales'
  ]);
  assert.ok(reports.slice(2).every(r => r.eval.savedSystem));
  assert.equal(reports[5].eval.page, 'system');
});
