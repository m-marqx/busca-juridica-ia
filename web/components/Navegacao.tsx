"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGINAS = [
  ["/", "Busca"],
  ["/perguntar", "Pergunta"],
];

const DEMO = process.env.NEXT_PUBLIC_MODO === "demo";
// No Windows, o export do Next.js 16.5.3 grava os arquivos da pré-carga com outro nome, e o clique
// podia abrir uma página em branco. Nenhum link da demonstração usa a pré-carga.
const PRE_CARGA = DEMO ? false : undefined;

export function Navegacao() {
  const pagina = usePathname();
  // Na demonstração, cada consulta e cada pergunta tem uma página dentro de uma destas.
  const atual = DEMO
    ? pagina.replace(/^\/consulta\/.*/, "/").replace(/^\/perguntar\/.*/, "/perguntar")
    : pagina;
  return (
    <nav aria-label="Páginas" className="navegacao">
      <div>
        {PAGINAS.map(([caminho, nome]) => (
          <Link
            key={caminho}
            href={caminho}
            prefetch={PRE_CARGA}
            aria-current={caminho === atual ? "page" : undefined}
          >
            {nome}
          </Link>
        ))}
      </div>
    </nav>
  );
}
