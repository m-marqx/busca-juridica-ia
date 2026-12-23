import { defineConfig } from "@playwright/test";

// E2E_URL testa um servidor que já está no ar, como o contêiner `web`, no lugar do `npm start`.
const { E2E_URL } = process.env;
const ORIGEM = E2E_URL ?? "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  use: { baseURL: ORIGEM, locale: "pt-BR" },
  projects: (["chromium", "firefox", "webkit"] as const).map((browserName) => ({
    name: browserName,
    use: { browserName },
  })),
  webServer: E2E_URL
    ? undefined
    : {
        command: "npm start",
        url: ORIGEM,
        reuseExistingServer: false,
        env: { NEXT_TELEMETRY_DISABLED: "1", HOSTNAME: "127.0.0.1", PORT: "3100" },
      },
});
