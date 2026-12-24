import type { Metadata } from "next";
import { EscolhaPergunta } from "@/components/demo/EscolhaPergunta";
import { SobreRespostas } from "@/components/demo/SobreRespostas";
import { documentosCitados, Resposta } from "@/components/Resposta";
import type { RespostaPergunta } from "@/lib/api";
import { cartaoDemo, DEMO } from "@/lib/demo";
import { contarAcordaos } from "@/lib/execucao";

type Props = { params: Promise<{ id: string }> };

export const dynamicParams = false;
export const generateStaticParams = () => DEMO.respostas.map(({ id }) => ({ id }));

const respostaDe = async ({ params }: Props) => {
  const { id } = await params;
  return DEMO.respostas.find((r) => r.id === id)!;
};

export const generateMetadata = async (props: Props): Promise<Metadata> => ({
  title: `${(await respostaDe(props)).pergunta}: resposta com fontes`,
});

export default async function PaginaResposta(props: Props) {
  const { id, documentos, citacoes, ...gravada } = await respostaDe(props);
  const gabarito = DEMO.consultas.find((c) => c.id === id)?.gabarito ?? {};
  // No formato da API, que é o que `Resposta` lê.
  const resposta: RespostaPergunta = {
    ...gravada,
    documentos: documentos.map((doc) => ({ id: doc, ...DEMO.documentos[doc] })),
    citacoes: citacoes.map((c) => ({ ...c, ...DEMO.documentos[c.documento_id] })),
    modelo_llm: DEMO.metadados.modelo_llm,
    uso: {},
  };
  const citados = documentosCitados(resposta).length;
  return (
    <>
      <header className="topo">
        <h1>Perguntas sobre acórdãos</h1>
        <p>Siga uma citação até o acórdão e confira o trecho.</p>
      </header>
      <main>
        <EscolhaPergunta atual={id} />
        <section aria-labelledby="titulo-pergunta">
          <h2 id="titulo-pergunta" className="wrap-anywhere">
            {gravada.pergunta}
          </h2>
          {gravada.recusou ? (
            <>
              <p className="ressalva">{gravada.resposta}</p>
              {gravada.grupo === "fora" && (
                <p className="mt-3">
                  Esta pergunta está fora do domínio: a recusa é o resultado esperado.
                </p>
              )}
            </>
          ) : (
            <>
              <p>
                {citados
                  ? `A resposta cita ${contarAcordaos(citados)}.`
                  : "Esta resposta não cita nenhum dos acórdãos recuperados."}
              </p>
              <Resposta
                resposta={resposta}
                detalhar={(doc) => cartaoDemo(doc, gabarito[doc] ?? null)}
              />
            </>
          )}
          <SobreRespostas />
        </section>
      </main>
    </>
  );
}
