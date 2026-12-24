import type { RespostaBusca } from "@/lib/api";
import { filtrosPreenchidos, SEM_FILTROS, type ValoresFiltros } from "@/lib/filtros";

/** O que está nos campos da Busca, inclusive o que um campo desabilitado não envia. */
export type RascunhoBusca = ValoresFiltros & {
  q: string;
  modo: RespostaBusca["modo"];
  modelo: string;
  rerank: boolean;
};
export const RASCUNHO_INICIAL: RascunhoBusca = {
  ...SEM_FILTROS,
  q: "",
  modo: "densa",
  modelo: "bge-m3",
  rerank: false,
};

/**
 * Uma busca concluída: `enviado` é a cópia do rascunho no envio, porque a API não devolve filtros.
 * A lexical da comparação fica aqui dentro: some junto com a busca de que saiu.
 */
export type ExecucaoBusca = {
  enviado: RascunhoBusca;
  resposta: RespostaBusca;
  lexical?: RespostaBusca;
};

/** Os parâmetros efetivos: a lexical vai sem modelo, e só a híbrida, com rerank. */
export function parametrosDaBusca(rascunho: RascunhoBusca): URLSearchParams {
  const { q, modo, modelo, rerank } = rascunho;
  const parametros = new URLSearchParams({ q, modo });
  if (modo !== "lexical" && modelo) parametros.set("modelo", modelo);
  for (const [nome, valor] of filtrosPreenchidos(rascunho)) parametros.set(nome, valor);
  if (modo === "hibrida" && rerank) parametros.set("rerank", "true");
  return parametros;
}

/** A mesma busca na lexical, com o limite que a API confirmou. */
export function parametrosDaLexical({ enviado, resposta }: ExecucaoBusca): URLSearchParams {
  const parametros = parametrosDaBusca({ ...enviado, modo: "lexical" });
  parametros.set("k", String(resposta.k));
  return parametros;
}

/** Se enviar o rascunho agora faria outra busca. */
export const mudou = (rascunho: RascunhoBusca, enviado: RascunhoBusca) =>
  String(parametrosDaBusca(rascunho)) !== String(parametrosDaBusca(enviado));

export const NOMES_MODO = { densa: "Densa", lexical: "Lexical", hibrida: "Híbrida" };

export function explicarScore({ modo, rerank }: RespostaBusca): string {
  if (rerank)
    return "Score: pontuação do cross-encoder, que substitui a da fusão e pode ser negativa.";
  return {
    densa: "Score: similaridade de cosseno do melhor trecho recuperado de cada documento.",
    lexical: "Score: relevância textual calculada por ts_rank_cd.",
    hibrida: "Score: fusão das posições nas listas lexical e densa (RRF).",
  }[modo];
}

export const emMs = (latencia: number) => `${Math.round(latencia).toLocaleString("pt-BR")} ms`;
export const contarAcordaos = (total: number) =>
  total === 1 ? "1 acórdão" : `${total.toLocaleString("pt-BR")} acórdãos`;
