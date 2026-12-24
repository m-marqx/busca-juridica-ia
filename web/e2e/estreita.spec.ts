import type { Page, Route } from "@playwright/test";
import type { Resultado } from "@/lib/api";
import {
  abrir,
  API,
  botaoFiltros,
  conferirAcessibilidade,
  conferirErroAntesDoQuadro,
  conferirErroNoCampo,
  expect,
  FILTROS,
  json,
  respostaAo,
  tab,
  test,
} from "./api";

const acordao = (documento_id: string, posicao: number, score: number): Resultado => ({
  posicao,
  documento_id,
  numacordao: documento_id,
  anoacordao: 2021,
  area: "Licitação",
  tema: "Dispensa",
  subtema: null,
  enunciado: `Texto fictício do acórdão ${documento_id}.`,
  score,
});
const DENSA = [acordao("801", 1, 0.7123), acordao("902", 2, 0.65)];
const LEXICAL = [acordao("902", 1, 0.0991), acordao("801", 2, 0.04)];
const respostaDaBusca = (rota: Route) =>
  new URL(rota.request().url()).searchParams.get("modo") === "lexical"
    ? respostaAo(rota, LEXICAL, 12.3)
    : respostaAo(rota, DENSA, 87.4);
const respostaDaPergunta = () => ({
  pergunta: "geradores",
  resposta: "Vale o orçamento [1, 9][1].",
  citacoes: [{ n: 1, documento_id: "801", numacordao: "801", anoacordao: 2021 }],
  documentos: [{ ...acordao("801", 1, 0), id: "801", excerto: "Trecho fictício do voto." }],
  recusou: false,
  sem_citacao: false,
  citacoes_invalidas: 1,
  modelo_llm: "provedor/modelo:free",
  uso: {},
});

const semRolagemHorizontal = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
const botao = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const ativos = (page: Page) => page.locator("#filtros-ativos");
const FILTRAVEIS = ["Área", "Tema", "Ano inicial", "Ano final"];

/** As duas rotas têm os mesmos filtros: cada caso vale para ambas. */
const ROTAS = [
  {
    caminho: "/",
    principal: "Consulta",
    enviar: "Buscar",
    url: `${API}/buscar?*`,
    origem: "query",
    sucesso: respostaDaBusca as (rota: Route) => unknown,
    pedido: (rota: Route) => {
      const { q, area, tema, ano_de, ano_ate } = Object.fromEntries(
        new URL(rota.request().url()).searchParams,
      );
      return { texto: q, area, tema, ano_de, ano_ate };
    },
  },
  {
    caminho: "/perguntar",
    principal: "Pergunta",
    enviar: "Perguntar",
    url: `${API}/perguntar`,
    origem: "body",
    sucesso: respostaDaPergunta as (rota: Route) => unknown,
    pedido: (rota: Route) => {
      const { pergunta, area, tema, ano_de, ano_ate } = rota.request().postDataJSON();
      const texto = (ano?: number | string) => (ano === undefined ? undefined : String(ano));
      return { texto: pergunta, area, tema, ano_de: texto(ano_de), ano_ate: texto(ano_ate) };
    },
  },
];

