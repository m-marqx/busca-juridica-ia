import type { ComponentProps } from "react";
import type { RespostaPergunta } from "@/lib/api";
import { Cartao } from "./Cartao";

// A gramática de `_GRUPO`, em rag.py. O split alterna texto e grupo; no grupo, separador e número.
// shortcut: o \s do JavaScript e o do Python diferem em U+FEFF, U+0085 e U+001C a U+001F; listar os
// caracteres se um LLM passar a usá-los entre os números.
const GRUPO = /(\[[0-9]+(?:\s*,\s*[0-9]+)*\])/;
const NUMERO = /([0-9]+)/;

/** Os documentos com citação confirmada, cada um uma vez, com o número que têm no prompt. */
export function documentosCitados({ citacoes, documentos }: RespostaPergunta) {
  return documentos
    .map((documento, i) => ({ n: i + 1, documento }))
    .filter(({ n, documento }) =>
      citacoes.some((c) => c.n === n && c.documento_id === documento.id),
    );
}

export function Resposta({
  resposta,
  detalhar,
}: {
  resposta: RespostaPergunta;
  /** O que a demonstração acrescenta ao cartão de um documento, pelo id. */
  detalhar?: (id: string) => Partial<ComponentProps<typeof Cartao>>;
}) {
  const citados = documentosCitados(resposta);
  // Compara como texto: um número muito longo perderia dígitos.
  const numeros = new Set(citados.map(({ n }) => String(n)));
  const comLinks = (grupo: string) =>
    grupo.split(NUMERO).map((parte, i) => {
      const n = parte.replace(/^0+/, "");
      if (i % 2 === 0 || !numeros.has(n)) return parte;
      return (
        <a key={i} href={`#doc-${n}`} aria-label={`Documento ${n}`}>
          {parte}
        </a>
      );
    });

  return (
    <>
      <p className="resposta">
        {resposta.resposta.split(GRUPO).map((parte, i) => (i % 2 ? comLinks(parte) : parte))}
      </p>
      {citados.length > 0 && (
        <>
          <h2>Acórdãos citados</h2>
          <p className="nota">
            O número liga a frase a um acórdão recuperado, mas não garante que ele a confirme. Confira
            o trecho do acórdão.
          </p>
          <ol className="resultados">
            {citados.map(({ n, documento }) => (
              <Cartao
                key={n}
                id={`doc-${n}`}
                numero={n}
                acordao={documento}
                excerto={documento.excerto}
                {...detalhar?.(documento.id)}
              />
            ))}
          </ol>
        </>
      )}
    </>
  );
}
