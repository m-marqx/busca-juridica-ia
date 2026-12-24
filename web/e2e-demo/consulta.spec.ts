import type { Page } from "@playwright/test";
import { pares, tab } from "../e2e/api";
import { campos, consulta, DEMO, expect, test, titulo, umaCasa } from "./demo";

const COLUNAS = { densa: "Densa com bge-m3", bm25: "BM25 de referência" } as const;
type Busca = keyof typeof COLUNAS;
const BUSCAS = Object.keys(COLUNAS) as Busca[];
const coluna = (page: Page, busca: Busca) =>
  page.getByRole("region", { name: COLUNAS[busca], exact: true });

test("a primeira tela sugere 6 consultas, com a regra e a contagem das 150", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle("Busca jurídica com IA");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Busca jurídica com IA");
  const painel = page.getByRole("region", { name: "Consultas sugeridas" });
  const itens = painel.getByRole("listitem");
  await expect(itens).toHaveCount(6);
  const grupos = ["G1", "G1", "G2", "G2", "G3", "G3"];
  for (const [i, { consulta_id }] of DEMO.sugeridas.entries()) {
    const { texto, densa, bm25 } = consulta(consulta_id);
    const link = itens.nth(i).getByRole("link");
    await expect(link).toHaveText(texto);
    await expect(link).toHaveAttribute("href", `/consulta/${consulta_id}/`);
    // Em cada grupo, primeiro a vitória da densa e depois a derrota.
    expect(densa.ndcg10 > bm25.ndcg10).toBe(i % 2 === 0);
    await expect(itens.nth(i).getByRole("paragraph")).toHaveText(
      `${grupos[i]} · nDCG@10: densa ${umaCasa(densa.ndcg10)}, BM25 ${umaCasa(bm25.ndcg10)} · ` +
        (i % 2 ? "o BM25 vence" : "a densa vence"),
    );
  }
  const sinais = DEMO.consultas.map((c) => Math.sign(c.densa.ndcg10 - c.bm25.ndcg10));
  const vezes = (sinal: number) => sinais.filter((s) => s === sinal).length;
  await expect(painel).toContainText(
    "em cada grupo, a vitória e a derrota da densa com a diferença mediana. Nas 150 consultas, a " +
      `densa vence em ${vezes(1)}, empata em ${vezes(0)} e perde em ${vezes(-1)}.`,
  );

  await itens.nth(1).getByRole("link").click();
  await expect(page).toHaveURL(`/consulta/${DEMO.sugeridas[1].consulta_id}/`);
  await expect(coluna(page, "bm25").getByRole("listitem")).toHaveCount(10);
});

test("a lista tem as 150 consultas em três grupos e abre a escolhida, sem campo de texto", async ({
  page,
}) => {
  await page.goto("/");

  const lista = page.getByLabel("Uma das 150 consultas");
  const grupos = lista.locator("optgroup");
  await expect(grupos).toHaveCount(3);
  for (const [i, grupo] of ["G1", "G2", "G3"].entries()) {
    await expect(grupos.nth(i)).toHaveAttribute("label", new RegExp(`^${grupo}: `));
    await expect(grupos.nth(i).locator("option")).toHaveText(
      DEMO.consultas.filter((c) => c.grupo === grupo).map((c) => c.texto),
      { useInnerText: false },
    );
  }
  await expect(page.locator("input, textarea")).toHaveCount(0);

  const escolhida = DEMO.consultas.at(-1)!;
  await lista.selectOption(escolhida.id);
  await lista.focus();
  await tab(page, page.getByRole("button", { name: "Ver resultado" }));
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL(`/consulta/${escolhida.id}/`);
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(escolhida.texto);
  await expect(lista).toHaveValue(escolhida.id);
});

test("sem escolha, o botão não sai da página", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("button", { name: "Ver resultado" }).click();

  await expect(page.getByLabel("Uma das 150 consultas")).toBeFocused();
  await expect(page).toHaveURL("/");
});

// Uma consulta em que aparecem as quatro notas e "Não julgado"; nota 0 não é falta de nota.
const variada = DEMO.consultas.find((c) => {
  const notas = BUSCAS.flatMap((b) => c[b].resultados.map((r) => r.nota));
  return [0, 1, 2, 3, null].every((nota) => notas.includes(nota));
});
const comNotaZero = DEMO.consultas.find((c) =>
  BUSCAS.some((b) => c[b].resultados.some((r) => r.nota === 0)),
)!;

