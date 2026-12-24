export type ValoresFiltros = { area: string; tema: string; ano_de: string; ano_ate: string };

export const SEM_FILTROS: ValoresFiltros = { area: "", tema: "", ano_de: "", ano_ate: "" };

const ROTULOS: Record<keyof ValoresFiltros, string> = {
  area: "Área",
  tema: "Tema",
  ano_de: "Ano inicial",
  ano_ate: "Ano final",
};

/** Só os filtros preenchidos: a API compara até o texto vazio, e ele não acha nada. */
export function filtrosPreenchidos(valores: ValoresFiltros): [keyof ValoresFiltros, string][] {
  return (["area", "tema", "ano_de", "ano_ate"] as const)
    .map((nome): [keyof ValoresFiltros, string] => [nome, valores[nome]])
    .filter(([, valor]) => valor.trim() !== "");
}

export function descreverFiltros(valores: ValoresFiltros): string {
  const descritos = filtrosPreenchidos(valores).map(([nome, valor]) => `${ROTULOS[nome]}: ${valor}`);
  return descritos.join(" · ") || "Nenhum";
}
