import { Button } from "@/components/ui/button";
import type { useMetadados } from "@/lib/metadados";
import { Avisos } from "./Avisos";

/** O que não carregou nas opções do formulário, com o botão que repete só essas leituras. */
export function AvisoMetadados({
  metadados: { avisos, repetindo, repetir },
}: {
  metadados: ReturnType<typeof useMetadados>;
}) {
  return (
    // Vazio, desconta o espaço entre os grupos do formulário.
    <div className={avisos.length ? undefined : "-mb-6"}>
      <Avisos avisos={avisos} />
      {avisos.length > 0 && (
        <Button
          type="button"
          variant="outline"
          disabled={repetindo}
          focusableWhenDisabled
          onClick={repetir}
        >
          {repetindo ? "Tentando…" : "Tentar novamente"}
        </Button>
      )}
    </div>
  );
}
