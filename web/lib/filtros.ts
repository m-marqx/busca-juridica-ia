/** Só os filtros preenchidos: a API compara até o texto vazio, e ele não acha nada. */
export function filtrosPreenchidos(formulario: FormData): [string, string][] {
  return ["area", "tema", "ano_de", "ano_ate"]
    .map((nome): [string, string] => [nome, String(formulario.get(nome) ?? "")])
    .filter(([, valor]) => valor.trim() !== "");
}
