import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page, type Route } from "@playwright/test";
import type { Filtros, Modelo } from "@/lib/api";

export const API = "http://localhost:8000";

export const FILTROS: Filtros = {
  areas: ["Contrato Administrativo", "Licitação"],
  temas: ["Dispensa", "Execução & Medição"],
  ano_min: 2003,
  ano_max: 2024,
};
export const MODELOS: Modelo[] = [
  { slug: "e5-base", exige_chave: false, disponivel: true },
  { slug: "bge-m3", exige_chave: false, disponivel: true },
  { slug: "jina", exige_chave: true, disponivel: false },
];

/** Toda requisição para fora da própria página que nenhum `page.route` do teste atendeu o reprova. */
export const test = base.extend({
  page: async ({ page, baseURL }, usar) => {
    const semIntercepcao: string[] = [];
    await page.route("**/*", async (rota) => {
      const url = rota.request().url();
      if (new URL(url).origin === baseURL) return rota.continue();
      semIntercepcao.push(url);
      await rota.abort();
    });
    await usar(page);
    expect(semIntercepcao, "requisições sem interceptação").toEqual([]);
  },
});
export { expect };

export const json = (rota: Route, corpo: unknown, status = 200) =>
  rota.fulfill({ status, json: corpo, headers: { "access-control-allow-origin": "*" } });

/** Intercepta /filtros e /modelos, abre a página e espera as duas respostas: ela já está hidratada. */
export async function abrir(
  page: Page,
  caminho: string,
  { filtros = FILTROS, modelos = MODELOS }: { filtros?: Filtros; modelos?: Modelo[] } = {},
) {
  await page.route(`${API}/filtros`, (rota) => json(rota, filtros));
  await page.route(`${API}/modelos`, (rota) => json(rota, modelos));
  await page.goto(caminho);
  await expect(page.getByLabel("Área").locator("option")).toHaveCount(filtros.areas.length + 1);
}

export async function conferirAcessibilidade(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
}
