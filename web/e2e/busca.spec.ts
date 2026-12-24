import type { Locator, Page, Route } from "@playwright/test";
import type { RespostaBusca, Resultado } from "@/lib/api";
import {
  abrir,
  API,
  conferirAcessibilidade,
  conferirErroAntesDoQuadro,
  conferirErroNoCampo,
  expect,
  FILTROS,
  json,
  MODELOS,
  pares,
  respostaAo,
  tab,
  test,
} from "./api";

const RESULTADOS: Resultado[] = [
  {
    posicao: 1,
    documento_id: "20031",
    numacordao: "731",
    anoacordao: 2019,
    area: "Licitação",
    tema: "Dispensa",
    subtema: "Emergência",
    enunciado: "Texto fictício: a compra urgente de geradores pede justificativa escrita do gestor.",
    score: 0.71239,
  },
  {
    posicao: 2,
    documento_id: "20007",
    numacordao: null,
    anoacordao: null,
    area: null,
    tema: null,
    subtema: null,
    enunciado: "Texto fictício: o pagamento de <b>diárias</b> depende do relatório de viagem.",
    score: 0.5,
  },
  {
    posicao: 3,
    documento_id: "20054",
    numacordao: "1204",
    anoacordao: 2023,
    area: "Contrato Administrativo",
    tema: "Execução & Medição",
    subtema: null,
    enunciado: "Texto fictício: a medição da ponte foi paga antes da vistoria do fiscal.",
    score: -3.25,
  },
];
const RESPOSTA: RespostaBusca = {
  consulta: "geradores",
  modo: "densa",
  modelo: "bge-m3",
  rerank: false,
  k: 10,
  latencia_ms: 1087.4,
  resultados: RESULTADOS,
};
const DICA_INICIAL = "Digite uma consulta para ver os acórdãos mais próximos dela.";
const INESPERADA = "A API deu uma resposta que esta página não reconhece.";

/** Atende /buscar e devolve a lista das query strings recebidas. */
async function interceptarBusca(page: Page, responder: (rota: Route) => unknown) {
  const recebidas: string[] = [];
  await page.route(`${API}/buscar?*`, async (rota) => {
    recebidas.push(new URL(rota.request().url()).search);
    await responder(rota);
  });
  return recebidas;
}

const comResultados = (rota: Route) => json(rota, RESPOSTA);
const comErro = (status: number, detail: unknown) => (rota: Route) => json(rota, { detail }, status);

async function enviar(page: Page, consulta = "geradores") {
  await page.getByLabel("Consulta").fill(consulta);
  await page.getByRole("button", { name: "Buscar" }).click();
}

const estado = (page: Page) => page.getByRole("status");
const alertas = (page: Page) => page.locator("main").getByRole("alert").locator("p");

async function esperarErroNoCampo(campo: Locator, mensagem: string) {
  await conferirErroNoCampo(campo, mensagem);
  await expect(campo).toBeFocused();
}

