import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Busca de acórdãos",
  description: "Busca lexical, densa e híbrida em acórdãos do TCU.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
