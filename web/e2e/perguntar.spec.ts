import type { Page, Route } from "@playwright/test";
import type { Documento, RespostaPergunta } from "@/lib/api";
import {
  abrir,
  API,
  botaoFiltros,
  conferirAcessibilidade,
  conferirErroAntesDoQuadro,
  conferirErroNoCampo as esperarErroNoCampo,
  expect,
  FILTROS,
  json,
  pares,
  tab,
  test,
} from "./api";

const DOCUMENTOS: Documento[] = [
  {
    id: "30012",
    numacordao: "412",
    anoacordao: 2018,
    area: "Licitação",
    tema: "Dispensa",
    enunciado: "Texto fictício: a troca do telhado da escola exige três orçamentos datados.",
    excerto: "Trecho fictício do voto.\nO gestor juntou só um orçamento [2] ao processo.",
  },
  {
    id: "30045",
    numacordao: null,
    anoacordao: null,
    area: null,
    tema: null,
    enunciado: "Texto fictício: o fiscal registra <b>por escrito</b> o atraso da entrega.",
    excerto: null,
  },
  {
    id: "30078",
    numacordao: "2290",
    anoacordao: 2022,
    area: "Contrato Administrativo",
    tema: "Execução & Medição",
    enunciado: "Texto fictício: a multa por atraso depende de aviso prévio à empresa.",
    excerto: "palavra ".repeat(3000).trim(),
  },
];
const PERGUNTA = "O telhado da escola precisa de orçamentos?";
const RECUSA = "Não encontrei base na jurisprudência recuperada para responder a esta pergunta.";
const DICA_INICIAL = "Escreva uma pergunta para receber uma resposta com fontes.";
const ESPERA =
  "Buscando acórdãos e escrevendo a resposta. Isso pode levar dezenas de segundos…";
const SEM_FONTE = "Esta resposta não tem fonte: ela não cita nenhum dos acórdãos recuperados.";
const SO_COM_LINK = "Só os números com link têm acórdão.";
const PENDENTE =
  "Alterações ainda não aplicadas. O que está abaixo é da execução descrita aqui.";
const INESPERADA = "A API deu uma resposta que esta página não reconhece.";

/** Resposta no formato da API: `citados` são os números que ela validou, na ordem do texto. */
function comTexto(resposta: string, citados: number[], total = 3): RespostaPergunta {
  const documentos = DOCUMENTOS.slice(0, total);
  return {
    pergunta: PERGUNTA,
    resposta,
    citacoes: citados.map((n) => {
      const { id, numacordao, anoacordao } = documentos[n - 1];
      return { n, documento_id: id, numacordao, anoacordao };
    }),
    documentos,
    recusou: false,
    sem_citacao: citados.length === 0,
    citacoes_invalidas: 0,
    modelo_llm: "provedor/modelo:free",
    uso: { tokens_entrada: 850, tokens_saida: 40, do_cache: false, geracao_id: "geracao-1" },
  };
}
const RESPOSTA = comTexto("São três orçamentos [1]. O atraso fica registrado [2].", [1, 2]);

/** Atende /perguntar e devolve a lista dos corpos JSON recebidos. */
async function interceptar(page: Page, responder: (rota: Route) => unknown) {
  const recebidos: unknown[] = [];
  await page.route(`${API}/perguntar`, async (rota) => {
    expect(rota.request().method()).toBe("POST");
    expect(rota.request().headers()["content-type"]).toBe("application/json");
    recebidos.push(rota.request().postDataJSON());
    await responder(rota);
  });
  return recebidos;
}

const com = (resposta: unknown) => (rota: Route) => json(rota, resposta);
const comErro = (status: number, detail: unknown) => (rota: Route) => json(rota, { detail }, status);

async function enviar(page: Page, pergunta = PERGUNTA) {
  await page.getByLabel("Pergunta").fill(pergunta);
  await page.getByRole("button", { name: "Perguntar" }).click();
}

const estado = (page: Page) => page.getByRole("status");
const alertas = (page: Page) => page.locator("main").getByRole("alert").locator("p");
const texto = (page: Page) => page.locator(".resposta");
const resumo = (page: Page) => page.getByRole("region", { name: "O que foi enviado" });
const cartoes = (page: Page) => page.locator("main li");

/** Texto e destino de cada link da resposta, na ordem. */
const links = (page: Page) =>
  texto(page)
    .getByRole("link")
    .evaluateAll((as) => as.map((a) => [a.textContent, a.getAttribute("href")]));
const idsDosCartoes = (page: Page) => cartoes(page).evaluateAll((lis) => lis.map((li) => li.id));

