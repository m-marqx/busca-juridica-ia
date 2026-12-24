import type { Page, Route } from "@playwright/test";
import type { Resultado } from "@/lib/api";
import {
  abrir,
  API,
  conferirAcessibilidade,
  expect,
  FILTROS,
  json,
  MODELOS,
  respostaAo,
  tab,
  test,
} from "./api";

const EXEMPLO = "obra com imprevisto no solo";
const acordao = (documento_id: string, numacordao: string, posicao: number, score: number) => ({
  posicao,
  documento_id,
  numacordao,
  anoacordao: 2021,
  area: "Licitação",
  tema: "Dispensa",
  subtema: null,
  enunciado: `Texto fictício do acórdão ${numacordao}.`,
  score,
});
// Os mesmos dois acórdãos, em ordem inversa.
const DENSA: Resultado[] = [acordao("40001", "801", 1, 0.7123), acordao("40002", "902", 2, 0.65)];
const LEXICAL: Resultado[] = [acordao("40002", "902", 1, 0.0991), acordao("40001", "801", 2, 0.04)];

type Responder = (rota: Route) => unknown;
const densaOk: Responder = (rota) => json(rota, respostaAo(rota, DENSA, 87.4));
const lexicalOk: Responder = (rota) => json(rota, respostaAo(rota, LEXICAL, 1234.5));

/** Atende /buscar por modo e devolve as query strings recebidas. Um POST reprova o teste. */
async function interceptar(page: Page, responder: { densa?: Responder; lexical?: Responder } = {}) {
  const recebidas: string[] = [];
  page.on("request", (pedido) => expect(pedido.method()).not.toBe("POST"));
  await page.route(`${API}/buscar?*`, (rota) => {
    const { search, searchParams } = new URL(rota.request().url());
    recebidas.push(search);
    return searchParams.get("modo") === "lexical"
      ? (responder.lexical ?? lexicalOk)(rota)
      : (responder.densa ?? densaOk)(rota);
  });
  return recebidas;
}

const botao = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const comparar = (page: Page) => botao(page, "Comparar com Lexical");
const densa = (page: Page) => page.getByRole("region", { name: "Densa com bge-m3" });
const lexical = (page: Page) => page.getByRole("region", { name: "Lexical", exact: true });
const titulos = (page: Page) => page.getByRole("listitem").getByRole("heading");

async function buscarExemplo(page: Page) {
  await page.getByRole("button", { name: /^Usar exemplo/ }).click();
  await botao(page, "Buscar").click();
  await expect(comparar(page)).toBeVisible();
}

test("primeiro minuto: exemplo, busca densa, comparação e justificativa", async ({ page }) => {
  const recebidas = await interceptar(page);
  const filtros = { ...FILTROS, areas: ["Obra  pública "] };
  await abrir(page, "/", { filtros });

  await page.getByRole("button", { name: /^Usar exemplo/ }).click();
  await expect(page.getByLabel("Consulta")).toHaveValue(EXEMPLO);
  await page.getByLabel("Consulta").fill(`${EXEMPLO} mole`);
  await page.getByLabel("Área").selectOption({ index: 1 });
  await page.getByLabel("Ano inicial").fill("2019");
  expect(recebidas).toEqual([]);

  await botao(page, "Buscar").click();
  await expect(titulos(page)).toHaveText(["1 Acórdão 801/2021", "2 Acórdão 902/2021"]);
  const comum = "area=Obra++p%C3%BAblica+&ano_de=2019";
  const q = "q=obra+com+imprevisto+no+solo+mole";
  expect(recebidas).toEqual([`?${q}&modo=densa&modelo=bge-m3&${comum}`]);

  await comparar(page).click();
  await expect(lexical(page).getByRole("status")).toHaveText("2 acórdãos em 1.235 ms");
  expect(recebidas.slice(1)).toEqual([`?${q}&modo=lexical&${comum}&k=10`]);
  await expect(densa(page)).toContainText("2 acórdãos em 87 ms");
  await expect(densa(page).getByRole("listitem").getByRole("heading")).toHaveText([
    "1 Acórdão 801/2021",
    "2 Acórdão 902/2021",
  ]);
  await expect(lexical(page).getByRole("listitem").getByRole("heading")).toHaveText([
    "1 Acórdão 902/2021",
    "2 Acórdão 801/2021",
  ]);
  await expect(densa(page)).toContainText("similaridade de cosseno");
  await expect(lexical(page)).toContainText("ts_rank_cd");
  await expect(page.locator("main")).not.toContainText("%");

  const justificativa = page.locator("details", { hasText: "Por que bge-m3?" });
  await justificativa.locator("summary").click();
  for (const trecho of ["JurisTCU", "nDCG@10 × 100", "maior é melhor", "50 consultas", "incompleto"])
    await expect(justificativa).toContainText(trecho);
  for (const frase of [
    "G1 vem do log de busca, G2 são expressões tiradas de perguntas geradas por um LLM, e G3 são as " +
      "perguntas geradas.",
    "Esses números são da avaliação publicada. O tempo mostrado em cada busca é só o daquela execução.",
  ])
    await expect(justificativa).toContainText(frase);
  await expect(justificativa.getByRole("row")).toHaveText([
    "MétodoG1G2G3",
    "Densa com bge-m343,360,163,7",
    "Lexical8,415,111,7",
  ]);
  await expect(justificativa.getByRole("link")).toHaveAttribute(
    "href",
    "https://github.com/m-marqx/projeto-b-juristcu#resultados",
  );
  expect(recebidas).toHaveLength(2);
});