for (const { caminho, principal, enviar, url, origem, sucesso, pedido } of ROTAS) {
  test.describe(caminho, () => {
    test("em 390 × 844, o campo e o envio cabem inteiros na abertura", async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 844 });
      await abrir(page, caminho);
      const inteiros = [page.getByLabel(principal), botao(page, enviar), botaoFiltros(page)];
      if (caminho === "/")
        inteiros.push(
          page.getByLabel("Modo"),
          page.getByLabel("Modelo"),
          page.getByLabel("Reordenar com rerank"),
          page.getByRole("button", { name: /^Usar exemplo/ }),
        );
      else inteiros.push(page.getByText(/provedor externo de LLM.*sigilosos\.$/));
      for (const parte of inteiros) await expect(parte).toBeInViewport({ ratio: 1 });
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      await expect(ativos(page)).toHaveText("Nenhum");
      expect(await semRolagemHorizontal(page)).toBe(true);
      await conferirAcessibilidade(page);
    });

    test("filtros recolhidos mostram os ativos e vão no envio", async ({ page }) => {
      const pedidos: unknown[] = [];
      await page.route(url, (rota) => {
        pedidos.push(pedido(rota));
        return json(rota, sucesso(rota));
      });
      await page.setViewportSize({ width: 390, height: 844 });
      const longa = "Área fictícia com um nome bem comprido ".repeat(4) + "x".repeat(60);
      await abrir(page, caminho, { filtros: { ...FILTROS, areas: [longa] } });
      await page.getByLabel(principal).fill("geradores");
      for (const nome of FILTRAVEIS) await expect(page.getByLabel(nome)).toBeHidden();
      await expect(botaoFiltros(page)).toHaveAttribute("aria-expanded", "false");

      // Recolhidos, ficam fora da ordem do Tab. Abertos, vêm logo depois do botão.
      await botaoFiltros(page).focus();
      await tab(page, botao(page, enviar));
      await botaoFiltros(page).focus();
      await page.keyboard.press("Enter");
      await expect(botaoFiltros(page)).toHaveAttribute("aria-expanded", "true");
      await tab(page, page.getByLabel("Área"));
      await page.getByLabel("Área").selectOption(longa);
      await page.getByLabel("Ano inicial").fill("2019");
      await page.getByLabel("Ano final").fill("  "); // só espaços: não é filtro
      await conferirAcessibilidade(page);
      await botaoFiltros(page).press("Space");
      for (const nome of FILTRAVEIS) await expect(page.getByLabel(nome)).toBeHidden();

      const resumo = `Área: ${longa} · Ano inicial: 2019`;
      await expect(ativos(page)).toHaveText(resumo);
      await expect(botaoFiltros(page)).toHaveAccessibleDescription(resumo);
      expect(await ativos(page).evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true);
      expect(await semRolagemHorizontal(page)).toBe(true);
      await botao(page, enviar).click();
      await expect(page.getByRole("listitem").first()).toBeVisible();
      expect(pedidos).toEqual([{ texto: "geradores", area: longa, ano_de: "2019" }]);
      await expect(botaoFiltros(page)).toHaveAttribute("aria-expanded", "false");
    });

    test("um 422 imediato em ano recolhido abre os filtros antes do foco", async ({ page }) => {
      const pedidos: unknown[] = [];
      let recusar = true;
      await page.route(url, (rota) => {
        pedidos.push(pedido(rota));
        const detail = [{ loc: [origem, "ano_ate"], msg: "ano recusado" }];
        return recusar ? json(rota, { detail }, 422) : json(rota, sucesso(rota));
      });
      await page.setViewportSize({ width: 375, height: 500 });
      await abrir(page, caminho);
      await page.getByLabel(principal).fill("geradores");
      await botaoFiltros(page).click();
      await page.getByLabel("Tema").selectOption("Dispensa");
      await page.getByLabel("Ano inicial").fill("2019");
      await page.getByLabel("Ano final").fill("20x4");
      await botaoFiltros(page).click();
      const ano = page.getByLabel("Ano final");
      await expect(ano).toBeHidden();

      await conferirErroAntesDoQuadro(page, ano, () => botao(page, enviar).click());
      await conferirErroNoCampo(ano, "ano recusado");
      await expect(botaoFiltros(page)).toHaveAttribute("aria-expanded", "true");

      // Dá para recolher mesmo com o erro, e o mesmo erro numa nova resposta abre de novo.
      await botaoFiltros(page).click();
      await expect(ano).toBeHidden();
      await botao(page, enviar).click();
      await expect(ano).toBeFocused();

      // Corrige e reenvia só com o teclado. Os filtros ficam abertos, e o foco não se perde.
      recusar = false;
      await page.keyboard.press("ControlOrMeta+a");
      await page.keyboard.type("2024");
      await page.keyboard.press("Enter");
      await expect(page.getByRole("listitem").first()).toBeVisible();
      await expect(ano).toBeFocused();
      await expect(page.locator("[aria-invalid]")).toHaveCount(0);
      const comum = { texto: "geradores", tema: "Dispensa", ano_de: "2019" };
      expect(pedidos).toEqual([
        { ...comum, ano_ate: "20x4" },
        { ...comum, ano_ate: "20x4" },
        { ...comum, ano_ate: "2024" },
      ]);
    });

    test("em 1280 px, os filtros ficam à vista, sem o botão", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 800 });
      await abrir(page, caminho);
      for (const nome of FILTRAVEIS) await expect(page.getByLabel(nome)).toBeVisible();
      await expect(botaoFiltros(page)).toBeHidden();
      await expect(ativos(page)).toBeHidden();
    });
  });
}

for (const width of [320, 375]) {
  test(`em ${width} px, uma consulta sem espaços não alarga a página`, async ({ page }) => {
    await page.route(`${API}/buscar?*`, (rota) => json(rota, respostaDaBusca(rota)));
    await page.route(`${API}/perguntar`, (rota) =>
      json(rota, { ...respostaDaPergunta(), pergunta: "a".repeat(80) }),
    );
    await page.setViewportSize({ width, height: 700 });
    await abrir(page, "/");
    expect(await semRolagemHorizontal(page)).toBe(true);
    await page.getByLabel("Consulta").fill("a".repeat(80));
    await botao(page, "Buscar").click();
    await botao(page, "Comparar com Lexical").click();
    await expect(botao(page, "Ver a Lexical")).toBeVisible();
    await page.getByText("Por que bge-m3?").click();
    expect(await semRolagemHorizontal(page)).toBe(true);

    await botao(page, "Usar como pergunta").click();
    await botao(page, "Perguntar").click();
    await expect(page.getByRole("region", { name: "O que foi enviado" })).toBeVisible();
    expect(await semRolagemHorizontal(page)).toBe(true);
  });
}

