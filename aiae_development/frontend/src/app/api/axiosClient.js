import axios from "axios";

const axiosClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
  timeout: 30000,
  withCredentials: true,
  headers: {
    Accept: "application/json",
  },
});

// Runs before every API request
axiosClient.interceptors.request.use(
  (config) => {
    // Future:
    // Add authentication headers or request IDs here.

    return config;
  },
  (error) => Promise.reject(error)
);

// Runs after every API response
axiosClient.interceptors.response.use(
  (response) => response,
  (error) => {
    // Future:
    // Handle expired sessions, logging, etc.
    // Do not swallow the error.

    return Promise.reject(error);
  }
);

export default axiosClient;