test.describe("requisição", () => {
  test("sem filtros, o corpo só tem a pergunta", async ({ page }) => {
    const recebidos = await interceptar(page, com(RESPOSTA));
    await abrir(page, "/perguntar");
    await expect(estado(page)).toHaveText(DICA_INICIAL);
    await expect(page.getByLabel("Pergunta")).toHaveAccessibleDescription(
      "A pergunta e os trechos recuperados vão para um provedor externo de LLM, que pode " +
        "registrar o conteúdo. Não envie dados pessoais nem sigilosos.",
    );
    expect(recebidos).toEqual([]);
    await enviar(page, "Primeira linha\nsegunda linha?");
    await expect(estado(page)).toHaveText("A resposta cita 2 acórdãos.");
    expect(recebidos).toEqual([{ pergunta: "Primeira linha\nsegunda linha?" }]);
  });

  test("envia os quatro filtros, com os anos como inteiros", async ({ page }) => {
    const recebidos = await interceptar(page, com(RESPOSTA));
    await abrir(page, "/perguntar");
    await page.getByLabel("Área").selectOption("Licitação");
    await page.getByLabel("Tema").selectOption("Execução & Medição");
    await page.getByLabel("Ano inicial").fill("2019");
    await page.getByLabel("Ano final").fill(" 2024 ");
    await enviar(page);
    await expect(cartoes(page)).toHaveCount(2);
    expect(recebidos).toEqual([
      {
        pergunta: PERGUNTA,
        area: "Licitação",
        tema: "Execução & Medição",
        ano_de: 2019,
        ano_ate: 2024,
      },
    ]);
  });

  test("envia só o filtro preenchido", async ({ page }) => {
    const recebidos = await interceptar(page, com(RESPOSTA));
    await abrir(page, "/perguntar");
    await page.getByLabel("Tema").selectOption("Dispensa");
    await enviar(page);
    await expect(cartoes(page)).toHaveCount(2);
    expect(recebidos).toEqual([{ pergunta: PERGUNTA, tema: "Dispensa" }]);
  });

  test("envia área e tema com os espaços que a API listou", async ({ page }) => {
    const recebidos = await interceptar(page, com(RESPOSTA));
    const filtros = { ...FILTROS, areas: ["Obra  pública "], temas: [" Medição  final"] };
    await abrir(page, "/perguntar", { filtros });
    await page.getByLabel("Área").selectOption({ index: 1 });
    await page.getByLabel("Tema").selectOption({ index: 1 });
    await enviar(page);
    await expect(cartoes(page)).toHaveCount(2);
    expect(recebidos).toEqual([
      { pergunta: PERGUNTA, area: "Obra  pública ", tema: " Medição  final" },
    ]);
  });

  // Infinity viraria null no JSON, e a API responderia sem o filtro.
  for (const ano of ["abc", "2019.5", "2e3", "9".repeat(400)]) {
    test(`ano que não é inteiro exato vai como digitado: ${ano.slice(0, 8)}`, async ({ page }) => {
      const recebidos = await interceptar(page, com(RESPOSTA));
      await abrir(page, "/perguntar");
      await page.getByLabel("Ano inicial").fill(ano);
      await page.getByLabel("Ano final").fill("-1");
      await enviar(page);
      await expect(cartoes(page)).toHaveCount(2);
      expect(recebidos).toEqual([{ pergunta: PERGUNTA, ano_de: ano, ano_ate: -1 }]);
    });
  }
});

