import type { Page, Route } from "@playwright/test";
import type { Resultado } from "@/lib/api";
import { abrir, API, expect, FILTROS, json, MODELOS, pares, respostaAo, test } from "./api";

const CONSULTA = "obra com imprevisto no solo";
const PENDENTE = "Alterações ainda não aplicadas.";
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
const PERGUNTA_RESPONDIDA = {
  pergunta: CONSULTA,
  resposta: "Sem apoio.",
  citacoes: [],
  documentos: [],
  recusou: false,
  sem_citacao: true,
  citacoes_invalidas: 0,
  modelo_llm: "provedor/modelo:free",
  uso: {},
};

/** Atende as duas rotas e guarda o que chegou a cada uma. */
async function interceptar(page: Page, prender: (rota: Route) => unknown = () => false) {
  const buscas: string[] = [];
  const perguntas: unknown[] = [];
  await page.route(`${API}/buscar?*`, (rota) => {
    const { search, searchParams } = new URL(rota.request().url());
    buscas.push(search);
    if (prender(rota)) return;
    const lexical = searchParams.get("modo") === "lexical";
    return json(rota, respostaAo(rota, lexical ? LEXICAL : DENSA, lexical ? 12.3 : 87.4));
  });
  await page.route(`${API}/perguntar`, (rota) => {
    perguntas.push(rota.request().postDataJSON());
    if (!prender(rota)) return json(rota, PERGUNTA_RESPONDIDA);
  });
  return { buscas, perguntas };
}

const botao = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const menu = (page: Page, name: string) =>
  page.getByRole("navigation").getByRole("link", { name });
const estado = (page: Page) => page.getByRole("status").first();
const titulos = (page: Page, regiao: string) =>
  page.getByRole("region", { name: regiao, exact: true }).getByRole("listitem").getByRole("heading");
const resumo = (page: Page) => page.getByRole("region", { name: "Busca executada" });
const naPergunta = (page: Page) =>
  expect(page.getByRole("heading", { level: 1 })).toHaveText("Pergunta sobre acórdãos");
const naBusca = (page: Page) =>
  expect(page.getByRole("heading", { level: 1 })).toHaveText("Busca de acórdãos");

async function buscar(page: Page) {
  await page.getByLabel("Consulta").fill(CONSULTA);
  await page.getByLabel("Área").selectOption("Licitação");
  await page.getByLabel("Ano inicial").fill("2019");
  await botao(page, "Buscar").click();
  await expect(resumo(page)).toBeVisible();
}

/** Segura as próximas leituras de /filtros e /modelos até chamar a função devolvida. */
async function atrasarMetadados(page: Page, filtros = FILTROS, modelos = MODELOS) {
  const presas: [Route, unknown][] = [];
  await page.route(`${API}/filtros`, (rota) => void presas.push([rota, filtros]));
  await page.route(`${API}/modelos`, (rota) => void presas.push([rota, modelos]));
  return async (quantas: number) => {
    await expect.poll(() => presas.length).toBe(quantas);
    for (const [rota, corpo] of presas.splice(0)) await json(rota, corpo);
  };
}

