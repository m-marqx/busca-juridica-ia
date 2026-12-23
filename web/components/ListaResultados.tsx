import type { Resultado } from "@/lib/api";

export function ListaResultados({ resultados }: { resultados: Resultado[] }) {
  return (
    <ol className="resultados">
      {resultados.map((r) => (
        <li key={r.documento_id}>
          <h3>
            <span className="posicao">{r.posicao}</span> Acórdão {r.numacordao ?? "sem número"}/
            {r.anoacordao ?? "sem ano"}
          </h3>
          <div className="pasta">
            <p className="enunciado">{r.enunciado}</p>
            <dl>
              <div>
                <dt>Área</dt>
                <dd>{r.area ?? "Não informada"}</dd>
              </div>
              <div>
                <dt>Tema</dt>
                <dd>{r.tema ?? "Não informado"}</dd>
              </div>
              <div>
                <dt>Score</dt>
                <dd>{r.score.toLocaleString("pt-BR", { minimumFractionDigits: 4, maximumFractionDigits: 4 })}</dd>
              </div>
            </dl>
          </div>
        </li>
      ))}
    </ol>
  );
}
