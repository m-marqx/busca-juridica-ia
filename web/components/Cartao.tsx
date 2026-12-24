import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Acordao } from "@/lib/api";

/** A pasta de um acórdão. Com `id`, é o destino de um link: o navegador leva o foco até ela. */
export function Cartao({
  numero,
  acordao: { numacordao, anoacordao, area, tema, enunciado },
  id,
  score,
  excerto,
  corte,
  colegiado,
  nota,
}: {
  numero: number;
  acordao: Acordao;
  id?: string;
  score?: number;
  excerto?: string | null;
  /** Quantas palavras do excerto vieram, quando ele foi cortado. */
  corte?: number;
  /** Só na demonstração, como `nota`: a API não os devolve. */
  colegiado?: string | null;
  /** A nota do gabarito para a consulta; nula, o acórdão não foi julgado. */
  nota?: number | null;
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
            {nota !== undefined && (
              <div>
                <dt>Nota no gabarito</dt>
                <dd>{nota === null ? "Não julgado" : `${nota} de 3`}</dd>
              </div>
            )}
            {colegiado !== undefined && (
              <div>
                <dt>Colegiado</dt>
                <dd>{colegiado ?? "Não informado"}</dd>
              </div>
            )}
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
              <summary>
                Excerto do acórdão{corte !== undefined && ` (${corte} primeiras palavras)`}
              </summary>
              <p className="excerto">{excerto}</p>
            </details>
          )}
        </CardContent>
      </Card>
    </li>
  );
}