test.describe("citações", () => {
  const LONGO = "1".repeat(5000);
  const casos: [string, RespostaPergunta, [string, string][], string[]][] = [
    ["[2]", comTexto("Fica registrado [2].", [2]), [["2", "#doc-2"]], ["doc-2"]],
    [
      "[1, 2]",
      comTexto("Vale nos dois casos [1, 2].", [1, 2]),
      [["1", "#doc-1"], ["2", "#doc-2"]],
      ["doc-1", "doc-2"],
    ],
    [
      "[1][2]",
      comTexto("Vale nos dois casos [1][2].", [1, 2]),
      [["1", "#doc-1"], ["2", "#doc-2"]],
      ["doc-1", "doc-2"],
    ],
    [
      "[1, 3][2] com duas fontes",
      { ...comTexto("Vale nos dois casos [1, 3][2].", [1, 2], 2), citacoes_invalidas: 1 },
      [["1", "#doc-1"], ["2", "#doc-2"]],
      ["doc-1", "doc-2"],
    ],
    [
      "numeração do prompt com lacuna e citação repetida",
      comTexto("Aviso prévio [3]. Orçamentos [1]. De novo [3].", [3, 1]),
      [["3", "#doc-3"], ["1", "#doc-1"], ["3", "#doc-3"]],
      ["doc-1", "doc-3"],
    ],
    [
      "espaços, zeros à esquerda e quebras de linha",
      comTexto("Primeira  linha [01 ,\n 002].\n\nOutra linha [ 1 ] e [1,].", [1, 2]),
      [["01", "#doc-1"], ["002", "#doc-2"]],
      ["doc-1", "doc-2"],
    ],
    [
      "zero, número longo, faixa, letras e dígitos fora do ASCII",
      {
        ...comTexto(`Nada [0], [00], [${LONGO}], [1-2], [a1], [١], [²] e 1. Só [1].`, [1]),
        citacoes_invalidas: 3,
      },
      [["1", "#doc-1"]],
      ["doc-1"],
    ],
    [
      "documento_id de outra posição",
      {
        ...comTexto("Trocado [1], certo [2].", [1, 2]),
        citacoes: [
          { n: 1, documento_id: "30078", numacordao: "2290", anoacordao: 2022 },
          { n: 2, documento_id: "30045", numacordao: null, anoacordao: null },
        ],
      },
      [["2", "#doc-2"]],
      ["doc-2"],
    ],
    [
      "documento existente fora de citacoes, e citação além da lista",
      {
        ...comTexto("Um [1], dois [2], nove [9].", [1]),
        citacoes: [
          { n: 1, documento_id: "30012", numacordao: "412", anoacordao: 2018 },
          { n: 9, documento_id: "30099", numacordao: "9", anoacordao: 2009 },
        ],
      },
      [["1", "#doc-1"]],
      ["doc-1"],
    ],
  ];
  for (const [nome, resposta, esperados, ids] of casos) {
    test(nome, async ({ page }) => {
      await interceptar(page, com(resposta));
      await abrir(page, "/perguntar");
      await enviar(page);
      await expect(texto(page)).toBeVisible();
      expect(await links(page)).toEqual(esperados);
      expect(await idsDosCartoes(page)).toEqual(ids);
      // toHaveText juntaria os espaços: aqui o texto tem de ser o recebido, caractere a caractere.
      expect(await texto(page).evaluate((e) => e.textContent)).toBe(resposta.resposta);
      const invalidas = resposta.citacoes_invalidas;
      const citados = ids.length === 1 ? "1 acórdão" : "2 acórdãos";
      await expect(estado(page)).toHaveText(
        invalidas
          ? `${citados} ${ids.length === 1 ? "citado" : "citados"} · ${invalidas} ` +
              `${invalidas === 1 ? "referência" : "referências"} sem correspondência. ${SO_COM_LINK}`
          : `A resposta cita ${citados}.`,
      );
    });
  }

  test("as quebras de linha aparecem e o HTML da resposta é só texto", async ({ page }) => {
    const resposta = 'Um <img src="x" onerror="alert(1)">\n<a href="/x">dois</a>\n\n**três** [1]';
    await interceptar(page, com(comTexto(resposta, [1])));
    await abrir(page, "/perguntar");
    await enviar(page);
    await expect(texto(page)).toBeVisible();
    expect(await texto(page).evaluate((e) => (e as HTMLElement).innerText)).toBe(resposta);
    expect(await texto(page).locator("*").evaluateAll((es) => es.map((e) => e.outerHTML))).toEqual([
      '<a href="#doc-1" aria-label="Documento 1">1</a>',
    ]);
  });

  test("cartões com todos os campos e excerto recolhido", async ({ page }) => {
    await interceptar(page, com(comTexto("Tudo [1, 2, 3].", [1, 2, 3])));
    await abrir(page, "/perguntar");
    await enviar(page);
    await expect(cartoes(page).getByRole("heading")).toHaveText([
      "1 Acórdão 412/2018",
      "2 Acórdão sem número/sem ano",
      "3 Acórdão 2290/2022",
    ]);
    await expect(page.locator(".enunciado")).toHaveText(DOCUMENTOS.map((d) => d.enunciado));
    await expect(cartoes(page).locator("dl")).toHaveText([
      "ÁreaLicitaçãoTemaDispensa",
      "ÁreaNão informadaTemaNão informado",
      "ÁreaContrato AdministrativoTemaExecução & Medição",
    ]);
    await expect(page.locator("li > [data-slot=card]")).toHaveCount(3);
    await expect(cartoes(page).nth(1).locator("details")).toHaveCount(0);
    await expect(cartoes(page).getByRole("link")).toHaveCount(0); // o [2] do excerto não é citação

    const excerto = cartoes(page).first().locator(".excerto");
    await expect(excerto).toBeHidden();
    await cartoes(page).first().getByText("Excerto do acórdão").click();
    await expect(excerto).toBeVisible();
    expect(await excerto.evaluate((e) => (e as HTMLElement).innerText)).toBe(DOCUMENTOS[0].excerto);
  });

  for (const [largura, altura] of [
    [1280, 800],
    [375, 667],
  ]) {
    test(`em ${largura} px, clique e Enter levam ao cartão certo`, async ({ page }) => {
      await page.setViewportSize({ width: largura, height: altura });
      await interceptar(page, com(comTexto(`${"Linha.\n".repeat(30)}Fim [1], [3].`, [1, 3])));
      await abrir(page, "/perguntar");
      await enviar(page);
      const chegou = async (n: number) => {
        const cartao = page.locator(`#doc-${n}`);
        await expect(cartao).toBeFocused();
        // Uma propriedade por vez: cada navegador escreve o atalho `outline` numa ordem.
        await expect(cartao).toHaveCSS("outline-width", "3px");
        await expect(cartao).toHaveCSS("outline-style", "solid");
        await expect(cartao).toHaveCSS("outline-color", "rgb(42, 61, 181)");
        await expect(cartao.getByRole("heading")).toBeInViewport({ ratio: 1 });
        // O título está no topo da pilha: nada o cobre.
        expect(
          await cartao.getByRole("heading").evaluate((h) => {
            const { x, y } = h.getBoundingClientRect();
            return h.contains(document.elementFromPoint(x + 5, y + 5));
          }),
        ).toBe(true);
        await expect(page).toHaveURL(new RegExp(`/perguntar#doc-${n}$`));
      };
      const link = (n: number) => page.getByRole("link", { name: `Documento ${n}` });

      await link(3).click();
      await chegou(3);
      await link(1).focus();
      await page.keyboard.press("Enter");
      await chegou(1);
      await link(1).click(); // o endereço já é #doc-1, e o link ainda funciona
      await chegou(1);

      await page.goBack();
      await expect(texto(page)).toBeVisible();
      await expect(cartoes(page)).toHaveCount(2);
    });
  }
});