test.describe("resultados", () => {
  test("mostra todos os campos na ordem da API", async ({ page }) => {
    await interceptarBusca(page, comResultados);
    await abrir(page, "/");
    await enviar(page);

    await expect(estado(page)).toHaveText("3 acórdãos para “geradores” em 1.087 ms");
    await expect(page.getByRole("listitem").getByRole("heading")).toHaveText([
      "1 Acórdão 731/2019",
      "2 Acórdão sem número/sem ano",
      "3 Acórdão 1204/2023",
    ]);
    await expect(page.locator("li > [data-slot=card]")).toHaveCount(3);
    await expect(page.locator(".enunciado")).toHaveText(RESULTADOS.map((r) => r.enunciado));
    await expect(page.getByRole("listitem").locator("dl")).toHaveText([
      "ÁreaLicitaçãoTemaDispensaScore0,7124",
      "ÁreaNão informadaTemaNão informadoScore0,5000",
      "ÁreaContrato AdministrativoTemaExecução & MediçãoScore-3,2500",
    ]);
  });

  test("lista vazia orienta o usuário", async ({ page }) => {
    await interceptarBusca(page, (rota) => json(rota, { ...RESPOSTA, resultados: [] }));
    await abrir(page, "/");
    await enviar(page);
    await expect(estado(page)).toHaveText(
      "Nenhum acórdão para “geradores”. Mude a consulta ou retire um filtro.",
    );
    await expect(page.getByRole("listitem")).toHaveCount(0);
  });

  test("a resposta de uma busca anterior não substitui a da mais nova", async ({ page }) => {
    const presas: Route[] = [];
    await interceptarBusca(page, (rota) => presas.push(rota));
    await abrir(page, "/");
    await enviar(page, "primeira");
    await expect.poll(() => presas.length).toBe(1);
    await enviar(page, "segunda");
    await expect.poll(() => presas.length).toBe(2);

    // A primeira falha com a segunda ainda pendente: o aviso de espera continua.
    await comErro(503, "banco indisponível")(presas[0]);
    await expect(estado(page)).toHaveText("Buscando…");
    await expect(alertas(page)).toHaveCount(0);

    await json(presas[1], { ...RESPOSTA, consulta: "segunda", resultados: [RESULTADOS[0]] });
    await expect(estado(page)).toHaveText("1 acórdão para “segunda” em 1.087 ms");
    await expect(page.getByRole("listitem")).toHaveCount(1);
  });

  test("a espera do rerank é explicada e respeita prefers-reduced-motion", async ({ page }) => {
    const presas: Route[] = [];
    await interceptarBusca(page, (rota) => presas.push(rota));
    await abrir(page, "/");
    await page.getByLabel("Modo").selectOption("hibrida");
    await page.getByLabel("Reordenar com rerank").check();
    await enviar(page);
    await expect(estado(page)).toHaveText("Buscando e reordenando. Isso leva alguns segundos…");

    const animacao = () =>
      estado(page).evaluate((e) => getComputedStyle(e, "::before").animationName);
    expect(await animacao()).toBe("girar");
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await animacao()).toBe("none");

    await expect.poll(() => presas.length).toBe(1);
    await comResultados(presas[0]);
    await expect(page.getByRole("listitem")).toHaveCount(3);
  });

  // A fonte muda com o sistema, e uma mais larga quebra mais linhas entre o estado e a lista.
  for (const fonte of ["da página", "Verdana"]) {
    test(`em 375 px, a espera e o primeiro resultado entram na tela (fonte ${fonte})`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: 375, height: 812 });
      const presas: Route[] = [];
      await interceptarBusca(page, (rota) => presas.push(rota));
      await abrir(page, "/");
      if (fonte !== "da página")
        await page.addStyleTag({
          content: `:root { --rotulo: ${fonte} } body { font-family: ${fonte} }`,
        });
      await expect(estado(page)).not.toBeInViewport();
      await page.getByLabel("Consulta").fill("geradores");
      await page.keyboard.press("Enter");
      await expect(estado(page)).toHaveText("Buscando…");
      await expect(estado(page)).toBeInViewport({ ratio: 1 });

      await expect.poll(() => presas.length).toBe(1);
      await comResultados(presas[0]);
      await expect(page.getByText(RESULTADOS[0].enunciado)).toBeInViewport({ ratio: 1 });
    });
  }

  test("em 375 px, um 422 imediato deixa o campo com erro na tela", async ({ page }) => {
    await interceptarBusca(page, comErro(422, [{ loc: ["query", "q"], msg: "inválido" }]));
    await abrir(page, "/");
    await conferirErroAntesDoQuadro(page, page.getByLabel("Consulta"), async () => {
      await page.getByLabel("Consulta").fill("geradores");
      await page.keyboard.press("Enter");
    });
  });
});

