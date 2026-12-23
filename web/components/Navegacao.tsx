"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGINAS = [
  ["/", "Busca"],
  ["/perguntar", "Pergunta"],
];

export function Navegacao() {
  const atual = usePathname();
  return (
    <nav aria-label="Páginas" className="navegacao">
      <div>
        {PAGINAS.map(([caminho, nome]) => (
          <Link key={caminho} href={caminho} aria-current={caminho === atual ? "page" : undefined}>
            {nome}
          </Link>
        ))}
      </div>
    </nav>
  );
}
