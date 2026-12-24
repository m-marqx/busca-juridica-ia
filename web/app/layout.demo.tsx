import type { Metadata } from "next";
import { Navegacao } from "@/components/Navegacao";
import { DEMO, REPOSITORIO } from "@/lib/demo";
import "./globals.css";

export const metadata: Metadata = {
  title: "Busca jurídica com IA",
  description:
    "Encontra decisões do TCU pelo significado da pergunta, e compara com a busca por palavras.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  const { atribuicao, commit, gerado_em } = DEMO.metadados;
  return (
    <html lang="pt-BR">
      <body>
        <aside aria-label="Sobre esta demonstração" className="aviso-demo">
          <p>
            Resultados pré-calculados do JurisTCU. Para buscar qualquer texto,{" "}
            <a href={`${REPOSITORIO}#como-rodar`}>rode o projeto localmente</a>.
          </p>
        </aside>
        <Navegacao />
        {children}
        <footer className="rodape">
          <p>
            Dados: <a href={atribuicao.fonte}>{atribuicao.obra}</a>, de {atribuicao.autores} (
            <a href={atribuicao.artigo}>artigo</a>), sob a licença{" "}
            <a href={atribuicao.licenca_url}>{atribuicao.licenca}</a>. Mudanças:{" "}
            {atribuicao.mudancas}
          </p>
          <p>
            Exportação de <time dateTime={gerado_em}>{dataPorExtenso(gerado_em)}</time>, commit{" "}
            <code>{commit.slice(0, 7)}</code>. <a href={REPOSITORIO}>Código no GitHub</a>.
          </p>
        </footer>
      </body>
    </html>
  );
}

// A data do próprio texto: o fuso de quem constrói o site não a muda.
const dataPorExtenso = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("pt-BR", {
    dateStyle: "long",
    timeZone: "UTC",
  });