test("em tela larga, os primeiros resultados começam na mesma altura", async ({ page }) => {
  await interceptar(page);
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).click();
  await expect(lexical(page).getByRole("listitem")).toHaveCount(2);
  const topos = await Promise.all(
    [densa(page), lexical(page)].map((lado) => lado.getByRole("listitem").first().boundingBox()),
  );
  expect(topos[0]!.y).toBeCloseTo(topos[1]!.y, 0);
  expect(topos[0]!.x).toBeLessThan(topos[1]!.x);
});

test("lexical vazia é dita no lado dela, e a densa fica", async ({ page }) => {
  await interceptar(page, { lexical: (rota) => json(rota, respostaAo(rota, [], 8)) });
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).click();
  await expect(lexical(page).getByRole("status")).toHaveText("Nenhum acórdão em 8 ms");
  await expect(lexical(page).getByRole("listitem")).toHaveCount(0);
  await expect(densa(page).getByRole("listitem")).toHaveCount(2);
});

test("densa vazia também pode ser comparada", async ({ page }) => {
  await interceptar(page, { densa: (rota) => json(rota, respostaAo(rota, [])) });
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).click();
  await expect(lexical(page).getByRole("listitem")).toHaveCount(2);
  await expect(densa(page)).toContainText("Nenhum acórdão em 87 ms");
});

test("falha na lexical não apaga a densa, e repetir faz só a lexical", async ({ page }) => {
  const responder = {
    lexical: ((rota) => json(rota, { detail: "banco indisponível" }, 503)) as Responder,
  };
  const recebidas = await interceptar(page, responder);
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).click();
  await expect(lexical(page).getByRole("alert")).toHaveText("banco indisponível");
  await expect(densa(page).getByRole("listitem")).toHaveCount(2);
  await expect(densa(page).getByRole("alert")).toHaveCount(0);

  // Metadados de outro pedido não servem: a lista seria de outra busca.
  for (const troca of [{ consulta: "outra" }, { k: 20 }, { modo: "densa", modelo: "bge-m3" }]) {
    responder.lexical = (rota) => json(rota, { ...respostaAo(rota, LEXICAL), ...troca });
    await botao(page, "Repetir a Lexical").click();
    await expect(lexical(page).getByRole("alert")).toContainText("não reconhece");
    await expect(lexical(page).getByRole("listitem")).toHaveCount(0);
  }

  // A densa já validou os mesmos parâmetros, mas um erro por campo também tem de aparecer.
  responder.lexical = (rota) =>
    json(rota, { detail: [{ loc: ["query", "q"], msg: "consulta recusada" }] }, 422);
  await botao(page, "Repetir a Lexical").click();
  await expect(lexical(page).getByRole("alert")).toHaveText("consulta recusada");

  recebidas.length = 0;
  responder.lexical = lexicalOk;
  await botao(page, "Repetir a Lexical").focus();
  await page.keyboard.press("Enter");
  await expect(lexical(page).getByRole("listitem")).toHaveCount(2);
  await expect(lexical(page).getByRole("alert")).toHaveText("");
  expect(recebidas).toEqual(["?q=obra+com+imprevisto+no+solo&modo=lexical&k=10"]);
  // O botão sumiu, e o foco ficou no lado da lexical.
  await expect(lexical(page).getByRole("heading", { name: "Lexical" })).toBeFocused();
});

test("clique duplo faz um pedido; fechar durante a espera cancela só a lexical", async ({
  page,
}) => {
  const presas: Route[] = [];
  const recebidas = await interceptar(page, { lexical: (rota) => presas.push(rota) });
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).dblclick();
  await expect(lexical(page).getByRole("status")).toHaveText("Buscando com a Lexical…");
  await expect.poll(() => presas.length).toBe(1);
  expect(recebidas).toHaveLength(2);

  await botao(page, "Fechar comparação").click();
  await expect(lexical(page)).toHaveCount(0);
  await expect(comparar(page)).toBeFocused();
  // O pedido foi cancelado: a resposta tardia não reabre a comparação nem vira erro.
  await Promise.resolve(lexicalOk(presas[0])).catch(() => {});
  await expect(titulos(page)).toHaveText(["1 Acórdão 801/2021", "2 Acórdão 902/2021"]);
  await expect(page.getByRole("alert").locator("p")).toHaveCount(0);

  await comparar(page).click();
  await expect.poll(() => presas.length).toBe(2);
  await lexicalOk(presas[1]);
  await expect(lexical(page).getByRole("listitem")).toHaveCount(2);
  await botao(page, "Fechar comparação").click();
  await expect(page.getByRole("listitem")).toHaveCount(2);
});