for (const caminho of ["menu", "histórico"]) {
  test(`voltar pelo ${caminho} restaura o rascunho e a comparação sem buscar de novo`, async ({
    page,
  }) => {
    const { buscas, perguntas } = await interceptar(page);
    await abrir(page, "/");
    await buscar(page);
    await botao(page, "Comparar com Lexical").click();
    await expect(titulos(page, "Lexical")).toHaveCount(2);
    // Um rascunho diferente do que foi buscado, com escolhas que dependem das listas da API.
    await page.getByLabel("Modo").selectOption("hibrida");
    await page.getByLabel("Modelo").selectOption("e5-base");
    await page.getByLabel("Reordenar com rerank").click();
    await page.getByLabel("Tema").selectOption("Execução & Medição");
    await page.getByLabel("Ano final").fill("20x4");
    const executado = await pares(resumo(page).locator("dl"));

    await menu(page, "Pergunta").click();
    await naPergunta(page);
    // O menu não leva o caso.
    await expect(page.getByLabel("Pergunta")).toHaveValue("");
    await expect(page.getByLabel("Pergunta")).not.toBeFocused();
    await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
    await expect(page.getByLabel("Área")).toHaveValue("");
    await expect(page.getByLabel("Ano inicial")).toHaveValue("");

    const soltar = await atrasarMetadados(page);
    if (caminho === "menu") await menu(page, "Busca").click();
    else await page.goBack();
    await naBusca(page);
    const conferir = async () => {
      await expect(page.getByLabel("Consulta")).toHaveValue(CONSULTA);
      await expect(page.getByLabel("Modo")).toHaveValue("hibrida");
      await expect(page.getByLabel("Modelo")).toHaveValue("e5-base");
      await expect(page.getByLabel("Reordenar com rerank")).toBeChecked();
      await expect(page.getByLabel("Área")).toHaveValue("Licitação");
      await expect(page.getByLabel("Tema")).toHaveValue("Execução & Medição");
      await expect(page.getByLabel("Ano inicial")).toHaveValue("2019");
      await expect(page.getByLabel("Ano final")).toHaveValue("20x4");
      await expect(titulos(page, "Densa com bge-m3")).toHaveText([
        "1 Acórdão 801/2021",
        "2 Acórdão 902/2021",
      ]);
      await expect(titulos(page, "Lexical")).toHaveText([
        "1 Acórdão 902/2021",
        "2 Acórdão 801/2021",
      ]);
      expect(await pares(resumo(page).locator("dl"))).toEqual(executado);
      await expect(resumo(page)).toContainText(PENDENTE);
      await expect(page.getByText("não está disponível")).toHaveCount(0);
      await expect(page.getByText("saiu da lista")).toHaveCount(0);
    };
    await conferir(); // antes de as opções chegarem
    await soltar(2);
    await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
    await expect(page.getByLabel("Modelo").locator("option")).toHaveCount(3);
    await conferir();
    expect(buscas).toHaveLength(2);
    expect(perguntas).toEqual([]);

    await page.reload();
    await soltar(2);
    await expect(estado(page)).toHaveText(/^Digite uma consulta/);
    await expect(resumo(page)).toHaveCount(0);
    await expect(page.getByRole("listitem")).toHaveCount(0);
    await expect(page.getByLabel("Consulta")).toHaveValue("");
    await expect(page.getByLabel("Modo")).toHaveValue("densa");
    expect(buscas).toHaveLength(2);
  });
}

test("“Usar como pergunta” leva uma vez o texto e os filtros da busca feita", async ({ page }) => {
  const registros: string[] = [];
  page.on("console", (mensagem) => registros.push(mensagem.text()));
  const { buscas, perguntas } = await interceptar(page);
  await abrir(page, "/");
  await buscar(page);
  // Editado depois da busca: vale o que foi buscado.
  await page.getByLabel("Consulta").fill("outro assunto");
  await page.getByLabel("Tema").selectOption("Dispensa");

  const soltar = await atrasarMetadados(page);
  await botao(page, "Usar como pergunta").click();
  await naPergunta(page);
  const pergunta = page.getByLabel("Pergunta");
  await expect(pergunta).toHaveValue(CONSULTA);
  await expect(pergunta).toBeFocused();
  await expect(pergunta).toBeInViewport({ ratio: 1 });
  await expect(pergunta).toHaveAccessibleDescription(/provedor externo de LLM.*dados pessoais/);
  await expect(page.getByLabel("Área")).toHaveValue("Licitação");
  await soltar(1);
  await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
  await expect(page.getByLabel("Área")).toHaveValue("Licitação");
  await expect(page.getByLabel("Tema")).toHaveValue("");
  await expect(page.getByLabel("Ano inicial")).toHaveValue("2019");
  await expect(page.getByLabel("Ano final")).toHaveValue("");
  await expect(estado(page)).toHaveText(/^Escreva uma pergunta/);
  expect(perguntas).toEqual([]);

  // Nada do caso sai da memória da página.
  expect(new URL(page.url()).pathname + new URL(page.url()).search).toBe("/perguntar");
  const guardado = await page.evaluate(() =>
    JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie, history.state]),
  );
  expect(guardado).not.toContain("imprevisto");
  expect(guardado).not.toContain("Licitação");
  expect(registros.join("\n")).not.toContain("imprevisto");

  await botao(page, "Perguntar").click();
  await expect(estado(page)).toHaveText(/^Esta resposta não tem fonte/);
  expect(perguntas).toEqual([{ pergunta: CONSULTA, area: "Licitação", ano_de: 2019 }]);

  // De volta pelo histórico, a busca e a edição continuam lá.
  await page.goBack();
  await naBusca(page);
  await soltar(2);
  await expect(page.getByLabel("Consulta")).toHaveValue("outro assunto");
  await expect(resumo(page)).toContainText(CONSULTA);
  await expect(resumo(page)).toContainText(PENDENTE);

  // A transferência já foi usada: nem o menu nem o histórico a repetem, e nada é enviado sozinho.
  await menu(page, "Pergunta").click();
  await naPergunta(page);
  await soltar(1);
  await expect(pergunta).toHaveValue("");
  await expect(page.getByLabel("Área")).toHaveValue("");
  await page.goBack();
  await naBusca(page);
  await page.goForward();
  await naPergunta(page);
  await expect(pergunta).toHaveValue("");
  expect(perguntas).toHaveLength(1);
  expect(buscas).toHaveLength(1);
});

