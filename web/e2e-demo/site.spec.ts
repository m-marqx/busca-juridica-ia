import { conferirAcessibilidade } from "../e2e/api";
import { DEMO, expect, test } from "./demo";

const REPOSITORIO = "https://github.com/m-marqx/projeto-b-juristcu";
const semResposta = DEMO.perguntas_sugeridas.at(-1)!;
/** Cada tipo de página e o link do menu que ela marca como atual. */
const PAGINAS: [string, string[]][] = [
  ["/", ["Busca"]],
  [`/consulta/${DEMO.sugeridas[0].consulta_id}/`, ["Busca"]],
  ["/perguntar/", ["Pergunta"]],
  [`/perguntar/${DEMO.perguntas_sugeridas[0]}/`, ["Pergunta"]],
  [`/perguntar/${semResposta}/`, ["Pergunta"]],
  ["/404.html", []],
];

for (const [caminho, atual] of PAGINAS) {
  test(`${caminho}: aviso, atribuição e acessibilidade`, async ({ page }) => {
    await page.goto(caminho);

    const aviso = page.getByRole("complementary", { name: "Sobre esta demonstração" });
    await expect(aviso).toHaveText(
      "Resultados pré-calculados do JurisTCU. Para buscar qualquer texto, rode o projeto localmente.",
    );
    await expect(aviso).toBeInViewport({ ratio: 1 });
    await expect(aviso.getByRole("link")).toHaveAttribute("href", `${REPOSITORIO}#como-rodar`);

    await expect(page.locator("nav a[aria-current=page]")).toHaveText(atual);

    const rodape = page.getByRole("contentinfo");
    const { atribuicao, gerado_em, commit } = DEMO.metadados;
    await expect(rodape).toContainText("Dados: JurisTCU, de Fernandes et al.");
    await expect(rodape).toContainText(atribuicao.mudancas);
    await expect(rodape.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute(
      "href",
      "https://creativecommons.org/licenses/by/4.0/",
    );
    await expect(rodape.locator("time")).toHaveAttribute("datetime", gerado_em);
    await expect(rodape.locator("time")).toHaveText(
      new RegExp(`^0?${Number(gerado_em.slice(8, 10))} de .+ de ${gerado_em.slice(0, 4)}$`),
    );
    await expect(rodape).toContainText(`commit ${commit.slice(0, 7)}`);

    await conferirAcessibilidade(page);
  });

  // A fonte muda com o sistema: a do Linux, mais larga, fazia a tabela da primeira tela rolar.
  for (const fonte of ["da página", "Verdana"]) {
    test(`${caminho}: cabe em 320 px, sem rolagem horizontal (fonte ${fonte})`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: 320, height: 640 });
      await page.goto(caminho);
      if (fonte !== "da página")
        await page.addStyleTag({
          content: `:root { --rotulo: ${fonte} } body { font-family: ${fonte} }`,
        });
      await page.locator("details").evaluateAll((todos) => {
        for (const excerto of todos) (excerto as HTMLDetailsElement).open = true;
      });

      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
      await conferirAcessibilidade(page);
    });
  }
}

test("o servidor de arquivos tem uma página para cada consulta e cada pergunta", async ({
  request,
}) => {
  const caminhos = [
    ...DEMO.consultas.map((c) => `/consulta/${c.id}/`),
    ...DEMO.respostas.map((r) => `/perguntar/${r.id}/`),
  ];
  expect(caminhos).toHaveLength(210);
  for (const caminho of caminhos) {
    const pagina = await request.get(caminho);
    expect(pagina.status(), caminho).toBe(200);
    expect(await pagina.text(), caminho).toContain("CC BY 4.0");
  }
  expect((await request.get("/consulta/999/")).status()).toBe(404);
});

test("a página não encontrada leva ao início", async ({ page }) => {
  await page.goto("/404.html");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Página não encontrada");
  await page.getByRole("link", { name: "Escolher uma consulta" }).click();
  await expect(page.getByRole("heading", { level: 2 }).first()).toHaveText("Consultas sugeridas");
});