test("a lexical usa o limite que a API confirmou na densa", async ({ page }) => {
  const recebidas = await interceptar(page, {
    densa: (rota) => json(rota, { ...respostaAo(rota, DENSA), k: 7 }),
  });
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).click();
  await expect(lexical(page).getByRole("listitem")).toHaveCount(2);
  expect(recebidas.at(-1)).toBe("?q=obra+com+imprevisto+no+solo&modo=lexical&k=7");
});

test("uma busca nova com outros filtros descarta a comparação pendente", async ({ page }) => {
  const presas: Route[] = [];
  const recebidas = await interceptar(page, { lexical: (rota) => presas.push(rota) });
  await abrir(page, "/");
  await buscarExemplo(page);
  await comparar(page).click();
  await expect.poll(() => presas.length).toBe(1);

  await page.getByLabel("Área").selectOption("Licitação");
  await botao(page, "Buscar").click();
  await expect(page.getByRole("region", { name: "Busca executada" })).toContainText(
    "Área: Licitação",
  );
  await expect(lexical(page)).toHaveCount(0);
  await Promise.resolve(lexicalOk(presas[0])).catch(() => {});
  await expect(comparar(page)).toBeEnabled();
  await expect(lexical(page)).toHaveCount(0);
  await expect(page.getByRole("listitem")).toHaveCount(2);

  await comparar(page).click();
  await expect.poll(() => presas.length).toBe(2);
  expect(recebidas.at(-1)).toBe(
    "?q=obra+com+imprevisto+no+solo&modo=lexical&area=Licita%C3%A7%C3%A3o&k=10",
  );
});

test("com alterações pendentes, orienta em vez de comparar", async ({ page }) => {
  const recebidas = await interceptar(page);
  await abrir(page, "/");
  await buscarExemplo(page);
  await page.getByLabel("Ano final").fill("2020");
  await expect(comparar(page)).toBeDisabled();
  await expect(comparar(page)).toHaveCSS("opacity", "0.5"); // focável, mas com cara de desabilitado
  await expect(comparar(page)).toHaveAccessibleDescription(/busque de novo .* ou desfaça-as/);
  await comparar(page).click({ force: true });
  expect(recebidas).toHaveLength(1);
  await page.getByLabel("Ano final").fill("");
  await expect(comparar(page)).toBeEnabled();
  await expect(comparar(page)).toHaveCSS("opacity", "1");
});

test("só a densa com bge-m3 oferece a comparação guiada", async ({ page }) => {
  await interceptar(page);
  await abrir(page, "/");
  for (const mudar of [
    () => page.getByLabel("Modelo").selectOption("e5-base"),
    () => page.getByLabel("Modo").selectOption("lexical"),
    () => page.getByLabel("Modo").selectOption("hibrida"),
  ]) {
    await mudar();
    await page.getByLabel("Consulta").fill("geradores");
    await botao(page, "Buscar").click();
    await expect(page.getByRole("listitem")).toHaveCount(2);
    await expect(comparar(page)).toHaveCount(0);
  }
});

test("sem o bge-m3, explica o motivo e mantém a busca manual", async ({ page }) => {
  const recebidas = await interceptar(page);
  const modelos = MODELOS.map((m) => (m.slug === "bge-m3" ? { ...m, disponivel: false } : m));
  await abrir(page, "/", { modelos });
  await expect(page.getByText(/^A comparação guiada parte da Densa com bge-m3/)).toContainText(
    "não está disponível",
  );
  await page.getByLabel("Consulta").fill("geradores");
  await botao(page, "Buscar").click();
  await expect(page.getByRole("region", { name: "Busca executada" })).toContainText("Modeloe5-base");
  await expect(comparar(page)).toHaveCount(0);
  expect(recebidas).toEqual(["?q=geradores&modo=densa&modelo=e5-base"]);
});

test("comparação só com o teclado, e axe com tudo aberto", async ({ page }) => {
  await interceptar(page);
  await abrir(page, "/");
  await page.getByLabel("Consulta").focus();
  await tab(page, page.getByRole("button", { name: /^Usar exemplo/ }));
  await page.keyboard.press("Enter");
  await page.getByLabel("Consulta").press("Enter");
  await expect(comparar(page)).toBeVisible();
  await page.locator("summary").focus();
  await page.keyboard.press("Enter");
  await tab(page, page.getByRole("link", { name: /^Resultados publicados/ }));
  await tab(page, comparar(page));
  await page.keyboard.press("Space");
  await expect(lexical(page).getByRole("listitem")).toHaveCount(2);
  await conferirAcessibilidade(page);
  await tab(page, botao(page, "Fechar comparação"));
  await page.keyboard.press("Enter");
  await expect(comparar(page)).toBeFocused();
  await expect(lexical(page)).toHaveCount(0);
});