test.describe("procedência", () => {
  test("mostra o que foi enviado, mesmo depois de editar o rascunho", async ({ page }) => {
    await interceptar(page, com(RESPOSTA));
    await abrir(page, "/perguntar");
    await expect(resumo(page)).toHaveCount(0);
    await page.getByLabel("Área").selectOption("Licitação");
    await page.getByLabel("Ano final").fill("2024");
    await enviar(page);
    const enviados = [
      ["Pergunta", PERGUNTA],
      ["Filtros", "Área: Licitação · Ano final: 2024"],
      ["Modelo que respondeu", "provedor/modelo:free"],
    ];
    await expect(resumo(page)).toBeVisible();
    expect(await pares(resumo(page).locator("dl"))).toEqual(enviados);
    await expect(resumo(page).getByText(PENDENTE)).toHaveCount(0);

    // Cada edição avisa, e desfazê-la retira o aviso. Nada muda no que já foi respondido.
    const edicoes: [() => Promise<unknown>, () => Promise<unknown>][] = [
      [
        () => page.getByLabel("Pergunta").fill("Outra pergunta?"),
        () => page.getByLabel("Pergunta").fill(PERGUNTA),
      ],
      [
        () => page.getByLabel("Área").selectOption(""),
        () => page.getByLabel("Área").selectOption("Licitação"),
      ],
      [
        () => page.getByLabel("Tema").selectOption("Dispensa"),
        () => page.getByLabel("Tema").selectOption(""),
      ],
      [() => page.getByLabel("Ano final").fill("2023"), () => page.getByLabel("Ano final").fill("2024")],
    ];
    for (const [editar, desfazer] of edicoes) {
      await editar();
      await expect(resumo(page).getByText(PENDENTE)).toBeVisible();
      expect(await pares(resumo(page).locator("dl"))).toEqual(enviados);
      await expect(estado(page)).toHaveText("A resposta cita 2 acórdãos.");
      await expect(texto(page)).toHaveText(RESPOSTA.resposta);
      await desfazer();
      await expect(resumo(page).getByText(PENDENTE)).toHaveCount(0);
    }
  });

  test("o modelo é o que a API informa, e some quando nenhum respondeu", async ({ page }) => {
    await abrir(page, "/perguntar");
    const modelo = resumo(page).getByText("Modelo que respondeu");
    await interceptar(page, com({ ...RESPOSTA, modelo_llm: "outro-provedor/alternativo" }));
    await enviar(page);
    await expect(resumo(page)).toContainText("outro-provedor/alternativo");
    await expect(modelo).toBeVisible();

    const recusa = { ...comTexto(RECUSA, []), recusou: true, sem_citacao: false };
    await interceptar(page, com({ ...recusa, modelo_llm: null }));
    await enviar(page);
    await expect(estado(page)).toContainText(RECUSA);
    await expect(modelo).toHaveCount(0);
    expect(await pares(resumo(page).locator("dl"))).toEqual([
      ["Pergunta", PERGUNTA],
      ["Filtros", "Nenhum"],
    ]);

    // A recusa que o próprio LLM escreveu tem modelo.
    await interceptar(page, com(recusa));
    await enviar(page);
    await expect(resumo(page)).toContainText("provedor/modelo:free");
  });

  test("[1, 9][1]: um cartão, dois links, uma referência sem correspondência", async ({ page }) => {
    const resposta = { ...comTexto("Três orçamentos [1, 9][1].", [1], 1), citacoes_invalidas: 1 };
    await interceptar(page, com(resposta));
    await abrir(page, "/perguntar");
    await enviar(page);
    const aviso = `1 acórdão citado · 1 referência sem correspondência. ${SO_COM_LINK}`;
    await expect(estado(page)).toHaveText(aviso);
    await expect(estado(page)).toHaveCSS("background-color", "rgb(247, 195, 208)");
    await expect(page.getByText("sem correspondência")).toHaveCount(1);
    await expect(alertas(page)).toHaveCount(0);
    expect(await links(page)).toEqual([["1", "#doc-1"], ["1", "#doc-1"]]);
    expect(await idsDosCartoes(page)).toEqual(["doc-1"]);
    expect(await texto(page).evaluate((e) => e.textContent)).toBe(resposta.resposta);
    await expect(page.locator("main")).toContainText("não garante que ele a confirme");

    // As duas ocorrências levam à mesma fonte, e o excerto abre pelo teclado.
    for (const link of await page.getByRole("link", { name: "Documento 1" }).all()) {
      await link.focus();
      await page.keyboard.press("Enter");
      await expect(page.locator("#doc-1")).toBeFocused();
    }
    await tab(page, page.locator("#doc-1 summary"));
    await page.keyboard.press("Enter");
    await expect(page.locator("#doc-1 .excerto")).toBeVisible();
  });

  test("reenviar durante a espera troca pergunta, estado e fontes juntos", async ({ page }) => {
    const presas: Route[] = [];
    await interceptar(page, (rota) => presas.push(rota));
    await abrir(page, "/perguntar");
    await enviar(page, "primeira");
    await expect.poll(() => presas.length).toBe(1);
    await json(presas[0], { ...comTexto("Um [1].", [1]), pergunta: "primeira" });
    await expect(resumo(page)).toContainText("primeira");

    await enviar(page, "segunda");
    await expect.poll(() => presas.length).toBe(2);
    await enviar(page, "terceira");
    await expect.poll(() => presas.length).toBe(3);
    const nadaDaAnterior = async () => {
      await expect(estado(page)).toHaveText(ESPERA);
      await expect(resumo(page)).toHaveCount(0);
      await expect(texto(page)).toHaveCount(0);
      await expect(cartoes(page)).toHaveCount(0);
    };
    await nadaDaAnterior();
    await page.getByLabel("Tema").selectOption("Dispensa"); // editado durante a espera
    await json(presas[1], { ...comTexto("Dois [2].", [2]), pergunta: "segunda" });
    await nadaDaAnterior();
    await json(presas[2], {
      ...comTexto("Três [3] e [8].", [3]),
      pergunta: "terceira",
      citacoes_invalidas: 1,
    });
    await expect(texto(page)).toHaveText("Três [3] e [8].");
    expect(await pares(resumo(page).locator("dl"))).toEqual([
      ["Pergunta", "terceira"],
      ["Filtros", "Nenhum"],
      ["Modelo que respondeu", "provedor/modelo:free"],
    ]);
    await expect(resumo(page).getByText(PENDENTE)).toBeVisible();
    await expect(estado(page)).toContainText("1 acórdão citado · 1 referência");
    expect(await idsDosCartoes(page)).toEqual(["doc-3"]);
  });
});

