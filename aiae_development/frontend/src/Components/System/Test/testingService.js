// Replace this adapter with the final-regression API when execution is available.
// Every local result remains explicitly a simulation, separate from business UAT.
export const testingService = {
  async run(tasks, { signal }) {
    await new Promise((resolve, reject) => {
      signal.throwIfAborted();
      const cancel = () => { clearTimeout(timer); reject(new DOMException("Run cancelled", "AbortError")); };
      const timer = setTimeout(() => { signal.removeEventListener("abort", cancel); resolve(); }, 1200);
      signal.addEventListener("abort", cancel, { once: true });
    });
    return tasks.map((task, index) => ({ id: `REG-${String(index + 1).padStart(3, "0")}`, taskId: task.id, taskTitle: task.title, reqs: task.reqs ?? [], name: `${task.title} · final regression`, status: "passed", message: "Simulated final-regression outcome for the current sample build. Application tests, production CI and business UAT were not executed." }));
  },
};
