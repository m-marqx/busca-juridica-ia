import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Acordao } from "@/lib/api";

/** A pasta de um acórdão. Com `id`, é o destino de um link: o navegador leva o foco até ela. */
export function Cartao({
  numero,
  acordao: { numacordao, anoacordao, area, tema, enunciado },
  id,
  score,
  excerto,
}: {
  numero: number;
  acordao: Acordao;
  id?: string;
  score?: number;
  excerto?: string | null;
}) {
  return (
    <li id={id} tabIndex={id ? -1 : undefined}>
      <Card>
        <CardHeader>
          <CardTitle>
            <h3>
              <span className="posicao">{numero}</span> Acórdão {numacordao ?? "sem número"}/
              {anoacordao ?? "sem ano"}
            </h3>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="enunciado">{enunciado}</p>
          <dl>
            <div>
              <dt>Área</dt>
              <dd>{area ?? "Não informada"}</dd>
            </div>
            <div>
              <dt>Tema</dt>
              <dd>{tema ?? "Não informado"}</dd>
            </div>
            {score !== undefined && (
              <div>
                <dt>Score</dt>
                <dd>
                  {score.toLocaleString("pt-BR", {
                    minimumFractionDigits: 4,
                    maximumFractionDigits: 4,
                  })}
                </dd>
              </div>
            )}
          </dl>
          {excerto && (
            <details>
              <summary>Excerto do acórdão</summary>
              <p className="excerto">{excerto}</p>
            </details>
          )}
        </CardContent>
      </Card>
    </li>
  );
}
