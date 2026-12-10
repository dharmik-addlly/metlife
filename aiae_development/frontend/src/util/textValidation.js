export const MAX_FREE_TEXT_LENGTH = 2000;
export const MAX_TITLE_LENGTH = 240;

export function textError(value, label, { required = true, max = MAX_FREE_TEXT_LENGTH } = {}) {
  const text = String(value ?? "");
  if (required && !text.trim()) return `${label} is required.`;
  if (text.length > max) return `${label} must be ${max.toLocaleString("en-US")} characters or fewer.`;
  return "";
}

export function emailError(value) {
  const email = value.trim();
  if (!email) return "Enter an email address.";
  if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return "Enter a valid email address.";
  return "";
}

export function passwordError(value) {
  if (!value.trim()) return "Enter a password.";
  if (value.length < 8 || value.length > 128) return "Password must be 8–128 characters.";
  return "";
}
