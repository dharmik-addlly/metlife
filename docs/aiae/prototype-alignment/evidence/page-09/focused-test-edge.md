# Focused Context regression after repository baseline changes

On 16 November 2026, `node --test dev/context-clarifications.test.js` passed **3/3 tests** after the Page09 shared components/model changes. A disposable invocation-only preload selected installed Edge and changed the existing smoke runner's 700 ms wait to 2000 ms. The preload was deleted afterward; no shared smoke helper or test source was edited.

Run from `D:\Addlly\MetLife\metlife\metlife-lead-nurture-aiae` in PowerShell:

```powershell
$taskPreload = Join-Path $env:TEMP 'aiae-page09-focused-preload.cjs'
@'
const fs = require('node:fs');
const cp = require('node:child_process');
const exists = fs.existsSync;
fs.existsSync = function (path) { return String(path).toLowerCase() === 'c:/program files/google/chrome/application/chrome.exe' ? false : exists.apply(this, arguments); };
const spawn = cp.spawn;
cp.spawn = function (file, args, options) {
  if (/msedge\.exe$/i.test(String(file))) return spawn.call(this, file, args.concat('--no-sandbox', '--disable-gpu'), Object.assign({}, options, { windowsHide: true }));
  return spawn.apply(this, arguments);
};
const spawnSync = cp.spawnSync;
cp.spawnSync = function (file, args, options) {
  if (Array.isArray(args) && args[0] === 'dev/smoke.js') {
    args = args.slice();
    const wait = args.indexOf('--wait');
    if (wait >= 0 && args[wait + 1] === '700') args[wait + 1] = '2000';
  }
  return spawnSync.call(this, file, args, options);
};
'@ | Set-Content -LiteralPath $taskPreload -Encoding utf8
$env:NODE_OPTIONS = '--require=' + $taskPreload
node --test dev/context-clarifications.test.js
$taskExit = $LASTEXITCODE
Remove-Item -LiteralPath $taskPreload
exit $taskExit
```

TAP: **3 tests, 3 pass, 0 fail, exit code 0**. The test covers the clarification form, submission to Understanding, and saved answer review/edit. Page09 baseline behavior has separate independent browser verification. Changed JavaScript syntax checks passed, `node dev/check.js` reported **0 errors and 0 warnings**, and `git diff --check` reported no whitespace errors.
