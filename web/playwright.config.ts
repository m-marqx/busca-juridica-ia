import { defineConfig } from "@playwright/test";

const ORIGEM = "http://127.0.0.1:3100";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  reporter: "list",
  use: { baseURL: ORIGEM, browserName: "chromium", locale: "pt-BR" },
  webServer: {
    command: "npm run start -- -H 127.0.0.1 -p 3100",
    url: ORIGEM,
    reuseExistingServer: false,
    env: { NEXT_TELEMETRY_DISABLED: "1" },
  },
});
