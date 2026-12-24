import Link from "next/link";
import { EscolhaConsulta } from "@/components/demo/EscolhaConsulta";
import { PorQueBgeM3 } from "@/components/PorQueBgeM3";
import { DEMO, umaCasa, vencedor } from "@/lib/demo";

export default function PaginaInicial() {
  const { consultas, sugeridas } = DEMO;
  const total = { densa: 0, bm25: 0, empate: 0 };
  for (const consulta of consultas) total[vencedor(consulta) ?? "empate"] += 1;
  return (
    <>
      <header className="topo">
        <h1>Busca jurídica com IA</h1>
        <p>
          Encontra decisões do Tribunal de Contas da União pelo significado da pergunta, não só pelas
          palavras. Compare a busca por significado (densa) com a tradicional, por palavras (BM25),
          em 150 consultas do JurisTCU.
        </p>
      </header>
      <main>
        <section aria-labelledby="titulo-sugeridas" className="painel">
          <h2 id="titulo-sugeridas">Consultas sugeridas</h2>
          <ol className="sugeridas">
            {sugeridas.map(({ consulta_id }) => {
              const consulta = consultas.find((c) => c.id === consulta_id)!;
              return (
                <li key={consulta_id}>
                  <Link prefetch={false} href={`/consulta/${consulta_id}/`}>{consulta.texto}</Link>
                  <p>
                    {consulta.grupo} · nDCG@10: densa {umaCasa(consulta.densa.ndcg10)}, BM25{" "}
                    {umaCasa(consulta.bm25.ndcg10)} ·{" "}
                    <strong>
                      {vencedor(consulta) === "densa" ? "a densa vence" : "o BM25 vence"}
                    </strong>
                  </p>
                </li>
              );
            })}
          </ol>
          <p className="nota">
            Uma regra fixa escolhe estas consultas: em cada grupo, a vitória e a derrota da densa com
            a diferença mediana. Nas {consultas.length} consultas, a densa vence em {total.densa},
            empata em {total.empate} e perde em {total.bm25}.
          </p>
          <p className="nota">
            O nDCG@10 vai de 0 a 100 e mede quanto os 10 primeiros resultados se aproximam da melhor
            ordem possível pelo gabarito.
          </p>
        </section>
        <section aria-labelledby="titulo-todas" className="todas">
          <h2 id="titulo-todas">Todas as consultas</h2>
          <EscolhaConsulta className="escolha" />
          <PorQueBgeM3 demo />
        </section>
      </main>
    </>
  );
}