test("sair durante a busca, a lexical ou a pergunta descarta a resposta tardia", async ({
  page,
}) => {
  let presa: Route | undefined;
  let prender = false;
  const { buscas, perguntas } = await interceptar(page, (rota) => {
    if (prender) presa = rota;
    return prender;
  });
  // O cancelamento em si: a tela seria a mesma se o pedido ao provedor continuasse até o fim.
  await page.addInitScript(() => {
    const original = window.fetch;
    window.fetch = (entrada, opcoes) => {
      if (opcoes?.signal) Object.assign(window, { ultimoSinal: opcoes.signal });
      return original(entrada, opcoes);
    };
  });
  const cancelado = () =>
    page.evaluate(() => (window as unknown as { ultimoSinal: AbortSignal }).ultimoSinal.aborted);
  const esperarPresa = () => expect.poll(() => presa !== undefined).toBe(true);
  await abrir(page, "/");
  await buscar(page);

  // A lexical pendente some, e a densa fica.
  prender = true;
  await botao(page, "Comparar com Lexical").click();
  await esperarPresa();
  await menu(page, "Pergunta").click();
  await naPergunta(page);
  expect(await cancelado()).toBe(true);
  await json(presa!, respostaAo(presa!, LEXICAL));
  await menu(page, "Busca").click();
  await expect(page.getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("region", { name: "Lexical", exact: true })).toHaveCount(0);
  await expect(botao(page, "Comparar com Lexical")).toBeEnabled();

  // A segunda busca, abandonada, não toma o lugar da primeira.
  presa = undefined;
  await page.getByLabel("Consulta").fill("abandonada");
  await botao(page, "Buscar").click();
  await expect(estado(page)).toHaveText("Buscando…");
  await esperarPresa();
  await menu(page, "Pergunta").click();
  await naPergunta(page);
  expect(await cancelado()).toBe(true);
  await json(presa!, respostaAo(presa!, []));
  await menu(page, "Busca").click();
  await naBusca(page);
  await expect(page.getByLabel("Consulta")).toHaveValue("abandonada");
  await expect(resumo(page)).toContainText(CONSULTA);
  await expect(resumo(page)).toContainText(PENDENTE);
  await expect(page.getByRole("listitem")).toHaveCount(2);

  presa = undefined;
  await menu(page, "Pergunta").click();
  await page.getByLabel("Pergunta").fill("Pergunta abandonada?");
  await botao(page, "Perguntar").click();
  await esperarPresa();
  await menu(page, "Busca").click();
  await naBusca(page);
  expect(await cancelado()).toBe(true);
  await json(presa!, PERGUNTA_RESPONDIDA);
  await menu(page, "Pergunta").click();
  await naPergunta(page);
  await expect(estado(page)).toHaveText(/^Escreva uma pergunta/);
  await expect(page.locator(".resposta")).toHaveCount(0);
  expect(buscas).toHaveLength(3);
  expect(perguntas).toHaveLength(1);
});

