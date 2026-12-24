import type { Metadata } from "next";
import { Cartao } from "@/components/Cartao";
import { Colunas } from "@/components/demo/Colunas";
import { EscolhaConsulta } from "@/components/demo/EscolhaConsulta";
import { type BuscaDemo, cartaoDemo, DEMO, GRUPOS, umaCasa, vencedor } from "@/lib/demo";

type Props = { params: Promise<{ id: string }> };

export const dynamicParams = false;
export const generateStaticParams = () => DEMO.consultas.map(({ id }) => ({ id }));

const consultaDe = async ({ params }: Props) => {
  const { id } = await params;
  return DEMO.consultas.find((c) => c.id === id)!;
};

export const generateMetadata = async (props: Props): Promise<Metadata> => ({
  title: `${(await consultaDe(props)).texto}: densa e BM25`,
});

const CONCLUSAO = {
  densa: "A densa vence nesta consulta.",
  bm25: "O BM25 vence nesta consulta.",
};

export default async function PaginaConsulta(props: Props) {
  const consulta = await consultaDe(props);
  const vence = vencedor(consulta);
  return (
    <>
      <header className="topo">
        <h1>Busca jurídica com IA</h1>
        <p>Compare a ordem das duas listas e a nota de cada acórdão no gabarito.</p>
      </header>
      <main>
        <EscolhaConsulta atual={consulta.id} />
        <section aria-labelledby="titulo-consulta">
          <h2 id="titulo-consulta" className="wrap-anywhere">
            {consulta.texto}
          </h2>
          <p>
            {consulta.grupo}: {GRUPOS[consulta.grupo]}.{" "}
            <strong>{vence ? CONCLUSAO[vence] : "As duas buscas empatam nesta consulta."}</strong>
          </p>
          <p className="nota">
            A nota vai de 0 (irrelevante) a 3. Um acórdão não julgado conta como irrelevante no
            nDCG@10, mesmo que sirva. Os scores das duas buscas têm escalas diferentes.
          </p>
          <Colunas
            colunas={[
              {
                id: "densa",
                titulo: "Densa com bge-m3",
                ver: "Ver a Densa",
                resumo: (
                  <Resumo
                    busca={consulta.densa}
                    score="similaridade de cosseno do melhor trecho de cada acórdão"
                  />
                ),
                lista: <Lista busca={consulta.densa} />,
              },
              {
                id: "bm25",
                titulo: "BM25 de referência",
                ver: "Ver o BM25",
                resumo: (
                  <Resumo busca={consulta.bm25} score="peso das palavras da consulta no acórdão" />
                ),
                lista: <Lista busca={consulta.bm25} />,
              },
            ]}
          />
        </section>
      </main>
    </>
  );
}

function Resumo({ busca: { ndcg10, resultados }, score }: { busca: BuscaDemo; score: string }) {
  return (
    <>
      <p className="ndcg">
        nDCG@10: <strong>{umaCasa(ndcg10)}</strong>
      </p>
      {!resultados.length && <p>Nenhum acórdão encontrado.</p>}
      <p className="nota">Score: {score}.</p>
    </>
  );
}

const Lista = ({ busca }: { busca: BuscaDemo }) => (
  <ol className="resultados">
    {busca.resultados.map(({ documento_id, posicao, score, nota }) => (
      <Cartao
        key={documento_id}
        numero={posicao}
        score={score}
        {...cartaoDemo(documento_id, nota)}
      />
    ))}
  </ol>
);
