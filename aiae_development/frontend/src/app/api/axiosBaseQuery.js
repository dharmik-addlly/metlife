import axios from "axios";
import axiosClient from "./axiosClient";
import { clearAuth } from "../../features/auth/authSlice";

export const axiosBaseQuery = async (
  {
    url,
    method = "GET",
    data,
    params,
    headers,
    timeout,
    toastContext,
  },
  api
) => {
  try {
    const response = await axiosClient({
      url,
      method,
      data,
      params,
      headers,
      timeout,
      toastContext,
      signal: api.signal,
    });

    return {
      data: response.data,
    };
  } catch (error) {
    if (axios.isAxiosError(error)) {
      const status = error.response?.status ?? "NETWORK_ERROR";
      if (status === 401) {
        api.dispatch(clearAuth());
      }
      return {
        error: {
          status,
          data: error.response?.data ?? {
            message: error.message,
          },
        },
      };
    }

    return {
      error: {
        status: "UNKNOWN_ERROR",
        data: {
          message: "An unexpected error occurred.",
        },
      },
    };
  }
};
