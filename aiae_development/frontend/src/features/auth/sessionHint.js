const SIGNED_OUT_KEY = "aiae.auth.signed-out";
let signedOut = false;

/** A logout hint, never authentication proof; credentials remain in HttpOnly cookies. */
export function isSignedOut() {
  try {
    const stored = localStorage.getItem(SIGNED_OUT_KEY);
    return stored === null ? signedOut : stored === "true";
  } catch {
    return signedOut;
  }
}

export function rememberSignedOut(value) {
  signedOut = value;
  try {
    localStorage.setItem(SIGNED_OUT_KEY, String(value));
  } catch {
    // Signing in and out still works when browser storage is unavailable.
  }
}
