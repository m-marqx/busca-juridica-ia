import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { useMetadados } from "@/lib/metadados";
import { Avisos } from "./Avisos";

/** O que não carregou nas opções do formulário, com o botão que repete só essas leituras. */
export function AvisoMetadados({
  metadados: { avisos, repetindo, repetir },
}: {
  metadados: ReturnType<typeof useMetadados>;
}) {
  const [repetiu, setRepetiu] = useState(false);
  const falhou = avisos.length > 0;
  return (
    // Vazio, desconta o espaço entre os grupos do formulário.
    <div className={falhou || repetiu ? undefined : "-mb-6"}>
      <Avisos avisos={avisos} />
      {/* Depois de usado, o botão fica: se sumisse com o foco nele, o teclado voltaria ao topo. */}
      {(falhou || repetiu) && (
        <Button
          type="button"
          variant="outline"
          disabled={repetindo || !falhou}
          focusableWhenDisabled
          onClick={() => {
            setRepetiu(true);
            repetir();
          }}
        >
          {repetindo ? "Tentando…" : falhou ? "Tentar novamente" : "Opções carregadas"}
        </Button>
      )}
    </div>
  );
}
