import { mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve } from "node:path";
import { ESLint } from "eslint";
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
  const lint_errors = await normalizeVoidHandlers(payload.files, protectedPaths);
  process.stdout.write(JSON.stringify({ files: payload.files, lint_errors }));
}

async function normalizeVoidHandlers(files, protectedPaths) {
  const frontendPrefix = "frontend/";
  const frontend = files.filter((file) => file.path.startsWith(frontendPrefix));
  const sources = frontend.filter(
    (file) => file.path.startsWith("frontend/src/") && /\.tsx?$/.test(file.path),
  );
  if (!sources.length || !frontend.some((file) => file.path === "frontend/tsconfig.json")) return [];

  const directory = await mkdtemp(join(tmpdir(), "aiae-format-"));
  const originalDirectory = process.cwd();
  try {
    for (const file of frontend) {
      const path = resolve(directory, file.path.slice(frontendPrefix.length));
      const localPath = relative(directory, path);
      if (!localPath || localPath === ".." || localPath.startsWith("../")) {
        throw new Error(`Invalid frontend source path ${file.path}`);
      }
      await mkdir(dirname(path), { recursive: true });
      await writeFile(path, file.content);
    }
    await symlink("/opt/aiae-fullstack/node_modules", join(directory, "node_modules"), "dir");
    process.chdir(directory);
    const lint = new ESLint({
      overrideConfigFile: "/opt/aiae-fullstack/eslint.config.mjs",
      allowInlineConfig: false,
      fix: ({ ruleId }) => ruleId === "@typescript-eslint/no-confusing-void-expression",
    });
    const byPath = new Map(
      sources.map((file) => [resolve(directory, file.path.slice(frontendPrefix.length)), file]),
    );
    const diagnostics = [];
    for (const result of await lint.lintFiles([...byPath.keys()])) {
      const file = byPath.get(result.filePath);
      if (!file || protectedPaths.has(file.path)) continue;
      if (result.output) {
        file.content = await prettier.format(result.output, { filepath: file.path, printWidth: 88 });
      }
      for (const issue of result.messages) {
        if (issue.severity === 2 && diagnostics.length < 8) {
          diagnostics.push(`${file.path}:${issue.line}:${issue.column} ${issue.ruleId}: ${issue.message.slice(0, 250)}`);
        }
      }
    }
    return diagnostics;
  } finally {
    process.chdir(originalDirectory);
    await rm(directory, { recursive: true, force: true });
  }
}
