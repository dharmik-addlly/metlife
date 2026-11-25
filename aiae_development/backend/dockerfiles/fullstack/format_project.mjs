import prettier from 'prettier';
let input='';
for await (const chunk of process.stdin) input+=chunk;
const payload=JSON.parse(input);
const protectedPaths=new Set(payload.protected_paths);
for (const file of payload.files) {
  if (protectedPaths.has(file.path) || !/\.(tsx?|jsx?|mjs|cjs|json|css|html|md)$/.test(file.path)) continue;
  file.content=await prettier.format(file.content,{filepath:file.path,printWidth:88});
}
process.stdout.write(JSON.stringify({files:payload.files}));
