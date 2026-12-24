"use client";

import { type ReactNode, useState } from "react";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

/** As listas lado a lado; em tela estreita, uma por vez, com os dois resumos sempre à vista. */
export function Colunas({
  colunas,
}: {
  colunas: { id: string; titulo: string; ver: string; resumo: ReactNode; lista: ReactNode }[];
}) {
  const [visivel, setVisivel] = useState(colunas[0].id);
  return (
    <>
      <ToggleGroup
        aria-label="Lista à vista"
        variant="outline"
        className="mt-4 md:hidden"
        value={[visivel]}
        // Tocar na que já está à vista a desmarcaria: uma das duas fica sempre.
        onValueChange={([escolhida]) => escolhida && setVisivel(escolhida)}
      >
        {colunas.map(({ id, ver }) => (
          <ToggleGroupItem key={id} value={id}>
            {ver}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <div className="comparacao">
        {colunas.map(({ id, titulo, resumo, lista }) => (
          <section
            key={id}
            aria-labelledby={`titulo-${id}`}
            data-recolhida={visivel !== id || undefined}
          >
            <div>
              <h3 id={`titulo-${id}`}>{titulo}</h3>
              {resumo}
            </div>
            {lista}
          </section>
        ))}
      </div>
    </>
  );
}