test.describe("estados", () => {
  test("recusa é um aviso, sem resposta, links nem cartões", async ({ page }) => {
    await interceptar(page, com({ ...comTexto(RECUSA, []), recusou: true, sem_citacao: false }));
    await abrir(page, "/perguntar");
    await enviar(page);
    await expect(estado(page)).toHaveText(`${RECUSA} Mude a pergunta ou retire um filtro.`);
    await expect(estado(page)).toHaveCSS("background-color", "rgb(247, 195, 208)");
    await expect(texto(page)).toHaveCount(0);
    await expect(page.locator("main").getByRole("link")).toHaveCount(0);
    await expect(cartoes(page)).toHaveCount(0);
    await expect(alertas(page)).toHaveCount(0);
  });

  test("resposta sem citação ou só com citação inválida avisa que não tem fonte", async ({
    page,
  }) => {
    await interceptar(page, com(comTexto("Resposta sem apoio.", [])));
    await abrir(page, "/perguntar");
    await enviar(page);
    await expect(estado(page)).toHaveText(SEM_FONTE);
    await expect(estado(page)).toHaveCSS("background-color", "rgb(247, 195, 208)");
    await expect(texto(page)).toHaveText("Resposta sem apoio.");
    await expect(cartoes(page)).toHaveCount(0);

    await interceptar(page, com({ ...comTexto("Apoio falso [7].", []), citacoes_invalidas: 1 }));
    await enviar(page);
    await expect(texto(page)).toHaveText("Apoio falso [7].");
    await expect(estado(page)).toHaveText(SEM_FONTE);
    await expect(texto(page).getByRole("link")).toHaveCount(0);
  });

  test("a espera é explicada, e a resposta anterior não substitui a mais nova", async ({
    page,
  }) => {
    const presas: Route[] = [];
    await interceptar(page, (rota) => presas.push(rota));
    await abrir(page, "/perguntar");
    await enviar(page, "primeira");
    await expect(estado(page)).toHaveText(ESPERA);
    const animacao = () =>
      estado(page).evaluate((e) => getComputedStyle(e, "::before").animationName);
    expect(await animacao()).toBe("girar");
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await animacao()).toBe("none");
    await expect.poll(() => presas.length).toBe(1);
    await enviar(page, "segunda");
    await expect.poll(() => presas.length).toBe(2);

    await json(presas[0], comTexto("Resposta velha [1].", [1]));
    await expect(estado(page)).toHaveText(ESPERA);
    await expect(texto(page)).toHaveCount(0);

    await json(presas[1], comTexto("Resposta nova [2].", [2]));
    await expect(texto(page)).toHaveText("Resposta nova [2].");
    expect(await idsDosCartoes(page)).toEqual(["doc-2"]);
  });

  test("em 375 px, a espera e o começo da resposta entram na tela", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    const presas: Route[] = [];
    await interceptar(page, (rota) => presas.push(rota));
    await abrir(page, "/perguntar");
    await enviar(page);
    await expect(estado(page)).toHaveText(ESPERA);
    await expect(estado(page)).toBeInViewport({ ratio: 1 });
    await expect.poll(() => presas.length).toBe(1);
    await json(presas[0], RESPOSTA);
    await expect(texto(page)).toBeInViewport({ ratio: 1 });
  });

  test("em 375 px, um 422 imediato deixa o campo com erro na tela", async ({ page }) => {
    await interceptar(page, comErro(422, [{ loc: ["body", "pergunta"], msg: "inválido" }]));
    await abrir(page, "/perguntar");
    await conferirErroAntesDoQuadro(page, page.getByLabel("Pergunta"), () => enviar(page));
  });
});

