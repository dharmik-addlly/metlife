// Only this POST is guaranteed to return the original submission for a repeated key.
export function canReplayAgentRun({ config, response, code }, authEpoch) {
  if (!config || config.aiaeRunReplayed || config.signal?.aborted ||
      config.aiaeAuthEpoch !== authEpoch || config.withCredentials === false ||
      config.headers?.has?.("Authorization")) return false;
  if (config.method !== "post" || !/^\/systems\/[^/?#]+\/agent-runs$/.test(config.url) ||
      !config.headers?.get?.("Idempotency-Key")?.trim()) return false;
  if (!response) return ["ERR_NETWORK", "ECONNABORTED", "ETIMEDOUT"].includes(code);
  return [502, 503, 504].includes(response.status) && response.headers?.["retry-after"] == null;
}