test.describe("execução", () => {
  const resumo = (page: Page) => page.getByRole("region", { name: "Busca executada" });
  const pendencia = (page: Page) => resumo(page).getByText("Alterações ainda não aplicadas");

  for (const [modo, rerank, nome, explicacao] of [
    ["densa", false, "Densa", "similaridade de cosseno do melhor trecho recuperado de cada"],
    ["lexical", false, "Lexical", "relevância textual calculada por ts_rank_cd"],
    ["hibrida", false, "Híbrida", "fusão das posições nas listas lexical e densa (RRF)"],
    ["hibrida", true, "Híbrida", "pontuação do cross-encoder, que substitui a da fusão e pode ser"],
  ] as const) {
    test(`resumo e score: ${nome}${rerank ? " com rerank" : ""}`, async ({ page }) => {
      await interceptarBusca(page, (rota) => json(rota, respostaAo(rota, RESULTADOS, 1087.4)));
      await abrir(page, "/");
      await page.getByLabel("Modo").selectOption(modo);
      if (rerank) await page.getByLabel("Reordenar com rerank").check();
      await page.getByLabel("Área").selectOption("Licitação");
      await page.getByLabel("Ano final").fill("2024");
      await enviar(page);
      await expect(resumo(page)).toContainText(`Score: ${explicacao}`);
      expect(await pares(resumo(page).locator("dl"))).toEqual([
        ["Consulta", "geradores"],
        ["Modo", nome],
        ...(modo === "lexical" ? [] : [["Modelo", "bge-m3"]]),
        ["Rerank", rerank ? "Sim" : "Não"],
        ["Filtros", "Área: Licitação · Ano final: 2024"],
        ["Resultados", "3 (limite de 10)"],
        ["Tempo da busca", "1.087 ms"],
      ]);
      await expect(page.getByRole("listitem").first()).toContainText("Score0,7124");
      await expect(pendencia(page)).toHaveCount(0);
    });
  }

  test("lista vazia também mostra o que foi executado", async ({ page }) => {
    await interceptarBusca(page, (rota) => json(rota, respostaAo(rota, [], 12)));
    await abrir(page, "/");
    await enviar(page);
    await expect(resumo(page)).toBeVisible();
    expect(await pares(resumo(page).locator("dl"))).toEqual([
      ["Consulta", "geradores"],
      ["Modo", "Densa"],
      ["Modelo", "bge-m3"],
      ["Rerank", "Não"],
      ["Filtros", "Nenhum"],
      ["Resultados", "0 (limite de 10)"],
      ["Tempo da busca", "12 ms"],
    ]);
  });

  test("mudar os campos sem enviar não muda o resumo; desfazer tira o aviso", async ({ page }) => {
    await interceptarBusca(page, (rota) => json(rota, respostaAo(rota, RESULTADOS)));
    const filtros = { ...FILTROS, areas: ["Obra pública", "Obra  pública "] };
    await abrir(page, "/", { filtros });
    await page.getByLabel("Área").selectOption({ index: 1 });
    await enviar(page);
    await expect(resumo(page)).toContainText("ModoDensa");

    const modo = page.getByLabel("Modo");
    await modo.selectOption("lexical");
    await expect(pendencia(page)).toBeVisible();
    await expect(resumo(page)).toContainText("ModoDensa");
    await expect(resumo(page)).toContainText("similaridade de cosseno");
    await expect(page.getByRole("listitem")).toHaveCount(3);
    await modo.selectOption("densa");
    await expect(pendencia(page)).toHaveCount(0);

    // Cada parâmetro efetivo conta, até a diferença de espaços entre duas áreas.
    const mudancas: [string, () => Promise<unknown>, () => Promise<unknown>][] = [
      [
        "consulta",
        () => page.getByLabel("Consulta").fill("outra"),
        () => page.getByLabel("Consulta").fill("geradores"),
      ],
      [
        "modelo",
        () => page.getByLabel("Modelo").selectOption("e5-base"),
        () => page.getByLabel("Modelo").selectOption("bge-m3"),
      ],
      [
        "área",
        () => page.getByLabel("Área").selectOption({ index: 2 }),
        () => page.getByLabel("Área").selectOption({ index: 1 }),
      ],
      [
        "ano",
        () => page.getByLabel("Ano inicial").fill("2019"),
        () => page.getByLabel("Ano inicial").fill(""),
      ],
    ];
    for (const [nome, mudar, desfazer] of mudancas) {
      await mudar();
      await expect(pendencia(page), nome).toBeVisible();
      await desfazer();
      await expect(pendencia(page), nome).toHaveCount(0);
    }

    await modo.selectOption("hibrida");
    await page.getByLabel("Reordenar com rerank").check();
    await enviar(page);
    await expect(resumo(page)).toContainText("RerankSim");
    await expect(resumo(page)).toContainText("cross-encoder");
    await page.getByLabel("Reordenar com rerank").uncheck();
    await expect(pendencia(page)).toBeVisible();
  });

  test("editar durante a espera e respostas fora de ordem não trocam a origem da lista", async ({
    page,
  }) => {
    const presas: Route[] = [];
    await interceptarBusca(page, (rota) => presas.push(rota));
    await abrir(page, "/");
    await page.getByLabel("Área").selectOption("Contrato Administrativo");
    await enviar(page, "primeira");
    await expect.poll(() => presas.length).toBe(1);
    await page.getByLabel("Área").selectOption("Licitação");
    await enviar(page, "segunda");
    await expect.poll(() => presas.length).toBe(2);
    await page.getByLabel("Área").selectOption("");

    await json(presas[1], respostaAo(presas[1], [RESULTADOS[0]]));
    await expect(resumo(page)).toContainText("Consultasegunda");
    await expect(resumo(page)).toContainText("Área: Licitação");
    await expect(pendencia(page)).toBeVisible();
    // A primeira já foi cancelada: a resposta dela pode nem ser aceita pelo navegador.
    await json(presas[0], respostaAo(presas[0], RESULTADOS)).catch(() => {});
    await expect(page.getByRole("listitem")).toHaveCount(1);
    await expect(resumo(page)).toContainText("Consultasegunda");

    await page.getByLabel("Área").selectOption("Licitação");
    await expect(pendencia(page)).toHaveCount(0);
  });

  const incompativeis: [string, Record<string, unknown>][] = [
    ["modo desconhecido", { modo: "semântica" }],
    ["densa sem modelo", { modelo: null }],
    ["lexical com modelo", { modo: "lexical" }],
    ["rerank em texto", { modo: "hibrida", rerank: "true" }],
    ["rerank fora da híbrida", { rerank: true }],
    ["k ausente", { k: undefined }],
    ["k fracionário", { k: 9.5 }],
  ];
  for (const [nome, metadados] of incompativeis) {
    test(`metadados incompatíveis (${nome}): erro, sem resumo nem lista`, async ({ page }) => {
      await interceptarBusca(page, (rota) => json(rota, { ...RESPOSTA, ...metadados }));
      await abrir(page, "/");
      await enviar(page);
      await expect(alertas(page)).toHaveText([INESPERADA]);
      await expect(resumo(page)).toHaveCount(0);
      await expect(page.getByRole("listitem")).toHaveCount(0);
    });
  }
});

