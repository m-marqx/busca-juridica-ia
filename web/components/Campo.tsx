import type { ReactNode } from "react";

type Atributos = {
  id: string;
  name: string;
  "aria-invalid"?: true;
  "aria-describedby"?: string;
};

/** Rótulo, dica e erro de um campo. `nome` é o do parâmetro da API, que também vem no `loc`. */
export function Campo({
  nome,
  rotulo,
  dica,
  erros,
  children,
}: {
  nome: string;
  rotulo: string;
  dica?: string;
  erros: Record<string, string>;
  children: (atributos: Atributos) => ReactNode;
}) {
  const erro = erros[nome];
  const descricoes = [dica && `${nome}-dica`, erro && `${nome}-erro`].filter(Boolean).join(" ");
  return (
    <div className={`campo campo-${nome}`}>
      <label htmlFor={nome}>{rotulo}</label>
      {children({
        id: nome,
        name: nome,
        "aria-invalid": erro ? true : undefined,
        "aria-describedby": descricoes || undefined,
      })}
      {dica && (
        <p id={`${nome}-dica`} className="dica">
          {dica}
        </p>
      )}
      {erro && (
        <p id={`${nome}-erro`} className="erro">
          {erro}
        </p>
      )}
    </div>
  );
}
