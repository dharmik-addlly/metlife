import { buildCandidateWorkspace, buildPlan, codeReview } from "../../../data/mockData";

export const buildTasksFor = (system) => buildPlan.tasks.map((task) => ({
  ...task,
  title: task.id === "T-02" ? "Load the approved ER-based test dataset" : task.id === "T-08" && system.marketCode === "JP" ? "Approved Japanese and English email templates" : task.title,
}));

// Local preview artifacts. Keep mock code and timing out of the page component.
const samples = {
  "T-01": ["db/", "schema.sql", "CREATE TABLE leads (\n  lead_id VARCHAR(64) PRIMARY KEY,\n  email VARCHAR(255),\n  opt_in BOOLEAN NOT NULL DEFAULT FALSE,\n  created_at TIMESTAMP NOT NULL\n);\n"],
  "T-02": ["scripts/", "load_test_data.py", 'def sample_leads(count=50):\n    return [\n        {"lead_id": f"sample_{i}", "email": f"lead{i}@example.test", "opt_in": True}\n        for i in range(1, count + 1)\n    ]\n'],
  "T-12": ["src/audit/", "decision_log.py", 'def record_decision(store, lead_id, decision, rule, version):\n    return store.append({\n        "lead_id": lead_id,\n        "decision": decision,\n        "rule": rule,\n        "version": version,\n    })\n'],
  "T-14": ["scripts/", "package_candidate.py", 'def package_candidate(files, checks):\n    if not checks or not all(check["status"] == "passed" for check in checks):\n        raise ValueError("Complete all task checks before packaging")\n    return {"files": files, "checks": checks, "status": "ready_for_review"}\n'],
};
const relatedFiles = {
  "T-04": ["lead_capture.py"],
  "T-07": ["contact_window.py"],
  "T-10": ["LeadQueue.tsx"],
  "T-13": ["test_consent_and_window.py"],
};

function filesForTask(task) {
  const paths = buildCandidateWorkspace.files
    .filter((file) => file.taskIds.includes(task.id))
    .map((file) => file.path.split("/").at(-1));
  const names = [...paths, ...(relatedFiles[task.id] ?? [])];
  const files = codeReview.files.filter((file) => names.includes(file.name));
  if (files.length) return files;
  if (task.id === "T-11") return codeReview.files;
  const [dir, name, after] = samples[task.id] ?? ["build/tasks/", `${task.id.toLowerCase()}.json`, `${JSON.stringify({ id: task.id, title: task.title, requirements: task.reqs, dependencies: task.deps }, null, 2)}\n`];
  return [{ id: `simulation-${task.id}`, dir, name, status: "A", before: "", after }];
}

// Integration seam: replace these two methods with the build API. runTask returns
// { status, checks: [{ id, name, status, message }], files } and accepts cancellation.
export const buildService = {
  getFiles(tasks, taskId) {
    if (taskId) {
      const task = tasks.find((item) => item.id === taskId);
      return task ? filesForTask(task) : [];
    }
    return [...new Map(tasks.flatMap(filesForTask).map((file) => [file.id, file])).values()];
  },
  async runTask(task, { signal }) {
    await new Promise((resolve, reject) => {
      signal.throwIfAborted();
      const cancel = () => {
        clearTimeout(timer);
        reject(new DOMException("Simulation stopped", "AbortError"));
      };
      const timer = setTimeout(() => {
        signal.removeEventListener("abort", cancel);
        resolve();
      }, 900);
      signal.addEventListener("abort", cancel, { once: true });
    });
    return {
      status: "completed",
      files: filesForTask(task),
      checks: [
        { id: "code", name: "Code prepared", status: "passed", message: "Sample code prepared for this task." },
        { id: "requirements", name: "Requirement links", status: "passed", message: `Sample review covers ${(task.reqs ?? []).join(", ") || "the implementation plan"}.` },
        { id: "acceptance", name: "Task acceptance", status: "passed", message: "Simulated acceptance result; no application tests were executed." },
      ],
    };
  },
};
