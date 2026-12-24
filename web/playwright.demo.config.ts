import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

const ORIGEM = "http://127.0.0.1:3101";

/** O site de `web/out/` num servidor só de arquivos: sem API nem o servidor do Next.js, como na Vercel. */
export default defineConfig({
  ...base,
  testDir: "e2e-demo",
  use: { ...base.use, baseURL: ORIGEM },
  webServer: {
    command: "node e2e-demo/servidor.mjs",
    url: ORIGEM,
    reuseExistingServer: false,
  },
});
