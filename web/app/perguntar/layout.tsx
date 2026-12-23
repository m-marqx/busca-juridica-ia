import type { Metadata } from "next";

// Fica aqui porque a página é um componente de cliente, que não pode exportar metadata.
export const metadata: Metadata = {
  title: "Pergunta sobre acórdãos",
  description: "Respostas com citações de acórdãos do TCU.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
