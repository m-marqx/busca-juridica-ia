import { readFileSync } from "node:fs";
import type { Demo } from "@/lib/demo";
import { expect, test as base } from "../e2e/api";

// Os textos esperados vêm do arquivo publicado: os testes não repetem o corpus (AD-019).
export const DEMO: Demo = JSON.parse(readFileSync("demo/juristcu.json", "utf-8"));

/** Além de reprovar pedidos para fora da origem, reprova método que não seja GET, 404 e erro na página. */
export const test = base.extend({
  page: async ({ page }, usar) => {
    const problemas: string[] = [];
    page.on("request", (pedido) => {
      if (pedido.method() !== "GET") problemas.push(`${pedido.method()} ${pedido.url()}`);
    });
    page.on("response", (resposta) => {
      if (!resposta.ok()) problemas.push(`${resposta.status()} ${resposta.url()}`);
    });
    page.on("pageerror", (erro) => problemas.push(String(erro)));
    await usar(page);
    expect(problemas).toEqual([]);
  },
});
export { expect };

export const umaCasa = (valor: number) => valor.toFixed(1).replace(".", ",");
export const consulta = (id: string) => DEMO.consultas.find((c) => c.id === id)!;
export const resposta = (id: string) => DEMO.respostas.find((r) => r.id === id)!;

/** O rótulo e o valor de cada campo de um cartão; o score só existe nas buscas. */
export function campos(id: string, nota: number | null, score?: number) {
  const { colegiado, area, tema } = DEMO.documentos[id];
  return [
    ["Nota no gabarito", nota === null ? "Não julgado" : `${nota} de 3`],
    ["Colegiado", colegiado ?? "Não informado"],
    ["Área", area ?? "Não informada"],
    ["Tema", tema ?? "Não informado"],
    ...(score === undefined ? [] : [["Score", score.toFixed(4).replace(".", ",")]]),
  ];
}

export const titulo = (n: number, id: string) => {
  const { numacordao, anoacordao } = DEMO.documentos[id];
  return `${n} Acórdão ${numacordao ?? "sem número"}/${anoacordao ?? "sem ano"}`;
};