test.describe("parâmetros", () => {
  test("começa com os padrões da API e sem filtros na requisição", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    await abrir(page, "/");

    await expect(page.locator("html")).toHaveAttribute("lang", "pt-BR");
    await expect(page.getByLabel("Modo")).toHaveValue("densa");
    await expect(page.getByLabel("Modelo")).toHaveValue("bge-m3");
    await expect(page.getByLabel("Reordenar com rerank")).not.toBeChecked();
    await expect(page.getByLabel("Reordenar com rerank")).toBeDisabled();
    await expect(page.getByLabel("Área")).toHaveValue("");
    await expect(page.getByLabel("Tema")).toHaveValue("");
    await expect(page.getByLabel("Ano inicial")).toHaveValue("");
    await expect(page.getByLabel("Ano final")).toHaveValue("");
    await expect(estado(page)).toHaveText(DICA_INICIAL);
    expect(recebidas).toEqual([]);

    await enviar(page, "geradores à noite");
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual(["?q=geradores+%C3%A0+noite&modo=densa&modelo=bge-m3"]);
  });

  test("oferece os valores da API e envia todos os filtros preenchidos", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    await abrir(page, "/");

    await expect(page.getByLabel("Área").locator("option")).toHaveText([
      "Todas as áreas",
      ...FILTROS.areas,
    ]);
    await expect(page.getByLabel("Tema").locator("option")).toHaveText([
      "Todos os temas",
      ...FILTROS.temas,
    ]);
    await page.getByLabel("Modo").selectOption("hibrida");
    await page.getByLabel("Modelo").selectOption("e5-base");
    await page.getByLabel("Reordenar com rerank").check();
    await page.getByLabel("Área").selectOption("Licitação");
    await page.getByLabel("Tema").selectOption("Execução & Medição");
    await page.getByLabel("Ano inicial").fill("2019");
    await page.getByLabel("Ano final").fill("2024");
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual([
      "?q=geradores&modo=hibrida&modelo=e5-base&area=Licita%C3%A7%C3%A3o" +
        "&tema=Execu%C3%A7%C3%A3o+%26+Medi%C3%A7%C3%A3o&ano_de=2019&ano_ate=2024&rerank=true",
    ]);
  });

  test("envia só o filtro preenchido", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    await abrir(page, "/");
    await page.getByLabel("Ano final").fill("2020");
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual(["?q=geradores&modo=densa&modelo=bge-m3&ano_ate=2020"]);
  });

  test("envia área e tema com os espaços que a API listou", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    const filtros = { ...FILTROS, areas: ["Obra  pública "], temas: [" Medição  final"] };
    await abrir(page, "/", { filtros });
    await page.getByLabel("Área").selectOption({ index: 1 });
    await page.getByLabel("Tema").selectOption({ index: 1 });
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual([
      "?q=geradores&modo=densa&modelo=bge-m3&area=Obra++p%C3%BAblica+&tema=+Medi%C3%A7%C3%A3o++final",
    ]);
  });

  test("modelo indisponível aparece desabilitado", async ({ page }) => {
    await abrir(page, "/");
    const opcoes = page.getByLabel("Modelo").locator("option");
    await expect(opcoes).toHaveText(["e5-base", "bge-m3", "jina (indisponível)"]);
    await expect(opcoes.nth(0)).toBeEnabled();
    await expect(opcoes.nth(1)).toBeEnabled();
    await expect(opcoes.nth(2)).toBeDisabled();
  });

  test("sem o bge-m3, entra o primeiro modelo disponível", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    const [e5, bge, jina] = MODELOS;
    await abrir(page, "/", { modelos: [jina, { ...bge, disponivel: false }, e5] });
    await expect(page.getByLabel("Modelo")).toHaveValue("e5-base");
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual(["?q=geradores&modo=densa&modelo=e5-base"]);
  });

  test("sem nenhum modelo disponível, não envia um indisponível", async ({ page }) => {
    const detalhe = "modelo desconhecido ou sem carga ativa; disponíveis: nenhum";
    const recebidas = await interceptarBusca(page, comErro(422, detalhe));
    await abrir(page, "/", { modelos: MODELOS.map((m) => ({ ...m, disponivel: false })) });
    await expect(page.getByLabel("Modelo")).toHaveValue("");
    await enviar(page);
    await expect(alertas(page)).toHaveText([detalhe]);
    expect(recebidas).toEqual(["?q=geradores&modo=densa"]);
  });

  for (const [modo, query] of [
    ["lexical", "?q=geradores&modo=lexical"],
    ["densa", "?q=geradores&modo=densa&modelo=bge-m3"],
  ]) {
    test(`sair da híbrida para a ${modo} desmarca e desabilita o rerank`, async ({ page }) => {
      const recebidas = await interceptarBusca(page, comResultados);
      await abrir(page, "/");
      const rerank = page.getByLabel("Reordenar com rerank");
      await page.getByLabel("Modo").selectOption("hibrida");
      await expect(rerank).toBeEnabled();
      await expect(rerank).not.toBeChecked();
      await rerank.check();

      await page.getByLabel("Modo").selectOption(modo);
      await expect(rerank).not.toBeChecked();
      await expect(rerank).toBeDisabled();
      await enviar(page);
      await expect(page.getByRole("listitem")).toHaveCount(3);
      expect(recebidas).toEqual([query]);

      await page.getByLabel("Modo").selectOption("hibrida");
      await expect(rerank).toBeEnabled();
      await expect(rerank).not.toBeChecked();
    });
  }
});

