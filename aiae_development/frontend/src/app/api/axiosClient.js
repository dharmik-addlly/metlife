import axios from "axios";
import { canReplayAgentRun } from "./agentRunReplay";
import { installWorkflowFeedback } from "../../features/notifications/workflowFeedback";
import { isSignedOut, rememberSignedOut } from "../../features/auth/sessionHint";

function apiBaseURL() {
  const configured = import.meta.env.VITE_API_BASE_URL || "/api/v1";
  if (!import.meta.env.DEV || !/^https?:\/\//.test(configured)) return configured;

  const url = new URL(configured);
  const loopback = new Set(["localhost", "127.0.0.1"]);
  if (loopback.has(url.hostname) && loopback.has(window.location.hostname)) {
    // Local ports can differ, but the browser session needs a common site.
    url.hostname = window.location.hostname;
  }
  return url.href.replace(/\/$/, "");
}

const axiosClient = axios.create({
  baseURL: apiBaseURL(),
  timeout: 30000,
  withCredentials: true,
  headers: {
    Accept: "application/json",
  },
});

const sessionRoute = /\/auth\/(login|logout|refresh)\/?$/;
let authEpoch = 0;
let refreshVersion = 0;
let refreshJob;

axiosClient.interceptors.request.use((config) => {
  const action = config.url?.split(/[?#]/)[0].match(sessionRoute)?.[1];
  if (action === "login" || action === "logout") authEpoch += 1;
  if ((config.aiaeRetried || config.aiaeRunReplayed) && config.aiaeAuthEpoch !== authEpoch) {
    throw new axios.CanceledError("The sign-in session changed.");
  }
  config.aiaeAuthEpoch = authEpoch;
  config.aiaeRefreshVersion = refreshVersion;
  return config;
});

axiosClient.interceptors.response.use((response) => {
  const action = response.config.url?.split(/[?#]/)[0].match(sessionRoute)?.[1];
  if (response.config.aiaeAuthEpoch === authEpoch) {
    if (action === "logout") rememberSignedOut(true);
    if (action === "login" || action === "refresh") rememberSignedOut(false);
  }
  return response;
}, async (error) => {
  const config = error.config;
  if (canReplayAgentRun(error, authEpoch) && !isSignedOut()) {
    // Keep the exact serialized body and key if the server committed before disconnect.
    return axiosClient.request({ ...config, aiaeRunReplayed: true });
  }
  const action = config?.url?.split(/[?#]/)[0].match(sessionRoute)?.[1];
  if (error.response?.status === 401 && action === "refresh" && config.aiaeAuthEpoch === authEpoch) {
    rememberSignedOut(true);
  }
  if (
    error.response?.status !== 401 || !config || config.aiaeRetried ||
    isSignedOut() ||
    config.withCredentials === false || config.headers?.has?.("Authorization") ||
    sessionRoute.test(config.url?.split(/[?#]/)[0] ?? "")
  ) throw error;

  const epoch = config.aiaeAuthEpoch;
  if (epoch !== authEpoch) throw new axios.CanceledError("The sign-in session changed.");
  if (config.aiaeRefreshVersion === refreshVersion) {
    if (refreshJob?.epoch !== epoch) {
      const job = { epoch };
      refreshJob = job;
      job.promise = axiosClient.post("/auth/refresh").then(() => {
        if (epoch === authEpoch) refreshVersion += 1;
      }).finally(() => {
        if (refreshJob === job) refreshJob = undefined;
      });
    }
    try {
      await refreshJob.promise;
    } catch (refreshError) {
      if (epoch !== authEpoch) throw new axios.CanceledError("The sign-in session changed.");
      throw refreshError;
    }
  }
  if (epoch !== authEpoch) throw new axios.CanceledError("The sign-in session changed.");
  return axiosClient.request({ ...config, aiaeRetried: true });
});

installWorkflowFeedback(axiosClient);

export default axiosClient;
