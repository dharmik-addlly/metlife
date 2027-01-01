import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { lifecycleModules, lifecycleSections } from "../../src/Components/System/Lifecycle/navigation.js";
import { lifecycleViews } from "../../src/Components/System/Lifecycle/Shared/stages.js";

const sourceRoot = fileURLToPath(new URL("../../src/", import.meta.url));
const lifecycleRoot = join(sourceRoot, "Components/System/Lifecycle");
const stages = [
  ["Requirements", [
    ["context/inputs", "Inputs", null],
    ["context/clarification", "ClarificationQuestions", null],
    ["context/package", "ContextReview", "context_package"],
    ["requirements/review", "BusinessRequirements", "requirement_baseline"],
  ]],
  ["Design", [
    ["data/sources", "DataSources", "data_source_catalog"],
    ["data/mapping", "FieldMapping", "data_mapping_feasibility"],
    ["data/flow", "DataFlow", "data_flow_design"],
    ["data/model", "ERDiagram", "entity_relationship_design"],
    ["design/architecture", "Architecture", "architecture_design"],
  ]],
  ["Validation", [
    ["cases/cases", "TestCases", "test_case_baseline"],
    ["interactive-prototype/prototype", "InteractivePrototype", "html_prototype"],
    ["synthetic-data/data", "SyntheticTestData", "synthetic_dataset"],
  ]],
  ["Build", [
    ["plan/plan", "ImplementationPlan", "implementation_plan"],
    ["build/tasks", "CodeBuild", "build_candidate"],
  ]],
  ["Handover", [
    ["test/final", "ApplicationTesting", "final_test_report"],
    ["test/handover", "Handover", "final_test_report"],
  ]],
];

function filesUnder(folder) {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const file = join(folder, entry.name);
    return entry.isDirectory() ? filesUnder(file) : [file];
  });
}

function localImports(code) {
  const patterns = [
    /^\s*import\s*["']([^"']+)["']/gm,
    /^\s*(?:import|export)\s+(?:(?!;)[\s\S])*?\bfrom\s*["']([^"']+)["']/gm,
    /\bimport\s*\(\s*["']([^"']+)["']\s*\)/g,
  ];
  return [...new Set(patterns.flatMap((pattern) =>
    [...code.matchAll(pattern)].map((match) => match[1]).filter((value) => value.startsWith("."))))];
}

function resolveLocalImport(file, specifier) {
  const base = resolve(dirname(file), specifier);
  return [base, `${base}.js`, `${base}.jsx`, `${base}.css`, join(base, "index.js"), join(base, "index.jsx")]
    .find((candidate) => existsSync(candidate) && statSync(candidate).isFile());
}

test("the five module folders preserve the sidebar section order", () => {
  assert.deepEqual(lifecycleSections.map(({ label }) => label), stages.map(([folder]) => folder));
});

for (const [folder, entries] of stages) {
  test(`${folder}: every stage has its PascalCase file and original route contract`, () => {
    const section = lifecycleSections.find(({ label }) => label === folder);
    assert.deepEqual(section.steps.map(({ path }) => path), entries.map(([route]) => route));
    for (const [route, component, kind] of entries) {
      const file = join(lifecycleRoot, folder, `${component}.jsx`);
      assert.ok(existsSync(file), `Missing stage component: ${relative(sourceRoot, file)}`);
      const [moduleId, viewId] = route.split("/");
      assert.ok(lifecycleModules.find(({ id }) => id === moduleId)?.views.some(({ id }) => id === viewId),
        `Route is absent from lifecycleModules: ${route}`);
      if (kind) assert.equal(lifecycleViews[route]?.kind, kind, `Artifact contract changed: ${route}`);
    }
  });
}

test("all lifecycle component filenames use PascalCase without spaces", () => {
  for (const file of filesUnder(lifecycleRoot).filter((file) => file.endsWith(".jsx"))) {
    assert.match(relative(dirname(file), file), /^[A-Z][A-Za-z0-9]*\.jsx$/);
  }
});

test("lifecycle static imports and lazy chunks resolve after the folder moves", () => {
  for (const file of filesUnder(lifecycleRoot).filter((file) => /\.jsx?$/.test(file))) {
    for (const specifier of localImports(readFileSync(file, "utf8"))) {
      assert.ok(resolveLocalImport(file, specifier),
        `${relative(sourceRoot, file)} imports a missing local file: ${specifier}`);
    }
  }
});

test("lifecycle stylesheet imports resolve inside the central CSS folder", () => {
  const files = filesUnder(lifecycleRoot);
  assert.deepEqual(files.filter((file) => file.endsWith(".css")), []);
  for (const file of files.filter((file) => /\.jsx?$/.test(file))) {
    for (const specifier of localImports(readFileSync(file, "utf8")).filter((value) => value.endsWith(".css"))) {
      const stylesheet = resolveLocalImport(file, specifier);
      assert.ok(stylesheet, `Missing stylesheet: ${specifier}`);
      assert.equal(dirname(stylesheet), join(sourceRoot, "assets/css"));
    }
  }
});
