import { readFileSync } from "node:fs";
import { join } from "node:path";

/** O arquivo de `python -m projeto_b exportar-demo`. `nota` nula: o gabarito não julga o par. */
export type ResultadoDemo = {
  documento_id: string;
  posicao: number;
  score: number;
  nota: number | null;
};
export type BuscaDemo = { ndcg10: number; resultados: ResultadoDemo[] };
export type ConsultaDemo = {
  id: string;
  grupo: Grupo;
  texto: string;
  gabarito: Record<string, number>;
  densa: BuscaDemo;
  bm25: BuscaDemo;
};
export type RespostaDemo = {
  id: string;
  grupo: "G3" | "fora";
  pergunta: string;
  resposta: string;
  documentos: string[]; // na ordem do prompt: o [n] é documentos[n - 1]
  citacoes: { n: number; documento_id: string }[];
  citacoes_invalidas: number;
  recusou: boolean;
  sem_citacao: boolean;
};
export type DocumentoDemo = {
  numacordao: string | null;
  anoacordao: number | null;
  colegiado: string | null;
  area: string | null;
  tema: string | null;
  enunciado: string;
  excerto: string | null;
  excerto_cortado: boolean;
};
export type Demo = {
  metadados: {
    gerado_em: string;
    commit: string;
    modelo_llm: string;
    palavras_excerto: number;
    atribuicao: Record<
      "obra" | "autores" | "fonte" | "artigo" | "licenca" | "licenca_url" | "mudancas",
      string
    >;
  };
  sugeridas: { consulta_id: string; vence: "densa" | "bm25" }[];
  perguntas_sugeridas: string[];
  consultas: ConsultaDemo[];
  respostas: RespostaDemo[];
  documentos: Record<string, DocumentoDemo>;
};

export const GRUPOS = {
  G1: "termos do log de busca",
  G2: "expressões tiradas de perguntas de um LLM",
  G3: "perguntas escritas por um LLM",
};
export type Grupo = keyof typeof GRUPOS;

/** Só no build: cada página leva os dados dela, e o navegador nunca baixa o arquivo inteiro. */
export const DEMO: Demo = JSON.parse(
  readFileSync(join(process.cwd(), "demo", "juristcu.json"), "utf-8"),
);

export const REPOSITORIO = "https://github.com/m-marqx/projeto-b-juristcu";

export const umaCasa = (valor: number) =>
  valor.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const vencedor = ({ densa, bm25 }: ConsultaDemo) =>
  densa.ndcg10 > bm25.ndcg10 ? "densa" : densa.ndcg10 < bm25.ndcg10 ? "bm25" : undefined;

/** O que o cartão mostra de um acórdão, com a nota que ele tem para esta consulta. */
export function cartaoDemo(id: string, nota: number | null) {
  const { colegiado, excerto, excerto_cortado, ...acordao } = DEMO.documentos[id];
  return {
    acordao,
    colegiado,
    excerto,
    corte: excerto_cortado ? DEMO.metadados.palavras_excerto : undefined,
    nota,
  };
}
