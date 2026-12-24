// `||`: um argumento de build ausente chega como texto vazio.
const URL_API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const RESPOSTA_INESPERADA = "A API deu uma resposta que esta página não reconhece.";

export type Acordao = {
  numacordao: string | null;
  anoacordao: number | null;
  area: string | null;
  tema: string | null;
  enunciado: string;
};
export type Resultado = Acordao & {
  posicao: number;
  documento_id: string;
  subtema: string | null;
  score: number;
};
export type RespostaBusca = {
  consulta: string;
  modo: "lexical" | "densa" | "hibrida";
  modelo: string | null;
  rerank: boolean;
  k: number;
  latencia_ms: number;
  resultados: Resultado[];
};
export type Citacao = Pick<Acordao, "numacordao" | "anoacordao"> & {
  n: number;
  documento_id: string;
};
export type Documento = Acordao & { id: string; excerto: string | null };
export type RespostaPergunta = {
  pergunta: string;
  resposta: string;
  citacoes: Citacao[];
  documentos: Documento[]; // na ordem do prompt: o [n] é documentos[n - 1]
  recusou: boolean;
  sem_citacao: boolean;
  citacoes_invalidas: number;
  modelo_llm: string | null;
  uso: Record<string, unknown>;
};
export type Filtros = {
  areas: string[];
  temas: string[];
  ano_min: number | null;
  ano_max: number | null;
};
export type Modelo = { slug: string; exige_chave: boolean; disponivel: boolean };

/** `campos` guarda as mensagens por nome de campo; `avisos`, as que não são de nenhum campo. */
export type Erro = { avisos: string[]; campos: Record<string, string> };
export type Retorno<T> = { dados: T; erro?: undefined } | { dados?: undefined; erro: Erro };

const objeto = (valor: unknown) => (valor ?? {}) as Record<string, unknown>;
const texto = (valor: unknown): valor is string => typeof valor === "string";
const numero = (valor: unknown): valor is number => typeof valor === "number";
const contagem = (valor: unknown): valor is number => Number.isSafeInteger(valor) && Number(valor) >= 0;
const legivel = (valor: unknown): valor is string => texto(valor) && valor.trim() !== "";
const lista = <T>(valor: unknown, item: (v: unknown) => v is T): valor is T[] =>
  Array.isArray(valor) && valor.every(item);

/** Só vai para `campos` o que a página tem: `conhecidos` são os nomes dos campos dela na API. */
export function normalizarErro(corpo: unknown, conhecidos: readonly string[]): Erro {
  const { detail } = objeto(corpo);
  if (legivel(detail)) return { avisos: [detail], campos: {} };

  const avisos = new Set<string>();
  const campos: Record<string, string> = {};
  for (const item of Array.isArray(detail) ? detail : []) {
    const { loc, msg } = objeto(item);
    const campo = Array.isArray(loc) ? loc.at(-1) : undefined;
    if (!legivel(msg)) avisos.add(RESPOSTA_INESPERADA);
    else if (conhecidos.includes(campo))
      campos[campo] = campos[campo] ? `${campos[campo]}; ${msg}` : msg;
    else avisos.add(msg);
  }
  if (!avisos.size && !Object.keys(campos).length) avisos.add(RESPOSTA_INESPERADA);
  return { avisos: [...avisos], campos };
}

/** Nunca lança: toda falha volta em `erro`. `reconhece` confere só o que a página usa. */
export async function pedir<T>(
  caminho: string,
  reconhece: (corpo: unknown) => corpo is T,
  conhecidos: readonly string[] = [],
  opcoes?: RequestInit,
): Promise<Retorno<T>> {
  let resposta: Response;
  try {
    resposta = await fetch(new URL(caminho, URL_API), opcoes);
  } catch {
    return { erro: { avisos: ["API indisponível"], campos: {} } };
  }
  const corpo: unknown = await resposta.json().catch(() => undefined);
  if (resposta.ok && reconhece(corpo)) return { dados: corpo };
  return { erro: normalizarErro(corpo, conhecidos) };
}

export const obterFiltros = () =>
  pedir("filtros", (corpo): corpo is Filtros => {
    const f = objeto(corpo);
    return (
      lista(f.areas, texto) &&
      lista(f.temas, texto) &&
      [f.ano_min, f.ano_max].every((ano) => ano === null || numero(ano))
    );
  });

export const obterModelos = () =>
  pedir("modelos", (corpo): corpo is Modelo[] =>
    lista(corpo, (item): item is Modelo => {
      const m = objeto(item);
      return texto(m.slug) && typeof m.disponivel === "boolean";
    }),
  );

const acordao = (a: Record<string, unknown>) =>
  texto(a.enunciado) &&
  [a.numacordao, a.area, a.tema].every((campo) => campo === null || texto(campo)) &&
  (a.anoacordao === null || numero(a.anoacordao));

const resultado = (item: unknown): item is Resultado => {
  const r = objeto(item);
  return numero(r.posicao) && numero(r.score) && texto(r.documento_id) && acordao(r);
};

export const buscar = (parametros: URLSearchParams, signal: AbortSignal) =>
  pedir(
    `buscar?${parametros}`,
    (corpo): corpo is RespostaBusca => {
      const r = objeto(corpo);
      // O modelo é nulo só na lexical, e o rerank só existe na híbrida: fora disso, o resumo mentiria.
      return (
        texto(r.consulta) &&
        ["lexical", "densa", "hibrida"].includes(r.modo as string) &&
        (r.modo === "lexical" ? r.modelo === null : legivel(r.modelo)) &&
        (r.rerank === false || (r.rerank === true && r.modo === "hibrida")) &&
        contagem(r.k) &&
        numero(r.latencia_ms) &&
        lista(r.resultados, resultado)
      );
    },
    ["q", "modo", "modelo", "rerank", "area", "tema", "ano_de", "ano_ate"],
    { signal },
  );

const citacao = (item: unknown): item is Citacao => {
  const c = objeto(item);
  return numero(c.n) && texto(c.documento_id);
};

const documento = (item: unknown): item is Documento => {
  const d = objeto(item);
  return texto(d.id) && (d.excerto === null || texto(d.excerto)) && acordao(d);
};

export const perguntar = (corpo: Record<string, string | number>, signal: AbortSignal) =>
  pedir(
    "perguntar",
    (recebido): recebido is RespostaPergunta => {
      const r = objeto(recebido);
      return (
        texto(r.pergunta) &&
        texto(r.resposta) &&
        contagem(r.citacoes_invalidas) &&
        (r.modelo_llm === null || legivel(r.modelo_llm)) &&
        typeof r.recusou === "boolean" &&
        lista(r.citacoes, citacao) &&
        lista(r.documentos, documento)
      );
    },
    ["pergunta", "area", "tema", "ano_de", "ano_ate"],
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
      signal,
    },
  );