test("opção que saiu da lista é avisada, e o resultado anterior continua identificado", async ({
  page,
}) => {
  const { buscas } = await interceptar(page);
  await abrir(page, "/");
  await page.getByLabel("Modelo").selectOption("e5-base");
  await buscar(page);
  await menu(page, "Pergunta").click();
  await naPergunta(page);
  await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);

  const soltar = await atrasarMetadados(
    page,
    { ...FILTROS, areas: ["Contrato Administrativo"] },
    MODELOS.map((m) => ({ ...m, disponivel: m.slug === "bge-m3" })),
  );
  await menu(page, "Busca").click();
  await naBusca(page);
  await expect(resumo(page)).not.toContainText(PENDENTE);
  await soltar(2);
  await expect(page.getByLabel("Área")).toHaveValue("Licitação");
  await expect(page.getByLabel("Área")).toHaveAccessibleDescription(
    "Esta opção saiu da lista da API. Escolha outra antes de enviar.",
  );
  await expect(page.getByLabel("Modelo")).toHaveValue("bge-m3");
  await expect(page.getByLabel("Modelo")).toHaveAccessibleDescription(
    "e5-base não está disponível agora. No lugar dele, bge-m3.",
  );
  await expect(resumo(page)).toContainText("e5-base");
  await expect(resumo(page)).toContainText("Área: Licitação · Ano inicial: 2019");
  await expect(resumo(page)).toContainText(PENDENTE);

  await page.getByLabel("Área").selectOption("");
  await expect(page.getByText("saiu da lista")).toHaveCount(0);
  await expect(page.getByLabel("Área").locator("option")).toHaveCount(2);
  await botao(page, "Buscar").click();
  await expect(resumo(page)).toContainText("bge-m3");
  await expect(page.getByText("não está disponível agora")).toHaveCount(0);
  await expect(resumo(page)).not.toContainText(PENDENTE);
  expect(buscas.at(-1)).toBe("?q=obra+com+imprevisto+no+solo&modo=densa&modelo=bge-m3&ano_de=2019");
});

test("sem o bge-m3 na volta, não há comparação nova, e a que já foi feita fica", async ({ page }) => {
  await interceptar(page);
  await abrir(page, "/");
  await buscar(page);
  const semPadrao = MODELOS.map((m) => ({ ...m, disponivel: m.slug === "e5-base" }));
  const aviso = page.getByText(/^A comparação guiada parte da Densa com bge-m3/);
  const comparar = botao(page, "Comparar com Lexical");
  const irEVoltar = async (modelos: typeof MODELOS) => {
    await menu(page, "Pergunta").click();
    await naPergunta(page);
    await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
    await page.route(`${API}/modelos`, (rota) => json(rota, modelos));
    await menu(page, "Busca").click();
    await naBusca(page);
    await expect(page.getByLabel("Modelo").locator("option")).toHaveCount(3);
  };
  await irEVoltar(semPadrao);
  await expect(aviso).toBeVisible();
  await expect(comparar).toBeDisabled();
  await expect(comparar).toHaveAccessibleDescription(/bge-m3.*não está disponível/);
  await expect(page.getByText(/^Para comparar, busque de novo/)).toHaveCount(0);
  await expect(page.getByRole("listitem")).toHaveCount(2);

  await irEVoltar(MODELOS);
  await expect(aviso).toHaveCount(0);
  await comparar.click();
  await expect(titulos(page, "Lexical")).toHaveCount(2);
  await irEVoltar(semPadrao);
  await expect(aviso).toBeVisible();
  await expect(titulos(page, "Lexical")).toHaveCount(2);
  await botao(page, "Fechar comparação").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("listitem")).toHaveCount(2);
  await expect(comparar).toBeFocused();
});

test("buscar sem nenhum modelo não estraga a dica quando os modelos voltam", async ({ page }) => {
  await interceptar(page);
  await abrir(page, "/", { modelos: [] });
  await page.getByLabel("Modo").selectOption("lexical");
  await buscar(page);
  await menu(page, "Pergunta").click();
  await naPergunta(page);
  await page.route(`${API}/modelos`, (rota) => json(rota, MODELOS));
  await menu(page, "Busca").click();
  await naBusca(page);
  await page.getByLabel("Modo").selectOption("densa");
  await expect(page.getByLabel("Modelo").locator("option")).toHaveCount(3);
  await expect(page.getByLabel("Modelo")).toHaveValue("bge-m3");
  await expect(page.getByText("não está disponível agora")).toHaveCount(0);
});

test("o menu marca só a página atual, e nenhuma na página não encontrada", async ({ page }) => {
  for (const [caminho, atual] of [
    ["/", ["Busca"]],
    ["/perguntar", ["Pergunta"]],
    ["/nao-existe", []],
    ["/perguntar/nao-existe", []],
  ] as const) {
    if (atual.length) await abrir(page, caminho);
    else await page.goto(caminho);
    await expect(page.getByRole("navigation").getByRole("link")).toHaveCount(2);
    await expect(page.locator("nav a[aria-current=page]")).toHaveText([...atual]);
  }
});