test.describe("erros", () => {
  // Corpos copiados das respostas da API a estas entradas.
  test("422 em lista: consulta vazia, ao lado da consulta", async ({ page }) => {
    const msg = "Value should have at least 1 item after validation, not 0";
    await interceptarBusca(page, comErro(422, [{ loc: ["query", "q"], msg }]));
    await abrir(page, "/");
    await enviar(page, "   ");
    await esperarErroNoCampo(page.getByLabel("Consulta"), msg);
    await expect(estado(page)).toHaveText("Corrija o campo marcado e busque de novo.");
    await expect(alertas(page)).toHaveCount(0);
    await expect(page.locator("[aria-invalid]")).toHaveCount(1);
  });

  test("422 em lista: intervalo invertido, ao lado do ano inicial; some no acerto", async ({
    page,
  }) => {
    const msg = "ano_de deve ser menor ou igual a ano_ate";
    await interceptarBusca(page, comErro(422, [{ loc: ["query", "ano_de"], msg }]));
    await abrir(page, "/");
    await page.getByLabel("Ano inicial").fill("2020");
    await page.getByLabel("Ano final").fill("2019");
    await enviar(page);
    await esperarErroNoCampo(page.getByLabel("Ano inicial"), msg);
    await expect(alertas(page)).toHaveCount(0);

    await interceptarBusca(page, comResultados);
    await page.getByLabel("Ano final").fill("2021");
    await page.getByRole("button", { name: "Buscar" }).click();
    await expect(page.getByRole("listitem")).toHaveCount(3);
    await expect(page.locator("[aria-invalid]")).toHaveCount(0);
    await expect(page.getByText(msg)).toHaveCount(0);
  });

  test("422 em lista: dois campos e um item sem campo na página", async ({ page }) => {
    const deAno = "Input should be a valid integer, unable to parse string as an integer";
    const ateAno = "Input should be less than or equal to 9999";
    const k = "Input should be less than or equal to 50";
    await interceptarBusca(
      page,
      comErro(422, [
        { loc: ["query", "ano_de"], msg: deAno },
        { loc: ["query", "ano_ate"], msg: ateAno },
        { loc: ["query", "k"], msg: k },
      ]),
    );
    await abrir(page, "/");
    await page.getByLabel("Ano inicial").fill("abc");
    await page.getByLabel("Ano final").fill("10000");
    await enviar(page);
    await esperarErroNoCampo(page.getByLabel("Ano inicial"), deAno);
    await expect(page.getByLabel("Ano final")).toHaveAccessibleDescription(`O último é 2024. ${ateAno}`);
    await expect(alertas(page)).toHaveText([k]);
  });

  test("422 em lista: todos os itens aparecem, no mesmo campo ou sem campo", async ({ page }) => {
    await interceptarBusca(
      page,
      comErro(422, [
        { loc: ["query", "ano_de"], msg: "primeira do campo" },
        { loc: ["query", "ano_de"], msg: "segunda do campo" },
        { loc: ["query", "k"], msg: "primeira geral" },
        { loc: ["query"], msg: "segunda geral" },
      ]),
    );
    await abrir(page, "/");
    await enviar(page);
    await esperarErroNoCampo(
      page.getByLabel("Ano inicial"),
      "primeira do campo; segunda do campo",
    );
    await expect(alertas(page)).toHaveText(["primeira geral", "segunda geral"]);
  });

  for (const [campo, rotulo] of [
    ["modo", "Modo"],
    ["modelo", "Modelo"],
    ["rerank", "Reordenar com rerank"],
    ["area", "Área"],
    ["tema", "Tema"],
  ]) {
    test(`422 em lista: ${campo}, ao lado do seu campo`, async ({ page }) => {
      const msg = `valor recusado em ${campo}`;
      await interceptarBusca(page, comErro(422, [{ loc: ["query", campo], msg }]));
      await abrir(page, "/");
      await page.getByLabel("Modo").selectOption("hibrida");
      await enviar(page);
      await esperarErroNoCampo(page.getByLabel(rotulo), msg);
      await expect(page.locator("[aria-invalid]")).toHaveCount(1);
      await expect(alertas(page)).toHaveCount(0);
    });
  }

  test("422 com texto e 503 vão para o alerta", async ({ page }) => {
    const detalhe = "modelo desconhecido ou sem carga ativa; disponíveis: bge-m3";
    await interceptarBusca(page, comErro(422, detalhe));
    await abrir(page, "/");
    await enviar(page);
    await expect(alertas(page)).toHaveText([detalhe]);
    await expect(estado(page)).toHaveText("");

    await interceptarBusca(page, comErro(503, "modelo de rerank indisponível"));
    await enviar(page);
    await expect(alertas(page)).toHaveText(["modelo de rerank indisponível"]);
    await expect(page.locator("main [data-slot=alert]")).toHaveCount(1);
    // Um alerta dentro de outro seria lido duas vezes.
    await expect(page.locator("[role=alert] [role=alert]")).toHaveCount(0);
    await expect(page.locator("[aria-invalid]")).toHaveCount(0);
  });

  const html = (status: number) => (rota: Route) =>
    rota.fulfill({
      status,
      contentType: "text/html",
      body: "<h1>Bad Gateway</h1>",
      headers: { "access-control-allow-origin": "*" },
    });
  const formatos: [string, (rota: Route) => unknown][] = [
    ["detail objeto", comErro(500, { codigo: 7 })],
    ["detail vazio", comErro(422, [])],
    ["detail em branco", comErro(503, " ")],
    ["item sem msg legível", comErro(422, [{ loc: ["query", "q"], msg: { pt: "não" } }])],
    ["item nulo", comErro(422, [null])],
    ["corpo null", (rota) => json(rota, null, 500)],
    ["HTML com 502", html(502)],
    ["HTML com 200", html(200)],
    ["200 sem resultados", (rota) => json(rota, { status: "ok" })],
    [
      "200 com objeto no lugar de texto",
      (rota) => json(rota, { ...RESPOSTA, resultados: [{ ...RESULTADOS[0], tema: { id: 1 } }] }),
    ],
  ];
  for (const [nome, responder] of formatos) {
    test(`formato desconhecido (${nome}) dá aviso genérico e a página segue`, async ({ page }) => {
      const falhas: Error[] = [];
      page.on("pageerror", (falha) => falhas.push(falha));
      await interceptarBusca(page, responder);
      await abrir(page, "/");
      await enviar(page);
      await expect(alertas(page)).toHaveText([INESPERADA]);

      await interceptarBusca(page, comResultados);
      await enviar(page);
      await expect(page.getByRole("listitem")).toHaveCount(3);
      await expect(alertas(page)).toHaveCount(0);
      expect(falhas).toEqual([]);
    });
  }

  test("falha de rede avisa que a API está indisponível", async ({ page }) => {
    await interceptarBusca(page, (rota) => rota.abort("connectionrefused"));
    await abrir(page, "/");
    await enviar(page);
    await expect(alertas(page)).toHaveText(["API indisponível"]);
  });

  test("sem /filtros e /modelos, avisa e ainda busca", async ({ page }) => {
    const detail = "dados ainda não ingeridos";
    await page.route(`${API}/filtros`, (rota) => json(rota, { detail }, 503));
    await page.route(`${API}/modelos`, (rota) => rota.abort("connectionrefused"));
    const recebidas = await interceptarBusca(page, comResultados);
    await page.goto("/");
    await expect(alertas(page)).toHaveText([
      "Os modelos não carregaram: API indisponível",
      `Áreas e temas não carregaram: ${detail}`,
    ]);
    await page.getByLabel("Ano inicial").fill("2019");
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual(["?q=geradores&modo=densa&modelo=bge-m3&ano_de=2019"]);
  });

  test("a mesma falha nas duas leituras é um só aviso; tentar de novo repete só o que falhou", async ({
    page,
  }) => {
    const leituras: string[] = [];
    const responder: Record<string, (rota: Route) => unknown> = {
      "/filtros": comErro(503, "banco indisponível"),
      "/modelos": comErro(503, "banco indisponível"),
    };
    await page.route(/:8000\/(filtros|modelos)$/, (rota) => {
      const caminho = new URL(rota.request().url()).pathname;
      leituras.push(caminho);
      return responder[caminho](rota);
    });
    const buscas = await interceptarBusca(page, comResultados);
    await page.goto("/");
    await expect(alertas(page)).toHaveText([
      "Modelos, áreas e temas não carregaram: banco indisponível",
    ]);
    expect(leituras.sort()).toEqual(["/filtros", "/modelos"]);

    await page.getByLabel("Consulta").fill("geradores à noite");
    await page.getByLabel("Modo").selectOption("hibrida");
    await page.getByLabel("Reordenar com rerank").check();
    await page.getByLabel("Ano inicial").fill("2019");
    const repetir = page.getByRole("button", { name: "Tentar novamente" });

    // Os modelos voltam e os filtros não: sobra o aviso deles, com a causa nova.
    leituras.length = 0;
    responder["/modelos"] = (rota) => json(rota, MODELOS);
    responder["/filtros"] = (rota) => rota.abort("connectionrefused");
    await repetir.click();
    await expect(alertas(page)).toHaveText(["Áreas e temas não carregaram: API indisponível"]);
    await expect(page.getByLabel("Modelo").locator("option")).toHaveCount(3);
    expect(leituras.sort()).toEqual(["/filtros", "/modelos"]);

    leituras.length = 0;
    responder["/filtros"] = (rota) => json(rota, FILTROS);
    await repetir.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
    await expect(alertas(page)).toHaveCount(0);
    await expect(repetir).toHaveCount(0);
    expect(leituras).toEqual(["/filtros"]);
    // O foco continua no mesmo ponto do formulário.
    await expect(page.getByRole("button", { name: "Opções carregadas" })).toBeFocused();
    await tab(page, page.getByLabel("Modo"));

    await expect(page.getByLabel("Consulta")).toHaveValue("geradores à noite");
    await expect(page.getByLabel("Modo")).toHaveValue("hibrida");
    await expect(page.getByLabel("Modelo")).toHaveValue("bge-m3");
    await expect(page.getByLabel("Reordenar com rerank")).toBeChecked();
    await expect(page.getByLabel("Ano inicial")).toHaveValue("2019");
    expect(buscas).toEqual([]);
  });

  test("as opções que chegam depois não puxam o foco nem a rolagem", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 500 });
    const presas: Route[] = [];
    let falhar = true;
    await interceptarBusca(page, comResultados);
    await page.route(`${API}/modelos`, (rota) => json(rota, MODELOS));
    await page.route(`${API}/filtros`, (rota) =>
      falhar ? comErro(503, "banco indisponível")(rota) : presas.push(rota),
    );
    const repetir = page.getByRole("button", { name: "Tentar novamente" });
    const carregadas = page.getByRole("button", { name: "Opções carregadas" });
    // Na tela, e não na página: o navegador compensa a altura do aviso que some.
    const terceiro = page.locator(".enunciado").nth(2);
    const altura = async () => (await terceiro.boundingBox())!.y;

    // Quem está digitando continua no campo.
    await page.goto("/");
    await expect(repetir).toBeVisible();
    falhar = false;
    await repetir.click();
    await enviar(page);
    await page.getByLabel("Consulta").focus();
    await expect.poll(() => presas.length).toBe(1);
    await json(presas[0], FILTROS);
    await expect(carregadas).toBeVisible();
    await expect(page.getByLabel("Consulta")).toBeFocused();

    // Quem clicou num texto do resultado, com o foco em lugar nenhum, continua onde estava.
    falhar = true;
    await page.reload();
    await expect(repetir).toBeVisible();
    falhar = false;
    await repetir.click();
    await enviar(page);
    await terceiro.click();
    await expect.poll(() => presas.length).toBe(2);
    const antes = await altura();
    expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(500);
    await json(presas[1], FILTROS);
    await expect(carregadas).toBeAttached();
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(ok)));
    expect(Math.abs((await altura()) - antes)).toBeLessThan(5);
    expect(await page.evaluate(() => document.activeElement === document.body)).toBe(true);
  });

  test("clique repetido em tentar de novo faz uma leitura por vez", async ({ page }) => {
    const presas: Route[] = [];
    let falhar = true;
    await page.route(`${API}/modelos`, (rota) => json(rota, MODELOS));
    await page.route(`${API}/filtros`, (rota) =>
      falhar ? comErro(503, "banco indisponível")(rota) : presas.push(rota),
    );
    await page.goto("/");
    await expect(alertas(page)).toHaveCount(1);
    falhar = false;
    await page.getByRole("button", { name: "Tentar novamente" }).dblclick();
    await expect(page.getByRole("button", { name: "Tentando…" })).toBeFocused();
    await expect(alertas(page)).toHaveCount(1);
    await expect.poll(() => presas.length).toBe(1);
    await json(presas[0], FILTROS);
    await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
    expect(presas).toHaveLength(1);
  });
});

