export interface AppEnvConfig {
  appName: string;
  apiBaseUrl: string;
}

export const envConfig: AppEnvConfig = {
  appName: import.meta.env.VITE_APP_NAME || "RK-NEURAL OS",
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, ""),
};
