import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Locator, type Page, type Route } from "@playwright/test";
import type { Filtros, Modelo, RespostaBusca, Resultado } from "@/lib/api";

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

/** Resposta de /buscar com os metadados que a API devolveria a este pedido. */
export function respostaAo(
  rota: Route,
  resultados: Resultado[],
  latencia_ms = 87.4,
): RespostaBusca {
  const pedido = new URL(rota.request().url()).searchParams;
  const modo = pedido.get("modo") as RespostaBusca["modo"];
  return {
    consulta: pedido.get("q") ?? "",
    modo,
    modelo: modo === "lexical" ? null : (pedido.get("modelo") ?? "bge-m3"),
    rerank: pedido.get("rerank") === "true",
    k: Number(pedido.get("k") ?? 10),
    latencia_ms,
    resultados,
  };
}

/** Os pares de rótulo e valor de uma lista de descrição, na ordem. */
export const pares = (lista: Locator) =>
  lista
    .locator("div")
    .evaluateAll((divs) => divs.map((d) => [...d.children].map((filho) => filho.textContent)));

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

/** O botão que abre e recolhe os filtros. Só aparece em tela estreita. */
export const botaoFiltros = (page: Page) => page.getByRole("button", { name: "Filtros", exact: true });

/** A mensagem de erro de um campo, pelo id que o descreve: o HTML em volta do controle pode mudar. */
const mensagemDe = async (page: Page, campo: Locator) =>
  page.locator(`[id="${await campo.getAttribute("id")}-erro"]`);

/** Confere o erro no campo: estado, descrição acessível, borda e mensagem visível. */
export async function conferirErroNoCampo(campo: Locator, mensagem: string) {
  await expect(campo).toHaveAttribute("aria-invalid", "true");
  await expect(campo).toHaveAccessibleDescription(new RegExp(`${mensagem}$`));
  await expect(campo).toHaveCSS("border-color", "rgb(163, 18, 47)");
  const visivel = await mensagemDe(campo.page(), campo);
  await expect(visivel).toHaveText(mensagem);
  await expect(visivel).toBeVisible();
}

/** Tab até `alvo`, com o foco visível. */
export async function tab(page: Page, alvo: Locator) {
  // Fora do Linux, o WebKit faz como o Safari sem "Pressionar Tab para destacar cada item": pula os
  // links. Lá o foco vai direto ao link, e a ordem dos outros campos continua conferida com Tab.
  const pulaLinks =
    process.platform !== "linux" && page.context().browser()?.browserType().name() === "webkit";
  if (pulaLinks && (await alvo.getAttribute("href"))) await alvo.focus();
  else await page.keyboard.press("Tab");
  await expect(alvo).toBeFocused();
  await expect(alvo).toHaveCSS("outline-style", "solid");
  await expect(alvo).toHaveCSS("outline-width", "3px");
  const naNavegacao = await alvo.evaluate((e) => e.closest("nav") !== null);
  await expect(alvo).toHaveCSS(
    "outline-color",
    naNavegacao ? "rgb(255, 255, 255)" : "rgb(42, 61, 181)",
  );
}

/** Envia com `enviar`, recebe o 422 antes do próximo quadro e confere que o erro fica na tela. */
export async function conferirErroAntesDoQuadro(
  page: Page,
  campo: Locator,
  enviar: () => Promise<void>,
) {
  await page.setViewportSize({ width: 375, height: 500 });
  await page.evaluate(() => {
    const original = window.requestAnimationFrame;
    window.requestAnimationFrame = (f) => window.setTimeout(() => original(f), 300);
  });
  await enviar();
  await expect(campo).toBeFocused();
  await expect(campo).toHaveAttribute("aria-invalid", "true");
  // Este quadro é pedido depois do da página, então só chega depois dele.
  await page.evaluate(() => new Promise((ok) => requestAnimationFrame(ok)));
  // Do campo, basta uma parte: ao focar um textarea, o WebKit só garante a linha do cursor.
  await expect(campo).toBeInViewport();
  await expect(await mensagemDe(page, campo)).toBeInViewport({ ratio: 1 });
}

export async function conferirAcessibilidade(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
}
