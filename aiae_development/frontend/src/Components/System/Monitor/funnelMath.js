/** Figures for a funnel, shared by the pages that draw one. */

export const fmtN = (value) => {
  try {
    return Number(value).toLocaleString("en-IN");
  } catch {
    return String(value);
  }
};

export const signed = (value) =>
  value === null ? "—" : `${value >= 0 ? "+" : "−"}${Math.abs(value)}%`;

export const changePercent = (stage) =>
  stage.previous === null || stage.previous === 0
    ? null
    : Math.round(((stage.value - stage.previous) / stage.previous) * 100);

/** How much of the step before reaches each step, and which step loses most. */
export function funnelMetrics(stages) {
  const conversions = stages.map((stage, index) => {
    if (!index) return null;
    const before = stages[index - 1].value;
    return before ? Math.round((stage.value / before) * 100) : 0;
  });

  let worstIndex = -1;
  let worstValue = 101;
  conversions.forEach((value, index) => {
    if (value !== null && value < worstValue) {
      worstValue = value;
      worstIndex = index;
    }
  });

  return { conversions, worstIndex };
}