test.describe("erros", () => {
  // Corpos copiados das respostas da API a estas entradas.
  test("422 em lista: pergunta vazia, ao lado da pergunta; some no acerto", async ({ page }) => {
    const msg = "Value should have at least 1 item after validation, not 0";
    await interceptar(page, comErro(422, [{ loc: ["body", "pergunta"], msg }]));
    await abrir(page, "/perguntar");
    await enviar(page, "   ");
    await esperarErroNoCampo(page.getByLabel("Pergunta"), msg);
    await expect(page.getByLabel("Pergunta")).toBeFocused();
    await expect(estado(page)).toHaveText("Corrija o campo marcado e pergunte de novo.");
    await expect(alertas(page)).toHaveCount(0);
    await expect(page.locator("[aria-invalid]")).toHaveCount(1);

    await interceptar(page, com(RESPOSTA));
    await enviar(page);
    await expect(texto(page)).toBeVisible();
    await expect(page.locator("[aria-invalid]")).toHaveCount(0);
  });

  test("422 em lista: três campos, cada mensagem no seu, e o que não é campo no alerta", async ({
    page,
  }) => {
    const pergunta = "Value should have at most 500 items after validation, not 501";
    const deAno = "Input should be a valid integer, unable to parse string as an integer";
    const ateAno = "Input should be less than or equal to 9999";
    const extra = "Extra inputs are not permitted";
    await interceptar(
      page,
      comErro(422, [
        { loc: ["body", "pergunta"], msg: pergunta },
        { loc: ["body", "ano_de"], msg: deAno },
        { loc: ["body", "ano_ate"], msg: ateAno },
        { loc: ["body", "k"], msg: extra },
      ]),
    );
    await abrir(page, "/perguntar");
    await page.getByLabel("Ano inicial").fill("abc");
    await page.getByLabel("Ano final").fill("10000");
    await enviar(page, "a".repeat(501));
    await esperarErroNoCampo(page.getByLabel("Pergunta"), pergunta);
    await esperarErroNoCampo(page.getByLabel("Ano inicial"), deAno);
    await esperarErroNoCampo(page.getByLabel("Ano final"), ateAno);
    await expect(page.getByLabel("Pergunta")).toBeFocused();
    await expect(page.locator("[aria-invalid]")).toHaveCount(3);
    await expect(alertas(page)).toHaveText([extra]);
  });

  test("422 em lista: intervalo invertido, ao lado do ano inicial", async ({ page }) => {
    const msg = "ano_de deve ser menor ou igual a ano_ate";
    await interceptar(page, comErro(422, [{ loc: ["body", "ano_de"], msg }]));
    await abrir(page, "/perguntar");
    await enviar(page);
    await esperarErroNoCampo(page.getByLabel("Ano inicial"), msg);
    await expect(page.getByLabel("Ano inicial")).toBeFocused();
  });

  test("422 em lista: área e tema, cada mensagem no seu campo", async ({ page }) => {
    await interceptar(
      page,
      comErro(422, [
        { loc: ["body", "area"], msg: "valor recusado em area" },
        { loc: ["body", "tema"], msg: "valor recusado em tema" },
      ]),
    );
    await abrir(page, "/perguntar");
    await enviar(page);
    await esperarErroNoCampo(page.getByLabel("Área"), "valor recusado em area");
    await esperarErroNoCampo(page.getByLabel("Tema"), "valor recusado em tema");
    await expect(page.locator("[aria-invalid]")).toHaveCount(2);
    await expect(alertas(page)).toHaveCount(0);
  });

  for (const detalhe of [
    "LLM indisponível (HTTP 429)",
    "LLM indisponível",
    "modelo de recuperação indisponível",
    "dados ainda não ingeridos",
    "banco indisponível",
  ]) {
    test(`503 vai para o alerta: ${detalhe}`, async ({ page }) => {
      await interceptar(page, comErro(503, detalhe));
      await abrir(page, "/perguntar");
      await enviar(page);
      await expect(alertas(page)).toHaveText([detalhe]);
      await expect(page.locator("main [data-slot=alert]")).toHaveCount(1);
      await expect(page.locator("[role=alert] [role=alert]")).toHaveCount(0);
      await expect(estado(page)).toHaveText("");
      await expect(page.locator("[aria-invalid]")).toHaveCount(0);
    });
  }

  const formatos: [string, unknown, number][] = [
    ["detail objeto", { detail: { codigo: 7 } }, 500],
    ["corpo null", null, 500],
    ["200 sem documentos", { ...RESPOSTA, documentos: undefined }, 200],
    ["200 com recusou em texto", { ...RESPOSTA, recusou: "não" }, 200],
    ["200 com contagem negativa", { ...RESPOSTA, citacoes_invalidas: -1 }, 200],
    ["200 com contagem fracionária", { ...RESPOSTA, citacoes_invalidas: 1.5 }, 200],
    ["200 sem a contagem de inválidas", { ...RESPOSTA, citacoes_invalidas: undefined }, 200],
    ["200 com modelo que não é texto", { ...RESPOSTA, modelo_llm: { nome: "x" } }, 200],
    ["200 sem a pergunta", { ...RESPOSTA, pergunta: undefined }, 200],
    ["200 com citação nula", { ...RESPOSTA, citacoes: [null] }, 200],
    [
      "200 com objeto no excerto",
      { ...RESPOSTA, documentos: [{ ...DOCUMENTOS[0], excerto: { id: 1 } }] },
      200,
    ],
  ];
  for (const [nome, corpo, status] of formatos) {
    test(`formato desconhecido (${nome}) dá aviso genérico e a página segue`, async ({ page }) => {
      const falhas: Error[] = [];
      page.on("pageerror", (falha) => falhas.push(falha));
      await interceptar(page, (rota) => json(rota, corpo, status));
      await abrir(page, "/perguntar");
      await enviar(page);
      await expect(alertas(page)).toHaveText([INESPERADA]);

      await interceptar(page, com(RESPOSTA));
      await enviar(page);
      await expect(cartoes(page)).toHaveCount(2);
      await expect(alertas(page)).toHaveCount(0);
      expect(falhas).toEqual([]);
    });
  }

  test("422 em seletor e em ano a 375 × 500: foco no primeiro, tudo visível, some no acerto", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 375, height: 500 });
    await interceptar(
      page,
      comErro(422, [
        { loc: ["body", "ano_ate"], msg: "ano recusado" },
        { loc: ["body", "area"], msg: "área recusada" },
      ]),
    );
    await abrir(page, "/perguntar");
    await enviar(page);
    const area = page.getByLabel("Área");
    await esperarErroNoCampo(area, "área recusada");
    await expect(area).toBeFocused();
    await esperarErroNoCampo(page.getByLabel("Ano final"), "ano recusado");
    for (const parte of [page.locator("label[for=area]"), area, page.getByText("área recusada")])
      await expect(parte).toBeInViewport({ ratio: 1 });

    const recebidos = await interceptar(page, com(RESPOSTA));
    await area.selectOption("Licitação");
    await enviar(page);
    await expect(texto(page)).toBeVisible();
    await expect(page.locator("[aria-invalid]")).toHaveCount(0);
    expect(recebidos).toEqual([{ pergunta: PERGUNTA, area: "Licitação" }]);
  });

  test("sem /filtros, avisa e ainda envia a pergunta com o ano", async ({ page }) => {
    await page.route(`${API}/filtros`, (rota) =>
      json(rota, { detail: "dados ainda não ingeridos" }, 503),
    );
    const recebidos = await interceptar(page, com(RESPOSTA));
    await page.goto("/perguntar");
    await expect(alertas(page)).toHaveText([
      "Áreas e temas não carregaram: dados ainda não ingeridos",
    ]);
    await page.getByLabel("Ano inicial").fill("2019");
    await enviar(page);
    await expect(texto(page)).toBeVisible();
    expect(recebidos).toEqual([{ pergunta: PERGUNTA, ano_de: 2019 }]);

    await page.route(`${API}/filtros`, (rota) => json(rota, FILTROS));
    await page.getByRole("button", { name: "Tentar novamente" }).click();
    await expect(page.getByLabel("Área").locator("option")).toHaveCount(3);
    await expect(alertas(page)).toHaveCount(0);
    await expect(page.getByLabel("Pergunta")).toHaveValue(PERGUNTA);
    await expect(page.getByLabel("Ano inicial")).toHaveValue("2019");
    expect(recebidos).toHaveLength(1);
  });

  test("falha de rede avisa que a API está indisponível", async ({ page }) => {
    await interceptar(page, (rota) => rota.abort("connectionrefused"));
    await abrir(page, "/perguntar");
    await enviar(page);
    await expect(alertas(page)).toHaveText(["API indisponível"]);
  });
});

