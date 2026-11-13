# Focused Context conversation test with Edge

On 13 November 2026, `node --test dev/context-clarifications.test.js` passed **3/3 subtests** in the original `metlife-lead-nurture-aiae` prototype. The test's `dev/smoke.js` launcher selected installed Chrome first in this environment and returned empty stdout; the unmodified test then failed while parsing that output. A disposable `NODE_OPTIONS` preload selected installed Edge and supplied the startup flags used by the independent browser checks. The preload was deleted after the run. No prototype source or shared smoke helper was changed for this workaround.

Run from `D:\Addlly\MetLife\metlife\metlife-lead-nurture-aiae` in PowerShell:

```powershell
$taskPreload = Join-Path $env:TEMP 'aiae-edge-test-preload.cjs'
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
'@ | Set-Content -LiteralPath $taskPreload -Encoding utf8
$env:NODE_OPTIONS = '--require=' + $taskPreload
node --test dev/context-clarifications.test.js
$taskExit = $LASTEXITCODE
Remove-Item -LiteralPath $taskPreload
exit $taskExit
```

Result: all three subtests passed — initial clarification form, submission to Understanding, and saved-answer review/edit. TAP summary: **3 tests, 3 pass, 0 fail; exit code 0**. This invocation uses a temporary local preload only; the test and launcher remain unchanged.
