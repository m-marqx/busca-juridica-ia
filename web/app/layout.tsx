import type { Metadata } from "next";
import { Navegacao } from "@/components/Navegacao";
import { SessaoBusca } from "@/components/SessaoBusca";
import "./globals.css";

export const metadata: Metadata = {
  title: "Busca de acórdãos",
  description: "Busca lexical, densa e híbrida em acórdãos do TCU.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>
        <Navegacao />
        <SessaoBusca>{children}</SessaoBusca>
      </body>
    </html>
  );
}
