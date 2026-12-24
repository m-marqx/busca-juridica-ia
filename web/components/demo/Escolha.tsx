"use client";

import { useRouter } from "next/navigation";
import { Campo } from "@/components/Campo";
import { Button } from "@/components/ui/button";
import {
  NativeSelect,
  NativeSelectOptGroup,
  NativeSelectOption,
} from "@/components/ui/native-select";

/** Escolhe um item fixo e abre a página dele. O botão evita trocar de página a cada seta do teclado. */
export function Escolha({
  rotulo,
  caminho,
  grupos,
  atual = "",
  className,
}: {
  rotulo: string;
  caminho: string;
  grupos: { nome: string; itens: { id: string; texto: string }[] }[];
  atual?: string;
  className?: string;
}) {
  const rota = useRouter();
  return (
    <form
      className={className}
      onSubmit={(evento) => {
        evento.preventDefault();
        rota.push(`${caminho}/${new FormData(evento.currentTarget).get("item")}/`);
      }}
    >
      <Campo nome="item" rotulo={rotulo} erros={{}}>
        {(atributos) => (
          <NativeSelect {...atributos} className="w-full" defaultValue={atual} required>
            <NativeSelectOption value="" disabled>
              Escolha na lista
            </NativeSelectOption>
            {grupos.map(({ nome, itens }) => (
              <NativeSelectOptGroup key={nome} label={nome}>
                {itens.map(({ id, texto }) => (
                  <NativeSelectOption key={id} value={id}>
                    {texto}
                  </NativeSelectOption>
                ))}
              </NativeSelectOptGroup>
            ))}
          </NativeSelect>
        )}
      </Campo>
      <Button type="submit" size="lg" className="justify-self-start">
        Ver resultado
      </Button>
    </form>
  );
}