test.describe("campos do shadcn/ui", () => {
  test("Espaço marca o rerank, e sair da híbrida limpa, desabilita e omite o controle", async ({
    page,
  }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    await abrir(page, "/");
    const modo = page.getByLabel("Modo");
    const rerank = page.getByLabel("Reordenar com rerank");
    const valorNoFormulario = () =>
      page.locator("form").evaluate((f) => new FormData(f as HTMLFormElement).get("rerank"));
    await modo.selectOption("hibrida");
    await page.getByLabel("Modelo").focus();
    await tab(page, rerank);
    await page.keyboard.press("Space");
    await expect(rerank).toBeChecked();
    expect(await valorNoFormulario()).toBe("on");
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);

    await modo.selectOption("densa");
    await expect(rerank).not.toBeChecked();
    await expect(rerank).toBeDisabled();
    expect(await valorNoFormulario()).toBeNull();
    await enviar(page);
    await expect.poll(() => recebidas).toEqual([
      "?q=geradores&modo=hibrida&modelo=bge-m3&rerank=true",
      "?q=geradores&modo=densa&modelo=bge-m3",
    ]);
  });

  test("lista de modelos vazia não é falha: sem aviso e sem modelo no envio", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    await abrir(page, "/", { modelos: [] });
    await expect(page.getByLabel("Modelo").locator("option")).toHaveText([
      "Nenhum modelo disponível",
    ]);
    await expect(alertas(page)).toHaveCount(0);
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual(["?q=geradores&modo=densa"]);
  });

  test("422 em seletor e em ano a 375 × 500: foco no primeiro, tudo visível, some no acerto", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 500 });
    await interceptarBusca(
      page,
      comErro(422, [
        { loc: ["query", "ano_ate"], msg: "ano recusado" },
        { loc: ["query", "modo"], msg: "modo recusado" },
      ]),
    );
    await abrir(page, "/");
    await enviar(page);
    const modo = page.getByLabel("Modo");
    await esperarErroNoCampo(modo, "modo recusado");
    await conferirErroNoCampo(page.getByLabel("Ano final"), "ano recusado");
    await expect(page.locator("[aria-invalid]")).toHaveCount(2);
    for (const parte of [
      page.locator("label[for=modo]"),
      modo,
      page.getByText("Compara o significado do texto."),
      page.getByText("modo recusado"),
    ])
      await expect(parte).toBeInViewport({ ratio: 1 });

    await interceptarBusca(page, comResultados);
    await modo.selectOption("lexical");
    await enviar(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    await expect(page.locator("[aria-invalid]")).toHaveCount(0);
    await expect(page.getByText("recusado")).toHaveCount(0);
  });
});

