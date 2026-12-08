import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Lets something play its leaving animation before it is removed.
 *
 * `closing` goes true the moment a close is asked for, so the component can set
 * data-closing and let CSS play it back; `onClose` is called once that has had
 * time to finish. Asking twice does nothing.
 */
export function useExit(onClose, ms = 200) {
  const [closing, setClosing] = useState(false);
  const timer = useRef(null);

  const requestClose = useCallback(() => {
    if (timer.current) return;
    if (ms === 0) { onClose(); return; }
    setClosing(true);
    timer.current = setTimeout(onClose, ms);
  }, [onClose, ms]);

  useEffect(() => () => clearTimeout(timer.current), []);

  return [closing, requestClose];
}
