/**
 * Which way a run of numbers is heading: the average of its last few points
 * against its first few, so one noisy end point does not decide it. Flat means
 * within one percent.
 */
export function trendDirection(points = []) {
  const clean = points.filter((value) => typeof value === "number");
  if (clean.length < 2) return "flat";

  const span = Math.min(3, Math.floor(clean.length / 2));
  const mean = (list) => list.reduce((sum, value) => sum + value, 0) / list.length;
  const before = mean(clean.slice(0, span));
  const after = mean(clean.slice(-span));
  const scale = Math.max(Math.abs(before), Math.abs(after)) || 1;

  if (Math.abs(after - before) / scale < 0.01) return "flat";
  return after > before ? "up" : "down";
}