for (const [largura, altura] of [
  [375, 812],
  [1280, 800],
]) {
  test(`comparação em ${largura} px: sem rolagem horizontal nem busca a mais`, async ({ page }) => {
    const estreita = largura < 768;
    let buscas = 0;
    let falhar = false;
    await page.route(`${API}/buscar?*`, (rota) => {
      buscas += 1;
      if (falhar) return json(rota, { detail: "banco indisponível" }, 503);
      return json(rota, respostaDaBusca(rota));
    });
    await page.setViewportSize({ width: largura, height: altura });
    await abrir(page, "/");
    await page.getByRole("button", { name: /^Usar exemplo/ }).click();
    await botao(page, "Buscar").click();
    await botao(page, "Comparar com Lexical").click();

    const regiao = (name: string) => page.getByRole("region", { name, exact: true });
    const densa = regiao("Densa com bge-m3");
    const lexical = regiao("Lexical");
    const escolha = page.getByRole("group", { name: "Lista à vista" });
    // Os dois resumos aparecem sempre.
    const conferir = async (daDensa: number, daLexical: number) => {
      await expect(densa.getByText("2 acórdãos em 87 ms")).toBeVisible();
      await expect(lexical.getByText("2 acórdãos em 12 ms")).toBeVisible();
      await expect(densa.getByRole("listitem")).toHaveCount(daDensa);
      await expect(lexical.getByRole("listitem")).toHaveCount(daLexical);
      expect(await semRolagemHorizontal(page)).toBe(true);
      await conferirAcessibilidade(page);
    };

    if (!estreita) {
      await conferir(2, 2);
      await expect(escolha).toBeHidden();
      const topo = async (regiao: typeof densa) =>
        (await regiao.getByRole("listitem").first().boundingBox())!.y;
      expect(await topo(densa)).toBe(await topo(lexical));
      expect(buscas).toBe(2);
    } else {
      await conferir(2, 0);
      const verDensa = botao(page, "Ver a Densa");
      const verLexical = botao(page, "Ver a Lexical");
      await expect(verDensa).toHaveAttribute("aria-pressed", "true");
      await verLexical.click();
      await expect(verLexical).toHaveAttribute("aria-pressed", "true");
      await expect(verDensa).toHaveAttribute("aria-pressed", "false");
      await expect(lexical.getByRole("heading", { level: 3 }).nth(1)).toHaveText(
        "1 Acórdão 902/2021",
      );
      await conferir(0, 2);
      await verLexical.click(); // tocar na que já está à vista não esconde as duas
      await conferir(0, 2);

      // Pelo teclado: a seta anda entre as opções, e Espaço escolhe.
      await botao(page, "Usar como pergunta").focus();
      await tab(page, escolha.locator("[tabindex='0']"));
      await verLexical.focus();
      await page.keyboard.press("ArrowLeft");
      await expect(verDensa).toBeFocused();
      await page.keyboard.press("Space");
      await conferir(2, 0);

      // Uma nova comparação recomeça pela densa.
      await verLexical.click();
      await botao(page, "Fechar comparação").click();
      await expect(page.getByRole("listitem")).toHaveCount(2);
      await expect(page.getByRole("listitem").first()).toContainText("801/2021");
      expect(buscas).toBe(2);
      falhar = true;
      await botao(page, "Comparar com Lexical").click();
      await expect(lexical.getByRole("alert")).toHaveText("banco indisponível");
      await expect(densa.getByRole("listitem")).toHaveCount(2);
    }
  });

  test(`resposta com referências mistas em ${largura} px`, async ({ page }) => {
    await page.route(`${API}/perguntar`, (rota) => json(rota, respostaDaPergunta()));
    await page.setViewportSize({ width: largura, height: altura });
    await abrir(page, "/perguntar");
    await page.getByLabel("Pergunta").fill("geradores");
    await botao(page, "Perguntar").click();
    await expect(page.getByRole("status")).toContainText("1 referência sem correspondência");
    await page.getByLabel("Pergunta").fill("outra");
    await expect(page.getByText(/^Alterações ainda não aplicadas/)).toBeVisible();
    await page.locator("summary").click();
    expect(await semRolagemHorizontal(page)).toBe(true);
    await conferirAcessibilidade(page);

    // Reflow (WCAG 1.4.10): 1280 px com zoom de 400%.
    await page.setViewportSize({ width: 320, height: 256 });
    expect(await semRolagemHorizontal(page)).toBe(true);
  });
}
