export function unwrapApi(payload) {
  if (payload && typeof payload === "object" && "success" in payload && "data" in payload) {
    return payload.data;
  }
  return payload;
}

export function getErrorMessage(error, fallback = "Request failed") {
  const data = error?.data;
  if (typeof data?.message === "string" && data.message) return data.message;
  if (typeof data?.detail === "string" && data.detail) return data.detail;
  if (Array.isArray(data?.detail)) {
    const msg = data.detail.map((x) => x?.msg).filter(Boolean).join("; ");
    if (msg) return msg;
  }
  if (typeof error?.message === "string" && error.message) return error.message;
  return fallback;
}

export function getCurrentUserLabel(user) {
  if (!user) return "User";
  return user.name || user.full_name || user.email || user.username || "User";
}

export function getCurrentUserInitials(user) {
  const label = getCurrentUserLabel(user).trim();
  if (!label) return "U";
  const parts = label.split(/[\s.@_-]+/).filter(Boolean);
  const first = parts[0]?.[0] || "U";
  const second = parts.length > 1 ? parts[parts.length - 1]?.[0] : parts[0]?.[1] || "";
  return `${first}${second}`.toUpperCase();
}
