import { useEffect, useState } from "react";

/** 73 seconds reads as 1:13, which is how a clock on the wall would say it. */
export function formatElapsed(seconds) {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Seconds since this run appeared, ticking once a second. */
export function useElapsed() {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  return seconds;
}
