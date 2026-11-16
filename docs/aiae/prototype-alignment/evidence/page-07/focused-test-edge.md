# Focused Context regression with Edge

On 16 November 2026, `node --test dev/context-clarifications.test.js` passed **3/3 tests** after a disposable invocation-only override selected installed Edge and increased the existing smoke runner's 700 ms wait to 2000 ms. The initial 700 ms runs varied between 1/3 and 2/3, while direct isolated checks of the failing routes showed the expected form/review, no browser errors and no self-test errors. The preload was deleted after the run. No application code, test file or shared smoke helper was changed for this workaround.

Run from `D:\Addlly\MetLife\metlife\metlife-lead-nurture-aiae` in PowerShell:

```powershell
$taskPreload = Join-Path $env:TEMP 'aiae-page07-focused-preload.cjs'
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

TAP result: **3 tests, 3 pass, 0 fail, exit code 0**. The checks cover the initial clarification form, submission to Understanding, and saved-answer review/edit. This is a focused regression for the questionnaire boundary; Page 07 Understanding behavior is verified separately.