for (const { id } of new Set([variada ?? comNotaZero, comNotaZero, consulta("51")])) {
  test(`consulta ${id}: cada coluna tem o nDCG@10 e os cartões com a nota`, async ({ page }) => {
    await page.goto(`/consulta/${id}/`);

    const { densa, bm25 } = consulta(id);
    const conclusao =
      densa.ndcg10 === bm25.ndcg10
        ? "As duas buscas empatam nesta consulta."
        : `${densa.ndcg10 > bm25.ndcg10 ? "A densa" : "O BM25"} vence nesta consulta.`;
    await expect(page.getByText(conclusao, { exact: true })).toBeVisible();
    for (const busca of BUSCAS) {
      const { ndcg10, resultados } = consulta(id)[busca];
      await expect(coluna(page, busca)).toContainText(`nDCG@10: ${umaCasa(ndcg10)}`);
      const cartoes = coluna(page, busca).getByRole("listitem");
      await expect(cartoes).toHaveCount(resultados.length);
      for (const [i, { documento_id, nota, score }] of resultados.entries()) {
        const cartao = cartoes.nth(i);
        const { enunciado, excerto, excerto_cortado } = DEMO.documentos[documento_id];
        await expect(cartao.getByRole("heading")).toHaveText(titulo(i + 1, documento_id));
        await expect(cartao.locator(".enunciado")).toHaveText(enunciado);
        expect(await pares(cartao.locator("dl"))).toEqual(campos(documento_id, nota, score));
        await expect(cartao.locator("summary")).toHaveText(
          `Excerto do acórdão${excerto_cortado ? " (300 primeiras palavras)" : ""}`,
        );
        await expect(cartao.locator(".excerto")).toHaveText(excerto!, { useInnerText: false });
      }
    }
  });
}

test("a nota 0 e o empate estão cobertos pelos dados publicados", async ({ page }) => {
  expect(comNotaZero).toBeDefined();
  const empate = DEMO.consultas.find((c) => c.densa.ndcg10 === c.bm25.ndcg10)!;

  await page.goto(`/consulta/${empate.id}/`);

  await expect(page.getByText("As duas buscas empatam nesta consulta.")).toBeVisible();
});

test("em tela estreita, uma lista por vez e os dois nDCG@10 à vista", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 700 });
  const { consulta_id } = DEMO.sugeridas[0];
  await page.goto(`/consulta/${consulta_id}/`);

  const conferir = async (visivel: Busca) => {
    // Os dois na mesma tela, junto dos botões, e não um deles depois de dez cartões.
    await page.getByRole("button", { name: "Ver a Densa" }).evaluate((b) => b.scrollIntoView());
    for (const busca of BUSCAS) {
      const ndcg = `nDCG@10: ${umaCasa(consulta(consulta_id)[busca].ndcg10)}`;
      await expect(coluna(page, busca).getByText(ndcg)).toBeInViewport({ ratio: 1 });
      await expect(coluna(page, busca).getByRole("listitem")).toHaveCount(
        busca === visivel ? 10 : 0,
      );
    }
  };
  await conferir("densa");
  await page.getByRole("button", { name: "Ver o BM25" }).click();
  await conferir("bm25");
  // Tocar na que já está à vista não esconde as duas.
  await page.getByRole("button", { name: "Ver o BM25" }).click();
  await conferir("bm25");
  await page.getByRole("button", { name: "Ver a Densa" }).click();
  await conferir("densa");
});

test("a justificativa compara também com o BM25 de referência e o OpenAI.large", async ({
  page,
}) => {
  await page.goto("/");

  await expect(page.getByRole("row")).toHaveText([
    /Método\s*G1\s*G2\s*G3/,
    /Densa com bge-m3\s*43,3\s*60,1\s*63,7/,
    /BM25 de referência\s*28,2\s*56,1\s*53,0/,
    /Lexical\s*8,4\s*15,1\s*11,7/,
    /OpenAI\.large \(artigo\)\s*47,3\s*61,8\s*60,8/,
  ]);
  await expect(
    page.getByText(/OpenAI\.large, .+ fica acima do bge-m3 no G1 e no G2 e abaixo no G3/),
  ).toBeVisible();
});
