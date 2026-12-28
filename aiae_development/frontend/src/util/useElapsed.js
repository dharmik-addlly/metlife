/** 73 seconds reads as 1:13, which is how a clock on the wall would say it. */
export function formatElapsed(seconds) {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}
