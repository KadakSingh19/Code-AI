import axios, { AxiosInstance, AxiosRequestConfig } from "axios";

export class NetworkManager {
  private readonly client: AxiosInstance;

  constructor(baseURL: string) {
    this.client = axios.create({
      baseURL,
      timeout: 60_000,
      headers: { "Content-Type": "application/json" },
    });

    this.client.interceptors.response.use(
      (response) => response,
      (error) => {
        const message =
          error.response?.data?.detail ||
          error.response?.data?.error ||
          error.message ||
          "Network request failed";
        return Promise.reject(new Error(message));
      },
    );
  }

  get<T>(url: string, config?: AxiosRequestConfig) {
    return this.client.get<T>(url, config);
  }

  post<TResponse, TRequest = unknown>(
    url: string,
    body: TRequest,
    config?: AxiosRequestConfig,
  ) {
    return this.client.post<TResponse>(url, body, config);
  }
}

export const ingestionNetwork = new NetworkManager(
  import.meta.env.VITE_INGEST_URL || "http://127.0.0.1:8000",
);

export const queryNetwork = new NetworkManager(
  import.meta.env.VITE_QUERY_URL || "http://127.0.0.1:8002",
);
