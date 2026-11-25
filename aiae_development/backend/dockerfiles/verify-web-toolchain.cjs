// Check operator-provisioned tooling; never download a missing package.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const root = '/opt/web-toolchains/node_modules';
const packages = [
  'typescript', 'react', 'react-dom', 'vite', 'next',
  '@types/react', '@types/react-dom', '@types/node',
];
const versions = {};
for (const name of packages) {
  const manifest = JSON.parse(fs.readFileSync(path.join(root, name, 'package.json')));
  versions[name] = manifest.version;
}
assert.equal(versions.react, versions['react-dom'], 'React and React DOM must match.');
assert.equal(process.platform, 'linux', 'Provision Linux toolchains.');
// Require the actual platform binary, not just the Next.js package metadata.
require(path.join(root, `@next/swc-linux-${process.arch}-gnu`));
const compiler = path.join(root, 'typescript', 'bin', 'tsc');
execFileSync(process.execPath, [compiler, '--version'], { stdio: 'inherit' });
console.log(JSON.stringify({ node: process.version, arch: process.arch, versions }));
