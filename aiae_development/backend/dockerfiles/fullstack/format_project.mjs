import prettier from "prettier";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const payload = JSON.parse(input);
const protectedPaths = new Set(payload.protected_paths);
const failures = [];

for (const file of payload.files) {
  if (protectedPaths.has(file.path) || !/\.(tsx?|jsx?|mjs|cjs|json|css|html|md)$/.test(file.path)) continue;
  try {
    file.content = await prettier.format(file.content, { filepath: file.path, printWidth: 88 });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    failures.push(file.path + ": " + message.split("\n")[0].slice(0, 200));
  }
}
if (failures.length) {
  process.stderr.write(failures.slice(0, 5).join("\n") + "\n");
  process.exitCode = 1;
} else {
  process.stdout.write(JSON.stringify({ files: payload.files }));
}
