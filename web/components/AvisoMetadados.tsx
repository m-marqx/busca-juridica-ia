import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { useMetadados } from "@/lib/metadados";
import { Avisos } from "./Avisos";

// O botão some quando tudo carrega. Se o foco estava nele, passa para a confirmação no mesmo lugar.
function receberFoco(confirmacao: HTMLElement | null) {
  if (document.activeElement === document.body) confirmacao?.focus();
}

/** O que não carregou nas opções do formulário, com o botão que repete só essas leituras. */
export function AvisoMetadados({
  metadados: { avisos, repetindo, repetir },
}: {
  metadados: ReturnType<typeof useMetadados>;
}) {
  const [repetiu, setRepetiu] = useState(false);
  const confirmado = repetiu && !avisos.length;
  return (
    // Vazio, desconta o espaço entre os grupos do formulário.
    <div className={avisos.length || confirmado ? undefined : "-mb-6"}>
      <Avisos avisos={avisos} />
      {avisos.length > 0 && (
        <Button
          type="button"
          variant="outline"
          disabled={repetindo}
          focusableWhenDisabled
          onClick={() => {
            setRepetiu(true);
            repetir();
          }}
        >
          {repetindo ? "Tentando…" : "Tentar novamente"}
        </Button>
      )}
      {confirmado && (
        <p ref={receberFoco} tabIndex={-1} className="w-fit text-sm text-muted-foreground">
          Opções carregadas.
        </p>
      )}
    </div>
  );
}
