import type { Metadata } from "next";
import Link from "next/link";
import { EscolhaPergunta } from "@/components/demo/EscolhaPergunta";
import { SobreRespostas } from "@/components/demo/SobreRespostas";
import { DEMO } from "@/lib/demo";

export const metadata: Metadata = { title: "Perguntas sobre acórdãos: demonstração" };

export default function PaginaPerguntas() {
  return (
    <>
      <header className="topo">
        <h1>Perguntas sobre acórdãos</h1>
        <p>Respostas curtas, com links para os acórdãos do TCU que elas citam.</p>
      </header>
      <main>
        <section aria-labelledby="titulo-sugeridas" className="painel">
          <h2 id="titulo-sugeridas">Perguntas sugeridas</h2>
          <ol className="sugeridas">
            {DEMO.perguntas_sugeridas.map((id) => {
              const { pergunta, grupo } = DEMO.respostas.find((r) => r.id === id)!;
              return (
                <li key={id}>
                  <Link prefetch={false} href={`/perguntar/${id}/`}>{pergunta}</Link>
                  <p>
                    {grupo === "fora"
                      ? "Fora do domínio: o esperado é o modelo recusar"
                      : "Pergunta do G3: resposta com citações"}
                  </p>
                </li>
              );
            })}
          </ol>
        </section>
        <section aria-labelledby="titulo-todas" className="todas">
          <h2 id="titulo-todas">Todas as perguntas</h2>
          <EscolhaPergunta className="escolha" />
          <SobreRespostas />
        </section>
      </main>
    </>
  );
}