test.describe("acessibilidade", () => {
  for (const width of [375, 1280]) {
    test(`tema e envio por teclado nas duas páginas a ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      const caminhos: string[] = [];
      page.on("request", (pedido) => caminhos.push(new URL(pedido.url()).pathname));
      await page.route(`${API}/buscar?*`, com({
        consulta: "orçamentos", modo: "densa", modelo: "bge-m3", rerank: false,
        k: 10, latencia_ms: 12, resultados: [],
      }));
      await interceptar(page, com(RESPOSTA));
      await abrir(page, "/");

      const atual = page.getByRole("navigation").locator("[aria-current=page]");
      async function enviarPorTeclado(nome: string) {
        const botao = page.getByRole("button", { name: nome, exact: true });
        await expect(page.locator("html")).toHaveAttribute("lang", "pt-BR");
        await expect(atual).toHaveCSS("border-bottom-color", "rgb(247, 195, 208)");
        await expect(botao).toHaveAttribute("type", "submit");
        await expect(botao).toHaveAttribute("data-slot", "button");
        await expect(botao).toHaveCSS("background-color", "rgb(42, 61, 181)");
        await expect(botao).toHaveCSS("color", "rgb(255, 255, 255)");
        if (width < 768) await botaoFiltros(page).click();
        await page.getByLabel("Ano final").focus();
        await tab(page, botao);
        await expect(botao).toHaveCSS("outline-color", "rgb(42, 61, 181)");
        await expect(botao).toHaveCSS("outline-width", "3px");
        await page.keyboard.press("Enter");
      }

      await expect(atual).toHaveText("Busca");
      await expect(page).toHaveTitle("Busca de acórdãos");
      await tab(page, atual);
      await expect(atual).toHaveCSS("outline-color", "rgb(255, 255, 255)");
      await page.getByLabel("Consulta").fill("orçamentos");
      await enviarPorTeclado("Buscar");
      await expect(estado(page)).toContainText("Nenhum acórdão");

      await page.getByRole("link", { name: "Pergunta" }).press("Enter");
      await expect(atual).toHaveText("Pergunta");
      await expect(page).toHaveTitle("Pergunta sobre acórdãos");
      await page.getByLabel("Pergunta").fill(PERGUNTA);
      await enviarPorTeclado("Perguntar");
      await expect(texto(page)).toBeVisible();
      expect(caminhos).toEqual(expect.arrayContaining(["/buscar", "/perguntar"]));
      expect(caminhos.filter((caminho) => /^\/docs(?:\/|$)/.test(caminho))).toEqual([]);
    });
  }

  test("a navegação marca a página atual e troca o título", async ({ page }) => {
    const navegacao = page.getByRole("navigation", { name: "Páginas" });
    const atual = navegacao.locator("[aria-current=page]");
    await abrir(page, "/");
    await expect(navegacao.getByRole("link")).toHaveText(["Busca", "Pergunta"]);
    await expect(atual).toHaveText(["Busca"]);
    await expect(page).toHaveTitle("Busca de acórdãos");

    await navegacao.getByRole("link", { name: "Pergunta" }).press("Enter");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Pergunta sobre acórdãos");
    await expect(atual).toHaveText(["Pergunta"]);
    await expect(page).toHaveTitle("Pergunta sobre acórdãos");

    await navegacao.getByRole("link", { name: "Busca" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Busca de acórdãos");
    await expect(atual).toHaveText(["Busca"]);
  });

  test("pergunta, citação e excerto só com o teclado", async ({ page }) => {
    const recebidos = await interceptar(page, com(comTexto("Orçamentos [1].", [1])));
    await abrir(page, "/perguntar");
    await tab(page, page.getByRole("link", { name: "Busca" }));
    await tab(page, page.getByRole("link", { name: "Pergunta" }));
    await tab(page, page.getByLabel("Pergunta"));
    await page.keyboard.type("Quantos orçamentos?");
    await tab(page, page.getByLabel("Área"));
    await page.keyboard.type("L");
    await tab(page, page.getByLabel("Tema"));
    await tab(page, page.getByLabel("Ano inicial"));
    await page.keyboard.type("2018");
    await tab(page, page.getByLabel("Ano final"));
    await tab(page, page.getByRole("button", { name: "Perguntar" }));
    await page.keyboard.press("Enter");
    await expect(texto(page)).toBeVisible();
    expect(recebidos).toEqual([
      { pergunta: "Quantos orçamentos?", area: "Licitação", ano_de: 2018 },
    ]);

    await tab(page, page.getByRole("link", { name: "Documento 1" }));
    await page.keyboard.press("Enter");
    await expect(page.locator("#doc-1")).toBeFocused();
    await tab(page, page.locator("#doc-1 summary"));
    await page.keyboard.press("Enter");
    await expect(page.locator("#doc-1 .excerto")).toBeVisible();
  });

  test("todo campo tem um label visível", async ({ page }) => {
    await abrir(page, "/perguntar");
    const campos = page.locator("input, select, textarea");
    await expect(campos).toHaveCount(5);
    for (const campo of await campos.all()) {
      const id = await campo.getAttribute("id");
      await expect(page.locator(`label[for="${id}"]`)).toBeVisible();
    }
  });

  for (const [largura, altura] of [
    [1280, 800],
    [375, 812],
  ]) {
    test(`axe e largura em ${largura} px: inicial, resposta, recusa e erros`, async ({ page }) => {
      await page.setViewportSize({ width: largura, height: altura });
      const conferir = async () => {
        await conferirAcessibilidade(page);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
        ).toBe(true);
      };
      await abrir(page, "/perguntar", {
        filtros: { ...FILTROS, temas: ["Tema fictício com um nome bem comprido ".repeat(4)] },
      });
      await conferir();

      const longa = comTexto(`Orçamentos [1, 3]. Nada em [${"9".repeat(300)}].`, [1, 3]);
      await interceptar(page, com({ ...longa, citacoes_invalidas: 1 }));
      await enviar(page);
      await expect(cartoes(page)).toHaveCount(2);
      for (const excerto of await page.locator("summary").all()) await excerto.click();
      await page.getByRole("link", { name: "Documento 1" }).click();
      await conferir();

      await interceptar(page, com({ ...comTexto(RECUSA, []), recusou: true, sem_citacao: false }));
      await enviar(page);
      await expect(estado(page)).toContainText(RECUSA);
      await conferir();

      await interceptar(
        page,
        comErro(422, [
          { loc: ["body", "pergunta"], msg: "Value should have at most 500 items after validation, not 501" },
          { loc: ["body", "k"], msg: "Extra inputs are not permitted" },
        ]),
      );
      await enviar(page);
      await expect(page.getByLabel("Pergunta")).toHaveAttribute("aria-invalid", "true");
      await expect(alertas(page)).toHaveCount(1);
      await conferir();
    });
  }
});