test.describe("acessibilidade", () => {
  test("busca completa só com o teclado", async ({ page }) => {
    const recebidas = await interceptarBusca(page, comResultados);
    await abrir(page, "/");
    const navegacao = page.getByRole("navigation", { name: "Páginas" });
    await tab(page, navegacao.getByRole("link", { name: "Busca" }));
    await tab(page, navegacao.getByRole("link", { name: "Pergunta" }));
    await tab(page, page.getByLabel("Consulta"));
    await page.keyboard.type("geradores");
    await tab(page, page.getByRole("button", { name: /^Usar exemplo/ }));
    await tab(page, page.getByLabel("Modo"));
    await page.keyboard.type("H");
    await expect(page.getByLabel("Modo")).toHaveValue("hibrida");
    await tab(page, page.getByLabel("Modelo"));
    await tab(page, page.getByLabel("Reordenar com rerank"));
    await page.keyboard.press("Space");
    await tab(page, page.getByLabel("Área"));
    await page.keyboard.type("L");
    await tab(page, page.getByLabel("Tema"));
    await tab(page, page.getByLabel("Ano inicial"));
    await page.keyboard.type("2019");
    await tab(page, page.getByLabel("Ano final"));
    await tab(page, page.getByRole("button", { name: "Buscar" }));
    await page.keyboard.press("Enter");

    await expect(page.getByRole("listitem")).toHaveCount(3);
    expect(recebidas).toEqual([
      "?q=geradores&modo=hibrida&modelo=bge-m3&area=Licita%C3%A7%C3%A3o&ano_de=2019&rerank=true",
    ]);
  });

  test("todo campo tem um label visível", async ({ page }) => {
    await abrir(page, "/");
    // O Checkbox tem ainda um input oculto, só para o envio: contam os controles acessíveis.
    const campos = page
      .getByRole("searchbox")
      .or(page.getByRole("combobox"))
      .or(page.getByRole("checkbox"))
      .or(page.getByRole("textbox"));
    await expect(campos).toHaveCount(8);
    for (const campo of await campos.all()) {
      const id = await campo.getAttribute("id");
      await expect(page.locator(`label[for="${id}"]`)).toBeVisible();
    }
  });

  for (const [largura, altura] of [
    [1280, 800],
    [375, 812],
  ]) {
    test(`axe e largura em ${largura} px: inicial, resultados e erros`, async ({ page }) => {
      await page.setViewportSize({ width: largura, height: altura });
      const cabe = () =>
        page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
      await abrir(page, "/", {
        filtros: { ...FILTROS, temas: ["Tema fictício com um nome bem comprido ".repeat(4)] },
      });
      await conferirAcessibilidade(page);
      expect(await cabe()).toBe(true);

      const comprido = { ...RESULTADOS[0], documento_id: "20099", enunciado: "a".repeat(200) };
      await interceptarBusca(page, (rota) =>
        json(rota, { ...RESPOSTA, resultados: [...RESULTADOS, comprido] }),
      );
      await enviar(page);
      await expect(page.getByRole("listitem")).toHaveCount(4);
      await conferirAcessibilidade(page);
      expect(await cabe()).toBe(true);

      await interceptarBusca(
        page,
        comErro(422, [
          { loc: ["query", "ano_ate"], msg: "Input should be greater than or equal to 1" },
          { loc: ["query", "k"], msg: "Input should be less than or equal to 50" },
        ]),
      );
      await enviar(page);
      await expect(page.getByLabel("Ano final")).toHaveAttribute("aria-invalid", "true");
      await expect(alertas(page)).toHaveCount(1);
      await conferirAcessibilidade(page);
      expect(await cabe()).toBe(true);
    });
  }
});
