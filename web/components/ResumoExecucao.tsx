import type { ReactNode } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";

/** O que foi enviado e o que a API confirmou, e não o que está nos campos agora. */
export function ResumoExecucao({
  titulo,
  itens,
  pendente,
  children,
}: {
  titulo: string;
  itens: [rotulo: string, valor: string][];
  pendente: boolean;
  children?: ReactNode;
}) {
  return (
    <section aria-labelledby="titulo-resumo" className="resumo">
      <h3 id="titulo-resumo">{titulo}</h3>
      <dl>
        {itens.map(([rotulo, valor]) => (
          <div key={rotulo}>
            <dt>{rotulo}</dt>
            <dd>{valor}</dd>
          </div>
        ))}
      </dl>
      {children}
      {pendente && (
        <Alert role={undefined}>
          <AlertDescription>
            Alterações ainda não aplicadas. O que está abaixo é da execução descrita aqui.
          </AlertDescription>
        </Alert>
      )}
    </section>
  );
}
