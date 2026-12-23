import type { Resultado } from "@/lib/api";
import { Cartao } from "./Cartao";

export function ListaResultados({ resultados }: { resultados: Resultado[] }) {
  return (
    <ol className="resultados">
      {resultados.map((r) => (
        <Cartao key={r.documento_id} numero={r.posicao} acordao={r} score={r.score} />
      ))}
    </ol>
  );
}
