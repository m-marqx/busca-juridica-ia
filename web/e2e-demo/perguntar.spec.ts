import { pares, tab } from "../e2e/api";
import { campos, consulta, DEMO, expect, resposta, test, titulo } from "./demo";

const RECUSA = "Não encontrei base na jurisprudência recuperada para responder a esta pergunta.";
const [doG3, outraDoG3, foraDoDominio] = DEMO.perguntas_sugeridas;

test("sugere três perguntas, uma fora do domínio, e lista as 60 em dois grupos", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("navigation").getByRole("link", { name: "Pergunta" }).click();

  const itens = page.getByRole("region", { name: "Perguntas sugeridas" }).getByRole("listitem");
  await expect(itens.getByRole("link")).toHaveText(
    DEMO.perguntas_sugeridas.map((id) => resposta(id).pergunta),
  );
  await expect(itens.getByRole("paragraph")).toHaveText([
    "Pergunta do G3: resposta com citações",
    "Pergunta do G3: resposta com citações",
    "Fora do domínio: o esperado é o modelo recusar",
  ]);

  const grupos = page.getByLabel("Uma das 60 perguntas").locator("optgroup");
  await expect(grupos).toHaveCount(2);
  for (const [i, [rotulo, grupo, total]] of (
    [
      ["Perguntas do G3", "G3", 50],
      ["Fora do domínio", "fora", 10],
    ] as const
  ).entries()) {
    const textos = DEMO.respostas.filter((r) => r.grupo === grupo).map((r) => r.pergunta);
    expect(textos).toHaveLength(total);
    await expect(grupos.nth(i)).toHaveAttribute("label", rotulo);
    await expect(grupos.nth(i).locator("option")).toHaveText(textos, { useInnerText: false });
  }
});

// Duas perguntas: a nota é a do gabarito de cada uma.
for (const id of [doG3, outraDoG3]) {
  test(`pergunta ${id}: a citação leva o foco ao cartão do acórdão citado, com a nota`, async ({
    page,
  }) => {
    await page.goto("/perguntar/");
    await page.getByLabel("Uma das 60 perguntas").selectOption(id);
    await page.getByRole("button", { name: "Ver resultado" }).click();

    await expect(page).toHaveURL(`/perguntar/${id}/`);
    const { pergunta, resposta: texto, citacoes, documentos } = resposta(id);
    await expect(page.getByRole("heading", { level: 2 }).first()).toHaveText(pergunta);
    await expect(page.locator(".resposta")).toHaveText(texto);

    const numeros = [...new Set(citacoes.map((c) => c.n))].sort((a, b) => a - b);
    expect(numeros.length).toBeGreaterThan(0);
    await expect(page.locator(".resultados > li")).toHaveCount(numeros.length);
    for (const n of numeros) {
      const documento = documentos[n - 1];
      const link = page.getByRole("link", { name: `Documento ${n}`, exact: true }).first();
      await link.click();
      const cartao = page.locator(`#doc-${n}`);
      await expect(cartao).toBeFocused();
      await expect(cartao).toBeInViewport();
      await expect(cartao.getByRole("heading")).toHaveText(titulo(n, documento));
      const nota = consulta(id).gabarito[documento] ?? null;
      expect(await pares(cartao.locator("dl"))).toEqual(campos(documento, nota));
      await cartao.locator("summary").click();
      await expect(cartao.locator(".excerto")).toBeVisible();
    }
  });
}

test("a citação funciona só com o teclado", async ({ page }) => {
  await page.goto(`/perguntar/${doG3}/`);

  await page.getByRole("button", { name: "Ver resultado" }).focus();
  const link = page.locator(".resposta a").first();
  await tab(page, link);
  await page.keyboard.press("Enter");

  await expect(page.locator((await link.getAttribute("href"))!)).toBeFocused();
});

test("a pergunta fora do domínio mostra a recusa e nenhum cartão", async ({ page }) => {
  await page.goto("/perguntar/");
  await page.getByRole("link", { name: resposta(foraDoDominio).pergunta }).click();

  await expect(page).toHaveURL(`/perguntar/${foraDoDominio}/`);
  await expect(page.locator(".ressalva")).toHaveText(RECUSA);
  await expect(page.getByText("a recusa é o resultado esperado")).toBeVisible();
  await expect(page.locator(".resultados")).toHaveCount(0);
  await expect(page.getByRole("link", { name: /^Documento/ })).toHaveCount(0);
});

test("diz qual LLM escreveu as respostas e de onde vêm os acórdãos", async ({ page }) => {
  for (const caminho of ["/perguntar/", `/perguntar/${doG3}/`]) {
    await page.goto(caminho);
    await expect(
      page.getByText("Um LLM (nvidia/nemotron-3.5-super-vl:free) escreveu as respostas"),
    ).toContainText("Os acórdãos são os que ele recebeu na avaliação publicada");
  }
});
