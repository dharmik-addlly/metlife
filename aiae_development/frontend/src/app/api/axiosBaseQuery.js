import axios from "axios";
import axiosClient from "./axiosClient";

export const axiosBaseQuery = async (
  {
    url,
    method = "GET",
    data,
    params,
    headers,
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
      signal: api.signal,
    });

    return {
      data: response.data,
    };
  } catch (error) {
    if (axios.isAxiosError(error)) {
      return {
        error: {
          status: error.response?.status ?? "NETWORK_ERROR",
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