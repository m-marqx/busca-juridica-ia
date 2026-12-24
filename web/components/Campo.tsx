import type { ReactNode } from "react";
import { Field, FieldContent, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field";
import { cn } from "@/lib/utils";

type Atributos = {
  id: string;
  name: string;
  disabled?: true;
  "aria-invalid"?: true;
  "aria-describedby"?: string;
};

/** Rótulo, dica e erro de um campo. `nome` é o do parâmetro da API, que também vem no `loc`. */
export function Campo({
  nome,
  rotulo,
  dica,
  erros,
  desabilitado,
  aoLado,
  className,
  children,
}: {
  nome: string;
  rotulo: string;
  dica?: string;
  erros: Record<string, string>;
  desabilitado?: boolean;
  /** Põe o rótulo e as mensagens à direita do controle, como pede uma caixa de seleção. */
  aoLado?: boolean;
  className?: string;
  children: (atributos: Atributos) => ReactNode;
}) {
  const erro = erros[nome];
  const descricoes = [dica && `${nome}-dica`, erro && `${nome}-erro`].filter(Boolean).join(" ");
  // `undefined`, e não false: as páginas procuram o campo com erro por `[aria-invalid]`.
  const invalido = erro ? true : undefined;
  const controle = children({
    id: nome,
    name: nome,
    disabled: desabilitado || undefined,
    "aria-invalid": invalido,
    "aria-describedby": descricoes || undefined,
  });
  const nomeVisivel = <FieldLabel htmlFor={nome}>{rotulo}</FieldLabel>;
  const mensagens = (
    <>
      {dica && <FieldDescription id={`${nome}-dica`}>{dica}</FieldDescription>}
      {/* Sem role="alert": o foco já vai ao campo, e o leitor de tela leria a mensagem duas vezes. */}
      <FieldError id={`${nome}-erro`} role={undefined}>
        {erro}
      </FieldError>
    </>
  );
  return (
    <Field
      orientation={aoLado ? "horizontal" : "vertical"}
      data-invalid={invalido}
      data-disabled={desabilitado || undefined}
      className={cn("scroll-my-4", className)}
    >
      {aoLado ? (
        <>
          {controle}
          <FieldContent>
            {nomeVisivel}
            {mensagens}
          </FieldContent>
        </>
      ) : (
        <>
          {nomeVisivel}
          {controle}
          {mensagens}
        </>
      )}
    </Field>
  );
}
